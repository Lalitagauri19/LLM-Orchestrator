"""
orchestrator.py — The core brain of the LLM Orchestrator.

Pipeline (all driven by LLM decisions):

  1. PLAN      — LLM decomposes the user request into sub-queries
  2. SEARCH    — Run DuckDuckGo searches for each sub-query (parallel-ish)
  3. SCRAPE    — Fetch the most promising pages; store chunks in the Retriever
  4. RETRIEVE  — Pull the top-k most relevant chunks back out (RAG step)
  5. SYNTHESISE — LLM writes a grounded, cited final answer
  6. QUALITY   — LLM rates its own confidence; flags missing / conflicting info

Every step is recorded by the Tracer so the caller can show a full audit trail.
"""

from __future__ import annotations

import concurrent.futures
import json
import re
from dataclasses import dataclass, field
from typing import Optional

import llm_client
from tools.retriever import Retriever
from tools.scraper import fetch as scrape_url
from tools.search import search
from tracer import StepTrace, Tracer


# ------------------------------------------------------------------ #
#  Configuration knobs                                                 #
# ------------------------------------------------------------------ #

MAX_SUB_QUERIES = 4        # how many search angles to explore
RESULTS_PER_QUERY = 5      # DDG results to collect per sub-query
PAGES_TO_SCRAPE = 6        # how many pages to actually fetch
RETRIEVAL_TOP_K = 6        # chunks fed to the synthesis prompt
MAX_SNIPPET_CHARS = 800    # per-chunk truncation in the synthesis prompt


# ------------------------------------------------------------------ #
#  Public result type                                                  #
# ------------------------------------------------------------------ #

@dataclass
class OrchestratorResult:
    answer: str
    sources: list[dict]           # [{title, url, used_in_synthesis}]
    confidence: str               # "high" | "medium" | "low"
    caveats: list[str]            # warnings about missing/conflicting info
    trace: list[dict]             # full step-by-step trace
    trace_pretty: str             # human-readable trace string


# ------------------------------------------------------------------ #
#  Main entry point                                                    #
# ------------------------------------------------------------------ #

def run(user_query: str) -> OrchestratorResult:
    tracer = Tracer()
    retriever = Retriever()
    all_search_results: list[dict] = []   # {title, url, snippet}

    # ── Step 1: PLAN ───────────────────────────────────────────────
    t = tracer.start_step("plan", query=user_query)
    sub_queries = _plan(user_query, t)
    t.outputs["sub_queries"] = sub_queries
    t.finish("ok" if sub_queries else "error",
             note="" if sub_queries else "LLM returned no sub-queries; using raw query")
    if not sub_queries:
        sub_queries = [user_query]

    # ── Step 2: SEARCH ─────────────────────────────────────────────
    t = tracer.start_step("search", sub_queries=sub_queries)
    all_search_results = _search_all(sub_queries)
    t.outputs["total_results"] = len(all_search_results)
    t.outputs["urls"] = [r["url"] for r in all_search_results[:PAGES_TO_SCRAPE]]
    if not all_search_results:
        t.finish("error", note="No search results returned — network may be unavailable")
    else:
        t.finish("ok")

    # ── Step 3: SCRAPE ─────────────────────────────────────────────
    t = tracer.start_step("scrape", pages=PAGES_TO_SCRAPE)
    scraped_count = _scrape_and_ingest(
        all_search_results[:PAGES_TO_SCRAPE], retriever, t
    )
    t.outputs["pages_scraped"] = scraped_count
    t.outputs["chunks_stored"] = retriever.size()
    t.finish("ok" if scraped_count > 0 else "error",
             note="" if scraped_count > 0 else "All page fetches failed")

    # ── Step 4: RETRIEVE (RAG) ──────────────────────────────────────
    t = tracer.start_step("retrieve", query=user_query, k=RETRIEVAL_TOP_K)
    chunks = retriever.get_relevant(user_query, k=RETRIEVAL_TOP_K)
    if not chunks:
        # fallback: use raw snippets from search results
        chunks_text = _snippets_fallback(all_search_results)
        t.outputs["fallback"] = True
        t.finish("skipped", note="No chunks in store; using raw search snippets")
    else:
        chunks_text = _chunks_to_context(chunks)
        t.outputs["top_chunk_scores"] = [round(c.score, 3) for c in chunks]
        t.finish("ok")

    # ── Step 5: SYNTHESISE ─────────────────────────────────────────
    t = tracer.start_step("synthesise", context_length=len(chunks_text))
    answer = _synthesise(user_query, chunks_text, t)
    t.outputs["answer_length"] = len(answer)
    t.finish("ok" if answer else "error",
             note="" if answer else "LLM returned empty answer")

    # ── Step 6: QUALITY CHECK ──────────────────────────────────────
    t = tracer.start_step("quality_check")
    confidence, caveats = _quality_check(user_query, answer, chunks_text, t)
    t.outputs["confidence"] = confidence
    t.outputs["caveats"] = caveats
    t.finish("ok")

    # ── Assemble source list ────────────────────────────────────────
    synthesis_urls = _extract_urls_from_answer(answer)
    sources = _build_source_list(all_search_results, chunks, synthesis_urls)

    return OrchestratorResult(
        answer=answer,
        sources=sources,
        confidence=confidence,
        caveats=caveats,
        trace=tracer.summary(),
        trace_pretty=tracer.pretty(),
    )


# ------------------------------------------------------------------ #
#  Step implementations                                                #
# ------------------------------------------------------------------ #

def _plan(query: str, t: StepTrace) -> list[str]:
    """Ask the LLM to break the query into focused search sub-queries."""
    system = (
        "You are a research planner. Given a user question, output a JSON array "
        f"of up to {MAX_SUB_QUERIES} short, focused web-search queries that together "
        "would gather enough information to answer the question. "
        "Each query should be a different angle. "
        "Output ONLY valid JSON, no prose, no markdown fences. "
        "Example: [\"query one\", \"query two\"]"
    )
    try:
        raw = llm_client.complete(system, query, max_tokens=256)
        match = re.search(r"(\[.*\])", raw, re.DOTALL)
        if match:
            raw = match.group(1)
        else:
            raw = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
        queries = json.loads(raw)
        if isinstance(queries, list):
            return [str(q) for q in queries[:MAX_SUB_QUERIES] if q]
    except Exception as exc:
        t.note = f"Plan parsing failed: {exc}"
    return [query]


def _search_all(sub_queries: list[str]) -> list[dict]:
    """Run searches for all sub-queries and deduplicate by URL."""
    seen_urls: set[str] = set()
    results: list[dict] = []

    def _run(q: str) -> list[dict]:
        return search(q, max_results=RESULTS_PER_QUERY)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(_run, q): q for q in sub_queries}
        for future in concurrent.futures.as_completed(futures):
            for item in future.result():
                url = item.get("url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    results.append(item)

    return results


def _scrape_and_ingest(
    search_results: list[dict], retriever: Retriever, t: StepTrace
) -> int:
    """Fetch pages in parallel and ingest text into the retriever."""
    scraped = 0

    def _fetch(item: dict) -> tuple[dict, Optional[str]]:
        text = scrape_url(item["url"])
        return item, text

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_fetch, item) for item in search_results]
        for future in concurrent.futures.as_completed(futures):
            item, text = future.result()
            if text and len(text) > 100:
                retriever.add(item["url"], item.get("title", ""), text)
                scraped += 1
            else:
                # fall back: at least ingest the snippet
                snippet = item.get("snippet", "")
                if snippet:
                    retriever.add(item["url"], item.get("title", ""), snippet)

    return scraped


def _chunks_to_context(chunks) -> str:
    parts = []
    for i, chunk in enumerate(chunks, 1):
        text = chunk.text[:MAX_SNIPPET_CHARS]
        parts.append(
            f"[SOURCE {i}]\nURL: {chunk.url}\nTitle: {chunk.title}\n\n{text}"
        )
    return "\n\n---\n\n".join(parts)


def _snippets_fallback(results: list[dict]) -> str:
    parts = []
    for i, r in enumerate(results[:RETRIEVAL_TOP_K], 1):
        parts.append(
            f"[SOURCE {i}]\nURL: {r.get('url', '')}\n"
            f"Title: {r.get('title', '')}\n\n{r.get('snippet', '')}"
        )
    return "\n\n---\n\n".join(parts)


def _synthesise(query: str, context: str, t: StepTrace) -> str:
    system = """You are a research assistant that writes factual, well-cited answers.

Rules:
- Base your answer ONLY on the provided sources.
- After every key claim, cite the source in the format [SOURCE N] where N matches
  the source number in the context.
- Include a "## Sources" section at the end listing each source you cited as:
    [N] Title — URL
- If the sources contradict each other, say so explicitly.
- If a question cannot be answered from the sources, say so clearly rather than
  guessing or hallucinating.
- Be concise but complete. Use markdown headings where helpful."""

    user = f"""Question: {query}

--- Sources ---
{context}
--- End of Sources ---

Write a comprehensive, grounded answer with citations."""

    try:
        return llm_client.complete(system, user, max_tokens=1800)
    except Exception as exc:
        t.note = f"Synthesis LLM call failed: {exc}"
        return f"⚠️  Synthesis failed: {exc}"


def _quality_check(
    query: str, answer: str, context: str, t: StepTrace
) -> tuple[str, list[str]]:
    system = """You are a quality auditor for LLM-generated research answers.

Evaluate the given answer against the source context and output ONLY valid JSON:
{
  "confidence": "high" | "medium" | "low",
  "caveats": ["caveat 1", "caveat 2"]   // empty array if none
}

confidence:
  high   = answer is well-supported, sources agree, no significant gaps
  medium = some support but notable gaps or mild conflicts
  low    = sources are sparse, conflicting, or the answer is mostly inference

caveats: short plain-English notes about missing info, source conflicts,
         recency issues, or anything the reader should know.
Output ONLY the JSON object, nothing else."""

    user = f"Question: {query}\n\nAnswer:\n{answer}\n\nSources used:\n{context[:2000]}"

    try:
        raw = llm_client.complete(system, user, max_tokens=400)
        match = re.search(r"(\{.*\})", raw, re.DOTALL)
        if match:
            raw = match.group(1)
        else:
            raw = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
        parsed = json.loads(raw)
        confidence = parsed.get("confidence", "medium")
        caveats = parsed.get("caveats", [])
        if confidence not in ("high", "medium", "low"):
            confidence = "medium"
        return confidence, caveats
    except Exception as exc:
        t.note = f"Quality check parsing failed: {exc}"
        return "medium", [f"Quality check could not be completed: {exc}"]


# ------------------------------------------------------------------ #
#  Source list helpers                                                 #
# ------------------------------------------------------------------ #

def _extract_urls_from_answer(answer: str) -> set[str]:
    """Pull URLs from the Sources section of the answer."""
    return set(re.findall(r"https?://[^\s\)\]\"']+", answer))


def _build_source_list(
    search_results: list[dict],
    chunks,
    synthesis_urls: set[str],
) -> list[dict]:
    seen: set[str] = set()
    sources: list[dict] = []

    # Sources that made it into the answer get priority
    chunk_urls = {c.url for c in chunks}
    for r in search_results:
        url = r.get("url", "")
        if not url or url in seen:
            continue
        seen.add(url)
        sources.append({
            "title": r.get("title", url),
            "url": url,
            "snippet": r.get("snippet", ""),
            "used_in_synthesis": url in synthesis_urls,
            "retrieved": url in chunk_urls,
        })

    return sources
