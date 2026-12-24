#!/usr/bin/env bash
# Start the finished AppImage on systems other than the one that built it: a
# current Debian, Fedora and RHEL-compatible system, each in a container with a
# virtual display and without FUSE.
#
#   clients/linux/packaging/check-appimage.sh <file.AppImage> <version>
#
# Needs Docker on the file's own processor, and network for the containers. In
# each one the file says its version, starts its bundled brain, and runs one task
# in dry-run with the scripted Demo model on the virtual screen.
set -euo pipefail

# Tag and digest of the image for all processors.
IMAGES=(
  "docker.io/library/debian:13@sha256:db311a288aef4e4e0a3c2c1de9a948150774c7a16ac449fc117c899faff8902c"
  "registry.fedoraproject.org/fedora:45@sha256:eb6cfbd441875644bd3f8df8e43347a667753268b42e856441b271c4c2748e43"
  "quay.io/almalinuxorg/almalinux:10@sha256:498b0b31dab82c3be22ac50efb8bf865adce85576495da20de8cedc48b29eec6"
)

if [ "${1:-}" != --inside ]; then
  if [ $# -ne 2 ] || [ ! -f "$1" ]; then
    echo "usage: check-appimage.sh <file.AppImage> <version>" >&2
    exit 2
  fi
  file=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
  here=$(cd "$(dirname "$0")" && pwd)
  for image in "${IMAGES[@]}"; do
    echo "== ${image%@*}"
    docker run --rm --volume "$file:/file/Beypilot.AppImage:ro" --volume "$here:/check:ro" \
      "$image" bash /check/check-appimage.sh --inside "$2"
  done
  echo "$(basename "$file"): PASS on ${#IMAGES[@]} systems"
  exit 0
fi

# ---------------------------------------------------------------- in the container
version=$2
log=/tmp/check.log
# Seconds for one start. Each one unpacks the file first, which takes minutes when
# the machine is busy; a program that hangs is stopped all the same.
limit=300
fail() {
  echo "error: $1" >&2
  if [ -f "$log" ]; then sed 's/^/  | /' "$log" >&2; fi
  exit 1
}

# A virtual display and nothing else: what the file needs beyond that, it has to
# bring. RHEL 10 has no X server but Xwayland, which shows X11 programs on the
# compositor that RHEL ships.
if command -v apt-get >/dev/null; then
  { apt-get update && apt-get install -y --no-install-recommends xvfb; } >"$log" 2>&1 || fail "no virtual display"
else
  { dnf install -y --setopt=install_weak_deps=False xorg-x11-server-Xvfb ||
    dnf install -y --setopt=install_weak_deps=False xwayland-run mutter dbus-daemon; } >"$log" 2>&1 || fail "no virtual display"
fi
if command -v Xvfb >/dev/null; then
  Xvfb :7 -screen 0 1280x720x24 -nolisten tcp >/dev/null 2>&1 &
  export DISPLAY=:7
  for _ in $(seq 50); do [ ! -S /tmp/.X11-unix/X7 ] || break; sleep 0.2; done
  on_display=()
else
  export XDG_RUNTIME_DIR=/tmp/runtime
  mkdir -m 700 "$XDG_RUNTIME_DIR"
  on_display=(xwfb-run -c mutter --)
fi

# As SoluxHub stores it: another name, in a folder of its own.
app="$HOME/Applications/Beypilot/Beypilot.AppImage"
mkdir -p "$(dirname "$app")"
cp /file/Beypilot.AppImage "$app"
chmod 755 "$app"
before=$(sha256sum "$app")
export APPIMAGE_EXTRACT_AND_RUN=1

said=$(timeout "$limit" "$app" --version 2>"$log") || fail "--version ended with code $?"
[ "$said" = "beypilot-linux $version" ] || fail "it says '$said', expected 'beypilot-linux $version'"
echo "  version: $said"

# Without arguments it starts its brain, checks the connection and ends.
timeout "$limit" "$app" >"$log" 2>&1 </dev/null || fail "the start without arguments ended with code $?"
grep -q "connected" "$log" || fail "the start without arguments did not reach its brain"
echo "  start: connected to its brain, ended with 0"

# One task in dry-run: the client captures the display, the scripted Demo model
# answers. Nothing leaves the container and nothing is clicked.
BEYPILOT_PROVIDER=fake:demo BEYPILOT_DECIDER=local \
  timeout "$limit" ${on_display[@]+"${on_display[@]}"} "$app" --mode dry-run --yes --text hi >"$log" 2>&1 </dev/null ||
  fail "the task ended with code $?"
grep -q "ok=true" "$log" || fail "the task did not finish"
echo "  task: done in dry-run"

# It changes nothing in its own file and leaves no program behind.
[ "$(sha256sum "$app")" = "$before" ] || fail "the file has changed"
sleep 1
# The brackets keep grep from finding its own command line.
if grep -sa "[B]eypilot.AppImage\|[b]eypilot.cli\|[b]eypilot-linux" /proc/[0-9]*/cmdline >"$log"; then
  fail "a program is still running"
fi
