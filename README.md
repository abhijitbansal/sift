# Sift

The week in AI as a short list: ten stories, each about one event, published on
Sundays. Sift reads RSS and Atom feeds, drops what it has already considered,
groups duplicate headlines, makes **one** Claude API call to merge, score and
summarize, and builds a static site from the result.

**Live site:** https://abhijitbansal.github.io/sift/ — this week's issue, the
archive with search and storylines, an RSS feed and a JSON API.

## How it works

1. **Fetch** every configured feed. A dead feed is logged and skipped.
2. **Filter** out anything already considered, or more than a week older than the
   last published issue (at most 21 days back).
3. **Dedup** near-identical headlines by string similarity.
4. **Rank** with one Claude call. A refusal is tried once on a fallback model,
   and the issue records which model answered.
5. **Publish** the week as JSON, then build the site from those files.

On GitHub Actions the job runs on Sunday at 10:17 UTC and retries at 13:17,
17:17, 22:17 and Monday 10:17. A week that is already published is left alone.
A run stops without publishing if fewer than half the feeds answer, and after two
tries at the same week that may have cost money and produced nothing. Each try is
recorded in `attempts/<week>.json` before the API is called; delete that file from
the `archive` branch to allow more. If Monday's attempt fails the workflow opens a
GitHub issue; if GitHub never starts it, nothing does. After a failed run,
start the workflow again; use "Re-run failed jobs" only if ranking itself succeeded. A week with no issue shows
as a gap on the site.

Each issue is saved as `digests/<week>.json` and `digests/items/<week>.json`.
The workflow commits them to the repository's `archive` branch; a local run
writes them under `archive/`. Those files are the only history. Issue pages are
re-rendered when the design changes, but their content is not.

## Run your own copy

Each run makes a billed Claude API call on your own key.

1. Fork the repository and edit `config.toml` (see `config.example.toml`): your
   feeds, `interest_profile` and `site_url`.
2. Add a repository secret named `ANTHROPIC_API_KEY`.
3. Add a repository variable named `SIFT_PUBLISH` with the value `on`.
4. In the Pages settings, set the source to GitHub Actions, and enable workflows on
   the Actions tab (GitHub turns them off in a new fork).
5. Create an empty branch for your issues: `git switch --orphan archive && git commit
   --allow-empty -m "Start the archive" && git push origin archive && git switch main`.
6. Run the publish workflow once by hand from the Actions tab.

## Run it locally

Needs [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer.

```sh
uv sync
export ANTHROPIC_API_KEY=your-key
uv run sift run     # writes this week to archive/
uv run sift site    # builds the site into _site/
```

| Command | What it does |
|---|---|
| `uv run sift run` | Fetch, filter, dedup, one API call, write the week |
| `uv run sift run --dry-run` | Everything except the API call; prints what would be sent |
| `uv run sift site` | Build the site from the archive |
| `uv run sift add <feed-url>` | Check a feed resolves, then add it to `config.toml` |
| `uv run sift list` | List configured feeds with their weights |
| `uv run sift history` | Show what each issue cost |

The site build takes its dates from the issues, never from the clock, so two
builds of the same archive are identical.

## Steering the digest

All in `config.toml`:

- **`interest_profile`** — a paragraph on what counts as signal and what as noise.
- **feed `weight`** — above 1 ranks a source's stories higher, below 1 lower.
- **`min_score`** — 1 to 10; weaker stories are dropped.
- **`mute`** and **`boost`** — topics to rank down or up.

## Email (optional)

For local runs only: set `[email] enabled = true` in `config.toml` and provide the
SMTP password as `SIFT_SMTP_PASSWORD`. The workflow does not pass that password.

## JSON API

A new issue publishes on Sundays. Please scrape politely.

| Address | What it is |
|---|---|
| [`/llms.txt`](https://abhijitbansal.github.io/sift/llms.txt) | How to read the site, and the digest format |
| [`/digests/index.json`](https://abhijitbansal.github.io/sift/digests/index.json) | Every issue: week, dates, story count, cost and links |
| [`/digests/latest.json`](https://abhijitbansal.github.io/sift/digests/latest.json) | The newest issue in full |
| `/digests/<YYYY-WW>.json` | Any one issue |
| `/assets/search.json` | One entry per story |
| `/feed.xml` | RSS, one item per issue |

## Tests

```sh
uv run python -m pytest
uv run python -m pytest --cov=sift
```

The tests of the browser scripts run under `node` and are skipped without it.

## Fonts

Cover cards use Bricolage Grotesque and DM Mono, bundled in `src/sift/fonts/`
under the SIL Open Font License.

## License

MIT — see [LICENSE](LICENSE).
