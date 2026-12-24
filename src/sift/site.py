"""Build the static site from the archive.

``build_site`` writes everything into an empty directory: the site pages, every
issue (page, JSON, cover card), the JSON API and the assets. Nothing it writes
depends on the current time or the order the file system lists files, so two
builds of the same archive are identical.
"""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from sift import (
    archive_pages,
    card,
    chrome,
    pages,
    render,
    rss,
    search,
    storylines,
    styles,
)
from sift.config import Config
from sift.issues import Issue, load_issues
from sift.meta import abs_url
from sift.weeks import week_range

log = logging.getLogger("sift.site")

_WEB = Path(__file__).resolve().parent / "web"


def build_site(archive: Path, out: Path, cfg: Config, content: Path) -> int:
    """Render the whole site. Returns the number of site pages written."""
    issues = load_issues(archive)
    _write_assets(out)
    _write_digests(archive, out / "digests", issues, cfg)
    count = _write_pages(archive, out, issues, cfg, content)
    _write_agent_files(out, issues, cfg)
    log.info("Built %d site pages (%d issues)", count, len(issues))
    return count


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_assets(out: Path) -> None:
    assets = out / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    _write(assets / "sift.css", styles.site_css(chrome.PALETTE))
    _write(assets / "favicon.svg", chrome.favicon_svg())
    _write(out / "site.webmanifest", chrome.webmanifest())
    for icon in sorted((_WEB / "icons").iterdir()):
        shutil.copyfile(icon, assets / icon.name)
    for script in sorted(_WEB.glob("*.js")):
        shutil.copyfile(script, assets / script.name)
    if not card.render_static_card(assets / "og.png"):  # best-effort
        shutil.copyfile(_WEB / "og.png", assets / "og.png")


def _write_digests(archive: Path, out: Path, issues: list[Issue], cfg: Config) -> None:
    """Each issue's JSON as archived, its page re-rendered, and its cover card."""
    out.mkdir(parents=True, exist_ok=True)
    for issue in issues:
        shutil.copyfile(archive / "digests" / f"{issue.week}.json", out / f"{issue.week}.json")
        card_written = _write_cover_card(out / f"{issue.week}.png", issue, cfg)
        image = f"digests/{issue.week}.png" if card_written else "assets/og.png"
        render.render_html(
            issue.digest,
            out / f"{issue.week}.html",
            site_url=cfg.site_url,
            cost_usd=issue.cost_usd,
            og_image=abs_url(cfg.site_url, image),
        )
    if issues:
        shutil.copyfile(out / f"{issues[0].week}.json", out / "latest.json")


def _write_cover_card(path: Path, issue: Issue, cfg: Config) -> bool:
    if not issue.stories:
        return False
    counts: dict[str, int] = {}
    for story in issue.stories:
        counts[story.category] = counts.get(story.category, 0) + 1
    return card.render_issue_card(
        path,
        week=issue.week,
        range_label=week_range(issue.week),
        headline=issue.lead,
        category_counts=counts,
        story_count=len(issue.stories),
        feed_count=len(issue.digest.get("sources_scanned") or cfg.feeds),
    )


def _write_pages(archive: Path, out: Path, issues: list[Issue], cfg: Config, content: Path) -> int:
    chains = storylines.build_chains(issues)
    about = pages.render_prose(content / "about.md", cfg)
    # (path, title, body, nav slug)
    site_pages = [
        ("index.html", "Sift — the week in AI", pages.render_home(archive, cfg), "index"),
        ("about.html", "Sift — about", about, "about"),
        ("digests/index.html", "Sift — archive", archive_pages.archive_body(issues), "digests"),
        (
            "storylines/index.html",
            "Sift — storylines",
            archive_pages.storylines_body(chains),
            "digests",
        ),
    ]
    site_pages += [
        (
            f"storylines/{storylines.chain_id(chain)}.html",
            f"Sift — {chain[-1].title}",
            archive_pages.storyline_body(chain),
            "digests",
        )
        for chain in chains
    ]
    for rel, title, body, slug in site_pages:
        html = chrome.wrap(
            title,
            body,
            prefix="../" * rel.count("/"),
            active=slug,
            cfg=cfg,
            rel="" if rel == "index.html" else rel,
            latest_week=issues[0].week if issues else None,
        )
        _write(out / rel, html)
    for name, target in pages.REDIRECTS.items():
        _write(out / name, pages.redirect_page(target, cfg))
    return len(site_pages) + len(pages.REDIRECTS)


def _write_agent_files(out: Path, issues: list[Issue], cfg: Config) -> None:
    """The machine-readable files: manifest, llms.txt, RSS and search index."""
    manifest = {
        "title": "Sift",
        "tagline": chrome.TAGLINE,
        "feeds_scanned": len(cfg.feeds),
        "latest": issues[0].week if issues else None,
        "digests": [
            {
                "week": issue.week,
                "range": week_range(issue.week),
                "stories": len(issue.stories),
                "cost_usd": None if issue.cost_usd is None else round(issue.cost_usd, 4),
                "html": f"{issue.week}.html",
                "json": f"{issue.week}.json",
            }
            for issue in issues
        ],
    }
    _write(out / "digests" / "index.json", json.dumps(manifest, indent=2) + "\n")
    _write(out / "llms.txt", LLMS_TXT)
    _write(out / "feed.xml", rss.feed_from(issues, cfg))
    _write(out / "assets" / "search.json", json.dumps(search.index_from(issues)) + "\n")


LLMS_TXT = """# Sift
The week in AI: many RSS feeds, deduplicated and ranked by one Claude call,
published on Sundays. Static site. Scrape freely, but please be polite (cache;
it changes once a week).

## Machine-readable files
Paths are relative to the site root.
- digests/index.json   Manifest of every issue:
                        { title, tagline, feeds_scanned, latest,
                          digests: [ { week, range, stories, cost_usd, html, json } ] }
                        cost_usd is null when the run's cost is unknown.
- digests/latest.json  The newest digest in full (same schema as a week file).
- digests/<YYYY-WW>.json  One specific ISO-week digest.
- assets/search.json   One entry per story: { week, rank, title, summary,
                        source, category }
- feed.xml             RSS 2.0, one item per issue.

## Digest JSON schema
{ "week": "YYYY-WW",
  "stories": [ { "title", "category", "score" (1-10), "rationale",
                 "summary", "needs_verification" (bool),
                 "links": [ { "url", "source" } ],
                 "continues": "YYYY-WW#n" or null (optional) } ],
  "sources_scanned": [ { "name", "count", "ok" (bool),
                         "live" (bool, optional), "newest" (optional) } ],
  "run": { "model", "fallback" (bool), "input_tokens", "output_tokens",
           "cost_usd" (number or null) },
  "cost_usd": number (optional) }

## Notes
- week is ISO year-week in UTC, the week the issue covers. categories:
  models_research, tooling, infra, policy, business. score is importance 1-10
  against the publisher's interest profile.
- "continues" names an earlier story (week and 1-based position) that this one
  follows on from. Older issues have no such field.
- needs_verification=true means the central claim is not from a primary source.
"""
