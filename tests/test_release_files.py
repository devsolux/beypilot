"""scripts/release/files.py: a release has exactly its files, SHA256SUMS names
each one once, and every file has its Sigstore bundle."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/release"))

import files  # noqa: E402

NAMES = [
    "Beypilot-1.2.3-linux-x86_64.AppImage",
    "Beypilot-1.2.3-linux-aarch64.AppImage",
    "Beypilot-1.2.3-macos-aarch64.app.tar.gz",
    "Beypilot-1.2.3-macos-aarch64.dmg",
    "Beypilot-1.2.3-windows-x64.exe",
    "Beypilot-1.2.3-windows-arm64.exe",
    "Beypilot-1.2.3-sbom.spdx.json",
    "Beypilot-1.2.3-homebrew-cask.rb",
]


@pytest.fixture
def dist(tmp_path):
    folder = tmp_path / "dist"
    folder.mkdir()
    for name in NAMES:
        (folder / name).write_bytes(name.encode())
    return folder


def run(*args) -> int:
    return files.main(["files.py", *map(str, args)])


def test_the_list_is_the_contract(capsys):
    assert run("list", "1.2.3") == 0
    assert capsys.readouterr().out.split() == NAMES


def test_a_complete_folder_gets_its_checksums(dist):
    assert run("sums", dist, "1.2.3") == 0
    lines = (dist / "SHA256SUMS").read_text().splitlines()
    assert lines == [f"{hashlib.sha256(n.encode()).hexdigest()}  {n}" for n in sorted(NAMES)]
    assert run("check", dist, "1.2.3") == 0


@pytest.mark.parametrize("name", NAMES)
def test_a_missing_file_stops_the_release(dist, name, capsys):
    (dist / name).unlink()
    assert run("sums", dist, "1.2.3") == 1
    assert f"::error::missing: {name}" in capsys.readouterr().out
    assert not (dist / "SHA256SUMS").exists()


@pytest.mark.parametrize(
    "name",
    [
        "Beypilot-1.2.3-macos-x86_64.dmg",  # not a target: no Intel wheels
        "Beypilot-1.2.3-macos-universal.dmg",
        "Beypilot-1.2.3-windows-x64.msi",
        "Beypilot-1.2.3-linux-amd64.deb",
        "Beypilot-1.2.3-linux-x86_64.AppImage.zsync",
        "Beypilot-1.2.4-windows-x64.exe",
        "Beypilot-1.2.3-windows-x64-setup.exe",
        "latest.json",
        "SHA256SUMS.txt",
        "build.log",
    ],
)
def test_an_additional_file_stops_the_release(dist, name, capsys):
    run("sums", dist, "1.2.3")
    (dist / name).write_bytes(b"x")
    assert run("sums", dist, "1.2.3") == 1 and run("check", dist, "1.2.3") == 1
    assert f"::error::not a release file: {name}" in capsys.readouterr().out


def test_a_wrongly_named_file_is_missing_and_additional(dist, capsys):
    (dist / NAMES[4]).rename(dist / "Beypilot_1.2.3_x64-setup.exe")
    assert run("sums", dist, "1.2.3") == 1
    out = capsys.readouterr().out
    assert f"missing: {NAMES[4]}" in out and "not a release file: Beypilot_1.2.3_x64-setup.exe" in out


def test_folders_links_and_empty_files_are_refused(dist, capsys):
    (dist / NAMES[0]).write_bytes(b"")
    (dist / NAMES[1]).unlink()
    (dist / NAMES[1]).mkdir()
    (dist / NAMES[2]).unlink()
    (dist / NAMES[2]).symlink_to(dist / NAMES[3])
    assert run("sums", dist, "1.2.3") == 1
    out = capsys.readouterr().out
    assert f"empty: {NAMES[0]}" in out
    assert f"not a plain file: {NAMES[1]}" in out and f"not a plain file: {NAMES[2]}" in out


def test_checksums_must_match_the_files_exactly(dist):
    run("sums", dist, "1.2.3")
    good = (dist / "SHA256SUMS").read_text()
    first = good.splitlines()[0]
    for text, problem in (
        (good.replace(first + "\n", ""), "does not list"),
        (good.replace(first[:64], "0" * 64), "has another SHA-256 for"),
        (good + f"{'0' * 64}  other.txt\n", "lists other.txt, which does not belong there"),
        (good + first + "\n", "names a file twice"),
        (good.replace("  ", " "), "malformed"),
    ):
        (dist / "SHA256SUMS").write_text(text)
        assert any(problem in p for p in files.problems(dist, "1.2.3")), problem
    (dist / "SHA256SUMS").unlink()
    assert files.problems(dist, "1.2.3") == ["missing: SHA256SUMS"]


def test_a_signed_release_needs_every_bundle(dist):
    run("sums", dist, "1.2.3")
    for name in [*NAMES, "SHA256SUMS"]:
        (dist / f"{name}.sigstore.json").write_text("{}")
    assert run("check", dist, "1.2.3", "--signed") == 0
    assert run("check", dist, "1.2.3") == 1  # not signed yet
    (dist / "SHA256SUMS.sigstore.json").write_bytes(b"x" * (64 * 1024 + 1))
    assert files.problems(dist, "1.2.3", signed=True) == ["larger than 64 KiB: SHA256SUMS.sigstore.json"]
    (dist / "SHA256SUMS.sigstore.json").unlink()
    assert files.problems(dist, "1.2.3", signed=True) == ["missing: SHA256SUMS.sigstore.json"]


@pytest.mark.parametrize(
    "args", [[], ["sums"], ["list", "v1.2.3"], ["list", "1.2"], ["sums", "x", "1.2.3", "--signed"]]
)
def test_wrong_arguments_are_refused(args, capsys):
    assert run(*args) == 2
    capsys.readouterr()
