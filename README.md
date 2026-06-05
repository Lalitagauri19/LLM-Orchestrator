# LLM Orchestrator

A lightweight, fully grounded research assistant that coordinates multi-step
web research and produces cited, traceable answers — powered by a Groq LLM (such as LLaMA 3.1 or LLaMA 3.3) and public web sources.

Zero complex dependencies; designed to be fast, accurate, and completely transparent.

![LLM Orchestrator Execution Demo](assets/demo.png)

---

## Quick start (single command)

```bash
# Set your Groq API key
export GROQ_API_KEY=gsk_...

# Run a query
python main.py "What are the health benefits of drinking green tea?"
```

---

## Setup

### Requirements

| Requirement | Version |
|---|---|
| Python | ≥ 3.9 |
| pip packages | `groq`, `python-dotenv` |
| LLM API key | Groq API Key |

### 1. Enter the project and install requirements

Ensure you are inside the project directory and have your virtual environment active, then install the dependencies:

```bash
pip install -r requirements.txt
```

### 2. Set environment variables

Create a `.env` file in the root directory:

```env
GROQ_API_KEY=your_groq_api_key_here
# Optional: override default model name
GROQ_MODEL=llama-3.1-8b-instant
```

| Variable | Required | Default | Description |
|---|---|---|---|
| `GROQ_API_KEY` | **Yes** | — | Your Groq API key |
| `GROQ_MODEL` | No | `llama-3.3-70b-versatile` | Model name override (e.g. `llama-3.1-8b-instant`) |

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
python main.py "What caused the 2023 banking crisis and which banks failed?"
```

### Expected shape of output

```
------------------------------------------------------------------------
  LLM Orchestrator  —  What caused the 2023 banking crisis and which ba…
------------------------------------------------------------------------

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
| `llm_client.py` | Thin LLM API wrapper (Groq SDK) |
| `tracer.py` | Step timing and audit trail |
| `tools/search.py` | DuckDuckGo HTML search (Edge User-Agent / CAPTCHA bypass) |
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

## Design notes

**Why no complex dependencies?** The orchestrator is designed to run locally. Everything except LLM client API calls — HTTP, HTML parsing, TF-IDF, JSON — is powered by the Python standard library.

**Why DuckDuckGo?** Free, no API key, reasonable quality.

**Why TF-IDF instead of embeddings?** Embeddings need an embedding model or API call. TF-IDF is instant, local, deterministic, and highly effective for selecting query-relevant chunks from a small in-session store.

**Parallelism:** Searches and page fetches run in `ThreadPoolExecutor` pools. The LLM calls (plan → synthesise → quality) are sequential because each depends on the outputs of the previous step.
