"""Fetch RSS/Atom feeds and normalize entries to a common Item schema."""

from __future__ import annotations

import calendar
import html
import logging
import re
import threading
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from time import monotonic
from urllib.parse import quote

import feedparser
import httpx

from sift.config import Feed
from sift.urls import is_http_url, is_safe_fetch_target

log = logging.getLogger("sift.fetch")

FETCH_TIMEOUT_SECONDS = 30.0
USER_AGENT = "sift/0.1 (personal RSS digest)"
SUMMARY_MAX_CHARS = 500
MAX_REDIRECTS = 5
# The timeout above only bounds each read. These bound one feed, one response,
# and the whole fetch, after which the remaining feeds count as failed.
FEED_DEADLINE_SECONDS = 60.0
FETCH_BUDGET_SECONDS = 480.0
# For a feed without its own max_items, so one feed cannot swell the paid prompt.
MAX_ITEMS_PER_FEED = 200
MAX_FEED_BYTES = 25_000_000
# A feed counts as live only if it published something this recently.
LIVE_WINDOW_DAYS = 45
# arXiv's API links carry a version and plain http; history stores the bare form.
_ARXIV_ABS_RE = re.compile(r"https?://(?:export\.)?arxiv\.org/abs/(.+?)(?:v\d+)?")


class FeedTooSlowOrLarge(RuntimeError):
    """A feed passed its size or time limit, or used an encoding we refuse."""


class UnsafeURLError(RuntimeError):
    """A feed URL (or one of its redirect hops) is non-http(s) or targets a
    private/internal host (SSRF guard)."""

_TAG_RE = re.compile(r"<[^<>]+>")  # linear even on a long run of "<"
_WS_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class Item:
    title: str
    url: str
    source: str
    published: datetime | None
    summary: str


@dataclass(frozen=True)
class FeedResult:
    """Per-feed outcome of one scan: how many items it returned, and whether it worked."""

    name: str
    url: str
    count: int
    ok: bool
    newest: datetime | None = None
    live: bool = False


def strip_html(text: str) -> str:
    """Remove tags, unescape entities, collapse whitespace."""
    return _WS_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", text))).strip()


def parse_entry(entry: dict, source: str) -> Item | None:
    """Normalize one feedparser entry; None if it lacks a title or link."""
    title = strip_html(str(entry.get("title") or ""))
    url = str(entry.get("link") or "").strip()
    if not title or not url:
        return None
    # Drop hostile schemes (javascript:/data:/…) at the trust boundary so they
    # never reach dedup, the ranking prompt, storage, or an HTML href.
    if not is_http_url(url):
        log.warning("Dropping item with non-http(s) link (%s): %r", source, url)
        return None
    if arxiv := _ARXIV_ABS_RE.fullmatch(url):
        url = f"https://arxiv.org/abs/{arxiv.group(1)}"

    published = None
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            published = datetime.fromtimestamp(calendar.timegm(parsed), tz=timezone.utc)
            break

    summary = strip_html(str(entry.get("summary") or ""))[:SUMMARY_MAX_CHARS]
    return Item(title=title, url=url, source=source, published=published, summary=summary)


def _fetch_url(client: httpx.Client, url: str, deadline: float | None = None) -> httpx.Response:
    """GET ``url``, manually following redirects so EVERY hop's host is
    re-validated against the SSRF allowlist. The client must be created with
    ``follow_redirects=False`` so each redirect surfaces here. The body is read
    under a size limit and a deadline, so one feed cannot use up the whole run."""
    current = url
    deadline = monotonic() + FEED_DEADLINE_SECONDS if deadline is None else deadline
    for _ in range(MAX_REDIRECTS + 1):
        if not is_safe_fetch_target(current):
            raise UnsafeURLError(current)
        if monotonic() > deadline:
            raise FeedTooSlowOrLarge(current)
        with client.stream("GET", current, headers={"Accept-Encoding": "gzip"}) as response:
            if response.is_redirect and response.next_request is not None:
                current = str(response.next_request.url)
                continue
            raw = bytearray()
            for chunk in response.iter_raw():
                raw += chunk
                if len(raw) > MAX_FEED_BYTES or monotonic() > deadline:
                    raise FeedTooSlowOrLarge(current)
            return httpx.Response(
                response.status_code,
                content=_decoded(bytes(raw), response.headers.get("content-encoding", ""), current),
                request=response.request,
            )
    raise UnsafeURLError(f"too many redirects starting at {url}")


def _decoded(raw: bytes, encoding: str, url: str) -> bytes:
    """Undo gzip with a cap on the result, so a tiny body cannot unpack to gigabytes."""
    encoding = encoding.strip().lower()
    if encoding in ("", "identity"):
        return raw
    if encoding not in ("gzip", "x-gzip"):
        raise FeedTooSlowOrLarge(f"{url} uses an encoding that was not asked for: {encoding}")
    body = b""
    while raw:  # a body may hold several gzip members
        unpacker = zlib.decompressobj(wbits=31)
        try:
            body += unpacker.decompress(raw, MAX_FEED_BYTES + 1 - len(body))
        except zlib.error as exc:
            raise httpx.DecodingError(f"{url}: {exc}") from exc
        if len(body) > MAX_FEED_BYTES:
            raise FeedTooSlowOrLarge(url)
        if not unpacker.eof:
            raise httpx.DecodingError(f"{url}: the body was cut off")
        raw = unpacker.unused_data
        if not raw.startswith(b"\x1f\x8b"):
            break  # stray bytes after the last member
    return body


def _get(client: httpx.Client, url: str, deadline: float) -> httpx.Response:
    response = _fetch_url(client, url, deadline)
    response.raise_for_status()
    return response


def _page_url(feed: Feed, page: int, today: date) -> str:
    """Page 1 is the feed itself; papers have one page per day instead."""
    if feed.format == "hf_papers":
        params = {"date": (today - timedelta(days=page - 1)).isoformat()}
    elif page > 1:
        params = {"paged": page}
    else:
        return feed.url
    return str(httpx.URL(feed.url).copy_merge_params(params))


def fetch_feed(client: httpx.Client, feed: Feed) -> list[Item]:
    today = datetime.now(timezone.utc).date()
    deadline = monotonic() + FEED_DEADLINE_SECONDS  # for all of its pages together
    papers: list = []
    items: list[Item] = []
    for page in range(1, feed.pages + 1):
        try:
            response = _get(client, _page_url(feed, page, today), deadline)
            if feed.format == "hf_papers":
                papers += response.json()
            else:
                items += _parse_feed(response, feed)
        except (httpx.HTTPError, UnsafeURLError, FeedTooSlowOrLarge, ValueError, TypeError) as exc:
            if feed.format == "hf_papers":
                log.warning("Skipped one day of %s: %s", feed.name, exc)
                continue  # each page is a separate day
            if page == 1:
                raise
            log.warning("Stopped at page %d of %s: %s", page, feed.name, exc)
            break
    return items or _parse_papers(papers, feed.name)


def _parse_feed(response: httpx.Response, feed: Feed) -> list[Item]:
    # feedparser is very slow on long runs of whitespace, and cannot be interrupted.
    parsed = feedparser.parse(re.sub(rb"\s{64,}", b"\n", response.content))
    return [item for entry in parsed.entries if (item := parse_entry(entry, feed.name))]


def _parse_paper(entry: object, source: str) -> tuple[int, Item] | None:
    """One Hugging Face paper with its votes, or None if a field is unusable."""
    try:
        paper = entry["paper"]
        if not paper["id"] or not paper["title"]:
            raise ValueError("no id or title")
        published = datetime.fromisoformat(paper["submittedOnDailyAt"])
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        item = Item(
            title=strip_html(str(paper["title"])),
            url=f"https://arxiv.org/abs/{quote(str(paper['id']), safe='')}",
            source=source,
            published=published.astimezone(timezone.utc),
            summary=strip_html(str(paper.get("summary") or ""))[:SUMMARY_MAX_CHARS],
        )
        return int(paper.get("upvotes") or 0), item
    except (KeyError, TypeError, ValueError) as exc:
        log.warning("Dropping a malformed paper from %s: %r", source, exc)
        return None


def _parse_papers(entries: list, source: str) -> list[Item]:
    """Hugging Face's daily papers, most upvoted first, linked to arXiv."""
    papers = [paper for entry in entries if (paper := _parse_paper(entry, source))]
    papers.sort(key=lambda paper: paper[0], reverse=True)
    return [item for _, item in papers]


def _matches(item: Item, terms: tuple[str, ...]) -> bool:
    """True if the title or summary has any term as a whole word, in any case."""
    text = f"{item.title}\n{item.summary}"
    return any(
        re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.IGNORECASE) for term in terms
    )


def select(items: list[Item], feed: Feed) -> list[Item]:
    """Apply the feed's ``include`` terms, then keep ``max_items``: the newest, or
    the most upvoted for papers, which already arrive in that order."""
    if feed.include:
        items = [item for item in items if _matches(item, feed.include)]
    if feed.format == "hf_papers":
        return items[: feed.max_items]
    limit = MAX_ITEMS_PER_FEED if feed.max_items is None else feed.max_items
    if feed.max_items is None and len(items) <= limit:
        return items
    undated = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(items, key=lambda item: item.published or undated, reverse=True)[:limit]


def _result(feed: Feed, fetched: list[Item], count: int, now: datetime) -> FeedResult:
    """Liveness looks at everything the feed returned, before any filtering."""
    newest = max((item.published for item in fetched if item.published), default=None)
    live = newest is not None and now - newest <= timedelta(days=LIVE_WINDOW_DAYS)
    return FeedResult(feed.name, feed.url, count, ok=True, newest=newest, live=live)


def _within(seconds: float, work: Callable[[], list[Item]]) -> list[Item]:
    """Run ``work``, giving up on it after ``seconds`` whatever it is stuck on: slow
    headers, a name lookup, or parsing. The abandoned thread cannot delay exit."""
    if seconds <= 0:
        raise FeedTooSlowOrLarge("no time left for this feed")
    outcome: dict = {}

    def run() -> None:
        try:
            outcome["items"] = work()
        except Exception as exc:
            outcome["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if "error" in outcome:
        raise outcome["error"]
    if "items" not in outcome:
        raise FeedTooSlowOrLarge(f"gave up after {seconds:.0f} s")
    return outcome["items"]


def fetch_all(feeds: tuple[Feed, ...]) -> tuple[list[Item], list[FeedResult]]:
    """Fetch every feed; a dead feed is logged and skipped, never fatal.

    Returns the flat item list and a per-feed scan result (count + ok), so the
    digest can report exactly which sources were scanned and what each returned.
    """
    items: list[Item] = []
    results: list[FeedResult] = []
    budget = monotonic() + FETCH_BUDGET_SECONDS
    with httpx.Client(
        timeout=FETCH_TIMEOUT_SECONDS,
        follow_redirects=False,  # redirects followed manually in _fetch_url (SSRF guard)
        headers={"User-Agent": USER_AGENT},
    ) as client:
        for feed in feeds:
            try:
                left = budget - monotonic()
                feed_items = _within(
                    min(left, FEED_DEADLINE_SECONDS + 5), lambda: fetch_feed(client, feed)
                )
                if not feed_items:
                    # A block page or an error page answers, but is not a feed.
                    raise ValueError("no entries")
            except Exception as exc:
                log.error("Feed failed, skipping: %s (%s): %s", feed.name, feed.url, exc)
                results.append(FeedResult(feed.name, feed.url, 0, ok=False))
                continue
            kept = select(feed_items, feed)
            log.info("Fetched %d items from %s (%d kept)", len(feed_items), feed.name, len(kept))
            results.append(_result(feed, feed_items, len(kept), datetime.now(timezone.utc)))
            items.extend(kept)
    return items, results
