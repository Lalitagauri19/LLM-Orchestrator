"""
tools/search.py — Web search via DuckDuckGo (no API key required).

Returns a list of {title, url, snippet} dicts.
Falls back gracefully on network errors or parse failures.
"""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
from typing import Optional


_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
}

_MAX_RESULTS = 8


def search(query: str, max_results: int = _MAX_RESULTS) -> list[dict]:
    """
    Search DuckDuckGo and return up to `max_results` results.
    Each result: {"title": str, "url": str, "snippet": str}
    Returns [] on any failure — callers must handle an empty list.
    """
    try:
        encoded = urllib.parse.quote_plus(query)
        url = f"https://html.duckduckgo.com/html/?q={encoded}"
        req = urllib.request.Request(url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="replace")
        return _parse_ddg_html(html, max_results)
    except Exception as exc:
        print(f"[search] WARNING: DuckDuckGo query failed ({exc})")
        return []


def _parse_ddg_html(html: str, max_results: int) -> list[dict]:
    results: list[dict] = []

    # DuckDuckGo HTML result blocks live in <div class="result__body"> (or similar)
    # We'll use simple regex since we want zero extra dependencies.
    blocks = re.findall(
        r'<a[^>]+class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?'
        r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>',
        html,
        re.DOTALL,
    )

    for href, raw_title, raw_snippet in blocks:
        url = _resolve_redirect(href)
        title = _strip_tags(raw_title).strip()
        snippet = _strip_tags(raw_snippet).strip()
        if url and title:
            results.append({"title": title, "url": url, "snippet": snippet})
        if len(results) >= max_results:
            break

    # Fallback: try a looser pattern
    if not results:
        links = re.findall(r'href="(https?://[^"]+)"[^>]*class="result__url"', html)
        titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', html, re.DOTALL)
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, re.DOTALL)
        for url, raw_t, raw_s in zip(links, titles, snippets):
            results.append({
                "title": _strip_tags(raw_t).strip(),
                "url": url,
                "snippet": _strip_tags(raw_s).strip(),
            })
            if len(results) >= max_results:
                break

    return results


def _resolve_redirect(href: str) -> Optional[str]:
    """DuckDuckGo wraps URLs in //duckduckgo.com/l/?uddg=..."""
    if "uddg=" in href:
        m = re.search(r"uddg=([^&]+)", href)
        if m:
            return urllib.parse.unquote(m.group(1))
    if href.startswith("http"):
        return href
    return None


def _strip_tags(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"&quot;", '"', text)
    text = re.sub(r"&#x27;", "'", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text
