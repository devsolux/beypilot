"""scripts/ci/release_files.py: only installers, the package for SoluxHub, the
cask, the SBOM and SHA256SUMS reach a release, each with its Sigstore bundle, and
release.yml checks dist/ before signing and before uploading it."""

from __future__ import annotations

import hashlib
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release_files = load("release_files", "scripts/ci/release_files.py")
dmg_brain = load("dmg_brain", "scripts/dmg_brain.py")


def make(dist: Path, names: list[str], sums: dict[str, str] | None = None) -> Path:
    dist.mkdir()
    for name in names:
        (dist / name).write_bytes(name.encode())
    if sums is None:
        sums = {n: hashlib.sha256(n.encode()).hexdigest() for n in names}
    (dist / "SHA256SUMS").write_text("".join(f"{d}  {n}\n" for n, d in sums.items()))
    return dist


PACKAGE = "Beypilot-1.2.3-macos-arm64.app.tar.gz"
RELEASE = [
    "Beypilot-macOS.dmg",
    PACKAGE,
    "Beypilot-linux-x86_64.AppImage",
    "Beypilot-windows-x64.msi",
    "beypilot-sbom.spdx.json",
]


def test_the_expected_release_passes(tmp_path, capsys):
    dist = make(tmp_path / "dist", RELEASE + ["beypilot.rb"])
    assert release_files.problems(dist) == []
    assert release_files.main(["x", str(dist)]) == 0
    assert "release files: ok" in capsys.readouterr().out


def test_one_installer_is_enough(tmp_path):
    assert release_files.problems(make(tmp_path / "dist", ["Beypilot-windows-x64.msi"])) == []


def test_the_dmg_comes_with_one_package_for_soluxhub(tmp_path):
    other = PACKAGE.replace("1.2.3", "1.2.4")
    for i, names in enumerate((["Beypilot-macOS.dmg"], ["Beypilot-macOS.dmg", PACKAGE, other], [PACKAGE])):
        found = release_files.problems(make(tmp_path / str(i), names))
        assert any("package(s) for SoluxHub" in p for p in found), names


def test_a_signed_release_needs_every_bundle(tmp_path, capsys):
    dist = make(tmp_path / "dist", RELEASE)
    for name in [*RELEASE, "SHA256SUMS"]:
        (dist / f"{name}.sigstore.json").write_text("{}")
    assert release_files.problems(dist, signed=True) == []
    assert release_files.main(["x", str(dist), "--signed"]) == 0
    assert f"not a release file: {PACKAGE}.sigstore.json" in release_files.problems(dist)  # not signed yet
    (dist / "SHA256SUMS.sigstore.json").unlink()
    (dist / "demo.gif.sigstore.json").write_text("{}")
    assert release_files.problems(dist, signed=True) == [
        "not a release file: demo.gif.sigstore.json",
        "SHA256SUMS has no Sigstore bundle",
        "demo.gif.sigstore.json belongs to no file",
    ]
    assert release_files.main(["x", str(dist), "--signed"]) == 1
    assert release_files.main(["x", str(dist), "--other"]) == 2
    capsys.readouterr()


@pytest.mark.parametrize(
    "extra", ["beypilot-icon-light.png", "demo.gif", "build.log", "Beypilot.dmg", "Beypilot-macos-arm64.app.tar.gz"]
)
def test_any_other_file_fails(tmp_path, extra):
    dist = make(tmp_path / "dist", RELEASE + [extra])
    assert f"not a release file: {extra}" in release_files.problems(dist)
    assert release_files.main(["x", str(dist)]) == 1


def test_a_subfolder_fails(tmp_path):
    dist = make(tmp_path / "dist", RELEASE)
    (dist / "assets").mkdir()
    assert "not a release file: assets" in release_files.problems(dist)


def test_no_installer_fails(tmp_path):
    assert "no installer in the release" in release_files.problems(make(tmp_path / "dist", ["beypilot-sbom.spdx.json"]))


def test_sha256sums_must_match_the_files_exactly(tmp_path):
    good = {n: hashlib.sha256(n.encode()).hexdigest() for n in RELEASE}
    missing = dict(good)
    del missing["Beypilot-windows-x64.msi"]
    assert "SHA256SUMS does not list Beypilot-windows-x64.msi" in release_files.problems(
        make(tmp_path / "a", RELEASE, missing)
    )
    wrong = dict(good, **{"Beypilot-macOS.dmg": "0" * 64})
    assert "SHA256SUMS has the wrong SHA-256 for Beypilot-macOS.dmg" in release_files.problems(
        make(tmp_path / "b", RELEASE, wrong)
    )
    ghost = dict(good, **{"beypilot.rb": "0" * 64})
    assert "SHA256SUMS lists beypilot.rb, which is not in the release" in release_files.problems(
        make(tmp_path / "c", RELEASE, ghost)
    )
    dist = make(tmp_path / "d", RELEASE)
    (dist / "SHA256SUMS").unlink()
    assert "SHA256SUMS is missing" in release_files.problems(dist)


def test_binary_mode_lines_are_read(tmp_path):
    dist = make(tmp_path / "dist", RELEASE)
    text = (dist / "SHA256SUMS").read_text().replace("  ", " *")
    (dist / "SHA256SUMS").write_text(text)
    assert release_files.problems(dist) == []


def job(name: str) -> str:
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    return re.search(rf"(?ms)^  {name}:\n(.*?)(?=^  (?:#.*|[\w-]+:)\n|\Z)", text).group(1)


def test_release_yml_releases_dist_only_after_the_check():
    assemble, sign, release = job("assemble"), job("sign"), job("release")
    assert "assets/" not in assemble.replace("(docs/assets/, the", ""), "a release must not use the repo's images"
    check = "python3 scripts/ci/release_files.py dist"
    assert assemble.index(check) < assemble.index("name: unsigned-release")
    assert "needs: assemble" in sign and "needs: sign" in release
    for use in ('gh release upload "$TAG" dist/*', 'gh release create "$TAG" dist/*'):
        assert release.index(f"{check} --signed") < release.index(use), use


def test_only_the_signing_job_has_the_runs_identity_and_it_runs_nothing_from_the_tree():
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    sign = job("sign")
    assert text.count("id-token: write") == sign.count("id-token: write") == 1
    assert "actions/checkout" not in sign
    assert sign.index("cosign sign-blob") < sign.index("cosign verify-blob") < sign.index("name: signed-release")


def test_the_mac_app_is_packed_after_it_is_stapled():
    script = (ROOT / "scripts" / "build_dmg.sh").read_text(encoding="utf-8")
    assert (
        script.index('stapler staple "$APP"') < script.index("COPYFILE_DISABLE=1 tar") < script.index("hdiutil create")
    )


def test_the_dmg_is_notarized_only_with_an_identity_and_a_notary_login():
    login = {"BEYPILOT_NOTARY_PROFILE": "release", "BEYPILOT_NOTARY_KEYCHAIN": "/a folder/signing.keychain-db"}
    identity = {"BEYPILOT_SIGN_ID": "Developer ID Application: Example (TEAM123456)"}
    assert dmg_brain.plan({})["mode"] == dmg_brain.plan(login)["mode"] == "adhoc"
    assert dmg_brain.plan(identity)["mode"] == "signed"
    full = dmg_brain.plan(identity | login)
    assert full["mode"] == "notarize"
    assert full["notary"] == ["--keychain-profile", "release", "--keychain", "/a folder/signing.keychain-db"]
