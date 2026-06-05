#!/usr/bin/env python3
"""
main.py — CLI entry point for the LLM Orchestrator.

Usage:
    python main.py "your question here"
    python main.py "your question here" --json
    python main.py "your question here" --no-trace
"""

from __future__ import annotations

import argparse
import json
import sys
# Ensure UTF-8 output on Windows
sys.stdout.reconfigure(encoding='utf-8')
import textwrap
import time

from orchestrator import run


# ── ANSI colours (auto-disabled when stdout is not a TTY) ──────────
def _is_tty() -> bool:
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


BOLD  = "\033[1m"  if _is_tty() else ""
DIM   = "\033[2m"  if _is_tty() else ""
GREEN = "\033[32m" if _is_tty() else ""
YELLOW= "\033[33m" if _is_tty() else ""
RED   = "\033[31m" if _is_tty() else ""
CYAN  = "\033[36m" if _is_tty() else ""
RESET = "\033[0m"  if _is_tty() else ""


def _confidence_colour(level: str) -> str:
    return {
        "high":   GREEN,
        "medium": YELLOW,
        "low":    RED,
    }.get(level, "")


def _print_human(result, query: str, elapsed: float, show_trace: bool) -> None:
    w = 72  # wrap width

    print(f"\n{'-' * w}")
    print(f"{BOLD}  LLM Orchestrator{RESET}  —  {DIM}{query[:60]}{RESET}")
    print(f"{'-' * w}")

    # ── Answer ──────────────────────────────────────────────────────
    print(f"\n{BOLD}Answer{RESET}\n")
    for line in result.answer.split("\n"):
        if line.startswith("#"):
            print(f"{CYAN}{line}{RESET}")
        else:
            wrapped = textwrap.fill(line, width=w) if line.strip() else ""
            print(wrapped)

    # ── Confidence & caveats ────────────────────────────────────────
    cc = _confidence_colour(result.confidence)
    print(f"\n{BOLD}Confidence:{RESET} {cc}{result.confidence.upper()}{RESET}")
    if result.caveats:
        print(f"\n{BOLD}Caveats{RESET}")
        for caveat in result.caveats:
            print(f"  {YELLOW}⚠{RESET}  {caveat}")

    # ── Sources ─────────────────────────────────────────────────────
    cited = [s for s in result.sources if s["used_in_synthesis"]]
    other = [s for s in result.sources if not s["used_in_synthesis"]]

    print(f"\n{BOLD}Sources used in answer ({len(cited)}){RESET}")
    if cited:
        for s in cited:
            print(f"  {GREEN}●{RESET} {s['title']}")
            print(f"    {DIM}{s['url']}{RESET}")
    else:
        print(f"  {DIM}(none explicitly cited){RESET}")

    if other:
        print(f"\n{BOLD}Additional sources consulted ({len(other)}){RESET}")
        for s in other[:5]:
            print(f"  {DIM}· {s['url']}{RESET}")
        if len(other) > 5:
            print(f"  {DIM}  … and {len(other) - 5} more{RESET}")

    # ── Trace ───────────────────────────────────────────────────────
    if show_trace:
        print(result.trace_pretty)

    print(f"\n{DIM}Completed in {elapsed:.1f}s{RESET}\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="LLM Orchestrator — grounded answers from public web sources"
    )
    parser.add_argument("query", help="The question or topic to research")
    parser.add_argument(
        "--json", action="store_true", dest="as_json",
        help="Output raw JSON (useful for piping)"
    )
    parser.add_argument(
        "--no-trace", action="store_true",
        help="Suppress the execution trace in human-readable output"
    )
    args = parser.parse_args()

    query = args.query.strip()
    if not query:
        print("Error: query cannot be empty.", file=sys.stderr)
        sys.exit(1)

    print(f"{DIM}Running orchestrator …{RESET}", file=sys.stderr)
    t0 = time.time()
    result = run(query)
    elapsed = time.time() - t0

    if args.as_json:
        payload = {
            "query": query,
            "answer": result.answer,
            "confidence": result.confidence,
            "caveats": result.caveats,
            "sources": result.sources,
            "trace": result.trace,
            "elapsed_s": round(elapsed, 2),
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        _print_human(result, query, elapsed, show_trace=not args.no_trace)


if __name__ == "__main__":
    main()
