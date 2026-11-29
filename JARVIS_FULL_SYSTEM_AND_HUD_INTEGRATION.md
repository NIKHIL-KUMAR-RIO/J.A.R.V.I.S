# 🌌 J.A.R.V.I.S Mark LVI — Unified System & HUD Integration Specification
### Complete Architectural Blueprint: 3D Holographic Energy Orb, BM25 Knowledge Memory, Self-Healing Agent Engine & Telegram Remote Pro

---

## 🧭 Executive Summary & Evolution Roadmap

This specification unifies the two major engineering phases of **J.A.R.V.I.S Mark LVI (Custom Edition by RIO)**:
1. **The 3D Holographic Energy Mechanism HUD** (engineered in session `3cc281eb-d1fe-4c87-86b3-f76c99ad4fad`).
2. **The OpenJarvis Core Intelligence Upgrades & Telegram Remote Pro** (engineered in session `6ad47d0a-eb4b-4cda-88d6-95c9ad739d78` following the decision to integrate Features 1 & 4 while reserving Features 2, 3, and 5).

```mermaid
flowchart TD
    subgraph Phase1["Phase 1: Visual & Spatial HUD (3cc281eb)"]
        H1["3D Holographic Energy Orb in PyQt6"]
        H2["7-Axis Counter-Rotating Gimbals"]
        H3["Dendritic Circuit Matrix & Laser Chords"]
        H4["Interactive Pitch/Yaw Orbit (Mouse Drag)"]
        H5["State Speeds & Waveform Boundary Protection"]
    end

    subgraph Phase2["Phase 2: Intelligence & Remote Control (6ad47d0a)"]
        M1["Feature 1: Okapi BM25 Memory & SQLite Knowledge DB"]
        M2["Feature 4: Self-Healing CodeAct Execution Engine"]
        M3["Telegram Remote Pro: Quick Action Pad & Voice Notes"]
        M4["Offline Backlog Purge & Sleep Command Gate"]
        M5["Repository Hardening: .gitignore & Creator Credits"]
    end

    subgraph Unified["Unified Autonomous J.A.R.V.I.S Ecosystem"]
        JARVIS["J.A.R.V.I.S Mark LVI (RIO Custom Edition)"]
    end

    Phase1 --> JARVIS
    Phase2 --> JARVIS
```

---

## 🎨 PART 1: 3D Holographic Energy Mechanism (HUD Canvas)
*Source: Session `3cc281eb-d1fe-4c87-86b3-f76c99ad4fad` | Location: `S:\Projects\J.A.R.V.I.S\ui.py` (`HudCanvas`)*

### 1.1 Architectural Reference & Design Target
The HUD visual identity was engineered to reproduce the cinematic **Avengers: Age of Ultron** holographic artificial intelligence sphere:
- **Central Singularity Core:** A luminous multi-stop golden fusion aura ($r = 16 \dots 72$) with an intense white singularity bead, encircled by a dark event-horizon void.
- **Logarithmic Turbine Blades:** 12 swirling vortex turbine blades ($\theta = \theta_{\text{base}} + c \cdot \ln(1 + 0.65s)$) accelerating dynamically based on assistant state.
- **Dendritic Energy Filaments:** 32 3D branching pathways spreading outward from the core to the outer gimbals with high-intensity travelling photon pulses (`#FFFFFF`).
- **5 Segmented Arc Shields:** Dual-layer curved armor blocks ($r = 345 \dots 390$ and $r = 290 \dots 322$) with translucent amber fill (`rgba(218, 140, 20, 0.35)`) and gleaming gold contours (`#FFEAA7`).
- **3D Laser Chords & Embers:** 28 inter-gimbal depth-attenuated chords and 480 volumetric golden/white particles drifting in 3D perspective with vocal flare reactivity.

### 1.2 Mathematical Kinematics & Seamless Looping
To ensure smooth motion without visual stutter or drifting:
$$\theta_i(t) = \theta_{0, i} + 2\pi k_i \left(\frac{t}{T}\right)$$
Every ring's angular velocity is locked to an integer multiple $k_i \in \mathbb{Z}$ over cycle period $T = 8.0\text{ s}$.

| Ring / Component | Radius ($R$) | 3D Tilt ($\alpha_X, \beta_Y$) | Revolution Multiple ($k$) | Direction | Structural Features |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Ring 1 Outer** | $375$ | $+24^\circ, +16^\circ$ | $-1$ | CCW (1 rev) | Segmented armor shields, outer optical encoder ticks |
| **Ring 1 Inner** | $360$ | $+24^\circ, +16^\circ$ | $-1$ | CCW (1 rev) | Parallel guide track |
| **Ring 2 Outer** | $315$ | $-34^\circ, -26^\circ$ | $+1$ | CW (1 rev) | Dual rails, optical encoder tick marks |
| **Ring 2 Inner** | $300$ | $-34^\circ, -26^\circ$ | $+1$ | CW (1 rev) | Transverse brackets |
| **Ring 3 Mid** | $255$ | $+52^\circ, -20^\circ$ | $-1$ | CCW (1 rev) | Encoder tick track, circuit branch anchors |
| **Ring 4 Stabilizer**| $205$ | $-22^\circ, +48^\circ$ | $+1$ | CW (1 rev) | Interior mounting plates, laser chord anchors |
| **Ring 5 Inner Cage**| $160$ | $+70^\circ, +12^\circ$ | $-2$ | CCW (2 revs) | Deep inclination gimbal cage |
| **Core Turbine Hub** | $92$ | $+6^\circ, -4^\circ$ | $+3$ | CW (3 revs) | 12 spiral blades, 16 radial golden spokes |
| **Central Aperture** | $28$ | $-4^\circ, +8^\circ$ | $-2$ | CCW (2 revs) | Molten white-gold singularity spark |

### 1.3 Interactive Controls & State Speeds
- **Mouse Drag (Pitch & Yaw):** Left-click anywhere on the sphere to rotate viewing angle in full 3D perspective projection.
- **Inertial Momentum:** $0.90\times$ damping upon release; double-click instantly resets orientation to origin $(0, 0)$.
- **State Speeds:**
  - `SLEEPING` = $0.07\times$ (low energy idle)
  - `MUTED` = $0.04\times$ (shields mechanically lock into closed configuration)
  - `LISTENING` = $0.15\times$ (acoustic concentric golden shockwaves pulse outward)
  - `SPEAKING` = $0.28\times$ (energetic orbital acceleration with particle flares)
  - `THINKING` = $0.50\times$ (high-speed computational vortex swirl)

> [!IMPORTANT]
> **Strict Safety Boundary Preserved:** The bottom status indicator (`LISTENING`, `THINKING`, `SPEAKING`, `MUTED`) and the live audio waveform visualizer below the sphere were preserved with zero modifications.

---

## 🧠 PART 2: Feature 1 — BM25 Hybrid Memory & SQLite Knowledge Base
*Source: Session `6ad47d0a-eb4b-4cda-88d6-95c9ad739d78` | Location: `S:\Projects\J.A.R.V.I.S\memory\memory_manager.py` & `knowledge.db`*

### 2.1 The Problem with Legacy Memory
Legacy memory relied entirely on substring matching in `long_term.json`. Searches like *"where does the user study?"* failed if the stored fact was `"college": "Arya College of Engineering and IT"`.

### 2.2 Okapi BM25 Ranking with Recency Decay
We implemented `BM25MemoryEngine` using the Okapi BM25 probabilistic relevance formula combined with exponential recency decay:

$$\text{Score}(D, Q) = \sum_{q \in Q} \text{IDF}(q) \cdot \frac{f(q, D) \cdot (k_1 + 1)}{f(q, D) + k_1 \cdot \left(1 - b + b \cdot \frac{|D|}{\text{avgdl}}\right)} \cdot e^{-\lambda \Delta t}$$

- **Parameters:** $k_1 = 1.5$, $b = 0.75$, $\lambda = 0.05\text{ day}^{-1}$.
- **Field Weights:** Matching in key names ($\times 2.0$), categories ($\times 1.5$), values ($\times 1.0$).
- **Recency Decay:** Ensures relevant recent context ranks higher while preserving permanent facts.

### 2.3 SQLite Knowledge Store (`knowledge.db`)
Created an indexed SQLite relational knowledge engine synchronized with `long_term.json`:
1. **`facts` Table:** `(id, category, key, value, timestamp, confidence)` with indexes on `category` and `key`.
2. **`documents` Table:** `(id, title, content, timestamp, source)` with full-text search capability.
3. **Session Summary Pipeline:** Every conversation summary produced by JARVIS is automatically indexed via `index_document()` into SQLite for cross-session long-term recall.

---

## 🛡️ PART 3: Feature 4 — Self-Healing CodeAct Agent Engine
*Source: Session `6ad47d0a-eb4b-4cda-88d6-95c9ad739d78` | Locations: `core/self_healing.py`, `core/action_loader.py`, `actions/code_helper.py`*

### 3.1 Error Interception & Self-Healing Architecture
Rather than halting execution on missing dependencies or parameter mismatches, the Self-Healing engine intercepts failures, diagnoses the root cause, repairs the environment, and retries seamlessly:

```mermaid
flowchart TD
    Exec["Action / Code Execution"] --> Check{"Error Occurred?"}
    Check -- No --> Done["Return Successful Outcome"]
    Check -- Yes --> Classify["Classify Error (self_healing.py)"]
    
    Classify --> M1{"ModuleNotFoundError?"}
    M1 -- Yes --> Pip["_try_pip_install(missing_pkg)"]
    Pip --> Retry1["Retry Execution (Attempt 2)"]
    
    M1 -- No --> M2{"Missing Parameter?"}
    M2 -- Yes --> GeminiFast["Auto-Heal Arguments via Gemini FAST"]
    GeminiFast --> Retry2["Retry Execution (Attempt 2)"]
    
    M2 -- No --> M3{"Path / File Error?"}
    M3 -- Yes --> PathHeal["Fuzzy Search & Resolve Path"]
    PathHeal --> Retry3["Retry Execution (Attempt 2)"]
    
    M3 -- No --> Fallback["Return Descriptive Failure Outcome"]
```

### 3.2 Integrated Touchpoints
1. **`core/self_healing.py`:**
   - Error classification engine (`MISSING_MODULE`, `MISSING_PARAM`, `INVALID_TYPE`, `PATH_ERROR`, `API_ERROR`).
   - Pip installer bridge with package name mapping (e.g. `pynvml` $\to$ `nvidia-ml-py`, `cv2` $\to$ `opencv-python`).
2. **`core/action_loader.py`:**
   - `ActionRegistry.run()` wrapped in `heal_action()`, allowing any of the 21 computer actions to auto-recover.
3. **`actions/code_helper.py`:**
   - In `_run_file()`, if a Python script encounters `ModuleNotFoundError`, it automatically installs the missing package and retries immediately.
4. **Verification:** Validated by `test_self_healing.py` with 100% test pass rate.

---

## 📱 PART 4: Telegram Remote Pro (Interactive Control & Audio)
*Source: Session `6ad47d0a-eb4b-4cda-88d6-95c9ad739d78` | Location: `plugins/telegram_remote.py`*

### 4.1 Custom `/start` Greeting & 5-Button Action Pad
When `/start` is invoked, the bot presents the personalized audio greeting followed by the quick-action pad:

```text
Allow me to introduce myself. I am JARVIS, a virtual artificial intelligence. 
Importing all preferences from home interface. Systems are now fully operational.

💬 You can send voice notes or text anytime to command the system.
```

```
┌─────────────────────────────────────────┐
│            📊 System Status             │  <-- Prominent full-width top button
├────────────────────┬────────────────────┤
│  📋 Today's Tasks  │   🔔 Wake Desktop  │
├────────────────────┼────────────────────┤
│   🛑 Stop Speech   │   🪞 Mirror Mode   │
└────────────────────┴────────────────────┘
```
*(Screen Capture was cleanly moved to `/screen` in Telegram's native command menu per user specification).*

### 4.2 Startup Backlog Purging & Sleep Command Gate
- **Dead/Offline Protection:** 
  On startup, `_poll_loop` calls `deleteWebhook(drop_pending_updates=True)` and fast-forwards the update offset past any stale updates.
  Any message with timestamp age $> 60\text{ s}$ is automatically dropped, preventing command storms on next boot.
- **Sleep Gate:** 
  If JARVIS is asleep on desktop (`awake == False`), arbitrary commands will **not** force-wake the system or queue up. Instead, the bot replies:
  > 💤 *JARVIS is currently asleep on desktop. Tap 🔔 Wake Desktop to wake me up before sending commands, or send /wake.*
  with an instant-tap `[ 🔔 Wake Desktop ]` button.

### 4.3 Multimodal Voice Note Transcription (Cloud & Offline Fallback)
Handles incoming voice notes (`.oga` / `.ogg` / `.wav`):
1. **Primary Cloud:** `gemini-3.5-flash` and `gemini-3.5-flash-lite` (upgraded from retired 2.5 models).
2. **Offline Fallback:** If Google's API returns `503 Unavailable` or network drops, the audio is routed to local **`faster-whisper` (`base` model on CPU)**, ensuring voice transcription never fails.

---

## 🔒 PART 5: Repository Hardening & Attribution
*Source: Session `6ad47d0a-eb4b-4cda-88d6-95c9ad739d78` | Locations: `.gitignore`, `ui.py`, `readme.md`*

### 5.1 Credential & Backup Safeguards in `.gitignore`
Fixed git's inline comment limitation. The following files are strictly verified as ignored:
- `backup_original_hud/` (all integration backups remain local)
- `config/api_keys.json` (Gemini API keys)
- `config/token_calendar.json` & `*credentials*.json` (Google OAuth tokens)
- `config/voice_profile.npy` (Biometric voice embedding)
- `config/whatsapp_web/` (WhatsApp web session)
- `memory/knowledge.db` & `long_term.json` (Personal memory database)

### 5.2 Attribution & Display
- **App Footer:** `ui.py` bottom-right footer updated to **`"By RIO"`**.
- **`readme.md`:** Updated with **Custom Edition by RIO** title, documented new features, and added dedicated credits honoring original architect **FatihMakes** with links to YouTube and Instagram.

---

## 🧪 Verification Matrix

| Component | Target File | Verification Method | Status |
| :--- | :--- | :--- | :--- |
| **HUD 3D Core** | `ui.py` | PyQt6 headless `HudCanvas` paint test & mouse drag | **PASSED** |
| **BM25 Memory** | `memory/memory_manager.py` | Semantic keyword recall ("college", "cyber") | **PASSED** |
| **SQLite Sync** | `memory/knowledge.db` | Table creation, fact retrieval & document search | **PASSED** |
| **Self-Healing** | `core/self_healing.py` | `test_self_healing.py` unit test suite | **PASSED** |
| **Telegram Pad** | `plugins/telegram_remote.py` | Unit tests for callback queries & button text mapping | **PASSED** |
| **Backlog Purge** | `plugins/telegram_remote.py` | Simulated 300s old message drop test | **PASSED** |
| **Sleep Gate** | `plugins/telegram_remote.py` | Asleep state message blocking & `/wake` toggle | **PASSED** |
| **Offline Whisper**| `plugins/telegram_remote.py` | Faster-whisper model load & dummy transcription | **PASSED** |
| **Git Protection** | `.gitignore` | `git check-ignore` on all tokens, keys & backups | **PASSED** |
| **Code Syntax** | All Python files | `python -m py_compile` across repository | **PASSED** |

---

## 🚀 Future Roadmap: Unimplemented Features Reserved for Later
Per user instruction, the following features remain scoped for future implementation:
- **Feature 2: Multi-Persona Role Engine:** Dynamic tone/style switching (Ultron, Friday, JARVIS Tactical).
- **Feature 3: Web-Based Live Benchmarking Dashboard:** Real-time token consumption, latency, and cost telemetry.
- **Feature 5: Parallel Tool Swarm Execution:** Async multi-tool concurrent resolution.
