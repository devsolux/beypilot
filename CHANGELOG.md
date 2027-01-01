# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2027-01-01

First release.

### Added

- Mac app in the menu bar, for macOS 14 or later on Apple silicon. It speaks English, German, Turkish, Spanish, French and Arabic.
- Previews for Windows (x64 and ARM64) and Linux (x86_64 and aarch64, X11 and Wayland).
- Four modes: Dry-run shows what Beypilot would do, Guide points and explains, Background acts in an app without moving your pointer, and Drive uses your pointer and keyboard. Setup, the Demo model and the command line start in Dry-run; Drive must be allowed in Settings first. The Windows and Linux previews have no Drive mode yet.
- Instant commands that run without a model: scrolling, switching tabs, zooming, typing quoted text, and on Mac opening apps, folders and sites.
- Your choice of model: OpenAI, Anthropic, Google Gemini, OpenRouter or DeepSeek with your own API key, a ChatGPT plan through the Codex command-line tool, a local model in Ollama, or the scripted Demo with no account. An Ollama model that runs in Ollama's cloud is shown as an online service, not as local.
- Voice input in German by default, plus Turkish, English, Spanish, French, Italian and other languages, with speech models that run on your computer (Parakeet, Canary, Whisper). One recording can last up to two minutes.
- Spoken replies with the Mac system voice or the OpenAI voice.
- Live mode (preview) for a continuous conversation, with Google Gemini Live by default.
- Notes for one app, sent with tasks for that app.
- Esc twice stops Beypilot, on Mac also in the middle of typing or a drag. On Linux with Wayland, your desktop's stop shortcut does the same.
- Safety checks on your computer for every proposed action: confirmations before sending, deleting, paying or entering credentials, and always before closing a window, quitting an app or dropping unsaved changes. Password fields are masked on Mac, and Private mode shares one app only.
- About Beypilot in the Mac app's menu shows the version and what is new in it, from the app itself and without a connection.
- A consent screen that names every service before your screen is shared. Beypilot sends no telemetry.
- The `beypilot` command line (`run`, `serve`, `doctor`) and an MCP server (`beypilot mcp`) that lets other agents request screenshots, start tasks and send commands.

[1.0.0]: https://github.com/devsolux/beypilot/releases/tag/v1.0.0
