#!/bin/sh
# Offline check of the gate's Make graph. No packages, downloads or compiler.
set -eu
cd "$(dirname "$0")/../.."

check() {
  target=$1
  expected=$2
  plan=$(make --no-print-directory -n CARGO=cargo TOOLCHAIN_BIN=/unused "$target")
  tools=$(printf '%s\n' "$plan" | awk '$1 == "scripts/ci/tools.sh" { print (NF == 1 ? "all" : $2) }' | LC_ALL=C sort | paste -sd ' ' -)
  if [ "$tools" != "$expected" ]; then
    echo "$target requested [$tools], expected [$expected]" >&2
    exit 1
  fi
}

check ci-lint python
printf '%s\n' "$plan" | grep -q '/ruff check'
printf '%s\n' "$plan" | grep -q '/mypy '
check ci-types python
check fmt python
check ci-secrets gitleaks
check ci-deps 'cargo-deny python'
check ci-workflows 'actionlint python'
stdlib_scans='leaks conflicts'
for scan in $stdlib_scans; do
  check "ci-$scan" ''
  printf '%s\n' "$plan" | grep -q "scripts/ci/gate.py $scan"
  if printf '%s\n' "$plan" | grep -q 'pip install'; then
    echo "ci-$scan only needs the standard library" >&2
    exit 1
  fi
done
check tools 'actionlint cargo-deny gitleaks python'
check security 'actionlint gitleaks python'
printf '%s\n' "$plan" | grep -q 'trivy fs'
check audit 'cargo-deny python'
printf '%s\n' "$plan" | grep -q 'trivy fs'
check hook-secrets gitleaks
check version-check ''
printf '%s\n' "$plan" | grep -q 'scripts/version.py check'
check ci 'actionlint cargo-deny gitleaks python'
for part in 'scripts/version.py check' '/ruff check' 'pytest' 'cargo' 'trivy fs' 'pip-audit' 'gitleaks'; do
  printf '%s\n' "$plan" | grep -q -- "$part" || { echo "make ci does not run $part" >&2; exit 1; }
done
echo "CI tool selection passed"
