"""artist.py — Instant Human-Like Pen, Vector Handwriting & Flowchart Engine.

Works seamlessly in BOTH:
  - MS Paint (auto-selects Pencil/Brush & Color via Windows UIA, detects the
    white canvas, and physically draws/hand-writes with smooth mouse drags!)
  - Persistent Screen Paintbrush Overlay (visible glowing pen nib tracing every
    stroke like a human hand — stays on screen until user asks to clear!)

Zero-wait built-in vector engines (< 2ms):
  - Single-stroke Hershey-style vector handwriting font (A-Z, 0-9, punctuation)
    so it can ACTUALLY hand-write "HI", "START", user's name, or any label!
  - Instant shapes: circle, box/square, rounded UI button, flowchart/chart
    (with handwritten START at the top!), house, car, star, arrow.
  - Fast AI Vector Planner (`gemini-3.5-flash-lite`, ~1s) for ANY custom object!
"""

from __future__ import annotations

import json
import logging
import math
import re
import threading
import time

from config import API_BASE, FAST_MODEL, SMART_MODEL, http_client, thinking_config_for
import mouse
from overlay import OverlayHUD
from vision import Vision

log = logging.getLogger("VayuTouch.artist")

# Clean single-stroke vector glyph strokes on a 0..10 x 0..10 cell (y=0 top, y=10 bottom)
GLYPHS: dict[str, list[list[tuple[float, float]]]] = {
    "A": [[(1, 10), (5, 0), (9, 10)], [(2.5, 6.5), (7.5, 6.5)]],
    "B": [[(1.5, 10), (1.5, 0), (6.5, 0), (8.5, 1.5), (8.5, 3.5), (6.5, 5), (1.5, 5)], [(6.5, 5), (9, 6.5), (9, 8.5), (6.5, 10), (1.5, 10)]],
    "C": [[(9, 2), (7, 0), (3, 0), (1, 2.5), (1, 7.5), (3, 10), (7, 10), (9, 8)]],
    "D": [[(1.5, 10), (1.5, 0), (6, 0), (8.5, 2.5), (8.5, 7.5), (6, 10), (1.5, 10)]],
    "E": [[(8.5, 0), (1.5, 0), (1.5, 10), (8.5, 10)], [(1.5, 5), (7, 5)]],
    "F": [[(8.5, 0), (1.5, 0), (1.5, 10)], [(1.5, 5), (7, 5)]],
    "G": [[(9, 2), (7, 0), (3, 0), (1, 2.5), (1, 7.5), (3, 10), (7.5, 10), (9, 8), (9, 5.5), (5.5, 5.5)]],
    "H": [[(1.5, 0), (1.5, 10)], [(8.5, 0), (8.5, 10)], [(1.5, 5), (8.5, 5)]],
    "I": [[(2.5, 0), (7.5, 0)], [(5, 0), (5, 10)], [(2.5, 10), (7.5, 10)]],
    "J": [[(3, 0), (8, 0)], [(6.5, 0), (6.5, 8), (4.5, 10), (2, 10), (1, 8.5)]],
    "K": [[(1.5, 0), (1.5, 10)], [(8.5, 0), (1.5, 5.5), (8.5, 10)]],
    "L": [[(1.5, 0), (1.5, 10), (8.5, 10)]],
    "M": [[(1, 10), (1, 0), (5, 6), (9, 0), (9, 10)]],
    "N": [[(1.5, 10), (1.5, 0), (8.5, 10), (8.5, 0)]],
    "O": [[(3, 0), (7, 0), (9, 2.5), (9, 7.5), (7, 10), (3, 10), (1, 7.5), (1, 2.5), (3, 0)]],
    "P": [[(1.5, 10), (1.5, 0), (6.5, 0), (8.5, 1.8), (8.5, 4), (6.5, 5.5), (1.5, 5.5)]],
    "Q": [[(3, 0), (7, 0), (9, 2.5), (9, 7.5), (7, 10), (3, 10), (1, 7.5), (1, 2.5), (3, 0)], [(6, 7), (9.5, 10.5)]],
    "R": [[(1.5, 10), (1.5, 0), (6.5, 0), (8.5, 1.8), (8.5, 4), (6.5, 5.5), (1.5, 5.5)], [(5.5, 5.5), (8.8, 10)]],
    "S": [[(8.5, 2), (6.5, 0), (3, 0), (1.5, 1.8), (1.5, 3.8), (3.5, 5), (7, 5.5), (8.8, 7), (8.8, 8.5), (6.8, 10), (3, 10), (1.2, 8.2)]],
    "T": [[(1, 0), (9, 0)], [(5, 0), (5, 10)]],
    "U": [[(1.5, 0), (1.5, 7.8), (3.5, 10), (6.5, 10), (8.5, 7.8), (8.5, 0)]],
    "V": [[(1, 0), (5, 10), (9, 0)]],
    "W": [[(0.5, 0), (2.8, 10), (5, 4), (7.2, 10), (9.5, 0)]],
    "X": [[(1.5, 0), (8.5, 10)], [(8.5, 0), (1.5, 10)]],
    "Y": [[(1, 0), (5, 5), (9, 0)], [(5, 5), (5, 10)]],
    "Z": [[(1.5, 0), (8.5, 0), (1.5, 10), (8.5, 10)]],
    "0": [[(3, 0), (7, 0), (8.5, 2.5), (8.5, 7.5), (7, 10), (3, 10), (1.5, 7.5), (1.5, 2.5), (3, 0)], [(2.5, 8), (7.5, 2)]],
    "1": [[(3, 2), (5.5, 0), (5.5, 10)], [(2.5, 10), (8.5, 10)]],
    "2": [[(1.5, 2.5), (3.5, 0), (7, 0), (8.5, 2), (8.5, 4), (1.5, 10), (8.8, 10)]],
    "3": [[(1.5, 1.8), (3.5, 0), (7, 0), (8.5, 2), (8.5, 3.8), (5.5, 5), (8.5, 6.5), (8.5, 8.5), (6.5, 10), (3, 10), (1.5, 8.5)]],
    "4": [[(7, 10), (7, 0), (1.5, 6.5), (9, 6.5)]],
    "5": [[(8.5, 0), (2, 0), (1.8, 4.5), (6.5, 4.5), (8.5, 6), (8.5, 8.5), (6.5, 10), (2.5, 10), (1.5, 8.5)]],
    "6": [[(8, 1.5), (6, 0), (3, 0), (1.5, 3), (1.5, 8), (3.5, 10), (7, 10), (8.5, 8), (8.5, 6), (6.5, 4.5), (1.5, 5)]],
    "7": [[(1.5, 0), (8.5, 0), (4, 10)]],
    "8": [[(3, 5), (1.5, 3.5), (1.5, 1.5), (3.5, 0), (6.5, 0), (8.5, 1.5), (8.5, 3.5), (7, 5), (3, 5), (1.5, 6.8), (1.5, 8.5), (3.5, 10), (6.5, 10), (8.5, 8.5), (8.5, 6.8), (7, 5)]],
    "9": [[(8.5, 4.5), (6.5, 5.5), (3, 5.5), (1.5, 4), (1.5, 1.8), (3.5, 0), (7, 0), (8.5, 2), (8.5, 8), (6.5, 10), (2.5, 10)]],
    "+": [[(5, 2), (5, 8)], [(2, 5), (8, 5)]],
    "-": [[(2, 5), (8, 5)]],
    "=": [[(2, 3.5), (8, 3.5)], [(2, 6.5), (8, 6.5)]],
    "!": [[(5, 0), (5, 7)], [(5, 9), (5, 10)]],
    "?": [[(2, 2.5), (3.5, 0), (7, 0), (8.5, 2), (8.5, 3.8), (5, 5.5), (5, 7)], [(5, 9), (5, 10)]],
    ".": [[(4.5, 9), (5.5, 10)]],
    ",": [[(5.5, 8.5), (4, 11)]],
    ":": [[(4.5, 3), (5.5, 3.5)], [(4.5, 8), (5.5, 8.5)]],
    ";": [[(5, 3), (5.5, 3.5)], [(5.5, 8), (4, 10.5)]],
    "/": [[(8, 0), (2, 10)]],
    "\\": [[(2, 0), (8, 10)]],
    "|": [[(5, 0), (5, 10)]],
    "_": [[(1, 10), (9, 10)]],
    "(": [[(7, 0), (4, 2.5), (3.5, 5), (4, 7.5), (7, 10)]],
    ")": [[(3, 0), (6, 2.5), (6.5, 5), (6, 7.5), (3, 10)]],
    "[": [[(7, 0), (3.5, 0), (3.5, 10), (7, 10)]],
    "]": [[(3, 0), (6.5, 0), (6.5, 10), (3, 10)]],
    "{": [[(7, 0), (4.5, 1), (4.5, 4), (2.5, 5), (4.5, 6), (4.5, 9), (7, 10)]],
    "}": [[(3, 0), (5.5, 1), (5.5, 4), (7.5, 5), (5.5, 6), (5.5, 9), (3, 10)]],
    "<": [[(8, 1.5), (2, 5), (8, 8.5)]],
    ">": [[(2, 1.5), (8, 5), (2, 8.5)]],
    "#": [[(3.5, 0.5), (2.5, 9.5)], [(7.5, 0.5), (6.5, 9.5)], [(1, 3.5), (9, 3.5)], [(1, 6.5), (9, 6.5)]],
    "$": [[(8, 2), (6, 0.5), (3, 0.5), (1.8, 2), (2.2, 4), (7.8, 6), (8.2, 8), (6, 9.5), (3, 9.5), (1.5, 8)], [(5, 0), (5, 10)]],
    "%": [[(8.5, 0.5), (1.5, 9.5)], [(2, 1.5), (3.5, 1.5), (3.5, 3), (2, 3), (2, 1.5)], [(6.5, 7), (8, 7), (8, 8.5), (6.5, 8.5), (6.5, 7)]],
    "^": [[(2, 4.5), (5, 0.5), (8, 4.5)]],
    "&": [[(8.5, 9.5), (2, 3), (2.5, 1), (5, 0.5), (6.5, 2), (2, 6.5), (2.5, 9), (5.5, 9.5), (8.5, 6.5)]],
    "*": [[(5, 1.5), (5, 8.5)], [(2, 3.2), (8, 6.8)], [(8, 3.2), (2, 6.8)]],
    "@": [[(7.5, 6.5), (6.5, 3.5), (4, 3.5), (3, 5.5), (4.2, 7.2), (6.5, 6.8), (7.8, 5.5), (8.2, 2.5), (6, 0.8), (2.5, 1.2), (1, 4.5), (1.8, 8.5), (5.5, 9.5), (8.5, 8.5)]],
    "~": [[(1, 5.5), (3, 3.5), (5, 5), (7, 6.5), (9, 4.5)]],
    "'": [[(5, 0.5), (4.5, 3)]],
    '"': [[(3.5, 0.5), (3.5, 3)], [(6.5, 0.5), (6.5, 3)]],
}


def _strip_json(raw: str) -> str:
    s = raw.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*```$", "", s)
    return s.strip()


def _interpolate(pts: list[tuple[int, int]], step_px: float = 12.0) -> list[tuple[int, int]]:
    if len(pts) < 2:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        dist = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(dist / step_px))
        for k in range(1, n + 1):
            t = k / n
            out.append((int(x0 + (x1 - x0) * t), int(y0 + (y1 - y0) * t)))
    return out


def _rounded_rect_points(x1: float, y1: float, x2: float, y2: float, radius: float = 35.0) -> list[list[float]]:
    r = min(radius, abs(x2 - x1) * 0.42, abs(y2 - y1) * 0.42)
    pts: list[list[float]] = []
    corners = [
        (x2 - r, y1 + r, -math.pi / 2, 0.0),
        (x2 - r, y2 - r, 0.0, math.pi / 2),
        (x1 + r, y2 - r, math.pi / 2, math.pi),
        (x1 + r, y1 + r, math.pi, 1.5 * math.pi),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(6):
            ang = a0 + (a1 - a0) * (i / 5.0)
            pts.append([cx + math.cos(ang) * r, cy + math.sin(ang) * r])
    pts.append(pts[0])
    return pts


def _circle_points(cx: float, cy: float, r: float, segments: int = 32) -> list[list[float]]:
    return [[cx + math.cos(2 * math.pi * i / segments) * r, cy + math.sin(2 * math.pi * i / segments) * r] for i in range(segments + 1)]


def text_to_norm_strokes(text: str, cx: float, cy: float, char_h: float = 90.0) -> list[list[list[float]]]:
    """Converts text into clean centered vector strokes on a 0..1000 space!"""
    clean = text.strip().upper()
    if not clean:
        return []
    char_w = char_h * 0.72
    gap = char_h * 0.28
    total_w = len(clean) * char_w + max(0, len(clean) - 1) * gap
    # Auto-shrink if text is long so it stays inside bounds!
    if total_w > 780:
        scale = 780.0 / total_w
        char_h *= scale
        char_w *= scale
        gap *= scale
        total_w = 780.0

    start_x = cx - total_w / 2.0
    top_y = cy - char_h / 2.0
    strokes: list[list[list[float]]] = []
    for idx, ch in enumerate(clean):
        ox = start_x + idx * (char_w + gap)
        glyph = GLYPHS.get(ch)
        if not glyph:
            continue
        for st in glyph:
            strokes.append([[ox + px / 10.0 * char_w, top_y + py / 10.0 * char_h] for (px, py) in st])
    return strokes


def select_paint_tool(vision: Vision, tool: str = "brush", color: str = "") -> str:
    """Finds & clicks MS Paint's Brush/Pencil/Eraser tool and Color swatch via UIA + SendInput!"""
    notes = []
    vision.focus_window_matching("paint")
    vision.scan_uia(scope="active", max_items=65, max_depth=6, time_budget_s=0.35)

    tool_aliases = {
        "brush": ("brush", "brushes", "ബ്രഷ്"),
        "pencil": ("pencil", "പെൻസിൽ"),
        "eraser": ("eraser", "ഇറേസർ"),
        "fill": ("fill with color", "fill"),
        "text": ("text", "ടെക്സ്റ്റ്"),
    }
    if tool:
        wanted = tool_aliases.get(tool.lower(), (tool.lower(),))
        el = None
        for alias in wanted:
            el = vision.find_element_by_name(alias)
            if el:
                break
        if el:
            mouse.click_at(el.cx, el.cy, clicks=1, glide_s=0.08)
            time.sleep(0.12)
            notes.append(f"selected {el.name}")
        else:
            notes.append(f"tool '{tool}' not in UIA")

    if color:
        el_c = vision.find_element_by_name(color)
        if el_c:
            mouse.click_at(el_c.cx, el_c.cy, clicks=1, glide_s=0.08)
            time.sleep(0.10)
            notes.append(f"color {el_c.name}")
    return ", ".join(notes) or "ok"


def resolve_target(vision: Vision, target: str) -> str:
    t = (target or "auto").lower().strip()
    if t in ("paint", "overlay"):
        return t
    fg = vision.foreground_title().lower()
    return "paint" if "paint" in fg else "overlay"


def build_shape_plan(shape: str, label: str = "") -> dict:
    """Instant 0.00s crisp vector plans for every common shape & diagram!"""
    s = shape.lower().strip()
    lbl = (label or "").strip()

    if s in ("circle", "വട്ടം", "oval"):
        shapes: list[dict] = [{"type": "circle", "cx": 500, "cy": 500, "r": 220, "color": "#00E5FF"}]
        if lbl:
            shapes.append({"type": "handwriting", "cx": 500, "cy": 500, "text": lbl, "char_h": 75, "color": "#FFFFFF"})
        return {"title": "Circle", "shapes": shapes}

    if s in ("box", "square", "rect", "ചതുരം"):
        shapes = [{"type": "rect", "x1": 240, "y1": 280, "x2": 760, "y2": 720, "color": "#00E5FF"}]
        if lbl:
            shapes.append({"type": "handwriting", "cx": 500, "cy": 500, "text": lbl, "char_h": 80, "color": "#FFFFFF"})
        return {"title": f"Box {lbl}".strip(), "shapes": shapes}

    if s in ("button", "rounded_button", "ബട്ടൺ"):
        txt = lbl or "CLICK"
        return {
            "title": f"Button ({txt})",
            "shapes": [
                {"type": "rounded_rect", "x1": 180, "y1": 370, "x2": 820, "y2": 630, "r": 65, "color": "#00E5FF", "fill": "#0F172A"},
                {"type": "handwriting", "cx": 500, "cy": 500, "text": txt, "char_h": 80, "color": "#FFFFFF"},
            ],
        }

    if s in ("flowchart", "chart", "ചാർട്ട്", "diagram", "mindmap", "mind_map"):
        top_txt = lbl or "START"
        return {
            "title": f"Flowchart ({top_txt})",
            "shapes": [
                # Top START rounded pill + real handwritten letters inside!
                {"type": "rounded_rect", "x1": 310, "y1": 80, "x2": 690, "y2": 220, "r": 55, "color": "#22C55E", "fill": "#0F172A"},
                {"type": "handwriting", "cx": 500, "cy": 150, "text": top_txt, "char_h": 58, "color": "#FFFFFF"},
                # Arrow 1
                {"type": "arrow", "x1": 500, "y1": 220, "x2": 500, "y2": 320, "color": "#00E5FF"},
                # Process Box
                {"type": "rect", "x1": 270, "y1": 320, "x2": 730, "y2": 465, "color": "#00E5FF", "fill": "#0F172A"},
                {"type": "handwriting", "cx": 500, "cy": 392, "text": "STEP 1", "char_h": 52, "color": "#FFFFFF"},
                # Arrow 2
                {"type": "arrow", "x1": 500, "y1": 465, "x2": 500, "y2": 560, "color": "#00E5FF"},
                # Decision Diamond
                {"type": "polygon", "points": [[500, 560], [720, 665], [500, 770], [280, 665]], "color": "#FACC15", "fill": "#0F172A"},
                {"type": "handwriting", "cx": 500, "cy": 665, "text": "OK?", "char_h": 52, "color": "#FFFFFF"},
                # Arrow 3 + END pill
                {"type": "arrow", "x1": 500, "y1": 770, "x2": 500, "y2": 845, "color": "#FF4D8D"},
                {"type": "rounded_rect", "x1": 340, "y1": 845, "x2": 660, "y2": 955, "r": 45, "color": "#FF4D8D", "fill": "#0F172A"},
                {"type": "handwriting", "cx": 500, "cy": 900, "text": "END", "char_h": 50, "color": "#FFFFFF"},
            ],
        }

    if s in ("house", "വീട്", "home"):
        return {
            "title": "House",
            "shapes": [
                {"type": "polygon", "points": [[620, 235], [685, 235], [685, 395], [620, 355]], "color": "#F59E0B"},
                {"type": "polygon", "points": [[500, 185], [205, 450], [795, 450]], "color": "#FF4D8D"},
                {"type": "rect", "x1": 255, "y1": 450, "x2": 745, "y2": 825, "color": "#00E5FF"},
                {"type": "rect", "x1": 445, "y1": 625, "x2": 555, "y2": 825, "color": "#FACC15"},
                {"type": "rect", "x1": 305, "y1": 520, "x2": 405, "y2": 620, "color": "#38BDF8"},
                {"type": "line", "x1": 355, "y1": 520, "x2": 355, "y2": 620, "color": "#38BDF8"},
                {"type": "line", "x1": 305, "y1": 570, "x2": 405, "y2": 570, "color": "#38BDF8"},
                {"type": "rect", "x1": 595, "y1": 520, "x2": 695, "y2": 620, "color": "#38BDF8"},
                {"type": "line", "x1": 645, "y1": 520, "x2": 645, "y2": 620, "color": "#38BDF8"},
                {"type": "line", "x1": 595, "y1": 570, "x2": 695, "y2": 570, "color": "#38BDF8"},
                {"type": "circle", "cx": 825, "cy": 210, "r": 50, "color": "#FACC15"},
                {"type": "line", "x1": 135, "y1": 825, "x2": 865, "y2": 825, "color": "#22C55E"},
            ],
        }

    if s in ("car", "കാർ"):
        return {
            "title": "Car",
            "shapes": [
                {"type": "rounded_rect", "x1": 160, "y1": 500, "x2": 840, "y2": 680, "r": 36, "color": "#00E5FF"},
                {"type": "polygon", "points": [[290, 500], [370, 355], [630, 355], [720, 500]], "color": "#38BDF8"},
                {"type": "line", "x1": 500, "y1": 355, "x2": 500, "y2": 500, "color": "#FFFFFF"},
                {"type": "circle", "cx": 310, "cy": 690, "r": 72, "color": "#FACC15"},
                {"type": "circle", "cx": 690, "cy": 690, "r": 72, "color": "#FACC15"},
                {"type": "line", "x1": 110, "y1": 765, "x2": 890, "y2": 765, "color": "#22C55E"},
            ],
        }

    if s in ("star", "നക്ഷത്രം"):
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            r = 280 if i % 2 == 0 else 115
            pts.append([500 + math.cos(ang) * r, 500 + math.sin(ang) * r])
        return {"title": "Star", "shapes": [{"type": "polygon", "points": pts, "color": "#FACC15"}]}

    if s in ("arrow", "അമ്പടയാളം"):
        return {"title": "Arrow", "shapes": [{"type": "arrow", "x1": 220, "y1": 500, "x2": 780, "y2": 500, "color": "#00E5FF"}]}

    return {"title": "Circle", "shapes": [{"type": "circle", "cx": 500, "cy": 500, "r": 200, "color": "#00E5FF"}]}


def build_handwriting_plan(text: str, cx: float = 500, cy: float = 500, size: float = 130.0, color: str = "#00E5FF") -> dict:
    return {
        "title": f"Write {text}",
        "shapes": [{"type": "handwriting", "cx": cx, "cy": cy, "text": text, "char_h": size, "color": color}],
    }


def plan_drawing(api_key: str, subject: str, target: str = "overlay") -> dict:
    """Fast built-in template OR ~1s Gemini 3.5 Flash-Lite Vector Planner."""
    low = subject.lower().strip()
    for key, shp in (
        ("flowchart", "flowchart"), ("chart", "flowchart"), ("ചാർട്ട്", "flowchart"),
        ("button", "button"), ("ബട്ടൺ", "button"),
        ("house", "house"), ("വീട്", "house"),
        ("car", "car"), ("കാർ", "car"),
        ("star", "star"),
    ):
        if low == key or (key in low and len(low.split()) <= 4):
            return build_shape_plan(shp)

    prompt = f"""Design a crisp, well-proportioned vector sketch of: "{subject}" on a 0..1000 square canvas (keep inside 150..850).
Return ONLY valid JSON:
{{"title":"...","shapes":[{{"type":"rect"|"rounded_rect"|"circle"|"line"|"arrow"|"polygon"|"polyline"|"handwriting","x1":0,"y1":0,"x2":0,"y2":0,"cx":500,"cy":500,"r":60,"points":[[x,y]],"text":"","char_h":65,"color":"#00E5FF"}}]}}
Use 4 to 14 clean shapes."""

    client = http_client()
    last_err = None
    for model in (FAST_MODEL, SMART_MODEL):
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
                "maxOutputTokens": 1200,
                "thinkingConfig": thinking_config_for(model),
            },
        }
        try:
            t0 = time.perf_counter()
            r = client.post(f"{API_BASE}/{model}:generateContent", headers={"x-goog-api-key": api_key}, json=body, timeout=18.0)
            if r.status_code in (429, 500, 503, 504):
                last_err = RuntimeError(f"{model} HTTP {r.status_code}")
                continue
            r.raise_for_status()
            parts = r.json()["candidates"][0]["content"]["parts"]
            txt = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            data = json.loads(_strip_json(txt))
            if isinstance(data.get("shapes"), list) and data["shapes"]:
                log.info("AI Artist (%s, %.2fs): %s (%d shapes)", model, time.perf_counter() - t0, data.get("title"), len(data["shapes"]))
                return data
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Could not plan drawing: {last_err}")


def _shape_to_norm_paths(sh: dict) -> list[list[list[float]]]:
    t = str(sh.get("type", "")).lower()
    if t == "handwriting":
        return text_to_norm_strokes(str(sh.get("text", "")), float(sh.get("cx", 500)), float(sh.get("cy", 500)), float(sh.get("char_h", 100)))
    if t == "rect":
        x1, y1, x2, y2 = float(sh["x1"]), float(sh["y1"]), float(sh["x2"]), float(sh["y2"])
        return [[[x1, y1], [x2, y1], [x2, y2], [x1, y2], [x1, y1]]]
    if t == "rounded_rect":
        x1, y1, x2, y2 = float(sh["x1"]), float(sh["y1"]), float(sh["x2"]), float(sh["y2"])
        return [_rounded_rect_points(x1, y1, x2, y2, float(sh.get("r", 40)))]
    if t == "line":
        return [[[float(sh["x1"]), float(sh["y1"])], [float(sh["x2"]), float(sh["y2"])]]]
    if t == "arrow":
        x1, y1, x2, y2 = float(sh["x1"]), float(sh["y1"]), float(sh["x2"]), float(sh["y2"])
        ang = math.atan2(y2 - y1, x2 - x1)
        head = 34.0
        a1 = [x2 - head * math.cos(ang - 0.45), y2 - head * math.sin(ang - 0.45)]
        a2 = [x2 - head * math.cos(ang + 0.45), y2 - head * math.sin(ang + 0.45)]
        return [[[x1, y1], [x2, y2]], [a1, [x2, y2], a2]]
    if t == "circle":
        return [_circle_points(float(sh.get("cx", 500)), float(sh.get("cy", 500)), float(sh.get("r", 80)))]
    if t == "polygon":
        pts = [[float(p[0]), float(p[1])] for p in (sh.get("points") or []) if len(p) >= 2]
        if len(pts) >= 2:
            pts.append(pts[0])
            return [pts]
    if t == "polyline":
        pts = [[float(p[0]), float(p[1])] for p in (sh.get("points") or []) if len(p) >= 2]
        if len(pts) >= 2:
            return [pts]
    return []


def render_on_overlay(ui: OverlayHUD, vision: Vision, art: dict, center_norm: tuple[float, float] | None = None) -> int:
    """Renders strokes smoothly with the animated pen nib on the persistent Screen Overlay."""
    side_px = int(min(vision.width, vision.height) * 0.56)
    if center_norm is None:
        ox = vision.left + (vision.width - side_px) // 2
        oy = vision.top + (vision.height - side_px) // 2
    else:
        cx, cy = vision.to_px(center_norm[0], center_norm[1])
        ox = max(vision.left + 20, min(vision.left + vision.width - side_px - 20, cx - side_px // 2))
        oy = max(vision.top + 60, min(vision.top + vision.height - side_px - 20, cy - side_px // 2))

    def _to_px(nx: float, ny: float) -> tuple[int, int]:
        return (ox + int(max(0.0, min(1000.0, nx)) / 1000.0 * side_px), oy + int(max(0.0, min(1000.0, ny)) / 1000.0 * side_px))

    ui.begin_drawing_group()
    drawn = 0
    for sh in art.get("shapes", []):
        stype = str(sh.get("type", "")).lower()
        color = str(sh.get("color") or "#00E5FF")
        fill = str(sh.get("fill") or "")
        if stype == "text":
            cx, cy = _to_px(float(sh.get("cx", sh.get("x1", 500))), float(sh.get("cy", sh.get("y1", 500))))
            ui.add_overlay_text(cx, cy, str(sh.get("text", "")), color=color, font_size=int(sh.get("font_size", 18)), pill=False)
            drawn += 1
            continue
        for path in _shape_to_norm_paths(sh):
            px_pts = _interpolate([_to_px(p[0], p[1]) for p in path], step_px=12.0)
            ui.animate_pen_stroke(px_pts, color=color, width=4, fill_polygon=fill if stype != "handwriting" else "")
            drawn += 1
    return drawn


def render_in_paint(ui: OverlayHUD, vision: Vision, art: dict, abort_event: threading.Event | None = None, ensure_brush: bool = True) -> int:
    """Physically draws & hand-writes inside MS Paint using native Win32 SendInput strokes!

    Uses thick visible Brush (falls back to Pencil) and clean per-stroke press/release
    settle gaps so Windows 11 MS Paint NEVER merges strokes into stray X scribbles!
    """
    vision.focus_window_matching("paint")
    time.sleep(0.12)
    if ensure_brush:
        res = select_paint_tool(vision, tool="brush")
        if "not in UIA" in res:
            res = select_paint_tool(vision, tool="pencil")
        log.info("Paint tool prep: %s", res)

    cx1, cy1, cx2, cy2 = vision.detect_paint_canvas()
    cw, ch = max(80, cx2 - cx1), max(80, cy2 - cy1)
    side = min(cw, ch)
    ox = cx1 + (cw - side) // 2
    oy = cy1 + (ch - side) // 2
    log.info("Paint canvas: (%d,%d)-(%d,%d) square=%dpx", cx1, cy1, cx2, cy2, side)

    def _to_px(nx: float, ny: float) -> tuple[int, int]:
        return (
            ox + int(max(0.0, min(1000.0, nx)) / 1000.0 * side),
            oy + int(max(0.0, min(1000.0, ny)) / 1000.0 * side),
        )

    def _hud_step(px: int, py: int):
        ui.move_pointer_px(px, py, False, "#FF4D8D", "pen")

    strokes = 0
    for sh in art.get("shapes", []):
        if abort_event and abort_event.is_set():
            break
        for path in _shape_to_norm_paths(sh):
            if abort_event and abort_event.is_set():
                break
            px_pts = _interpolate([_to_px(p[0], p[1]) for p in path], step_px=8.0)
            if len(px_pts) < 2:
                continue
            mouse.draw_paint_stroke(px_pts, step_delay=0.005, abort_event=abort_event, on_step=_hud_step)
            strokes += 1
    return strokes
