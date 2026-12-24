"""Unit tests for feed entry normalization."""

from datetime import datetime, timezone

import gzip
import threading
from time import monotonic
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


def test_fetch_url_follows_safe_redirect(no_dns):
    client = _transport({
        "https://example.com/start": httpx.Response(
            302, headers={"location": "https://example.com/final"}
        ),
        "https://example.com/final": httpx.Response(200, text="here"),
    })

    assert fetch._fetch_url(client, "https://example.com/start").content == b"here"


def test_fetch_url_rejects_redirect_to_internal_host(monkeypatch):
    monkeypatch.setattr(fetch, "is_safe_fetch_target", lambda url: "169.254" not in url)
    client = _transport({
        "https://example.com/start": httpx.Response(
            302, headers={"location": "http://169.254.169.254/"}
        ),
    })

    with pytest.raises(fetch.UnsafeURLError):
        fetch._fetch_url(client, "https://example.com/start")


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


def _unread(response: httpx.Response) -> httpx.Response:
    """The same response as it comes off a network: with its body still to read."""
    headers = {k: v for k, v in response.headers.items() if k != "content-length"}
    return httpx.Response(
        response.status_code, headers=headers, stream=httpx.ByteStream(response.content)
    )


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda request: _unread(handler(request))))


def _transport(pages: dict[str, httpx.Response]) -> httpx.Client:
    return _client(lambda request: pages[str(request.url)])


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
    client = _client(lambda request: httpx.Response(200, json=body))
    items = fetch.select(fetch.fetch_feed(client, feed), feed)
    assert [item.url for item in items] == [
        "https://arxiv.org/abs/2612.00002", "https://arxiv.org/abs/2612.00003",
    ]
    assert items[0].published.isoformat() == "2026-12-21T00:00:00+00:00"


def test_papers_cover_a_day_per_page(no_dns):
    days = []

    def handler(request):
        days.append(request.url.params["date"])
        return httpx.Response(200, json=[])

    feed = Feed("Papers", "https://huggingface.co/api/daily_papers", format="hf_papers", pages=7)
    fetch.fetch_feed(_client(handler), feed)
    assert len(set(days)) == 7


def test_one_malformed_paper_does_not_lose_the_others(no_dns):
    good = {"id": "2612.1", "title": "Good", "submittedOnDailyAt": "2026-12-21T00:00:00Z"}
    body = [{"paper": {**good, "submittedOnDailyAt": "soon"}}, {"paper": good}, "junk"]
    items = fetch._parse_papers(body, "Papers")
    assert [item.title for item in items] == ["Good"]


def test_an_unsafe_redirect_on_a_later_page_keeps_the_first(monkeypatch):
    monkeypatch.setattr(fetch, "is_safe_fetch_target", lambda url: "10.0.0.1" not in url)
    client = _transport({
        "https://example.com/feed/": _rss("https://example.com/1"),
        "https://example.com/feed/?paged=2": httpx.Response(
            302, headers={"location": "http://10.0.0.1/"}
        ),
    })
    feed = Feed("Ford", "https://example.com/feed/", pages=2)
    assert len(fetch.fetch_feed(client, feed)) == 1


def test_an_oversized_feed_is_refused(no_dns, monkeypatch):
    monkeypatch.setattr(fetch, "MAX_FEED_BYTES", 50)
    client = _transport({"https://example.com/feed/": _rss("https://example.com/1")})
    with pytest.raises(fetch.FeedTooSlowOrLarge):
        fetch.fetch_feed(client, Feed("F", "https://example.com/feed/"))


def test_a_feed_that_never_finishes_is_cut_off(no_dns, monkeypatch):
    clock = iter(range(0, 10_000, 40))
    monkeypatch.setattr(fetch, "monotonic", lambda: next(clock))

    class Drip(httpx.SyncByteStream):
        def __iter__(self):
            while True:
                yield b" "

    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, stream=Drip()))
    )
    with pytest.raises(fetch.FeedTooSlowOrLarge):
        fetch.fetch_feed(client, Feed("F", "https://example.com/feed/"))


def _gzipped(body: bytes, encoding: str = "gzip") -> httpx.Client:
    def handler(request):
        headers = {"content-encoding": encoding}
        return httpx.Response(200, headers=headers, stream=httpx.ByteStream(body))

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_a_gzipped_feed_is_unpacked(no_dns):
    response = fetch._fetch_url(_gzipped(gzip.compress(b"hello")), "https://example.com/")
    assert response.content == b"hello"


@pytest.mark.parametrize("encoding", ["gzip", "gzip, gzip", "br"])
def test_a_body_that_unpacks_too_far_or_oddly_is_refused(no_dns, monkeypatch, encoding):
    monkeypatch.setattr(fetch, "MAX_FEED_BYTES", 10_000)
    bomb = gzip.compress(b"0" * 1_000_000)
    assert len(bomb) < 10_000
    with pytest.raises(fetch.FeedTooSlowOrLarge):
        fetch._fetch_url(_gzipped(bomb, encoding), "https://example.com/")


def test_a_later_page_that_is_not_a_feed_keeps_the_earlier_ones(no_dns):
    paper = {"id": "2612.1", "title": "Good", "submittedOnDailyAt": "2026-12-21T00:00:00Z"}
    answers = iter([httpx.Response(200, json=[{"paper": paper}]), httpx.Response(200, text="<html>")])
    feed = Feed("Papers", "https://huggingface.co/api/daily_papers", format="hf_papers", pages=2)
    assert [i.title for i in fetch.fetch_feed(_client(lambda r: next(answers)), feed)] == ["Good"]


def test_a_page_with_no_entries_is_not_an_answer(no_dns, monkeypatch):
    monkeypatch.setattr(fetch, "fetch_feed", lambda client, feed: [])
    _, results = fetch.fetch_all((Feed("Blocked", "https://example.com/"),))
    assert results[0].ok is False


def test_feeds_left_when_the_time_is_up_count_as_failed(monkeypatch):
    clock = iter([0.0, 1.0, fetch.FETCH_BUDGET_SECONDS + 1])
    monkeypatch.setattr(fetch, "monotonic", lambda: next(clock))
    monkeypatch.setattr(fetch, "fetch_feed", lambda client, feed: [_item("a")])
    _, results = fetch.fetch_all((Feed("A", "https://a"), Feed("B", "https://b")))
    assert [result.ok for result in results] == [True, False]


@pytest.mark.parametrize("gap", [{"id": None}, {"id": ""}, {"title": None}, {"title": ""}])
def test_a_paper_without_an_id_or_title_is_dropped(gap):
    paper = {"id": "2612.1", "title": "T", "submittedOnDailyAt": "2026-12-21T00:00:00Z", **gap}
    assert fetch._parse_papers([{"paper": paper}], "Papers") == []


def test_a_failed_day_of_papers_does_not_hide_the_other_days(no_dns):
    paper = {"id": "2612.1", "title": "Good", "submittedOnDailyAt": "2026-12-21T00:00:00Z"}
    answers = iter([httpx.Response(500), httpx.Response(200, json=[{"paper": paper}])])
    feed = Feed("Papers", "https://huggingface.co/api/daily_papers", format="hf_papers", pages=2)
    assert [i.title for i in fetch.fetch_feed(_client(lambda r: next(answers)), feed)] == ["Good"]


def test_a_cut_off_body_is_refused_and_several_members_are_joined(no_dns):
    whole = gzip.compress(b"hello " * 1000)
    with pytest.raises(httpx.DecodingError):
        fetch._fetch_url(_gzipped(whole[: len(whole) // 2]), "https://example.com/")
    two = gzip.compress(b"a") + gzip.compress(b"b")
    assert fetch._fetch_url(_gzipped(two), "https://example.com/").content == b"ab"


def test_a_feed_that_hangs_is_abandoned(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(fetch, "FEED_DEADLINE_SECONDS", -4.9)  # 0.1 s with the grace
    monkeypatch.setattr(fetch, "fetch_feed", lambda client, feed: release.wait(20))
    started = monotonic()
    _, results = fetch.fetch_all((Feed("Stuck", "https://a"),))
    release.set()
    assert results[0].ok is False and monotonic() - started < 5


def test_stripping_tags_is_quick_on_hostile_text():
    started = monotonic()
    fetch.strip_html("<" * 1_000_000)
    assert monotonic() - started < 5


def test_blank_lines_before_a_feed_do_not_stall_parsing(no_dns):
    body = b"\n" * 500_000 + _rss("https://example.com/1").content
    client = _transport({"https://example.com/": httpx.Response(200, content=body)})
    started = monotonic()
    assert len(fetch.fetch_feed(client, Feed("F", "https://example.com/"))) == 1
    assert monotonic() - started < 5


def test_stray_bytes_after_a_gzipped_body_are_ignored(no_dns):
    client = _gzipped(gzip.compress(b"hello") + b"\n")
    assert fetch._fetch_url(client, "https://example.com/").content == b"hello"


def test_a_feed_without_a_limit_still_has_one():
    items = [_item(str(n)) for n in range(fetch.MAX_ITEMS_PER_FEED + 5)]
    assert len(fetch.select(items, Feed("F", "https://f"))) == fetch.MAX_ITEMS_PER_FEED
