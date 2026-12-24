#!/bin/sh
# Install Beypilot, the open-source voice and screen agent, in one line:
#
#   curl -fsSL https://devsolux.github.io/beypilot/install.sh | sh
#
# It reads SHA256SUMS from the latest release of
# https://github.com/devsolux/beypilot, which names the files of that version.
# macOS 14+: downloads the DMG, checks it against SHA256SUMS, copies
# Beypilot.app to /Applications (or ~/Applications when /Applications is not
# writable), clears the download quarantine flag on that app only, and opens it.
# Linux: puts the AppImage in ~/.local/bin/beypilot after the same check.
# Windows: prints the link to the installer.
#
# A checksum that is missing or does not match stops the script before
# anything is mounted or installed. It never uses sudo.
#
# Optional settings (environment):
#   BEYPILOT_INSTALL_DIR   where Beypilot.app (macOS) or beypilot (Linux) goes
#   BEYPILOT_NO_OPEN=1     do not open the app when done
#   BEYPILOT_RELEASE_URL   fetch release files from here instead (mirrors, tests)
#   BEYPILOT_OS, BEYPILOT_ARCH   override uname (tests)
set -eu

REPO='devsolux/beypilot'
SUMS_NAME=SHA256SUMS

TMP=""
MNT=""
STAGE=""

say() { printf '%s\n' "$*"; }
fail() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

cleanup() {
  if [ -n "$MNT" ]; then
    hdiutil detach -quiet "$MNT" >/dev/null 2>&1 || hdiutil detach -force -quiet "$MNT" >/dev/null 2>&1 || true
  fi
  if [ -n "$STAGE" ]; then rm -rf "$STAGE"; fi
  if [ -n "$TMP" ]; then rm -rf "$TMP"; fi
}

check_repo() {
  if [ -n "${BEYPILOT_RELEASE_URL:-}" ]; then return; fi
  case "$REPO" in
    *'{{'*) fail "this is the unrendered template of the installer; use the one-liner from the README" ;;
  esac
}

# fetch <url> <file>: HTTPS only (file:// for a local mirror), redirects HTTPS only.
# The file has to be there too: some curl builds (macOS 27's 8.14.1) exit 0
# after a failed download when --retry is on.
fetch() {
  if ! curl -fsSL --proto '=https,file' --proto-redir '=https' --retry 2 -o "$2" "$1" || [ ! -s "$2" ]; then
    fail "could not download $1 (is there a release with this file yet?)"
  fi
}

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  else
    echo "none"
  fi
}

# verify <file> <name>: the file's SHA-256 must equal the line for <name> in SHA256SUMS.
verify() {
  expected=$(awk -v n="$2" '{ f = $2; sub(/^\*/, "", f); if (f == n) { print tolower($1); exit } }' "$TMP/$SUMS_NAME")
  [ -n "$expected" ] || fail "$2 is not listed in $SUMS_NAME; nothing was installed"
  case "$expected" in
    *[!0-9a-f]*) fail "$SUMS_NAME has a malformed line for $2; nothing was installed" ;;
  esac
  [ "${#expected}" -eq 64 ] || fail "$SUMS_NAME has a malformed line for $2; nothing was installed"
  actual=$(sha256_of "$1")
  [ "$actual" != "none" ] || fail "need sha256sum or shasum to check the download; nothing was installed"
  [ "$actual" = "$expected" ] || fail "checksum mismatch for $2 (expected $expected, got $actual); nothing was installed"
  say "Checksum OK ($2)"
}

# download_checked <ending>: sets NAME to Beypilot-<version>-<ending> of the
# latest release, as its SHA256SUMS names it, and puts the checked file at $TMP/$NAME.
download_checked() {
  TMP=$(mktemp -d "${TMPDIR:-/tmp}/beypilot-install.XXXXXX")
  base=${BEYPILOT_RELEASE_URL:-"https://github.com/$REPO/releases/latest/download"}
  fetch "${base%/}/$SUMS_NAME" "$TMP/$SUMS_NAME"
  NAME=$(awk -v end="-$1" '{
    f = $2; sub(/^\*/, "", f); v = f; sub(/^Beypilot-/, "", v); v = substr(v, 1, length(v) - length(end))
    if (v ~ /^[0-9]+\.[0-9]+\.[0-9]+$/ && f == "Beypilot-" v end) { print f; exit }
  }' "$TMP/$SUMS_NAME")
  [ -n "$NAME" ] || fail "the latest release lists no file for this computer (Beypilot-<version>-$1) in $SUMS_NAME; nothing was installed"
  if [ -z "${BEYPILOT_RELEASE_URL:-}" ]; then
    # This very version, also if a newer one is published right now.
    version=${NAME#Beypilot-}
    base="https://github.com/$REPO/releases/download/v${version%"-$1"}"
  fi
  say "Downloading $NAME"
  fetch "${base%/}/$NAME" "$TMP/$NAME"
  verify "$TMP/$NAME" "$NAME"
}

install_macos() {
  ver=$(sw_vers -productVersion 2>/dev/null || echo 0)
  major=${ver%%.*}
  [ "$major" -ge 14 ] 2>/dev/null || fail "Beypilot needs macOS 14 or newer (this Mac has $ver)."
  command -v hdiutil >/dev/null 2>&1 || fail "hdiutil not found"

  if [ -n "${BEYPILOT_INSTALL_DIR:-}" ]; then
    DEST=$BEYPILOT_INSTALL_DIR
  elif [ -w /Applications ]; then
    DEST=/Applications
  else
    DEST="$HOME/Applications"
    say "/Applications is not writable for this user, installing to $DEST"
  fi

  download_checked macos-aarch64.dmg

  MNT="$TMP/mnt"
  mkdir "$MNT"
  hdiutil attach -nobrowse -readonly -noautoopen -quiet -mountpoint "$MNT" "$TMP/$NAME" \
    || fail "could not open $NAME"
  [ -d "$MNT/Beypilot.app" ] || fail "Beypilot.app is not in $NAME"

  mkdir -p "$DEST" || fail "cannot create $DEST"
  [ -w "$DEST" ] || fail "cannot write to $DEST"
  STAGE="$DEST/.Beypilot.app.installing"
  rm -rf "$STAGE"
  ditto "$MNT/Beypilot.app" "$STAGE" || fail "could not copy Beypilot.app to $DEST"
  hdiutil detach -quiet "$MNT" >/dev/null 2>&1 || hdiutil detach -force -quiet "$MNT" >/dev/null 2>&1 || true
  MNT=""

  if [ -e "$DEST/Beypilot.app" ]; then
    rm -rf "$DEST/Beypilot.app" || fail "could not replace $DEST/Beypilot.app"
  fi
  mv "$STAGE" "$DEST/Beypilot.app" || fail "could not move Beypilot.app into $DEST"
  STAGE=""
  # Only this app, and only after its checksum matched.
  xattr -dr com.apple.quarantine "$DEST/Beypilot.app" 2>/dev/null || true
  say "Installed $DEST/Beypilot.app"

  if pgrep -x Beypilot >/dev/null 2>&1; then
    say "Beypilot is running: quit it from the menu bar and open it again to use this version."
  fi
  if [ "${BEYPILOT_NO_OPEN:-0}" != 1 ]; then
    open "$DEST/Beypilot.app" || say "Open it from $DEST."
  fi
}

install_linux() {
  arch=${BEYPILOT_ARCH:-$(uname -m)}
  case "$arch" in
    x86_64 | amd64) arch=x86_64 ;;
    aarch64 | arm64) arch=aarch64 ;;
    *) fail "the Linux builds are for x86_64 and aarch64; this machine is $arch" ;;
  esac
  DEST=${BEYPILOT_INSTALL_DIR:-"$HOME/.local/bin"}

  download_checked "linux-$arch.AppImage"

  mkdir -p "$DEST" || fail "cannot create $DEST"
  chmod 755 "$TMP/$NAME"
  mv "$TMP/$NAME" "$DEST/beypilot" || fail "could not write $DEST/beypilot"
  say "Installed $DEST/beypilot"
  case ":$PATH:" in
    *":$DEST:"*) say "Run: beypilot" ;;
    *) say "Run: $DEST/beypilot (or add $DEST to your PATH)" ;;
  esac
}

main() {
  trap cleanup EXIT
  trap 'exit 130' INT TERM
  command -v curl >/dev/null 2>&1 || fail "curl not found"
  check_repo
  os=${BEYPILOT_OS:-$(uname -s)}
  case "$os" in
    Darwin | darwin) install_macos ;;
    Linux | linux) install_linux ;;
    MINGW* | MSYS* | CYGWIN* | Windows* | windows)
      say "On Windows, download and run the installer from the release page:"
      say "  https://github.com/$REPO/releases/latest"
      say "It is Beypilot-<version>-windows-x64.exe, or -windows-arm64.exe on an ARM computer."
      say "$SUMS_NAME on the same page has its checksum."
      ;;
    *) fail "no Beypilot build for $os" ;;
  esac
}

# Everything runs from here, so a download cut short by the network runs nothing.
main "$@"
