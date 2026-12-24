#!/bin/sh
# Have Apple notarize one file. Ends with 0 only when Apple accepted it;
# otherwise it prints Apple's own log. notarytool ends with 0 for a refused
# file too, so the answer is read, not the exit code.
#
#   scripts/release/notarize.sh <file> <notarytool login options...>
set -eu
file=$1
shift
answer=$(mktemp)
trap 'rm -f "$answer"' EXIT
if ! xcrun notarytool submit "$file" "$@" --wait --timeout 30m --output-format json >"$answer"; then
  cat "$answer" >&2
fi
status=$(plutil -extract status raw -o - "$answer" 2>/dev/null || echo "no answer")
if [ "$status" != Accepted ]; then
  id=$(plutil -extract id raw -o - "$answer" 2>/dev/null || echo "")
  echo "error: Apple did not notarize $(basename "$file"): $status" >&2
  if [ -n "$id" ]; then xcrun notarytool log "$id" "$@" >&2 || echo "error: Apple's log could not be read" >&2; fi
  exit 1
fi
echo "    Apple notarized $(basename "$file")"
