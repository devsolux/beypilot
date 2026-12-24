#!/usr/bin/env python3
"""What has a newer release: Python pins, Rust crates, actions and pinned tools. Stdlib only.

    python3 scripts/ci/outdated.py     (make ci-outdated, part of make audit)

It only reports. A newer version is news, not a problem: known vulnerabilities
fail `make ci-deps`. Exit code 1 means that a source could not be read, so the
report is incomplete. Asks pypi.org, the crates.io index (cargo) and
github.com (gh); it sends package names only.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?==([A-Za-z0-9.+!-]+)")
ACTION = re.compile(r"uses:\s*([\w.-]+/[\w.-]+)(?:/[\w./-]+)?@[0-9a-f]{40}\s*#\s*v?(\S+)")

# Tools pinned in scripts: name, file, pattern of the version, GitHub repository.
TOOLS = (
    ("gitleaks", "scripts/ci/tools.sh", r"GITLEAKS_VERSION=(\S+)", "gitleaks/gitleaks"),
    ("actionlint", "scripts/ci/tools.sh", r"ACTIONLINT_VERSION=(\S+)", "rhysd/actionlint"),
    ("cargo-deny", "scripts/ci/tools.sh", r"CARGO_DENY_VERSION=(\S+)", "EmbarkStudios/cargo-deny"),
    ("cosign", ".github/workflows/release.yml", r"cosign-release: v(\S+)", "sigstore/cosign"),
    ("Rust", "Makefile", r"RUST_TOOLCHAIN := (\S+)", "rust-lang/rust"),
)


def python_pins() -> dict[str, str]:
    """Every direct pin: pyproject.toml (build, runtime, extras) and the tools' list."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    reqs = list(data["project"].get("dependencies", [])) + list(data.get("build-system", {}).get("requires", []))
    for extra in data["project"].get("optional-dependencies", {}).values():
        reqs += extra
    reqs += (ROOT / "scripts/ci/requirements-tools.in").read_text(encoding="utf-8").splitlines()
    return {m.group(1): m.group(2) for req in reqs if (m := PIN.match(req.replace(" ", "")))}


def actions() -> dict[str, str]:
    """Every action of the workflows, with the version in its comment."""
    found = {}
    for path in sorted((ROOT / ".github" / "workflows").glob("*.y*ml")):
        found.update(ACTION.findall(path.read_text(encoding="utf-8")))
    return found


def tools() -> dict[str, tuple[str, str]]:
    found = {}
    for name, path, pattern, repo in TOOLS:
        file = ROOT / path
        m = re.search(pattern, file.read_text(encoding="utf-8")) if file.is_file() else None
        if m is None:
            raise SystemExit(f"outdated: {path} has no version of {name} (pattern: {pattern}): correct TOOLS")
        found[name] = (m.group(1), repo)
    return found


def pypi_latest(name: str) -> str:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=20) as answer:
        return json.load(answer)["info"]["version"]


def github_latest(repo: str) -> str:
    done = subprocess.run(
        ["gh", "api", f"repos/{repo}/releases/latest", "--jq", ".tag_name"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if done.returncode != 0:
        raise OSError(done.stderr.strip() or f"gh ended with {done.returncode}")
    return done.stdout.strip().removeprefix("v")


def crates() -> list[str]:
    """`cargo update --dry-run --verbose` names every crate with a newer release. It writes nothing."""
    done = subprocess.run(
        ["cargo", "update", "--dry-run", "--verbose", "--manifest-path", str(ROOT / "clients/Cargo.toml")],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env={**os.environ, "CARGO_TERM_COLOR": "never"},
    )
    if done.returncode != 0:
        raise OSError(done.stderr.strip()[-400:])
    newer = re.findall(
        r"^\s*(?:Unchanged|Updating) (\S+) v(\S+) (?:\(available: v(\S+?)[,)]|-> v(\S+))", done.stderr, re.M
    )
    return [f"{name} {now} -> {available or update}" for name, now, available, update in newer]


def report(title: str, wanted: dict[str, Callable[[], str]], now: dict[str, str]) -> list[str]:
    """Print what is newer. Returns what could not be looked up."""
    failed, newer = [], []
    with ThreadPoolExecutor(8) as pool:
        jobs = {name: pool.submit(look) for name, look in wanted.items()}
    for name, job in jobs.items():
        try:
            latest = job.result()
        except Exception as error:  # noqa: BLE001 - any failed lookup is reported as one
            failed.append(f"{title}: {name}: {error}")
            continue
        if latest != now[name]:
            newer.append(f"{name} {now[name]} -> {latest}")
    print(f"{title}: {len(now)} checked, {len(newer)} with a newer release")
    for line in newer:
        print(f"  {line}")
    return failed


def main() -> int:
    for tool in ("cargo", "gh"):
        if shutil.which(tool) is None:
            print(f"outdated: {tool} is not installed", file=sys.stderr)
            return 1
    pins, used, pinned = python_pins(), actions(), tools()
    failed = report("Python", {n: lambda n=n: pypi_latest(n) for n in pins}, pins)
    failed += report("Actions", {r: lambda r=r: github_latest(r) for r in used}, used)
    failed += report(
        "Tools",
        {n: lambda r=repo: github_latest(r) for n, (_, repo) in pinned.items()},
        {n: v for n, (v, _) in pinned.items()},
    )
    try:
        newer = crates()
        print(f"Rust crates: {len(newer)} with a newer release")
        for line in newer:
            print(f"  {line}")
    except (OSError, subprocess.TimeoutExpired) as error:
        failed.append(f"Rust crates: {error}")
    for line in failed:
        print(f"could not look up {line}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
