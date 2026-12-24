#!/bin/sh
# One step of the pre-commit hook (.pre-commit-config.yaml), seconds in all: it
# formats and lints the changed files and looks for secrets. No tests, no
# builds, no network: the tools come from .tools/ (make setup installs them),
# and a missing one stops the commit and names the command to run.
#
#   scripts/ci/hook.sh python <file>...   ruff check --fix, ruff format
#   scripts/ci/hook.sh rust               cargo fmt, the pinned toolchain
#   scripts/ci/hook.sh secrets            gitleaks on the staged changes
#   scripts/ci/hook.sh workflows          actionlint, zizmor, the workflow policy
#
# A step that changes a file fails the commit: look at the change, add it and
# commit again.
set -eu
cd "$(dirname "$0")/../.."
export BEYPILOT_TOOLS_OFFLINE=1

step=${1-}
[ "$#" -eq 0 ] || shift
case "$step" in
  python)
    scripts/ci/tools.sh python
    .tools/venv/bin/ruff check --quiet --fix --force-exclude -- "$@"
    .tools/venv/bin/ruff format --quiet --force-exclude -- "$@"
    ;;
  rust)
    # rustfmt follows `mod` lines into other files, so the whole workspace it is.
    exec make -s fmt-rust
    ;;
  secrets)
    scripts/ci/tools.sh gitleaks
    exec .tools/bin/gitleaks git --pre-commit --staged --redact --no-banner --verbose .
    ;;
  workflows)
    scripts/ci/tools.sh actionlint
    scripts/ci/tools.sh python
    .tools/bin/actionlint
    .tools/venv/bin/zizmor --offline --no-progress --quiet .github/workflows
    .tools/venv/bin/python scripts/ci/gate.py workflows
    ;;
  *)
    echo "usage: scripts/ci/hook.sh python|rust|secrets|workflows [file...]" >&2
    exit 2
    ;;
esac
