#!/bin/sh
# A weekly `make audit` on this Mac with launchd, in place of hosted scheduled
# scans (CodeQL, Scorecard, Dependabot). Mondays at 09:00, or at the next wake
# when the Mac was asleep. Output: .scratch/audit/last.log in this checkout; a
# notification when the audit finds a problem.
#
#   scripts/local/audit-schedule.sh install     (make schedule-audit)
#   scripts/local/audit-schedule.sh uninstall   (make unschedule-audit)
#   scripts/local/audit-schedule.sh status
#   scripts/local/audit-schedule.sh run         what launchd runs
set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
LABEL=com.devsolux.beypilot.audit
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG_DIR="$ROOT/.scratch/audit"
DOMAIN="gui/$(id -u)"

[ "$(uname -s)" = Darwin ] || { echo "audit-schedule.sh: macOS only (launchd)" >&2; exit 2; }

xml_escape() { printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }

case "${1-}" in
  install)
    mkdir -p "$(dirname "$PLIST")" "$LOG_DIR"
    script=$(xml_escape "$ROOT/scripts/local/audit-schedule.sh")
    log=$(xml_escape "$LOG_DIR/launchd.log")
    cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/bin/sh</string><string>$script</string><string>run</string></array>
  <key>StartCalendarInterval</key>
  <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>9</integer><key>Minute</key><integer>0</integer></dict>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
  <key>StandardOutPath</key><string>$log</string>
  <key>StandardErrorPath</key><string>$log</string>
  <key>ProcessType</key><string>Background</string>
  <key>LowPriorityIO</key><true/>
</dict>
</plist>
PLIST
    plutil -lint "$PLIST" >/dev/null
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    launchctl bootstrap "$DOMAIN" "$PLIST"
    echo "weekly make audit scheduled (Mondays 09:00): $PLIST"
    echo "log: $LOG_DIR/last.log; run it now with: launchctl kickstart $DOMAIN/$LABEL"
    ;;
  uninstall)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    echo "weekly make audit removed"
    ;;
  status)
    if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
      echo "scheduled: $PLIST"
      [ -f "$LOG_DIR/last.log" ] && tail -n 3 "$LOG_DIR/last.log"
    else
      echo "not scheduled (make schedule-audit)"
    fi
    ;;
  run)
    mkdir -p "$LOG_DIR"
    cd "$ROOT"
    if make audit > "$LOG_DIR/last.log" 2>&1; then
      echo "$(date '+%Y-%m-%d %H:%M') make audit: PASS"
    else
      echo "$(date '+%Y-%m-%d %H:%M') make audit: FAILED (see $LOG_DIR/last.log)"
      /usr/bin/osascript -e 'display notification "make audit found a problem: see .scratch/audit/last.log" with title "Beypilot weekly audit"' || true
      exit 1
    fi
    ;;
  *)
    echo "usage: audit-schedule.sh install|uninstall|status|run" >&2
    exit 2
    ;;
esac
