---
name: fast-touch-click
description: Core 5-Tier Fast-Touch & Mouse Tracking skill (Tier 0 MOUSE_TRACKING.md cache -> Tier 1 Pre-indexed 1080p OCR -> Tier 2 Windows UIA -> Tier 3 2.5x Zoom -> Tier 4 ControlFromPoint verify).
apps: [*]
priority: 100
---

# Fast-Touch & Mouse Tracking Skill

- **Tier 0 (`MOUSE_TRACKING.md`, < 2 ms):** Repeat buttons in the active app resolve immediately from window-relative learned coordinates and verify under cursor before clicking.
- **Tier 1 (`click_text`, ~1 ms cached / ~300 ms fresh, ±1 px):** Whenever the target has ANY visible words (`Save and Quit`, `Sign in`, `Download`, `Export`, `Accept`, `Split`), call `click_text(text=...)` FIRST!
- **Tier 2 (`click_element` / `smart_click` UIA, ±0 px):** For icon-only controls (`+` New Tab, Back, Refresh, Close `X`, Brush, Folder), prefer numbered `[id]` or `smart_click`.
- **Tier 3 (2-Stage 2.5x Zoom):** Only used automatically inside `smart_click` for unlabeled graphical icons.
- **Zero Blind Clicking:** If a text button is not found on screen, NEVER click random empty coordinates — scroll once or ask the user in Malayalam.
- **Double-Click Rule:** Always use `clicks=2` on Desktop shortcuts, File Explorer drives (`Local Disk (E:)`), and folders.
