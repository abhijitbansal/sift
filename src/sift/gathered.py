"""One week's fetch, ready to rank: what the feeds gave and what was dropped.

It can be saved to a file, so the job that reads public feeds and the job that
holds the API key can be different ones.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from sift.fetch import FeedResult, Item
from sift.urls import is_http_url
from sift.weeks import week_end


@dataclass(frozen=True)
class Gathered:
    week: str
    clusters: list[list[Item]]
    feed_results: list[FeedResult]
    fetched: int
    seen: int
    stale: int


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _date(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def save(gathered: Gathered, path: Path) -> None:
    data = asdict(gathered)
    for item in (item for cluster in data["clusters"] for item in cluster):
        item["published"] = _iso(item["published"])
    for result in data["feed_results"]:
        result["newest"] = _iso(result["newest"])
    path.write_text(json.dumps(data), encoding="utf-8")


def load(path: Path) -> Gathered:
    """Read what ``save`` wrote. Raises ValueError on a bad week or link: the file
    comes from the job that parses public feeds."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not re.fullmatch(r"\d{4}-\d{2}", data["week"]) or week_end(data["week"]) is None:
        raise ValueError(f"{path} is for no real week: {data['week']!r}")
    if not all(is_http_url(item["url"]) for cluster in data["clusters"] for item in cluster):
        raise ValueError(f"{path} has a link that is not http(s)")
    data["clusters"] = [
        [Item(**{**item, "published": _date(item["published"])}) for item in cluster]
        for cluster in data["clusters"]
    ]
    data["feed_results"] = [
        FeedResult(**{**result, "newest": _date(result["newest"])})
        for result in data["feed_results"]
    ]
    return Gathered(**data)
