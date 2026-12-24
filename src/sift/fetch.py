"""Fetch RSS/Atom feeds and normalize entries to a common Item schema."""

from __future__ import annotations

import calendar
import html
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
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
# A feed counts as live only if it published something this recently.
LIVE_WINDOW_DAYS = 45
# arXiv's API links carry a version and plain http; history stores the bare form.
_ARXIV_ABS_RE = re.compile(r"https?://(?:export\.)?arxiv\.org/abs/(.+?)(?:v\d+)?")


class UnsafeURLError(RuntimeError):
    """A feed URL (or one of its redirect hops) is non-http(s) or targets a
    private/internal host (SSRF guard)."""

_TAG_RE = re.compile(r"<[^>]+>")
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


def _fetch_url(client: httpx.Client, url: str) -> httpx.Response:
    """GET ``url``, manually following redirects so EVERY hop's host is
    re-validated against the SSRF allowlist. The client must be created with
    ``follow_redirects=False`` so each redirect surfaces here."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        if not is_safe_fetch_target(current):
            raise UnsafeURLError(current)
        response = client.get(current)
        if response.is_redirect and response.next_request is not None:
            current = str(response.next_request.url)
            continue
        return response
    raise UnsafeURLError(f"too many redirects starting at {url}")


def _get(client: httpx.Client, url: str) -> httpx.Response:
    response = _fetch_url(client, url)
    response.raise_for_status()
    return response


def fetch_feed(client: httpx.Client, feed: Feed) -> list[Item]:
    response = _get(client, feed.url)
    if feed.format == "hf_papers":
        return _parse_papers(response.json(), feed.name)
    items = _parse_feed(response, feed)
    for page in range(2, feed.pages + 1):
        try:
            more = _get(client, str(httpx.URL(feed.url).copy_merge_params({"paged": page})))
        except httpx.HTTPError as exc:
            log.warning("Stopped at page %d of %s: %s", page, feed.name, exc)
            break
        items += _parse_feed(more, feed)
    return items


def _parse_feed(response: httpx.Response, feed: Feed) -> list[Item]:
    parsed = feedparser.parse(response.content)
    return [item for entry in parsed.entries if (item := parse_entry(entry, feed.name))]


def _parse_papers(entries: list[dict], source: str) -> list[Item]:
    """Hugging Face's daily papers, most upvoted first, linked to arXiv."""
    papers = [entry.get("paper") or {} for entry in entries]
    papers = [p for p in papers if p.get("id") and p.get("title") and p.get("submittedOnDailyAt")]
    papers.sort(key=lambda paper: paper.get("upvotes") or 0, reverse=True)
    return [
        Item(
            title=strip_html(str(paper["title"])),
            url=f"https://arxiv.org/abs/{quote(str(paper['id']), safe='')}",
            source=source,
            published=datetime.fromisoformat(paper["submittedOnDailyAt"]).astimezone(timezone.utc),
            summary=strip_html(str(paper.get("summary") or ""))[:SUMMARY_MAX_CHARS],
        )
        for paper in papers
    ]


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
    if feed.max_items is not None:
        undated = datetime.min.replace(tzinfo=timezone.utc)
        items = sorted(items, key=lambda item: item.published or undated, reverse=True)
        items = items[: feed.max_items]
    return items


def _result(feed: Feed, fetched: list[Item], count: int, now: datetime) -> FeedResult:
    """Liveness looks at everything the feed returned, before any filtering."""
    newest = max((item.published for item in fetched if item.published), default=None)
    live = newest is not None and now - newest <= timedelta(days=LIVE_WINDOW_DAYS)
    return FeedResult(feed.name, feed.url, count, ok=True, newest=newest, live=live)


def fetch_all(feeds: tuple[Feed, ...]) -> tuple[list[Item], list[FeedResult]]:
    """Fetch every feed; a dead feed is logged and skipped, never fatal.

    Returns the flat item list and a per-feed scan result (count + ok), so the
    digest can report exactly which sources were scanned and what each returned.
    """
    items: list[Item] = []
    results: list[FeedResult] = []
    with httpx.Client(
        timeout=FETCH_TIMEOUT_SECONDS,
        follow_redirects=False,  # redirects followed manually in _fetch_url (SSRF guard)
        headers={"User-Agent": USER_AGENT},
    ) as client:
        for feed in feeds:
            try:
                feed_items = fetch_feed(client, feed)
            except Exception as exc:
                log.error("Feed failed, skipping: %s (%s): %s", feed.name, feed.url, exc)
                results.append(FeedResult(feed.name, feed.url, 0, ok=False))
                continue
            kept = select(feed_items, feed)
            log.info("Fetched %d items from %s (%d kept)", len(feed_items), feed.name, len(kept))
            results.append(_result(feed, feed_items, len(kept), datetime.now(timezone.utc)))
            items.extend(kept)
    return items, results
