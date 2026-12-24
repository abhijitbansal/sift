"""The fields build_digest records for the archive."""

from datetime import datetime, timezone

from sift import render
from sift.fetch import FeedResult, Item

CLUSTERS = [[Item("A", "https://a", "Feed A", None, "")]]
STORY = {
    "cluster_ids": [0], "title": "X", "category": "tooling", "score": 5,
    "rationale": "because", "summary": "One. Two.", "needs_verification": False,
}


def test_every_story_has_a_continues_field():
    stories = [STORY, STORY | {"continues": "2026-50#3"}]

    digest = render.build_digest("2026-51", stories, CLUSTERS)

    assert [s["continues"] for s in digest["stories"]] == [None, "2026-50#3"]


def test_run_is_recorded_when_given():
    run = {"model": "m", "fallback": True, "cost_usd": None}

    assert render.build_digest("2026-51", [STORY], CLUSTERS, run=run)["run"] == run
    assert "run" not in render.build_digest("2026-51", [STORY], CLUSTERS)


def test_scanned_sources_say_whether_each_feed_is_live():
    newest = datetime(2026, 12, 20, 8, tzinfo=timezone.utc)
    results = [
        FeedResult("Feed A", "https://a", 3, ok=True, newest=newest, live=True),
        FeedResult("Dead", "https://d", 0, ok=False),
    ]

    digest = render.build_digest("2026-51", [STORY], CLUSTERS, results)

    assert digest["sources_scanned"] == [
        {"name": "Feed A", "count": 3, "ok": True, "live": True, "newest": newest.isoformat()},
        {"name": "Dead", "count": 0, "ok": False, "live": False, "newest": None},
    ]
