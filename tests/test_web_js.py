"""The browser scripts, run under node. The dates they compute must not be baked
into the pages, so this is the only place that logic can be tested."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "src" / "sift" / "web"

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def run_js(script, expression):
    code = f"const m = require({json.dumps(str(WEB / script))});console.log(JSON.stringify({expression}))"
    result = subprocess.run(["node", "-e", code], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def next_issue(week_end, today):
    return run_js("fresh.js", f"m.nextIssueLabel({json.dumps(week_end)}, {json.dumps(today)})")


@needs_node
def test_next_issue_is_the_sunday_after_the_latest_week():
    assert next_issue("2026-06-28", "2026-06-29") == "Sunday, Jul 5, 2026"


@needs_node
def test_next_issue_rolls_forward_when_runs_slip():
    assert next_issue("2026-06-28", "2026-07-10") == "Sunday, Jul 12, 2026"


@needs_node
def test_next_issue_includes_today_when_it_is_due_today():
    assert next_issue("2026-06-28", "2026-07-05") == "Sunday, Jul 5, 2026"


@needs_node
def test_next_issue_is_blank_for_a_bad_date():
    assert next_issue("not-a-date", "2026-06-29") == ""


@needs_node
def test_an_issue_goes_stale_after_nine_days():
    stale = "m.isStale('2026-12-20', '2026-12-29'), m.isStale('2026-12-20', '2026-12-30')"

    assert run_js("fresh.js", f"[{stale}]") == [False, True]
