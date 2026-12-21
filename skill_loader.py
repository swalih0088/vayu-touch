"""skill_loader.py — Pluggable Markdown Agent Skills (`skills/*/SKILL.md`) Loader.

Follows the open Agent Skills (`SKILL.md`) standard used across top GitHub desktop
automation repos (GUI-Agent-Skills, Windows-MCP, Microsoft UFO2 AppAgents):
- Auto-discovers every `skills/<skill-name>/SKILL.md` file in the repository.
- Parses YAML frontmatter (`name`, `description`, `apps`, `priority`).
- Injects compact, high-signal Touch & Click Knowledge directly into Gemini Live's
  system prompt — anyone can add a new app click plugin just by dropping a `SKILL.md`!
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import re

log = logging.getLogger("VayuTouch.skills")


@dataclass
class TouchSkill:
    name: str
    description: str
    apps: list[str]
    priority: int
    body: str
    path: Path


def _parse_skill_md(path: Path) -> TouchSkill | None:
    try:
        raw = path.read_text(encoding="utf-8").strip()
    except Exception as exc:
        log.warning("Failed reading skill %s: %s", path, exc)
        return None

    name = path.parent.name
    description = ""
    apps: list[str] = ["*"]
    priority = 50
    body = raw

    m = re.match(r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n(.*)$", raw, re.DOTALL)
    if m:
        fm, body = m.group(1), m.group(2).strip()
        for line in fm.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip().lower()
            v = v.strip().strip('"').strip("'")
            if k == "name" and v:
                name = v
            elif k == "description":
                description = v
            elif k == "priority":
                try:
                    priority = int(v)
                except ValueError:
                    pass
            elif k == "apps":
                v_clean = v.strip("[]")
                parsed = [x.strip().strip('"').strip("'").lower() for x in v_clean.split(",") if x.strip()]
                if parsed:
                    apps = parsed

    return TouchSkill(
        name=name,
        description=description,
        apps=apps,
        priority=priority,
        body=body,
        path=path,
    )


class SkillRegistry:
    """Loads and serves pluggable `skills/*/SKILL.md` click & touch knowledge plugins."""

    def __init__(self, skills_dir: Path):
        self.skills_dir = Path(skills_dir)
        self.skills: list[TouchSkill] = []
        self.reload()

    def reload(self) -> int:
        found: list[TouchSkill] = []
        if self.skills_dir.exists():
            for md in sorted(self.skills_dir.glob("*/SKILL.md")):
                sk = _parse_skill_md(md)
                if sk:
                    found.append(sk)
        found.sort(key=lambda s: (-s.priority, s.name))
        self.skills = found
        log.info("Loaded %d Markdown touch-knowledge skills: %s", len(found), [s.name for s in found])
        return len(found)

    def build_prompt_block(self, max_chars: int = 3800) -> str:
        """Compiles loaded SKILL.md plugins into a tight, zero-bloat Touch Knowledge block."""
        if not self.skills:
            return ""
        chunks = ["PLUGGABLE TOUCH-KNOWLEDGE SKILLS (loaded from skills/*/SKILL.md):"]
        used = len(chunks[0])
        for sk in self.skills:
            header = f"\n### Skill: {sk.name} (apps: {', '.join(sk.apps)})"
            compact_lines = [
                ln.strip()
                for ln in sk.body.splitlines()
                if ln.strip() and not ln.strip().startswith("# ")
            ]
            snippet = header + "\n" + "\n".join(compact_lines)
            if used + len(snippet) > max_chars:
                remaining = max(0, max_chars - used - 20)
                if remaining > 120:
                    chunks.append(snippet[:remaining] + "\n...")
                break
            chunks.append(snippet)
            used += len(snippet)
        return "\n".join(chunks)

    def list_summary(self) -> list[dict]:
        return [
            {
                "name": s.name,
                "apps": s.apps,
                "priority": s.priority,
                "description": s.description,
                "file": str(s.path.name),
            }
            for s in self.skills
        ]
