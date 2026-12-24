"""One version for a release: [project] version in pyproject.toml, and every
literal copy scripts/version.py writes matches it. The Release workflow refuses a tag that
does not name it. A copy that lags makes a release that reports the wrong
version (beypilot --version, the MSI, SoluxHub on the Mac)."""

from __future__ import annotations

import importlib.util
import re
import shutil
import sys
import tomllib
from pathlib import Path

import pytest

import beypilot

ROOT = Path(__file__).resolve().parents[1]


def load_version_script():
    spec = importlib.util.spec_from_file_location("version_script", ROOT / "scripts" / "version.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses looks the module up by name
    spec.loader.exec_module(mod)
    return mod


V = load_version_script()
VERSION = V.read()


def test_the_version_is_a_release_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION), VERSION


def test_every_copy_matches_pyproject():
    assert V.check(VERSION) == []


def test_the_package_reports_it():
    assert beypilot.__version__ == VERSION


def test_pyproject_and_the_rust_lock_carry_it():
    # Read back with a TOML parser too, so a pattern in scripts/version.py
    # that matched the wrong line would not go unnoticed.
    assert tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"] == VERSION
    cargo = tomllib.loads((ROOT / "clients" / "Cargo.toml").read_text(encoding="utf-8"))
    assert cargo["workspace"]["package"]["version"] == VERSION
    lock = tomllib.loads((ROOT / "clients" / "Cargo.lock").read_text(encoding="utf-8"))
    ours = {p["name"]: p["version"] for p in lock["package"] if p["name"].startswith("beypilot-") and "source" not in p}
    assert ours, "no workspace crates in Cargo.lock"
    assert {name: VERSION for name in ours} == ours


@pytest.mark.parametrize("bad", ["1.0", "v1.0.0", "1.0.0-rc1", "01.0.0", "1.0.0.0", "", "a.b.c"])
def test_only_plain_major_minor_patch_is_accepted(bad):
    assert not V.valid(bad)
    assert V.write(bad) != []


def test_there_is_no_separate_version_file():
    assert not (ROOT / "VERSION").exists(), "pyproject.toml is the one source; VERSION is gone"


def test_set_writes_every_copy_and_check_sees_drift(tmp_path, monkeypatch):
    for copy in (V.SOURCE, *V.COPIES):
        dst = tmp_path / copy.path
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / copy.path, dst)
    monkeypatch.setattr(V, "ROOT", tmp_path)

    assert V.write("12.34.5") == []
    assert V.read() == "12.34.5" and V.check("12.34.5") == []
    meta = tomllib.loads((tmp_path / "pyproject.toml").read_text(encoding="utf-8"))
    assert meta["project"]["version"] == "12.34.5"
    swift = (tmp_path / "app/Sources/BeypilotCore/Protocol.swift").read_text(encoding="utf-8")
    assert 'clientName = "Beypilot.app/12.34"' in swift

    init = tmp_path / "src/beypilot/__init__.py"
    init.write_text(init.read_text(encoding="utf-8").replace("12.34.5", "12.34.4"), encoding="utf-8")
    assert V.check("12.34.5") == ["src/beypilot/__init__.py:3: beypilot --version is '12.34.4', want '12.34.5'"]


def test_the_release_workflow_refuses_a_tag_for_another_version():
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    job = re.search(r"(?ms)^  version:\n(.*?)(?=^  [\w-]+:\n)", text)
    assert job, "no version job in release.yml"
    body = job.group(1)
    assert "scripts/version.py check" in body and "GITHUB_REF_NAME" in body
    for build in ("dmg", "appimage", "msi"):
        m = re.search(rf"(?ms)^  {build}:\n(.*?)(?=^  [\w-]+:\n)", text)
        assert m and re.search(r"^    needs: \[?version\]?$", m.group(1), re.M), f"{build} must need version"
