# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-26

First release. **Changed**, **Removed** and **Fixed** compare with the development version of 18 December 2026.

### Added

- Mac app in the menu bar (macOS 14 or later on Apple silicon), with previews for Windows (x64 installer) and Linux (x86_64 AppImage, X11 and Wayland).
- Four modes: Dry-run, Guide, Background and Drive. Setup, the Demo model and the command line start in Dry-run; Drive must be allowed in Settings first.
- Instant commands that run without a model: scrolling, switching tabs, zooming, typing quoted text, and on Mac opening apps, folders and sites.
- Your choice of model: OpenAI, Anthropic, Google Gemini, OpenRouter or DeepSeek with your own API key, a ChatGPT plan through the Codex command-line tool, a local model in Ollama, or the scripted Demo with no account.
- Voice input in German by default, plus Turkish, English, Spanish, French, Italian and other languages, with speech models that run on your computer (Parakeet, Canary, Whisper).
- Spoken replies with the Mac system voice or the OpenAI voice.
- Live mode (preview) for a continuous conversation, with Google Gemini Live by default.
- Notes for one app, sent with tasks for that app.
- Safety checks on your computer for every proposed action: Esc twice to stop, confirmations before sending, deleting, paying or entering credentials, password-field masking on Mac, Private mode, and a consent screen that names every service before your screen is shared.
- The `beypilot` command line (`run`, `serve`, `doctor`) and an MCP server (`beypilot mcp`) that lets other agents request screenshots, start tasks and send commands.
- The Mac app speaks English, German, Turkish, Spanish, French and Arabic, with a right-to-left layout for Arabic. It follows the preferred languages of your Mac, and falls back to English. **Settings → General → Language** sets one language; a change applies at once. This is separate from the language you speak to Beypilot in.
- `make bench-everyday` runs the everyday requests bench: ten spoken requests on the first try, with a stub model and a simulated Mac, offline. It prints the score and fails when a result changes from the recorded one. What each case checks is in `tests/bench/everyday_requests/README.md`.
- SoluxHub installs Beypilot and its updates on Mac, Windows and Linux. Each release has the files it takes, and a Sigstore bundle for every file and for `SHA256SUMS`.
- Windows on ARM computers: `Beypilot-<version>-windows-arm64.exe`.
- Linux on ARM computers: `Beypilot-<version>-linux-aarch64.AppImage`.
- `beypilot-windows --version` and `beypilot-linux --version` print the version.

### Changed

- The Mac app has a calmer, more native look. Orange means "act here" and nothing else, finished steps are green, and buttons, switches and window bars are the system's own. The microphone is the one strong element of the menu-bar box, each destination is offered once, and a button sends what you typed.
- Mac: **Settings** shows every setting once, names the open page in its title bar and opens where you left it. **Models** has three parts: the model, the API keys, and the connection, with a sentence that says what the brain is.
- Release files have the version in their name, for example `Beypilot-<version>-macos-aarch64.dmg`, so there is no fixed download link any more. The install script reads the newest version from `SHA256SUMS`.
- Windows: the installer is now an `.exe`. It installs Beypilot for the current user only, without administrator rights, and asks you to close Beypilot before it replaces a running copy.
- Linux: the AppImage needs no FUSE library and brings its own PipeWire library, which it uses where the system has none.
- Background mode: after opening an app, the model is told to type or press keys for it straight away, without clicking first. A click in the window in front would send the keys to that app instead.
- The copyright notice is now `Copyright (c) DevSolux (www.devsolux.com)`, in the license, the Mac app's About page, the README and the website. The license is still MIT.
- Dependencies are up to date: MCP SDK 2.4.1, Starlette 1.11.2, sse-starlette 4.0.2, python-multipart 0.0.37, protobuf 7.37.1, Pygments 2.21.1 and fancy-regex 0.22.0. The Mac app and the Linux AppImage carry a newer build of Python 3.13.18.
- `BEYPILOT_*` settings that are on or off accept `1`, `true`, `yes`, `on`, `0`, `false`, `no` and `off`. Anything else stops with an error that names the variable; before, it was read as off, which could turn confirmations off.

### Removed

- The Windows `.msi` installer, replaced by the `.exe`.
- The update check: "Check for Updates…" in the menu, "Check for updates once a day" in Settings, and the command `beypilot update`. Beypilot no longer looks for new versions itself.

### Fixed

- Mac: **Stop** stays in sight during a long task. It could scroll out of the menu-bar box with the steps.
- Mac: grey, amber, green and red words and the labels on orange buttons were hard to read, down to a contrast of 2:1. Beypilot's own text colours now have at least 4.5:1 on the app's backgrounds, and 7:1 with Increase Contrast.
- Mac: **History** was cut off at both edges. It fits its window, and the window can be resized.
- Building from source uses Python 3.13, the one the downloads bring, when the Mac has it. `make app` took the newest that fits, so it could move a checkout to 3.14.
- Mac: setup no longer has an empty strip below its buttons.
- Mac: Command-comma opens Settings, Command-W closes a window and Command-M minimizes it. These keys did nothing.
- Windows: the check that refuses dangerous commands now reads what cmd would run. It sees through `set` and `call`, delayed `!variables!`, `%VAR:~start,length%` and `%VAR:old=new%`, `%COMSPEC%` and other standard Windows variables, encoded PowerShell launches kept in variables, `for` loops, and a `/c` glued to the command (`cmd /cdel`). Both the Python gate and the Rust gate do this. Text that would grow too long to check is refused.
- Mac: the app no longer stops responding for up to two seconds after a Background open of an app that is still starting. The state report waited for that app on the main thread.
- The Mac app and the Linux AppImage carry the full license text as a file of their own, as the Windows installer already did.
- Privacy: Live no longer sends a screenshot to a Google model to find a target just because a Google key is set. Google must already be your planner or Live provider, or you must set `grounder`.
- Privacy: `--exclude-app` no longer falls back to a capture that shows the excluded app, and an excluded app opened during a session is hidden from the next frame.
- Privacy: OpenAI-style servers on this computer are always reached directly. A system proxy could receive the key and the screenshot.
- `beypilot doctor --ping` could print an API key that ended in a line break. Spaces and line breaks around a key are now dropped.
- Stop ends a pointer server run at once. One more queued click could be sent, and Stop could wait 10 seconds.
- A mode chosen for one task over MCP is for that task only. A Dry-run preview left your next request in Dry-run.
- `beypilot mcp` finds the Mac app when port 8765 is taken, and its stop says so when there was nothing to stop. It also accepts long text in scripts such as Japanese.
- Private mode: Insert checks that the shared app is in front even when the Mac reports no front app.
- Safety: "Don't Save" and "Discard Changes", and the Shut Down, Restart, Log Out and Lock Screen menu items, now ask first in German, Turkish, English, Spanish, French and Italian. They ask with confirmations off too, like Quit.
- Safety: Control+M and Control+J ask like Return when a typed line is waiting.
- Safety: more spellings of commands that wipe files or disks are refused: `rm -r -f`, `rm --recursive --force`, `dd` in any order, more of `diskutil`, and on Windows commands after `if` and `else`, `cipher /w:folder`, `kill -Name`, `$x = Remove-Item` and a download piped into `cmd`. Both the Python gate and the Rust gate do this, and the Rust gate now also asks before typing a `javascript:` address.
- `open "photos.zip"` opens the file, not a website. The same goes for `.mov` and `.py`.
- Safety: a decision service that answers with nothing usable, such as a refusal, makes Beypilot ask you first.
- Safety: buttons that send, delete, pay or sign in are recognized offline in Turkish, Italian, Dutch, Polish and Ukrainian too, and so is a spoken stop.
- Safety: the terminal question and log show control characters instead of obeying them, so a command cannot redraw the question.
- A reply that a provider ends early (a content filter, a server error, an interrupted ChatGPT turn) no longer runs its half-written last line. OpenAI replies cut at the token limit keep their finished lines.
- Text with Unicode line separators no longer breaks a model's reply, and two ChatGPT messages in one turn no longer run together.
- Live: the microphone keeps working after Live reconnects.
- `docs/install.sh` says when a download failed instead of reporting a wrong checksum.
- Mac: when a display is moved, resized or unplugged while your screen is shared, no frame goes out until password masking and click positions match the new arrangement. Capture that ends by itself starts again; Stop Sharing in the menu bar stays stopped.
- Mac: Private mode with no app picked shares nothing and clicks nothing. It behaved like the whole screen.
- Mac: a button or Return is no longer pressed a second time when the app is slow to answer.
- Mac: Esc twice takes effect at once while an app is opening, and quitting no longer waits for a brain that is still starting.
- Mac: Live's voice comes back after you switch headphones or speakers, and "Let the model see Beypilot" applies to the open session.
- Mac: a brain address on `ws://[::1]` works with "Start the brain automatically". Push to talk with the Mac's own speech recognition gives up after a minute without an answer.
- Windows: a double-click in Background is a real double-click. Drags in Background are refused with a message, because they could not work there.
- The Windows installer and the Linux AppImage build in folders with a space in the path.

[Unreleased]: https://github.com/devsolux/beypilot/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/devsolux/beypilot/releases/tag/v1.0.0
