#!/usr/bin/env python3
"""Small checks that no off-the-shelf tool does (make ci, make security, make audit). Stdlib only.

    python3 scripts/ci/gate.py pins [--out FILE]   every Python dependency is pinned exactly;
                                                   writes them (markers dropped) for pip-audit
    python3 scripts/ci/gate.py leaks               no machine paths or personal emails in tracked text files
    python3 scripts/ci/gate.py conflicts           no merge conflict markers in any tracked text file
    python3 scripts/ci/gate.py workflows           workflow policy: release-only triggers (v* tags,
                                                   workflow_dispatch), actions pinned by commit,
                                                   fixed runners, a timeout on every job, write
                                                   access only in `sign` and `publish`, which run
                                                   no code from here, no value of a run inside a
                                                   script, artifacts that expire

Exit code 0 when the check passes, 1 with one line per problem otherwise.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


# ---------------------------------------------------------------- pins
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?==([A-Za-z0-9.+!-]+)$")


def pins(out: Path | None) -> list[str]:
    """Every requirement in pyproject.toml (runtime, build and every extra) must be `name==version`."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())
    reqs = list(data["project"].get("dependencies", []))
    for extra in data["project"].get("optional-dependencies", {}).values():
        reqs += extra
    reqs += data.get("build-system", {}).get("requires", [])
    problems, lines = [], []
    for req in reqs:
        spec = req.split(";", 1)[0].strip()
        m = PIN.match(spec.replace(" ", ""))
        if not m:
            problems.append(f"pyproject.toml: not pinned to an exact version: {req}")
            continue
        line = f"{m.group(1)}=={m.group(3)}"
        if line not in lines:
            lines.append(line)
    if out and not problems:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(line + "\n" for line in sorted(lines, key=str.lower)))
    return problems


# ---------------------------------------------------------------- leaks
# A home folder of a real machine, and an email that is not a placeholder, a
# GitHub noreply address or the login of an SSH remote, in every tracked text
# file (the website included).
MACHINE_PATH = re.compile(
    r"/Users/(?!Shared\b)[A-Za-z0-9._-]+|/home/[a-z][a-z0-9._-]+|[A-Z]:\\{1,2}Users\\{1,2}(?!runneradmin\b)\w+"
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z][\w.-]*")
AT_DOMAIN = re.compile(r"@[\w-]+\.[A-Za-z]")
NAME_CHAR = re.compile(r"[\w.+-]")
EMAIL_OK = re.compile(r"@(example\.(com|org|net)|users\.noreply\.github\.com)$")
# A git host's SSH remote (`git@github.com:owner/repo.git`): `git` is the
# host's shared login, not a person's address. Only that login, and only
# with the `:` of a remote after the host.
GIT_SSH_REMOTE = re.compile(r"git@[\w-]+(?:\.[\w-]+)+:")


def tracked_text_files() -> list[Path]:
    res = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True)
    files = []
    for rel in res.stdout.decode().split("\0"):
        if not rel:
            continue
        p = ROOT / rel
        if p.is_file() and not p.is_symlink():
            files.append(p)
    return files


def emails(line: str) -> list[str]:
    """The addresses in `line` that may be a person's.

    It starts at each `@` and walks back to the start of the name. Searching
    with EMAIL from every position takes minutes on the fixtures, whose lines
    hold runs of tens of thousands of letters.
    """
    found = []
    for at in AT_DOMAIN.finditer(line):
        start = at.start()
        while start and NAME_CHAR.match(line, start - 1):
            start -= 1
        m = EMAIL.match(line, start)
        if m and not EMAIL_OK.search(m.group(0)) and not GIT_SSH_REMOTE.match(line, start):
            found.append(m.group(0))
    return found


def leaks() -> list[str]:
    problems = []
    for p in tracked_text_files():
        try:
            text = p.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue  # binary
        rel = p.relative_to(ROOT)
        for i, line in enumerate(text.splitlines(), start=1):
            if MACHINE_PATH.search(line):
                problems.append(f"{rel}:{i}: machine path: {line.strip()[:160]}")
            for _ in emails(line):
                problems.append(f"{rel}:{i}: email: {line.strip()[:160]}")
    return problems


# ---------------------------------------------------------------- conflicts
# The lines git writes around a conflict: `<<<<<<< ours`, `||||||| base`
# (diff3) and `>>>>>>> theirs`, at the start of a line. A bare `=======` is
# not flagged on its own: Markdown and reStructuredText underline headings
# with it, and it never appears without the other two.
CONFLICT_MARKER = re.compile(r"^(<{7}|\|{7}|>{7})(?: |$)")


def conflict_problems(text: str, rel: str) -> list[str]:
    return [
        f"{rel}:{i}: merge conflict marker: {line.strip()[:80]}"
        for i, line in enumerate(text.splitlines(), start=1)
        if CONFLICT_MARKER.match(line)
    ]


def conflicts() -> list[str]:
    """Every tracked text file."""
    problems = []
    for p in tracked_text_files():
        try:
            text = p.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue  # binary
        problems += conflict_problems(text, str(p.relative_to(ROOT)))
    return problems


# ---------------------------------------------------------------- workflows
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*['\"]?([^'\"\s#]+)")
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
TOP_KEY = re.compile(r"^([A-Za-z_][\w-]*):")
JOB_KEY = re.compile(r"^  ([A-Za-z_][\w-]*)\s*:(?:\s*(?:#.*)?)$")
READ_ONLY = re.compile(r"^permissions:\s*(\{\s*\}|read-all)?\s*$")

# GitHub Actions builds releases only; every other check runs locally (Makefile).
# So a workflow may run on a pushed v* tag or by hand, and on nothing else: no
# push to a branch, no pull_request(_target), no schedule, no other event.
ALLOWED_EVENTS = ("push", "workflow_dispatch")
RUNNERS = ("ubuntu-24.04", "ubuntu-24.04-arm", "macos-26", "macos-26-intel", "windows-2025", "windows-11-arm")
# The only jobs with write access, and what they may write.
WRITERS = {"sign": {"id-token", "attestations"}, "publish": {"contents"}}
EVENT_KEY = re.compile(r"^(\s+)([A-Za-z_][\w-]*):\s*(.*?)\s*$")
LIST_ITEM = re.compile(r"^\s*-\s*(.+?)\s*$")


def _items(text: str) -> list[str]:
    """`[a, "b"]` or `a` as a list of unquoted strings."""
    text = text.split("#", 1)[0].strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    return [s.strip().strip("'\"") for s in text.split(",") if s.strip()]


def trigger_problems(rel: Path | str, head: str | None, body: list[str]) -> list[str]:
    """`head` is the workflow's `on:` line, `body` the lines under it."""
    if head is None:
        return [f"{rel}: no on: triggers"]
    inline = head.split(":", 1)[1]
    events: dict[str, list[str]] = {name: [] for name in _items(inline)}
    if not events:
        indent = min((len(line) - len(line.lstrip()) for line in body), default=0)
        event = None
        for line in body:
            m = EVENT_KEY.match(line)
            if m and len(m.group(1)) == indent:
                event = m.group(2)
                events[event] = [f"{' ' * (indent + 2)}{m.group(3)}"] if m.group(3) else []
            elif event:
                events[event].append(line)
    problems = []
    for name, lines in events.items():
        if name not in ALLOWED_EVENTS:
            problems.append(
                f"{rel}: trigger {name} is not allowed: Actions run releases only "
                "(push of v* tags, workflow_dispatch); run checks locally (make release-check)"
            )
            continue
        if name != "push":
            continue
        text = "\n".join(lines)
        if re.search(r"^\s*(branches|branches-ignore)\s*:", text, re.M):
            problems.append(f'{rel}: push to branches is not allowed: only tags: ["v*"]')
        tags: list[str] = []
        for i, line in enumerate(lines):
            m = re.match(r"^\s*tags\s*:\s*(.*)$", line)
            if not m:
                continue
            tags += _items(m.group(1))
            for item in lines[i + 1 :]:
                li = LIST_ITEM.match(item)
                if not li:
                    break
                tags += _items(li.group(1))
        if not tags:
            problems.append(f'{rel}: push without a tags filter runs on every branch: use tags: ["v*"]')
        for tag in tags:
            if not tag.startswith("v"):
                problems.append(f"{rel}: push tag pattern {tag!r} is not a release tag (v*)")
    return problems


def _steps(body: list[str]) -> list[list[str]]:
    """The steps of a job, each as its lines."""
    steps: list[list[str]] = []
    if "    steps:" in body:
        for line in body[body.index("    steps:") + 1 :]:
            if line.startswith("      - "):
                steps.append([])
            if steps:
                steps[-1].append(line)
    return steps


def _script(step: list[str]) -> list[str]:
    """The lines of a step's shell script."""
    for i, line in enumerate(step):
        if m := re.match(r"^(\s*(?:- )?)run:\s*(.*)$", line):
            deeper = [l for l in step[i + 1 :] if len(l) - len(l.lstrip()) > len(m.group(1))]
            return [m.group(2), *deeper]
    return []


def job_problems(where: str, name: str, body: list[str]) -> list[str]:
    out = []
    if not any(re.match(r"^    timeout-minutes:\s*\d+", line) for line in body):
        out.append(f"{where} has no timeout-minutes")
    for line in body:
        m = re.match(r"^\s+(?:- )?(?:runs-on|runner):\s*(\S.*?)\s*(?:#.*)?$", line)
        if m and m.group(1) not in (*RUNNERS, "${{ matrix.runner }}"):
            out.append(f"{where} runs on {m.group(1)}, allowed are {', '.join(RUNNERS)}")
    if "    permissions:" in body:
        for line in body[body.index("    permissions:") + 1 :]:
            m = re.match(r"^      ([\w-]+):\s*(\w+)", line)
            if not m:
                break
            if m.group(2) == "write" and m.group(1) not in WRITERS.get(name, set()):
                out.append(f"{where} may not have {m.group(1)}: write")
    elif any(line.startswith("    permissions:") for line in body):
        out.append(f"{where}: write its permissions one by one")
    for step in _steps(body):
        text = "\n".join(step)
        action = next((m.group(1) for line in step if (m := USES.match(line))), "")
        if action.startswith("actions/checkout@") and "persist-credentials: false" not in text:
            out.append(f"{where}: a checkout without persist-credentials: false")
        if name in WRITERS and action.startswith(("actions/checkout@", "actions/cache", "./")):
            out.append(f"{where} may not use {action.split('@')[0]}: it runs nothing from the repository")
        if action.startswith("actions/upload-artifact@") and not (
            "if-no-files-found: error" in text and "retention-days:" in text
        ):
            out.append(f"{where}: an upload without if-no-files-found: error and retention-days")
        # The attestation is an addition; its absence must not stop a release.
        if "continue-on-error:" in text and not action.startswith("actions/attest@"):
            out.append(f"{where}: continue-on-error is not allowed (skip the one test instead)")
        if any("${{" in line for line in _script(step)):
            out.append(f"{where}: a script with ${{{{ }}}} inside; hand the value over in env")
    if name == "publish" and not any(line.startswith("    if:") and "event_name == 'push'" in line for line in body):
        out.append(f"{where} must check that a pushed tag started the run (github.event_name == 'push')")
    return out


def workflow_problems(path: Path) -> list[str]:
    rel = path.relative_to(ROOT)
    lines = path.read_text().splitlines()
    problems = []
    top_perms: list[str] | None = None
    on_head: str | None = None
    on_body: list[str] = []
    jobs: dict[str, list[str]] = {}
    section, job = None, None
    for i, line in enumerate(lines, start=1):
        if line.strip().startswith("#") or not line.strip():
            continue
        if "pull_request_target" in line:
            problems.append(f"{rel}:{i}: pull_request_target is not allowed")
        if re.match(r"^ {0,4}continue-on-error:", line):
            problems.append(f"{rel}:{i}: continue-on-error is not allowed (skip the one test instead)")
        m = USES.match(line)
        if m and not m.group(1).startswith("./") and not PINNED.match(m.group(1)):
            problems.append(f"{rel}:{i}: action not pinned by full commit SHA: {m.group(1)}")
        top = TOP_KEY.match(line)
        if top:
            section, job = top.group(1), None
            if section == "permissions":
                top_perms = [line]
            elif section == "on":
                on_head = line
            continue
        if section == "on":
            on_body.append(line)
        if section == "permissions" and top_perms is not None:
            top_perms.append(line)
        if section == "jobs":
            jm = JOB_KEY.match(line)
            if jm:
                job = jm.group(1)
                jobs[job] = []
            elif job:
                jobs[job].append(line)
    problems += trigger_problems(rel, on_head, on_body)
    if top_perms is None:
        problems.append(f"{rel}: no top-level permissions (want contents: read or {{}})")
    else:
        head = top_perms[0]
        body = [l.strip() for l in top_perms[1:]]
        if not (READ_ONLY.match(head) and (body == [] or all(re.fullmatch(r"[\w-]+:\s*(read|none)", b) for b in body))):
            problems.append(f"{rel}: top-level permissions must be read-only: {' '.join([head.strip(), *body])}")
    for name, body in jobs.items():
        problems += job_problems(f"{rel}: job {name}", name, body)
    return problems


def workflows() -> list[str]:
    files = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
    if not files:
        return ["no workflows found in .github/workflows"]
    problems = []
    for f in files:
        problems += workflow_problems(f)
    for name in ("dependabot.yml", "dependabot.yaml"):
        if (ROOT / ".github" / name).exists():
            problems.append(f".github/{name}: dependency updates are audited locally (make audit), not by Dependabot")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pins")
    p.add_argument("--out", type=Path)
    sub.add_parser("leaks")
    sub.add_parser("conflicts")
    sub.add_parser("workflows")
    args = ap.parse_args(argv)
    if args.cmd == "pins":
        problems = pins(args.out)
    elif args.cmd == "leaks":
        problems = leaks()
    elif args.cmd == "conflicts":
        problems = conflicts()
    else:
        problems = workflows()
    for line in problems:
        print(line)
    print(f"{args.cmd}: " + ("ok" if not problems else f"{len(problems)} problem(s)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
