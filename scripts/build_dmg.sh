#!/bin/sh
# Build Beypilot.app with its brain inside, for a Mac with no Command Line
# Tools, no Python and no clone (macOS 14+, Apple silicon), and pack this one
# finished app twice:
#
#   dist/Beypilot-<version>-macos-aarch64.app.tar.gz   for SoluxHub
#   dist/Beypilot-<version>-macos-aarch64.dmg          to install by hand
#
#   scripts/build_dmg.sh             build, sign, and notarize when credentials are set
#   scripts/build_dmg.sh --check     then run scripts/check_dmg.sh on the result
#   scripts/build_dmg.sh --stage     only build the unsigned app
#   scripts/build_dmg.sh --finish    sign and pack the app of an earlier --stage
#
# The Release workflow runs the last two, so that everything is compiled before
# the signing certificate is there.
#
# The build machine needs what `make app` needs (Command Line Tools with
# Swift 6, Python 3.13+ to run the helper) plus network for the pinned runtime
# and the pinned wheels. Signing and notarization are driven by environment
# variables (names only below, values never printed):
#
#   BEYPILOT_SIGN_ID          "Developer ID Application: Name (TEAMID)", in a keychain on the search list
#   BEYPILOT_NOTARY_PROFILE   notarytool keychain profile (xcrun notarytool store-credentials NAME)
#   BEYPILOT_NOTARY_KEYCHAIN  the keychain with that profile, when it is not the login keychain
#
# Without BEYPILOT_SIGN_ID the app is ad-hoc signed and notarization is skipped
# (said clearly at the end). Intermediate files: build/dmg/ (BEYPILOT_DMG_WORK to
# move it). BEYPILOT_PIP_CACHE keeps the downloaded wheels between builds; every
# wheel is checked against its hash either way.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${BEYPILOT_DMG_WORK:-$ROOT/build/dmg}"
DIST="${BEYPILOT_DMG_DIST:-$ROOT/dist}"
CHECK=0
STAGE_APP=1
FINISH=1
for arg in "$@"; do
  case "$arg" in
    --check) CHECK=1 ;;
    --stage) FINISH=0 ;;
    --finish) STAGE_APP=0 ;;
    -h|--help) sed -n '2,33p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg (see --help)"; exit 2 ;;
  esac
done

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nerror: %s\n' "$1" >&2; exit 1; }
START=$(date +%s)

[ "$(uname -s)" = Darwin ] || fail "the DMG is built on macOS"
[ "$(uname -m)" = arm64 ] || fail "the bundled runtime is Apple silicon only for now; build on an Apple silicon Mac"
command -v swift >/dev/null 2>&1 || fail "Swift is missing on this build machine: xcode-select --install"

pick_python() {
  for p in "$ROOT/.venv/bin/python" "$(command -v python3.13 || true)" "$(command -v python3.14 || true)" \
           "$(command -v python3 || true)"; do
    [ -n "$p" ] && [ -x "$p" ] || continue
    if "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 13) else 1)' 2>/dev/null; then
      echo "$p"; return 0
    fi
  done
  return 1
}
HOST_PY="$(pick_python)" || fail "the build helper needs Python 3.13+ on the build machine (make brain-only, or brew install python)"
HELPER="$ROOT/scripts/dmg_brain.py"

VERSION="$("$HOST_PY" "$ROOT/scripts/version.py" show)"
PACKAGE="$DIST/Beypilot-$VERSION-macos-aarch64.app.tar.gz"
DMG="$DIST/Beypilot-$VERSION-macos-aarch64.dmg"

STAGE="$WORK/stage"
APP="$STAGE/Beypilot.app"
mkdir -p "$WORK" "$DIST"

# ---------------------------------------------------------------- app and brain
if [ "$STAGE_APP" = 1 ]; then
  step "Beypilot.app (release build)"
  # Never a local identity in a DMG for other Macs: ad hoc, or BEYPILOT_SIGN_ID.
  BEYPILOT_CONFIG=release BEYPILOT_SIGNING=adhoc BEYPILOT_LOCAL_SIGN=0 "$ROOT/app/scripts/bundle.sh"
  rm -rf "$STAGE"
  mkdir -p "$STAGE"
  ditto "$ROOT/app/build/Beypilot.app" "$APP"
  # Debug symbols carry this machine's build paths (object files, home folder):
  # strip them before signing. check_dmg.sh greps the result for the build root.
  strip -S "$APP/Contents/MacOS/Beypilot"

  step "Bundled brain (pinned runtime and dependencies)"
  "$HOST_PY" "$HELPER" stage --app "$APP" --cache "$WORK/cache"
fi
if [ "$FINISH" = 0 ]; then
  step "Staged, not signed: $APP"
  exit 0
fi
[ -d "$APP" ] || fail "no staged app at $APP (run scripts/build_dmg.sh --stage)"

# ---------------------------------------------------------------- signature
MODE="$("$HOST_PY" "$HELPER" plan --field mode)"
IDENTITY="$("$HOST_PY" "$HELPER" plan --field identity)"
WHY="$("$HOST_PY" "$HELPER" plan --field why)"
step "Release plan: $MODE ($WHY)"

step "Signature"
"$HOST_PY" "$HELPER" sign --app "$APP" --identity "$IDENTITY"

# Every build, not only with --check: a DMG never ships with this machine's paths.
step "Leak check"
"$HOST_PY" "$HELPER" leaks --app "$APP"

notarize() (  # file
  NOTARY_ARGS="$("$HOST_PY" "$HELPER" plan --field notary)"
  # One argument per line. Treat any wildcard characters in paths literally.
  IFS='
'
  set -f
  # shellcheck disable=SC2086
  "$ROOT/scripts/release/notarize.sh" "$1" $NOTARY_ARGS
)

if [ "$MODE" = notarize ]; then
  step "Notarize and staple the app"
  ZIP="$WORK/Beypilot-notarize.zip"
  rm -f "$ZIP"
  ditto -c -k --keepParent "$APP" "$ZIP"
  notarize "$ZIP"
  xcrun stapler staple "$APP"
  xcrun stapler validate "$APP"
  rm -f "$ZIP"
fi

# ---------------------------------------------------------------- package
# The finished app, alone at the top of the archive. Without COPYFILE_DISABLE
# macOS may add hidden ._ files, which SoluxHub refuses.
step "$(basename "$PACKAGE")"
rm -f "$DIST"/Beypilot-*-macos-*
COPYFILE_DISABLE=1 tar -czf "$PACKAGE" -C "$STAGE" Beypilot.app

# ---------------------------------------------------------------- dmg
step "$(basename "$DMG")"
ROOTDIR="$WORK/dmgroot"
rm -rf "$ROOTDIR"
mkdir -p "$ROOTDIR"
ditto "$APP" "$ROOTDIR/Beypilot.app"
ln -s /Applications "$ROOTDIR/Applications"
hdiutil create -quiet -volname Beypilot -srcfolder "$ROOTDIR" -fs APFS -format ULMO -ov "$DMG"
rm -rf "$ROOTDIR"
if [ -n "$IDENTITY" ]; then
  codesign --force --timestamp --sign "$IDENTITY" "$DMG"
fi
if [ "$MODE" = notarize ]; then
  step "Notarize and staple the DMG"
  notarize "$DMG"
  xcrun stapler staple "$DMG"
  xcrun stapler validate "$DMG"
  spctl --assess --type open --context context:primary-signature --verbose "$DMG"
fi
hdiutil verify -quiet "$DMG"

# ---------------------------------------------------------------- done
END=$(date +%s)
SIZE=$(du -h "$DMG" | cut -f1 | tr -d ' ')
step "Built $DMG ($SIZE) in $((END - START)) s"
shasum -a 256 "$PACKAGE" "$DMG"
case "$MODE" in
  notarize) echo "    Developer ID signed, notarized and stapled (app and DMG)." ;;
  signed)
    echo "    Developer ID signed. NOTARIZATION SKIPPED: $WHY."
    echo "    Gatekeeper will block it on other Macs until it is notarized." ;;
  *)
    echo "    Ad-hoc signed. NOTARIZATION SKIPPED: $WHY."
    echo "    Fine on this Mac; on another Mac, Gatekeeper blocks a downloaded copy"
    echo "    (right-click > Open, or System Settings > Privacy & Security > Open Anyway)." ;;
esac
echo "    Check it: scripts/check_dmg.sh $DMG"
if [ "$CHECK" = 1 ]; then
  "$ROOT/scripts/check_dmg.sh" "$DMG"
fi
