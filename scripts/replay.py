"""Re-rank past weeks with the current prompt and compare how much gets bundled.

usage: ANTHROPIC_API_KEY=... uv run python scripts/replay.py <archive-dir> <week>...

Writes nothing to the archive. Old weeks were stored without summaries, so the
model sees titles and sources only. Every call is recorded in a local ledger, and
no call starts if its worst case could take the total past the budget.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sift import archive, config, dedup, rank
from sift.cli import recent_stories
from sift.fetch import Item

BUDGET_USD = 5.00
# Allowance per call: well above the largest run on record.
RESERVE_USD = 0.60
BUNDLE = 5
ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / ".scratch" / "spend.json"
OUT = ROOT / ".scratch" / "replay"


def spent() -> float:
    if not LEDGER.exists():
        return 0.0
    return sum(entry["cost_usd"] for entry in json.loads(LEDGER.read_text()))


def record(entries: list[dict]) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    past = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
    LEDGER.write_text(json.dumps(past + entries, indent=2) + "\n")


def replay(archive_dir: Path, week: str, cfg: config.Config) -> dict:
    stored = archive.load_items(archive_dir, week)
    items = [Item(i.title, i.url, i.source, None, "") for i in stored.items]
    clusters = dedup.cluster_items(items)
    result = rank.rank_clusters(clusters, cfg, recent_stories(archive_dir, week))
    stories = sorted(result.stories, key=lambda s: s["score"], reverse=True)
    stories = stories[: cfg.max_items_per_digest]
    for story in stories:
        story["items"] = [i.title for cid in story["cluster_ids"] for i in clusters[cid]]
    before = archive.load_digest(archive_dir, week)["stories"]
    return {
        "week": week,
        "model": result.model,
        "fallback": result.fallback,
        "cost_usd": result.cost_usd,
        "output_tokens": result.output_tokens,
        "returned": len(result.stories),
        "bundled_before": sum(len(s["links"]) >= BUNDLE for s in before),
        "bundled_after": sum(len(s["items"]) >= BUNDLE for s in stories),
        "stories": stories,
    }


def main() -> int:
    archive_dir, weeks = Path(sys.argv[1]), sys.argv[2:]
    if spent() + RESERVE_USD * len(weeks) > BUDGET_USD:
        print(f"Refusing: ${spent():.2f} spent, {len(weeks)} calls could pass ${BUDGET_USD:.2f}")
        return 1
    cfg = config.load_config(ROOT / "config.toml")
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {week: pool.submit(replay, archive_dir, week, cfg) for week in weeks}
    for week, future in futures.items():
        if error := future.exception():
            print(f"{week} failed: {error}")
            record([{"what": f"replay {week} (failed, assumed)", "cost_usd": RESERVE_USD}])
            continue
        run = future.result()
        cost = RESERVE_USD if run["cost_usd"] is None else run["cost_usd"]
        record([{"what": f"replay {week}", "cost_usd": cost}])
        (OUT / f"{week}.json").write_text(json.dumps(run, indent=2) + "\n")
        print(
            f"{week}  {run['model']}{' (fallback)' if run['fallback'] else ''}  "
            f"stories merging {BUNDLE}+ items: {run['bundled_before']} -> {run['bundled_after']}  "
            f"returned {run['returned']}  out {run['output_tokens']}  ${cost:.3f}"
        )
        for story in run["stories"]:
            print(f"   {story['score']:>2}  x{len(story['items'])}  {story['title']}"
                  + (f"  <- {story['continues']}" if story["continues"] else ""))
    print(f"spent so far: ${spent():.2f} of ${BUDGET_USD:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
