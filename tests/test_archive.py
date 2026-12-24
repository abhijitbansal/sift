"""The committed archive: the pipeline's memory and the site's data."""

from __future__ import annotations

import json
from datetime import date

import pytest

from sift import archive
from sift.archive import ArchiveError, ItemRecord, WeekItems

PUBLISHED = [
    26, 27, 28, 29, 30, 32, 33, 34, 36, 39, 40, 41, 42, 44, 45, 46, 47, 48, 49, 50, 51,
]


def _item(url: str = "https://a.test/1", story: int | None = 1) -> ItemRecord:
    return ItemRecord("Title", url, "Feed", "2026-12-18T00:00:00+00:00", 0, story)


def _digest(week: str) -> dict:
    return {"week": week, "stories": []}


def _publish(root, *weeks: str) -> None:
    for week in weeks:
        items = WeekItems(week, (_item(f"https://a.test/{week}"),))
        archive.write_week(root, _digest(week), items)


def test_round_trip_keeps_items_and_counts(tmp_path):
    items = WeekItems("2026-51", (_item(), _item("https://a.test/2", None)), 2178, 2000, 76)
    archive.write_week(tmp_path, _digest("2026-51"), items)
    assert archive.load_items(tmp_path, "2026-51") == items
    assert archive.load_digest(tmp_path, "2026-51") == _digest("2026-51")


def test_items_absent_is_none_not_an_error(tmp_path):
    assert archive.load_items(tmp_path, "2026-51") is None


def test_no_digest_appears_when_the_items_write_fails(tmp_path, monkeypatch):
    def fail(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(archive, "_write_json", fail)
    with pytest.raises(OSError):
        archive.write_week(tmp_path, _digest("2026-51"), WeekItems("2026-51", ()))
    assert archive.published_weeks(tmp_path) == []


def test_mismatched_weeks_are_refused(tmp_path):
    with pytest.raises(ValueError):
        archive.write_week(tmp_path, _digest("2026-50"), WeekItems("2026-51", ()))


def test_published_weeks_newest_first_without_reserved_files(tmp_path):
    _publish(tmp_path, "2026-53", "2027-01", "2026-52")
    for name in ("index", "latest"):
        (tmp_path / "digests" / f"{name}.json").write_text("{}")
    assert archive.published_weeks(tmp_path) == ["2027-01", "2026-53", "2026-52"]


def test_seen_urls_covers_weeks_ending_on_or_after_the_date(tmp_path):
    _publish(tmp_path, "2026-40", "2026-50", "2026-51")
    assert archive.seen_urls(tmp_path, date(2026, 12, 13)) == {
        "https://a.test/2026-50",
        "https://a.test/2026-51",
    }


@pytest.mark.parametrize("text", ["{", "[]", '{"week": "2026-51"}'])
def test_corrupt_items_stop_the_run_instead_of_forgetting(tmp_path, text):
    _publish(tmp_path, "2026-51")
    (tmp_path / "digests" / "items" / "2026-51.json").write_text(text)
    with pytest.raises(ArchiveError):
        archive.seen_urls(tmp_path, date(2026, 1, 1))


def test_published_week_without_items_stops_the_run(tmp_path):
    _publish(tmp_path, "2026-51")
    (tmp_path / "digests" / "items" / "2026-51.json").unlink()
    with pytest.raises(ArchiveError):
        archive.seen_urls(tmp_path, date(2026, 1, 1))


def test_missing_weeks_finds_the_real_gaps(tmp_path):
    _publish(tmp_path, *(f"2026-{n}" for n in PUBLISHED))
    assert archive.missing_weeks(tmp_path) == [
        "2026-31", "2026-35", "2026-37", "2026-38", "2026-43",
    ]


def test_missing_weeks_crosses_a_53_week_year(tmp_path):
    _publish(tmp_path, "2026-52", "2027-01")
    assert archive.missing_weeks(tmp_path) == ["2026-53"]


def test_missing_weeks_on_an_empty_archive(tmp_path):
    assert archive.missing_weeks(tmp_path) == []


def test_files_are_stable_json_with_a_trailing_newline(tmp_path):
    _publish(tmp_path, "2026-51")
    text = (tmp_path / "digests" / "items" / "2026-51.json").read_text()
    assert text.endswith("}\n")
    assert json.loads(text)["items"][0]["story"] == 1


@pytest.mark.parametrize(
    "raw",
    [
        {"week": "2026-01", "items": []},
        {"week": "2026-51", "items": [dict.fromkeys(
            ("title", "url", "source", "published", "cluster", "story"))]},
    ],
)
def test_items_that_would_blank_the_memory_are_refused(tmp_path, raw):
    path = tmp_path / "digests" / "items" / "2026-51.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(archive.ArchiveError):
        archive.load_items(tmp_path, "2026-51")


def test_a_week_is_remembered_after_its_digest_is_deleted(tmp_path):
    record = ItemRecord("t", "https://e.com/1", "s", None, 0, None)
    archive.write_week(tmp_path, {"week": "2026-51", "stories": []}, WeekItems("2026-51", (record,)))
    (tmp_path / "digests" / "2026-51.json").unlink()
    assert archive.seen_urls(tmp_path, date(2026, 12, 1)) == {"https://e.com/1"}


def test_an_empty_items_file_stops_the_run(tmp_path):
    archive.write_week(tmp_path, {"week": "2026-51", "stories": []}, WeekItems("2026-51", ()))
    with pytest.raises(ArchiveError):
        archive.seen_urls(tmp_path, date(2026, 12, 1))
