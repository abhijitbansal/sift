"""CLI tests: every command against a temporary archive, with no network and no API."""

import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import sift
from sift import archive, cli, fetch, rank
from sift.archive import ItemRecord, WeekItems

SUNDAY = datetime(2026, 12, 27, 10, 17, tzinfo=timezone.utc)  # ends ISO week 2026-52
MONDAY = SUNDAY + timedelta(days=1)

EMAIL_BLOCK = (
    '\n[email]\nenabled = true\nhost = "smtp.example.com"\n'
    'from = "a@b.com"\nto = "c@d.com"\n'
)


def write_cfg(tmp_path, sift_lines="", feeds="", extra=""):
    feeds = feeds or '[[feeds]]\nname = "F"\nurl = "https://f"\n'
    path = tmp_path / "config.toml"
    path.write_text(
        f'[sift]\ninterest_profile = "x"\n{sift_lines}\n\n{feeds}{extra}', encoding="utf-8"
    )
    return path


def run_cli(cfg, *args):
    return cli.main(["--config", str(cfg), *args])


def item(title, days_old=1, source="F", url=None, now=SUNDAY):
    published = None if days_old is None else now - timedelta(days=days_old)
    url = url or "https://x.test/" + title.lower().replace(" ", "-")
    return fetch.Item(title, url, source, published, "summary")


def story(title, cluster_ids, score=8, **extra):
    return {
        "cluster_ids": cluster_ids, "title": title, "category": "tooling", "score": score,
        "rationale": "r", "summary": "One. Two.", "needs_verification": False,
        "continues": None, **extra,
    }


def seed_week(root, week, titles=("Old story",), items=(), run=None):
    digest = {"week": week, "stories": [story(t, [0]) | {"links": []} for t in titles]}
    if run is not None:
        digest["run"] = run
    items = items or (f"https://x.test/considered-in-{week}",)
    records = tuple(ItemRecord(url, url, "F", None, 0, None) for url in items)
    archive.write_week(root / "archive", digest, WeekItems(week, records))


class Pipeline:
    """Fakes for the two things a run reaches outside for: feeds and the model."""

    def __init__(self, monkeypatch, now=SUNDAY):
        self.items = [item("Alpha agents ship")]
        self.results = [fetch.FeedResult("F", "https://f", 1, ok=True)]
        self.stories = None
        self.cost_usd = 0.25
        self.calls = []
        monkeypatch.setattr(fetch, "fetch_all", lambda feeds: (self.items, self.results))
        monkeypatch.setattr(rank, "rank_clusters", self.rank)
        self.at(monkeypatch, now)

    def at(self, monkeypatch, now):
        monkeypatch.setattr(cli, "_now", lambda: now)

    def rank(self, clusters, config, recent):
        self.calls.append(SimpleNamespace(clusters=clusters, recent=recent))
        stories = self.stories
        if stories is None:
            stories = [story(c[0].title, [i]) for i, c in enumerate(clusters)]
        return rank.RankResult(stories, "claude-opus-5-6", 1000, 500, False, self.cost_usd)

    def ranked_titles(self):
        return sorted(i.title for cluster in self.calls[-1].clusters for i in cluster)


@pytest.fixture
def pipeline(monkeypatch):
    return Pipeline(monkeypatch)


def published(root, week="2026-52"):
    store = root / "archive"
    return archive.load_digest(store, week), archive.load_items(store, week)


# --- week labels ----------------------------------------------------------


@pytest.mark.parametrize(
    "when, week",
    [
        (datetime(2026, 6, 28, tzinfo=timezone.utc), "2026-26"),  # a Sunday
        (datetime(2026, 6, 29, 2, 8, tzinfo=timezone.utc), "2026-26"),  # Monday UTC
        (datetime(2026, 7, 1, tzinfo=timezone.utc), "2026-26"),
        (datetime(2026, 7, 5, tzinfo=timezone.utc), "2026-27"),
    ],
)
def test_week_id_labels_the_most_recently_completed_week(when, week):
    assert cli.week_id(when) == week


# --- sift run -------------------------------------------------------------


def test_run_writes_the_two_archive_files_and_nothing_else(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    pipeline.results = [fetch.FeedResult("F", "https://f", 1, ok=True, newest=SUNDAY, live=True)]

    assert run_cli(cfg, "run") == 0

    digest, items = published(tmp_path)
    assert digest["run"] == {
        "model": "claude-opus-5-6", "fallback": False,
        "input_tokens": 1000, "output_tokens": 500, "cost_usd": 0.25,
    }
    assert digest["cost_usd"] == 0.25
    assert digest["stories"][0]["continues"] is None
    assert digest["sources_scanned"] == [
        {"name": "F", "count": 1, "ok": True, "live": True, "newest": SUNDAY.isoformat()}
    ]
    record = items.items[0]
    assert (record.cluster, record.story, record.source) == (0, 1, "F")
    assert record.published == (SUNDAY - timedelta(days=1)).isoformat()
    written = sorted(
        p.relative_to(tmp_path).as_posix()
        for p in tmp_path.rglob("*")
        if p.is_file() and p.parts[len(tmp_path.parts)] != "logs"
    )
    assert written == [
        "archive/attempts/2026-52.json", "archive/digests/2026-52.json",
        "archive/digests/items/2026-52.json", "config.toml",
    ]


def test_second_run_makes_no_api_call(tmp_path, pipeline, monkeypatch, capsys):
    cfg = write_cfg(tmp_path)
    assert run_cli(cfg, "run") == 0
    pipeline.at(monkeypatch, MONDAY)

    assert run_cli(cfg, "run") == 0

    assert len(pipeline.calls) == 1
    assert "already published" in capsys.readouterr().out


def test_monday_after_a_failed_sunday_publishes_the_week_that_ended(
    tmp_path, pipeline, monkeypatch
):
    cfg = write_cfg(tmp_path)
    pipeline.at(monkeypatch, MONDAY)

    assert run_cli(cfg, "run") == 0

    assert archive.published_weeks(tmp_path / "archive") == ["2026-52"]


@pytest.mark.parametrize(
    "last_week, days_old, kept",
    [
        ("2026-51", 13, True),   # the week before last issue: a late or failed feed
        ("2026-51", 15, False),  # older than that
        ("2026-49", 20, True),   # three issues ago: the gap is caught up
        ("2026-45", 20, True),   # long gap: still only 21 days back
        ("2026-45", 22, False),
        (None, 7, True),         # first ever issue looks back 8 days
        (None, 9, False),
    ],
)
def test_age_limit_is_a_week_before_the_last_issue_at_most_21_days_back(
    tmp_path, pipeline, last_week, days_old, kept
):
    cfg = write_cfg(tmp_path)
    if last_week:
        seed_week(tmp_path, last_week)
    pipeline.items = [item("Aged item", days_old), item("Fresh one", 0)]

    assert run_cli(cfg, "run") == 0

    assert ("Aged item" in pipeline.ranked_titles()) is kept


def test_counts_cover_every_fetched_item(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    seed_week(tmp_path, "2026-51", items=["https://x.test/already-considered"])
    pipeline.items = [
        item("Already considered"),
        item("Too old to matter", days_old=30),
        item("Fresh agents ship"),
        item("Undated but new", days_old=None),
    ]

    assert run_cli(cfg, "run") == 0

    _, items = published(tmp_path)
    assert (items.fetched, items.seen, items.stale, len(items.items)) == (4, 1, 1, 2)
    assert pipeline.ranked_titles() == ["Fresh agents ship", "Undated but new"]


def test_ranks_follow_the_final_order_and_dropped_items_get_null(tmp_path, pipeline):
    feeds = (
        '[[feeds]]\nname = "F"\nurl = "https://f"\n\n'
        '[[feeds]]\nname = "Trusted"\nurl = "https://t"\nweight = 2.0\n'
    )
    cfg = write_cfg(tmp_path, "max_items_per_digest = 2\nmin_score = 4", feeds)
    pipeline.items = [
        item("Alpha agents ship"),
        item("Bravo chip fab opens", source="Trusted"),
        item("Charlie policy vote"),
        item("Delta funding round"),
        item("Echo left out entirely"),
    ]
    pipeline.stories = [
        story("A", [0], score=7),
        story("B", [1], score=5),  # weighted to 10, so it overtakes A
        story("C", [2], score=6),  # over the cap
        story("D", [3], score=2),  # under min_score
    ]

    assert run_cli(cfg, "run") == 0

    digest, items = published(tmp_path)
    assert [s["title"] for s in digest["stories"]] == ["B", "A"]
    assert {i.title.split()[0]: i.story for i in items.items} == {
        "Alpha": 2, "Bravo": 1, "Charlie": None, "Delta": None, "Echo": None,
    }


def test_a_cluster_in_two_stories_counts_for_the_higher_ranked(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    pipeline.stories = [story("low", [0], score=3), story("high", [0], score=9)]

    assert run_cli(cfg, "run") == 0

    _, items = published(tmp_path)
    assert items.items[0].story == 1


def test_run_passes_the_last_six_issues_as_recent_stories(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    for number in range(44, 52):
        seed_week(tmp_path, f"2026-{number}", titles=(f"Lead {number}", f"Second {number}"))

    assert run_cli(cfg, "run") == 0

    recent = pipeline.calls[0].recent
    assert recent[0] == {"id": "2026-51#1", "title": "Lead 51"}
    assert recent[1] == {"id": "2026-51#2", "title": "Second 51"}
    assert {entry["id"].split("#")[0] for entry in recent} == {
        f"2026-{n}" for n in range(46, 52)
    }


def test_force_republishes_and_adds_the_earlier_cost(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    seed_week(tmp_path, "2026-51", titles=("Previous issue",))
    assert run_cli(cfg, "run") == 0

    assert run_cli(cfg, "run", "--force") == 0

    digest, items = published(tmp_path)
    assert digest["run"]["cost_usd"] == digest["cost_usd"] == 0.5
    assert digest["run"]["input_tokens"] == 2000
    assert digest["run"]["output_tokens"] == 1000
    # The week's own items are not "already seen" when it is rebuilt.
    assert (items.seen, len(items.items)) == (0, 1)
    assert [e["id"] for e in pipeline.calls[1].recent] == ["2026-51#1"]


def test_force_measures_age_from_the_issue_before_this_one(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    seed_week(tmp_path, "2026-51")
    seed_week(tmp_path, "2026-52")
    pipeline.items = [item("Midweek item", days_old=5)]

    assert run_cli(cfg, "run", "--force") == 0

    assert pipeline.ranked_titles() == ["Midweek item"]


def test_an_unknown_cost_stays_unknown(tmp_path, pipeline, capsys):
    cfg = write_cfg(tmp_path)
    pipeline.cost_usd = None

    assert run_cli(cfg, "run") == 0

    digest, _ = published(tmp_path)
    assert "cost_usd" not in digest
    assert digest["run"]["cost_usd"] is None
    assert run_cli(cfg, "history") == 0
    assert "unknown" in capsys.readouterr().out


@pytest.mark.parametrize(
    "items, stories",
    [([], None), ([item("Old news", days_old=40)], None), ([item("Weak")], [])],
    ids=["nothing fetched", "nothing fresh", "no story ranked"],
)
def test_a_run_with_no_issue_to_publish_fails(tmp_path, pipeline, items, stories):
    cfg = write_cfg(tmp_path)
    pipeline.items = items
    pipeline.stories = stories

    assert run_cli(cfg, "run") == 1  # so the workflow can raise the alarm

    assert archive.published_weeks(tmp_path / "archive") == []


def test_a_corrupt_week_stops_the_run_before_any_spend(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    seed_week(tmp_path, "2026-51")
    (tmp_path / "archive" / "digests" / "items" / "2026-51.json").write_text("{half")

    assert run_cli(cfg, "run") == 1

    assert pipeline.calls == []


def test_dry_run_prints_the_prompt_and_writes_nothing(tmp_path, pipeline, capsys):
    cfg = write_cfg(tmp_path)
    seed_week(tmp_path, "2026-52", titles=("Already out",))
    seed_week(tmp_path, "2026-51", titles=("Last week",))

    assert run_cli(cfg, "run", "--dry-run") == 0

    out = capsys.readouterr().out
    assert "[dry-run]" in out and "Reader interest profile" in out
    assert "2026-51#1" in out
    assert pipeline.calls == []
    assert published(tmp_path)[0]["stories"][0]["title"] == "Already out"


def test_run_emails_the_issue_and_a_mail_failure_does_not_fail_it(
    tmp_path, pipeline, monkeypatch
):
    cfg = write_cfg(tmp_path, extra=EMAIL_BLOCK)
    sent = []
    monkeypatch.setenv("SIFT_SMTP_PASSWORD", "pw")
    monkeypatch.setattr("sift.deliver._smtp_transport", lambda c, pw, msg: sent.append(msg))

    assert run_cli(cfg, "run") == 0
    assert "Alpha agents ship" in sent[0].get_body(("html",)).get_content()

    from sift import deliver

    def broken(*args):
        raise deliver.DeliveryError("smtp down")

    monkeypatch.setattr("sift.deliver._smtp_transport", broken)
    assert run_cli(cfg, "run", "--force") == 0


# --- other commands -------------------------------------------------------


def test_history_empty(tmp_path, capsys):
    assert run_cli(write_cfg(tmp_path), "history") == 0

    assert "No digests recorded yet" in capsys.readouterr().out


def test_history_reads_the_archive_and_totals_the_cost(tmp_path, capsys):
    cfg = write_cfg(tmp_path)
    spend = {"model": "claude-opus-4-8", "input_tokens": 1000, "output_tokens": 500}
    seed_week(tmp_path, "2026-50", run=spend | {"cost_usd": 0.0175})
    seed_week(tmp_path, "2026-51", run=spend | {"cost_usd": 0.02})

    assert run_cli(cfg, "history") == 0

    out = capsys.readouterr().out
    assert out.index("2026-51") < out.index("2026-50")
    assert "claude-opus-4-8" in out and "$0.0175" in out
    assert "Total across 2 issues: $0.0375" in out


def test_list_prints_feeds(tmp_path, capsys):
    assert run_cli(write_cfg(tmp_path), "list") == 0

    assert "F: https://f" in capsys.readouterr().out


def test_email_command_errors_when_disabled(tmp_path, capsys):
    assert run_cli(write_cfg(tmp_path), "email", "2026-26") == 1

    assert "not enabled" in capsys.readouterr().err


@pytest.mark.parametrize("week", ["2026-99", "../../config"])
def test_email_command_errors_when_the_week_is_not_published(tmp_path, capsys, week):
    cfg = write_cfg(tmp_path, extra=EMAIL_BLOCK)

    assert run_cli(cfg, "email", week) == 1

    assert "No digest found" in capsys.readouterr().err


def test_email_command_renders_the_week_from_the_archive(tmp_path, capsys, monkeypatch):
    cfg = write_cfg(tmp_path, extra=EMAIL_BLOCK)
    seed_week(tmp_path, "2026-26", titles=("Archived headline",))
    sent = []
    monkeypatch.setenv("SIFT_SMTP_PASSWORD", "pw")
    monkeypatch.setattr("sift.deliver._smtp_transport", lambda c, pw, msg: sent.append(msg))

    assert run_cli(cfg, "email", "2026-26") == 0

    assert "Archived headline" in sent[0].get_body(("html",)).get_content()
    assert "Emailed digest 2026-26" in capsys.readouterr().out


def stub_site(monkeypatch):
    calls = []

    def build_site(archive_dir, out, cfg, content):
        calls.append((archive_dir, out, content))
        return 3

    fake = SimpleNamespace(build_site=build_site)
    monkeypatch.setitem(sys.modules, "sift.site", fake)
    monkeypatch.setattr(sift, "site", fake, raising=False)
    return calls


def test_site_command_defaults(tmp_path, capsys, monkeypatch):
    calls = stub_site(monkeypatch)

    assert run_cli(write_cfg(tmp_path), "site") == 0

    assert calls == [(tmp_path / "archive", tmp_path / "_site", tmp_path / "content")]
    assert "Built 3 site page(s)" in capsys.readouterr().out


def test_site_command_takes_archive_and_out(tmp_path, monkeypatch):
    calls = stub_site(monkeypatch)
    args = ["site", "--archive", str(tmp_path / "a"), "--out", str(tmp_path / "o")]

    assert run_cli(write_cfg(tmp_path), *args) == 0

    assert calls == [(tmp_path / "a", tmp_path / "o", tmp_path / "content")]


def test_add_x_is_gone(tmp_path):
    with pytest.raises(SystemExit):
        run_cli(write_cfg(tmp_path), "add-x", "karpathy")


def test_add_command_rejects_unresolvable_url(tmp_path, capsys, monkeypatch):
    import httpx

    def boom(*args, **kwargs):
        raise httpx.ConnectError("boom")

    monkeypatch.setattr(httpx, "get", boom)

    assert run_cli(write_cfg(tmp_path), "add", "https://nope.example.com") == 1

    assert "did not resolve" in capsys.readouterr().err


def test_add_command_appends_a_valid_feed(tmp_path, monkeypatch):
    cfg = write_cfg(tmp_path)
    monkeypatch.setattr(cli, "_validate_feed", lambda url: ("New Blog", None))

    assert run_cli(cfg, "add", "https://new.example.com/feed") == 0

    assert 'name = "New Blog"' in cfg.read_text(encoding="utf-8")


# --- the unattended job ----------------------------------------------------


def attempts(root, week="2026-52"):
    return archive.attempts(root / "archive", week)


def test_a_paid_run_with_nothing_to_publish_is_recorded(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    pipeline.stories = []

    assert run_cli(cfg, "run") == 1

    assert archive.published_weeks(tmp_path / "archive") == []
    assert [a["cost_usd"] for a in attempts(tmp_path)] == [0.25]


def test_two_paid_failures_stop_further_spending(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    pipeline.stories = []

    assert [run_cli(cfg, "run") for _ in range(4)] == [1, 1, 1, 1]

    assert len(pipeline.calls) == 2


def test_an_unusable_answer_is_recorded_with_its_cost(tmp_path, pipeline, monkeypatch):
    def refuse(*args):
        raise rank.RankError("refused", input_tokens=10, output_tokens=5, cost_usd=0.1)

    monkeypatch.setattr(rank, "rank_clusters", refuse)

    assert run_cli(write_cfg(tmp_path), "run") == 1

    assert attempts(tmp_path)[0]["cost_usd"] == 0.1
    assert "refused" in attempts(tmp_path)[0]["reason"]


def test_an_error_before_any_answer_is_not_counted_as_paid(tmp_path, pipeline, monkeypatch):
    def drop(*args):
        raise rank.RankError("no route", cost_usd=0.0, paid=False)

    monkeypatch.setattr(rank, "rank_clusters", drop)

    cfg = write_cfg(tmp_path)
    assert [run_cli(cfg, "run") for _ in range(5)] == [1] * 5
    assert {a["status"] for a in attempts(tmp_path)} == {"unpaid"}


def test_the_issue_reports_what_its_failed_tries_cost(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    pipeline.stories = []
    run_cli(cfg, "run")
    pipeline.stories = None

    assert run_cli(cfg, "run") == 0

    digest, _ = published(tmp_path)
    assert digest["run"]["cost_usd"] == digest["cost_usd"] == 0.5


@pytest.mark.parametrize("ok, code, calls", [(1, 1, 0), (2, 0, 1)])
def test_a_run_needs_at_least_half_its_feeds(tmp_path, pipeline, ok, code, calls):
    pipeline.results = [
        fetch.FeedResult(f"F{n}", f"https://f/{n}", 1, ok=n < ok) for n in range(4)
    ]

    assert run_cli(write_cfg(tmp_path), "run") == code

    assert len(pipeline.calls) == calls


def test_a_damaged_issue_is_not_taken_for_published(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    run_cli(cfg, "run")
    (tmp_path / "archive" / "digests" / "2026-52.json").write_text('{"week": "2026', "utf-8")

    assert run_cli(cfg, "run") == 1

    assert len(pipeline.calls) == 1


def test_the_site_build_fails_if_the_newest_issue_is_unusable(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    seed_week(tmp_path, "2026-51")
    assert run_cli(cfg, "site") == 0
    seed_week(tmp_path, "2026-52", titles=("",))

    assert run_cli(cfg, "site") == 1


def test_any_email_error_keeps_the_issue(tmp_path, pipeline, monkeypatch):
    from sift import deliver

    def boom(*args):
        raise ValueError("bad header")

    monkeypatch.setattr(deliver, "send_digest", boom)

    assert run_cli(write_cfg(tmp_path, extra=EMAIL_BLOCK), "run") == 0


def test_the_try_is_on_record_before_the_api_is_called(tmp_path, pipeline, monkeypatch):
    seen = []

    def killed(*args):
        seen.extend(attempts(tmp_path))
        raise KeyboardInterrupt

    monkeypatch.setattr(rank, "rank_clusters", killed)
    with pytest.raises(KeyboardInterrupt):
        run_cli(write_cfg(tmp_path), "run")

    assert [a["status"] for a in seen] == ["started"]
    assert [a["status"] for a in attempts(tmp_path)] == ["started"]  # and it still counts


def test_a_run_in_two_halves_publishes_the_same_issue(tmp_path, pipeline):
    cfg, half = write_cfg(tmp_path), tmp_path / "prepared.json"
    assert run_cli(cfg, "run") == 0
    whole = published(tmp_path)
    other = tmp_path / "other"

    assert run_cli(cfg, "prepare", "--archive", str(other), "--out", str(half)) == 0
    assert len(pipeline.calls) == 1
    archive.save_attempts(other, "2026-52", [{"status": "started", "run": "7"}])
    assert run_cli(cfg, "rank", str(half), "--archive", str(other)) == 0

    assert (archive.load_digest(other, "2026-52"), archive.load_items(other, "2026-52")) == whole
    (claimed,) = archive.attempts(other, "2026-52")
    assert (claimed["run"], claimed["status"], claimed["cost_usd"]) == ("7", "published", 0.25)


def test_prepare_writes_nothing_for_a_published_week(tmp_path, pipeline):
    cfg, half = write_cfg(tmp_path), tmp_path / "prepared.json"
    run_cli(cfg, "run")
    assert run_cli(cfg, "prepare", "--out", str(half)) == 0
    assert not half.exists()


def test_a_story_the_site_cannot_show_is_never_published(tmp_path, pipeline):
    pipeline.stories = [story("\x00", [0])]
    assert run_cli(write_cfg(tmp_path), "run") == 1
    assert archive.published_weeks(tmp_path / "archive") == []
    assert attempts(tmp_path)[0]["status"] == "failed"


def test_force_counts_every_rebuild_and_repairs_a_damaged_issue(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    run_cli(cfg, "run")
    stories, pipeline.stories = pipeline.stories, []
    assert run_cli(cfg, "run", "--force") == 1
    pipeline.stories = stories
    assert run_cli(cfg, "run", "--force") == 0
    assert published(tmp_path)[0]["run"]["cost_usd"] == 0.75

    (tmp_path / "archive" / "digests" / "2026-52.json").write_text("{", "utf-8")
    assert run_cli(cfg, "run", "--force") == 0
    assert published(tmp_path)[0]["run"]["cost_usd"] is None  # honestly unknown


def test_two_stories_on_one_cluster_become_one(tmp_path, pipeline):
    pipeline.items = [item("Alpha agents ship"), item("Bravo chip fab opens")]
    pipeline.stories = [story("both", [0, 1], score=8), story("again", [0], score=8)]
    assert run_cli(write_cfg(tmp_path), "run") == 0
    assert [s["title"] for s in published(tmp_path)[0]["stories"]] == ["both"]


def test_a_claim_ranks_only_once(tmp_path, pipeline):
    cfg, half, root = write_cfg(tmp_path), tmp_path / "prepared.json", tmp_path / "archive"
    pipeline.stories = []
    run_cli(cfg, "prepare", "--out", str(half))
    assert run_cli(cfg, "rank", str(half)) == 1  # no claim at all
    archive.save_attempts(root, "2026-52", [{"status": "started"}])
    assert [run_cli(cfg, "rank", str(half)) for _ in range(4)] == [1] * 4
    assert len(pipeline.calls) == 1


def test_a_killed_local_run_counts_every_time(tmp_path, pipeline, monkeypatch):
    calls = []

    def killed(*args):
        calls.append(1)
        raise KeyboardInterrupt

    monkeypatch.setattr(rank, "rank_clusters", killed)
    for _ in range(2):
        with pytest.raises(KeyboardInterrupt):
            run_cli(write_cfg(tmp_path), "run")
    assert run_cli(write_cfg(tmp_path), "run") == 1
    assert len(calls) == 2


def test_a_week_can_be_redone_after_its_digest_is_deleted(tmp_path, pipeline):
    cfg = write_cfg(tmp_path)
    run_cli(cfg, "run")
    (tmp_path / "archive" / "digests" / "2026-52.json").unlink()
    assert run_cli(cfg, "run") == 0


@pytest.mark.parametrize("old, new", [("2026-52", "../../out"), ("https://", "javascript://")])
def test_a_tampered_prepared_file_is_refused(tmp_path, pipeline, old, new):
    cfg, half = write_cfg(tmp_path), tmp_path / "prepared.json"
    run_cli(cfg, "prepare", "--out", str(half))
    half.write_text(half.read_text("utf-8").replace(old, new), "utf-8")
    assert run_cli(cfg, "rank", str(half)) == 1
    assert pipeline.calls == []
