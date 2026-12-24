---
name: python-engineering
description: Writes, fixes and reviews Python in the Beypilot brain (src/beypilot, tests, scripts), including the CLI, providers, deciders, planning loop, safety gate, executor and MCP server. Use for any change to a Python file in this repository, for adding a provider or decider, for CLI commands, help text, errors and output, for dependency pins, and when a Python test or a ruff check fails.
license: MIT
metadata:
  source: "Adapted from Agents Skills, engineering/engineering-developer-tooling-engineer (MIT). The source room has no general Python skill."
  adapted: "2026-12-18"
---

# Python engineering in the Beypilot brain

The brain plans and the clients act. It runs on people's computers with the
power to click and type, so correctness and the safety rules in `AGENTS.md`
come before speed of delivery. Read `AGENTS.md` first; this skill adds how to
work in the Python code.

## Before you change anything

1. Read the module and its tests. Tests are named after the module
   (`tests/test_<module>.py`); find the rest with
   `rg -l '<symbol>' tests`.
2. Run those tests once before editing, so a failure you see later is yours:
   `.venv/bin/python -m pytest -p no:cacheprovider tests/test_x.py -q`
   (`make venv` creates `.venv` if it is missing).
3. Write down the contract you are about to touch: CLI flags, output, exit
   codes, config keys, protocol frames, MCP tools and log fields are all
   relied on by something else.

## Rules that bite in this code

- **Python 3.13 syntax.** `requires-python` is `>=3.13`, ruff targets py313
  with the pyupgrade (`UP`) rules on, and the dev venv and every installer run
  3.13.
- **Offline tests only.** Fakes: `providers/fake.py`, `decide/fake.py`,
  `httpx.MockTransport`, synthetic frames, `tests/coarse_clock.py` for time.
  Bind any test server to `127.0.0.1`.
- **Input goes through the executor.** Dry-run is the default; anything that
  posts input uses `act/executor.py`, the gate in `safety/` and the kill
  switch.
- **Keys:** read from the environment at call time through `config.py`;
  config files name the variable, never the value. Run provider errors
  through `redact.py` before they reach a log, an exception or the user.
- **No vendor SDKs.** Providers call the HTTP API with `httpx` and follow
  `providers/base.py`.
- **Exact pins.** A dependency is `name==x.y.z` in `pyproject.toml` with a
  comment saying why. Changing pins also means regenerating the installer
  locks (`python3 scripts/dmg_brain.py lock`, needs uv) and a clean
  `make ci-deps`. Ask before adding a dependency.
- **Do not swallow errors.** Never turn a failure into an empty value, a
  default or a silent `pass` unless the contract says so; catch the narrowest
  exception you can name.

## The CLI is a product

`beypilot` is used by people at a terminal and by scripts. Hold every
command to these rules:

1. **Errors state the fix.** Say what happened, why, and the next step, for
   example which variable to set or that `beypilot doctor` explains it. Keep
   tracebacks for debugging output, not for people.
2. **Respect the pipe.** Colour, progress and tables only on a terminal;
   plain, stable output when piped. Machine-readable output stays stable.
3. **Exit codes are an API:** 0 for success, non-zero for failure, distinct
   codes for distinct failures. Do not change one silently.
4. **Startup stays fast.** Import heavy modules inside the command that needs
   them; no network call on the way to `--help` or argument errors.
5. **Flags mean the same thing everywhere.** The parser takes no
   abbreviations (`--yes` is not `--yes-live`); keep it that way.
6. **Never break the interface silently.** A renamed flag keeps the old name
   as a deprecated alias with a warning until the next major version.
7. **`--help` is the documentation people read:** a one-line summary, clear
   flag text, a real example.
8. **The dangerous path is deliberate.** `--live` asks for confirmation and
   only the explicit `--yes-live` flag skips it; never add another flag,
   default or environment variable that does.

## Adding a provider or a decider

- Provider: `src/beypilot/providers/<vendor>.py` with
  `create(model, config) -> Provider`; register it in `VENDORS` in
  `providers/__init__.py`; add its key variable to `DEFAULT_KEY_ENVS` in
  `config.py`; add a mocked streaming test in `tests/test_providers.py`. A new
  vendor is a new recipient of screen data, so update the README section
  "What leaves your computer" and SECURITY.md.
- Decider: implement the `Decider` protocol from `decide/base.py` in
  `decide/<name>.py` with `create(spec_rest, config)`, register it in
  `decide/__init__.py`, and test it with a mocked transport.

## Parity with the Rust brain

`safety/gate.py`, `commands.py`, `draw.py`, `act/keys.py` and `elements.py`
have Rust ports in `clients/brain/` checked against recorded fixtures. After
changing them, run `make test-gate-parity` or `make test-lines-parity`. When a
fixture test fails because the Python behaviour changed on purpose, stop and
say so: the fixture generator is not in this repository.

## Verify and report

1. `make fmt`, or `.tools/venv/bin/ruff check .` and
   `.tools/venv/bin/ruff format --check .` (ruff lives in `.tools/`; `make tools`).
2. The tests of every module you touched, then `make test-python`.
3. For a wide change, `make ci-python` (coverage floor in the Makefile; never
   lower it).
4. Report each command and its result, and any check you could not run.

## Review checklist

- Does every new branch have a test that fails without the change?
- Could this send data somewhere new, or log typed text, keys or frames?
- Does any error now reach the user without a fix in it?
- Did a CLI flag, output line, exit code or config key change? Who relies on it?
- Is anything blocking on the network, or on the event loop without a timeout?
