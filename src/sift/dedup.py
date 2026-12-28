"""Cheap local dedup: cluster near-duplicate items by normalized-title similarity."""

from __future__ import annotations

import difflib
import re
import unicodedata

from sift.fetch import Item

TITLE_SIMILARITY_THRESHOLD = 0.85

_WS_RE = re.compile(r"\s+")


def normalize_title(title: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    title = unicodedata.normalize("NFC", title.lower())
    # Combining marks carry meaning in many scripts; punctuation separates words.
    cleaned = "".join(
        char if char.isalnum() or unicodedata.category(char).startswith("M") else " "
        for char in title
    )
    return _WS_RE.sub(" ", cleaned).strip()


def titles_similar(a: str, b: str, threshold: float = TITLE_SIMILARITY_THRESHOLD) -> bool:
    a_normalized, b_normalized = normalize_title(a), normalize_title(b)
    if not any(char.isalnum() for char in a_normalized) or not any(
        char.isalnum() for char in b_normalized
    ):
        return False
    ratio = difflib.SequenceMatcher(None, a_normalized, b_normalized).ratio()
    return ratio >= threshold


def cluster_items(items: list[Item]) -> list[list[Item]]:
    """Greedy clustering: each item joins the first cluster whose representative
    (first) item has a similar title; otherwise it starts a new cluster."""
    clusters: list[list[Item]] = []
    for item in items:
        for cluster in clusters:
            if titles_similar(item.title, cluster[0].title):
                cluster.append(item)
                break
        else:
            clusters.append([item])
    return clusters
