"""The AppImage build's path remapping survives a folder with a space in its
name. A fake `cargo` records what it was given and stops the build there:
nothing is compiled or downloaded."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = Path("clients/linux/packaging/build-appimage.sh")

pytestmark = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="needs bash")


@pytest.mark.parametrize("folder", ["checkout", "check out"])
def test_each_remapping_flag_reaches_cargo_whole(tmp_path, folder):
    root, home = tmp_path / folder, tmp_path / f"{folder} home"
    script = root / SCRIPT
    script.parent.mkdir(parents=True)
    home.mkdir()
    shutil.copyfile(REPO / SCRIPT, script)
    shutil.copyfile(REPO / "pyproject.toml", root / "pyproject.toml")
    fakes, seen = tmp_path / "fakes", tmp_path / "seen"
    fakes.mkdir()
    for name, body in (
        ("uname", '[ "$1" = -s ] && echo Linux || echo x86_64'),
        ("cargo", 'printf %s "$CARGO_ENCODED_RUSTFLAGS" >"$SEEN"; exit 3'),
    ):
        (fakes / name).write_text(f"#!/bin/sh\n{body}\n")
        (fakes / name).chmod(0o755)
    env = dict(os.environ, PATH=f"{fakes}{os.pathsep}{os.environ['PATH']}", HOME=str(home), SEEN=str(seen))
    env.pop("CARGO_HOME", None)
    done = subprocess.run(["bash", str(script)], env=env, timeout=30, capture_output=True, text=True)
    assert done.returncode == 3, done.stderr  # cargo's own answer: the script got that far and stopped
    real = root.resolve()
    assert seen.read_text().split("\x1f") == [
        f"--remap-path-prefix={home}=/build-home",
        f"--remap-path-prefix={home}/.cargo=/cargo",
        f"--remap-path-prefix={real}=/beypilot",
    ]
