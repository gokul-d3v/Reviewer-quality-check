"""Verify AI-cited evidence against the real transcript. Unverifiable evidence is never shown as fact."""
import re
import unicodedata

WINDOW = 15.0  # seconds of tolerance around the cited timestamp


def _tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.findall(r"\w+", text, flags=re.UNICODE)


def verify_quote(segments: list[dict], timestamp: float, quote: str, min_overlap: float = 0.7) -> bool:
    q = _tokens(quote)
    if len(q) < 2:
        return False
    window = " ".join(
        s["text"] for s in segments
        if s["end"] >= timestamp - WINDOW and s["start"] <= timestamp + WINDOW
    )
    pool = set(_tokens(window))
    if not pool:
        return False
    hits = sum(1 for t in q if t in pool)
    return hits / len(q) >= min_overlap


def fmt_ts(sec: float) -> str:
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
