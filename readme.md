# 🌌 J.A.R.V.I.S — MARK LXXXV (RIO Edition × Mark LVIII)

### The Ultimate Autonomous Desktop & HUD AI System — Engineered by RIO
#### Core Architecture Originally by FatihMakes

> 📺 **[Watch the original setup video on YouTube](https://www.youtube.com/@FatihMakes)**

A real-time voice and vision AI that can hear, see, speak, and autonomously operate your computer — on Windows, macOS, and Linux. Built on the Gemini Live API for native streaming (with full local/third-party provider support), combining **Mark LXXXV (RIO Edition)** autonomy and **Mark LVIII (58)** Living Deck HUD, background tasks, routines, window control, and biometric security.

---

## ✨ Overview

**J.A.R.V.I.S Mark LXXXV × Mark LVIII** merges two complete lines of engineering into one unified desktop assistant:

- **Mark LXXXV (RIO Edition)** brings the 3D Avengers-style golden holographic orb, zero-knowledge encrypted Google Drive memory sync, Okapi BM25 + SQLite hybrid memory, self-healing execution, parallel tool swarms, MCP connected apps, unified biometric/passphrase security gate, clap-wake detection, Telegram Remote Pro, a 36-plugin productivity suite, and a standalone Windows EXE + installer pipeline.
- **Mark LVIII (58)** adds **Living Deck** HUD chrome (`Arc Core`, bottom dock, live `Appearance` overlay, open-window tiles, disk/system gauges), the 3D **Reactor Core** (`gui/reactor.py`), **named window management** (`window_control`) & installed-app semantic matching (`installed_apps`), **checkpointed background tasks & deep research** (`core/tasks/`, `agents/`), a unified **Routines & Quiet Hours** engine (`core/routines/`), **Face Lock + Lock Screen + PIN** (`core/inputlock.py`, `gui/lock_screen.py`), **MET Norway weather** (`core/weather_met.py`), **situational & sensor registries** (`core/situation.py`, `core/sensors.py`), and `locales/` internationalization.
- **Multi-Provider Freedom (Mark LVI)**: Run on Gemini Live by default, or switch in **⚙ → ENGINE & PROVIDERS** to your own local/hosted stack (`faster-whisper` STT + Ollama/LM Studio/OpenAI/Groq/DeepSeek/OpenRouter LLM + `piper-tts` / ElevenLabs / OS TTS) with zero startup cost when unused.
- **Verified Outcomes, Never Guessed**: Desktop tools report what they actually observed (`done`, `unverified`, `failed`, `ask`, `started`) instead of assuming success from a return code.

---

## ⚡ What's Integrated in J.A.R.V.I.S (RIO × Mark LVIII)

### 🛰️ 4-Mode Holographic HUD & Living Deck (`Ctrl+Shift+H`)
Cycle live between four distinct HUD centrepieces using the HUD toggle button or **`Ctrl+Shift+H`**:
1. **`core` — 3D Holographic Energy Orb** ([gui/hud.py](file:///s:/Projects/J.A.R.V.I.S/gui/hud.py)): Avengers-inspired multi-layered golden orb with hollow pupil, inner tick tracks, tangled filaments, ember bokeh particles, sweeping C-shroud brackets, and interactive mouse-drag pitch/yaw.
2. **`face` — Holographic Avatar** ([core/avatar.py](file:///s:/Projects/J.A.R.V.I.S/core/avatar.py), [core/viseme.py](file:///s:/Projects/J.A.R.V.I.S/core/viseme.py)): Software-rendered 3D human head with Unicode-driven ~50 Hz lip-sync across scripts, gaze saccades, blinking, and status acting.
3. **`deck` — Living Deck HUD (Mark 58)** ([gui/look.py](file:///s:/Projects/J.A.R.V.I.S/gui/look.py)): Numbered HUD panel modules wired with live pulse lines to the **Arc Core** centrepiece, bottom round-button dock (`SETUP`, `CONTROLS`, `LOOK`, `PLUGINS`, `MEMORY`, `SCREEN`), clickable open-window tiles on Windows, system disk gauge, and the live **Appearance** overlay (centrepiece, colour presets, grid/hex/stars/plain backdrop, motion, glow, glass, parallax, scanlines, and per-module toggles).
4. **`reactor` — 3D Ring Reactor** ([gui/reactor.py](file:///s:/Projects/J.A.R.V.I.S/gui/reactor.py)): Depth-cued 3D sphere, gyroscope rings, and projector platform with cached static layers (~5 ms/frame, no GPU required).

### 🪟 Named Window Control & Real Installed App Matching
- **`window_control`** ([actions/window_control.py](file:///s:/Projects/J.A.R.V.I.S/actions/window_control.py)): Minimise, maximise, restore, snap left/right, focus, move across monitors, adjust per-app volume, or close everything except named apps—acting on the **named** app's windows (never JARVIS's own process tree) and reading back the system state to verify each move.
- **Installed App Discovery** ([core/installed_apps.py](file:///s:/Projects/J.A.R.V.I.S/core/installed_apps.py)): Matches Start Menu and Store apps semantically across languages (*Taschenrechner*, *Hesap Makinesi*, *calculadora*, *vs code*) instead of blindly typing into the Start Menu.

### 🧵 Background Tasks, Deep Research & Unified Routines
- **Checkpointed Background Tasks** ([core/tasks/](file:///s:/Projects/J.A.R.V.I.S/core/tasks/engine.py), [actions/background_tasks.py](file:///s:/Projects/J.A.R.V.I.S/actions/background_tasks.py)): Long research or multi-step work runs asynchronously beside the conversation, checkpoints every step to `memory/tasks/`, resumes across restarts, pauses on quota limits, and supports live voice steering (*"how is it going"*, *"stop it"*, *"write it up"*).
- **Agents as Markdown Files** ([agents/general.md](file:///s:/Projects/J.A.R.V.I.S/agents/general.md), [agents/researcher.md](file:///s:/Projects/J.A.R.V.I.S/agents/researcher.md)): Declarative frontmatter for tool allowlists and budgets. The `researcher` agent enforces `PLAN → INVESTIGATE → REVIEW → WRITE → VERIFY`, verifying exact quotes in code against saved pages and refusing loopback/private SSRF targets.
- **Unified Routines & Quiet Hours** ([core/routines/](file:///s:/Projects/J.A.R.V.I.S/core/routines/engine.py), [actions/routines.py](file:///s:/Projects/J.A.R.V.I.S/actions/routines.py)): One engine for scheduled reminders, start-up instructions, morning briefings ([core/briefing.py](file:///s:/Projects/J.A.R.V.I.S/core/briefing.py)), check-ins, and background news watches—with late-window handling and Quiet Hours gating.

### 🔐 Biometrics, Security Gate, Clap Wake & Lock Screen
- **Unified Security Gate** ([core/security_gate.py](file:///s:/Projects/J.A.R.V.I.S/core/security_gate.py), [plugins/voice_security.py](file:///s:/Projects/J.A.R.V.I.S/plugins/voice_security.py)): Layered verification for sensitive tools (`gmail_control`, `send_message`, `file_controller`, `dev_agent`, etc.):
  1. Active session trust window
  2. Webcam face verification ([core/face_engine.py](file:///s:/Projects/J.A.R.V.I.S/core/face_engine.py), [plugins/face_lock.py](file:///s:/Projects/J.A.R.V.I.S/plugins/face_lock.py))
  3. Passive local voice ID ([core/speaker_id.py](file:///s:/Projects/J.A.R.V.I.S/core/speaker_id.py))
  4. Spoken or typed recovery passphrase (salted `scrypt` hash via [core/credential_store.py](file:///s:/Projects/J.A.R.V.I.S/core/credential_store.py))
- **Input Lock & Lock Screen** ([core/inputlock.py](file:///s:/Projects/J.A.R.V.I.S/core/inputlock.py), [gui/lock_screen.py](file:///s:/Projects/J.A.R.V.I.S/gui/lock_screen.py)): Face Lock holds microphone input, routines, dashboard commands, and window controls until the enrolled face is seen or unlocked with a salted PBKDF2 PIN.
- **Triple Wake Options**: Local `"Hey Jarvis"` wake word ([core/wake_word.py](file:///s:/Projects/J.A.R.V.I.S/core/wake_word.py)), local NumPy **double-clap wake detector** ([core/clap_wake.py](file:///s:/Projects/J.A.R.V.I.S/core/clap_wake.py)), Silero VAD ([core/silero_vad.py](file:///s:/Projects/J.A.R.V.I.S/core/silero_vad.py)), and global/windowed **Push-to-Talk** (`Ctrl+Space`).
- **Live Sensor Kill Switch** ([core/sensors.py](file:///s:/Projects/J.A.R.V.I.S/core/sensors.py)): Tracks every active camera or screen watcher in the UI so any or all can be stopped in one click.

### 🧠 Hybrid Memory, Cloud Vault & Self-Healing Agents
- **Okapi BM25 Memory & SQLite Knowledge Base** ([memory/memory_manager.py](file:///s:/Projects/J.A.R.V.I.S/memory/memory_manager.py)): Separates storage from prompt budget; ranks facts with BM25 + exponential recency decay, indexes conversation summaries into `memory/knowledge.db`, and exposes `recall_memory` on demand.
- **Zero-Knowledge Encrypted Google Drive Sync** ([core/gdrive_vault.py](file:///s:/Projects/J.A.R.V.I.S/core/gdrive_vault.py)): Compresses and encrypts `long_term.json`, `routines.json`, and persona state locally with AES-256-GCM (`memory/cloud_vault.key`) before uploading to Drive, supporting 3-way multi-device merge.
- **Self-Healing Execution & Parallel Tool Swarm** ([core/self_healing.py](file:///s:/Projects/J.A.R.V.I.S/core/self_healing.py), [core/tool_swarm.py](file:///s:/Projects/J.A.R.V.I.S/core/tool_swarm.py), [plugins/tool_swarm.py](file:///s:/Projects/J.A.R.V.I.S/plugins/tool_swarm.py)): Classifies errors, auto-installs missing runtime packages when appropriate, retries with corrected parameters, and fans out compound user requests across parallel worker threads.

### 🖱️ Accessibility Screen Agent, Verified WhatsApp & MCP Ecosystem
- **ScreenView & ScreenAct** ([core/screenview.py](file:///s:/Projects/J.A.R.V.I.S/core/screenview.py), [core/screenact.py](file:///s:/Projects/J.A.R.V.I.S/core/screenact.py)): Targets OS accessibility tree elements in logical coordinates, refuses disabled/off-screen/password fields, and falls back to OCR/vision honestly when a surface exposes no tree.
- **Verified WhatsApp Driver** ([plugins/_whatsapp_core.py](file:///s:/Projects/J.A.R.V.I.S/plugins/_whatsapp_core.py)): Supports Windows WhatsApp Desktop via UIA (including WebView2 builds with `"Type to ..."` composers and filtered `control_type` scans) plus cross-platform WhatsApp Web via Playwright, verifying chat headers and composer clearance.
- **Connected Apps & MCP Client** ([core/mcp_client.py](file:///s:/Projects/J.A.R.V.I.S/core/mcp_client.py), [plugins/connected_apps.py](file:///s:/Projects/J.A.R.V.I.S/plugins/connected_apps.py)): Connects stdio (`npx`, `uvx`, `docker`) and HTTP/SSE MCP servers with OS credential storage, untrusted output sanitization, and human confirmation on mutating actions.
- **36 Bundled Plugins & Phone Dashboard**: Includes MAGI 3-persona deliberation (`magi_system.py`), Telegram Remote Pro (`telegram_remote.py`), Obsidian Vault (`obsidian_vault.py`), Gmail & Calendar, Discord, Chat Takeover, YouTube Voice Controller, Pushup Counter, Posture Guard, Fridge Chef, Aviation Weather, Document Review/Researcher, and the QR-paired Phone Dashboard (`dashboard/server.py`).

---

## 🚀 Capabilities Summary

| Feature | Description |
|---|---|
| 🛰️ 4-Mode HUD | Cycle **Orb (JARVIS)**, **Animated Face**, **Living Deck (MK 58 Arc Core)**, and **3D Reactor** with `Ctrl+Shift+H` |
| 🎨 Live Appearance | Recolour HUD, swap backdrop (grid/hex/stars/plain), toggle panels, glow, glass, parallax, and scanlines live |
| 🪟 Named Window Control | Minimise, maximise, snap, focus, move monitors, adjust per-app volume, and close other apps safely |
| 🔎 Semantic App Launcher | Matches Start Menu and Store apps in any language without blind typing |
| 🧵 Background Tasks & Deep Research | Checkpointed async tasks, Markdown agents, and quote-verified cited reports in `reports/` |
| 🗓️ Routines & Quiet Hours | Unified scheduling for reminders, briefings, check-ins, and news watches |
| 🔐 Security Gate & Face Lock | Face recognition + passive voice ID + salted `scrypt` passphrase + PBKDF2 PIN lock screen |
| 👏 Wake Word & Double-Clap | Offline `"Hey Jarvis"` (`openwakeword`), NumPy double-clap detector, Silero VAD, and `Ctrl+Space` PTT |
| 🔌 Multi-Provider Engine | Gemini Live + 9-model ladder, or local/API Whisper + Ollama/OpenAI/Groq + Piper/ElevenLabs/OS TTS |
| 🧠 BM25 + Encrypted Drive Vault | Hybrid BM25/SQLite recallable memory with optional AES-256-GCM Google Drive sync |
| 🧩 36 Plugins & MCP Client | Drop-in `.py` plugins plus stdio/HTTP/SSE Model Context Protocol integrations |
| ↩️ Undo & Real Confirmation | Reversible file/setting undo stack and UI-enforced confirmation for power/WiFi/mutating actions |
| 📺 HUD Video & Self-Echo Guard | Plays YouTube/local/URL video inside the HUD, mutes mic with video audio, and filters assistant echo |
| 📱 Phone Dashboard & Telegram Pro | Local QR-paired web controller (`HTTP` default, opt-in `HTTPS` AES-GCM) and Telegram remote control |

---

## 🗺️ Mark Roadmap

| Mark | Focus |
|---|---|
| **XLIX – LI** | Auto-start · clipboard intelligence · session memory · proactive 2.0 · plugin system · unlimited sessions |
| **LII – LIV** | Voice picker · live theming · recallable memory · undo · real confirmation · audio device probe · wake word · 3D avatar & viseme lip-sync · push-to-talk · self-echo guard |
| **LV** | Video on the HUD · 9-model Gemini ladder with cooldowns · split settings drawers · trimmed bundled skills |
| **LVI** | Multi-provider engine (`providers/`) · Whisper + Piper (~50 languages, language-following voice) · `<think>` stream filter · tool budgets · verified outcomes · close app by name · untrusted-content boundary · Wayland/macOS honesty · hardened phone dashboard |
| **LVII** | Background tasks · Markdown agents · quote-verified deep research · unified routines & quiet hours · `gui/` modularization · 3D Reactor Core |
| **LVIII** | Tool-selection accuracy · `window_control` · installed-app matching · Living Deck HUD & Arc Core · Appearance panel · Academy plugin compatibility (`locales/`, `models/`, `core/inputlock.py`, `core/weather_met.py`) · Face Lock with PIN |
| **LXXXV (RIO)** | 3D Avengers Energy Orb · BM25 + SQLite knowledge store · AES-256-GCM Google Drive vault · ScreenView/ScreenAct · Self-healing & Tool Swarm · Security Gate & Voice Security · Clap Wake · MCP Connected Apps · Telegram Remote Pro · 36 plugins · Windows EXE & Inno Setup installer |

---

## ⚡ Quick Start (From Source)

```bash
python setup.py        # installs dependencies for your OS + Playwright browser engine
python main.py
```

`setup.py` skips OS-incompatible packages automatically and validates your Python version (3.11–3.13). You can also install manually with `pip install -r requirements.txt`.

> **Optional features:**
> - **Wake word (`"Hey Jarvis"`)**: One-click install inside **⚙ → WAKE WORD** (`openwakeword`).
> - **Local speech / voice**: One-click install inside **⚙ → ENGINE & PROVIDERS** (`faster-whisper`, `piper-tts`).
> - **Push-up counter body tracking**: `pip install mediapipe` (optional, ~50 MB).

---

## 📦 Building a Standalone Windows EXE & Setup Installer

This repository includes a full Windows packaging pipeline to turn the project into a portable folder and a single `JarvisSetup.exe` installer for other PCs:

1. **Packaging files**:
   - [jarvis.spec](file:///s:/Projects/J.A.R.V.I.S/jarvis.spec) — PyInstaller spec collecting `PyQt6` binaries, Visual C++ 2015–2022 runtime DLLs, `actions/`, `plugins/`, `core/`, `gui/`, `models/`, `assets/`, and `config/` helpers into `dist/JARVIS/JARVIS.exe`.
   - [build_exe.py](file:///s:/Projects/J.A.R.V.I.S/build_exe.py) — Runs PyInstaller, strips all personal tokens/credentials (`token_*.json`, `*_credentials.json`, `mcp_servers.json`, `voice_profile.npy`, `memory/`), writes a clean first-run `config/api_keys.json` (with onboarding enabled), configures `qt.conf`, and compiles `installer.iss` via Inno Setup (`ISCC.exe`) if installed.
   - [installer.iss](file:///s:/Projects/J.A.R.V.I.S/installer.iss) — Inno Setup script outputting `dist_installer/JarvisSetup.exe` (with Desktop shortcut and optional Windows startup registration).

2. **Build command**:
   ```bash
   python build_exe.py
   ```
   - Standalone folder output: `dist\JARVIS\JARVIS.exe`
   - Single installer output: `dist_installer\JarvisSetup.exe`

> [!NOTE]
> [jarvis.spec](file:///s:/Projects/J.A.R.V.I.S/jarvis.spec) includes the merged Mark LVIII + RIO Edition modules and data folders (`locales/`, `agents/`, `dashboard/static/`, `providers/`, `memory/`, `babel`, `certifi`, `onnxruntime`, and `sherpa_onnx`). Run `python build_exe.py` after any changes to regenerate `dist/JARVIS/JARVIS.exe` and `dist_installer/JarvisSetup.exe`.

---

## 📋 Requirements

| Requirement | Details |
|---|---|
| **OS** | Windows 10/11, macOS, or Linux |
| **Linux display server** | Full support on **X11**. On **Wayland**, OS policy blocks synthetic clicks/keystrokes/screen capture/window raising; JARVIS detects this at startup and states what is unavailable |
| **macOS permissions** | Grant Accessibility and Screen Recording under System Settings → Privacy & Security for UI automation |
| **Python** | 3.11, 3.12, or 3.13 |
| **Microphone & Speakers** | Required for voice interaction, clap wake, and audio feedback |
| **API Key** | Gemini API key (configured on first launch → `config/api_keys.json`), or run fully locally with Ollama/LM Studio + Whisper + Piper |
| **GPU** | **Not required** — Orb, Avatar, Reactor, Arc Core, HUD video, Whisper (CPU), and Piper (CPU) all run without a GPU |
| **Bundled Vision Models** | YuNet/SFace (`models/face/`), MediaPipe hands (`models/hands/`), Silero VAD (`models/silero_vad.onnx`), Speaker ID (`models/speaker_model.onnx`) |

---

## 🗂️ Project Structure

```text
J.A.R.V.I.S/
├── main.py                      # Core async voice/vision loop, audio I/O, wake/clap triggers, tool dispatch
├── ui.py                        # JarvisUI facade (re-exports gui/* symbols for plugin compatibility)
├── setup.py                     # OS-aware dependency installer
├── build_exe.py                 # Standalone PyInstaller + Inno Setup builder
├── jarvis.spec                  # PyInstaller build specification
├── installer.iss                # Inno Setup Windows installer script (JarvisSetup.exe)
├── AGENTS.md                    # Threading, plugin, and UI rules for coding agents
├── gui/                         # Modular PyQt6 HUD & dialogs
│   ├── window.py                # MainWindow, 4-mode HUD cycling (Ctrl+Shift+H), drawers, Windows deck tiles
│   ├── hud.py                   # HudCanvas (3D Avengers Orb, Arc Core, Face host, waveform, state line)
│   ├── look.py                  # Mark 58 Living Deck backdrop, Dock, HUD modules, AppearanceOverlay
│   ├── reactor.py               # 3D Ring Reactor renderer
│   ├── lock_screen.py           # Input-lock overlay + PIN unlock
│   ├── onboarding.py            # First-run setup wizard
│   ├── providers_panel.py       # ENGINE & PROVIDERS selector
│   ├── overlays.py              # Setup, customise, memory, plugins, audio overlays
│   ├── widgets.py               # Gauges, sparkline, log, task & routine rows
│   ├── theme.py / style.py      # Palette, fonts, chamfer helpers, HoloAvatar
│   ├── metrics.py               # CPU / RAM / GPU / disk / network telemetry
│   └── settings_dialogs/        # Translucent glass dialogs (Audio/Cam, Cloud, Phone, Connected Apps, Remote, Guide)
├── core/                        # Core intelligence, security, perception, and engines
│   ├── gemini.py                # Measured 9-model Gemini ladder, timeouts, cooldowns, provider fallback
│   ├── security_gate.py         # Biometric + salted scrypt passphrase verification ladder
│   ├── face_engine.py           # YuNet + SFace webcam verification
│   ├── speaker_id.py            # Local voice biometric verification
│   ├── clap_wake.py             # Local NumPy double-clap wake detector
│   ├── wake_word.py             # Local "Hey Jarvis" detector
│   ├── silero_vad.py            # Silero voice activity detection
│   ├── screenview.py            # Cross-platform accessibility-tree screen perception (logical coords)
│   ├── screenact.py             # Element-targeted UI actuation with secret-field protection
│   ├── openpages.py             # Active browser URL reader
│   ├── self_healing.py          # Error classification, parameter repair, and runtime pip recovery
│   ├── tool_swarm.py            # Concurrent multi-task execution engine
│   ├── gdrive_vault.py          # Zero-knowledge AES-256-GCM Google Drive memory sync
│   ├── mcp_client.py            # Multi-transport MCP client (stdio, HTTP, SSE) + output sanitization
│   ├── tasks/                   # Checkpointed background tasks & quote-verified Deep Research
│   ├── routines/                # Unified routine scheduler, lateness rules, Quiet Hours
│   ├── avatar.py / viseme.py    # 3D holographic head + ~50 Hz formant/transcript lip-sync
│   ├── inputlock.py             # Shared input lock + PBKDF2 PIN verification
│   ├── installed_apps.py        # Installed program discovery & multilingual matching
│   ├── weather_met.py           # MET Norway + OpenStreetMap weather provider
│   ├── sensors.py / situation.py# Active camera/screen watcher registry & overlay context
│   ├── outcome.py               # Verified tool outcomes + untrusted-content markers
│   ├── confirm.py / undo.py     # UI-token confirmation gate + reversible action undo stack
│   └── i18n.py / briefing.py    # Interface localization & region-aware briefings
├── actions/                     # Bundled computer-control skills (24 modules)
│   ├── window_control.py        # Named-window management, monitor moves, per-app volume
│   ├── open_app.py              # Verified app launch & raise-or-launch
│   ├── computer_control.py      # Shortcuts, mouse, safe app closing
│   ├── computer_settings.py     # Volume, brightness, WiFi, power (read-back verified)
│   ├── background_tasks.py      # Start, steer, check, finish, cancel background tasks
│   ├── routines.py              # Manage routines & quiet hours
│   ├── web_search.py            # Grounded search + DDG fallback
│   ├── send_message.py          # Verified WhatsApp / messaging dispatch
│   ├── dev_agent.py / code_helper.py # Coding & dev automation tools
│   └── ...                      # browser_control, desktop, file_controller, file_processor, video_player, weather_report, etc.
├── plugins/                     # Drop-in optional skills (36 plugins + _whatsapp_core.py driver)
│   ├── _whatsapp_core.py        # Desktop UIA (WinUI/WebView2) + Playwright Web WhatsApp driver
│   ├── whatsapp_call.py / whatsapp_guard.py / chat_takeover.py
│   ├── voice_security.py / face_lock.py / silero_vad.py
│   ├── connected_apps.py / magi_system.py / tool_swarm.py
│   ├── telegram_remote.py / discord_messenger.py / gmail_control.py / calendar_control.py
│   ├── obsidian_vault.py / document_review.py / document_researcher.py / excel_writer.py
│   ├── pushup_counter.py / posture_guard.py / calorie_counter.py / fridge_chef.py / water_reminder.py
│   └── youtube_control.py / media_player.py / aviation_weather.py / telemetry_dashboard.py / etc.
├── providers/                   # Optional local/API STT + LLM + TTS stack (zero import cost if unused)
├── memory/                      # Config, BM25 + SQLite knowledge store (knowledge.db), encrypted vault key
├── dashboard/                   # QR-paired phone control & telemetry web servers
├── agents/                      # Markdown background agent specs (general.md, researcher.md)
├── locales/                     # Translated UI strings & language names
├── models/                      # Local ONNX models (YuNet, SFace, MediaPipe hands, Silero VAD, speaker ID)
├── docs/                        # Handover & architectural specifications
└── tests/                       # Automated and interactive test suites (22 test files)
```

---

## 🙏 Third-Party Assets

| Asset | Source | Licence |
|---|---|---|
| `core/face_model.obj` | [MediaPipe](https://github.com/google-ai-edge/mediapipe) canonical face model | Apache License 2.0 |
| `models/face/face_detection_yunet_2023mar.onnx` | [OpenCV Model Zoo](https://github.com/opencv/opencv_zoo) — YuNet face detection | MIT |
| `models/face/face_recognition_sface_2021dec_int8.onnx` | [OpenCV Model Zoo](https://github.com/opencv/opencv_zoo) — SFace face recognition | Apache License 2.0 |
| `models/hands/*.onnx` | [OpenCV Model Zoo](https://github.com/opencv/opencv_zoo) — MediaPipe palm/hand models | Apache License 2.0 |
| Aviation weather reports | [AviationWeather.gov](https://aviationweather.gov/) public data API | Public data |

---

## 🔒 Your Data

Most data stays locally on your machine:

| What | Where | Notes |
|---|---|---|
| API keys, settings, hashed PIN (`lock_pin`), `ui_look` | `config/api_keys.json` | Git-ignored; PIN is salted PBKDF2 hash, API keys are local |
| Recovery passphrase hash | OS Credential Store (`core/credential_store.py`) | Salted `scrypt` hash; plaintext is never stored or logged |
| Google Drive Vault encryption key | `memory/cloud_vault.key` | Local AES-256-GCM key; Drive only receives encrypted `.enc` blobs |
| Long-term memory & knowledge DB | `memory/long_term.json`, `memory/knowledge.db` | Local only unless Google Drive encrypted sync is enabled |
| Background tasks & routines | `memory/tasks/`, `memory/routines.json`, `reports/` | Local checkpoints and Markdown reports |
| Dashboard TLS cert/key | `config/certs/` | Self-signed locally when opt-in HTTPS is enabled |

> When using Gemini Live, audio streams to Google while unmuted. Switching **⚙ → ENGINE & PROVIDERS** to local Whisper + Ollama/LM Studio + Piper keeps audio and transcripts completely on your machine.

---

## ⚠️ License

Personal and non-commercial use only.
Licensed under **[Creative Commons BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)**.

---

## 👤 Credits & Creators

- **Original Architecture (Mark XLIX – Mark LVIII)**: **FatihMakes** — [YouTube](https://www.youtube.com/@FatihMakes) · [Instagram](https://www.instagram.com/fatihmakes)
- **Mark LXXXV (RIO Edition) & Mark LVIII Integration**: **RIO** — 3D Avengers Orb HUD, BM25 + SQLite Knowledge Store, Zero-Knowledge Drive Vault, ScreenView/ScreenAct, Self-Healing & Tool Swarm, Security Gate & Voice Security, Clap Wake, MCP Connected Apps, Telegram Remote Pro, and Windows Standalone Packaging.
