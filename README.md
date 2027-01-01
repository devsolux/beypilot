<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/beypilot-icon-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/beypilot-icon-light.png">
    <img src="docs/assets/beypilot-icon-light.png" alt="" width="128" height="128">
  </picture>
  <br>
  Beypilot
</h1>

<p align="center">
  <strong>Control your apps by speaking or typing.</strong>
</p>

<p align="center">
  <a href="#install">Download</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#modes">Modes</a> ·
  <a href="#voice">Voice</a> ·
  <a href="#what-leaves-your-computer">Privacy</a> ·
  <a href="#faq">Help</a> ·
  <a href="#command-line">Command line</a> ·
  <a href="https://devsolux.github.io/beypilot/">Website</a>
</p>

Beypilot is an open-source desktop assistant for Mac, with previews for Windows and Linux. It can read your screen, show you where to click and carry out tasks in your apps. You choose the AI model, including models that run on your own computer.

Try asking **“How do I save this document as a PDF?”** In Guide mode, Beypilot can point to the right menu and walk you through the steps. In Dry-run, you can preview what Beypilot would do before letting it act.

> **To stop Beypilot, press Esc twice within one second.** On Linux with Wayland, use the stop shortcut shown by your desktop, usually **Super + Esc**.

## Install

Choose the download for your computer. Each package includes everything you need to try the demo.

| Platform | Download | Requirements |
| --- | --- | --- |
| [Mac](#macos) | [`…-macos-aarch64.dmg`](https://github.com/devsolux/beypilot/releases/latest) | macOS 14 or later on Apple silicon |
| [Windows preview](#windows-preview) | [`…-windows-x64.exe` or `…-windows-arm64.exe`](https://github.com/devsolux/beypilot/releases/latest) | Windows 10 or later, x64 or ARM64 |
| [Linux preview](#linux-preview) | [`…-linux-x86_64.AppImage` or `…-linux-aarch64.AppImage`](https://github.com/devsolux/beypilot/releases/latest) | glibc 2.39 or later (Ubuntu 24.04, Debian 13, Fedora 40, RHEL 10), X11 or Wayland |

The [release page](https://github.com/devsolux/beypilot/releases/latest) has all of them. A file is named `Beypilot-<version>-<system>-<processor>`, and `SHA256SUMS` lists their checksums. Every release has a [Sigstore](https://www.sigstore.dev) bundle for each file. The Mac app has no Apple Developer ID signature yet, and the Windows installer is unsigned.

**Updates:** Download the new version from the release page and replace the old one. Beypilot itself never looks for updates. SoluxHub, the DevSolux launcher, also installs and updates Beypilot on Mac, Windows and Linux, but it is not publicly available yet.

### macOS

1. Open the downloaded DMG and drag **Beypilot** into **Applications**.
2. Open **Beypilot** from Applications. If macOS blocks it, check that you downloaded it from the project’s release page. If you trust the download, go to **System Settings → Privacy & Security** and choose **Open Anyway**.
3. On the first screen, select **See it work first**. Beypilot previews “scroll down” without capturing your screen, asking for permissions, using an AI service or moving the page.

Continue with the [Mac quick start](#quick-start) when you’re ready to try your own request.

### Windows preview

Run the installer. It needs no administrator rights and installs Beypilot for your account only. If SmartScreen warns, check that the file comes from the project’s release page, then choose **More info → Run anyway**. Open **Beypilot** from the Start menu. A terminal window opens. Type a request such as `scroll down` and press **Enter**. The Start menu version shows you the plan and leaves your apps unchanged.

Read the list of services before agreeing to share your screen. For a test with a simulated screen, use the [offline demo](#offline-demo). See the [Windows guide](clients/windows/README.md) for command-line options.

### Linux preview

Open a terminal in the folder where you saved the AppImage. Give it a short name, make it executable and check the connection. It needs no other packages, not even FUSE.

```bash
mv Beypilot-*-linux-*.AppImage Beypilot.AppImage
chmod +x Beypilot.AppImage
./Beypilot.AppImage
```

With no request, the AppImage checks the connection and exits without sharing your screen. Try the [offline demo](#offline-demo) first, or use the following command to preview a request on your real screen. Review any sharing prompts before continuing.

```bash
./Beypilot.AppImage --mode dry-run --text "scroll down"
```

See the [Linux guide](clients/README.md) for PipeWire, screen sharing and keyboard shortcuts.

<details>
<summary>Install from a terminal on Mac or Linux</summary>

The [installer script](docs/install.sh) checks the download against the release’s `SHA256SUMS`. On Mac it clears the quarantine flag on the installed app and opens it. On Linux it installs the AppImage as `~/.local/bin/beypilot`.

```bash
curl -fsSL https://devsolux.github.io/beypilot/install.sh | sh
```

</details>

### Offline demo

<details>
<summary>Try Beypilot on Windows or Linux without sharing your screen or using an API key</summary>

On Windows and Linux, you can try a scripted task with a simulated screen. You need two terminals and no other Beypilot session running. On Windows, open new terminals after installing. On Linux, open both in the folder with the AppImage.

1. In the first terminal, start the **brain**, the part of Beypilot that plans tasks. Use the command for your system.

   **Windows**

   ```powershell
   beypilot-brain.cmd --provider fake:demo --decider local
   ```

   **Linux**

   ```bash
   ./Beypilot.AppImage brain --provider fake:demo --decider local
   ```

2. Wait for `brain listening` and check that it says `provider=fake:demo`. In the second terminal, run the matching command.

   **Windows**

   ```powershell
   beypilot-windows --fake --mode dry-run --text hi
   ```

   **Linux**

   ```bash
   ./Beypilot.AppImage client --fake --mode dry-run --text hi
   ```

3. Look for `ok=true` and a dry-run message. Press **Ctrl + C** in the first terminal to stop the brain.

</details>

## Quick start

### Your first request on Mac

> **Dry-run prevents clicks and typing.** A dry run on your real screen can still send screenshots and text to the services you selected. The **See it work first** preview and the simulated [offline demo](#offline-demo) skip real screen capture.

1. **Choose a model.** The model interprets your request and plans the steps. Choose **Demo** for a scripted preview without an account. For your own tasks, use [ChatGPT, an API key or a local model](#models).
2. **Review what you’ll share.** The default includes every visible window on your display. Read the list of services in setup. To limit sharing to one app, choose **Settings → Privacy → Private mode** and select the app before starting a task.
3. **Grant permissions to Beypilot** when prompted. After enabling Screen Recording, choose **Quit & Reopen**. See [Mac permissions](#the-macos-app) for what each one does.
4. **Preview an action.** Open a long page, click the Beypilot icon in the menu bar and select **Dry-run**. Type `scroll down` and press **Return**. Beypilot shows the planned scroll. The page stays in place.
5. **Try the same request in Background** when you’re comfortable with the preview. With a real model selected, the page should now scroll while your pointer stays in place.

To speak, hold **Control + Space** and release it when you finish. If you use multiple keyboard layouts, try **Control + Shift + Space**. The menu shows your shortcut below the text box. Speech recognition starts in German. Change it under **Settings → Voice → Language** or choose **Detect automatically**.

## Modes

On Mac, choose a mode from the menu bar. **Background** is the Mac app’s default for regular use. Setup and the Demo model use Dry-run. The command line starts in Dry-run.

| Mode | What happens | When to use it |
| --- | --- | --- |
| **Dry-run** | Beypilot shows what it would do. Your apps stay unchanged. | Check a request before letting it run. |
| **Guide** | Beypilot points, draws and explains. You do the clicking and typing. | Learn how to use an unfamiliar app. |
| **Background** | Beypilot acts in the target app without moving your pointer. | Keep working in another window. |
| **Drive** | Beypilot moves your pointer and uses your keyboard. | Work with controls that need direct input. |

Drive requires **Settings → Safety → Allow Drive mode**. Moving the mouse or typing interrupts Drive and Dry-run. In Background you can keep using other apps. On Windows and Linux, Background requires `--private APP` to identify the app Beypilot can control.

### Instant commands

Beypilot recognizes common requests without asking an AI model to plan them. Voice transcription and safety checks still follow your settings.

| Try typing | What happens in Background or Drive |
| --- | --- |
| `scroll down`, then `a little more` | Scrolls again by half the distance if you ask within 15 seconds. |
| `next tab` or `previous tab` | Switches browser tabs. |
| `zoom in` or `zoom out` | Changes the zoom level. |
| `type "See you at five"` | Enters the quoted words in the active field. |
| `open Safari` or `open the Downloads folder` | Opens an app or folder on Mac. |
| `open example.com` | Opens the site in the default browser on Mac. |

## Safety

Every proposed action passes a safety check on your computer. Models can still misunderstand a request. Preview unfamiliar tasks and keep an eye on changes.

- **Stop a task** by pressing **Esc twice within one second**. Beypilot releases held keys and buttons. On Wayland, use the stop shortcut your desktop assigned.
- **Review confirmations.** By default, the Mac app asks before sending messages, deleting items, making purchases or payments, or entering credentials. Choose **Now** to proceed. To skip the action, choose **Cancel** or let the countdown expire.
- **Check your settings.** You can change these prompts under **Settings → Safety**. Quitting an app, closing a window or tab, leaving without saving, and shutting down, restarting, logging out or locking the computer always require confirmation.
- **Adjust pointer sensitivity** under **Settings → Safety → Pointer tolerance → Assistive** if a head pointer, gamepad or other device drifts. Deliberate movements, clicks and keystrokes still interrupt Drive and Dry-run.

## What leaves your computer

The Mac app names the services that receive your data before it shares your screen. Check the menu bar to see where data goes during a task. On Windows and Linux, the terminal lists the services and asks for consent before the first real screen image. It remembers your choice and asks again for a new recipient.

**Whole screen** includes every visible window on the display in use. **Private mode** limits capture to the selected app. On Mac, Beypilot blacks out the rest of the display and stops sharing if the app is unavailable. With no app picked, it shares nothing. The selected app’s contents can still go to an online service.

| Feature | What the service can receive |
| --- | --- |
| Task planning | Your model provider receives the request, a recent screenshot, text and controls from the app, and any relevant app notes. With Memory on, recent tasks and stated preferences can also be included. A service such as OpenRouter forwards requests to the model provider. |
| Safety and progress checks | A separate decision service can receive the task, proposed action and screenshot. On Mac, a saved OpenAI key can enable these checks even with a local planner. |
| Push to talk | The speech service receives your audio and language setting. Local speech recognition keeps the audio on your computer. The transcript still goes to the planner when needed. |
| Spoken replies | The Mac system voice runs locally. If you choose the OpenAI voice, OpenAI receives the reply text. |
| Live mode | The Live provider receives a continuous microphone stream and screen images while Live is on. To find a target it cannot find by name, Live can also send a screenshot to a second model (`grounder`, a Google model by default). The default is used only when Google is already your planner or Live provider; any other choice needs you to set `grounder`. |
| Optional integrations | A [pointer server](#pointer-lane) receives the instruction and target app images. A connected [MCP client](#use-it-from-other-agents-mcp) can request screenshots and task details. |

**To keep tasks on your computer**, use a model running on this device, local safety checks, and either typed requests or local speech recognition. Keep Live off, use the system voice and check the recipients before you begin. Choosing a local planner alone can leave other online services enabled. An Ollama model whose tag is `cloud` or ends in `-cloud` runs on ollama.com, not on your computer.

**Passwords and sensitive information.** Beypilot skips secure field values when reading app controls. The Mac app masks detected password fields and withholds images if it cannot verify the focused field. Protection is limited for custom controls, Chromium browsers and fields outside the current focus. The Python `beypilot run` command lacks this masking. Close sensitive windows before sharing.

**Local records.** Beypilot sends no telemetry. Files in `runs/` can contain prompts, typed text and model replies as well as timings. Keep them private. See [SECURITY.md](SECURITY.md) for the full safeguards, limitations and private reporting process.

## The macOS app

Beypilot lives in the menu bar. Click its icon to type a request, change modes or open Settings. You can change the talk shortcut in **Settings → Shortcuts**. Control-click the icon and choose **About Beypilot** to see the version and what is new in it.

The app is available in English, German, Turkish, Spanish, French and Arabic. It follows the preferred languages of your Mac and uses English when it has none of them. To choose one yourself, open **Settings → General → Language**. This does not change the language you speak to Beypilot in, which is under [Voice](#language).

In **System Settings → Privacy & Security**, grant permissions to **Beypilot** itself, even if a coding assistant or terminal installed it for you.

| Permission | Why Beypilot needs it |
| --- | --- |
| Screen Recording | See the display or app you choose to share. Quit and reopen Beypilot after enabling it. |
| Accessibility | Read controls, press buttons, enter text and detect when you take over. |
| Microphone | Hear you while you hold the talk shortcut or use Live mode. |
| Input Monitoring | Detect your input if macOS requires this extra permission. Grant it only if prompted. |

### Notes for one app

Under **Settings → Privacy → Notes for one app**, add instructions such as “Sign emails with ‘Best, Sam’” for Mail. Beypilot includes them when that app is the target or in front. Notes cannot disable confirmations.

You can save five notes per app for up to ten apps. They live in `~/.beypilot/app-notes.json`. Set `app_notes = false` in the [configuration file](#configuration) to stop sending them.

## Models

| If you want to… | Choose this option on Mac |
| --- | --- |
| Try a scripted preview without an account | **Demo**. It always runs in Dry-run. |
| Use your ChatGPT plan | **Settings → Models → Use my ChatGPT plan**. Sign in through the Codex command-line tool. No separate API key is required. |
| Use an online AI service | Select OpenAI, Anthropic, Google Gemini, OpenRouter or DeepSeek. Enter the API key from your provider. Usage charges may apply. |
| Run a model on your Mac | Choose **Local** and run a model that understands images in Ollama. Follow the app’s instructions to download the model. |

An API key gives Beypilot access to your provider account. Keep it private. The Mac app stores keys in your login Keychain and passes the required keys to the brain it starts. A brain you start yourself reads its own environment.

## Voice

### Language

Beypilot listens for German (`de`) by default. In **Settings → Voice → Language**, select German, Turkish, English, Spanish, French, Italian or another supported language. **Detect automatically** uses your speech to identify the language. When a model requires a specific language, Beypilot tries your system preferences and falls back to English.

Replies appear on screen. Enable **Settings → Voice → Speak replies** to hear them. The system voice works locally. The optional OpenAI voice sends reply text to OpenAI. Press **Esc** once or use the talk shortcut to stop playback.

### Speech models on your computer

To keep microphone audio on your computer, download and select a speech model in **Settings → Voice**. After the download, transcription works offline. You can still use an online planner for the resulting text.

| Model | Download | Language support |
| --- | --- | --- |
| Parakeet `parakeet:v3` | 670 MB | 25 European languages |
| Canary `canary:180m-flash` | 580 MB | German, English, French and Spanish |
| Whisper `whisper:small` | 250 MB | 99 languages |
| Whisper `whisper:turbo` | 1.1 GB | 99 languages |

Beypilot checks downloads from Hugging Face against expected SHA-256 checksums. The Mac download includes the speech engine. For source builds, use Python 3.13 or 3.14 with the `local-stt` extra.

For online transcription, the default is OpenAI. When DeepSeek is the planner and there’s no OpenAI key, the Mac app and `beypilot serve` can use DeepSeek for speech. The command line also supports Gemini. For a local Whisper server, see [Voice that stays on your Mac](#voice-that-stays-on-your-mac).

### Live mode (preview)

Turn on **Live** in the Mac menu to have a conversation without holding the talk shortcut. While Live is on, the selected service receives continuous microphone audio and updated screen images, about one image per second while you speak. Private mode still limits the visible area. Live stays off when you select local transcription.

Live can start working while you’re speaking. The same safety checks and stop shortcut apply. The default service is Google Gemini Live. Support for OpenAI Realtime is experimental.

The command-line option `beypilot run --live` has a different purpose. It allows real mouse and keyboard input for that run.

## FAQ

**I tried the demo. Why didn’t anything move?**

The demo only shows a plan. To let Beypilot act on Mac, select a real model and choose Background or Drive. Guide and Dry-run leave the controls to you.

**Why can’t Beypilot see my app?**

Check Screen Recording and Accessibility for Beypilot, then quit and reopen it. In Private mode, select the app you want to share, keep its window visible on the current desktop and reconnect. If Beypilot pauses over a password field, move focus to a regular control.

**Why is an online service listed when I chose Local?**

Speech, safety checks and spoken replies have separate settings. Check the recipients in the menu bar and review [what leaves your computer](#what-leaves-your-computer).

**Why does the talk shortcut switch my keyboard layout?**

Try **Control + Shift + Space** or set a different shortcut under **Settings → Shortcuts**. You can also type in the menu bar.

<a id="intel-mac"></a>

**Can I use Beypilot on an Intel Mac?**

The Mac download requires Apple silicon. Intel Macs are unsupported. To check your Mac, open **Apple menu → About This Mac** and look for the chip name.

**What does “cannot find the brain” mean?**

The app couldn’t start the service that plans tasks. If you built from source, run `make app` in the project folder, then click **Retry**. Run `make doctor` to see which permissions or settings are missing.

## How it works

The app captures changes on your screen and sends them to the brain running on your computer. The brain recognizes simple commands directly. For other tasks, it asks the planner for steps. A separate decision model can check whether a step worked or needs review.

As each step arrives, Beypilot checks the action against its safety rules and the current mode. It can start the first approved step while the planner is still preparing the next one.

For performance measurements, see [BENCHMARKS.md](BENCHMARKS.md). For the messages exchanged between the app and the brain, see the [protocol guide](protocol/README.md).

## Command line

These instructions are for people who want to build Beypilot, use a terminal or connect other tools. For the packaged Windows and Linux clients, see [Install](#install).

### From source

On Mac, install the Command Line Tools with `xcode-select --install`. You’ll also need Python 3.13 or later, or [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/devsolux/beypilot
cd beypilot
make app
open app/build/Beypilot.app
```

`make app` creates a local signing identity in a dedicated keychain so macOS can recognize the app after rebuilds. Use `make app-adhoc` to skip creating the identity. You may need to grant permissions again after each rebuild.

For the command line alone, run `make brain-only` from the project folder. Both builds put the `beypilot` command in `.venv`. Activate it in each new terminal.

```bash
source .venv/bin/activate
beypilot doctor
```

For `beypilot run` on Mac, grant Screen Recording, Accessibility and Input Monitoring to the terminal you use. `doctor` reports the terminal’s permissions separately from the Mac app’s permissions.

### Preview a task

The following example uses a scripted model and local checks. It requires no API key. **It captures your real screen.** For a simulated screen on Windows or Linux, use the [offline demo](#offline-demo).

```bash
beypilot run --dry-run --provider fake:demo --decider local --text "show me a dry run"
```

For a real model, the example below assumes Ollama is running locally with `qwen3-vl:4b-instruct` installed. Change `--provider` to use another [planner](#configuration).

```bash
beypilot run --dry-run --provider ollama:qwen3-vl:4b-instruct --decider local \
  --text "Find the search field in this window"
```

To allow real input, replace `--dry-run` with `--live` and confirm when prompted. The scripted model only supports Dry-run. On Mac, use `--exclude-app BUNDLE_ID` to hide an app from capture.

<details>
<summary>More commands for voice, notes and diagnostics</summary>

Use `--voice` for the microphone or `--voice-file` for a 16-bit WAV file. These examples use your configured planner. The microphone needs the `voice` extra for a manual Python installation.

```bash
beypilot speech-model install parakeet:v3
beypilot run --dry-run --voice --stt parakeet:v3 --stt-language de
beypilot run --dry-run --voice-file hallo.wav --stt parakeet:v3 --stt-language de
beypilot speech-model remove parakeet:v3
```

For a voice file, exit code `1` means only silence or background speech was detected. Code `3` means transcription or a decision failed and no request was accepted.

```bash
beypilot notes add Mail "Sign emails with 'Best, Sam'"
beypilot notes
beypilot notes remove Mail
beypilot replay runs/
```

Use `beypilot doctor --ping` to send a short test request to each supported provider with a key. This may incur charges. Add `--ping-spec gemini:YOUR_MODEL_ID` to check a single model.

If `beypilot models --provider openrouter` shows `network (cache write failed)`, it fetched the list but couldn’t save it. Check write access to the `catalog` folder under `data_dir`, then retry with `--refresh`.

</details>

### Configuration

Use `~/.config/beypilot/config.toml` for settings that should persist. This example keeps planning and decisions local and uses German for speech. Install the speech model before using it.

```toml
provider = "ollama:qwen3-vl:4b-instruct"
decider = "local"
stt = "parakeet:v3"
stt_language = "de"
```

Restart the brain after changing the file. You can also set `BEYPILOT_STT_LANGUAGE=de` or pass `--stt-language de` for a single run. Use `auto` for language detection.

The command line reads API keys from environment variables at call time. [`.env.example`](.env.example) lists the variable names. To use a different name, pass an option such as `--key-env anthropic=MY_CLAUDE_KEY`. Keep key values out of the configuration file.

<details>
<summary>Planner and decision model reference</summary>

Pass a provider and model ID to `--provider`. For tasks that need screenshots, choose a model that accepts images.

| Provider | Example format |
| --- | --- |
| OpenAI, Anthropic or Google | `openai:<model>`, `anthropic:<model>`, `gemini:<model>` |
| OpenRouter or Vercel AI Gateway | `openrouter:<provider/model>`, `vercel:<provider/model>` |
| DeepSeek | `deepseek:<model>` |
| Local or self-hosted server | `ollama:<model>`, `lmstudio:<model>`, `vllm:<model>`, `openai-compatible:<model>` |
| ChatGPT through a signed-in Codex CLI | `chatgpt:` or `chatgpt:<model>` |
| Real-time and computer-use models | `gemini-live:<model>`, `openai-realtime:<model>`, `gemini-computer-use:<model>` |
| Scripted demo | `fake:demo` |

For Live sessions, set `live_provider` in the user configuration file. Use `gemini-live:<model>` or `openai-realtime:<model>`.

| Decision model | Value for `--decider` |
| --- | --- |
| Offline rules | `local` |
| OpenAI Decisions or Gemini Decision | `openai:gpt-6-luna` or `gemini-decision` |
| A provider that returns structured answers | `structured:<provider>:<model>` |
| TypeSafe directly or through OpenRouter | `jev` or `jev:openrouter:typesafe/jev-1.14` |
| Self-hosted NVIDIA Nemotron | `nemotron` |

Nemotron uses text only. Set `BEYPILOT_NEMOTRON_BASE_URL` to your server, which defaults to `http://127.0.0.1:8000/v1`. Live’s `check` and MCP’s `beypilot_decide` require another decision model.

</details>

<details>
<summary>Run the brain yourself or connect an Ollama gateway</summary>

The Mac app normally starts the brain at `ws://127.0.0.1:8765/v1/session` and stops it when you quit. To manage it yourself, turn off **Start the brain automatically** in Settings and run the following command with your own environment.

```bash
beypilot serve --provider ollama:qwen3-vl:4b-instruct --decider local
```

For an Ollama gateway that requires authentication, set `OLLAMA_API_KEY` in the brain’s environment. Set the address under `[base_urls]` in the user configuration file. Use HTTPS for a remote gateway.

```toml
[base_urls]
ollama = "http://127.0.0.1:12345/v1"
```

The Mac app writes a readiness report to `~/Library/Application Support/Beypilot/readiness.json` and the brain log to `~/Library/Logs/Beypilot/brain.log`. The report lists missing permissions and setup problems without including your requests or key values.

For scripts, `app/build/beypilot-client doctor` checks the Mac client without opening the menu bar app. The headless client sends no microphone audio in Live mode.

</details>

### Voice that stays on your Mac

If you already use a local Whisper server, choose **Settings → Voice → Voice stays on this Mac** or pass `--stt whisper-local`. The server must run on `127.0.0.1` or `::1`. Beypilot sends no API key and follows no redirects for this connection. The transcript can still reach your planner.

<details>
<summary>Build and start a local Whisper server with CMake</summary>

Build the server and download the multilingual model.

```bash
git clone --depth 1 --branch v1.9.5 https://github.com/ggml-org/whisper.cpp
cmake -S whisper.cpp -B whisper.cpp/build -DCMAKE_BUILD_TYPE=Release \
  -DWHISPER_BUILD_SERVER=ON -DWHISPER_SDL2=OFF -DWHISPER_CURL=OFF
cmake --build whisper.cpp/build -j 8 --target whisper-server
curl -L --fail -o whisper.cpp/models/ggml-base.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-base.bin
shasum -a 256 whisper.cpp/models/ggml-base.bin
```

Check that the result matches `60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe` before starting the server.

```bash
whisper.cpp/build/bin/whisper-server --host 127.0.0.1 --port 8178 \
  --inference-path /v1/audio/transcriptions -l auto -m whisper.cpp/models/ggml-base.bin
```

In another terminal, run `beypilot doctor --stt whisper-local --stt-language de` to check the connection. For a different port, set `BEYPILOT_WHISPER_LOCAL_BASE_URL=http://127.0.0.1:PORT/v1`.

</details>

### Pointer lane

The optional Dexter server locates a target for a short instruction such as “Click Apply.” Set `BEYPILOT_POINTER=dexter` and `BEYPILOT_DEXTER_URL=ws://127.0.0.1:8770/ws` for a local server. Run `beypilot doctor` to check the connection.

Dexter receives the instruction and images of the target app. Use a single-app session. For a remote server, use `wss://` or an SSH tunnel and configure `DEXTER_SERVER_KEY` on the server and `BEYPILOT_DEXTER_KEY` in Beypilot. The usual safety checks apply to every proposed action.

## Use it from other agents (MCP)

The Model Context Protocol (MCP) lets other tools request screenshots, start tasks and send commands through Beypilot. **Connect only clients you trust.** With the Mac app connected, tasks can use its current mode, including Background. Ask the client to use `dry-run` for a preview. Without the app, the server can capture the screen itself and runs in Dry-run only.

Start the server with `beypilot mcp` over standard input and output. If a client can’t find `beypilot`, use the full path printed by `command -v beypilot`.

<details>
<summary>Set up Claude Code, Codex, Cursor or local HTTP</summary>

**Claude Code** accepts this terminal command.

```bash
claude mcp add beypilot -- beypilot mcp
```

**Codex** reads the following entry in `~/.codex/config.toml`.

```toml
[mcp_servers.beypilot]
command = "beypilot"
args = ["mcp"]
```

**Cursor** reads this configuration in `.cursor/mcp.json`.

```json
{ "mcpServers": { "beypilot": { "command": "beypilot", "args": ["mcp"] } } }
```

**Local HTTP** requires a bearer token. Set `BEYPILOT_MCP_TOKEN` to a random secret generated with `openssl rand -hex 32`. Start `beypilot mcp --http 127.0.0.1:8766`. Send `Authorization: Bearer <token>` with each request to `http://127.0.0.1:8766/mcp`. Anyone with access to the server and token can see screenshots and request actions.

</details>

<details>
<summary>MCP tools</summary>

| Tool | Purpose |
| --- | --- |
| `beypilot_observe` | Get the latest screenshot, mode and task states. |
| `beypilot_run_task` | Start a task and return its ID. |
| `beypilot_task_status`, `beypilot_tasks` | Check one task or list all tasks. |
| `beypilot_act` | Submit commands for validation and safety checks. |
| `beypilot_decide` | Ask a question about the current screen. |
| `beypilot_point` | Send a mouse instruction to the optional Dexter server. |
| `beypilot_stop` | Stop the current task and cancel pending commands. |
| `beypilot_set_mode` | Change modes while idle. Only the app can grant Drive permission. |

</details>

## Command grammar

The planner writes one command per line. Coordinates refer to screenshot pixels. When the client identifies controls in a single app, `#N` refers to a numbered control. The Mac app checks that the control still matches before acting.

<details>
<summary>Command syntax for developers</summary>

```text
move X Y
click X Y [left|right|middle] [xN]
double X Y
drag X1 Y1 X2 Y2
scroll X Y DX DY
type "text"
press KEY[+KEY]
hold KEY | release KEY
hold mouse [left|right|middle] | release mouse
wait MS
inspect X Y W H
say "short reply"
done "summary"
task add "..." | task activate ID | task done ID | note "..."
point "Click the \"Apply\" button"
press #N | type #N "text" | focus #N
open "Safari" | open "Downloads"
open "https://example.com" | open "mailto:hello@example.com"
point X Y ["label"] | point #N ["label"]
circle X Y R | arrow X1 Y1 X2 Y2 | highlight X Y W H | clear
```

On Mac, `open` accepts localized app names. If several apps match, use the exact filename or bundle identifier. A `mailto:` link opens a draft and accepts only `subject` and `body`. Private mode blocks mail drafts and restricts web links to the shared browser.

</details>

## Roadmap

Planned work includes signed installers, macOS notarization, more model providers, additional MCP tools and more performance measurements across models.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, testing and [how contributions are reviewed](CONTRIBUTING.md#how-we-review-contributions). Tests run offline with simulated screens and input. Run `make test` for Python and Swift and `make test-clients` for Rust.

Report security issues privately using the instructions in [SECURITY.md](SECURITY.md).

## License

Beypilot is available under the [MIT License](LICENSE).

Copyright (c) DevSolux (www.devsolux.com)

The [LICENSE](LICENSE) file holds every copyright notice and the full terms. Dependencies keep their own licenses.
