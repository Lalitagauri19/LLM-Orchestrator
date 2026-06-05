"""
tools/scraper.py — Fetch a URL and return clean plain text.

Strips scripts, styles, nav, footer etc. and returns up to `max_chars`
of the most content-rich part of the page.
Falls back gracefully on timeouts, encoding errors, or non-HTML content.
"""

from __future__ import annotations

import re
import urllib.request
from typing import Optional

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}

_NOISE_TAGS = re.compile(
    r"<(script|style|nav|footer|header|aside|noscript|figure|svg|button|form)"
    r"[^>]*>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
_TAG = re.compile(r"<[^>]+>")
_MULTI_BLANK = re.compile(r"\n{3,}")
_MAX_CHARS = 4_000   # roughly 1k tokens — enough context without blowing the prompt


def fetch(url: str, max_chars: int = _MAX_CHARS) -> Optional[str]:
    """
    Fetch `url` and return cleaned text, or None on failure.
    Silently swallows exceptions so the orchestrator can continue.
    """
    try:
        req = urllib.request.Request(url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=12) as resp:
            content_type = resp.headers.get("Content-Type", "")
            if "html" not in content_type and "text" not in content_type:
                return None
            raw = resp.read(200_000)          # cap at 200 kB
        html = raw.decode("utf-8", errors="replace")
        return _clean(html, max_chars)
    except Exception as exc:
        print(f"[scraper] WARNING: could not fetch {url} ({exc})")
        return None


def _clean(html: str, max_chars: int) -> str:
    # 1. Remove noisy blocks
    html = _NOISE_TAGS.sub(" ", html)
    # 2. Prefer <main> or <article> if present
    for tag in ("main", "article"):
        m = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", html, re.DOTALL | re.IGNORECASE)
        if m:
            html = m.group(1)
            break
    # 3. Strip remaining tags
    text = _TAG.sub(" ", html)
    # 4. Decode common entities
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"&quot;", '"', text)
    text = re.sub(r"&#x27;", "'", text)
    text = re.sub(r"&nbsp;", " ", text)
    # 5. Collapse whitespace
    text = re.sub(r"[ \t]+", " ", text)
    text = _MULTI_BLANK.sub("\n\n", text)
    text = text.strip()
    return text[:max_chars]
