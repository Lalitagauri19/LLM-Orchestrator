# LLM Orchestrator

A lightweight, fully grounded research assistant that coordinates multi-step
web research and produces cited, traceable answers — powered by an LLM of your
choice and public web sources.

Zero external Python dependencies beyond Python 3.9+.

---

## Quick start (single command)

```bash
# Anthropic (default)
export ANTHROPIC_API_KEY=sk-ant-...
python main.py "What are the environmental impacts of lithium mining?"

# OpenAI
export LLM_PROVIDER=openai
export OPENAI_API_KEY=sk-...
python main.py "What are the environmental impacts of lithium mining?"
```

---

## Setup

### Requirements

| Requirement | Version |
|---|---|
| Python | ≥ 3.9 |
| pip packages | **none** — stdlib only |
| LLM API key | Anthropic **or** OpenAI |

### 1. Clone and enter the project

```bash
git clone <repo-url>
cd llm-orchestrator
```

### 2. Set environment variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | if using Anthropic | — | Your Anthropic API key |
| `OPENAI_API_KEY` | if using OpenAI | — | Your OpenAI API key |
| `LLM_PROVIDER` | no | `anthropic` | `anthropic` or `openai` |
| `LLM_MODEL` | no | see below | Model name override |

Default models:
- Anthropic: `claude-3-5-haiku-20241022`
- OpenAI: `gpt-4o-mini`

You can use a `.env` file if you add `python-dotenv` (optional — see below).

### 3. No pip install needed

The project uses **only the Python standard library** (`urllib`, `re`, `json`,
`concurrent.futures`, `dataclasses`, `math`). Just run it.

---

## How to run

### Human-readable output (default)

```bash
python main.py "Your question here"
```

### JSON output (for programmatic use / piping)

```bash
python main.py "Your question here" --json
```

### Hide the execution trace

```bash
python main.py "Your question here" --no-trace
```

### Full help

```bash
python main.py --help
```

---

## Example invocation

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python main.py "What caused the 2023 banking crisis and which banks failed?"
```

### Expected shape of output

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  LLM Orchestrator  —  What caused the 2023 banking crisis and which ba…
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Answer

## The 2023 Banking Crisis

The crisis was primarily triggered by rising interest rates … [SOURCE 1].
Silicon Valley Bank (SVB) held a large portfolio of long-duration bonds …
[SOURCE 2]. …

## Banks That Failed

- Silicon Valley Bank — collapsed March 10, 2023 [SOURCE 1]
- Signature Bank — closed by regulators March 12, 2023 [SOURCE 3]
- First Republic Bank — seized and sold to JPMorgan, May 2023 [SOURCE 2]

## Sources

[1] Reuters — SVB collapse explained — https://reuters.com/…
[2] Financial Times — First Republic failure — https://ft.com/…
[3] FDIC statement — https://fdic.gov/…

Confidence: HIGH

Sources used in answer (3)
  ● Reuters — SVB collapse explained
    https://reuters.com/…
  ● Financial Times — First Republic failure
    https://ft.com/…

────────────────────────────────────────────────────────────
  EXECUTION TRACE
────────────────────────────────────────────────────────────
  1. [✓] plan  (0.82s)
        sub_queries : ['SVB Silicon Valley Bank collapse 2023', 'Signature Bank failure 2023', …]
  2. [✓] search  (1.43s)
        total_results: 22
        urls        : ['https://reuters.com/…', …]
  3. [✓] scrape  (3.11s)
        pages_scraped: 5
        chunks_stored: 47
  4. [✓] retrieve  (0.01s)
        top_chunk_scores: [0.412, 0.388, 0.341, 0.299, 0.271, 0.244]
  5. [✓] synthesise  (2.94s)
        answer_length: 1842
  6. [✓] quality_check  (0.71s)
        confidence  : high
        caveats     : []
────────────────────────────────────────────────────────────

Completed in 9.1s
```

### JSON output shape

```json
{
  "query": "What caused the 2023 banking crisis …",
  "answer": "## The 2023 Banking Crisis\n\n…",
  "confidence": "high",
  "caveats": [],
  "sources": [
    {
      "title": "Reuters — SVB collapse explained",
      "url": "https://reuters.com/…",
      "snippet": "Silicon Valley Bank collapsed after …",
      "used_in_synthesis": true,
      "retrieved": true
    }
  ],
  "trace": [
    { "step": "plan",     "status": "ok", "elapsed_s": 0.82, "inputs": {…}, "outputs": {…}, "note": "" },
    { "step": "search",   "status": "ok", "elapsed_s": 1.43, … },
    { "step": "scrape",   "status": "ok", "elapsed_s": 3.11, … },
    { "step": "retrieve", "status": "ok", "elapsed_s": 0.01, … },
    { "step": "synthesise","status": "ok","elapsed_s": 2.94, … },
    { "step": "quality_check","status":"ok","elapsed_s": 0.71, … }
  ],
  "elapsed_s": 9.12
}
```

---

## Architecture

```
main.py
  └─ orchestrator.run(query)          ← THE ORCHESTRATOR
       │
       ├─ 1. PLAN       llm_client.complete()   → sub-queries (JSON)
       │
       ├─ 2. SEARCH     tools/search.py         → DuckDuckGo results
       │                (parallel, ThreadPoolExecutor)
       │
       ├─ 3. SCRAPE     tools/scraper.py        → page text
       │                (parallel fetch + clean)
       │                ↓ ingests into →
       │                tools/retriever.py      (RAG chunk store)
       │
       ├─ 4. RETRIEVE   tools/retriever.py      → top-k chunks
       │                TF-IDF cosine similarity
       │
       ├─ 5. SYNTHESISE llm_client.complete()   → cited answer
       │
       └─ 6. QUALITY    llm_client.complete()   → confidence + caveats
```

### Files

| File | Responsibility |
|---|---|
| `main.py` | CLI parsing, output formatting |
| `orchestrator.py` | Pipeline logic, step coordination |
| `llm_client.py` | Thin LLM API wrapper (Anthropic / OpenAI) |
| `tracer.py` | Step timing and audit trail |
| `tools/search.py` | DuckDuckGo HTML search (no API key) |
| `tools/scraper.py` | HTTP fetch + HTML → plain text |
| `tools/retriever.py` | TF-IDF chunk store (RAG) |

---

## Reliability & failure handling

| Failure mode | Behaviour |
|---|---|
| Search returns no results | Continues with raw query; step marked `error` in trace |
| Page fetch times out / non-HTML | Silently skipped; snippet used instead |
| RAG store empty | Falls back to raw search snippets |
| LLM plan parsing fails | Falls back to raw query as single sub-query |
| Quality check parse fails | Returns `medium` confidence + caveat note |
| LLM synthesis fails | Returns error message instead of crashing |
| Missing API key | Clear `RuntimeError` with the missing var name |

If sources are sparse, conflicting, or low-quality the LLM is instructed
to say so explicitly rather than hallucinate. The quality-check step flags
this as `low` confidence with specific caveats.

---

## Optional: `.env` file support

Install `python-dotenv`:

```bash
pip install python-dotenv
```

Then add to the top of `main.py`:

```python
from dotenv import load_dotenv
load_dotenv()
```

Create `.env`:

```
ANTHROPIC_API_KEY=sk-ant-...
LLM_PROVIDER=anthropic
```

---

## Design notes

**Why no dependencies?** The assignment asks for Python and says "runnable
locally". Requiring `pip install` steps is friction. Everything here — HTTP,
HTML parsing, TF-IDF, JSON — is stdlib.

**Why DuckDuckGo?** Free, no API key, reasonable quality. The search module
is a single file and can be swapped for any other provider.

**Why TF-IDF instead of embeddings?** Embeddings need a model or an API call.
TF-IDF is instant, deterministic, and good enough for selecting the most
query-relevant chunks from a small in-session store.

**Parallelism:** Searches and page fetches run in `ThreadPoolExecutor` pools.
The LLM calls (plan → synthesise → quality) are sequential because each
depends on the previous step.
