"""Command-line interface: sift run | add | list | email | history | site.

``run`` writes one week into the archive; every other command reads it.
"""

from __future__ import annotations

import argparse
import logging
import sys
import tempfile
from collections import Counter
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from sift import archive, dedup, fetch, gathered as gathered_mod, issues, render
from sift import config as config_mod
from sift.archive import ItemRecord, WeekItems
from sift.gathered import Gathered
from sift.weeks import week_end

log = logging.getLogger("sift")

# Tries at one week that may cost money and publish nothing before retries stop.
# Deleting the week's file under archive/attempts/ allows more. The same number is
# in scripts/archive_branch.sh.
MAX_PAID_FAILURES = 2
# The age limit reaches back past the last issue by this much, for items a feed
# listed late or while it was down. The seen set drops everything already read.
LATE_ITEM_DAYS = 7
# A missed week is caught up, but never further back than this.
MAX_ITEM_AGE_DAYS = 21
# With no earlier issue there is nothing to catch up on.
FIRST_ISSUE_AGE_DAYS = 8
# How far back the seen-URL set reads. Must exceed MAX_ITEM_AGE_DAYS so an item
# that could still re-qualify as fresh is never forgotten.
SEEN_RETENTION_DAYS = 60
# How many earlier issues a new story may continue.
RECENT_ISSUES = 6


def _now() -> datetime:
    return datetime.now(timezone.utc)


def week_id(now: datetime) -> str:
    """ISO year-week of the most recently completed week (the one ending on the
    most recent Sunday on/before ``now``). A digest is labeled by the week it
    covers, so a late-Sunday run that has rolled into Monday UTC still names the
    week that just ended, not the upcoming one."""
    days_since_sunday = (now.weekday() + 1) % 7  # Mon=0..Sun=6 → Sun=0, Mon=1, …
    last_sunday = now.date() - timedelta(days=days_since_sunday)
    iso = last_sunday.isocalendar()
    return f"{iso[0]}-{iso[1]:02d}"


def setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "sift.log", encoding="utf-8"),
            logging.StreamHandler(sys.stderr),
        ],
    )


def _earlier_weeks(archive_dir: Path, week: str) -> list[str]:
    """Published weeks before ``week``, newest first."""
    return [w for w in archive.published_weeks(archive_dir) if w < week]


def _age_cutoff(earlier: list[str], now: datetime) -> datetime:
    """Items published before this are stale.

    The limit is a week before the last issue's Sunday, so what a feed listed
    late still counts; the seen set drops what that issue considered.
    """
    if not earlier:
        return now - timedelta(days=FIRST_ISSUE_AGE_DAYS)
    last_issue = datetime.combine(week_end(earlier[0]), time.min, tzinfo=timezone.utc)
    late = last_issue - timedelta(days=LATE_ITEM_DAYS)
    return max(late, now - timedelta(days=MAX_ITEM_AGE_DAYS))


def _seen_urls(archive_dir: Path, week: str, now: datetime) -> set[str]:
    """URLs earlier weeks considered. Rebuilding ``week`` must not count its own."""
    seen = archive.seen_urls(archive_dir, now.date() - timedelta(days=SEEN_RETENTION_DAYS))
    own = archive.load_items(archive_dir, week)
    return seen - {item.url for item in own.items} if own else seen


def gather(cfg: config_mod.Config, archive_dir: Path, week: str, now: datetime) -> Gathered:
    """Fetch, drop seen and stale items, cluster. Shared by run and dry-run."""
    # Read the archive first: if it is unreadable, stop before fetching anything.
    seen = _seen_urls(archive_dir, week, now)
    cutoff = _age_cutoff(_earlier_weeks(archive_dir, week), now)

    items, feed_results = fetch.fetch_all(cfg.feeds)
    unseen = [item for item in items if item.url not in seen]
    fresh = [item for item in unseen if item.published is None or item.published >= cutoff]
    log.info(
        "Fetched %d items: %d already seen, %d older than %s, %d to consider",
        len(items),
        len(items) - len(unseen),
        len(unseen) - len(fresh),
        cutoff.date(),
        len(fresh),
    )
    for source, count in Counter(item.source for item in fresh).most_common():
        log.info("  %3d from %s", count, source)

    clusters = dedup.cluster_items(fresh)
    log.info("%d clusters after local dedup", len(clusters))
    return Gathered(
        week, clusters, feed_results, len(items), len(items) - len(unseen), len(unseen) - len(fresh)
    )


def recent_stories(archive_dir: Path, week: str) -> list[dict]:
    """Stories from the last few issues, which a new story may continue."""
    return [
        {"id": f"{earlier}#{rank}", "title": story["title"]}
        for earlier in _earlier_weeks(archive_dir, week)[:RECENT_ISSUES]
        for rank, story in enumerate(
            archive.load_digest(archive_dir, earlier)["stories"], start=1
        )
    ]


def _previous_spend(archive_dir: Path, week: str, tries: list[dict]) -> dict:
    """What ``week`` cost before this try: the issue being replaced, which counts
    everything up to it, and every try since."""
    runs = []
    if week in archive.published_weeks(archive_dir):
        try:
            digest = archive.load_digest(archive_dir, week)
            runs.append({"cost_usd": digest.get("cost_usd"), **(digest.get("run") or {})})
        except archive.ArchiveError as exc:
            log.warning("The cost of the damaged issue is unknown: %s", exc)
            runs.append({"cost_usd": None})
        published = [n for n, entry in enumerate(tries) if entry.get("status") == "published"]
        tries = tries[published[-1] + 1 :] if published else tries
    runs += tries
    costs = [run.get("cost_usd") for run in runs]
    return {
        "input_tokens": sum(run.get("input_tokens") or 0 for run in runs),
        "output_tokens": sum(run.get("output_tokens") or 0 for run in runs),
        "cost_usd": None if None in costs else sum(costs, 0.0),
    }


def _start_attempt(archive_dir: Path, week: str) -> None:
    """Put a try on record before spending. The workflow's claim does the same."""
    started = {"at": _now().isoformat(), "status": "started"}
    archive.save_attempts(archive_dir, week, [*archive.attempts(archive_dir, week), started])


def _finish_attempt(archive_dir: Path, week: str, status: str, reason: str, spent) -> None:
    """``spent`` is a RankResult or RankError: both carry tokens and cost."""
    *earlier, current = archive.attempts(archive_dir, week)
    outcome = {
        "status": status,
        "reason": reason,
        "input_tokens": spent.input_tokens,
        "output_tokens": spent.output_tokens,
        "cost_usd": spent.cost_usd,
    }
    archive.save_attempts(archive_dir, week, [*earlier, {**current, **outcome}])


def _too_many_failures(archive_dir: Path, week: str) -> bool:
    tries = archive.attempts(archive_dir, week)
    failures = sum(entry.get("status") in ("started", "failed") for entry in tries)
    if failures < MAX_PAID_FAILURES:
        return False
    log.error("Week %s already failed %d paid runs; not paying again.", week, failures)
    return True


def _enough_feeds(results: list[fetch.FeedResult]) -> bool:
    """At least half answered. Otherwise the fault is likely ours, and a thin
    issue would stop later tries from publishing a full one."""
    return 2 * sum(result.ok for result in results) >= len(results)


def _is_published(archive_dir: Path, week: str) -> bool:
    """True if ``week`` has an issue the site can show. Raises if it is damaged,
    rather than reporting the week as done."""
    if week not in archive.published_weeks(archive_dir):
        return False
    issues.parse_issue(week, archive.load_digest(archive_dir, week))
    return True


def _run_record(result, previous: dict) -> dict:
    """The digest's "run" object. An unknown cost in any part stays unknown."""
    costs = (result.cost_usd, previous["cost_usd"])
    return {
        "model": result.model,
        "fallback": result.fallback,
        "input_tokens": result.input_tokens + previous["input_tokens"],
        "output_tokens": result.output_tokens + previous["output_tokens"],
        "cost_usd": None if None in costs else round(sum(costs), 6),
    }


def _week_items(week: str, stories: list[dict], gathered: Gathered) -> WeekItems:
    """Every item considered, marked with the published story it joined."""
    story_of_cluster: dict[int, int] = {}
    for rank, story in enumerate(stories, start=1):
        for cluster_id in story["cluster_ids"]:
            story_of_cluster.setdefault(cluster_id, rank)  # the higher rank wins
    records = tuple(
        ItemRecord(
            item.title,
            item.url,
            item.source,
            item.published.isoformat() if item.published else None,
            cluster_id,
            story_of_cluster.get(cluster_id),
        )
        for cluster_id, cluster in enumerate(gathered.clusters)
        for item in cluster
    )
    return WeekItems(week, records, gathered.fetched, gathered.seen, gathered.stale)


def _publish(cfg: config_mod.Config, archive_dir: Path, gathered: Gathered) -> int:
    """Rank and write the issue. The try must already be on record as started."""
    from sift import rank

    week = gathered.week
    previous = _previous_spend(archive_dir, week, archive.attempts(archive_dir, week)[:-1])
    try:
        result = rank.rank_clusters(gathered.clusters, cfg, recent_stories(archive_dir, week))
    except rank.RankError as exc:
        status = "failed" if exc.paid else "unpaid"
        _finish_attempt(archive_dir, week, status, str(exc), exc)
        log.error("Ranking failed (%s, cost %s): %s", status, _money(exc.cost_usd), exc)
        return 1
    try:
        digest = _build_issue(cfg, gathered, result, previous)
        issues.parse_issue(week, digest)  # never publish what the site cannot show
        items = _week_items(week, digest["stories"], gathered)
        archive.write_week(archive_dir, digest, items)
    except Exception as exc:
        _finish_attempt(archive_dir, week, "failed", str(exc), result)
        log.error("No issue published (cost %s): %s", _money(result.cost_usd), exc)
        return 1
    _finish_attempt(archive_dir, week, "published", "", result)
    log.info(
        "Published week %s (%d stories); cost %s",
        week,
        len(digest["stories"]),
        _money(digest["run"]["cost_usd"]),
    )
    _email_if_enabled(cfg, digest)
    return 0


def _build_issue(cfg: config_mod.Config, gathered: Gathered, result, previous: dict) -> dict:
    from sift import filters

    stories = filters.apply_source_weight(result.stories, gathered.clusters, cfg)
    stories = filters.drop_overlaps(filters.apply_min_score(stories, cfg.min_score))
    if not stories:
        raise ValueError(
            f"none of {len(result.stories)} ranked stories reached min_score={cfg.min_score}"
        )
    run = _run_record(result, previous)
    digest = render.build_digest(
        gathered.week,
        stories,
        gathered.clusters,
        gathered.feed_results,
        cost_usd=run["cost_usd"],
        run=run,
    )
    digest["stories"] = digest["stories"][: cfg.max_items_per_digest]
    return digest


def _money(cost_usd: float | None) -> str:
    return "unknown" if cost_usd is None else f"${cost_usd:.4f}"


def _digest_html(digest: dict, cfg: config_mod.Config) -> str:
    """Render the emailable page on demand; it is not part of the archive."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"{digest['week']}.html"
        render.render_html(digest, path, site_url=cfg.site_url)
        return path.read_text(encoding="utf-8")


def _email_if_enabled(cfg: config_mod.Config, digest: dict) -> None:
    from sift import deliver

    if not (cfg.email and cfg.email.enabled):
        return
    try:
        deliver.send_digest(cfg.email, _digest_html(digest, cfg), digest["week"])
    except Exception as exc:  # the issue is paid for and saved; never lose it here
        log.error("Issue published but email delivery failed: %s", exc)


def _archive_dir(args: argparse.Namespace) -> Path:
    return args.archive or args.config.parent / "archive"


def _prepare(args: argparse.Namespace, cfg: config_mod.Config) -> tuple[int, Gathered | None]:
    """Everything before the API call. Returns an exit code, and the week to rank
    if there is one."""
    archive_dir = _archive_dir(args)
    now = _now()
    week = week_id(now)
    if not args.force:
        if _is_published(archive_dir, week):
            print(f"Week {week} is already published; nothing to do.")
            return 0, None
        if _too_many_failures(archive_dir, week):
            return 1, None
    recent_stories(archive_dir, week)  # a damaged earlier issue must stop us here
    gathered = gather(cfg, archive_dir, week, now)
    if not _enough_feeds(gathered.feed_results):
        log.error("Fewer than half the feeds answered; not publishing a thin issue.")
        return 1, None
    if not gathered.clusters:
        log.error("Nothing new to rank for week %s; no issue published.", week)
        return 1, None
    return 0, gathered


def cmd_run(args: argparse.Namespace) -> int:
    cfg = config_mod.load_config(args.config)
    archive_dir = _archive_dir(args)
    if args.dry_run:
        now = _now()
        gathered = gather(cfg, archive_dir, week_id(now), now)
        return _print_dry_run(cfg, gathered, recent_stories(archive_dir, gathered.week))
    code, gathered = _prepare(args, cfg)
    if gathered is None:
        return code
    _start_attempt(archive_dir, gathered.week)
    return _publish(cfg, archive_dir, gathered)


def cmd_prepare(args: argparse.Namespace) -> int:
    """The part of a run that reads public feeds, for a job without the API key."""
    code, gathered = _prepare(args, config_mod.load_config(args.config))
    if gathered is not None:
        gathered_mod.save(gathered, args.out)
    return code


def cmd_rank(args: argparse.Namespace) -> int:
    """The part of a run that calls the API, on what ``sift prepare`` saved."""
    gathered = gathered_mod.load(args.prepared)
    archive_dir = _archive_dir(args)
    if _is_published(archive_dir, gathered.week):
        print(f"Week {gathered.week} is already published; nothing to do.")
        return 0
    tries = archive.attempts(archive_dir, gathered.week)
    if not tries or tries[-1].get("status") != "started":
        log.error("No unused claim for week %s: run scripts/archive_branch.sh claim.", gathered.week)
        return 1
    return _publish(config_mod.load_config(args.config), archive_dir, gathered)


def _print_dry_run(cfg: config_mod.Config, gathered: Gathered, recent: list[dict]) -> int:
    from sift import rank

    payload = rank.build_payload(gathered.clusters)
    print(rank.SYSTEM_PROMPT, "\n")
    print(rank.build_prompt(payload, cfg, recent))
    print(f"\n[dry-run] Would send {len(payload)} clusters to {cfg.model}.")
    return 0


def cmd_email(args: argparse.Namespace) -> int:
    from sift import deliver

    cfg = config_mod.load_config(args.config)
    if not (cfg.email and cfg.email.enabled):
        print(
            "Email delivery is not enabled. Set [email] enabled = true in config.toml.",
            file=sys.stderr,
        )
        return 1
    archive_dir = _archive_dir(args)
    # Checking the list also keeps the argument from naming a file elsewhere.
    if args.week not in archive.published_weeks(archive_dir):
        print(f"No digest found for week {args.week} in {archive_dir}", file=sys.stderr)
        return 1
    html = _digest_html(archive.load_digest(archive_dir, args.week), cfg)
    try:
        deliver.send_digest(cfg.email, html, args.week)
    except deliver.DeliveryError as exc:
        print(f"Email failed: {exc}", file=sys.stderr)
        return 1
    print(f"Emailed digest {args.week} to {cfg.email.recipient}")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    archive_dir = _archive_dir(args)
    weeks = archive.published_weeks(archive_dir)
    if not weeks:
        print("No digests recorded yet.")
        return 0
    costs = []
    for week in weeks:
        digest = archive.load_digest(archive_dir, week)
        run = digest.get("run") or {}
        cost_usd = run.get("cost_usd", digest.get("cost_usd"))
        costs.append(cost_usd)
        print(
            f"{week}  {len(digest['stories']):2d} stories  "
            f"{(run.get('model') or '-'):18s}  "
            f"{run.get('input_tokens') or 0:>7d} in / {run.get('output_tokens') or 0:>6d} out  "
            f"{_money(cost_usd)}"
        )
    unknown = costs.count(None)
    note = f" ({unknown} of unknown cost not counted)" if unknown else ""
    total = sum(cost_usd for cost_usd in costs if cost_usd is not None)
    print(f"\nTotal across {len(weeks)} issues: ${total:.4f}{note}")
    return 0


def cmd_site(args: argparse.Namespace) -> int:
    from sift import site

    root = args.config.parent
    cfg = config_mod.load_config(args.config)
    out = args.out or root / "_site"
    archive_dir = _archive_dir(args)
    pages = site.build_site(archive_dir, out, cfg, root / "content")
    print(f"Built {pages} site page(s) under {out}.")
    shown = {issue.week for issue in issues.load_issues(archive_dir)}
    newest = archive.published_weeks(archive_dir)[:1]
    if not shown.issuperset(newest):
        log.error("The newest issue, %s, is unusable and is missing from the site.", newest[0])
        return 1
    return 0


def _validate_feed(url: str) -> tuple[str | None, str | None]:
    """Return (feed_title, None) if the URL is a non-empty feed, else (None, error)."""
    import feedparser
    import httpx

    from sift.urls import is_safe_fetch_target

    if not is_safe_fetch_target(url):
        return None, "is not an http(s) URL or targets a private/internal host"
    try:
        response = httpx.get(
            url,
            timeout=fetch.FETCH_TIMEOUT_SECONDS,
            follow_redirects=True,
            headers={"User-Agent": fetch.USER_AGENT},
        )
        response.raise_for_status()
    except Exception as exc:
        return None, f"did not resolve: {exc}"
    parsed = feedparser.parse(response.content)
    if not parsed.entries:
        return None, "resolved but contains no feed entries"
    return (parsed.feed.get("title") or url).strip(), None


def cmd_add(args: argparse.Namespace) -> int:
    title, error = _validate_feed(args.url)
    if error:
        print(f"Feed {error}", file=sys.stderr)
        return 1
    config_mod.append_feed(args.config, title, args.url)
    print(f"Added feed: {title} ({args.url})")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    cfg = config_mod.load_config(args.config)
    for feed in cfg.feeds:
        hint = f"  [{feed.category_hint}]" if feed.category_hint else ""
        weight = f"  (x{feed.weight:g})" if feed.weight != 1.0 else ""
        print(f"{feed.name}: {feed.url}{hint}{weight}")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sift", description="Weekly AI-news digest pipeline.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "config.toml",
        help="Path to config.toml (default: project root)",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    archived = argparse.ArgumentParser(add_help=False)
    archived.add_argument(
        "--archive", type=Path, help="Published weeks (default: archive/ beside the config)"
    )

    run_parser = sub.add_parser("run", parents=[archived], help="Publish this week's issue")
    run_parser.add_argument(
        "--dry-run", action="store_true", help="Print what would be sent to the API; no API call"
    )
    run_parser.add_argument(
        "--force", action="store_true", help="Rank and publish again if the week already exists"
    )
    run_parser.set_defaults(func=cmd_run)

    prepare_parser = sub.add_parser(
        "prepare", parents=[archived], help="First half of a run: read the feeds, no API call"
    )
    prepare_parser.add_argument("--out", type=Path, required=True, help="File to write")
    prepare_parser.set_defaults(func=cmd_prepare, force=False)

    rank_parser = sub.add_parser(
        "rank", parents=[archived], help="Second half of a run: one API call, write the week"
    )
    rank_parser.add_argument("prepared", type=Path, help="File written by sift prepare")
    rank_parser.set_defaults(func=cmd_rank)

    add_parser = sub.add_parser("add", help="Add a feed URL to config.toml")
    add_parser.add_argument("url")
    add_parser.set_defaults(func=cmd_add)

    list_parser = sub.add_parser("list", help="List configured feeds")
    list_parser.set_defaults(func=cmd_list)

    email_parser = sub.add_parser("email", parents=[archived], help="Email a published issue")
    email_parser.add_argument("week", help="Digest week id, e.g. 2026-26")
    email_parser.set_defaults(func=cmd_email)

    history_parser = sub.add_parser("history", parents=[archived], help="Show issues and cost")
    history_parser.set_defaults(func=cmd_history)

    site_parser = sub.add_parser("site", parents=[archived], help="Build the static site")
    site_parser.add_argument("--out", type=Path, help="Output directory (default: _site)")
    site_parser.set_defaults(func=cmd_site)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    setup_logging(args.config.parent / "logs")
    try:
        return args.func(args)
    except Exception:
        log.exception("sift %s failed", args.command)
        return 1


if __name__ == "__main__":
    sys.exit(main())
