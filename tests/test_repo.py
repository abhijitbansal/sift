"""Checks on the repository's own automation and pinned dependencies."""

import re
import tomllib
from pathlib import Path

import pytest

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

    assert uses
    assert [u for u in uses if not re.search(r"@[0-9a-f]{40}$", u)] == []


def test_publish_schedule_and_triggers():
    text = publish_workflow()

    assert 'cron: "17 10,13,17,22 * * 0"' in text
    assert 'cron: "17 10 * * 1"' in text
    assert "workflow_dispatch:" in text
    assert re.search(r"push:\s*\n\s*branches: \[main\]", text)
    assert "vars.SIFT_PUBLISH == 'on'" in text
    assert "cancel-in-progress: true" not in text


def job(name: str) -> str:
    """The text of one job in the publish workflow."""
    jobs = re.split(r"(?m)^  (?=\w+:\n)", publish_workflow().split("\njobs:\n")[1])
    return next(text for text in jobs if text.startswith(f"{name}:"))


def test_the_key_reaches_only_the_ranking_step():
    text = publish_workflow()
    lines = [line for line in text.splitlines() if "secrets.ANTHROPIC_API_KEY" in line]
    steps = [s for s in re.split(r"\n      - ", text) if "secrets.ANTHROPIC_API_KEY" in s]

    assert len(lines) == 1
    assert len(steps) == 1 and "sift run" in steps[0]
    assert "github.event_name != 'push'" in job("rank")  # a push only rebuilds


def test_no_job_both_runs_dependencies_and_can_write():
    for name in ("rank", "build"):
        assert "contents: write" not in job(name)
        assert job(name).count("persist-credentials: false") == 2
    assert "uv " not in job("commit") and "secrets." not in job("commit")
    assert "contents: write" in job("commit")


def test_a_push_cannot_cancel_a_waiting_weekly_run():
    groups = {name: re.search(r"group: (\S+)", job(name)).group(1) for name in ("rank", "build")}
    assert groups["rank"] != groups["build"]
    assert not re.search(r"(?m)^concurrency:", publish_workflow())


def test_no_expression_is_interpolated_into_a_script():
    scripts = run_scripts(publish_workflow())

    assert any("sift run" in s for s in scripts)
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
