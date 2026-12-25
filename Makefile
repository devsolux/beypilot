# Beypilot: one-word entry points. Everything stays inside this folder (.venv, app/build).
# Tests and scans run here, locally, once before a release (make release-check).
# GitHub Actions only builds releases (.github/workflows/release.yml).
PY := .venv/bin/python
CLI := $(PY) -m beypilot.cli

.PHONY: install app app-debug app-adhoc forget-signing brain-only open brain doctor demo dmg dmg-check test test-python test-swift clean help

help:
	@echo "make setup       a new clone: .venv, the pinned tools and the pre-commit hook"
	@echo "make install     fresh install: make clean, then make app from nothing (needs the network)"
	@echo "make app         Python brain + Beypilot.app in one go (scripts/install.sh), signed with a"
	@echo "                 stable identity so rebuilds keep macOS permissions (the build says which)"
	@echo "make app-debug   same, with a faster debug build of the app"
	@echo "make app-adhoc   same as make app, ad-hoc signed (permissions drop on each rebuild)"
	@echo "make forget-signing  delete the local signing identity make app created (its own keychain)"
	@echo "make open        open app/build/Beypilot.app"
	@echo "make doctor      check permissions, keys and models, with fixes in plain words"
	@echo "make demo        safe dry run in the terminal with the scripted demo model (no key)"
	@echo "make brain       run the brain on ws://127.0.0.1:8765 (the app starts one by itself)"
	@echo "make dmg         dist/: the DMG with the brain inside, and the package for SoluxHub (scripts/build_dmg.sh)"
	@echo "make dmg-check   mount it and prove the app runs its bundled brain (scripts/check_dmg.sh)"
	@echo "make bench-speed end of speech to feedback, first action and written answer, offline (scripts/bench_speed.py)"
	@echo "make bench-report  BENCHMARKS.md from the raw runs in benchmarks/ (scripts/bench_report.py)"
	@echo "make bench-everyday  ten everyday spoken requests, first try, stub model and simulated Mac, offline"
	@echo "make test        Python tests and Swift tests"
	@echo "make test-all    brain, macOS, Windows and Linux clients, protocol (clients/MONOREPO.md)"
	@echo "make check-windows  type-check the real Windows backends from any OS (rustup target add x86_64-pc-windows-msvc)"
	@echo "make check-linux type-check the Linux client for x86_64 Linux from any OS (rustup target)"
	@echo ""
	@echo "While working: make fmt, and the tests of the part you changed. The pre-commit hook does the rest."
	@echo "make fmt         format Python (ruff) and Rust (cargo fmt), and apply safe lint fixes"
	@echo "make hooks       install the pre-commit hook (part of make setup); there is no pre-push hook"
	@echo ""
	@echo "Full checks, once before a release (CONTRIBUTING.md, Checks and releases):"
	@echo "make release-check  ci, security and audit, then version, changelog and the release scripts' tests"
	@echo "make release-tag    tag this commit as v<version>; refuses without a passed release-check"
	@echo "make ci          format, lint, types, every test and a build"
	@echo "make security    secrets (gitleaks), trivy, workflows (actionlint, zizmor, policy), leaks, conflicts"
	@echo "make audit       known vulnerabilities (pip-audit, cargo-deny, trivy) and what is outdated"
	@echo "make act-release try a changed Release workflow: its Linux jobs in Docker (act, linux/amd64)"
	@echo ""
	@echo "make icons       write every icon (app, menu bar, Linux, Windows, website) from packaging/icons/"
	@echo ""
	@echo "Version (one source: [project] version in pyproject.toml):"
	@echo "make version     print it"
	@echo "make set-version V=X.Y.Z  write it to pyproject.toml and every copy (scripts/version.py)"
	@echo ""
	@echo "make clean       remove .venv, build output, caches, .tools and .scratch (keeps runs/ and .env)"

# A fresh install: nothing left from an earlier build, then the same build as
# make app. One after the other, also with make -j. The check comes first, so
# a computer that cannot build the app loses nothing.
install:
	@[ "$$(uname -s)" = Darwin ] || { echo "make install builds the Mac app and needs macOS. For the Windows and Linux clients: make build-clients"; exit 1; }
	@$(MAKE) clean
	@$(MAKE) app

app:
	BEYPILOT_SIGNING=stable scripts/install.sh

app-debug:
	BEYPILOT_SIGNING=stable scripts/install.sh --debug

app-adhoc:
	BEYPILOT_SIGNING=adhoc scripts/install.sh

# Removes only what app/scripts/local-identity.sh made. macOS then asks for
# the permissions again after the next build.
forget-signing:
	-security delete-keychain "$(HOME)/Library/Keychains/beypilot-signing.keychain-db"
	rm -f "$(HOME)/Library/Application Support/Beypilot/signing-keychain.pass"
	@echo "Removed the local signing identity. The next make app creates a new one, or use make app-adhoc."

brain-only:
	scripts/install.sh --brain

open:
	open app/build/Beypilot.app

$(PY):
	scripts/install.sh --brain

brain: $(PY)
	$(CLI) serve

doctor: $(PY)
	$(CLI) doctor

demo: $(PY)
	$(CLI) run --provider fake:demo --decider local --text "show me a dry run"

dmg:
	scripts/build_dmg.sh

dmg-check:
	scripts/check_dmg.sh

test: test-python test-swift

test-python: $(PY)
	$(PY) -m pip install --quiet --disable-pip-version-check -e '.[dev]' 2>/dev/null || uv pip install --quiet --python $(PY) -e '.[dev]'
	$(PY) -m pytest -p no:cacheprovider

test-swift:
	app/scripts/test.sh

# Everything a build, a test run or a tool leaves in this folder; the target
# that needs it makes it again (.tools is downloaded again). Never add what
# cannot be made again: runs/ (your session logs), .env files and personal
# settings. That is why this is a list and not git clean -X.
CLEAN_BUILD := .venv build dist app/build app/.build app/.swiftpm clients/target clients/windows/packaging/out
CLEAN_WORK := .tools .scratch .coverage .coverage.* htmlcov
CLEAN_NAMES := -name __pycache__ -o -name '*.pyc' -o -name '*.egg-info' -o -name .pytest_cache \
	-o -name .mypy_cache -o -name .ruff_cache -o -name .DS_Store

clean:
	rm -rf $(CLEAN_BUILD) $(CLEAN_WORK)
	find . \( -path ./.git -o -path ./runs \) -prune -o \( $(CLEAN_NAMES) \) -prune -exec rm -rf {} +

# ---------------------------------------------------------------- monorepo parts (clients/MONOREPO.md)
# These targets never write the installed app's brain path: `make venv` builds
# .venv for tests only.
CLIENTS := clients/Cargo.toml

.PHONY: venv test-all test-brain test-protocol test-gate-parity test-lines-parity test-clients test-windows check-windows test-linux test-macos build-clients check-linux e2e-linux appimage-linux

# The Windows backends type-check from any OS: `rustup target add
# x86_64-pc-windows-msvc` for the pinned toolchain first (no linker needed).
RUST_TOOLCHAIN := 1.101.0
WINDOWS_TARGET := x86_64-pc-windows-msvc

# The Linux client's real backends compile only for Linux. check-linux
# type-checks them for x86_64 Linux from macOS or Windows with the pinned
# toolchain from rustup (no linker, no C libraries). The pipewire feature
# needs libpipewire, so it is built on Linux only (e2e-linux, appimage-linux).
RUSTUP ?= $(shell command -v rustup 2>/dev/null || echo /opt/homebrew/opt/rustup/bin/rustup)
LINUX_TARGET := x86_64-unknown-linux-gnu

# The dev venv runs the Python the DMG and the AppImage ship (scripts/dmg_brain.py),
# whose Unicode tables the gate and line parity fixtures were recorded with.
DEV_PYTHON ?= 3.13

venv:
	@if [ ! -x $(PY) ]; then if command -v uv >/dev/null 2>&1; then uv venv --quiet --python $(DEV_PYTHON) .venv; \
		elif command -v python$(DEV_PYTHON) >/dev/null 2>&1; then python$(DEV_PYTHON) -m venv .venv; else python3 -m venv .venv; fi; fi
	@if command -v uv >/dev/null 2>&1; then uv pip install --quiet --python $(PY) -e '.[dev]'; else $(PY) -m pip install --quiet --disable-pip-version-check -e '.[dev]'; fi

test-all: test-brain test-macos test-clients

test-brain: venv
	$(PY) -m pytest -p no:cacheprovider

test-protocol: venv
	$(PY) -m pytest -p no:cacheprovider tests/test_protocol_spec.py
	app/scripts/test.sh --filter ProtocolSpecTests
	$(CARGO) test --locked --manifest-path $(CLIENTS) -p beypilot-client-core --test spec
	$(CARGO) test --locked --manifest-path $(CLIENTS) -p beypilot-protocol --test spec

# The Rust brain's safety gate against the Python gate's verdicts
# (the Rust brain plan, phase 1): the fixture still matches the Python gate,
# and the Rust gate gives the same verdict on every case.
# Changing the Python gate: regenerate the fixture, run this, and add each
# case it prints where Python is now stricter to
# clients/brain/gate/tests/pending_rust.json with your PR number. Safety
# fixes land in Python first; the entries go when Rust is ported.
test-gate-parity: venv
	$(PY) -m pytest -p no:cacheprovider tests/test_gate_parity_fixture.py
	$(CARGO) test --locked --manifest-path $(CLIENTS) -p beypilot-gate
	$(CARGO) test --locked --release --manifest-path $(CLIENTS) -p beypilot-gate --test backtracking

# The Rust brain's line parser against the Python parser, the same way.
test-lines-parity: venv
	$(PY) -m pytest -p no:cacheprovider tests/test_lines_parity_fixture.py
	$(CARGO) test --locked --manifest-path $(CLIENTS) -p beypilot-pycompat -p beypilot-lines

test-clients: venv
	BEYPILOT_PYTHON=$(abspath $(PY)) $(CARGO) test --locked --manifest-path $(CLIENTS)

test-windows:
	$(CARGO) test --locked --manifest-path $(CLIENTS) -p beypilot-windows

# The toolchain's own cargo and rustc, so a Homebrew Rust earlier on PATH is not used.
check-windows:
	RUSTFLAGS="-D warnings" RUSTC="$$(rustup which --toolchain $(RUST_TOOLCHAIN) rustc)" \
		"$$(rustup which --toolchain $(RUST_TOOLCHAIN) cargo)" check --locked --manifest-path $(CLIENTS) \
		--workspace --all-targets --target $(WINDOWS_TARGET)

test-linux:
	$(CARGO) test --locked --manifest-path $(CLIENTS) -p beypilot-linux

check-linux:
	$(RUSTUP) toolchain install $(RUST_TOOLCHAIN) --profile minimal --target $(LINUX_TARGET) --no-self-update
	RUSTC="$$($(RUSTUP) which rustc --toolchain $(RUST_TOOLCHAIN))" CARGO_TARGET_DIR=clients/target/linux-check \
		"$$($(RUSTUP) which cargo --toolchain $(RUST_TOOLCHAIN))" check --locked --manifest-path $(CLIENTS) \
		-p beypilot-linux -p beypilot-client-core --target $(LINUX_TARGET) --tests

# Linux only: Xvfb, at-spi2-core and the GTK fixture (clients/linux/scripts/e2e.sh).
e2e-linux: venv
	BEYPILOT_PYTHON=$(abspath $(PY)) clients/linux/scripts/e2e.sh

# Linux x86_64 and aarch64, for the machine it runs on: .scratch/appimage/. Never publishes.
appimage-linux:
	clients/linux/packaging/build-appimage.sh

test-macos:
	app/scripts/test.sh

build-clients:
	$(CARGO) build --locked --release --manifest-path $(CLIENTS)

# ---------------------------------------------------------------- checks (CONTRIBUTING.md: Checks and releases)
# Nothing here runs for a commit or a push. The pre-commit hook
# (.pre-commit-config.yaml) takes seconds; the full set runs once, before a tag:
#   make release-check   ci, security, audit, then what a release needs besides
#   make ci              format, lint, types, every test, a build
#   make security        secrets, trivy, workflows, leak scan, conflict markers
#   make audit           known vulnerabilities; outdated versions are only reported
# Each stops at the first problem. Tools are pinned and checksum-verified into
# .tools/ by scripts/ci/tools.sh (trivy, pre-commit, gh and act come from
# Homebrew); Rust comes from rustup's pinned toolchain, never a Homebrew cargo.
TOOLS_BIN := .tools/bin
TPY := .tools/venv/bin
# The pinned toolchain's own folder first on PATH, so cargo, rustc, clippy and
# rustfmt all come from it (a Homebrew Rust on PATH has no Windows std).
TOOLCHAIN_BIN = $(dir $(shell rustup which --toolchain $(RUST_TOOLCHAIN) cargo))
CARGO = PATH="$(TOOLCHAIN_BIN):$$PATH" cargo
# Line coverage of the brain on macOS was 81.11% on 15 Dec 2026; the floor
# sits one point under it. Raise it when coverage goes up, never lower it.
# Linux and Windows skip the macOS-only modules, so they report coverage
# without a floor.
COV_FLOOR := 80.11
ifeq ($(shell uname -s),Darwin)
COV_FAIL_UNDER := $(COV_FLOOR)
else
COV_FAIL_UNDER := 0
endif
# Own temp folder: the shared system one is cleaned up by other pytest runs on
# the same machine, which fails tests at setup.
PYTEST_ARGS := -p no:cacheprovider --basetemp .scratch/pytest-tmp
# mypy's findings from before it became a check. The number may only go down:
# lower it with each fix (make ci-types says when). Next review: 2027-03-24.
MYPY_MAX := 140
# These scans only use the standard library. Prefer an existing project
# interpreter, else any Python 3.13+ on the PATH.
GATE_PY = $(firstword $(wildcard $(PY)) $(wildcard $(TPY)/python) python3)
LEAK_SCAN = $(GATE_PY) scripts/ci/gate.py leaks
VERSION_PY = $(GATE_PY) scripts/version.py

.PHONY: setup ci security audit release-check tools fmt fmt-rust git-repo hooks
.PHONY: ci-lint ci-style ci-types ci-schema ci-python ci-rust ci-swift ci-swift-lint ci-build
.PHONY: ci-secrets ci-deps ci-outdated ci-workflows ci-leaks ci-conflicts ci-trivy
.PHONY: version version-check set-version release-ready release-tests release-tag
.PHONY: act-list act-release schedule-audit unschedule-audit icons

# A new clone: the dev venv, the pinned tools and the pre-commit hook.
setup: venv tools hooks

ci: version-check ci-lint ci-schema ci-python ci-rust ci-swift ci-build
	@echo "make ci: PASS"

security: ci-secrets ci-trivy ci-workflows ci-leaks ci-conflicts
	@echo "make security: PASS"

audit: ci-deps ci-trivy ci-outdated
	@echo "make audit: PASS"

# The full set, once, on the commit that becomes the release. The result is
# kept inside .git (scripts/release/tag.py), and make release-tag asks for it.
# One step per line: make -n runs lines with $(MAKE), and must not record a pass.
release-check: git-repo
	@[ "$$(uname -s)" = Darwin ] || { echo "make release-check needs macOS: it tests the Mac app"; exit 1; }
	@$(GATE_PY) scripts/release/tag.py begin
	@$(MAKE) ci
	@$(MAKE) security
	@$(MAKE) audit
	@$(MAKE) release-ready
	@$(MAKE) release-tests
	@$(GATE_PY) scripts/release/tag.py pass

CI_TOOLS := tools-python tools-gitleaks tools-actionlint tools-cargo-deny
.PHONY: $(CI_TOOLS)
tools: $(CI_TOOLS)

$(CI_TOOLS):
	@scripts/ci/tools.sh $(@:tools-%=%)

fmt: tools-python fmt-rust
	$(TPY)/ruff check --fix .
	$(TPY)/ruff format .

fmt-rust:
	$(CARGO) fmt --manifest-path $(CLIENTS) --all

# The secret scan, the leak and conflict scans (git ls-files) and the hooks need a repository.
git-repo:
	@git rev-parse --git-dir >/dev/null 2>&1 || { echo "not a git repository: run git init first"; exit 1; }

# ---------------------------------------------------------------- icons
# packaging/icons/beypilot-{light,dark}.png are the only drawn icons; every
# other one is written from them (scripts/make_icons.py, macOS for the .icns).
# tests/test_icons.py fails when a written icon no longer matches the masters.
icons: venv
	$(PY) scripts/make_icons.py

# ---------------------------------------------------------------- version (one source: pyproject.toml)
version:
	@$(VERSION_PY) show

# Every literal copy (the package, Cargo, the Mac app) matches pyproject.toml.
version-check:
	@$(VERSION_PY) check

# make set-version V=1.1.0: writes pyproject.toml and every copy. Then the
# changelog, the commit, make release-check and make release-tag.
set-version:
	@[ -n "$(V)" ] || { echo "usage: make set-version V=X.Y.Z"; exit 2; }
	@$(VERSION_PY) set "$(V)"

# What a release needs besides ci, security and audit: a version higher than
# every tag, its section in CHANGELOG.md (## [<version>] - YYYY-MM-DD), and a
# commit on main whose message does not switch GitHub Actions off.
release-ready: git-repo
	@$(GATE_PY) scripts/release/ready.py local

release-tests: venv
	@mkdir -p .scratch
	$(PY) -m pytest $(PYTEST_ARGS) tests/test_release_*.py tests/test_version.py

# Tags this commit as v<version>, if make release-check passed for exactly this
# commit and nothing is uncommitted. Pushing the tag starts the Release workflow.
release-tag: git-repo version-check
	@$(GATE_PY) scripts/release/tag.py create

# ---------------------------------------------------------------- lint, tests
# Lint: ruff (rules in pyproject.toml), ruff format, cargo fmt, mypy.
ci-lint: ci-style ci-types

ci-style: tools-python
	$(TPY)/ruff check .
	$(TPY)/ruff format --check .
	$(CARGO) fmt --manifest-path $(CLIENTS) --all --check

ci-types: tools-python venv
	@mkdir -p .scratch/ci
	@code=0; $(TPY)/mypy --platform darwin --python-executable $(PY) >.scratch/ci/mypy.txt 2>&1 || code=$$?; \
		if [ $$code -gt 1 ]; then cat .scratch/ci/mypy.txt; exit $$code; fi; \
		n=$$(sed -n 's/^Found \([0-9][0-9]*\) error.*/\1/p' .scratch/ci/mypy.txt); n=$${n:-0}; \
		if [ $$n -gt $(MYPY_MAX) ]; then cat .scratch/ci/mypy.txt; \
			echo "mypy: $$n errors, at most $(MYPY_MAX) are accepted: fix the new ones"; exit 1; fi; \
		echo "mypy: $$n errors, $(MYPY_MAX) accepted (all in .scratch/ci/mypy.txt)"; \
		if [ $$n -lt $(MYPY_MAX) ]; then echo "mypy: set MYPY_MAX to $$n in the Makefile"; fi

# The protocol schema is valid JSON Schema and every example in it validates,
# and the brain's frames match it (tests/test_protocol_spec.py).
ci-schema: venv
	@mkdir -p .scratch  # --basetemp's parent: a fresh checkout has no .scratch yet
	$(PY) -m pytest -p no:cacheprovider --basetemp .scratch/pytest-schema tests/test_protocol_spec.py

ci-python: venv
	@mkdir -p .scratch/coverage  # also --basetemp's parent (.scratch)
	$(PY) -m coverage run -m pytest $(PYTEST_ARGS)
	@echo "line coverage (%), floor $(COV_FAIL_UNDER):"
	$(PY) -m coverage report --format=total --fail-under=$(COV_FAIL_UNDER)

# Clippy with warnings as errors (also for the Windows backends from macOS and
# Linux), then every client test, end to end against the real brain.
ci-rust: venv
	$(CARGO) clippy --locked --manifest-path $(CLIENTS) --workspace --all-targets -- -D warnings
	@if ! rustup target list --toolchain $(RUST_TOOLCHAIN) --installed | grep -qx $(WINDOWS_TARGET); then \
		echo "missing: rustup target add $(WINDOWS_TARGET) --toolchain $(RUST_TOOLCHAIN)"; exit 1; fi
	$(CARGO) clippy --locked --manifest-path $(CLIENTS) --workspace --all-targets --target $(WINDOWS_TARGET) -- -D warnings
	BEYPILOT_PYTHON=$(abspath $(PY)) $(CARGO) test --locked --manifest-path $(CLIENTS)
	# The deny patterns' timing guard (debug builds skip it).
	$(CARGO) test --locked --release --manifest-path $(CLIENTS) -p beypilot-gate --test backtracking

# A bare @State attribute fails to build with the macOS 27 SDK under Command
# Line Tools (it is a macro there whose plugin ships only with Xcode, #386).
# Views use @ViewState (app/Sources/*/ViewState.swift) instead. Catches
# @State, @SwiftUI.State and @State<...>; comment lines are skipped.
ci-swift-lint:
	@if grep -rnE '@(SwiftUI\.)?State([^A-Za-z0-9_]|$$)' app/Sources app/Tests | grep -vE '^[^:]+:[0-9]+:[[:space:]]*//'; then \
		echo "bare @State found: use @ViewState instead (#386)"; exit 1; fi

ci-swift: ci-swift-lint
	@if [ "$$(uname -s)" = Darwin ]; then \
		app/scripts/test.sh; \
	else echo "swift: macOS only, skipped on $$(uname -s)"; fi

# A release build of every client this computer can build.
ci-build:
	$(CARGO) build --locked --release --manifest-path $(CLIENTS)
	@if [ "$$(uname -s)" = Darwin ]; then swift build --package-path app -c release; \
	else echo "swift: macOS only, skipped on $$(uname -s)"; fi

# ---------------------------------------------------------------- security
# Secrets anywhere in the git history (.gitleaksignore would list a reviewed
# false positive with its reason and the date of its next review; a real secret
# is never accepted). A repository with no commit yet has no history: its staged
# files are scanned instead.
ci-secrets: git-repo tools-gitleaks
	@if git rev-parse -q --verify HEAD >/dev/null; then \
		$(TOOLS_BIN)/gitleaks git --no-banner --redact --verbose --exit-code 1 .; \
	else echo "no commit yet: scanning the staged files"; \
		$(TOOLS_BIN)/gitleaks git --staged --no-banner --redact --verbose --exit-code 1 .; fi

# Known vulnerabilities: every exact Python pin (pyproject.toml, all platforms
# and extras), the bundled brain's hashed locks (Mac, Windows, Linux), the CI
# tools' lock; then RustSec advisories, licenses and sources (crates.io only)
# with cargo-deny.
#
# Each ignore names one advisory and why; any other advisory fails the gate.
# CVE-2026-137940 (Pillow 13.0.0, no fixed release yet): dividing by -1 in
# PIL.ImageMath can crash the process. Beypilot never uses ImageMath, and
# tests/test_ci_gate.py fails if that changes. Delete the line with the first
# Pillow release that fixes it. Next review: 2027-03-24.
PIP_AUDIT_IGNORE := --ignore-vuln CVE-2026-137940
PIP_AUDIT = $(TPY)/pip-audit --strict --progress-spinner off --disable-pip $(PIP_AUDIT_IGNORE)
ci-deps: tools-python tools-cargo-deny
	$(TPY)/python scripts/ci/gate.py pins --out .scratch/ci/pins.txt
	$(PIP_AUDIT) --no-deps -r .scratch/ci/pins.txt
	@for lock in scripts/brain-lock.txt scripts/brain-lock-windows.txt scripts/brain-lock-linux.txt; do \
		echo "pip-audit $$lock"; \
		$(PIP_AUDIT) --require-hashes -r $$lock || exit 1; done
	$(PIP_AUDIT) --require-hashes -r scripts/ci/requirements-tools.txt
	PATH="$(TOOLCHAIN_BIN):$$PATH" $(TOOLS_BIN)/cargo-deny --manifest-path $(CLIENTS) --locked check

# What has a newer release: Python, Rust crates, actions, tools. Only reported;
# it fails when a source cannot be read (scripts/ci/outdated.py).
ci-outdated:
	@PATH="$(TOOLCHAIN_BIN):$$PATH" $(GATE_PY) scripts/ci/outdated.py

# Vulnerabilities in the lock files and misconfigurations. trivy.yaml names the
# folders it leaves out; .trivyignore would list an accepted finding with its
# reason and the date of its next review.
ci-trivy:
	@command -v trivy >/dev/null 2>&1 || { echo "trivy is not installed: brew install trivy"; exit 1; }
	trivy fs --config trivy.yaml --scanners vuln,misconfig --severity HIGH,CRITICAL --exit-code 1 --no-progress .

# Workflows: actionlint, zizmor, and our policy (scripts/ci/gate.py workflows:
# release-only triggers, pinned actions, fixed runners, least permissions, a
# timeout on every job, no expressions inside scripts).
ci-workflows: tools-python tools-actionlint
	@sh scripts/ci/test_tools.sh
	$(TOOLS_BIN)/actionlint .github/workflows/*.yml
	$(TPY)/zizmor --no-progress .github/workflows
	$(TPY)/python scripts/ci/gate.py workflows

ci-leaks: git-repo
	$(LEAK_SCAN)

# Merge conflict markers in any tracked text file, docs/ included (stdlib only).
ci-conflicts: git-repo
	$(GATE_PY) scripts/ci/gate.py conflicts

# ---------------------------------------------------------------- hooks, act, schedule
# The pre-commit hook (.pre-commit-config.yaml): format and lint of the changed
# files, secrets, workflows; seconds, no network. There is no pre-push hook, and
# one that an earlier version installed is removed (pre-commit removes only its
# own, never one of Git LFS).
hooks: git-repo tools-python tools-gitleaks tools-actionlint
	@command -v pre-commit >/dev/null 2>&1 || { echo "pre-commit is not installed: brew install pre-commit"; exit 1; }
	pre-commit install --hook-type pre-commit
	@pre-commit uninstall --hook-type pre-push

# Try a changed Release workflow: its Linux jobs in Docker with act, as GitHub
# would run them on a manual run, without secrets. act has no macOS, no Windows
# and no OIDC login, so the other builds, sign and publish cannot run in it.
# Containers on a Mac cannot reach act's artifact storage, so it gets a copy of
# the workflow without the uploads.
ACT_FLAGS ?= --container-architecture linux/amd64 -P ubuntu-24.04=catthehacker/ubuntu:act-24.04
ACT_WORKFLOW := .scratch/act/release.yml
ACT_RELEASE = act workflow_dispatch -W $(ACT_WORKFLOW) $(ACT_FLAGS)

act-list:
	act --list -W .github/workflows/release.yml $(ACT_FLAGS)

act-release:
	@command -v act >/dev/null 2>&1 || { echo "act is not installed: brew install act"; exit 1; }
	@docker info >/dev/null 2>&1 || { echo "Docker is not running: start it first"; exit 1; }
	@mkdir -p $(dir $(ACT_WORKFLOW))
	awk '/^      - /{skip = /upload-artifact@/} /^ ? ? ? ? ?[^ ]/{skip = 0} !skip' .github/workflows/release.yml > $(ACT_WORKFLOW)
	$(ACT_RELEASE) -j prepare
	$(ACT_RELEASE) -j build-linux --matrix arch:x86_64

# Only on request: a weekly make audit on this Mac (launchd, Mondays 09:00).
# Log: .scratch/audit/last.log; a notification when it fails.
schedule-audit:
	scripts/local/audit-schedule.sh install

unschedule-audit:
	scripts/local/audit-schedule.sh uninstall

# End of speech to feedback, first action and first written answer, offline:
# fake model, fixture audio, a simulated FixtureApp, fixed seed.
# ARGS="--runs 5 --scenario search" for a quick look, ARGS="--replay" for the endpoint only.
.PHONY: bench-speed
bench-speed: venv
	$(PY) scripts/bench_speed.py $(ARGS)

# BENCHMARKS.md, rendered from the raw runs in benchmarks/ (never edit it by hand).
.PHONY: bench-report
bench-report: venv
	$(PY) scripts/bench_report.py

# Ten everyday spoken requests, first try, with a stub model and a simulated
# Mac, offline (tests/bench/everyday_requests/README.md). Prints each case and
# the score; fails when a result differs from the recorded one.
.PHONY: bench-everyday
bench-everyday: venv
	$(PY) -m pytest -p no:cacheprovider -s tests/bench/everyday_requests


# -----------------------------------------------------------------------------
# GitHub — CLI auth, local repo init, gh repo create, push (override as needed)
# -----------------------------------------------------------------------------

GITHUB_ORG  ?= devsolux
GITHUB_REPO ?= beypilot
GITHUB_FULL ?= $(GITHUB_ORG)/$(GITHUB_REPO)
# Fallback if you add origin by hand instead of gh repo create:
GIT_REMOTE_SSH ?= git@github.com:$(GITHUB_FULL).git

.PHONY: git-check github-check github-auth git-init git-main github-initial-commit \
	github-repo-create github-remote-ssh github-verify github-pull github-push github-bootstrap

git-check:
	@command -v git >/dev/null 2>&1 || { echo "error: git is required"; exit 1; }

github-check: git-check
	@command -v gh >/dev/null 2>&1 || { echo "error: GitHub CLI (gh) is required — https://cli.github.com"; exit 1; }

# Interactive: authenticate gh with GitHub (run once per machine)
github-auth: github-check
	gh auth login

git-init:
	@if test -d .git; then \
		echo "Git repository already initialized (.git exists)."; \
	else \
		git init -b main; \
		echo "Initialized empty Git repository (branch: main)."; \
	fi

# Ensure current branch is named main (no-op if already main)
git-main:
	@git rev-parse --git-dir >/dev/null 2>&1 || { echo "error: not a git repository (run: make git-init)"; exit 1; }
	@BRANCH=$$(git symbolic-ref --short HEAD 2>/dev/null || true); \
	if [ -z "$$BRANCH" ]; then \
		git symbolic-ref HEAD refs/heads/main && echo "Default branch set to main (no commits yet)."; \
	elif [ "$$BRANCH" != "main" ]; then \
		git branch -M main && echo "Renamed branch to main."; \
	else \
		echo "Already on branch main."; \
	fi

# First commit only when there is no history yet
github-initial-commit:
	@git rev-parse --git-dir >/dev/null 2>&1 || { echo "error: not a git repository (run: make git-init)"; exit 1; }
	@if git rev-parse HEAD >/dev/null 2>&1; then \
		echo "Repository already has commits; skipping initial commit."; \
	else \
		git add -A && \
		if git diff --cached --quiet; then \
			echo "Nothing staged to commit; add files or adjust .gitignore, then commit manually."; \
			exit 1; \
		fi && \
		git commit -m "Initial commit" && \
		echo "Created initial commit."; \
	fi

# Create public repo on GitHub and set origin (skips if origin already exists)
github-repo-create: github-check
	@if git remote get-url origin >/dev/null 2>&1; then \
		echo "Remote origin already exists:"; \
		git remote -v; \
		echo "Skipping gh repo create. Run: make github-push"; \
	else \
		gh repo create $(GITHUB_FULL) --public --source=. --remote=origin --push; \
	fi

# Optional: add SSH remote by hand (only if origin is missing)
github-remote-ssh: github-check
	@if git remote get-url origin >/dev/null 2>&1; then \
		echo "Remote origin already set:"; git remote -v; exit 1; \
	fi
	git remote add origin "$(GIT_REMOTE_SSH)"
	@echo "Added origin $(GIT_REMOTE_SSH) — run: git push -u origin main"

github-verify:
	@echo "=== git remote -v ==="
	@git remote -v
	@echo ""
	@echo "=== git branch ==="
	@git branch -a

# Fetch origin/main and update the local main branch only when GitHub has a newer commit.
# - Same commit: no-op.
# - Local commits ahead of origin/main: no-op; use github-push when ready.
# - Remote commits ahead of local main: fast-forward only.
# - Diverged history or a dirty worktree during an update: stop without changing files.
github-pull: git-check
	@git rev-parse --git-dir >/dev/null 2>&1 || { echo "error: not a git repository"; exit 1; }
	@git remote get-url origin >/dev/null 2>&1 || { echo "error: no origin remote (run: make github-repo-create or github-remote-ssh)"; exit 1; }
	@BRANCH=$$(git symbolic-ref --quiet --short HEAD 2>/dev/null || true); \
	if [ "$$BRANCH" != "main" ]; then \
		echo "error: github-pull expects branch main (current: $${BRANCH:-detached})"; \
		exit 1; \
	fi
	@# Guard against a stale lock left by an interrupted git operation.
	@if test -f .git/index.lock; then \
		echo "warning: found .git/index.lock; removing stale lock"; \
		rm -f .git/index.lock; \
	fi
	@git fetch origin main
	@REMOTE=$$(git rev-parse --verify refs/remotes/origin/main 2>/dev/null || true); \
	LOCAL=$$(git rev-parse --verify HEAD 2>/dev/null || true); \
	if [ -z "$$REMOTE" ]; then \
		echo "No commit found on origin/main; nothing to pull."; \
	elif [ -z "$$LOCAL" ]; then \
		if [ -n "$$(git status --porcelain)" ]; then \
			echo "error: local repository has no commit and the worktree is not clean; refusing to overwrite files"; \
			exit 1; \
		fi; \
		git checkout -B main origin/main && \
		echo "Updated main to remote commit $$REMOTE."; \
	elif [ "$$LOCAL" = "$$REMOTE" ]; then \
		echo "Already up to date ($$LOCAL); no committed change on GitHub."; \
	elif git merge-base --is-ancestor "$$REMOTE" "$$LOCAL"; then \
		echo "Local main contains origin/main and has committed changes; nothing to pull."; \
	elif git merge-base --is-ancestor "$$LOCAL" "$$REMOTE"; then \
		if [ -n "$$(git status --porcelain)" ]; then \
			echo "error: origin/main has a newer commit, but the worktree is not clean; commit or stash local changes first"; \
			exit 1; \
		fi; \
		git merge --ff-only origin/main && \
		echo "Updated main: $$LOCAL -> $$REMOTE"; \
	else \
		echo "error: local main and origin/main have diverged; resolve with an explicit merge or rebase"; \
		exit 1; \
	fi

# Stages all changes, commits with message = short local datetime (YYYYMMDD-HHMMSS) if needed, then pushes.
# Custom message: make github-push GITHUB_COMMIT_MSG='wip'
GITHUB_COMMIT_MSG ?=

github-push: github-check
	@git rev-parse --git-dir >/dev/null 2>&1 || { echo "error: not a git repository"; exit 1; }
	@git remote get-url origin >/dev/null 2>&1 || { echo "error: no origin remote (run: make github-repo-create or github-remote-ssh)"; exit 1; }
	@# Guard against a stale lock left by an interrupted git operation.
	@if test -f .git/index.lock; then \
		echo "warning: found .git/index.lock; removing stale lock"; \
		rm -f .git/index.lock; \
	fi
	@STAMP=$$(date +%Y%m%d-%H%M%S); \
	git add -A; \
	if git diff --cached --quiet; then \
		echo "No changes to commit; pushing."; \
	else \
		if [ -n "$(GITHUB_COMMIT_MSG)" ]; then \
			git commit -m "$(GITHUB_COMMIT_MSG)" && echo "Committed (custom message)."; \
		else \
			git commit -m "$$STAMP" && echo "Committed: $$STAMP"; \
		fi; \
	fi
	git push -u origin main

# Full flow (sequential — safe with make -j): init → main → commit → gh create → verify
github-bootstrap:
	@$(MAKE) github-check
	@$(MAKE) git-init
	@$(MAKE) git-main
	@$(MAKE) github-initial-commit
	@$(MAKE) github-repo-create
	@$(MAKE) github-verify