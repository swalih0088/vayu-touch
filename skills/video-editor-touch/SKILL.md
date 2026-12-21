---
name: video-editor-touch
description: CapCut, DaVinci Resolve, and Premiere Pro instant rough-cut, timeline split, ripple trim, and panel touch skill.
apps: [capcut.exe, resolve.exe, adobe premiere pro.exe]
priority: 85
---

# Video Editor Fast-Touch & Rough-Cut Skill

- **Timeline Cuts & Rough-Cut:** Call `video_edit(action=...)` IMMEDIATELY:
  - `split` (cut clip at playhead), `rough_cut_trim` (split + skip + split), `trim_left`, `trim_right`, `delete_clip`, `play_pause`, `jump_forward`, `jump_back`, `zoom_in`, `zoom_out`, `undo`, `redo`.
- **Editor Panels & Tabs:** Use `click_text(...)` for exact tabs (`Media`, `Audio`, `Text`, `Stickers`, `Effects`, `Transitions`, `Captions`, `Filters`, `Adjust`).
- **Safety Gate:** Always ask verbal permission before clicking `Export` or deleting files outside the timeline.
