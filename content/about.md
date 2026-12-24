# About Sift

Sift is the week in AI as a short list: ten stories, each about one event, with
a summary, the reason it ranked and links to the sources. A new issue is
published on Sunday. It also shows what it left out: this week's page lists
every item that was considered and did not make a story, under "What fell
through". A week with no issue shows as a gap.

<!--sift:sieve-->

## How it works {#how-it-works}

<!--sift:pipeline-->

**One call.** An issue takes one Claude call. It reads the week's items, decides
which ones describe the same event, picks the stories, scores each from 1 to 10
against a written interest profile, writes the summaries and flags claims that
do not come from a primary source. If the model refuses, the call is tried once
on a fallback model, and the issue records which one answered. Everything else
is ordinary code.

**Schedule.** GitHub Actions runs on Sunday at 10:17 UTC and tries again at
13:17, 17:17, 22:17 and on Monday at 10:17. A run stops at once if the week is
already published, if fewer than half the feeds answer, or if two paid tries at
that week have failed. If the last attempt fails, the workflow opens a GitHub
issue. The next issue then reaches back up to 21 days, as far as each feed still
lists its older items. The missed week still shows as a gap. GitHub can
start scheduled runs late.

**Storage.** Each week is saved as JSON on the repository's `archive` branch:
the issue itself, and every item that was considered for it. Those files are the
only history there is, and this site is built from them.

**Changes.** Issues are re-rendered when the design changes, but their
content is not. An old issue may look new; what it says is what was published.

## Categories

Each story is filed into one of five, each with its own shape and colour.

<!--sift:category-glyphs-->

## Sources {#sources}

These are the feeds Sift reads. A weight below 1 ranks a source's stories lower
and a weight above 1 ranks them higher. The category beside a name is a hint to
the model.

<!--sift:sources-->

## Run your own copy {#run-your-own}

The code is at [github.com/abhijitbansal/sift](https://github.com/abhijitbansal/sift),
under the MIT licence. Each run makes a billed Claude API call on your own key.

To publish from your own fork:

1. Edit `config.toml`: your feeds, your `interest_profile` and your `site_url`.
2. Add a repository secret named `ANTHROPIC_API_KEY`.
3. Add a repository variable named `SIFT_PUBLISH` with the value `on`.
4. In the Pages settings, set the source to GitHub Actions, and enable workflows on
   the Actions tab (GitHub turns them off in a new fork).
5. Create an empty branch for your issues: `git switch --orphan archive && git commit
   --allow-empty -m "Start the archive" && git push origin archive && git switch main`.
6. Run the publish workflow once by hand from the Actions tab.

To try it on your own machine, with [uv](https://docs.astral.sh/uv/) and
Python 3.11 or newer:

```sh
uv sync
export ANTHROPIC_API_KEY=your-key
uv run sift run     # writes this week to archive/
uv run sift site    # builds the site into _site/
```

`uv run sift run --dry-run` prints what would be sent without calling the API.

## JSON API and feeds {#api}

Scrape politely: this changes once a week.

| Address | What it is |
|---|---|
| [`llms.txt`](llms.txt) | How to read the site, and the digest format |
| [`digests/index.json`](digests/index.json) | Every issue: week, dates, story count, cost and links |
| [`digests/latest.json`](digests/latest.json) | The newest issue in full |
| `digests/<YYYY-WW>.json` | Any one issue, for example `digests/2026-26.json` |
| [`assets/search.json`](assets/search.json) | One entry per story, as used by search |
| [`feed.xml`](feed.xml) | RSS, one item per issue |
