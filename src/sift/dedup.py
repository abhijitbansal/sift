"""Cheap local dedup: cluster near-duplicate items by normalized-title similarity."""

from __future__ import annotations

import difflib
import unicodedata

from sift.fetch import Item

TITLE_SIMILARITY_THRESHOLD = 0.85


def normalize_title(title: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace.

    Letters, marks and digits of every script stay: Hindi and Thai write vowels as marks.
    NFKC gives one spelling to accents and full-width letters that can be stored in two ways.
    """
    text = unicodedata.normalize("NFKC", title).lower()
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split())


def titles_similar(a: str, b: str, threshold: float = TITLE_SIMILARITY_THRESHOLD) -> bool:
    norm_a, norm_b = normalize_title(a), normalize_title(b)
    if not norm_a or not norm_b:  # nothing but punctuation: two empty strings would match
        return a.strip() == b.strip()
    # autojunk ignores every common letter once a title has 200 characters.
    matcher = difflib.SequenceMatcher(None, norm_a, norm_b, autojunk=False)
    # The quick ratios are upper bounds, so they rule out most pairs without the slow comparison.
    return (
        matcher.real_quick_ratio() >= threshold
        and matcher.quick_ratio() >= threshold
        and matcher.ratio() >= threshold
    )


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
