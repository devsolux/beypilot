---
name: dependency-and-runtime-standards
description: Upgrades and reviews dependencies, toolchains and runtime baselines across Beypilot's Rust workspace, Python brain and installers. Use when bumping a crate, a Python pin, the Rust toolchain or the bundled Python; when regenerating Cargo.lock or the hashed Python locks; when adding a dependency or a new ecosystem such as Node.js; and when a version, lockfile or audit check fails.
license: MIT
metadata:
  source: "Written for Beypilot from the project's dependency and runtime upgrade standard"
  adapted: "2026-12-18"
---

# Dependencies and runtimes in Beypilot

Beypilot is a fresh 1.0.0 codebase: it targets current runtimes and carries no
shims for older ones. These rules keep every upgrade that way.

## Baselines

| What | Baseline | Set in |
| --- | --- | --- |
| Rust toolchain | 1.101.0 | `RUST_TOOLCHAIN` in `Makefile` and `.github/workflows/release.yml` |
| Rust language | edition 2024, `rust-version` 1.101.0 | `[workspace.package]` in `clients/Cargo.toml` |
| Python | `>=3.13` | `requires-python`, ruff `target-version = "py313"`, mypy `python_version` in `pyproject.toml` |
| Bundled Python | 3.13.18 (DMG, AppImage), 3.13.17 (Windows, the last python.org Windows build of 3.13) | `scripts/dmg_brain.py` (`RUNTIME`), `clients/linux/packaging/build-appimage.sh`, `clients/windows/packaging/build.py` and `PYTHON_VERSION` in `release.yml` |
| Node.js | not used | A new `package.json` sets `"engines": { "node": ">=24.0.0" }` |
| Project version | 1.0.0 | `[project] version` in `pyproject.toml` only; `make set-version V=X.Y.Z` writes the copies |

Every copy of a baseline moves in the same change:

- **Rust toolchain:** `Makefile`, `release.yml`, `rust-version`, and the
  versions named in `AGENTS.md`, `CONTRIBUTING.md` and the `rust-engineering`
  skill.
- **Python floor:** `pyproject.toml` (three settings), `scripts/install.sh`,
  `scripts/build_dmg.sh`, `scripts/ci/tools.sh`, `python_supported()` in
  `src/beypilot/audio/local_speech.py` with its messages (Python and the
  Swift app), and the README.
- **Bundled Python:** the DMG and the AppImage use the same build;
  `tests/test_linux_appimage_python.py` fails when they differ.

**No legacy.** When a floor moves, delete what only existed for the old
release: `sys.version_info` branches below the floor, compatibility imports,
tests that stand in for an old interpreter, and comments that justify a
workaround for it. Ruff's `UP` rules keep Python syntax at the floor.

## Version strings

- **Exact pins, always.** Python uses `==X.Y.Z` and Cargo uses `=X.Y.Z`, each
  with a comment saying why the dependency is there. Both manifests say they
  pin exactly on purpose, so an upgrade changes the version and keeps it
  exact. It never turns a pin into a range.
- Simplified ranges (`"1"`, `"0.4"`) and caret ranges (`"^1.2.3"`) are for
  manifests without an exact-pin policy. None exist here. A new manifest,
  such as a `package.json`, follows the repository rule: exact versions and a
  committed lockfile.
- Dependency work never touches the project version.

## Upgrade workflow

1. **Ask the registry, never memory.** Get the latest version from the
   registry itself: the crates.io API (`https://crates.io/api/v1/crates/<name>`)
   or `cargo info <name>`, PyPI's JSON (`https://pypi.org/pypi/<name>/json`),
   and `https://static.rust-lang.org/dist/channel-rust-stable.toml` for the
   toolchain. Skip yanked releases. For Python, check that wheels exist for
   CPython 3.13 on macOS arm64 (macOS 14), Windows x86_64 and ARM64, and Linux
   x86_64 and aarch64.
2. **Read the changelog** of every major bump (and every minor bump below
   1.0). List the breaking changes before editing.
3. **Migrate to the new API** with no compatibility layer. Use newly stable
   standard-library APIs where they replace hand-written code. From the 1.100
   upgrade: `str::trim_prefix`, `bool::toggle`, `Vec::from_fn`,
   `slice::as_chunks`, `Vec::pop_if`, `is_multiple_of`, let chains.
4. **Hold back only with a written reason.** Put it next to the pin: what
   breaks, and what moving would take. Current holds: `zbus` 5.19.0 in
   `clients/linux/Cargo.toml`, because zbus 6 removed the blocking API that the
   portal session and the Wayland stop shortcut use.
5. **A new dependency** needs a reason, an acceptable license (cargo-deny) and
   a clean `make ci-deps`. Providers call HTTP APIs with `httpx`, never a vendor
   SDK.
6. **Regenerate the locks**, then verify (see the sections below).

## Locks

Never edit a lock by hand.

| Lock | Regenerate | Checked by |
| --- | --- | --- |
| `clients/Cargo.lock` | `cargo +1.101.0 generate-lockfile --manifest-path clients/Cargo.toml`, or `cargo update -p <crate>` for one crate | every cargo command runs with `--locked` |
| `scripts/brain-lock.txt`, `scripts/brain-lock-windows.txt`, `scripts/brain-lock-linux.txt` | `python3 scripts/dmg_brain.py lock` (it sets `MACOSX_DEPLOYMENT_TARGET=14.0`, or uv skips ONNX Runtime's macOS 14 wheels) | `python3 scripts/dmg_brain.py check-lock --target macos\|windows\|linux` (run by the Windows and AppImage builds; the DMG's `stage` runs the same check), `tests/test_windows_installer.py`, `tests/test_linux_appimage_python.py`, `make ci-deps` |
| `scripts/ci/requirements-tools.txt` | the `uv pip compile` line in `scripts/ci/requirements-tools.in`, with `--upgrade` or after deleting the output, because uv keeps any version it finds there | `make ci-deps` |

Build output is disposable: `clients/target`, `.venv`, `.tools/venv`, tool
caches and `*.egg-info`. `make venv` and `make tools` recreate the
environments. Delete a tracked lock only to regenerate it in the same change.

## Rust

- `[workspace.lints.cargo]` sets `unused_dependencies = "warn"`, and every
  member has `[lints] workspace = true`. Clippy runs with `-D warnings` for the
  macOS, Windows (`make check-windows`) and Linux (`make check-linux`) targets.
- Rely only on final artifacts at `target/<profile>/<binary>`. Cargo 1.100
  moved intermediate build output, and nothing here may read it.
- `pipewire` needs `libpipewire` and builds only on Linux. A bump to it is
  proven by `make appimage-linux` on Linux, for example in a container.

## Python

- Platform-only pins carry a marker (`; sys_platform == 'win32'`).
  `dmg_brain.py` evaluates markers strictly and rejects ones it does not know.
- A new Python minor version for the installers moves the DMG and the
  AppImage together. The Windows installer follows the newest python.org Windows
  build.
- The MCP server runs on the `mcp` SDK 2.x (`MCPServer`). A tool reports a
  problem to the caller by raising `ToolError`; any other exception reaches the
  calling agent only as a generic error.

## Verify

Run the narrowest check first, then the suites of what changed:

```bash
make version-check
make fmt
make test-python
make test-clients
make check-windows
make check-linux
make test-gate-parity
make test-lines-parity
make ci-deps       # known vulnerabilities and licenses
make ci-outdated   # what has a newer version
```

The full set (`make release-check`) runs only when the owner asks for it
(AGENTS.md, Checks and releases).

Report what ran and what it printed. Name what could not run here, such as a
Linux-only build, instead of calling it passed.
