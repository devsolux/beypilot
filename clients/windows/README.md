# Beypilot for Windows

The Windows client: the shared Rust core (`../core`) plus real Windows
backends. One binary, `beypilot-windows`, talks to the brain over the loopback
WebSocket like the macOS app does.

```
beypilot-windows [--brain ws://127.0.0.1:8765/v1/session] [--text "..."]
                 [--mode dry-run|background|guide] [--private APP] [--seconds N]
beypilot-windows --fake ...      # fake backends, any OS: nothing captured or touched
```

Dry-run is the default. Full screen is the default capture scope; `--private
APP` (the executable name, e.g. `notepad`) binds the session to the topmost
running instance of that app (pid plus process creation time). Background
mode needs `--private APP`: it only acts on the bound app, and a full-screen
session binds none. The client prints what it shares before the first
frame, and Windows draws its yellow capture border around it while the run
lasts. `--private WindowsTerminal` is refused: its tabs can hold other
programs, so the agent could see or type into the wrong one. Start a shell in
a console window of its own (`conhost.exe powershell`) and name the shell.
A Store app is found by its own executable (`Notepad`, `CalculatorApp`), not by
ApplicationFrameHost, which draws every Store app's frame:
`--private ApplicationFrameHost` is refused for that reason. When no window
matches, the error lists the visible windows it considered (title, executable
file name, and why each did not count); titles can name your files, so edit
them before sharing that list.
Esc twice stops everything.

Command results and replies go to stdout. The exit status is 0 when the task
is done, when you stopped it with Esc twice, or when there was no `--text`
(a connection check); 1 when the brain stopped the task, `--seconds` ran out
first or the run failed (no brain, for one), with the reason on stderr; 2 for bad arguments, including a blank
`--text`. The Linux client (`beypilot-linux`) shares this runner.

If every build script fails on Windows with `LNK1104: cannot open file
...build_script_build-*.exe`, the checkout path is too long: files under
`clients\target` add about 130 characters, and the linker cannot open paths
over 260. Clone to a shorter path, or point Cargo at a short folder for the
session:

```powershell
$env:CARGO_TARGET_DIR = "C:\ft"
```

## What each part does

| Part | Windows API | Decisions (tested on any OS) |
|---|---|---|
| Process identity, window list | `OpenProcess` + `GetProcessTimes` (exited processes refused), `EnumWindows`, `IsWindowVisible`, `IsIconic`, `DWMWA_CLOAKED`, `DWMWA_EXTENDED_FRAME_BOUNDS` | `winlist.rs` |
| Capture, full screen | Windows.Graphics.Capture monitor item, D3D11 staging readback, WIC JPEG | `frame.rs` (crop, fit the longer edge to 1920) |
| Capture, Private mode | one capture item per top-level window of the target, composited on black; no window or a failed window capture means no frame; `Frame.owner` is the target | `frame.rs` (composite), `winlist.rs` (paint order) |
| Accessibility | `IUIAutomation`, `ElementFromHandleBuildCache` on the target's windows, one cache request (control view, subtree) | `uia.rs` (`to_ax`, rect mapping, re-locating an element) |
| Secure fields | `IsPassword` cached; the value is never in the cache request and is read afterwards for plain fields only, never for a password field or under one; a password field is never acted on by element | `uia.rs` (`reads_value`, `plan_act`) |
| Act, background | `InvokePattern`, `TogglePattern`, `SelectionItemPattern`, `ExpandCollapsePattern`, `ValuePattern.SetValue`, `SetFocus`; raw lines as messages posted to the target's own windows (`WindowFromPoint` checked against the target; keys go to the target thread's focus window, or, when Windows reports none because the app is in the background, its caret window, active window, then topmost window). The pointer never moves. Shortcuts with modifiers and drags need drive mode. | `uia.rs` (`plan_act`), `background.rs`, `winlist.rs` (`first_window`) |
| Act, drive | `SendInput`, every record tagged `EVENT_TAG` in `dwExtraInfo`; typed text goes one character per call with a 15 ms pause at every length (one burst lost and repeated characters in Windows 11 Notepad, and squeezing long lines down to 6 ms still corrupted 2,000-character runs, public #939); the brain refuses a Drive `type` line over 1,000 characters (about 15 s) and tells the model to split it; before each character after the first, a user key or button press, a scroll, lost hooks, a held modifier or another window in front stops the line and lets go of held keys; refused while the user holds left or right Shift, Ctrl, Alt or Win (keys the agent holds itself are left out); in Private mode every point and press must be on the target's window and keys go out only while it is in front; punctuation through `VkKeyScanExW` on the foreground layout | `keys.rs` (`drive`, `pace_typing`, `modifier_guard`, `require_on_target`) |
| Held keys and buttons | what the agent holds (`hold control`, `hold mouse`) is tracked and let go of on Esc twice, takeover, `release all`, a `SendInput` that Windows cuts short (including a character left half typed) and exit; `computer.input.nack` lists what was released | core `plan::Held`, `Input::release_all`; `keys.rs` |
| Esc twice, takeover | `WH_KEYBOARD_LL` and `WH_MOUSE_LL` on their own thread, never swallowing input; the session polls them between brain messages and before every command; if the hook loop fails (`GetMessageW` returns -1) the session stops as if Esc was pressed twice | `hooks.rs`, core `safety.rs`, `session.rs` (`poll_user`) |

Esc twice stops the session in every mode. Takeover (user input interrupting
the agent) applies while commands run or the agent holds a key or button,
and not in background or guide mode, as in the macOS app: the rest of the
batch never runs and held keys are let go.

Esc twice may not reach Beypilot while a window running as administrator
has focus: Windows does not pass input meant for an elevated window to a
non-elevated process's hooks. Click a normal window first, or close the
terminal running `beypilot-windows`. The client says so before the first frame.

Drive mode needs a consent UI the headless binary does not have, so
`beypilot-windows` refuses `--mode drive` today (TODO in
`clients/core/src/runner.rs`). The drive fixes above are tested with fakes on
any OS and, on the Windows runner, by `tests/e2e_windows.rs`; none has run on
a real desktop yet.

The session sends `platform: "windows"` in `session.create`, so the brain plans
ctrl shortcuts (`cmd` is the Windows key there), the safety gate confirms
Shift+Delete and checks other combos for risk, and typed text goes through
the Windows shell deny rules.

Coordinates: the client is per-monitor DPI aware (v2), so global points are
physical pixels and every display reports scale 1. Full-screen capture uses
the primary monitor (display 1). At startup, `--private APP` picks the monitor
showing the largest part of the app's topmost visible window. It stays on
that monitor for the session. If you move the app to another monitor, start
a new session there.

## Tests

```
make test-windows      # every decision above, on any OS
make check-windows     # the real backends type-check for x86_64-pc-windows-msvc, warnings denied
make test-clients      # plus the real brain: tests/brain_platform.rs checks ctrl is planned for this client
```

`tests/e2e_windows.rs` runs on a real Windows desktop only (set
`BEYPILOT_WINDOWS_E2E=1`): it starts the brain
with a scripted fake model and the fixture app (`src/bin/fixture.rs`: a Name
field, a Password field holding a known secret, a button), binds to the
fixture in Private mode, types into the field and presses the button through
UI Automation, and checks that the fixture saw the press, the secret never
appeared in any tree, every read and frame was the fixture's, a full-screen
frame is a JPEG of the primary display, and the hooks turn the user's Esc
twice into a stop while ignoring the agent's own tagged Esc.

## Windows test coverage

Every test that needs no Windows desktop runs on any OS: `make test-windows`,
and `make check-windows` type-checks the Windows backends from a Mac. On a
Windows machine, `cargo test -p beypilot-windows` with `BEYPILOT_WINDOWS_E2E=1`
runs the desktop end-to-end tests against the fixture app: capture, UI
Automation and the hooks.

What only Windows can prove runs in the
[Release workflow](../../.github/workflows/release.yml), for a release and in a
dry run: those desktop tests, the launcher in `cmd.exe`, and the installer
(install, start, update, uninstall) on x64 and on ARM64.

Try the release on your own setup and report differences, especially for
particular apps, Windows versions and display configurations.

## Packaging

`packaging/build.py` builds `Beypilot-<version>-windows-<x64|arm64>.exe`, an
NSIS installer (`packaging/Beypilot.nsi`; NSIS is pinned by SHA-256): the
release client in `bin\` (added to the user's PATH), the python.org Windows
embeddable Python in `brain\python\` (version and SHA-256 pinned in the
script), the brain and its dependencies next to it, `beypilot-brain.cmd`
to start it on loopback, and `beypilot.cmd`, the Start menu entry. Only
`bin\` goes on PATH, so `bin\beypilot-brain.cmd` runs the brain launcher one
folder up: `beypilot-brain.cmd` (arguments pass through, e.g. `--port 8799`)
and `beypilot-windows` both work by name in a new terminal (public #1105).

- **For one user, without administrator rights.** It installs into
  `%LOCALAPPDATA%\Programs\Beypilot`, always the same folder, and starts
  nothing. With `/S` it shows no window and asks nothing. The exit code is 0
  only when Beypilot is completely installed.
- **Updates.** The new version is unpacked next to the old one first. When
  Beypilot or its brain is running, the installer says which one to close (with
  `/S` it ends with code 1) and the old version stays as it is. SoluxHub finds
  the installed version in the registry key
  `HKEY_CURRENT_USER\Software\SoluxHub\Apps\com.devsolux.beypilot` (`Program`
  and `Version`), which the installer writes last and the uninstaller deletes.

- **Started by hand.** `beypilot-windows` run from a terminal, without
  `--fake`, starts the bundled brain itself when nothing listens at `--brain`
  (public #1213: it used to stop at "connection refused"). It finds the brain
  one folder above its own `bin\` (`brain\python\python.exe`), runs it the
  way `beypilot-brain.cmd` does on the `--brain` port, waits up to a minute
  for it to listen, prints its notes (a missing model key, for one), and
  stops it when the run ends; the brain also exits when the client's pipe to
  it closes. If the brain exits before it listens, never listens, or dies
  during the run, the error ends with the brain's own output, one `brain:`
  line each. `--fake` never starts one (it is the Start menu entry's check),
  and a client outside an install adds how to start a brain to "cannot reach
  the brain".

- **The brain proves it is ours.** A brain the client or the Start menu entry
  starts gets a fresh 32-byte owner token in `BEYPILOT_OWNER_TOKEN` (the
  entry makes it with the bundled Python). Every client run sends a fresh
  nonce and HMAC-SHA256(token, "beypilot owner app\n" + nonce) in
  `session.create` and needs HMAC-SHA256(token, "beypilot owner brain\n" +
  nonce) back in `session.created`: the Mac app's handshake. Until then the
  client acts on nothing the brain sends (no command, element table or
  confirmation reply), and without it the run stops with "brain not
  verified" before any frame. The token never crosses the socket. If another
  program (not a Beypilot brain) holds the asked port, the client starts its
  brain on the next free one, up to 10 ports on. A Beypilot brain this
  launch did not start (one started by hand with `beypilot-brain.cmd`, or
  another account's) cannot prove itself, so the run stops before anything
  is shared and says how to close it. To use a brain you started yourself,
  name it: `beypilot-windows --brain ws://127.0.0.1:8765/v1/session ...`; the
  run then prints "brain not verified: this launch did not start the brain".

- **A second launch.** A brain started with a token serves only the
  Beypilot that started it. A second Start menu launch, or
  `beypilot-windows` in a terminal, while that brain runs is refused by
  it: the client says "another Beypilot is running ... Close that Beypilot
  first (on Windows, the "Beypilot brain" window on the taskbar)" and exits
  3, and the Start menu entry prints "Beypilot is already running" at once
  instead of waiting a minute for a second brain that cannot get the port.
  If the first launch's brain window was closed, `beypilot-windows` starts
  its own brain with a fresh token.

- **Keys and hosted services.** The brain the client or the Start menu entry
  starts keeps the keys set in the shell (that is where the planner's key
  lives on Windows), but runs with `serve --only-named-hosted`: the safety
  check and speech-to-text use a hosted model only when you named one
  (`decider` / `stt` in the brain's config file, `BEYPILOT_DECIDER` /
  `BEYPILOT_STT`, or `--decider` / `--stt` to `beypilot-brain.cmd`).
  Otherwise the safety check is the offline `local` checker and push to talk
  is off, even with `OPENAI_API_KEY` set, and the brain prints a `note:`
  saying so (public #1250). Every run then prints which hosted services the
  brain sends the screen, text or audio to, from its `session.created`, for
  example `hosted services the brain sends screen, text or audio to:
  Anthropic (planner)`. A self-hosted server is named when its address is
  not loopback: `BEYPILOT_<VENDOR>_BASE_URL` in this shell, else
  `[base_urls]` in `%USERPROFILE%\.config\beypilot\config.toml`, as the
  brain reads them. An OpenAI-compatible server without an address, or an
  address this client cannot read in that file, is named as "set in the
  brain's config". An Ollama `cloud` model names Ollama Cloud (ollama.com).
  `beypilot-brain.cmd` run by hand does not add the flag.

- **What a user sees.** The installer shows the license, its progress and a
  last page that says where Beypilot was installed and that it is in the
  Start menu. The Start menu entry "Beypilot" runs `beypilot.cmd`. It first says that the
  Windows preview plans each task and shows what it would do, and does not
  click or type yet. It starts the brain in its own minimized window through
  `beypilot-brain.cmd`; if a brain it did not start already answers, it says
  so and stops without sharing anything. It waits up to a
  minute for the connection check to pass (`beypilot-windows --fake` with no
  task: fake backends, so the check installs no input hooks and captures no
  screen), then asks for tasks and runs each one with `beypilot-windows` in
  dry-run. `cmd.exe` runs both launchers, so no new program ships for them;
  the build writes them with CRLF line ends. Installed apps in Windows
  Settings lists Beypilot and removes it.
- **No Visual C++ runtime needed.** The client links the C runtime in
  (`+crt-static`): a clean Windows has no Visual C++ runtime. Build machines
  have it, so the build checks the client's imports
  instead.
- **Install check.** `packaging/check.py installer <file> <version>` runs on
  GitHub's Windows runners, never on a computer where Beypilot is installed. It
  installs silently and checks the exit code, the folder, both registry values,
  the entry in Installed apps, the Start menu entry and the user's PATH; that
  the installed brain imports and both programs say the version; that an
  update over a running Beypilot fails and changes nothing; that an update of a
  closed one works; and that uninstalling leaves nothing behind.

- **Signed Python.** Windows Smart App Control, which runs only signed or
  reputable code, blocked the unsigned `_asyncio.pyd` and `_overlapped.pyd` of
  the earlier standalone CPython, so the brain could not start (public #810).
  python.org's embeddable Python is signed, and the build fails unless every
  `.exe`, `.dll` and `.pyd` in it has a valid signature from an exact,
  expected signer, matched by certificate thumbprint and common name: the
  Python Software Foundation for everything except `vcruntime140.dll` and
  `vcruntime140_1.dll`, which are Microsoft's: their own signature ("Microsoft
  Windows Software Compatibility Publisher"), or the Windows system catalog's
  ("Microsoft Windows"), which Windows can report instead because it ships the
  same DLLs. The SHA-256 pin on the archive fixes the files themselves. A
  failed check lists every file that did not match.
- **Hash-locked dependencies,** as the macOS DMG does: every dependency is an
  exact pin in `pyproject.toml` (with `pywin32`, mcp's Windows-only
  dependency, under a `sys_platform == 'win32'` marker), installed from
  `scripts/brain-lock-windows.txt` (`python3 scripts/dmg_brain.py lock`
  regenerates it with `uv pip compile --python-platform x86_64-pc-windows-msvc
  --generate-hashes`) with `--require-hashes --no-deps`, wheels only, from
  PyPI only, with `PIP_CONFIG_FILE` set to the null device and no `PIP_*`
  variable from the build machine. The build fails if the lock and the pins
  differ or if pip installed anything that is not an exact pin. The embeddable
  Python has no pip, so a host Python of the same minor version installs into
  its `Lib\site-packages` through a throwaway build venv, and the brain itself
  is built offline (`--no-build-isolation --no-index`) with the locked
  setuptools.
- **Only what the brain runs,** as the macOS DMG does (`PRUNE_SITE` in
  `scripts/dmg_brain.py`). setuptools is left out after the build: its
  unsigned launchers would ship, and its `distutils-precedence.pth` would run
  at every brain start. Of pywin32 only what mcp imports stays: `pywintypes`,
  `win32api`, `win32con` and `win32job` (with `_win32sysloader` and the
  pywintypes DLL). Pythonwin, COM, ISAPI, the service host, the demos, tests,
  headers and the other extension modules are left out. The build, and the
  install check on the installed copy, import these modules and fail if they
  do not load.
- **Signatures.** With the Azure values set (CONTRIBUTING.md, "Checks and
  releases"), the workflow signs the client, the compiled parts of dependency
  wheels that have no signature of their own (cffi, cryptography, msgpack,
  pillow, pydantic-core, pywin32, rpds-py, websockets), the uninstaller and the
  installer. Without them these stay unsigned, and Smart App Control judges
  them by reputation. `out\<arch>\unsigned.txt` lists them.
- **Isolated brain:** `beypilot-brain.cmd` runs `python.exe -I -B`, so user
  site-packages, `PYTHONPATH` and `PYTHONUSERBASE` cannot load code into it.
- **No build-machine paths:** the client is built with `--remap-path-prefix`
  for the checkout and the cargo home, pip installs with `--no-compile`,
  `direct_url.json` and the console-script launchers are removed, byte-code is
  compiled once with
  `python -B -m compileall -f -s <stage> -p brain\python --invalidation-mode unchecked-hash`,
  and the build fails if any staged file still names the checkout, the stage
  folder or the cargo home.

It builds a file; it does not sign, upload or publish. On Windows, with the
pinned Rust toolchain, PowerShell 7 and the Python version named in the script
as the host:

```
python clients/windows/packaging/build.py stage --arch x64
python clients/windows/packaging/build.py installer --arch x64
```
