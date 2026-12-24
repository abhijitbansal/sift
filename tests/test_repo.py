"""Checks on the repository's own automation and pinned dependencies."""

import re
import tomllib
from pathlib import Path

import pytest

from sift import cli

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def publish_workflow() -> str:
    return (WORKFLOWS / "publish.yml").read_text(encoding="utf-8")


def run_scripts(text: str) -> list[str]:
    """The shell text of every ``run:`` step."""
    scripts, lines = [], text.splitlines()
    for number, line in enumerate(lines):
        match = re.match(r"(\s*(?:- )?)run:\s*(.*)$", line)
        if not match:
            continue
        indent, inline = len(match.group(1)), match.group(2)
        if inline not in ("|", ">", ">-", "|-"):
            scripts.append(inline)
            continue
        block = []
        for following in lines[number + 1 :]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            block.append(following)
        scripts.append("\n".join(block))
    return scripts


@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=lambda p: p.name)
def test_actions_are_pinned_to_a_commit(path):
    uses = re.findall(r"uses:\s*(\S+)", path.read_text(encoding="utf-8"))

    uses = [u for u in uses if not u.startswith("./")]  # our own, at the same commit
    assert uses
    assert [u for u in uses if not re.search(r"@[0-9a-f]{40}$", u)] == []


def test_publish_schedule_and_triggers():
    text = publish_workflow()

    assert 'cron: "17 10,13,17,22 * * 0"' in text
    assert 'cron: "17 10 * * 1"' in text
    assert "workflow_dispatch:" in text
    assert "vars.SIFT_PUBLISH == 'on'" in text and "vars.SIFT_PUBLISH == 'on'" in site_workflow()
    assert "cancel-in-progress: true" not in text + site_workflow()


def site_workflow() -> str:
    return (ROOT / ".github" / "workflows" / "site.yml").read_text(encoding="utf-8")


def test_a_push_builds_the_site_and_can_never_rank():
    assert re.search(r"push:\s*\n\s*branches: \[main\]", site_workflow())
    assert "push:" not in publish_workflow()
    assert "secrets." not in site_workflow() and "sift rank" not in site_workflow()


def job(name: str) -> str:
    """The text of one job in the publish workflow."""
    jobs = re.split(r"(?m)^  (?=\w+:\n)", publish_workflow().split("\njobs:\n")[1])
    return next(text for text in jobs if text.startswith(f"{name}:"))


def test_the_key_reaches_only_the_ranking_step():
    steps = [s for s in re.split(r"\n      - ", publish_workflow()) if "secrets." in s]
    assert len(steps) == 1
    assert "secrets.ANTHROPIC_API_KEY" in steps[0] and "sift rank" in steps[0]
    assert "sift prepare" in job("prepare")  # the feeds are read without it


def test_no_job_both_runs_dependencies_and_can_write():
    for name in ("prepare", "rank"):
        assert "contents: write" not in job(name)
        assert job(name).count("persist-credentials: false") == 2
    assert "contents: write" not in site_workflow()
    for name in ("claim", "save"):
        assert "contents: write" in job(name)
        assert "uv " not in job(name) and "secrets." not in job(name)


def test_the_try_is_claimed_before_ranking_and_runs_never_overlap():
    assert "needs: [prepare, claim]" in job("rank")
    assert re.search(r"(?m)^concurrency:\n  group: publish$", publish_workflow())


def test_the_limit_on_paid_failures_is_the_same_in_both_places():
    script = (ROOT / "scripts" / "archive_branch.sh").read_text(encoding="utf-8")
    assert f"MAX_PAID_FAILURES={cli.MAX_PAID_FAILURES} " in script


def test_no_expression_is_interpolated_into_a_script():
    scripts = run_scripts(publish_workflow())

    assert any("sift rank" in s for s in scripts)
    assert [s for s in scripts if "${{" in s] == []


def test_only_the_monday_run_reports_a_missed_week():
    text = publish_workflow()

    assert "github.event.schedule == '17 10 * * 1'" in text
    assert 'title="Sift missed week $week"' in text
    assert "issues: write" in text


def test_old_automation_is_gone():
    assert not (WORKFLOWS / "feed-check.yml").exists()
    assert not (ROOT / "scripts" / "check_feeds.py").exists()
    assert not list((ROOT / "launchd").glob("*.plist"))


@pytest.mark.parametrize(
    "package, floor",
    [("pillow", (13, 0, 0)), ("anyio", (4, 14, 2)), ("certifi", (2026, 10, 18))],
)
def test_locked_versions_are_at_least(package, floor):
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    version = next(p["version"] for p in lock["package"] if p["name"] == package)

    assert tuple(int(part) for part in version.split(".")) >= floor


def test_a_rerun_cannot_rank_on_a_used_claim_or_overwrite_an_unsaved_issue():
    first_step = job("rank").split("    steps:\n")[1].split("\n\n")[0]
    assert "needs.claim.outputs.attempt" in first_step and "exit 1" in first_step
    assert "name: week-${{ github.run_attempt }}" in job("rank")
    assert "overwrite:" not in publish_workflow()


def test_what_the_feed_job_wrote_never_lands_in_the_checkout_that_has_the_key():
    assert "path: ${{ runner.temp }}/prepared" in job("rank")
    assert publish_workflow().count("enable-cache: false") == 2
