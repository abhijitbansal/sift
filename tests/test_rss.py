"""The RSS feed of issues."""

import feedparser
from site_fixtures import build, make_cfg, read, seed_week, story

from sift import rss


def parse(root):
    parsed = feedparser.parse(rss.feed(root, make_cfg()).encode("utf-8"))
    assert not parsed.bozo, parsed.get("bozo_exception")
    return parsed


def test_one_item_per_issue_newest_first_with_stable_guids(tmp_path):
    seed_week(tmp_path, "2026-26", stories=[story("First lead")])
    root = tmp_path / "archive"
    before = [e.id for e in parse(root).entries]

    seed_week(tmp_path, "2026-27", stories=[story("Next lead"), story("Also")])
    entries = parse(root).entries

    assert before == ["https://x.test/sift/digests/2026-26.html"]
    assert [e.id for e in entries] == ["https://x.test/sift/digests/2026-27.html", *before]
    assert entries[0].title == "Week 2026-27: Next lead"
    assert entries[0].link == "https://x.test/sift/digests/2026-27.html"
    assert "2026-27.html#story-2" in entries[0].summary and "Also" in entries[0].summary


def test_dates_come_from_the_week_not_the_clock(tmp_path):
    root = seed_week(tmp_path, "2026-26")

    assert "Sun, 28 Jun 2026" in rss.feed(root, make_cfg())


def test_hostile_text_stays_text(tmp_path):
    root = seed_week(
        tmp_path,
        stories=[story("A </title><script>x</script> & b\x0b", summary="<img src=x>")],
    )

    entry = parse(root).entries[0]

    assert entry.title == "Week 2026-26: A </title><script>x</script> & b"
    assert "<img" not in entry.summary and "<script" not in entry.summary


def test_an_empty_archive_is_still_a_valid_feed(tmp_path):
    assert parse(tmp_path / "archive").entries == []


def test_the_feed_is_published_and_discoverable(tmp_path):
    seed_week(tmp_path)

    out = build(tmp_path)

    assert read(out, "feed.xml").startswith('<?xml version="1.0" encoding="utf-8"?>')
    assert 'type="application/rss+xml"' in read(out, "index.html")
    assert 'href="../feed.xml"' in read(out, "digests/index.html")
