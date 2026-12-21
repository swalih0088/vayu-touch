---
name: paint-drawing-touch
description: MS Paint and Persistent Screen Overlay precision brush drawing, handwriting, and shape touch skill.
apps: [mspaint.exe, overlay]
priority: 80
---

# Paint & Screen Overlay Drawing Skill

- **Handwriting Letters, Numbers & Names:** Use `write_handwriting(text=..., target="auto")` — draws crisp Win32 `SendInput` strokes with 67 built-in glyphs (`A-Z`, `0-9`, symbols).
- **Shapes & Diagrams (House, Car, Lorry, Bike, Button, Flowchart, Mind Map):** Use `draw_on_screen(prompt=..., target="auto")` — automatically picks MS Paint Brush tool and draws inside Paint canvas when Paint is open, or draws on the persistent transparent overlay otherwise.
- **Persistence Rule:** NEVER auto-erase overlay drawings. Only call `clear_drawings()` when the user explicitly says *"മായ്ക്കൂ"* / *"clear"*.
