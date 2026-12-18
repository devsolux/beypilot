"""The Linux AppImage bundles the same CPython as the macOS DMG.

Both installers ship a python-build-standalone CPython. The brain is tested
on that Python, and the Rust gate and line parity fixtures were recorded with
its Unicode tables (3.13), so the AppImage follows the DMG's pin
(RUNTIME in scripts/dmg_brain.py) instead of drifting on its own. These
checks read the build script only; the AppImage is built on Linux.
"""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "clients/linux/packaging/build-appimage.sh").read_text(encoding="utf-8")
PIN = re.compile(
    r'^PYTHON="(?P<name>cpython-(?P<version>3\.\d+\.\d+)\+(?P<release>\d{8})'
    r"-x86_64-unknown-linux-gnu-install_only\.tar\.gz)"
    r"\|(?P<url>[^|]+)\|(?P<sha>[0-9a-f]{64})\"$",
    re.M,
)


@pytest.fixture
def dmg():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import dmg_brain

        yield dmg_brain
    finally:
        sys.path.remove(str(ROOT / "scripts"))


def pin() -> re.Match:
    m = PIN.search(SCRIPT)
    assert m, "no PYTHON=name|url|sha256 pin for a standalone x86_64 Linux CPython"
    return m


def test_the_appimage_python_is_pinned_by_url_and_sha256():
    m = pin()
    release, name = m["release"], m["name"]
    assert m["url"] == (
        f"https://github.com/astral-sh/python-build-standalone/releases/download/{release}/{name.replace('+', '%2B')}"
    )
    assert 'tar -xzf "$(fetch "$PYTHON")"' in SCRIPT  # extracted only after the checksum passed


def test_the_appimage_bundles_the_dmg_python(dmg):
    m = pin()
    assert (m["version"], m["release"]) == (dmg.RUNTIME["python"], dmg.RUNTIME["release"])
