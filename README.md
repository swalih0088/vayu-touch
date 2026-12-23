# VayuTouch 🌬️⚡

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Windows 11](https://img.shields.io/badge/Windows%2011-Supported-0078D6?logo=windows11&logoColor=white)](#windows-11-cmd-setup)
[![macOS](https://img.shields.io/badge/macOS-Supported-000000?logo=apple&logoColor=white)](#macos-terminal-setup)
[![Ubuntu Linux](https://img.shields.io/badge/Ubuntu%20%2F%20Linux-Supported-E95420?logo=ubuntu&logoColor=white)](#ubuntu--linux-terminal-setup)
[![Gemini Live](https://img.shields.io/badge/AI-Google%20Gemini%20Live-4285F4?logo=google&logoColor=white)](https://aistudio.google.com/apikey)
[![Agent Skills](https://img.shields.io/badge/Plugins-SKILL.md%20Standard-22C55E)](#adding-custom-click-skills-plugins)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B.svg)](LICENSE)

**VayuTouch** is a free, open-source, ultra-fast **live voice & 5-Tier Fast-Touch desktop AI agent** for **Windows 11, macOS, and Ubuntu/Linux** featuring an Apple-inspired **Liquid Glass floating HUD**.

Talk naturally in **English or Malayalam (മലയാളം)** and watch VayuTouch see your screen, move your mouse smoothly, click exact buttons & organic #1 website links, draw in MS Paint or on-screen, and rough-cut videos in CapCut / DaVinci Resolve — **all powered by ONE free Google Gemini API key!**

> **100% Privacy & Zero-Leak Security:** Zero API keys exist in this repository. On your very first run in CMD/Terminal, VayuTouch prompts you **once** for your free Google Gemini API key, verifies it live, and saves it securely on your device (**Windows DPAPI**, **macOS Keychain**, or **Linux `0600` keyfile**). You never have to enter it again!

---

## Quick Start — Works on Windows, macOS & Ubuntu!

### First: Get Your FREE Google Gemini API Key (10 seconds)
1. Open **[Google AI Studio](https://aistudio.google.com/apikey)** in your browser
2. Click **"Create API key"** and copy it
3. That **single free API key** powers **everything** in VayuTouch (Live Voice + Vision + Smart Clicking + Drawing + Video Editing)!

---

### Windows 11 (CMD) Setup

1. Install **Python 3.11+** ([python.org](https://www.python.org/downloads/) — check **"Add python.exe to PATH"**) and **Git** ([git-scm.com](https://git-scm.com/download/win)).
2. Press `Win + R`, type `cmd`, press **Enter**, and run:

```bat
git clone https://github.com/swalih0088/vayu-touch.git
cd vayu-touch
start.cmd
```
*(Or manually: `pip install -r requirements.txt` followed by `python main.py`.)*

3. **First Run Only:** Paste your free Google Gemini API key right in CMD when prompted and press **Enter**. VayuTouch verifies it, encrypts it permanently with **Windows DPAPI**, and launches the **Liquid Glass HUD** in live voice mode!
4. **Every Next Time:** Just run `start.cmd` (or `python main.py`) — **no API key prompt ever again!**

---

### macOS (Terminal) Setup

1. Install system tools (one time):
```bash
brew install python git portaudio tesseract
```
2. Clone and launch in Terminal:
```bash
git clone https://github.com/swalih0088/vayu-touch.git
cd vayu-touch
chmod +x start.sh stop.sh
./start.sh
```
3. **macOS Permissions (one time):** In **System Settings → Privacy & Security**, grant your Terminal access to **Accessibility**, **Screen Recording**, and **Microphone** so VayuTouch can see your screen, move the mouse, and hear your voice.
4. Paste your free Google Gemini API key **once** in Terminal → saved permanently in **macOS Keychain**!

---

### Ubuntu / Linux (Terminal) Setup

1. Install system dependencies (one time):
```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-tk git libportaudio2 tesseract-ocr xdotool wmctrl xclip
```
2. Clone and launch in Terminal:
```bash
git clone https://github.com/swalih0088/vayu-touch.git
cd vayu-touch
chmod +x start.sh stop.sh
./start.sh
```
3. Paste your free Google Gemini API key **once** in Terminal → saved permanently with owner-only `0600` permissions in `~/.config/VayuTouch/gemini.key`!

*(Tip: On Ubuntu, X11 session gives the smoothest global mouse & window control. To update your Gemini API key anytime on any OS, run `python main.py --reset-key`.)*

---

## Liquid Glass Floating HUD & Highlights

- **Liquid Glass Capsule Bar (`overlay.py`):** 2× supersampled anti-aliased frosted glass pill at the top-center of your screen with curved top-edge specular sheen, translucent frosted depth, pulsing live energy orb, embedded command input box, hover-glow rounded glass pills (`● Mic / ■ Stop`, `Clear`, `✕`), and smooth drag-anywhere support.
- **One Single Gemini API Key for Everything:** Live bidirectional audio, real-time screen awareness, 2-stage 2.5× zoom fallback, and AI vector drawing all share your single free Gemini key.
- **Persistent Screen Drawings:** Transparent click-through overlay pen drawings (Windows) & crisp MS Paint Brush strokes with 67 built-in vector glyphs.

---

## 5-Tier Zero-Miss Fast-Touch Architecture

```mermaid
flowchart LR
    U[Live Voice / Typed Command] --> GL[Gemini Live WebSocket]
    SK[skills/*/SKILL.md Plugins] --> GL
    GL --> T0[Tier 0: MOUSE_TRACKING.md<br/>< 2 ms Learned Cache]
    T0 -->|Miss| T1[Tier 1: Pre-Indexed Local OCR<br/>WinRT 1080p / Tesseract, ±1 px]
    T1 -->|Icon-Only| T2[Tier 2: Native OS Accessibility<br/>Windows UIA ±0 px]
    T2 -->|Unlabeled Graphic| T3[Tier 3: 2-Stage 2.5x Zoom<br/>Visual Grounder]
    T0 & T1 & T2 & T3 --> T4[Tier 4: Fitts's-Law Ballistic Click<br/>+ Verify + Auto-Log to MOUSE_TRACKING.md]
```

| Tier | Engine | Local Latency | Internet | Accuracy | Best For |
| :---: | --- | ---: | ---: | :---: | --- |
| **0** | **Automatic Mouse Tracker** (`MOUSE_TRACKING.md`) | **< 2 ms** | 0 KB | Window-relative verified | Repeat app buttons (`New Tab`, `Split`, toolbars) |
| **1** | **Pre-Indexed Local OCR** (`ocr_engine.py`) | **~0 ms** (warm) | 0 KB | **±1 px** word box | Text buttons (`Save and Quit`), organic #1 Website URLs |
| **2** | **Windows UI Automation** (`vision.py`) | ~40 ms | 0 KB | **±0 px** | Icon-only buttons (`+`, Back, Close `X`, Paint Brush) |
| **3** | **2-Stage 2.5× Zoom Grounder** (`vision.py`) | ~1.2 s | ~30 KB | High | Unlabeled canvas graphics / custom UI |
| **4** | **Fitts's-Law Ballistic Mouse** (`mouse.py`) | **~80 ms** | 0 KB | Physical px | Smooth visible glide (zero DPI drift on Windows) |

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

## Automatic Mouse Tracking (`MOUSE_TRACKING.md`) & Pluggable `SKILL.md`

- **[`MOUSE_TRACKING.md`](MOUSE_TRACKING.md):** Automatically logs verified click targets per app with window-relative coordinates so repeat clicks hit in `< 2 ms` even after moving or resizing windows.
- **Pluggable [`skills/`](skills/) (`SKILL.md` Standard):** Drop a new `skills/<my-app>/SKILL.md` file with YAML frontmatter to teach VayuTouch touch knowledge for any app! Ships with 5 built-in skills:
  - [`fast-touch-click`](skills/fast-touch-click/SKILL.md) • [`browser-touch`](skills/browser-touch/SKILL.md) • [`video-editor-touch`](skills/video-editor-touch/SKILL.md) • [`paint-drawing-touch`](skills/paint-drawing-touch/SKILL.md) • [`windows-desktop-touch`](skills/windows-desktop-touch/SKILL.md)

---

## Controls & Safety

| Action | Shortcut / Command |
| --- | --- |
| Live Mic ON / OFF | `Ctrl + Space` (`Cmd + Shift + Space` on macOS) or click HUD **● Mic / ■ Stop** |
| Type a Command | Click the frosted input pill in the Liquid Glass HUD + `Enter` |
| Clear On-Screen Drawings | Say *"Clear drawings"* / *"മായ്ക്കൂ"* or click **Clear** |
| Change Saved Gemini API Key | `python main.py --reset-key` |
| Start with Mic Paused | `python main.py --manual` |
| Stop Immediately | `Ctrl + Shift + Q`, HUD **✕**, close CMD/Terminal **`X`**, `Ctrl + C`, `stop.cmd`, or `./stop.sh` |

**Built-in Safety Gate:** Verbally confirms before downloads/installs, bookings/payments, UAC/system security prompts, or file deletions.

---

## Contributing & License

Pull requests, macOS/Ubuntu enhancements, new `skills/*/SKILL.md` app plugins, and stars ⭐ are very welcome!  
Released under the [MIT License](LICENSE).
