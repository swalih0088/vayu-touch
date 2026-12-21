"""overlay.py — Persistent Click-Through Human-Pen Canvas + Interactive Floating HUD.

Highlights:
- Progressive Human-Like Pen Drawing: strokes animate smoothly point-by-point
  with a visible pen tip following the ink, just like a person sketching live!
- Persistent by default: drawings STAY on screen until the user asks to erase
  them or clicks "Clear" on the HUD.
- Glowing comet-trail AI cursor with green click ripple rings.
- Floating top-center HUD with status dot, live text/command input box,
  Start/Stop, Clear, and ✕ Quit buttons (excluded from screen capture!).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import queue
import time
import tkinter as tk
from tkinter import font as tkfont

from vision import Vision

TRANSPARENT_KEY = "#010203"

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011


def _exclude_from_capture(hwnd: int) -> None:
    try:
        ctypes.windll.user32.SetWindowDisplayAffinity(wintypes.HWND(hwnd), WDA_EXCLUDEFROMCAPTURE)
    except Exception:
        pass


def _make_click_through(hwnd: int) -> None:
    user32 = ctypes.windll.user32
    style = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
    style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, style)


class OverlayHUD:
    def __init__(self, vision: Vision, on_toggle, on_text_command, on_clear, on_stop_task, on_quit):
        self.vision = vision
        self.on_toggle = on_toggle
        self.on_text_command = on_text_command
        self.on_clear = on_clear
        self.on_stop_task = on_stop_task
        self.on_quit = on_quit
        self.cmd_q: queue.Queue = queue.Queue()

        # Full-screen click-through transparent drawing canvas
        self.root = tk.Tk()
        self.root.title("VayuTouch Overlay")
        self.root.geometry(f"{vision.width}x{vision.height}+{vision.left}+{vision.top}")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=TRANSPARENT_KEY)
        self.root.attributes("-transparentcolor", TRANSPARENT_KEY)

        self.canvas = tk.Canvas(
            self.root,
            width=vision.width,
            height=vision.height,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)
        self.root.update_idletasks()
        ov_hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        _make_click_through(ov_hwnd)
        _exclude_from_capture(ov_hwnd)

        # Pointer + trail + ripple + progressive ink animations
        self.ptr_x = vision.width * 0.5
        self.ptr_y = vision.height * 0.5
        self.ptr_tx = self.ptr_x
        self.ptr_ty = self.ptr_y
        self.ptr_color = "#00E5FF"
        self.ptr_mode = "cursor"  # "cursor" | "pen"
        self.ptr_hide_at = 0.0
        self.ptr_ids: list[int] = []
        self._trail: list[tuple[float, float, float]] = []
        self._trail_ids: list[int] = []
        self._ripples: list[dict] = []
        # Completed drawing groups (for undo / clear)
        self._groups: list[list[int]] = []
        # Active progressive pen strokes queue: list of dicts
        self._pen_queue: list[dict] = []
        self._pulse_phase = 0.0
        self._dot_color = "#64748B"
        self._live_active = False

        # Sleek Interactive Top-Center HUD Pill
        self.hud = tk.Toplevel(self.root)
        self.hud.title("VayuTouch")
        self.hud.overrideredirect(True)
        self.hud.attributes("-topmost", True)
        self.hud.attributes("-alpha", 0.96)
        self.hud.configure(bg="#0B1220")
        self.hud_w, self.hud_h = 560, 52
        hx = vision.left + (vision.width - self.hud_w) // 2
        hy = vision.top + 10
        self.hud.geometry(f"{self.hud_w}x{self.hud_h}+{hx}+{hy}")

        f_main = tkfont.Font(family="Segoe UI", size=9, weight="bold")
        f_btn = tkfont.Font(family="Segoe UI", size=9, weight="bold")

        self.dot = tk.Canvas(self.hud, width=20, height=20, bg="#0B1220", highlightthickness=0)
        self.dot_glow = self.dot.create_oval(1, 1, 19, 19, fill="", outline="#334155", width=2)
        self.dot_id = self.dot.create_oval(5, 5, 15, 15, fill="#64748B", outline="")
        self.dot.pack(side="left", padx=(12, 6))

        self.status_lbl = tk.Label(
            self.hud,
            text="VayuTouch • Ctrl+Space",
            fg="#E2E8F0",
            bg="#0B1220",
            font=f_main,
            anchor="w",
            width=22,
        )
        self.status_lbl.pack(side="left", padx=(0, 6))

        # Quick text input right inside the pill (type OR speak!)
        self.entry = tk.Entry(
            self.hud,
            bg="#1E293B",
            fg="#F8FAFC",
            insertbackground="#00E5FF",
            relief="flat",
            bd=4,
            font=("Segoe UI", 9),
            width=18,
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=2)
        self.entry.bind("<Return>", self._submit_entry)

        self.btn_quit = tk.Button(
            self.hud, text="✕", command=self.on_quit,
            bg="#1E293B", fg="#CBD5E1", activebackground="#DC2626", activeforeground="white",
            relief="flat", bd=0, padx=7, pady=4, font=f_btn, cursor="hand2",
        )
        self.btn_quit.pack(side="right", padx=(2, 8))

        self.btn_clear = tk.Button(
            self.hud, text="Clear", command=self.on_clear,
            bg="#1E293B", fg="#E2E8F0", activebackground="#475569", activeforeground="white",
            relief="flat", bd=0, padx=7, pady=4, font=f_btn, cursor="hand2",
        )
        self.btn_clear.pack(side="right", padx=(2, 2))

        self.btn_toggle = tk.Button(
            self.hud, text="Mic", command=self.on_toggle,
            bg="#06B6D4", fg="#0B1120", activebackground="#0891B2", activeforeground="white",
            relief="flat", bd=0, padx=9, pady=4, font=f_btn, cursor="hand2",
        )
        self.btn_toggle.pack(side="right", padx=(2, 2))

        self._drag_off = (0, 0)
        for w in (self.hud, self.status_lbl):
            w.bind("<Button-1>", self._start_drag)
            w.bind("<B1-Motion>", self._do_drag)

        self.hud.update_idletasks()
        hud_hwnd = ctypes.windll.user32.GetParent(self.hud.winfo_id()) or self.hud.winfo_id()
        _exclude_from_capture(hud_hwnd)

        self.root.after(16, self._tick)

    def _submit_entry(self, _ev=None):
        txt = self.entry.get().strip()
        if not txt:
            return
        self.entry.delete(0, tk.END)
        self.on_text_command(txt)

    def _start_drag(self, ev):
        self._drag_off = (ev.x_root - self.hud.winfo_x(), ev.y_root - self.hud.winfo_y())

    def _do_drag(self, ev):
        self.hud.geometry(f"+{ev.x_root - self._drag_off[0]}+{ev.y_root - self._drag_off[1]}")

    # ---- Thread-safe UI API ----
    def set_status(self, text: str, color: str, running: bool) -> None:
        self.cmd_q.put(("status", text, color, running))

    def move_pointer(self, nx: float, ny: float, pulse: bool = False, color: str = "#00E5FF", mode: str = "cursor") -> None:
        self.cmd_q.put(("pointer", nx, ny, pulse, color, mode))

    def move_pointer_px(self, px: int, py: int, pulse: bool = False, color: str = "#00E5FF", mode: str = "cursor") -> None:
        nx, ny = self.vision.px_to_norm(px, py)
        self.move_pointer(nx, ny, pulse, color, mode)

    def begin_drawing_group(self) -> None:
        self.cmd_q.put(("begin_group",))

    def animate_pen_stroke(self, px_points: list[tuple[int, int]], color: str = "#00E5FF", width: int = 4, fill_polygon: str = "") -> None:
        """Queues a human-like progressive ink stroke traced visibly by the animated pen!"""
        self.cmd_q.put(("pen_stroke", px_points, color, width, fill_polygon))

    def add_overlay_text(self, px: int, py: int, text: str, color: str = "#FFFFFF", font_size: int = 16, pill: bool = True) -> None:
        self.cmd_q.put(("text", px, py, text, color, font_size, pill))

    def undo_drawing(self) -> None:
        self.cmd_q.put(("undo",))

    def clear_drawings(self) -> None:
        self.cmd_q.put(("clear",))

    def quit_ui(self) -> None:
        self.cmd_q.put(("quit",))

    # ---- Canvas rendering ----
    def _draw_cursor(self, x: float, y: float, color: str, mode: str):
        for i in self.ptr_ids:
            self.canvas.delete(i)
        self.ptr_ids.clear()
        if mode == "pen":
            # Realistic glowing digital pen nib!
            self.ptr_ids.append(self.canvas.create_oval(x - 6, y - 6, x + 6, y + 6, fill=color, outline="#FFFFFF", width=2))
            self.ptr_ids.append(self.canvas.create_line(x + 2, y - 2, x + 28, y - 34, fill="#0B1120", width=11, capstyle=tk.ROUND))
            self.ptr_ids.append(self.canvas.create_line(x + 2, y - 2, x + 28, y - 34, fill=color, width=6, capstyle=tk.ROUND))
            self.ptr_ids.append(self.canvas.create_line(x + 17, y - 21, x + 28, y - 34, fill="#FFFFFF", width=3, capstyle=tk.ROUND))
        else:
            pts = [x, y, x + 4, y + 28, x + 11, y + 21, x + 19, y + 31, x + 24, y + 27, x + 16, y + 17, x + 25, y + 14]
            shadow = [p + 2 for p in pts]
            self.ptr_ids.append(self.canvas.create_oval(x - 13, y - 13, x + 13, y + 13, outline=color, width=1, dash=(3, 3)))
            self.ptr_ids.append(self.canvas.create_polygon(shadow, fill="#090D16", outline="#090D16", width=3))
            self.ptr_ids.append(self.canvas.create_polygon(pts, fill=color, outline="#FFFFFF", width=2))
            self.ptr_ids.append(self.canvas.create_rectangle(x + 24, y + 22, x + 50, y + 38, fill="#0F172A", outline=color, width=1))
            self.ptr_ids.append(self.canvas.create_text(x + 37, y + 30, text="AI", fill="#FFFFFF", font=("Segoe UI", 8, "bold")))

    def _current_group(self) -> list[int]:
        if not self._groups:
            self._groups.append([])
        return self._groups[-1]

    def _tick(self):
        now = time.monotonic()
        try:
            while True:
                item = self.cmd_q.get_nowait()
                kind = item[0]
                if kind == "status":
                    _, text, color, running = item
                    self._dot_color, self._live_active = color, running
                    self.status_lbl.config(text=text[:30])
                    self.dot.itemconfig(self.dot_id, fill=color)
                    self.btn_toggle.config(
                        text="Stop" if running else "Mic",
                        bg="#DC2626" if running else "#06B6D4",
                        fg="white" if running else "#0B1120",
                    )
                elif kind == "pointer":
                    _, nx, ny, pulse, color, mode = item
                    tx, ty = self.vision.to_px(nx, ny)
                    self.ptr_tx, self.ptr_ty, self.ptr_color, self.ptr_mode = tx, ty, color, mode
                    self.ptr_hide_at = now + 4.0
                    if pulse:
                        self._ripples.append({"x": tx, "y": ty, "t0": now, "color": "#22C55E", "ids": []})
                elif kind == "begin_group":
                    self._groups.append([])
                elif kind == "pen_stroke":
                    _, pts, color, width, fill_poly = item
                    if len(pts) >= 2:
                        self._pen_queue.append({
                            "pts": pts,
                            "idx": 1,
                            "color": color,
                            "width": width,
                            "fill": fill_poly,
                            "group": self._current_group(),
                        })
                elif kind == "text":
                    _, px, py, text, color, font_size, pill = item
                    grp = self._current_group()
                    if pill:
                        tw = max(60, len(text) * int(font_size * 0.65) + 26)
                        th = int(font_size * 1.8)
                        grp.append(self.canvas.create_rectangle(px - tw // 2, py - th // 2, px + tw // 2, py + th // 2, fill="#0F172A", outline=color, width=2))
                    grp.append(self.canvas.create_text(px, py, text=text, fill=color if not pill else "#FFFFFF", font=("Segoe UI", font_size, "bold")))
                elif kind == "undo":
                    self._pen_queue.clear()
                    if self._groups:
                        for cid in self._groups.pop():
                            self.canvas.delete(cid)
                elif kind == "clear":
                    self._pen_queue.clear()
                    for grp in self._groups:
                        for cid in grp:
                            self.canvas.delete(cid)
                    self._groups.clear()
                elif kind == "quit":
                    self.root.destroy()
                    return
        except queue.Empty:
            pass

        # Progress active human-like pen stroke (smooth 60fps ink!)
        if self._pen_queue:
            st = self._pen_queue[0]
            pts = st["pts"]
            grp = st["group"]
            # Advance 2–3 micro-segments per 16ms frame -> crisp, human drawing pace!
            steps = 3 if len(pts) > 40 else 2
            for _ in range(steps):
                if st["idx"] >= len(pts):
                    break
                x0, y0 = pts[st["idx"] - 1]
                x1, y1 = pts[st["idx"]]
                grp.append(self.canvas.create_line(x0, y0, x1, y1, fill="#090D16", width=st["width"] + 4, capstyle=tk.ROUND))
                grp.append(self.canvas.create_line(x0, y0, x1, y1, fill=st["color"], width=st["width"], capstyle=tk.ROUND))
                self.ptr_x = self.ptr_tx = float(x1)
                self.ptr_y = self.ptr_ty = float(y1)
                self.ptr_color = st["color"]
                self.ptr_mode = "pen"
                self.ptr_hide_at = now + 2.5
                st["idx"] += 1
            if st["idx"] >= len(pts):
                if st["fill"] and len(pts) >= 3:
                    flat = [v for p in pts for v in p]
                    pid = self.canvas.create_polygon(flat, fill=st["fill"], outline=st["color"], width=st["width"])
                    self.canvas.tag_lower(pid)
                    grp.append(pid)
                self._pen_queue.pop(0)

        # Comet trail + AI cursor
        for i in self._trail_ids:
            self.canvas.delete(i)
        self._trail_ids.clear()
        self._trail = [(tx, ty, ts) for (tx, ty, ts) in self._trail if now - ts < 0.22]
        if now < self.ptr_hide_at:
            if not self._pen_queue:
                self.ptr_x += (self.ptr_tx - self.ptr_x) * 0.45
                self.ptr_y += (self.ptr_ty - self.ptr_y) * 0.45
                self._trail.append((self.ptr_x, self.ptr_y, now))
                for idx, (tx, ty, _) in enumerate(self._trail[-7:]):
                    r = max(2, int(2 + idx * 0.7))
                    self._trail_ids.append(self.canvas.create_oval(tx - r, ty - r, tx + r, ty + r, fill=self.ptr_color, outline=""))
            self._draw_cursor(self.ptr_x, self.ptr_y, self.ptr_color, self.ptr_mode)
        elif self.ptr_ids:
            for i in self.ptr_ids:
                self.canvas.delete(i)
            self.ptr_ids.clear()

        # Click ripples
        kept_r = []
        for rp in self._ripples:
            for i in rp["ids"]:
                self.canvas.delete(i)
            rp["ids"].clear()
            age = now - rp["t0"]
            if age > 0.45:
                continue
            p = age / 0.45
            rad = 10 + p * 44
            rp["ids"].append(self.canvas.create_oval(rp["x"] - rad, rp["y"] - rad, rp["x"] + rad, rp["y"] + rad, outline=rp["color"], width=max(1, int(5 * (1 - p)))))
            kept_r.append(rp)
        self._ripples = kept_r

        # Pulsing HUD mic ring
        if self._live_active:
            self._pulse_phase += 0.20
            pad = 1 + (1.0 + math.sin(self._pulse_phase)) * 1.4
            self.dot.coords(self.dot_glow, pad, pad, 20 - pad, 20 - pad)
            self.dot.itemconfig(self.dot_glow, outline=self._dot_color)
        else:
            self.dot.coords(self.dot_glow, 2, 2, 18, 18)
            self.dot.itemconfig(self.dot_glow, outline="#334155")

        self.root.after(16, self._tick)

    def run(self):
        self.root.mainloop()
