# Contributing

Thanks for helping. A few rules keep this project safe to run on people's machines.

## Setup

```bash
make setup          # the .venv with Python 3.13, the pinned tools and the pre-commit hook
make test-python
```

### Windows development

From the checkout in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
```

Keep Win32 calls behind platform checks. Test event encoding with a fake dispatcher, use synthetic frames, and bind local test servers to loopback only. The Swift app builds on macOS only.

## Checks and releases

Checks run on your machine, never on GitHub: GitHub Actions only builds
releases. When each check runs:

| When | What runs |
| --- | --- |
| While working | formatter, linter and tests of the part you changed: `make fmt`, `make ci-lint`, `make test-python`, `make test-clients`, `make test-swift` |
| Commit | the pre-commit hook, in seconds |
| Push | nothing |
| Release | `make release-check`, the full set, once, before the tag is created |

### The pre-commit hook

`make setup` prepares a clone: the `.venv`, the pinned tools and the hook,
which Git does not copy with a clone. The hook formats and lints the changed
files, looks for secrets in the staged changes (gitleaks), for machine paths,
private email addresses and conflict markers, and checks that every copy of the
version matches. When `.github/` changed it also runs actionlint, zizmor
(offline) and the workflow policy. It runs no tests and no builds and needs no
network. Never skip it with `--no-verify`: a pushed secret counts as stolen.
There is no pre-push hook.

### The full set

`make release-check` runs all of this and stops at the first problem. Each part
has its own target, for when you need just that one.

| Command | Part | What it checks |
| --- | --- | --- |
| `make ci` | `version-check` | every copy of the version matches `pyproject.toml` |
| | `ci-lint` | `ruff check`, `ruff format --check`, `cargo fmt --check`; mypy fails on more findings than `MYPY_MAX` in the Makefile, which only goes down |
| | `ci-schema` | the protocol schema is valid, its examples validate, the brain's frames match it |
| | `ci-python` | every test, with line coverage at or above the floor in the Makefile (macOS) |
| | `ci-rust` | `cargo clippy -D warnings` (also for the Windows and Linux backends), every client test |
| | `ci-swift` | no bare `@State` (it breaks the app's views), and `swift test` (macOS only) |
| | `ci-build` | a release build of the Rust clients and the Mac app |
| `make security` | `ci-secrets` | gitleaks on the full history |
| | `ci-trivy` | vulnerabilities and misconfigurations, HIGH and CRITICAL |
| | `ci-workflows` | actionlint, zizmor, the workflow policy (`scripts/ci/gate.py`) |
| | `ci-leaks`, `ci-conflicts` | machine paths, private email addresses, conflict markers |
| `make audit` | `ci-deps` | pip-audit on every pin and lock; cargo-deny (advisories, licenses, crates.io only) |
| | `ci-outdated` | lists dependencies, tools and actions with a newer version; that alone never fails |
| `make release-check` | `release-ready` | a higher version than every tag, its section in the changelog, a commit message that GitHub does not skip |
| | `release-tests` | the tests of the release scripts and of the workflow's shell steps, with stand-ins for Apple's tools, cosign and gh |

An accepted finding goes into the ignore list of its tool with the reason and
the date of the next review: `PIP_AUDIT_IGNORE` in the Makefile,
`clients/deny.toml`, `.trivyignore`, `.gitleaksignore`. A real secret is never
accepted: revoke it.

Tools: ruff, mypy, pip-audit, zizmor, gitleaks, actionlint and cargo-deny are
pinned and checksum-verified into `.tools/` by `scripts/ci/tools.sh`. The rest
comes from elsewhere, and a missing one stops the command:

```bash
brew install trivy pre-commit gh act
rustup toolchain install 1.101.0 --component clippy,rustfmt
rustup target add --toolchain 1.101.0 x86_64-pc-windows-msvc x86_64-unknown-linux-gnu
```

Some checks need a computer that this Mac is not. They run in the Release
workflow and stop the release when they fail:

| Check | Job | What it proves |
| --- | --- | --- |
| Windows client tests with a real desktop | `build-windows` (x64) | capture, UI Automation and the hooks against the fixture app |
| The launcher in `cmd.exe` | `build-windows` (x64) | `beypilot.cmd` starts the brain once and stops on every failure |
| The Windows installer | `build-windows` (x64), `check-windows-arm64` | silent install, registry, start, update while closed, refusal while running, uninstall |
| The AppImages on Debian, Fedora and AlmaLinux | `check-linux` | the file starts, and runs a task on a virtual display, without FUSE |

To try a changed workflow, `make act-release` runs its `prepare` and
`build-linux` (x86_64) jobs in Docker, without secrets and without the uploads.
act has no macOS, no Windows and no OIDC login. For a check of a contributor's
change, read it first and run it only in a container without your secrets, home
folder or network.

On request, `make schedule-audit` installs a launchd job on the maintainer's Mac
that runs `make audit` every Monday and notifies on failure
(`make unschedule-audit` removes it).

### Making a release

Only the maintainer releases, in this order:

```bash
make set-version V=1.1.0      # pyproject.toml and every copy
# CHANGELOG.md: a section ## [1.1.0] - YYYY-MM-DD on top ("Unreleased" renamed, if there is one)
git commit -am "Release 1.1.0"   # without [skip ci] or a similar mark
make release-check            # the full set, on exactly this commit
make release-tag              # refuses without a passed check of this commit
git push origin main
git push origin v1.1.0        # only this tag, never --tags
```

The Mac app's About window shows the section of its own version and nothing else
of the changelog. `app/scripts/bundle.sh` puts it into the app when it packs it,
so a build whose version has no section says that there are no release notes.

The tag starts the [Release workflow](.github/workflows/release.yml):

1. `prepare` stops before anything is built unless the tag is
   `v<MAJOR>.<MINOR>.<PATCH>`, every copy of the version matches, the commit is
   on `main`, the version is higher than every published one, and the changelog
   has a section for it. It also decides how each platform is signed and writes
   that into the job summary.
2. The build jobs make, sign and start the files of each platform.
3. `collect` compares them with `scripts/release/files.py` and writes
   `SHA256SUMS`.
4. `sign` signs every file with Sigstore and checks each bundle.
5. `publish` makes a draft, uploads, compares every size and SHA-256, and then
   publishes it in one step.

Nothing is published when one of these fails. When a service was the reason,
start only the failed jobs again (Actions, the run, **Re-run failed jobs**).
When the code has to change, use the next higher version: a tag is never moved
or used again, and a published release is never changed.

Starting the workflow by hand is a dry run: it builds, signs and checks
everything and keeps the files as artifacts for five days, but never touches a
release, also when it is started on a tag. It does not get the signing secrets.
A dry run on `main` also fills the caches that a release reads. It uses GitHub
minutes, so start it only when it is needed.

**How a release reaches people.** The files are stored in this repository's
GitHub releases and nowhere else. DevSolux Studio (devsolux.com) reads the list
of releases, tells SoluxHub which version exists and redirects a download to
the file on GitHub. SoluxHub asks only Studio, checks the file's Sigstore
bundle, asks the person, and installs or updates the app. Studio proves
nothing: without a bundle from this repository's release workflow SoluxHub
installs no file. It never replaces an app with the same or a lower version.
Beypilot itself has no part in this. People can also download the files from
the release page; SoluxHub is not publicly available yet, so texts for them
name the download first.

**To withdraw a version**, mark its release as a prerelease on GitHub and
publish a higher version. SoluxHub offers the newest stable release and never
goes back to an older one.

### Signatures

| What is set | Result |
| --- | --- |
| **Mac:** `APPLE_CERTIFICATE` (Developer ID Application, `.p12` as base64), `APPLE_CERTIFICATE_PASSWORD`, and `APPLE_ID`, `APPLE_PASSWORD` (app-specific), `APPLE_TEAM_ID` | Developer ID, notarized and stapled |
| the certificate and its password, and instead of the Apple ID `APPLE_API_KEY` (key ID), `APPLE_API_ISSUER`, `APPLE_API_PRIVATE_KEY` (content of the `.p8` file) | Developer ID, notarized and stapled |
| only the certificate and its password | Developer ID, not notarized, with a warning |
| no certificate | ad-hoc signature, with a warning |
| **Windows:** the secrets `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` and the variables `AZURE_SIGNING_ENDPOINT`, `AZURE_SIGNING_ACCOUNT`, `AZURE_SIGNING_PROFILE` | Authenticode with a timestamp: the programs, the uninstaller, the installer |
| one or more of them missing | no Authenticode, with a notice that names them |

Put the Apple and Azure values into the GitHub environment `release` and allow
only the tags `v*` in it. An Apple group of which only a part is set stops the
release and names what is missing. A value that is set but does not work stops
it too, and a Mac signature may never be weaker than the one of the newest
release, because SoluxHub refuses such an update.

Every file and `SHA256SUMS` also gets a [Sigstore](https://www.sigstore.dev)
bundle, `<file>.sigstore.json`, made without a key. It needs no secret and is
what SoluxHub accepts on every system. Sigstore's log is public: it shows the
names of the repository, the workflow and the tag, and would for a private
repository too. To check a download by hand:

```bash
cosign verify-blob --bundle SHA256SUMS.sigstore.json \
  --certificate-identity "https://github.com/devsolux/beypilot/.github/workflows/release.yml@refs/tags/v1.1.0" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com SHA256SUMS
```

A fork where Sigstore refuses to sign may set the repository secrets
`COSIGN_PRIVATE_KEY` and `COSIGN_PASSWORD`; its files then get a
`<file>.cosign.bundle`, which SoluxHub does not accept.

### Project profile

| Value | Beypilot |
| --- | --- |
| Name in every release file | `Beypilot`, as `Beypilot-<version>-<os>-<arch>.<ext>` |
| Repository, default branch | `devsolux/beypilot`, `main`. Neither is renamed or moved: the signatures name them |
| Version | `[project] version` in `pyproject.toml`; `scripts/version.py` lists and writes every copy |
| Apps | one, Beypilot: a menu bar app on the Mac, a terminal client on Windows and Linux |
| App ID | `com.devsolux.beypilot` on every system |
| Mac app | `Beypilot.app`, macOS 14.0 or later, a menu bar app (`LSUIElement`), Apple team `BJN7MCFNM8` |
| Windows installer | NSIS (`clients/windows/packaging/Beypilot.nsi`), into `%LOCALAPPDATA%\Programs\Beypilot`, main program `beypilot.cmd` |
| Linux | AppImage for glibc 2.39 or later (Ubuntu 24.04, Debian 13, Fedora 40, RHEL 10); it brings every other library and the runtime, so FUSE is not needed |
| Programs inside | the client and the brain (a bundled Python). On the Mac, quitting the app ends the brain. On Windows, the brain keeps running in its window "Beypilot brain" until that is closed; on Linux it ends with the client |
| Targets | `macos-aarch64`, `windows-x64`, `windows-arm64`, `linux-x86_64`, `linux-aarch64` |
| Missing target | `macos-x86_64`: cryptography (49 and later) and ONNX Runtime (1.32.0) have no wheels for Intel Macs |
| Release files | the list is `scripts/release/files.py`: `.app.tar.gz` (SoluxHub) and `.dmg` for the Mac, `.exe` for Windows, `.AppImage` for Linux, `SHA256SUMS`, and a Sigstore bundle for each |
| Additional files | `Beypilot-<version>-sbom.spdx.json` (bill of materials: what the lock files pin, and the bundled Python), `Beypilot-<version>-homebrew-cask.rb` |
| Signing secrets | the GitHub environment `release` |
| Registries and servers | none. The website is GitHub Pages from `main`, folder `docs/`, which GitHub publishes on every push without a workflow |
| Updates | SoluxHub on every system, through DevSolux Studio, or a new download by hand. Beypilot has no update logic |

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
- **Checked by us, not by GitHub.** A change comes with tests for the part it
  touches (offline, no real screen or input). The full set above runs before
  every release.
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

Python 3.13+, type hints, small modules, plain docstrings that say why. Run `make fmt`, `make ci-lint` and the tests of the part you changed before you send it.
