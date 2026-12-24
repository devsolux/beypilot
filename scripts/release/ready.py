"""Is this commit ready to become a release? Stdlib only.

    python3 scripts/release/ready.py tag       the Release workflow, for a pushed tag
    python3 scripts/release/ready.py dry-run   the Release workflow, started by hand
    python3 scripts/release/ready.py local     make release-check, before the tag exists

A release needs all of this:
  - the tag is v<version>, three numbers without leading zeros or a suffix;
  - every file that repeats the version has exactly this one (scripts/version.py);
  - the commit is on the default branch;
  - the version is higher than every published stable release;
  - CHANGELOG.md has a section for it.
A dry run has no tag, and its version may already be out. Only a copy with
another version stops it; the rest is a notice.
`local` asks the tags instead of the releases, because a tag is never used
again, and refuses a commit message that makes GitHub ignore the tag.

The workflow gives DEFAULT_BRANCH, and GH_TOKEN for gh. Prints and hands over
the version (GITHUB_OUTPUT).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import version as versions  # noqa: E402

# What GitHub reads in a commit message as "start nothing for this push".
SKIP_MARK = re.compile(
    r"\[(?:skip ci|ci skip|no ci|skip actions|actions skip)\]|^skip-checks:\s*true\s*$", re.IGNORECASE | re.MULTILINE
)


def number(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def stable(tags: list[str]) -> list[str]:
    """The versions among `tags` that are v<MAJOR.MINOR.PATCH>."""
    return [tag[1:] for tag in tags if tag.startswith("v") and versions.valid(tag[1:])]


def changelog_section(text: str, version: str) -> str | None:
    """What the changelog says under `## [version]`, or None without that section."""
    found = re.search(rf"(?ms)^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]\n]+\]: |\Z)", text)
    return found.group(1).strip() if found else None


def tag_problem(tag: str, version: str) -> str | None:
    if not (tag.startswith("v") and versions.valid(tag[1:])):
        return f"the tag {tag!r} is not v<MAJOR>.<MINOR>.<PATCH>, for example v1.2.3"
    if tag[1:] != version:
        return f"the tag {tag} does not match pyproject.toml ({version}): run make set-version before tagging"
    return None


def height_problem(version: str, others: list[str], what: str) -> str | None:
    highest = max(others, key=number, default=None)
    if highest is not None and number(version) <= number(highest):
        return f"{version} is not higher than {highest}, the highest {what}"
    return None


def changelog_problem(version: str) -> str | None:
    if changelog_section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version):
        return None
    return f"CHANGELOG.md has no changes under ## [{version}]"


class CommandFailed(SystemExit):
    """Ends the script with its message, unless the caller can go on without an answer."""


def run(*command: str) -> str:
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        raise CommandFailed(f"::error::{command[0]} is not installed") from None
    if done.returncode != 0:
        raise CommandFailed(f"::error::{' '.join(command[:3])} failed: {done.stderr.strip()}")
    return done.stdout


def published() -> list[str]:
    """The versions of all published stable releases on GitHub."""
    jq = ".[] | select((.draft or .prerelease) | not) | .tag_name"
    path = f"repos/{os.environ['GITHUB_REPOSITORY']}/releases?per_page=100"
    return stable(run("gh", "api", "--paginate", path, "--jq", jq).split())


def published_problem(version: str) -> str | None:
    """No answer stops a release, but not a dry run: it publishes nothing."""
    try:
        others = published()
    except CommandFailed as e:
        return f"the published releases are unknown ({str(e).removeprefix('::error::')})"
    return height_problem(version, others, "published release")


def remote_tags() -> list[str]:
    """The versions that already have a tag, here or on GitHub."""
    tags = run("git", "tag", "--list", "v*").split()
    tags += [line.rsplit("/", 1)[1] for line in run("git", "ls-remote", "--tags", "--refs", "origin").splitlines()]
    return stable(tags)


def branch_problem(branch: str) -> str | None:
    done = subprocess.run(["git", "merge-base", "--is-ancestor", "HEAD", f"refs/remotes/origin/{branch}"], cwd=ROOT)
    if done.returncode == 0:
        return None
    return f"this commit is not on the default branch {branch}"


def local_problems(version: str) -> list[str | None]:
    here = run("git", "rev-parse", "--abbrev-ref", "HEAD").strip()
    mark = SKIP_MARK.search(run("git", "log", "-1", "--format=%B"))
    return [
        None if here == "main" else f"a release is made on main, not on {here}",
        f"the commit message contains {mark.group(0)!r}: GitHub would ignore the tag" if mark else None,
        height_problem(version, remote_tags(), "tag"),
        changelog_problem(version),
    ]


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("tag", "dry-run", "local"):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    mode = argv[1]
    version = versions.read()
    hard: list[str | None] = list(versions.check(version))
    if mode == "local":
        hard += local_problems(version)
        soft = []
    else:
        soft = [
            branch_problem(os.environ["DEFAULT_BRANCH"]),
            published_problem(version),
            changelog_problem(version),
        ]
        if mode == "tag":
            hard += [tag_problem(os.environ["GITHUB_REF_NAME"], version), *soft]
            soft = []
    for problem in filter(None, soft):
        print(f"::notice::A release would stop here: {problem}")
    stops = [problem for problem in hard if problem]
    for problem in stops:
        print(f"::error::{problem}" if mode != "local" else problem)
    if stops:
        return 1
    print(f"{version}: ready")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with Path(output).open("a", encoding="utf-8") as out:
            out.write(f"version={version}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
