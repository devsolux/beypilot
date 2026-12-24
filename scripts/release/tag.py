"""Tie the release tag to a passed `make release-check` of the same commit. Stdlib only.

    python3 scripts/release/tag.py begin    make release-check starts; refuses uncommitted files
    python3 scripts/release/tag.py pass     every check passed
    python3 scripts/release/tag.py create   create the tag v<version> (make release-tag)

The state is one line, `running <commit>` or `passed <commit>`, in a file inside
the Git folder (git rev-parse --git-path release-check), so it is never
committed. A new start replaces the last result, and a pass counts only for the
commit that the checks started on.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import version as versions  # noqa: E402


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=versions.ROOT, check=True, capture_output=True, text=True).stdout.strip()


def result_file() -> Path:
    return versions.ROOT / git("rev-parse", "--git-path", "release-check")


def uncommitted() -> str | None:
    changed = git("status", "--porcelain")
    return f"uncommitted files:\n{changed}\ncommit or remove them first" if changed else None


def state() -> tuple[str, str]:
    """(running | passed | "", commit)"""
    file = result_file()
    words = file.read_text(encoding="ascii").split() if file.is_file() else []
    return (words[0], words[1]) if len(words) == 2 else ("", "")


def begin() -> str | None:
    result_file().unlink(missing_ok=True)
    if problem := uncommitted():
        return problem
    result_file().write_text(f"running {git('rev-parse', 'HEAD')}\n", encoding="ascii")
    return None


def passed() -> str | None:
    head = git("rev-parse", "HEAD")
    if state() != ("running", head):
        return "the commit changed while the checks ran, or they never started: run make release-check again"
    if problem := uncommitted():
        return problem
    result_file().write_text(f"passed {head}\n", encoding="ascii")
    print(f"make release-check: PASS for {head[:12]}. Next: make release-tag")
    return None


def create() -> str | None:
    if problem := uncommitted():
        return problem
    head = git("rev-parse", "HEAD")
    result, commit = state()
    if (result, commit) != ("passed", head):
        what = f"it passed for {commit[:12]}" if result == "passed" else "it did not pass"
        return f"make release-check has not passed for this commit ({head[:12]}): {what}. Run it first"
    version = versions.read()
    tag = f"v{version}"
    if git("tag", "--list", tag):
        return f"{tag} exists already. A tag is never moved or used again: make set-version V=<next>"
    git("tag", "--annotate", tag, "--message", f"Beypilot {tag}")
    print(f"tagged {tag} on {head[:12]}. Now push the branch, then only this tag:")
    print(f"  git push origin main\n  git push origin {tag}")
    return None


def main(argv: list[str]) -> int:
    command = {"begin": begin, "pass": passed, "create": create}.get(argv[1]) if len(argv) == 2 else None
    if command is None:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    if problem := command():
        print(problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
