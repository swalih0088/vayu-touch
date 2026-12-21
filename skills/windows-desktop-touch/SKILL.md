---
name: windows-desktop-touch
description: Windows 11 Start Menu, File Explorer, Dialog buttons (Save and Quit, OK, Allow), and system safety touch skill.
apps: [explorer.exe, shellexperiencehost.exe, applicationframehost.exe]
priority: 75
---

# Windows 11 Desktop & Dialog Touch Skill

- **Open Apps Purely via GUI:** Always use `open_app(name=...)` (focuses existing window or opens cleanly via Windows Start Menu — never hidden shell hacks).
- **Dialog Buttons (`Save and Quit`, `Don't Save`, `Cancel`, `OK`, `Allow`):** Always use `click_text(...)` for ±1 px hit directly on the button words.
- **Close Window Safely:** Always use `close_window()` (visibly glides to the active window's Close `X` button). Never send blind `Alt+F4`.
- **Permission Gate:** Always ask the user verbally in Malayalam before downloading/installing apps (e.g., Blender), confirming Windows UAC security prompts, or deleting disk files.
