"""scripts/archive_branch.sh against a real git remote in a temporary folder."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "archive_branch.sh"
WEEK = "2026-52"
DIGEST, ITEMS, ATTEMPTS = (f"{d}/{WEEK}.json" for d in ("digests", "digests/items", "attempts"))
pytestmark = pytest.mark.skipif(
    not shutil.which("jq") and not os.environ.get("CI"), reason="needs jq"
)


def git(where, *args):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args]
    done = subprocess.run(command, cwd=where, env=env, capture_output=True, text=True, check=True)
    return done.stdout.strip()


class Branch:
    def __init__(self, root: Path):
        self.root, self.count, self.run_id = root, 0, "7"
        self.remote = root / "remote.git"
        root.mkdir(exist_ok=True)
        git(root, "init", "-q", "--bare", "-b", "archive", str(self.remote))
        first = root / "first"
        git(root, "init", "-q", "-b", "archive", str(first))
        git(first, "commit", "-q", "--allow-empty", "-m", "start")
        git(first, "push", "-q", str(self.remote), "archive")

    def checkout(self) -> Path:
        self.count += 1
        path = self.root / f"checkout{self.count}"
        git(self.root, "clone", "-q", str(self.remote), str(path))
        return path

    def run(self, command, *args, checkout=None):
        env = {**os.environ, "ARCHIVE_RETRY_WAIT": "0", "GITHUB_RUN_ID": self.run_id,
               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        return subprocess.run(
            [str(SCRIPT), command, str(checkout or self.checkout()), WEEK, *map(str, args)],
            env=env, capture_output=True, text=True,
        )

    def read(self, path):
        return json.loads(git(self.remote, "show", f"archive:{path}"))

    def files(self):
        return set(git(self.remote, "ls-tree", "-r", "--name-only", "archive").split())

    def result(self, name, **files):
        """A directory like the one the rank job uploads."""
        path = self.root / name
        for key, body in files.items():
            file = path / {"digest": DIGEST, "items": ITEMS, "attempts": ATTEMPTS}[key]
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(body if isinstance(body, str) else json.dumps(body), "utf-8")
        return path

    def refuse_pushes(self, script="exit 1"):
        hook = self.remote / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f"#!/bin/sh\n{script}\n")
        hook.chmod(0o755)


@pytest.fixture
def branch(tmp_path):
    return Branch(tmp_path / "git")


def tries(*statuses):
    return {"week": WEEK, "attempts": [{"status": status} for status in statuses]}


def test_a_claim_is_on_the_branch_before_ranking(branch):
    assert branch.run("claim").returncode == 0
    (claimed,) = branch.read(ATTEMPTS)["attempts"]
    assert (claimed["status"], claimed["run"]) == ("started", "7")


def test_a_branch_that_refuses_pushes_stops_the_run_before_it_pays(branch):
    branch.refuse_pushes()
    assert branch.run("claim").returncode != 0


def test_two_lost_tries_use_up_the_week(branch):
    assert [branch.run("claim").returncode for _ in range(3)] == [0, 0, 1]


def test_a_try_that_cost_nothing_does_not_count(branch):
    unpaid = branch.result("unpaid", attempts=tries("unpaid", "unpaid", "unpaid"))
    assert branch.run("save", unpaid).returncode == 0
    assert branch.run("claim").returncode == 0


def test_an_issue_is_saved_and_reported(branch):
    done = branch.result("a", digest={"n": 1}, items={"n": 1}, attempts=tries("published"))
    saved = branch.run("save", done)
    assert (saved.returncode, saved.stdout) == (0, "published\n")
    assert branch.files() == {DIGEST, ITEMS, ATTEMPTS}
    assert branch.run("claim").returncode != 0  # nothing left to pay for
    assert branch.run("save", done).returncode == 0  # re-running the job is harmless


@pytest.mark.parametrize("landed_first", [True, False])
def test_a_published_issue_is_never_replaced(branch, landed_first):
    early = branch.checkout()
    first = branch.result("a", digest={"n": 1}, items={"n": 1})
    second = branch.result("b", digest={"n": 2}, items={"n": 2})
    assert branch.run("save", first).returncode == 0
    late = branch.run("save", second, checkout=None if landed_first else early)
    assert late.returncode != 0
    assert "published" not in late.stdout
    assert branch.read(DIGEST) == {"n": 1}


def test_a_stale_checkout_still_saves_the_issue(branch):
    early = branch.checkout()
    assert branch.run("claim").returncode == 0
    done = branch.result("a", digest={"n": 1}, items={"n": 1}, attempts=tries("published"))
    saved = branch.run("save", done, checkout=early)
    assert (saved.returncode, saved.stdout) == (0, "published\n")
    assert [a["status"] for a in branch.read(ATTEMPTS)["attempts"]] == ["started", "published"]


def test_two_claims_from_the_same_moment_are_both_counted(branch):
    one, two = branch.checkout(), branch.checkout()
    assert [branch.run("claim", checkout=c).returncode for c in (one, two)] == [0, 0]
    assert len(branch.read(ATTEMPTS)["attempts"]) == 2


@pytest.mark.parametrize("refusals, code", [(2, 0), (4, 1)])
def test_a_push_is_tried_four_times(branch, refusals, code):
    count = branch.remote / "count"
    branch.refuse_pushes(f"echo x >> '{count}'; [ $(wc -l < '{count}') -gt {refusals} ]")
    done = branch.result("a", digest={"n": 1}, items={"n": 1})
    assert branch.run("save", done).returncode == code


def test_a_failed_try_is_saved_but_not_reported_as_published(branch):
    saved = branch.run("save", branch.result("a", attempts=tries("failed")))
    assert (saved.returncode, saved.stdout) == (0, "")
    assert branch.files() == {ATTEMPTS}


@pytest.mark.parametrize("files", [{"digest": {"n": 1}}, {"digest": "[]", "items": {}},
                                   {"digest": "{", "items": {}}])
def test_an_incomplete_or_damaged_result_is_refused(branch, files):
    assert branch.run("save", branch.result("a", **files)).returncode != 0
    assert branch.files() == set()


def test_saving_an_old_run_again_cannot_erase_a_later_try(branch):
    outcomes = []
    for run_id in ("1", "2"):
        branch.run_id = run_id
        assert branch.run("claim").returncode == 0
        result = branch.read(ATTEMPTS)
        result["attempts"][-1]["status"] = "failed"
        outcomes.append(branch.result(run_id, attempts=result))
        assert branch.run("save", outcomes[-1]).returncode == 0
    before = branch.read(ATTEMPTS)
    assert branch.run("save", outcomes[0]).returncode == 0
    assert branch.read(ATTEMPTS) == before
    assert [a["run"] for a in before["attempts"]] == ["1", "2"]
    assert branch.run("claim").returncode == 1


def test_an_outcome_replaces_its_own_claim(branch):
    branch.run("claim")
    result = branch.read(ATTEMPTS)
    result["attempts"][-1]["status"] = "unpaid"
    assert branch.run("save", branch.result("a", attempts=result)).returncode == 0
    assert branch.read(ATTEMPTS) == result


def test_items_without_an_issue_are_not_saved(branch):
    assert branch.run("save", branch.result("a", items={"n": 1})).returncode == 0
    assert branch.files() == set()


def test_a_commit_that_fails_is_a_failure(branch):
    checkout = branch.checkout()
    hook = checkout / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    assert branch.run("claim", checkout=checkout).returncode != 0
