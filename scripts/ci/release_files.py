"""Check the release folder before anything is signed or uploaded. Stdlib only.

    python3 scripts/ci/release_files.py <dist-dir> [--signed]

A release carries only the files below. The check fails when the folder holds
any other file or a subfolder, holds no installer, has the DMG without the one
package SoluxHub installs, or SHA256SUMS does not list exactly the other files
with their SHA-256, so nothing else (README images, logs, build leftovers) can
reach a release. With --signed every file, SHA256SUMS included, must also have
its Sigstore bundle <file>.sigstore.json.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

INSTALLERS = ("Beypilot-macOS.dmg", "Beypilot-linux-x86_64.AppImage", "Beypilot-windows-x64.msi")
ALLOWED = frozenset(INSTALLERS + ("beypilot.rb", "beypilot-sbom.spdx.json", "SHA256SUMS"))
PACKAGE = re.compile(r"Beypilot-\d+\.\d+\.\d+-macos-arm64\.app\.tar\.gz")  # what SoluxHub installs
BUNDLE = ".sigstore.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def allowed(name: str) -> bool:
    return name in ALLOWED or PACKAGE.fullmatch(name) is not None


def problems(dist: Path, signed: bool = False) -> list[str]:
    if not dist.is_dir():
        return [f"{dist} is not a folder"]
    found = sorted(dist.iterdir())
    bundles = {p.name for p in found if signed and p.is_file() and p.name.endswith(BUNDLE)}
    names = {p.name for p in found if p.is_file()} - bundles
    out = [
        f"not a release file: {p.name}"
        for p in found
        if not p.is_file() or not allowed(p.name.removesuffix(BUNDLE) if p.name in bundles else p.name)
    ]
    if signed:
        out += [f"{name} has no Sigstore bundle" for name in sorted(names) if name + BUNDLE not in bundles]
        out += [f"{b} belongs to no file" for b in sorted(bundles) if b.removesuffix(BUNDLE) not in names]
    if not names & set(INSTALLERS):
        out.append("no installer in the release")
    packages = [n for n in names if PACKAGE.fullmatch(n)]
    if len(packages) != int("Beypilot-macOS.dmg" in names):
        out.append(f"{len(packages)} package(s) for SoluxHub, expected one with the DMG and none without it")
    if "SHA256SUMS" not in names:
        return out + ["SHA256SUMS is missing"]
    listed: dict[str, str] = {}
    for line in (dist / "SHA256SUMS").read_text().splitlines():
        digest, _, name = line.strip().partition(" ")
        listed[name.strip().lstrip("*")] = digest
    for name in sorted((names - {"SHA256SUMS"}) | set(listed)):
        if name not in listed:
            out.append(f"SHA256SUMS does not list {name}")
        elif name not in names:
            out.append(f"SHA256SUMS lists {name}, which is not in the release")
        elif listed[name] != sha256(dist / name):
            out.append(f"SHA256SUMS has the wrong SHA-256 for {name}")
    return out


def main(argv: list[str]) -> int:
    signed = argv[2:] == ["--signed"]
    if len(argv) != 2 + signed:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    found = problems(Path(argv[1]), signed)
    for p in found:
        print(f"::error::{p}")
    if found:
        print(
            f"release files: only {', '.join(sorted(ALLOWED))} and Beypilot-<version>-macos-arm64.app.tar.gz may be released",
            file=sys.stderr,
        )
        return 1
    print("release files: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
