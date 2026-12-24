# Sift v3, "the fall": design

Status: approved 2026-12-24 (3D scene, $5 test budget). Date: 2026-12-24.

## Why

Sift promises one reader the few AI stories that matter, every week. Over 26 weeks it
missed 5, left 6 of its 20 feeds silent, and bundled 5 or more items into 47 of 210 stories. The
site explains the tool instead of showing the news.

## Goals

1. An issue every week, or a visible gap and an alert.
2. Ten distinct stories, each about one event.
3. A home page that is this week's issue, told by scrolling.
4. An archive worth returning to: search, storylines, what got cut.

**Non-goals:** accounts, multiple readers, X, paid sources, read/skip feedback (later).

**Failure even if it works:** animation that delays reading the news; a site that hides a
missed week; anything that needs weekly care.

## Decided by the owner

- News first, for readers. The explainer pages fold into one About page.
- The weekly job runs on GitHub Actions.
- `claude-opus-5-6`, one call per issue, with a fallback model.
- X is dropped.

## Part 1: a dependable pipeline

**Data moves off `main`.** `main` is protected and the Actions token cannot push to it.
Rather than weaken that, issues live on an unprotected `archive` branch, and Pages deploys
from an Actions build. Public URLs do not change. `main` holds code only, which also ends
the stale-`main` trap.

**The archive is the memory.** Each run commits `digests/<week>.json` and
`digests/items/<week>.json` (title, url, source, published date, and the story it joined,
if any). The seen-URL check reads those files, so no database has to survive between runs.
All 1,901 past items are exported from the existing database once.

**Schedule.** Sunday 10:17 UTC, then 13:17, 17:17, 22:17, and Monday 10:17. A run exits at
once if the week is already published. After the last failure the workflow opens a GitHub
issue. The age limit becomes "since the last published issue", capped at 21 days, so a
missed week is caught up instead of lost.

**Ranking.**
- The model may leave clusters out. A story is one event or announcement; roundups by one
  author are not a story.
- Effort is set explicitly. `cost.py` gains current prices, and an unknown model is
  reported as unknown instead of being priced as Opus.
- A refusal is retried once on a permitted fallback model, in our own code, because the
  API's built-in fallback can skip requests that use a schema. The issue records which model answered.
- The prompt includes recent story titles, and each story may name one it continues. That
  gives storylines without a second call.

**Sources.** Remove the X feeds. Point SemiAnalysis and Karpathy at their current feeds.
Read arXiv through its API, capped at 25 papers a week. Add one feed that covers Ford and
AI: only one Ford story has arrived in six months, so the watchlist had nothing to boost.
A feed is "live" only if it produced something within 45 days.

## Part 2: the site

    +------------------------------------------+
    |  Sift.        This week  Archive  About  |
    |  Week 51: the lead headline              |   readable at once
    |      . : ' .  102 new items  . ' :       |
    +------------------------------------------+
    |      ====== seen / stale ======          |   scroll drives the fall
    |        ===== duplicates =====            |   (pinned, about 3 screens)
    |          ==== ranked ====                |
    |             10 stories                   |
    +------------------------------------------+
    |  1  Story, summary, why, sources         |   normal reading
    |  2  ...                                  |
    +------------------------------------------+
    |  What fell through: the other 90         |
    |  <- wk 26 ...  [gap] ... wk 51 ->        |   sideways timeline
    +------------------------------------------+

- Every block is a real item from that week, coloured by category if it survived. Counts
  are that week's own.
- A "Skip to stories" link is always visible, and the headline shows before any animation.
- **Archive:** timeline with gaps, search across every story, storyline pages.
- **Feeds:** RSS for the digest. The JSON API keeps its paths and fields; new fields are
  additive.
- **About:** how it works, guide and sources, rewritten to be true. Old page URLs redirect.
- Issue pages stay self-contained and script-light, because they are also email.
- The Ultraviolet palette, both themes and the isometric style stay.

## Approaches for the scroll scene

| | What you get | Trade-off |
|---|---|---|
| **A. Real 3D (three.js), recommended** | Tumbling blocks and a camera that follows them down through the sieve | One vendored MIT library, loaded after the text; needs a phone performance budget |
| B. Animated SVG and CSS | Today's flat isometric look, set moving; no library | Blocks slide but cannot tumble, and the camera is fixed |
| C. Pre-rendered video, scrubbed by scroll | The most cinematic | Must be rendered every week, heavy to load, cannot use live data or themes |

A keeps B's still image as its fallback for reduced motion, no JavaScript, and weak devices.

## Limits the build must meet

- Text readable before the 3D code loads. Scene code at most 200 KB compressed.
- 50 frames per second or better in the scene on a mid-range phone, else the still image.
- Two rebuilds from the same data are byte-identical.
- Coverage stays at or above 80%, test first.

## Order of work

1. **Reachability check.** A manual workflow fetches every feed from GitHub's servers, with
   no API key. Some publishers block cloud servers. If important feeds fail, stop and
   revisit the choice of Actions.
2. Pipeline: archive branch, retries, ranking, sources, dependency updates.
3. Site: home scene, archive, search, storylines, About, RSS.
4. Cutover: Sunday Dec 27 still publishes from the Mac. Afterwards: export the history, add
   the key, switch Pages to Actions, run once by hand, check it, then unload the Mac job.
   The Mac clone stays as the way back.

Each part is its own tested commit series on `feat/the-fall`, with one PR.

## Needs the owner

- Adding `ANTHROPIC_API_KEY` as a repository secret, typed by the owner.
- Test budget: up to $5 of API calls to compare prompts on past weeks and to backfill
  storylines.
- Approval at cutover to switch the Pages source and unload the Mac job.

## Left to the builder

Item file field names, search index format, camera path, fallback effort level, and which
feed to use for Ford (free, and tested first).

## Open risks

- GitHub disables schedules in public repositories after 60 days without activity. Weekly
  commits to `archive` probably count, but that is unconfirmed. The home page will say when
  the newest issue is more than 9 days old.
- Scheduled runs can start late. The retry times absorb that.
- Cover cards use macOS fonts today; the workflow must bundle its own.
