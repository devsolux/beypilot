"""The CI gate's own checks (scripts/ci/gate.py) and the Windows skip list (tests/conftest.py)."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GATE_PATH = ROOT / "scripts" / "ci" / "gate.py"


@pytest.fixture(scope="module")
def gate():
    spec = importlib.util.spec_from_file_location("ci_gate", GATE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GOOD = """\
name: x
on:
  push:
    tags: ["v*"]
  workflow_dispatch:
permissions:
  contents: read
jobs:
  a:
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
        with:
          persist-credentials: false
      - run: echo ok
"""


def problems_of(gate, tmp_path, text):
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True, exist_ok=True)
    path = wf / "w.yml"
    path.write_text(text)
    gate.ROOT = tmp_path
    try:
        return gate.workflow_problems(path)
    finally:
        gate.ROOT = ROOT


def test_a_clean_workflow_passes(gate, tmp_path):
    assert problems_of(gate, tmp_path, GOOD) == []


@pytest.mark.parametrize(
    "change, expected",
    [
        (("  workflow_dispatch:", "  pull_request_target:"), "pull_request_target"),
        (("  workflow_dispatch:", "  pull_request:"), "trigger pull_request is not allowed"),
        (("  workflow_dispatch:", '  schedule:\n    - cron: "17 4 * * 1"'), "trigger schedule is not allowed"),
        (("  workflow_dispatch:", "  workflow_run:\n    workflows: [x]"), "trigger workflow_run is not allowed"),
        (('    tags: ["v*"]', "    branches: [main]"), "push to branches is not allowed"),
        (('    tags: ["v*"]', '    tags: ["v*"]\n    branches-ignore: [x]'), "push to branches is not allowed"),
        (('    tags: ["v*"]', '    tags: ["nightly-*"]'), "is not a release tag"),
        (('  push:\n    tags: ["v*"]\n  workflow_dispatch:\n', "  push:\n"), "push without a tags filter"),
        (
            ('on:\n  push:\n    tags: ["v*"]\n  workflow_dispatch:\n', "on: [push, pull_request]\n"),
            "push without a tags filter",
        ),
        (('on:\n  push:\n    tags: ["v*"]\n  workflow_dispatch:\n', ""), "no on: triggers"),
        (("@3d3c42e5aac5ba805825da76410c181273ba90b1", "@v7"), "not pinned by full commit SHA"),
        (("    timeout-minutes: 5\n", ""), "has no timeout-minutes"),
        (("  contents: read", "  contents: write"), "top-level permissions must be read-only"),
        (("permissions:\n  contents: read\n", ""), "no top-level permissions"),
        (("    timeout-minutes: 5\n", "    timeout-minutes: 5\n    continue-on-error: true\n"), "continue-on-error"),
        (("      - run: echo ok", "      - run: echo ok\n        continue-on-error: true"), "continue-on-error"),
        (("ubuntu-24.04", "ubuntu-latest"), "runs on ubuntu-latest"),
        (("ubuntu-24.04", "macos-14"), "runs on macos-14"),
        (("          persist-credentials: false\n", "          fetch-depth: 0\n"), "persist-credentials: false"),
        (("echo ok", "echo ${{ github.ref_name }}"), "hand the value over in env"),
        (("echo ok", "|\n          echo one\n          echo ${{ inputs.x }}"), "hand the value over in env"),
        (
            ("    steps:\n", "    permissions:\n      contents: write\n    steps:\n"),
            "job a may not have contents: write",
        ),
        (
            ("    steps:\n", "    permissions: write-all\n    steps:\n"),
            "write its permissions one by one",
        ),
        (
            (
                "      - run: echo ok",
                "      - uses: actions/upload-artifact@" + "a" * 40 + "\n        with:\n          path: x",
            ),
            "retention-days",
        ),
        (("  a:\n", "  sign:\n"), "job sign may not use actions/checkout"),
        (("  a:\n", "  publish:\n"), "must check that a pushed tag started the run"),
    ],
)
def test_each_policy_rule_is_enforced(gate, tmp_path, change, expected):
    problems = problems_of(gate, tmp_path, GOOD.replace(*change))
    assert any(expected in p for p in problems), problems


def test_the_attestation_alone_may_fail(gate, tmp_path):
    step = "      - uses: actions/attest@" + "a" * 40 + "\n        continue-on-error: true\n"
    assert problems_of(gate, tmp_path, GOOD + step) == []


def test_local_actions_need_no_pin(gate, tmp_path):
    assert (
        problems_of(
            gate,
            tmp_path,
            GOOD.replace("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", "./.github/actions/local"),
        )
        == []
    )


@pytest.mark.parametrize(
    "triggers",
    [
        'on:\n  push:\n    tags:\n      - "v*"\n      - v2.*\n',
        "on: workflow_dispatch\n",
        "on:\n  workflow_dispatch:\n    inputs:\n      dry-run:\n        type: boolean\n",
    ],
)
def test_release_triggers_pass(gate, tmp_path, triggers):
    text = GOOD.replace('on:\n  push:\n    tags: ["v*"]\n  workflow_dispatch:\n', triggers)
    assert problems_of(gate, tmp_path, text) == []


def test_the_repo_workflows_pass_the_policy(gate):
    assert gate.workflows() == []


def test_dependabot_is_not_used(gate, tmp_path):
    problems_of(gate, tmp_path, GOOD)  # writes .github/workflows/w.yml
    (tmp_path / ".github" / "dependabot.yml").write_text("version: 2\n")
    gate.ROOT = tmp_path
    try:
        assert any("make audit" in p for p in gate.workflows())
    finally:
        gate.ROOT = ROOT


def test_every_python_dependency_is_pinned_exactly(gate, tmp_path):
    out = tmp_path / "pins.txt"
    assert gate.pins(out) == []
    lines = out.read_text().splitlines()
    assert lines and all("==" in line and ";" not in line for line in lines)


def test_leak_patterns(gate):
    home = "/" + "Users/" + "someone/project"
    assert gate.MACHINE_PATH.search(home)
    assert gate.MACHINE_PATH.search("/" + "home/" + "someone")
    assert not gate.MACHINE_PATH.search("/" + "Users/" + "Shared/x")
    mail = "someone" + "@" + "mail.test"
    assert gate.EMAIL.search(mail) and not gate.EMAIL_OK.search(mail)
    for ok in ("a" + "@" + "example.com", "1+a" + "@" + "users.noreply.github.com"):
        assert gate.EMAIL_OK.search(gate.EMAIL.search(ok).group(0))
    assert not gate.EMAIL.search("cargo-deny" + "@" + "0.22.1")  # a version, not an address
    # A git host's SSH remote names the host's shared `git` login, not a person.
    assert gate.emails("GIT_REMOTE_SSH ?= git" + "@" + "github.com:owner/repo.git") == []
    assert gate.emails("url = git" + "@" + "gitlab.example.org:group/repo.git") == []
    # Only that login, and only as a remote: a person's address stays a leak.
    for leak in (
        "someone" + "@" + "mail.test",
        "someone" + "@" + "mail.test:",
        "xgit" + "@" + "github.com:owner/repo",
        "git" + "@" + "github.com wrote this",
        "git" + "@" + "github.com:owner and someone" + "@" + "mail.test",
    ):
        assert gate.emails(leak), leak


def test_conflict_markers_are_found(gate, tmp_path):
    ours, base, mid, theirs = "<" * 7, "|" * 7, "=" * 7, ">" * 7
    text = f"intro\n{ours} HEAD\nmine\n{base} base\nold\n{mid}\nyours\n{theirs} origin/main\nend\n"
    found = gate.conflict_problems(text, "docs/safety.md")
    assert [p.split(": ", 1)[0] for p in found] == ["docs/safety.md:2", "docs/safety.md:4", "docs/safety.md:8"]
    # A bare marker line with nothing after it counts too.
    assert gate.conflict_problems(f"{ours}\nx\n{theirs}\n", "a.py") != []
    # Markdown headings, diff hunks in prose and arrows are not markers.
    clean = f"Title\n{mid}\n\n    {ours} indented in a code block\nx <<<<<<<< y\n{'>' * 8} eight\n-> and >> stay\n"
    assert gate.conflict_problems(clean, "README.md") == []


def test_the_repo_has_no_conflict_markers(gate):
    assert gate.conflicts() == []


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "ci" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_release_fills_the_cask_version_and_sha256():
    fill = load_script("fill_cask").fill
    cask = 'cask "beypilot" do\n  version "0.0.0"\n  sha256 "' + "0" * 64 + '"\nend\n'
    out = fill(cask, "1.2.3", "ab" * 32)
    assert '  version "1.2.3"' in out and '  sha256 "' + "ab" * 32 + '"' in out
    for bad in (("v1.2.3", "ab" * 32), ("1.2.3", "xyz"), ("1.2.3", "AB" * 32)):
        with pytest.raises(SystemExit):
            fill(cask, *bad)
    with pytest.raises(SystemExit):
        fill(cask.replace('  version "0.0.0"\n', ""), "1.2.3", "ab" * 32)


def test_the_real_cask_can_be_filled():
    cask = ROOT / "packaging" / "homebrew" / "beypilot.rb"
    if not cask.is_file():
        pytest.skip("no Homebrew cask in this tree")
    out = load_script("fill_cask").fill(cask.read_text(), "1.2.3", "cd" * 32)
    assert 'version "1.2.3"' in out and "0" * 64 not in out


def test_windows_skip_list_names_only_tests_that_exist():
    """A stale entry would silently skip nothing; a typo would never skip. Both fail here."""
    conftest = ROOT / "tests" / "conftest.py"
    spec = importlib.util.spec_from_file_location("tests_conftest", conftest)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    missing = []
    for node_id, reason in mod.WINDOWS_KNOWN_FAILURES.items():
        assert reason.strip(), node_id
        rel, name = node_id.split("::")
        tree = ast.parse((ROOT / rel).read_text())
        names = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        if name not in names:
            missing.append(node_id)
    assert missing == []


@pytest.mark.parametrize("key", ["  a:  # the only job\n", "  a :\n"])
def test_a_job_key_written_plainly_still_needs_a_timeout(gate, tmp_path, key):
    """YAML lets a job key carry a comment or a space before the colon. The gate
    must still see the job, or a missing timeout hides behind that spelling."""
    text = GOOD.replace("  a:\n", key).replace("    timeout-minutes: 5\n", "")
    problems = problems_of(gate, tmp_path, text)
    assert any("job a has no timeout-minutes" in p for p in problems), problems


def test_the_ignored_pillow_advisory_stays_out_of_reach():
    """make audit ignores CVE-2026-137940 (PIL.ImageMath can crash the process;
    no fixed Pillow yet) because nothing here uses ImageMath. Code that starts
    to use it must not ship on that exception."""
    if "CVE-2026-137940" not in (ROOT / "Makefile").read_text(encoding="utf-8"):
        return
    users = [
        str(p.relative_to(ROOT))
        for folder in ("src", "scripts", "app/scripts", "clients/scripts")
        for p in sorted((ROOT / folder).rglob("*.py"))
        if "ImageMath" in p.read_text(encoding="utf-8")
    ]
    assert users == []
