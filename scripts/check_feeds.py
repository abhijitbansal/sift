"""Fetch every candidate feed once, in parallel, and report what this network can reach.

Run from a GitHub runner to learn which publishers block cloud servers. Needs no API key.
"""

from __future__ import annotations

import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import feedparser
import httpx

from sift.fetch import USER_AGENT

CANDIDATES = {
    "SemiAnalysis (new)": "https://newsletter.semianalysis.com/feed",
    "Karpathy (new)": "https://karpathy.bearblog.dev/feed/",
    "arXiv API": (
        "https://export.arxiv.org/api/query?search_query=cat:cs.AI"
        "&sortBy=submittedDate&sortOrder=descending&max_results=25"
    ),
    "Ford candidate: Ford Authority": "https://fordauthority.com/feed/",
    "Ford candidate: Electrek Ford": "https://electrek.co/guides/ford/feed/",
    "Ford candidate: TechCrunch transport": "https://techcrunch.com/category/transportation/feed/",
}


def probe(feed: tuple[str, str]) -> tuple[str, str, int, str]:
    name, url = feed
    try:
        response = httpx.get(
            url, timeout=25, follow_redirects=True, headers={"User-Agent": USER_AGENT}
        )
        entries = feedparser.parse(response.content).entries
        newest = (entries[0].get("published") or entries[0].get("updated") or "?") if entries else "-"
        return name, str(response.status_code), len(entries), newest
    except httpx.HTTPError as exc:
        return name, type(exc).__name__, 0, "-"


def main() -> int:
    config = tomllib.loads(Path("config.toml").read_text(encoding="utf-8"))
    feeds = [(f["name"], f["url"]) for f in config["feeds"] if "nitter" not in f["url"]]
    feeds += list(CANDIDATES.items())
    with ThreadPoolExecutor(max_workers=8) as pool:
        for name, status, count, newest in pool.map(probe, feeds):
            print(f"{name:38} {status:>16} {count:>5}  {newest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
