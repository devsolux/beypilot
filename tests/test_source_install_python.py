"""Which Python scripts/install.sh gives a source build when uv makes the .venv.

It took the newest one that fits, so `make app` moved a checkout from 3.13,
which Beypilot.dmg ships and the tests run on, to 3.14. Runs the real script on
a copy, with a stand-in uv: no network, nothing outside tmp_path."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "install.sh"

if sys.platform != "darwin":
    pytest.skip("scripts/install.sh builds on macOS only", allow_module_level=True)

# `uv venv` works when the version asked for is in $HAVE, or may be downloaded.
UV = """#!/bin/sh
[ "$1" = venv ] || exit 0
echo "$*" >> "$UV_LOG"
want="" download=1 dest=""
while [ $# -gt 0 ]; do
  case "$1" in
    --python) want="$2"; shift ;;
    --no-python-downloads) download=0 ;;
  esac
  dest="$1"; shift
done
case " $HAVE " in *" $want "*) ;; *) [ $download = 1 ] || exit 2 ;; esac
mkdir -p "$dest/bin"
echo "$want" > "$dest/version"
printf '#!/bin/sh\\ncase "$*" in *beypilot.cli*|--version) exit 0 ;; esac\\nexec "%s" "$@"\\n' "$REAL" > "$dest/bin/python"
chmod +x "$dest/bin/python"
"""


@pytest.mark.parametrize(
    ("have", "chosen"),
    [("3.13 3.14", "3.13"), ("3.13", "3.13"), ("3.14", "3.14"), ("", "3.13")],
    ids=["both", "only 3.13", "only 3.14", "none, so uv fetches it"],
)
def test_a_source_build_prefers_the_python_that_ships(tmp_path, have, chosen):
    root, tools = tmp_path / "repo", tmp_path / "bin"
    (root / "scripts").mkdir(parents=True)
    tools.mkdir()
    shutil.copy(SCRIPT, root / "scripts" / "install.sh")
    (tools / "uv").write_text(UV, encoding="utf-8")
    (tools / "uv").chmod(0o755)
    env = {
        "PATH": f"{tools}:/usr/bin:/bin:/usr/sbin:/sbin",
        "HOME": str(tmp_path / "home"),
        "HAVE": have,
        "REAL": sys.executable,
        "UV_LOG": str(tmp_path / "uv.log"),
    }
    done = subprocess.run(
        ["sh", str(root / "scripts" / "install.sh"), "--brain"], env=env, capture_output=True, text=True, timeout=120
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert (root / ".venv" / "version").read_text(encoding="utf-8").strip() == chosen
    downloads = [line for line in (tmp_path / "uv.log").read_text().splitlines() if "--no-python-downloads" not in line]
    assert bool(downloads) == (have == ""), "a download only when no Python fits"
