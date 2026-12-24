"""The files of a release: exactly these, and nothing else. Stdlib only.

    python3 scripts/release/files.py list <version>           print their names
    python3 scripts/release/files.py sums <folder> <version>  check the folder, then write SHA256SUMS
    python3 scripts/release/files.py check <folder> <version> [--signed]
                                     check the folder and SHA256SUMS; with --signed also
                                     that every file has its Sigstore bundle

A missing, an additional or a wrongly named file stops the release. The Release
workflow's collect job runs `sums` and `check`; people can run `check --signed`
on a downloaded release.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

APP = "Beypilot"
# macos-x86_64 is missing on purpose: cryptography and ONNX Runtime publish no
# wheels for Intel Macs any more (CONTRIBUTING.md, Project profile).
TARGETS = (
    "linux-x86_64.AppImage",
    "linux-aarch64.AppImage",
    "macos-aarch64.app.tar.gz",
    "macos-aarch64.dmg",
    "windows-x64.exe",
    "windows-arm64.exe",
)
# The bill of materials and the filled Homebrew cask.
ADDITIONAL = ("sbom.spdx.json", "homebrew-cask.rb")
SUMS = "SHA256SUMS"
BUNDLE = ".sigstore.json"
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def expected(version: str) -> list[str]:
    return [f"{APP}-{version}-{rest}" for rest in TARGETS + ADDITIONAL]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def name_problems(folder: Path, wanted: list[str]) -> list[str]:
    """Missing, additional and empty entries of the folder."""
    if not folder.is_dir():
        return [f"{folder} is not a folder"]
    found = {p.name: p for p in folder.iterdir()}
    out = [f"missing: {name}" for name in wanted if name not in found]
    out += [f"not a release file: {name}" for name in sorted(found) if name not in wanted]
    for name in sorted(set(wanted) & set(found)):
        path = found[name]
        if path.is_symlink() or not path.is_file():
            out.append(f"not a plain file: {name}")
        elif path.stat().st_size == 0:
            out.append(f"empty: {name}")
    return out


def sums(folder: Path, version: str) -> list[str]:
    """Write SHA256SUMS in the format of sha256sum, when the folder is complete."""
    wanted = expected(version)
    if problems := name_problems(folder, wanted):
        return problems
    lines = [f"{sha256(folder / name)}  {name}\n" for name in sorted(wanted)]
    (folder / SUMS).write_text("".join(lines), encoding="ascii", newline="\n")
    return []


def problems(folder: Path, version: str, signed: bool = False) -> list[str]:
    files = expected(version)
    wanted = [*files, SUMS]
    if signed:
        wanted += [name + BUNDLE for name in wanted]
    if out := name_problems(folder, wanted):
        return out
    # The limits SoluxHub sets for what it reads before it installs.
    for name in wanted:
        if name == SUMS or name.endswith(BUNDLE):
            if (folder / name).stat().st_size > 64 * 1024:
                out.append(f"larger than 64 KiB: {name}")
    listed: dict[str, str] = {}
    for line in (folder / SUMS).read_text(encoding="utf-8").splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})  (\S+)", line)
        if m is None or m.group(2) in listed:
            out.append(f"{SUMS} has a line that is malformed or names a file twice: {line[:120]!r}")
        else:
            listed[m.group(2)] = m.group(1)
    for name in sorted(set(files) | set(listed)):
        if name not in listed:
            out.append(f"{SUMS} does not list {name}")
        elif name not in files:
            out.append(f"{SUMS} lists {name}, which does not belong there")
        elif listed[name] != sha256(folder / name):
            out.append(f"{SUMS} has another SHA-256 for {name}")
    return out


def main(argv: list[str]) -> int:
    args = argv[1:]
    signed = "--signed" in args
    if signed:
        args.remove("--signed")
    command = args[0] if args else ""
    if len(args) != {"list": 2, "sums": 3, "check": 3}.get(command, -1) or (signed and command != "check"):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    version = args[-1]
    if not VERSION.fullmatch(version):
        print(f"::error::{version!r} is not MAJOR.MINOR.PATCH")
        return 2
    if command == "list":
        print("\n".join(expected(version)))
        return 0
    folder = Path(args[1])
    found = sums(folder, version) if command == "sums" else problems(folder, version, signed)
    for problem in found:
        print(f"::error::{problem}")
    if found:
        return 1
    print(f"{folder}: the {len(expected(version))} files of {version}, complete" + (" and signed" if signed else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
