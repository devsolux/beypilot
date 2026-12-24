#!/bin/sh
# Offline check of the Makefile's checks: each target asks for its tools and runs
# its parts, and no Git command starts them. No packages, downloads or compiler.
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

# Every part named here is in the plan of the last checked target.
runs() {
  for part in "$@"; do
    printf '%s\n' "$plan" | grep -q -- "$part" || { echo "make $target does not run $part" >&2; exit 1; }
  done
}

check ci-lint python
runs '/ruff check' '/ruff format --check' 'fmt .*--check' '/mypy '
check ci-types python
check fmt python
check fmt-rust ''
check ci-secrets gitleaks
runs 'gitleaks git .*--redact'
check ci-deps 'cargo-deny python'
runs 'pip-audit' 'deny '
check ci-outdated ''
check ci-trivy ''
runs 'trivy fs .*--scanners vuln,misconfig .*--severity HIGH,CRITICAL .*--exit-code 1'
check ci-workflows 'actionlint python'
runs '/actionlint' '/zizmor' 'gate.py workflows'
for scan in leaks conflicts; do
  check "ci-$scan" ''
  runs "scripts/ci/gate.py $scan"
  if printf '%s\n' "$plan" | grep -q 'pip install'; then
    echo "ci-$scan only needs the standard library" >&2
    exit 1
  fi
done
check version-check ''
runs 'scripts/version.py check'
check tools 'actionlint cargo-deny gitleaks python'

# The full set.
check ci python
runs 'scripts/version.py check' '/ruff check' '/mypy ' 'test_protocol_spec' 'coverage run -m pytest' 'clippy' \
  'cargo test' 'build --locked --release' 'swift build' 'app/scripts/test.sh'
check security 'actionlint gitleaks python'
runs 'gitleaks git' 'trivy fs' '/zizmor' 'gate.py leaks' 'gate.py conflicts'
check audit 'cargo-deny python'
runs 'pip-audit' 'trivy fs' 'scripts/ci/outdated.py'
plan=$(make --no-print-directory -n CARGO=cargo TOOLCHAIN_BIN=/unused release-check)
target=release-check
runs 'make ci$' 'make security$' 'make audit$' 'ready.py local' 'tests/test_release_' 'tag.py begin' 'tag.py pass'
check release-tag ''
runs 'tag.py create'

# The hook installs for commits only, and pushing starts none of the full set.
check hooks 'actionlint gitleaks python'
runs 'pre-commit install --hook-type pre-commit$' 'uninstall --hook-type pre-push'
if make -n github-push 2>/dev/null | grep -Eq 'make (ci|security|audit|release-check)$|gate.py|pytest'; then
  echo "make github-push starts checks" >&2
  exit 1
fi
echo "CI tool selection passed"
