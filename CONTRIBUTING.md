# Contributing

Thanks for helping. A few rules keep this project safe to run on people's machines.

## Setup

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pytest
```

### Windows development

From the checkout in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
```

Keep Win32 calls behind platform checks. Test event encoding with a fake dispatcher, use synthetic frames, and bind local test servers to loopback only. The Swift app builds on macOS only.

## The merge gate: `make ci` (local, never on GitHub)

All CI, tests and security scans run on your machine. GitHub Actions only
builds releases (`.github/workflows/release.yml`, on a `v*` tag or by hand),
so pull requests and pushes cost no runner minutes. Install the git hooks once:

```bash
make hooks        # needs a git repository and pre-commit (brew install pre-commit)
```

- **pre-commit** (seconds): the version check, gitleaks on the staged changes,
  ruff and cargo fmt, workflow lint when `.github/` changes, the leak and
  conflict-marker scans.
- **pre-push** (minutes): `make ci`, which replaces the pull request checks.

Nothing merges unless `make ci` passes. It stops at the first problem:

| Part | Target | What it checks |
| --- | --- | --- |
| Version | `make version-check` | every copy of the version matches `pyproject.toml` |
| Lint | `make ci-lint` | `ruff check`, `ruff format --check`, `cargo fmt --check`; mypy prints its error count (report only for now) |
| Schema | `make ci-schema` | the protocol schema is valid, its examples validate, the brain's frames match it |
| Python | `make ci-python` | every test, with line coverage at or above the floor in the Makefile (macOS) |
| Rust | `make ci-rust` | `cargo clippy -D warnings` (also for the Windows backends), every client test |
| Swift | `make ci-swift` | `swift build` and `swift test` (macOS only) |
| Security | `make security` | gitleaks on the full history; actionlint, zizmor and the workflow policy; the leak scan; conflict markers; `trivy fs .` |
| Audit | `make audit` | pip-audit on every pin and lock; cargo-deny (advisories, licenses, crates.io only); `trivy fs .` |

`make fmt` formats Python and Rust and applies the safe lint fixes. gitleaks,
actionlint, cargo-deny, ruff, mypy, pip-audit and zizmor are pinned and
checksum-verified into `.tools/` by `scripts/ci/tools.sh` (`make tools`);
trivy, pre-commit and act come from Homebrew (`brew install trivy pre-commit
act`). Trivy's settings are in `trivy.yaml`, so `trivy fs .` by hand is the
same scan. Rust is the pinned toolchain from rustup (`rustup toolchain
install 1.100.1 --component clippy,rustfmt` and `rustup target add
x86_64-pc-windows-msvc --toolchain 1.100.1`).

Individual targets install only the tools they need. The standalone
`make ci-leaks` and `make ci-conflicts` scans use an existing project
interpreter or Python 3.13+ on the path. To check the Makefile's tool
selection offline, run `sh scripts/ci/test_tools.sh`.

Scheduled scans run on the maintainer's Mac, not on GitHub:
`make schedule-audit` installs a launchd job that runs `make audit` every
Monday at 09:00 and notifies on failure (`make unschedule-audit` removes it).

Workflow policy (checked by `make ci-workflows`): a workflow runs on a pushed
`v*` tag or `workflow_dispatch` only (no push to branches, `pull_request`,
`pull_request_target`, `schedule` or any other event), no Dependabot, every
action pinned by full commit SHA, a read-only token by default with write
permissions granted per job, a timeout on every job, no `continue-on-error`.
`make act-release` runs the Release workflow's Linux jobs in Docker
(`act`, `linux/amd64`) to try a change to it before tagging.

Windows: from a Mac, `make ci` runs Clippy for the Windows target and every
Windows test that needs no Windows desktop. The Windows desktop end-to-end
tests and the MSI install check run on a Windows machine, or in the Release
workflow run by hand (Actions, Release, Run workflow: builds and checks the
MSI and the AppImage, releases nothing). A test that cannot pass on Windows
yet is skipped by name in `tests/conftest.py` with its reason and issue.

## Releasing

The version has one source: `version` under `[project]` in `pyproject.toml`
(`MAJOR.MINOR.PATCH`). Cargo, Swift, the app's `Info.plist`, the package's
`__version__` and the MSI scripts each keep a literal copy that only
`scripts/version.py` writes, and `make version-check` fails when one drifts.

```bash
make set-version V=1.1.0      # pyproject.toml and every copy
# CHANGELOG.md: add the release's section, ## [1.1.0] - YYYY-MM-DD
git commit -am "Release v1.1.0"
make release-tag              # tags the clean tree as v1.1.0
git push origin v1.1.0        # the Release workflow builds a draft release
```

The workflow refuses a tag that does not match `pyproject.toml`. Release notes come
from `docs/release-notes/v<version>.md` when that file exists, otherwise from
GitHub's generated list. The draft is published by hand.

Beypilot has no updater. SoluxHub installs and updates the Mac app from
`Beypilot-<version>-macos-arm64.app.tar.gz`, which `scripts/build_dmg.sh` packs
from the finished app before it makes the DMG.

How the Mac app is signed depends on the secrets in the `release` environment:

| Secrets | Mac app |
| --- | --- |
| `APPLE_ID`, `APPLE_PASSWORD` (app-specific), `APPLE_TEAM_ID`, `APPLE_CERTIFICATE` (Developer ID Application, `.p12` as base64) and `APPLE_CERTIFICATE_PASSWORD` | Developer ID, notarized and stapled |
| only the certificate and its password | Developer ID, not notarized |
| none | ad-hoc signed |

Part of a set stops the build and names what is missing. In all three cases the
`sign` job signs every file and `SHA256SUMS` with Sigstore, and the draft gets a
`<file>.sigstore.json` for each. SoluxHub accepts the package by its bundle. To
check a download by hand:

```bash
cosign verify-blob --bundle SHA256SUMS.sigstore.json \
  --certificate-identity "https://github.com/devsolux/beypilot/.github/workflows/release.yml@refs/tags/v1.1.0" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com SHA256SUMS
```

## Icons

`packaging/icons/beypilot-light.png` and `beypilot-dark.png` (1024 px) are
the only drawn icons. `make icons` writes every other one from them: the Mac
app's `AppIcon.icns`, the menu-bar icon (light and dark, picked to match the
menu bar), the Linux AppImage and Windows installer icons, and the website's
favicons, header icon and social card. Change a master, run `make icons`, and
commit what it writes; `tests/test_icons.py` fails when they drift apart.

## How we review contributions

Beypilot can see your screen and act in your apps, and many people send
changes, so every change goes through the same steps:

- **Read by the maintainer.** Every change is reviewed by the maintainer
  before it lands (`.github/CODEOWNERS`).
- **Outside pull requests are ported, not merged as they are** (since 15
  December 2026; the first 16 were merged directly). When we take a change
  from an outside pull request, we write it into our own tree with its
  tests, name the pull request in the commit and add its author as a
  co-author (`Co-authored-by`), so you keep the credit.
- **The merge gate.** `make ci` must pass: lint, every test (offline, no
  real screen or input), and the security checks above (secret scan on the
  full history, known-vulnerability audit of every pinned dependency,
  license and source checks, workflow policy).
- **The safety gate holds.** It asks before sending a
  message or email, deleting, purchases and payments, and entering
  credentials. No answer within 60 s means no, a client with no screen
  answers no unless told otherwise, and Space or Return asks when Beypilot
  cannot tell what it would press. Quitting an app or closing a window or
  tab asks even with confirmations off. Details: [SECURITY.md](SECURITY.md).

## Rules

1. **Tests stay offline.** No network, no real screen injection. Use `providers/fake.py`, `decide/fake.py`, `httpx.MockTransport` and synthetic frames.
2. **Dry-run stays the default.** Anything that injects input must go through `act/executor.py`, the safety gate and the kill switch.
3. **No vendor SDKs.** Provider adapters use httpx directly and follow `providers/base.py` (`create(model, config)`, set `self.timing`, never put keys in errors).
4. **No remote telemetry or analytics,** ever. Local JSONL only.
5. **Pin exact versions** for any new dependency and explain why it is needed.
6. **No secrets in code, tests, fixtures or git history.**

## Adding a provider

1. Add `src/beypilot/providers/<vendor>.py` with `create(model, config) -> Provider`.
2. Register the vendor alias in `providers/__init__.py` (`VENDORS`).
3. Add a key env var default in `config.py` (`DEFAULT_KEY_ENVS`) and a base URL if needed.
4. Add a mocked streaming test in `tests/test_providers.py`.

## Adding a decider

Implement `decide/base.py`'s `Decider` protocol in `decide/<name>.py` with `create(spec_rest, config)`, register it in `decide/__init__.py`, and test it with a mocked transport.

## Windows and Linux clients

The Windows and Linux clients are Rust, in `clients/` (shared core plus one
crate per OS); every test runs on any OS with fake backends:
`make test-clients`. The wire protocol is `protocol/beypilot-protocol.v1.json`;
change it first, then the brain and the clients (`make test-protocol`). Layout,
technology choice and the first tasks per OS: `clients/MONOREPO.md`.

## Style

Python 3.13+, type hints, small modules, plain docstrings that say why. Run `make ci` before sending a change.
