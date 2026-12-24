"""Unit tests for feed entry normalization."""

from datetime import datetime, timezone

import feedparser
import httpx
import pytest

from sift import fetch
from sift.config import Feed
from sift.fetch import SUMMARY_MAX_CHARS, parse_entry, strip_html

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Sample Feed</title>
<item>
  <title>Big &amp;amp; Important &lt;b&gt;News&lt;/b&gt;</title>
  <link>https://example.com/story</link>
  <pubDate>Mon, 08 Jun 2026 12:00:00 GMT</pubDate>
  <description>&lt;p&gt;A &lt;em&gt;summary&lt;/em&gt; with   markup.&lt;/p&gt;</description>
</item>
<item>
  <title>No Link Item</title>
</item>
</channel></rss>
"""


def test_strip_html_removes_tags_and_collapses_whitespace():
    assert strip_html("<p>Hello   <b>world</b></p>") == "Hello world"


def test_strip_html_unescapes_entities():
    assert strip_html("A &amp; B") == "A & B"


def test_parse_entry_normalizes_real_feed_entry():
    # Arrange
    parsed = feedparser.parse(SAMPLE_RSS)
    entry = parsed.entries[0]

    # Act
    item = parse_entry(entry, source="Sample Feed")

    # Assert
    assert item is not None
    assert item.title == "Big & Important News"
    assert item.url == "https://example.com/story"
    assert item.source == "Sample Feed"
    assert item.published == datetime(2026, 6, 8, 12, 0, 0, tzinfo=timezone.utc)
    assert item.summary == "A summary with markup."


def test_parse_entry_returns_none_when_link_missing():
    parsed = feedparser.parse(SAMPLE_RSS)
    entry = parsed.entries[1]

    assert parse_entry(entry, source="Sample Feed") is None


def test_parse_entry_returns_none_when_title_missing():
    assert parse_entry({"link": "https://example.com/x"}, source="Feed") is None


def test_parse_entry_handles_missing_dates():
    item = parse_entry({"title": "Undated", "link": "https://example.com/u"}, source="Feed")

    assert item is not None
    assert item.published is None


def test_fetch_all_reports_per_feed_results(monkeypatch):
    from sift import fetch
    from sift.config import Feed

    feeds = (Feed("Good", "https://good"), Feed("Dead", "https://dead"))

    def fake_feed(client, feed):
        if feed.name == "Dead":
            raise RuntimeError("boom")
        return [fetch.Item("t", "https://good/1", "Good", None, "")]

    monkeypatch.setattr(fetch, "fetch_feed", fake_feed)

    items, results = fetch.fetch_all(feeds)

    assert len(items) == 1
    assert results[0] == fetch.FeedResult("Good", "https://good", 1, ok=True)
    assert results[1].name == "Dead"
    assert results[1].ok is False
    assert results[1].count == 0


def test_parse_entry_drops_javascript_scheme_link():
    entry = {"title": "Evil", "link": "javascript:alert(document.cookie)"}

    assert parse_entry(entry, source="Feed") is None


def test_parse_entry_keeps_http_link():
    item = parse_entry({"title": "Ok", "link": "https://example.com/x"}, source="Feed")

    assert item is not None and item.url == "https://example.com/x"


def test_fetch_url_rejects_unsafe_target():
    from sift import fetch

    with pytest.raises(fetch.UnsafeURLError):
        fetch._fetch_url(None, "http://127.0.0.1/feed")


def test_fetch_url_follows_safe_redirect(monkeypatch):
    from sift import fetch, urls

    monkeypatch.setattr(urls, "is_safe_fetch_target", lambda u: True)
    calls = []
    final = type("R", (), {"is_redirect": False, "next_request": None})()

    class FakeClient:
        def get(self, url):
            calls.append(url)
            if len(calls) == 1:
                nxt = type("Q", (), {"url": "https://example.com/final"})()
                return type("R", (), {"is_redirect": True, "next_request": nxt})()
            return final

    result = fetch._fetch_url(FakeClient(), "https://example.com/start")

    assert result is final
    assert calls == ["https://example.com/start", "https://example.com/final"]


def test_fetch_url_rejects_redirect_to_internal_host(monkeypatch):
    from sift import fetch, urls

    monkeypatch.setattr(
        urls, "is_safe_fetch_target", lambda u: "169.254" not in u
    )

    class FakeClient:
        def get(self, url):
            nxt = type("Q", (), {"url": "http://169.254.169.254/"})()
            return type("R", (), {"is_redirect": True, "next_request": nxt})()

    with pytest.raises(fetch.UnsafeURLError):
        fetch._fetch_url(FakeClient(), "https://example.com/start")


def test_parse_entry_truncates_long_summaries():
    entry = {
        "title": "Long",
        "link": "https://example.com/long",
        "summary": "x" * (SUMMARY_MAX_CHARS * 2),
    }

    item = parse_entry(entry, source="Feed")

    assert item is not None
    assert len(item.summary) == SUMMARY_MAX_CHARS


def _item(title, published=None, summary="", url=None):
    from sift.fetch import Item

    return Item(title, url or f"https://x.test/{abs(hash(title))}", "F", published, summary)


def _scan(monkeypatch, feed, items):
    from sift import fetch

    monkeypatch.setattr(fetch, "fetch_feed", lambda client, f: list(items))
    return fetch.fetch_all((feed,))


def test_include_keeps_whole_word_matches_in_title_or_summary_any_case(monkeypatch):
    from sift.config import Feed

    feed = Feed("F", "https://f", include=("AI", "self-driving"))
    items = [
        _item("Ford ai push"),
        _item("Plant news", summary="A Self-Driving trial starts."),
        _item("CEO said the maintenance rail is fine"),
    ]

    kept, results = _scan(monkeypatch, feed, items)

    assert [i.title for i in kept] == ["Ford ai push", "Plant news"]
    assert results[0].count == 2


def test_max_items_keeps_the_newest_after_include(monkeypatch):
    from sift.config import Feed

    day = lambda n: datetime(2026, 12, n, tzinfo=timezone.utc)  # noqa: E731
    feed = Feed("F", "https://f", max_items=2, include=("AI",))
    items = [
        _item("AI old", day(1)),
        _item("AI undated"),
        _item("unrelated", day(20)),
        _item("AI newest", day(9)),
        _item("AI mid", day(5)),
    ]

    kept, results = _scan(monkeypatch, feed, items)

    assert [i.title for i in kept] == ["AI newest", "AI mid"]
    assert results[0].count == 2


@pytest.mark.parametrize("age_days, live", [(1, True), (44, True), (46, False)])
def test_feed_is_live_only_if_it_published_within_45_days(monkeypatch, age_days, live):
    from datetime import timedelta

    from sift.config import Feed

    newest = datetime.now(timezone.utc) - timedelta(days=age_days)
    items = [_item("old", newest - timedelta(days=300)), _item("new", newest)]

    _, results = _scan(monkeypatch, Feed("F", "https://f"), items)

    assert results[0].newest == newest
    assert results[0].live is live


def test_liveness_counts_items_the_include_filter_drops(monkeypatch):
    from sift.config import Feed

    newest = datetime.now(timezone.utc)
    kept, results = _scan(
        monkeypatch, Feed("F", "https://f", include=("AI",)), [_item("nothing here", newest)]
    )

    assert kept == []
    assert (results[0].count, results[0].newest, results[0].live) == (0, newest, True)


def test_undated_and_failed_feeds_are_not_live(monkeypatch):
    from sift import fetch
    from sift.config import Feed

    _, results = _scan(monkeypatch, Feed("F", "https://f"), [_item("undated")])
    assert (results[0].newest, results[0].live) == (None, False)

    def boom(client, feed):
        raise RuntimeError("down")

    monkeypatch.setattr(fetch, "fetch_feed", boom)
    _, results = fetch.fetch_all((Feed("F", "https://f"),))
    assert (results[0].ok, results[0].newest, results[0].live) == (False, None, False)


@pytest.mark.parametrize(
    "link",
    [
        "http://arxiv.org/abs/2612.01234v1",
        "https://arxiv.org/abs/2612.01234",
        "http://export.arxiv.org/abs/2612.01234v3",
    ],
)
def test_arxiv_links_are_canonical_so_the_seen_check_matches_old_history(link):
    item = parse_entry({"title": "Paper", "link": link}, source="arXiv")

    assert item.url == "https://arxiv.org/abs/2612.01234"


@pytest.fixture
def no_dns(monkeypatch):
    monkeypatch.setattr(fetch, "is_safe_fetch_target", lambda url: True)


def _transport(pages: dict[str, httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda r: pages[str(r.url)]))


def _rss(*links: str) -> httpx.Response:
    entries = "".join(f"<item><title>T</title><link>{link}</link></item>" for link in links)
    return httpx.Response(200, text=f"<rss version='2.0'><channel>{entries}</channel></rss>")


def test_a_paged_feed_reads_every_page(no_dns):
    feed = Feed("Ford", "https://example.com/feed/", pages=3)
    client = _transport({
        "https://example.com/feed/": _rss("https://example.com/1"),
        "https://example.com/feed/?paged=2": _rss("https://example.com/2"),
        "https://example.com/feed/?paged=3": _rss("https://example.com/3"),
    })
    assert [item.url[-1] for item in fetch.fetch_feed(client, feed)] == ["1", "2", "3"]


def test_a_failed_later_page_keeps_the_earlier_ones(no_dns):
    feed = Feed("Ford", "https://example.com/feed/", pages=3)
    client = _transport({
        "https://example.com/feed/": _rss("https://example.com/1"),
        "https://example.com/feed/?paged=2": httpx.Response(404),
    })
    assert len(fetch.fetch_feed(client, feed)) == 1


def test_papers_come_most_upvoted_first_and_link_to_arxiv(no_dns):
    def paper(number: int, upvotes: int) -> dict:
        return {"paper": {
            "id": f"2612.0000{number}", "title": f"Paper {number}", "summary": "About agents.",
            "upvotes": upvotes, "submittedOnDailyAt": "2026-12-21T00:00:00.000Z",
        }}

    feed = Feed("Papers", "https://huggingface.co/api/daily_papers", format="hf_papers", max_items=2)
    body = [paper(1, 5), paper(2, 90), {"paper": {"title": "no id"}}, paper(3, 40)]
    client = _transport({feed.url: httpx.Response(200, json=body)})
    items = fetch.select(fetch.fetch_feed(client, feed), feed)
    assert [item.url for item in items] == [
        "https://arxiv.org/abs/2612.00002", "https://arxiv.org/abs/2612.00003",
    ]
    assert items[0].published.isoformat() == "2026-12-21T00:00:00+00:00"
