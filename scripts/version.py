#!/usr/bin/env python3
"""The project's version. One source: [project] version in pyproject.toml.

    python3 scripts/version.py show           print it
    python3 scripts/version.py check          every copy matches pyproject.toml
    python3 scripts/version.py set X.Y.Z      write pyproject.toml and every copy

Cargo, Swift, the app's Info.plist and the MSI scripts cannot read
pyproject.toml, so each keeps a literal copy. This script is the only thing
that writes them; `check` (make version-check, the pre-commit hook,
tests/test_version.py and the Release workflow) fails when one drifts. To add
a copy, add it to COPIES. Stdlib only (Python 3.13+, the project's floor).

Exit code 0 when the command succeeds, 1 with one line per problem otherwise.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable

ROOT = Path(__file__).resolve().parent.parent

# MAJOR.MINOR.PATCH, no leading zeros, no pre-release or build suffix: SoluxHub,
# which updates the Mac app, and the MSI (ProductVersion) accept only that.
SEMVER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def _same(v: str) -> str:
    return v


def _major_minor(v: str) -> str:
    return ".".join(v.split(".")[:2])


@dataclass(frozen=True)
class Copy:
    """A literal copy of the version: group 1 of `pattern` in `path` holds `value(version)`."""

    path: str
    pattern: str
    what: str
    value: Callable[[str], str] = _same
    exactly: int | None = 1  # matches expected; None: one or more


# The source itself: the one `version = "..."` line, [project]'s (pyproject.toml
# has no other table with a version key; tests/test_version.py reads it back
# with a TOML parser).
SOURCE = Copy("pyproject.toml", r'(?m)^version = "([^"]*)"$', "the version (source)")

COPIES: tuple[Copy, ...] = (
    Copy("src/beypilot/__init__.py", r'(?m)^__version__ = "([^"]*)"$', "beypilot --version"),
    Copy("clients/Cargo.toml", r'(?m)^version = "([^"]*)"$', "Rust workspace"),
    Copy(
        "clients/Cargo.lock",
        r'(?m)^\[\[package\]\]\nname = "beypilot-[\w-]+"\nversion = "([^"]*)"\n(?!source = )',
        "Rust workspace crates in the lock",
        exactly=None,
    ),
    Copy(
        "app/Resources/Beypilot-Info.plist",
        r"<key>CFBundleShortVersionString</key>\s*<string>([^<]*)</string>",
        "Mac app version",
    ),
    Copy(
        "app/Resources/Beypilot-Info.plist",
        r"<key>CFBundleVersion</key>\s*<string>([^<]*)</string>",
        "Mac app build",
    ),
    Copy("app/Sources/BeypilotCore/Protocol.swift", r'public static let version = "([^"]*)"', "Mac app settings"),
    Copy(
        "app/Sources/BeypilotCore/Protocol.swift",
        r'public static let clientName = "Beypilot\.app/([^"]*)"',
        "Mac app hello (MAJOR.MINOR)",
        value=_major_minor,
    ),
    Copy("clients/windows/packaging/build-msi.ps1", r'\[string\] \$Version = "([^"]*)"', "MSI build default"),
    Copy("clients/windows/packaging/check-msi.ps1", r"out/Beypilot-([^/\s]*)-x64\.msi", "MSI check example"),
)


def valid(version: str) -> bool:
    return SEMVER.fullmatch(version) is not None


def read() -> str:
    """[project] version in pyproject.toml, checked."""
    pyproject = ROOT / SOURCE.path
    if not pyproject.is_file():
        raise SystemExit(f"error: no {SOURCE.path} at the repo root")
    version = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {}).get("version", "")
    if not valid(version):
        raise SystemExit(f"error: {SOURCE.path} [project] version is {version!r}, not MAJOR.MINOR.PATCH (e.g. 1.0.0)")
    return version


def _matches(copy: Copy, text: str) -> list[re.Match[str]]:
    return list(re.finditer(copy.pattern, text))


def _count_problem(copy: Copy, found: int) -> str | None:
    if copy.exactly is None and found == 0:
        return f"{copy.path}: no {copy.what} version found (pattern: {copy.pattern})"
    if copy.exactly is not None and found != copy.exactly:
        return f"{copy.path}: {found} {copy.what} version(s) found, expected {copy.exactly} (pattern: {copy.pattern})"
    return None


def check(version: str) -> list[str]:
    """One line per copy that does not carry `version`."""
    problems = []
    for copy in COPIES:
        path = ROOT / copy.path
        if not path.is_file():
            problems.append(f"{copy.path}: missing")
            continue
        text = path.read_text(encoding="utf-8")
        found = _matches(copy, text)
        if problem := _count_problem(copy, len(found)):
            problems.append(problem)
            continue
        want = copy.value(version)
        for m in found:
            if m.group(1) != want:
                line = text.count("\n", 0, m.start(1)) + 1
                problems.append(f"{copy.path}:{line}: {copy.what} is {m.group(1)!r}, want {want!r}")
    return problems


def write(version: str) -> list[str]:
    """Write `version` to pyproject.toml and every copy. Changes nothing when one cannot be found."""
    if not valid(version):
        return [f"{version!r} is not MAJOR.MINOR.PATCH (e.g. 1.2.0)"]
    edits: dict[Path, str] = {}
    problems = []
    for copy in (SOURCE, *COPIES):
        path = ROOT / copy.path
        if not path.is_file():
            problems.append(f"{copy.path}: missing")
            continue
        text = edits.get(path, path.read_text(encoding="utf-8"))
        found = _matches(copy, text)
        if problem := _count_problem(copy, len(found)):
            problems.append(problem)
            continue
        want = copy.value(version)
        for m in reversed(found):  # right to left keeps the earlier offsets valid
            text = text[: m.start(1)] + want + text[m.end(1) :]
        edits[path] = text
    if problems:
        return problems
    for path, text in edits.items():
        if path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
    return check(version)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show", help="print the version")
    sub.add_parser("check", help="every copy matches pyproject.toml")
    s = sub.add_parser("set", help="write pyproject.toml and every copy")
    s.add_argument("version", help="MAJOR.MINOR.PATCH, e.g. 1.2.0")
    args = ap.parse_args(argv)

    if args.cmd == "show":
        print(read())
        return 0
    if args.cmd == "check":
        version = read()
        problems = check(version)
    else:
        version = args.version.removeprefix("v")
        problems = write(version)
    for line in problems:
        print(line)
    if problems:
        print(f"version {args.cmd}: {len(problems)} problem(s)")
        return 1
    if args.cmd == "set":
        print(f"version {version}: pyproject.toml and {len(COPIES)} copies written")
    else:
        print(f"version {version}: pyproject.toml and all {len(COPIES)} copies match")
    return 0


if __name__ == "__main__":
    sys.exit(main())
