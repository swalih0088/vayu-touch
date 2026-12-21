"""memory.py — Persistent User Memory + Live Task Context for VayuTouch.

Remembers user facts (name, home city/airport, preferences) across sessions in
%APPDATA%\\VayuTouch\\memory.json (outside the open-source repo!) and
tracks active task context (e.g., flight From/To/Date/Passengers/Site) across
WebSocket reconnects so the assistant never forgets what you already told it!
"""

from __future__ import annotations

import json
import logging
import time

from config import APP_DIR

log = logging.getLogger("VayuTouch.memory")

MEMORY_FILE = APP_DIR / "memory.json"


class MemoryStore:
    def __init__(self):
        self.facts: dict[str, str] = {}
        self.session_notes: list[str] = []
        self._load()

    def _load(self) -> None:
        if not MEMORY_FILE.exists():
            return
        try:
            data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
            if isinstance(data.get("facts"), dict):
                self.facts = {str(k): str(v) for k, v in data["facts"].items() if k and v}
        except Exception as exc:
            log.warning("Could not load memory.json: %s", exc)

    def _save(self) -> None:
        try:
            payload = {"updated_at": int(time.time()), "facts": self.facts}
            MEMORY_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            log.warning("Could not save memory.json: %s", exc)

    def remember(self, key: str, value: str, permanent: bool = True) -> dict:
        k = key.strip()[:60]
        v = value.strip()[:240]
        if not k or not v:
            return {"ok": False, "error": "empty key or value"}
        if permanent:
            self.facts[k] = v
            self._save()
        note = f"{k}: {v}"
        self.session_notes = [n for n in self.session_notes if not n.startswith(f"{k}:")]
        self.session_notes.append(note)
        self.session_notes = self.session_notes[-20:]
        log.info("MEMORY SAVED (%s): %s = %s", "permanent" if permanent else "session", k, v)
        return {"ok": True, "remembered": {k: v}}

    def forget(self, key: str) -> dict:
        k = key.strip()
        removed = self.facts.pop(k, None)
        self._save()
        self.session_notes = [n for n in self.session_notes if not n.startswith(f"{k}:")]
        return {"ok": True, "removed": removed is not None}

    def prompt_block(self) -> str:
        lines = []
        if self.facts:
            lines.append("SAVED USER MEMORY (ALWAYS REMEMBER THIS!):")
            for k, v in list(self.facts.items())[:25]:
                lines.append(f"  - {k}: {v}")
        if self.session_notes:
            lines.append("CURRENT SESSION CONTEXT:")
            for n in self.session_notes[-10:]:
                lines.append(f"  - {n}")
        return "\n".join(lines) if lines else "(No saved user facts yet — remember important facts like name, home city, travel details when the user shares them!)"
