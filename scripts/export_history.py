"""One-off: turn the old SQLite history and published digests into the archive.

usage: uv run python scripts/export_history.py <publishing-clone> <archive-dir>

Reads the database read-only and changes nothing in the publishing clone. Weeks
already in the archive are left alone, so it is safe to run again.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from sift import archive
from sift.archive import ItemRecord, WeekItems


def _story_by_url(digest: dict) -> dict[str, int]:
    return {
        link["url"]: rank
        for rank, story in enumerate(digest["stories"], start=1)
        for link in story["links"]
    }


def export(clone: Path, out: Path) -> None:
    db = sqlite3.connect(f"file:{clone / 'sift.db'}?mode=ro", uri=True)
    runs = db.execute(
        "SELECT week, model, input_tokens, output_tokens, cost_usd FROM digests ORDER BY week"
    ).fetchall()
    total = 0
    unmatched = 0
    done = set(archive.published_weeks(out))
    runs = [run for run in runs if run[0] not in done]
    for week, model, tokens_in, tokens_out, cost in runs:
        path = clone / "docs" / "digests" / f"{week}.json"
        digest = json.loads(path.read_text(encoding="utf-8"))
        ranks = _story_by_url(digest)
        rows = db.execute(
            "SELECT title, url, source, published FROM items WHERE digest_week = ?"
            " ORDER BY published, url",
            (week,),
        ).fetchall()
        items = tuple(ItemRecord(*row, None, ranks.get(row[1])) for row in rows)
        unmatched += len(ranks.keys() - {item.url for item in items})
        digest["cost_usd"] = round(cost, 4)
        digest["run"] = {
            "model": model,
            "fallback": False,
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "cost_usd": round(cost, 6),
        }
        archive.write_week(out, digest, WeekItems(week, items))
        total += len(items)
    print(f"{len(runs)} weeks, {total} items, {unmatched} story links with no item")
    print("missing weeks:", ", ".join(archive.missing_weeks(out)))


if __name__ == "__main__":
    export(Path(sys.argv[1]), Path(sys.argv[2]))
