"""The Linux AppImages bundle the same CPython as the Mac app.

All of them ship a python-build-standalone CPython. The brain is tested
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
    r'^    PYTHON="(?P<name>cpython-(?P<version>3\.\d+\.\d+)\+(?P<release>\d{8})'
    r"-(?P<arch>\w+)-unknown-linux-gnu-install_only\.tar\.gz)"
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


def pins() -> dict[str, re.Match]:
    found = {m["arch"]: m for m in PIN.finditer(SCRIPT)}
    assert set(found) == {"x86_64", "aarch64"}, "one PYTHON=name|url|sha256 pin for each processor"
    return found


def test_every_download_is_pinned_by_url_and_sha256():
    for m in pins().values():
        release, name = m["release"], m["name"]
        assert m["url"] == (
            "https://github.com/astral-sh/python-build-standalone/releases/download/"
            f"{release}/{name.replace('+', '%2B')}"
        )
    for tool in ("TOOL", "RUNTIME"):
        assert len(re.findall(rf'(?m)^    {tool}="[^|"]+\|https://[^|"]+\|[0-9a-f]{{64}}"$', SCRIPT)) == 2, tool
    assert 'tar -xzf "$(fetch "$PYTHON")"' in SCRIPT  # extracted only after the checksum passed


def test_the_appimage_bundles_the_dmg_python(dmg):
    for m in pins().values():
        assert (m["version"], m["release"]) == (dmg.RUNTIME["python"], dmg.RUNTIME["release"])


def test_dependencies_install_from_the_linux_hash_lock():
    """As on the Mac and on Windows: no wheel is taken from PyPI on its version alone."""
    assert '"$PY" -I "$LOCK_TOOL" check-lock --target linux' in SCRIPT
    assert 'LOCK="$ROOT/scripts/brain-lock-linux.txt"' in SCRIPT
    assert "PIP_*) unset" in SCRIPT and "export PIP_CONFIG_FILE=/dev/null PIP_NO_INPUT=1" in SCRIPT
    assert "--no-deps)" in SCRIPT  # every pip install of the step, the brain's included
    assert (
        "--require-hashes --only-binary ':all:' --index-url https://pypi.org/simple \\\n"
        '  --report "$OUT/pip-report.json" -r "$LOCK"'
    ) in SCRIPT
    assert '"$PY" -I "$LOCK_TOOL" check-report --target linux --report "$OUT/pip-report.json"' in SCRIPT
    assert '--no-build-isolation --no-index "$PROJECT"' in SCRIPT
    # setuptools only builds the brain: it leaves before anything is packed.
    assert "pip uninstall --disable-pip-version-check --yes --quiet setuptools" in SCRIPT
    # Nothing installs from an unhashed resolution any more.
    assert '--no-binary beypilot "$ROOT"' not in SCRIPT
    # In this order: the lock is checked before pip reads it, and pip's report
    # before the brain is built on what it installed.
    step = SCRIPT.split('echo "4/6', 1)[1].split('echo "5/6', 1)[0]
    lines = [line for line in step.splitlines() if not line.lstrip().startswith("#")]
    order = [
        "check-lock --target",
        "--require-hashes",
        "check-report --target",
        "--no-build-isolation",
        "pip uninstall",
    ]
    at = [next(i for i, line in enumerate(lines) if part in line) for part in order]
    assert at == sorted(at), dict(zip(order, at, strict=True))


def test_the_linux_lock_matches_the_pins_without_mac_or_windows_packages(dmg):
    assert dmg.TARGETS["linux"][4] == dmg.PY_MINOR
    pins = dmg.check_target_lock("linux")  # raises on any difference
    lock = dmg.parse_lock(dmg.LINUX_LOCK.read_text(encoding="utf-8"))
    assert set(lock) == set(pins) and "setuptools" in lock and "mcp" in lock
    assert not any(n.startswith("pyobjc") for n in lock) and "pywin32" not in lock and "onnxruntime" not in lock
    assert all(hashes for _, hashes in lock.values())
