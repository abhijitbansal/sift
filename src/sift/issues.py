"""The archive as the site reads it: checked, cleaned weeks, newest first.

Every page is built from this one list. A week that cannot be read or has the
wrong shape is logged and left out of all of them at once, so nothing links to a
file that was never written. Text from feeds is stripped of characters that
cannot be encoded or put in XML; escaping still happens at each sink.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path

from sift import archive
from sift.weeks import week_end

log = logging.getLogger("sift.site")

_UNPRINTABLE = re.compile(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


@dataclass(frozen=True)
class StoryRef:
    """One published story. ``rank`` is its 1-based place in its week."""

    week: str
    rank: int
    title: str
    summary: str
    rationale: str
    category: str
    score: int
    needs_verification: bool
    links: tuple[dict, ...]
    continues: str | None

    @property
    def ref(self) -> str:
        """The id other stories use to say they continue this one."""
        return f"{self.week}#{self.rank}"


@dataclass(frozen=True)
class Issue:
    week: str
    digest: dict  # cleaned, and safe to hand to render.render_html
    stories: tuple[StoryRef, ...]
    cost_usd: float | None

    @property
    def lead(self) -> str:
        return self.stories[0].title if self.stories else ""


def clean_text(value: object) -> str:
    return _UNPRINTABLE.sub("", value) if isinstance(value, str) else ""


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _link(raw: object) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("a link is not an object")
    return {"url": clean_text(raw.get("url")), "source": clean_text(raw.get("source"))}


def _story(raw: object) -> dict:
    """One story with every field render and the site pages read."""
    if not isinstance(raw, dict) or not clean_text(raw.get("title")):
        raise ValueError("a story has no title")
    links = raw.get("links", [])
    if not isinstance(links, list):
        raise ValueError("a story's links are not a list")
    return {
        **raw,
        "title": clean_text(raw["title"]),
        "summary": clean_text(raw.get("summary")),
        "rationale": clean_text(raw.get("rationale")),
        "category": clean_text(raw.get("category")),
        "score": int(_number(raw.get("score")) or 0),
        "needs_verification": bool(raw.get("needs_verification")),
        "links": [_link(link) for link in links],
    }


def _source(raw: object) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("a scanned source is not an object")
    return {
        **raw,
        "name": clean_text(raw.get("name")),
        "count": int(_number(raw.get("count")) or 0),
        "ok": bool(raw.get("ok")),
    }


def _cost(digest: dict) -> float | None:
    run = digest.get("run")
    from_run = _number(run.get("cost_usd")) if isinstance(run, dict) else None
    return from_run if from_run is not None else _number(digest.get("cost_usd"))


def parse_issue(week: str, digest: dict) -> Issue:
    """Check and clean one week's digest. Raises ValueError on a wrong shape."""
    if week_end(week) is None:
        raise ValueError("not an ISO week")
    stories = [_story(raw) for raw in digest["stories"]]
    cost = _cost(digest)
    clean = {**digest, "week": week, "stories": stories, "cost_usd": cost}
    if isinstance(digest.get("sources_scanned"), list):
        clean["sources_scanned"] = [_source(raw) for raw in digest["sources_scanned"]]
    else:
        clean.pop("sources_scanned", None)
    refs = tuple(
        StoryRef(
            week=week,
            rank=rank,
            title=s["title"],
            summary=s["summary"],
            rationale=s["rationale"],
            category=s["category"],
            score=s["score"],
            needs_verification=s["needs_verification"],
            links=tuple(s["links"]),
            continues=s["continues"] if isinstance(s.get("continues"), str) else None,
        )
        for rank, s in enumerate(stories, start=1)
    )
    return Issue(week=week, digest=clean, stories=refs, cost_usd=cost)


def load_issues(root: Path) -> list[Issue]:
    """Every usable published week, newest first."""
    loaded = []
    for week in archive.published_weeks(root):
        try:
            loaded.append(parse_issue(week, archive.load_digest(root, week)))
        except (archive.ArchiveError, ValueError) as exc:
            log.warning("Leaving week %s out of the site: %s", week, exc)
    return loaded


def load_week_items(root: Path, week: str) -> archive.WeekItems | None:
    """A week's considered items, or None if it has none that can be read."""
    try:
        return archive.load_items(root, week)
    except archive.ArchiveError as exc:
        log.warning("Leaving the items of week %s out of the site: %s", week, exc)
        return None
