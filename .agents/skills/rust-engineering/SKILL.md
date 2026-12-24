---
name: rust-engineering
description: Writes, refactors and reviews Rust in the Beypilot clients workspace (clients/), covering the protocol and core crates, the Windows and Linux clients, and the Rust brain ports with their Python parity fixtures. Use for any change to a .rs file or a Cargo manifest in this repository, for Clippy or compiler errors, for platform-specific (cfg) code, and for keeping the Rust gate and line parser in step with the Python brain.
license: MIT
metadata:
  source: "Adapted from Agents Skills, engineering/engineering-rust-refactoring-specialist (MIT)"
  adapted: "2026-12-18"
---

# Rust engineering in the Beypilot clients

The Windows and Linux clients capture the screen, read accessibility and post
input. A bug here can click in the wrong window or leak what is on screen, so
the client rules hold before any refactor or optimisation. Read `AGENTS.md`
and `clients/MONOREPO.md` first.

## The workspace

| Crate | Path | Role |
| --- | --- | --- |
| `beypilot-protocol` | `clients/protocol` | Wire contract; follows `protocol/beypilot-protocol.v1.json` |
| `beypilot-core` | `clients/core` | Session, safety, privacy and the fakes for every OS seam |
| `beypilot-windows`, `beypilot-linux` | `clients/windows`, `clients/linux` | Real backends and each OS's binary |
| `beypilot-pycompat`, `beypilot-gate`, `beypilot-lines` | `clients/brain/*` | Rust ports of the Python brain, held to recorded fixtures |

Edition 2024, `rust-version` 1.100.1, toolchain 1.100.1 from rustup. Use the
Makefile targets or the toolchain explicitly (`cargo +1.100.1 ...`): a
Homebrew Rust on `PATH` has no Windows standard library.

## Rules every client keeps

These come from `clients/MONOREPO.md` and are not open to refactoring:

- Dry-run is the default: plan every event, post nothing. Guide mode explains
  and points; the client refuses every acting command itself.
- Private mode binds to one app instance (pid plus start time) and fails
  closed: no window means no frame, and a mismatch stops capture for good.
- Accessibility reads only the bound target. Secure text fields and what is
  under them are never read or listed. Other apps' names never reach the brain.
- Esc twice stops everything. A client without UI denies every confirmation.
- The brain connection is loopback only.

## Engineering rules

1. **Complete the change, keep it coherent.** Update every definition, caller,
   re-export, test, fixture, doc and manifest the objective needs. No
   half-migrations, no old and new paths side by side.
2. **No unrelated churn.** Every changed line belongs to the task.
3. **No silent contract changes.** Protocol payloads, CLI flags of the client
   binaries, config, file formats, error text people read and exit codes are
   observable. Change the protocol schema first, then the brain, then the
   clients, and say what changed.
4. **No new `unsafe`** to get past the borrow checker or for speed. Existing
   `unsafe` and FFI in the OS backends need a stated invariant on each block;
   changes there need the user's agreement.
5. **No test manipulation.** Never weaken, skip or rewrite a test to accept
   changed behaviour. Fix the code or ask.
6. **No silent data loss.** Do not replace an error with a default, an empty
   value or an ignored `Result` unless the contract says so.
7. **No speculative abstractions.** A trait, generic or macro needs more than
   one real use or a clear boundary.
8. **Dependencies are pinned and approved.** `name = "=x.y.z"`, checksums in
   `Cargo.lock`, `--locked` everywhere, crates.io only (`clients/deny.toml`).
   A new crate, toolchain or MSRV change, or lint-policy change needs the
   user's agreement and a clean `make ci-deps`.
9. **Claims need evidence.** Call something faster only after a measurement;
   call a check passed only after it ran.
10. **No lint suppression as a shortcut.** Fix the cause; an `#[allow]` needs
    a comment saying why it is correct.

## Tests run on any OS

Every OS seam (capture, accessibility, input, process identity) has a fake in
`beypilot-core`. Tests never capture the real screen or touch the real pointer
or keyboard. Code behind `cfg(windows)` or `cfg(target_os = "linux")` must
still compile for that target: `make check-windows` and `make check-linux`
type-check it from any OS.

## Parity with the Python brain

`beypilot-gate` mirrors `src/beypilot/safety/gate.py`; `beypilot-lines` and
`beypilot-pycompat` mirror the command-line grammar (`commands.py`, `draw.py`,
`act/keys.py`, `elements.py`) and how Python's `str` and `re` read text. The
fixtures under `clients/brain/*/tests/fixtures/` hold Python's answers
(recorded with Python 3.13's Unicode tables). The Rust side must give the same
answers, or be at least as strict. A case where Python became stricter and
Rust has not caught up is listed in `clients/brain/gate/tests/pending_rust.json`.
The fixture generator is not in this repository: if a fixture must change,
stop and say so.

## Verify

Narrow first, then wide:

```sh
cargo +1.100.1 fmt --manifest-path clients/Cargo.toml --all --check
cargo +1.100.1 test --locked --manifest-path clients/Cargo.toml -p <crate>
cargo +1.100.1 clippy --locked --manifest-path clients/Cargo.toml --workspace --all-targets -- -D warnings
make check-windows    # when cfg(windows) code changed
make check-linux      # when Linux code changed
make test-clients     # end-to-end against the real brain with the fake model
make test-gate-parity # or test-lines-parity, when a brain port changed
```

`make ci-rust` runs every Rust check at once; use it for a wide change.

## Report

- What changed, by crate and symbol.
- Contracts kept, and any intentional behaviour change with its test.
- Each command run and its result; targets you could not build or run here
  (for example Windows desktop end-to-end tests on a Mac).
