#!/usr/bin/env bash
# Build Beypilot-x86_64.AppImage: the Linux client plus the brain on a
# standalone CPython, in one file. Builds only; never uploads or publishes.
#
#   clients/linux/packaging/build-appimage.sh [--no-pipewire]
#
# Linux x86_64 only. Needs: cargo (pinned toolchain), libpipewire-0.3-dev and
# clang (unless --no-pipewire), curl, sha256sum, tar, file. Every download is
# pinned and checked against its SHA-256 before use; the brain's Python
# dependencies are the exact pins in pyproject.toml, installed as wheels from
# the hash lock scripts/brain-lock-linux.txt.
#
# Output: .scratch/appimage/Beypilot-x86_64.AppImage
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
OUT="$ROOT/.scratch/appimage"
CACHE="$OUT/cache"
APPDIR="$OUT/Beypilot.AppDir"
FEATURES="--features pipewire"
[ "${1:-}" = "--no-pipewire" ] && FEATURES=""

if [ "$(uname -s)-$(uname -m)" != "Linux-x86_64" ]; then
  echo "build-appimage.sh runs on Linux x86_64 only" >&2
  exit 2
fi

# name|url|sha256
# The same CPython version and release as the DMG's (RUNTIME in
# scripts/dmg_brain.py); tests/test_linux_appimage_python.py fails when they differ.
PYTHON="cpython-3.13.18+20261215-x86_64-unknown-linux-gnu-install_only.tar.gz|https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-unknown-linux-gnu-install_only.tar.gz|f047c0214cc4e037b2189b0d48be9e499bb51d8342fe981d4584b2e1414f9740"
TOOL="appimagetool-1.9.1-x86_64.AppImage|https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage|ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
RUNTIME="runtime-20251108-x86_64|https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64|2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"

fetch() { # spec -> prints the verified local path
  local name url sum
  IFS='|' read -r name url sum <<<"$1"
  mkdir -p "$CACHE"
  if [ ! -f "$CACHE/$name" ]; then
    curl --fail --location --proto '=https' --silent --show-error -o "$CACHE/$name.part" "$url"
    mv "$CACHE/$name.part" "$CACHE/$name"
  fi
  if ! echo "$sum  $CACHE/$name" | sha256sum --check --status; then
    echo "checksum mismatch for $name; deleting it" >&2
    rm -f "$CACHE/$name"
    exit 1
  fi
  echo "$CACHE/$name"
}

echo "1/6 client (release$( [ -n "$FEATURES" ] && echo ', pipewire'))"
# No build machine paths in the binary (panic locations, debug strings):
# the repo, the cargo home and the home directory are remapped. Whichever
# mapping wins for a path under both, neither real prefix stays.
# Encoded, with 0x1F between the flags: Cargo splits RUSTFLAGS at every space,
# so a folder with a space in its name stopped the build.
CARGO_HOME_DIR=${CARGO_HOME:-$HOME/.cargo}
SEP=$'\x1f'
export CARGO_ENCODED_RUSTFLAGS="--remap-path-prefix=$HOME=/build-home${SEP}--remap-path-prefix=$CARGO_HOME_DIR=/cargo${SEP}--remap-path-prefix=$ROOT=/beypilot"
# Its own target dir: other flags would rebuild the normal one.
export CARGO_TARGET_DIR="$OUT/target"
# shellcheck disable=SC2086
cargo build --locked --release --manifest-path "$ROOT/clients/Cargo.toml" -p beypilot-linux $FEATURES

echo "2/6 AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin"
install -m 0755 "$CARGO_TARGET_DIR/release/beypilot-linux" "$APPDIR/usr/bin/beypilot-linux"
install -m 0755 "$ROOT/clients/linux/packaging/AppRun" "$APPDIR/AppRun"
install -m 0644 "$ROOT/clients/linux/packaging/com.devsolux.beypilot.desktop" "$APPDIR/com.devsolux.beypilot.desktop"
install -m 0644 "$ROOT/clients/linux/packaging/beypilot.png" "$APPDIR/beypilot.png"  # scripts/make_icons.py
ln -s beypilot.png "$APPDIR/.DirIcon"
# The MIT License asks for its notice in every copy.
install -D -m 0644 "$ROOT/LICENSE" "$APPDIR/usr/share/doc/beypilot/LICENSE"
if [ -n "$FEATURES" ]; then
  # AppRun checks for the host's libpipewire before it starts the client
  # and prints the install command when it is missing.
  mkdir -p "$APPDIR/usr/share/beypilot"
  : >"$APPDIR/usr/share/beypilot/needs-libpipewire"
fi

echo "3/6 standalone CPython"
tar -xzf "$(fetch "$PYTHON")" -C "$APPDIR"   # extracts python/

echo "4/6 brain and its hash-locked dependencies (wheels only)"
# As the DMG and MSI builds do (scripts/dmg_brain.py): every dependency is an
# exact pin in pyproject.toml, installed from scripts/brain-lock-linux.txt
# with --require-hashes --no-deps from PyPI only, with no pip config file and
# no PIP_* variable from this machine. The lock must match the pins, and pip's
# report must hold exact pins only. The brain itself is then built offline
# with the setuptools the lock installed (--no-build-isolation --no-index),
# from a clean copy so nothing stale in the checkout's build/ is packed, and
# setuptools leaves again: the brain never uses it, and its
# distutils-precedence.pth would run at every start.
PY="$APPDIR/python/bin/python3"
LOCK="$ROOT/scripts/brain-lock-linux.txt"
LOCK_TOOL="$ROOT/scripts/dmg_brain.py"
for v in $(compgen -e); do case "$v" in PIP_*) unset "$v" ;; esac; done
export PIP_CONFIG_FILE=/dev/null PIP_NO_INPUT=1
"$PY" -I "$LOCK_TOOL" check-lock --target linux
PIP=("$PY" -I -m pip install --disable-pip-version-check --no-cache-dir --no-compile --no-warn-script-location --no-deps)
"${PIP[@]}" --require-hashes --only-binary ':all:' --index-url https://pypi.org/simple \
  --report "$OUT/pip-report.json" -r "$LOCK"
"$PY" -I "$LOCK_TOOL" check-report --target linux --report "$OUT/pip-report.json"
PROJECT="$OUT/project"
rm -rf "$PROJECT"
mkdir -p "$PROJECT"
cp -R "$ROOT/src" "$ROOT/pyproject.toml" "$ROOT/README.md" "$ROOT/LICENSE" "$PROJECT/"
find "$PROJECT/src" \( -name '__pycache__' -o -name '*.egg-info' \) -prune -exec rm -rf {} +
"${PIP[@]}" --no-build-isolation --no-index "$PROJECT"
"$PY" -I -m pip uninstall --disable-pip-version-check --yes --quiet setuptools
"$PY" -I -m pip check  # every dependency's own requirements are met, without setuptools
rm -rf "$PROJECT"
# No microphone package, no tests, no caches in the image.
find "$APPDIR/python" -name '__pycache__' -type d -prune -exec rm -rf {} +
# pip records where a local project came from (direct_url.json holds the
# checkout's file:// URL). Drop it, and its line in RECORD.
for f in "$APPDIR"/python/lib/python3*/site-packages/*.dist-info/direct_url.json; do
  [ -e "$f" ] || continue
  dist=$(dirname "$f")
  rm -f "$f"
  sed -i "\#^$(basename "$dist")/direct_url.json,#d" "$dist/RECORD"
done

echo "5/6 no build machine paths in what we ship"
SITE=$(echo "$APPDIR"/python/lib/python3*/site-packages)
OURS=("$APPDIR/usr" "$APPDIR/AppRun" "$APPDIR/com.devsolux.beypilot.desktop" "$SITE/beypilot" "$SITE"/beypilot-*.dist-info)
LEAKS=$(grep -rlF --binary-files=text -e "$HOME" -e "$ROOT" "${OURS[@]}" || true)
if [ -n "$LEAKS" ]; then
  echo "build machine paths found in:" >&2
  echo "$LEAKS" >&2
  exit 1
fi
echo "clean: no $HOME or $ROOT in the client, the brain or its metadata"

echo "6/6 AppImage"
TOOL_PATH=$(fetch "$TOOL")
RUNTIME_PATH=$(fetch "$RUNTIME")
chmod +x "$TOOL_PATH"
# --appimage-extract-and-run: no FUSE needed on build machines.
ARCH=x86_64 "$TOOL_PATH" --appimage-extract-and-run --runtime-file "$RUNTIME_PATH" --no-appstream \
  "$APPDIR" "$OUT/Beypilot-x86_64.AppImage"
sha256sum "$OUT/Beypilot-x86_64.AppImage"
echo "built $OUT/Beypilot-x86_64.AppImage (not published)"
