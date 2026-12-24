#!/bin/sh
# Prove that the packed app works on this Mac without any outside Python:
# mount the DMG read-only (or unpack the package for SoluxHub), run the app's own
# self-test from there with
# a PATH that has no Homebrew, pyenv, uv or system Python, and check that the
# app started its bundled brain, picked the Demo model and finished a dry run.
#
#   scripts/check_dmg.sh [file.dmg or file.app.tar.gz]   default: the DMG of this version in dist/
#
# Uses only tools every Mac has (hdiutil, codesign, plutil, grep). Writes the
# self-test output (result.json, brain.log, three onboarding PNGs) to
# a new run directory under build/dmg/check/ (BEYPILOT_CHECK_OUT to move it). Nothing is clicked or
# typed, no permission is asked, no key is read, and the app runs with an empty
# home folder of its own (see app/Sources/BeypilotApp/SelfTest.swift).
set -eu
# Resolved (pwd -P), as dmg_brain.py resolves the paths it builds from, so a
# checkout reached through a symlink is still found by the leak check below.
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
VERSION="$(sed -n 's/^version = "\(.*\)"$/\1/p' "$ROOT/pyproject.toml" | head -1)"
DMG="${1:-$ROOT/dist/Beypilot-$VERSION-macos-aarch64.dmg}"
OUTPUT_ROOT="${BEYPILOT_CHECK_OUT:-$ROOT/build/dmg/check}"
MNT="$ROOT/build/dmg/mnt"
CLEAN_PATH=/bin:/sbin

fail() { printf 'FAIL: %s\n' "$1" >&2; exit 1; }
[ -f "$DMG" ] || fail "no file at $DMG (run scripts/build_dmg.sh)"
mkdir -p "$OUTPUT_ROOT"
OUT="$(mktemp -d "$OUTPUT_ROOT/run.XXXXXX")"
echo "== self-test output: $OUT"

case "$DMG" in
  *.app.tar.gz)
    echo "== unpack $DMG"
    MNT="$OUT/unpacked"
    mkdir "$MNT"
    tar -xzf "$DMG" -C "$MNT" ;;
  *)
    echo "== mount $DMG (read-only)"
    mkdir -p "$MNT"
    hdiutil attach -quiet -nobrowse -readonly -noautoopen -mountpoint "$MNT" "$DMG"
    trap 'hdiutil detach -quiet "$MNT" 2>/dev/null || hdiutil detach -quiet -force "$MNT" 2>/dev/null || true' EXIT INT TERM ;;
esac
APP="$MNT/Beypilot.app"
PY="$APP/Contents/Resources/brain/python/bin/python3"
[ -x "$PY" ] || fail "no bundled brain at $PY"
cmp -s "$ROOT/LICENSE" "$APP/Contents/Resources/LICENSE" || fail "the app does not carry this checkout's LICENSE"
codesign --verify --strict --deep "$APP" || fail "the app's signature does not verify"
echo "   signature ok: $(codesign -dv "$APP" 2>&1 | grep -E '^(Authority|Signature)=' | head -1)"
echo "   runtime flags: $(codesign -dv "$APP" 2>&1 | grep -o 'flags=[^ ]*' | head -1)"
if spctl --assess --type execute "$APP" 2>/dev/null; then
  echo "   Gatekeeper: accepted"
else
  echo "   Gatekeeper: not accepted (expected for an ad-hoc or un-notarized build)"
fi

echo "== no build paths inside the app (the build root anywhere, the home folder in our files)"
[ -n "${HOME:-}" ] || fail "HOME is not set"
HOME_P="$(cd "$HOME" && pwd -P)"
LEAKS="$(grep -r -l -a -F -e "$ROOT" "$APP" 2>/dev/null | head -5 || true)"
[ -z "$LEAKS" ] || fail "the build root inside the app (strip or rebuild): $LEAKS"
# The home folder is checked in the files we build, as dmg_brain.py does: not
# in the bundled runtime's prebuilt PyPI wheels, built on their makers'
# machines (on GitHub's macOS runners every build has the same home folder,
# theirs and ours). The brain's own package and dist-info inside it are checked on
# their own, and must be there. find -prune: grep's --exclude-dir matches
# folder names anywhere, not this one path.
RUNTIME="$APP/Contents/Resources/brain/python"
OWN_PKG=""
OWN_DIST=""
for d in "$RUNTIME"/lib/python3*/site-packages/beypilot; do [ -d "$d" ] && OWN_PKG="$d"; done
for d in "$RUNTIME"/lib/python3*/site-packages/beypilot-*.dist-info; do [ -d "$d" ] && OWN_DIST="$d"; done
[ -n "$OWN_PKG" ] || fail "no brain package (site-packages/beypilot) inside the app"
[ -n "$OWN_DIST" ] || fail "no beypilot dist-info in the app's site-packages"
LEAKS="$({
  find "$APP" -path "$RUNTIME" -prune -o -type f -exec grep -l -a -F -e "$HOME" -e "$HOME_P" {} +
  grep -r -l -a -F -e "$HOME" -e "$HOME_P" "$OWN_PKG" "$OWN_DIST"
} 2>/dev/null | head -5 || true)"
[ -z "$LEAKS" ] || fail "the home folder inside our own files (strip or rebuild): $LEAKS"
echo "   none"

echo "== no outside Python on the self-test PATH ($CLEAN_PATH)"
if env -i PATH="$CLEAN_PATH" /bin/sh -c 'command -v python3 || command -v python || command -v uv' >/dev/null; then
  fail "a Python or uv is reachable on $CLEAN_PATH"
fi
echo "   none"

echo "== the bundled brain says its version"
# HOME moves the brain's home folder, CFFIXED_USER_HOME the one macOS gives the app.
EMPTY_HOME="$OUT/home"
mkdir "$EMPTY_HOME"
SAID="$(env -i HOME="$EMPTY_HOME" PATH="$CLEAN_PATH" "$PY" -I -B -m beypilot.cli --version)" || fail "the brain does not start"
[ "$SAID" = "beypilot $VERSION" ] || fail "the brain says '$SAID', expected 'beypilot $VERSION'"
echo "   $SAID"

echo "== Beypilot --self-test (onboarding > Demo model > disclosure > dry run)"
START=$(date +%s)
env -i HOME="$EMPTY_HOME" CFFIXED_USER_HOME="$EMPTY_HOME" USER="${USER:-}" LOGNAME="${LOGNAME:-}" PATH="$CLEAN_PATH" \
  "$APP/Contents/MacOS/Beypilot" --self-test "$OUT" >"$OUT/self-test.out" 2>"$OUT/self-test.err" || true
END=$(date +%s)
[ -f "$OUT/result.json" ] || { cat "$OUT/self-test.err" >&2; fail "the self-test wrote no result"; }

field() { plutil -extract "$1" raw -o - "$OUT/result.json" 2>/dev/null || echo ""; }
OK="$(field ok)"
GATE="$(field disclosure_gate_held)"
DEMO="$(field demo)"
PROVIDER="$(field provider_spec)"
EXE="$(field brain_executable)"
BUNDLED="$(field brain_bundled)"
LINE="$(grep -m1 '^brain python:' "$OUT/brain.log" || true)"
echo "   provider:  $PROVIDER"
echo "   disclosure: dry run asked before accepting it held at the gate (no brain, no session, no frame): $GATE"
echo "   brain:     $EXE (bundled=$BUNDLED)"
echo "   brain log: $LINE"
echo "   dry run:   $DEMO, $(field planned_steps) steps planned in $(field seconds) s (self-test total $((END - START)) s)"
echo "   said:      $(field said)"

# The brain reports sys.executable as it was launched, which can differ from
# PY by a symlinked folder on the way (/var and /private/var, a symlinked
# checkout). Compare folders resolved on both sides; the file name is kept.
resolve() {
  d="$(dirname -- "$1")"
  if [ -d "$d" ]; then printf '%s/%s\n' "$(cd "$d" && pwd -P)" "$(basename -- "$1")"; else printf '%s\n' "$1"; fi
}
PY_R="$(resolve "$PY")"
LOGGED="${LINE#brain python: }"
LOGGED="${LOGGED%% (Python *}"

[ "$PROVIDER" = "fake:demo" ] || fail "onboarding did not reach the Demo model"
[ "$GATE" = "true" ] || fail "something connected before the disclosure was accepted"
[ "$BUNDLED" = "true" ] && [ "$(resolve "$EXE")" = "$PY_R" ] || fail "the app did not start its bundled brain"
case "$LINE" in
  "brain python: "*" (Python "*", bundled in Beypilot.app)") ;;
  *) fail "the brain's startup log does not name the bundled interpreter" ;;
esac
[ "$(resolve "$LOGGED")" = "$PY_R" ] || fail "the brain's startup log names another interpreter: $LOGGED"
[ "$OK" = "true" ] && [ "$DEMO" = "done" ] || fail "the dry run did not finish: $DEMO"
echo "PASS ($OUT)"
