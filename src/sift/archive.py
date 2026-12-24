"""The committed archive: one digest file and one items file per published week.

This is both the pipeline's memory (which URLs were already considered) and the
site's data. A published week always has both files. Anything unreadable raises
instead of being skipped, because a silently forgotten week would be re-ranked,
paid for and published twice.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

from sift.weeks import week_end

_WEEK_RE = re.compile(r"\d{4}-\d{2}")


class ArchiveError(RuntimeError):
    """An archive file is missing or unreadable."""


@dataclass(frozen=True)
class ItemRecord:
    """One item the week considered. ``story`` is the 1-based rank of the story
    it joined, or None if it fell through."""

    title: str
    url: str
    source: str
    published: str | None
    cluster: int | None
    story: int | None


@dataclass(frozen=True)
class WeekItems:
    """Everything one week considered. Counts are None where never recorded."""

    week: str
    items: tuple[ItemRecord, ...]
    fetched: int | None = None
    seen: int | None = None
    stale: int | None = None


def _digest_path(archive: Path, week: str) -> Path:
    return archive / "digests" / f"{week}.json"


def _items_path(archive: Path, week: str) -> Path:
    return archive / "digests" / "items" / f"{week}.json"


def published_weeks(archive: Path) -> list[str]:
    """Every published week id, newest first."""
    stems = (path.stem for path in (archive / "digests").glob("*.json"))
    return sorted((stem for stem in stems if _WEEK_RE.fullmatch(stem)), reverse=True)


def load_digest(archive: Path, week: str) -> dict:
    path = _digest_path(archive, week)
    digest = _read_json(path)
    if not isinstance(digest.get("stories"), list):
        raise ArchiveError(f"{path} has no stories list")
    return digest


def load_items(archive: Path, week: str) -> WeekItems | None:
    """The week's considered items, or None if the week has no items file."""
    path = _items_path(archive, week)
    if not path.exists():
        return None
    raw = _read_json(path)
    try:
        items = tuple(ItemRecord(**item) for item in raw.pop("items"))
        loaded = WeekItems(items=items, **raw)
    except (KeyError, TypeError) as exc:
        raise ArchiveError(f"{path} does not match the items format: {exc}") from exc
    if loaded.week != week:
        raise ArchiveError(f"{path} is for week {loaded.week}")
    if not all(isinstance(text, str) for item in items for text in (item.title, item.url)):
        raise ArchiveError(f"{path} has an item without a title or URL")
    return loaded


def write_week(archive: Path, digest: dict, items: WeekItems) -> None:
    """Publish a week. The digest goes last: its presence marks the week done."""
    if digest["week"] != items.week:
        raise ValueError(f"digest is for {digest['week']}, items are for {items.week}")
    _write_json(_items_path(archive, items.week), asdict(items))
    _write_json(_digest_path(archive, items.week), digest)


def _attempts_path(archive: Path, week: str) -> Path:
    return archive / "attempts" / f"{week}.json"


def attempts(archive: Path, week: str) -> list[dict]:
    """Every try at ranking ``week``, oldest first. ``status`` is one of:

    started    written before the API is called; still there if the run died
    failed     an answer was, or may have been, paid for, but nothing came of it
    unpaid     the API could not be reached or refused the request itself
    published  this try produced the issue
    """
    path = _attempts_path(archive, week)
    if not path.exists():
        return []
    tries = _read_json(path).get("attempts")
    if not isinstance(tries, list) or not all(isinstance(entry, dict) for entry in tries):
        raise ArchiveError(f"{path} has no list of attempts")
    return tries


def save_attempts(archive: Path, week: str, tries: list[dict]) -> None:
    _write_json(_attempts_path(archive, week), {"week": week, "attempts": tries})


def seen_urls(archive: Path, since: date) -> set[str]:
    """URLs considered by any week that ended on or after ``since``.

    Items files are read directly, so a week whose digest was deleted is still
    remembered."""
    published = set(published_weeks(archive))
    listed = {path.stem for path in (archive / "digests" / "items").glob("*.json")}
    urls: set[str] = set()
    for week in published | {stem for stem in listed if _WEEK_RE.fullmatch(stem)}:
        ending = week_end(week)
        if ending is None or ending < since:
            continue
        items = load_items(archive, week)
        if items is None:
            raise ArchiveError(f"{week} is published but has no items file")
        if not items.items:
            raise ArchiveError(f"The items file of {week} is empty")
        urls.update(item.url for item in items.items)
    return urls


def missing_weeks(archive: Path) -> list[str]:
    """Weeks with no issue between the first and the latest one, oldest first."""
    weeks = published_weeks(archive)
    ends = [ending for week in weeks if (ending := week_end(week))]
    if not ends:
        return []
    missing = []
    current = min(ends)
    while current < max(ends):
        year, number, _ = current.isocalendar()
        week = f"{year}-{number:02d}"
        if week not in weeks:
            missing.append(week)
        current += timedelta(days=7)
    return missing


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ArchiveError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ArchiveError(f"{path} is not a JSON object")
    return data


def _write_json(path: Path, data: dict) -> None:
    """Write via a temporary file, so a crash never leaves half a week behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".json.tmp")
    partial.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(partial, path)
