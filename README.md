# VayuTouch 🌬️⚡

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Windows 11](https://img.shields.io/badge/Platform-Windows%2011-0078D6?logo=windows11&logoColor=white)](#step-by-step-setup-guide-windows-cmd)
[![Gemini Live](https://img.shields.io/badge/AI-Google%20Gemini%20Live-4285F4?logo=google&logoColor=white)](https://aistudio.google.com/apikey)
[![Agent Skills](https://img.shields.io/badge/Plugins-SKILL.md%20Standard-22C55E)](#adding-custom-click-skills-plugins)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B.svg)](LICENSE)

**VayuTouch** is a free, open-source, ultra-fast **live voice & precision fast-touch desktop AI assistant for Windows 11**.  
Talk naturally in **English or Malayalam (മലയാളം)** and watch VayuTouch see your screen, move your mouse smoothly, click exact buttons & website links, draw in MS Paint or on-screen, and rough-cut videos in CapCut / DaVinci Resolve — powered by your **free Google Gemini API key**.

> **100% Privacy & Security First:** Zero API keys exist in this repository. On first launch, VayuTouch prompts you once in CMD and encrypts your key locally using **Windows DPAPI** (`%APPDATA%\VayuTouch\gemini.dpapi`). You never have to enter it again.

---

## Step-by-Step Setup Guide (Windows CMD)

Anyone can get VayuTouch running in **under 2 minutes** using only **Command Prompt (CMD)**:

### Prerequisites
- **Windows 11** (uses native Windows 11 Hardware OCR + UI Automation)
- **Python 3.11+** — [Download Python](https://www.python.org/downloads/) *(check **"Add python.exe to PATH"** during install)*
- **Git** — [Download Git](https://git-scm.com/download/win)
- **A FREE Google Gemini API Key** — get one in 10 seconds at [Google AI Studio](https://aistudio.google.com/apikey)

---

### Step 1 — Open Command Prompt (`CMD`)
Press `Win + R`, type `cmd`, and press **Enter**.

### Step 2 — Clone the Repository
```bat
git clone https://github.com/swalih0088/vayu-touch.git
cd vayu-touch
```

### Step 3 — Install Dependencies
```bat
pip install -r requirements.txt
```

### Step 4 — Start VayuTouch & Enter Your API Key (One-Time Only!)
```bat
python main.py
```
*(Or simply run `start.cmd` — it even checks and installs missing packages automatically!)*

On your **very first run**, CMD will display a friendly setup prompt:
```text
========================================================================
  VayuTouch — One-Time Gemini API Key Setup
========================================================================
  1. Get a FREE Google Gemini API key here:
     https://aistudio.google.com/apikey
  2. Paste your API key below and press Enter.
  3. It will be encrypted locally using Windows DPAPI.
     You will NEVER need to enter it again!
========================================================================

  Paste your GEMINI_API_KEY:
```

Paste your Gemini API key and press **Enter** — VayuTouch encrypts it permanently for your Windows user account and launches **Live Voice Mode** immediately!

### Step 5 — Next Time You Want to Run VayuTouch
Just open CMD inside `vayu-touch` and run:
```bat
start.cmd
```
*(No API key prompt ever again! To change your API key later, run `python main.py --reset-key`.)*

---

## How VayuTouch Achieves Sub-Second Precision (5-Tier Fast-Touch)

Instead of blindly guessing coordinates from slow cloud screenshots, VayuTouch fuses **5 local-first grounding tiers**:

```mermaid
flowchart LR
    U[Live Voice / Typed Command] --> GL[Gemini Live WebSocket]
    SK[skills/*/SKILL.md Plugins] --> GL
    GL --> T0[Tier 0: MOUSE_TRACKING.md<br/>< 2 ms Learned Cache]
    T0 -->|Miss| T1[Tier 1: Pre-Indexed 1080p WinRT OCR<br/>~0 ms Warm / ~300 ms Fresh, ±1 px]
    T1 -->|Icon-Only| T2[Tier 2: Windows UIA Tree<br/>±0 px Native Controls]
    T2 -->|Unlabeled Graphic| T3[Tier 3: 2-Stage 2.5x Zoom<br/>Visual Grounder]
    T0 & T1 & T2 & T3 --> T4[Tier 4: Fitts's-Law SendInput Click<br/>+ ControlFromPoint Verify + Auto-Log to MOUSE_TRACKING.md]
```

| Tier | Engine | Local Latency | Internet | Accuracy | Best For |
| :---: | --- | ---: | ---: | :---: | --- |
| **0** | **Automatic Mouse Tracker** (`MOUSE_TRACKING.md`) | **< 2 ms** | 0 KB | Window-relative verified | Repeat app buttons (`New Tab`, `Split`, toolbars) |
| **1** | **Pre-Indexed 1080p WinRT OCR** (`ocr_engine.py`) | **~0 ms** (warm) | 0 KB | **±1 px** word box | Any text button (`Save and Quit`), organic #1 Website URLs |
| **2** | **Windows UI Automation** (`vision.py`) | ~40 ms | 0 KB | **±0 px** | Icon-only buttons (`+`, Back, Close `X`, Paint Brush) |
| **3** | **2-Stage 2.5× Zoom Grounder** (`vision.py`) | ~1.2 s | ~30 KB | High | Unlabeled canvas graphics / custom UI |
| **4** | **Fitts's-Law Ballistic Mouse** (`mouse.py`) | **~80 ms** | 0 KB | DPI-V2 physical px | Smooth visible glide with zero DPI drift at 125–150% |

---

## What Can You Say to VayuTouch?

Speak naturally in **English** or **Malayalam (മലയാളം)**:

| Category | Example Voice Commands |
| --- | --- |
| **Exact Text Clicking** | *"Click Save and Quit"* / *"Save and Quit ബട്ടൺ ക്ലിക്ക് ചെയ്യൂ"* |
| **Smart Website Clicking** | *"Open the first website"* / *"ഫസ്റ്റ് കാണുന്ന വെബ്സൈറ്റ് എടുക്കൂ"* *(skips Sponsored ads & address bar!)* |
| **Web & Research** | *"Open Chrome and search GitHub"* / *"നാളെ രാവിലെ കോഴിക്കോട്ടേക്ക് ഫ്ലൈറ്റ് നോക്കൂ"* |
| **Video Rough-Cut Editing** | *"Split the video here and trim left"* / *"ഇവിടെ സ്പ്ലിറ്റ് ചെയ്ത് റഫ് കട്ട് ചെയ്യൂ"* *(CapCut, DaVinci Resolve, Premiere)* |
| **Drawing & Handwriting** | *"Open Paint and draw a house"* / *"സ്ക്രീനിൽ ഒരു ഫ്ലോചാർട്ട് വരയ്ക്കൂ"* / *"Write my name"* |
| **Screen Reading & Memory** | *"Read the prices on screen"* / *"Remember my home airport is Kochi"* |

---

## Automatic Mouse Tracking (`MOUSE_TRACKING.md`)

As you and VayuTouch use Windows apps, [`mouse_tracker.py`](mouse_tracker.py) automatically logs verified click targets using **window-relative coordinates** (`rel_x`, `rel_y`) inside [`MOUSE_TRACKING.md`](MOUSE_TRACKING.md).  
Even if you move or resize a window, Tier-0 Fast-Touch resolves known buttons in **< 2 ms** and verifies the live control under the cursor before clicking!

---

## Adding Custom Click Skills (Plugins)

VayuTouch supports the open **`SKILL.md` Agent Skills** format. Five built-in skills ship out of the box in [`skills/`](skills/):

- [`skills/fast-touch-click/SKILL.md`](skills/fast-touch-click/SKILL.md) — Core 5-tier grounding & precision click rules
- [`skills/browser-touch/SKILL.md`](skills/browser-touch/SKILL.md) — Chrome / Edge / Brave URL, search result & GitHub navigation
- [`skills/video-editor-touch/SKILL.md`](skills/video-editor-touch/SKILL.md) — CapCut, DaVinci Resolve & Premiere rough-cut shortcuts
- [`skills/paint-drawing-touch/SKILL.md`](skills/paint-drawing-touch/SKILL.md) — MS Paint Brush & persistent transparent overlay drawing
- [`skills/windows-desktop-touch/SKILL.md`](skills/windows-desktop-touch/SKILL.md) — Windows 11 Start Menu, File Explorer, dialogs & safety gate

To add touch knowledge for **any app**, just create `skills/my-app/SKILL.md`:
```markdown
---
name: my-app-touch
description: Fast-touch rules for MyApp.
apps: [myapp.exe]
priority: 80
---

# MyApp Touch Rules
- Use `click_text("Render")` to start rendering.
- Always confirm verbally before overwriting files.
```
Restart VayuTouch and your plugin loads automatically!

---

## Controls & Safety

| Action | Shortcut / Command |
| --- | --- |
| Live Mic ON / OFF | `Ctrl + Space` or click HUD **Mic / Stop** |
| Type a Command Instead of Speaking | Type in the top HUD box + `Enter` |
| Clear On-Screen Drawings | Say *"Clear drawings"* / *"മായ്ക്കൂ"* or click **Clear** |
| Stop Current Action | Say *"Stop"* / *"നിർത്തൂ"* or press `Ctrl + Space` |
| Change Saved Gemini API Key | `python main.py --reset-key` |
| Start with Mic Paused | `python main.py --manual` |
| Quit Cleanly | `Ctrl + Shift + Q`, HUD **✕**, close CMD **`X`**, `Ctrl + C`, or run `stop.cmd` |

**Built-in Safety Gate:** VayuTouch verbally asks your confirmation before downloading/installing software, clicking checkout/booking confirmation, confirming Windows UAC prompts, or deleting files — and blocks accidental `Alt+F4` / stray `Delete` presses.

---

## Project Structure
```text
vayu-touch/
├── main.py                      # Entrypoint, CLI flags, DPI-V2 init, global hotkeys
├── config.py                    # Gemini Live settings & Windows DPAPI key wizard
├── live_engine.py               # Gemini Live WebSocket engine (22 tools, 5-Tier Fast-Touch)
├── mouse_tracker.py             # Automatic passive + AI mouse tracker & Tier-0 (<2 ms) cache
├── MOUSE_TRACKING.md            # Auto-updated Markdown click coordinate map
├── skill_loader.py              # Dynamic skills/*/SKILL.md plugin loader
├── skills/                      # Pluggable Markdown touch-knowledge skills
│   ├── fast-touch-click/SKILL.md
│   ├── browser-touch/SKILL.md
│   ├── video-editor-touch/SKILL.md
│   ├── paint-drawing-touch/SKILL.md
│   └── windows-desktop-touch/SKILL.md
├── ocr_engine.py                # Background pre-indexed 1080p Windows Hardware OCR (±1 px)
├── vision.py                    # DPI-V2 capture, BFS UIA scanner, ControlFromPoint, 2.5× zoom
├── mouse.py                     # Native 64-bit Win32 SendInput ballistic mouse & Paint strokes
├── memory.py                    # Persistent JSON memory (%APPDATA%\VayuTouch\memory.json)
├── overlay.py                   # Persistent click-through pen canvas + floating HUD
├── artist.py                    # 67-glyph handwriting + parametric/AI vector drawing
├── start.cmd                    # Portable 1-click CMD launcher (auto-installs deps if missing)
├── stop.cmd                     # Instant emergency stop script
├── requirements.txt
├── .env.example
└── LICENSE                      # MIT
```

## Contributing & License

Pull requests, new `skills/*/SKILL.md` app plugins, and stars ⭐ are very welcome!  
Released under the [MIT License](LICENSE).
