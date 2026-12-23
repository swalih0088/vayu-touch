"""overlay.py — Persistent Click-Through Pen Canvas + Liquid Glass Floating Capsule HUD.

Cross-Platform (Windows 11, macOS, Ubuntu/Linux):
- Liquid Glass Top-Center Capsule HUD:
  * 2x supersampled anti-aliased frosted glass pill with specular top-edge sheen,
    dual-tone aqua/violet refraction rim, and real window translucency.
  * Animated pulsing live orb, frosted embedded command input box, and smooth
    hover-reactive rounded glass pill buttons (Mic/Stop, Clear, Close).
  * Fully draggable anywhere on screen and excluded from screen capture on Windows.
- Progressive Human-Like Pen Drawing Canvas:
  * Strokes animate smoothly point-by-point with a glowing pen nib and stay on screen
    until the user asks to clear them or clicks "Clear".
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import queue
import sys
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter, ImageTk

from vision import Vision

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

TRANSPARENT_KEY = "#010203"
UI_FONT = "Segoe UI" if IS_WIN else ("SF Pro Display" if IS_MAC else "DejaVu Sans")

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011


def _exclude_from_capture(hwnd: int) -> None:
    if not IS_WIN:
        return
    try:
        ctypes.windll.user32.SetWindowDisplayAffinity(wintypes.HWND(hwnd), WDA_EXCLUDEFROMCAPTURE)
    except Exception:
        pass


def _make_click_through(hwnd: int) -> None:
    if not IS_WIN:
        return
    try:
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
        style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, style)
    except Exception:
        pass


def _render_liquid_glass_capsule(w: int, h: int, bg_key_rgb=(1, 2, 3)) -> Image.Image:
    """Renders a 2x supersampled Apple-style Liquid Glass capsule with specular sheen & rim glow."""
    s = 2
    W, H = w * s, h * s
    pad = 4 * s
    r = (H - 2 * pad) // 2

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 1. Soft ambient drop-glow rim
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.rounded_rectangle(
        [pad - 2, pad - 2, W - pad + 2, H - pad + 2],
        radius=r + 2,
        outline=(56, 189, 248, 90),
        width=4,
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=4))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # 2. Frosted deep-obsidian glass body (layered vertical gradient for liquid depth)
    body = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(body)
    for y in range(pad, H - pad):
        t = (y - pad) / max(1, (H - 2 * pad - 1))
        # Upper luminous frost -> deep sapphire glass -> subtle bottom aqua bounce
        if t < 0.35:
            k = t / 0.35
            rr = int(34 * (1 - k) + 14 * k)
            gg = int(52 * (1 - k) + 25 * k)
            bb = int(78 * (1 - k) + 46 * k)
        elif t < 0.85:
            rr, gg, bb = 13, 22, 40
        else:
            k = (t - 0.85) / 0.15
            rr = int(13 * (1 - k) + 22 * k)
            gg = int(22 * (1 - k) + 42 * k)
            bb = int(40 * (1 - k) + 68 * k)
        bdraw.line([(pad, y), (W - pad, y)], fill=(rr, gg, bb, 242))

    mask = Image.new("L", (W, H), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([pad, pad, W - pad, H - pad], radius=r, fill=255)
    body.putalpha(mask)
    img = Image.alpha_composite(img, body)

    # 3. Specular liquid top highlight band (curved glass reflection)
    sheen = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(sheen)
    sdraw.rounded_rectangle(
        [pad + 14, pad + 3, W - pad - 14, pad + int((H - 2 * pad) * 0.42)],
        radius=max(6, r // 2),
        fill=(255, 255, 255, 28),
    )
    sheen = sheen.filter(ImageFilter.GaussianBlur(radius=3))
    # Clip sheen inside capsule mask
    sheen_clipped = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sheen_clipped.paste(sheen, (0, 0), mask)
    img = Image.alpha_composite(img, sheen_clipped)

    # 4. Inner frosted input-well groove (x: 224..432)
    draw = ImageDraw.Draw(img)
    ix1, iy1, ix2, iy2 = 224 * s, (h // 2 - 15) * s, 434 * s, (h // 2 + 15) * s
    draw.rounded_rectangle(
        [ix1, iy1, ix2, iy2],
        radius=15 * s,
        fill=(8, 15, 29, 215),
        outline=(125, 211, 252, 75),
        width=2,
    )

    # 5. Crisp specular outer glass border (bright frost rim)
    draw.rounded_rectangle(
        [pad, pad, W - pad, H - pad],
        radius=r,
        outline=(186, 230, 253, 155),
        width=2,
    )
    # Subtle inner refraction rim
    draw.rounded_rectangle(
        [pad + 2, pad + 2, W - pad - 2, H - pad - 2],
        radius=max(4, r - 2),
        outline=(56, 189, 248, 55),
        width=2,
    )

    # Downscale with LANCZOS for silky-smooth anti-aliasing
    small = img.resize((w, h), Image.Resampling.LANCZOS)
    if IS_WIN:
        # Composite onto Windows chroma-key outside capsule so rounded corners are crisp
        out = Image.new("RGB", (w, h), bg_key_rgb)
        out.paste(small, (0, 0), small)
        return out
    return small


def _draw_rounded_pill(canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int, r: int, **kwargs) -> int:
    pts = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1, x2, y1 + r,
        x2, y2 - r,
        x2, y2, x2 - r, y2,
        x1 + r, y2,
        x1, y2, x1, y2 - r,
        x1, y1 + r,
        x1, y1, x1 + r, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, **kwargs)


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
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self._has_overlay_canvas = True

        if IS_WIN:
            self.root.geometry(f"{vision.width}x{vision.height}+{vision.left}+{vision.top}")
            self.root.configure(bg=TRANSPARENT_KEY)
            self.root.attributes("-transparentcolor", TRANSPARENT_KEY)
        elif IS_MAC:
            # Keep root hidden/minimal on macOS so we never block desktop clicks
            self._has_overlay_canvas = False
            self.root.withdraw()
        else:
            # Ubuntu/Linux: avoid blocking clicks on non-composited X11/Wayland desktops
            self._has_overlay_canvas = False
            self.root.withdraw()

        self.canvas = tk.Canvas(
            self.root,
            width=vision.width,
            height=vision.height,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        if self._has_overlay_canvas:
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
        self.ptr_mode = "cursor"
        self.ptr_hide_at = 0.0
        self.ptr_ids: list[int] = []
        self._trail: list[tuple[float, float, float]] = []
        self._trail_ids: list[int] = []
        self._ripples: list[dict] = []
        self._groups: list[list[int]] = []
        self._pen_queue: list[dict] = []
        self._pulse_phase = 0.0
        self._dot_color = "#38BDF8"
        self._live_active = False

        # ---- Liquid Glass Top-Center Floating Capsule HUD ----
        self.hud = tk.Toplevel(self.root)
        self.hud.title("VayuTouch")
        self.hud.overrideredirect(True)
        self.hud.attributes("-topmost", True)

        self.hud_w, self.hud_h = 640, 58
        hx = vision.left + (vision.width - self.hud_w) // 2
        hy = vision.top + 12
        self.hud.geometry(f"{self.hud_w}x{self.hud_h}+{hx}+{hy}")

        if IS_WIN:
            self.hud.configure(bg=TRANSPARENT_KEY)
            self.hud.attributes("-transparentcolor", TRANSPARENT_KEY)
            self.hud.attributes("-alpha", 0.92)
            canvas_bg = TRANSPARENT_KEY
        elif IS_MAC:
            try:
                self.hud.wm_attributes("-transparent", True)
                self.hud.configure(bg="systemTransparent")
                canvas_bg = "systemTransparent"
            except Exception:
                self.hud.configure(bg="#0D1628")
                canvas_bg = "#0D1628"
            try:
                self.hud.attributes("-alpha", 0.92)
            except Exception:
                pass
        else:
            self.hud.configure(bg="#0D1628")
            canvas_bg = "#0D1628"
            try:
                self.hud.attributes("-alpha", 0.92)
            except Exception:
                pass

        self.hud_canvas = tk.Canvas(
            self.hud,
            width=self.hud_w,
            height=self.hud_h,
            bg=canvas_bg,
            highlightthickness=0,
            bd=0,
        )
        self.hud_canvas.pack(fill="both", expand=True)

        # Render anti-aliased Liquid Glass backdrop image
        glass_img = _render_liquid_glass_capsule(self.hud_w, self.hud_h)
        self._glass_photo = ImageTk.PhotoImage(glass_img)
        self.hud_canvas.create_image(0, 0, anchor="nw", image=self._glass_photo, tags=("drag",))

        # Animated Liquid Energy Orb (left side)
        self._orb_ring2 = self.hud_canvas.create_oval(16, 16, 42, 42, outline="#1E3A5F", width=1, tags=("drag",))
        self._orb_ring1 = self.hud_canvas.create_oval(20, 20, 38, 38, outline="#38BDF8", width=2, tags=("drag",))
        self._orb_core = self.hud_canvas.create_oval(24, 24, 34, 34, fill="#38BDF8", outline="#E0F2FE", width=1, tags=("drag",))

        # Brand + Live Status text
        self._brand_id = self.hud_canvas.create_text(
            48, 20, anchor="w", text="VayuTouch", fill="#F8FAFC", font=(UI_FONT, 9, "bold"), tags=("drag",)
        )
        self._status_id = self.hud_canvas.create_text(
            48, 38, anchor="w", text="Ready • Ctrl+Space", fill="#94A3B8", font=(UI_FONT, 8), tags=("drag",)
        )

        # Recessed frosted glass text input
        self._placeholder = "Type or speak..."
        self.entry = tk.Entry(
            self.hud,
            bg="#080F1D",
            fg="#94A3B8",
            insertbackground="#38BDF8",
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=(UI_FONT, 9),
        )
        self.entry.insert(0, self._placeholder)
        self.entry.bind("<FocusIn>", self._entry_focus_in)
        self.entry.bind("<FocusOut>", self._entry_focus_out)
        self.entry.bind("<Return>", self._submit_entry)
        self.hud_canvas.create_window(329, 29, window=self.entry, width=188, height=22)

        # Rounded Glass Pill Buttons (Mic/Stop, Clear, Close)
        self._mic_bg = _draw_rounded_pill(self.hud_canvas, 444, 15, 514, 43, 13, fill="#0EA5E9", outline="#7DD3FC", width=1, tags=("btn_mic",))
        self._mic_txt = self.hud_canvas.create_text(479, 29, text="● Mic", fill="#04101D", font=(UI_FONT, 8, "bold"), tags=("btn_mic",))

        self._clr_bg = _draw_rounded_pill(self.hud_canvas, 521, 15, 581, 43, 13, fill="#16233B", outline="#38547A", width=1, tags=("btn_clr",))
        self._clr_txt = self.hud_canvas.create_text(551, 29, text="Clear", fill="#E2E8F0", font=(UI_FONT, 8, "bold"), tags=("btn_clr",))

        self._cls_bg = _draw_rounded_pill(self.hud_canvas, 588, 15, 622, 43, 13, fill="#16233B", outline="#38547A", width=1, tags=("btn_cls",))
        self._cls_txt = self.hud_canvas.create_text(605, 29, text="✕", fill="#CBD5E1", font=(UI_FONT, 9, "bold"), tags=("btn_cls",))

        # Bind button clicks & hover glass glow
        self._bind_pill_btn("btn_mic", self._mic_bg, self.on_toggle, "#38BDF8", None)
        self._bind_pill_btn("btn_clr", self._clr_bg, self.on_clear, "#233658", "#16233B")
        self._bind_pill_btn("btn_cls", self._cls_bg, self.on_quit, "#B91C1C", "#16233B")

        # Smooth window drag via glass body
        self._drag_off = (0, 0)
        self.hud_canvas.tag_bind("drag", "<Button-1>", self._start_drag)
        self.hud_canvas.tag_bind("drag", "<B1-Motion>", self._do_drag)

        self.hud.update_idletasks()
        if IS_WIN:
            hud_hwnd = ctypes.windll.user32.GetParent(self.hud.winfo_id()) or self.hud.winfo_id()
            _exclude_from_capture(hud_hwnd)

        self.root.after(16, self._tick)

    def _bind_pill_btn(self, tag: str, shape_id: int, callback, hover_fill: str, base_fill: str | None):
        def _click(_ev):
            callback()

        def _enter(_ev):
            self.hud_canvas.config(cursor="hand2")
            if tag == "btn_mic":
                self.hud_canvas.itemconfig(shape_id, fill="#EF4444" if self._live_active else "#38BDF8")
            else:
                self.hud_canvas.itemconfig(shape_id, fill=hover_fill)

        def _leave(_ev):
            self.hud_canvas.config(cursor="")
            if tag == "btn_mic":
                self.hud_canvas.itemconfig(shape_id, fill="#DC2626" if self._live_active else "#0EA5E9")
            elif base_fill:
                self.hud_canvas.itemconfig(shape_id, fill=base_fill)

        self.hud_canvas.tag_bind(tag, "<Button-1>", _click)
        self.hud_canvas.tag_bind(tag, "<Enter>", _enter)
        self.hud_canvas.tag_bind(tag, "<Leave>", _leave)

    def _entry_focus_in(self, _ev=None):
        if self.entry.get() == self._placeholder:
            self.entry.delete(0, tk.END)
            self.entry.config(fg="#F8FAFC")

    def _entry_focus_out(self, _ev=None):
        if not self.entry.get().strip():
            self.entry.delete(0, tk.END)
            self.entry.insert(0, self._placeholder)
            self.entry.config(fg="#94A3B8")

    def _submit_entry(self, _ev=None):
        txt = self.entry.get().strip()
        if not txt or txt == self._placeholder:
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
        if not self._has_overlay_canvas:
            return
        for i in self.ptr_ids:
            self.canvas.delete(i)
        self.ptr_ids.clear()
        if mode == "pen":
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
            self.ptr_ids.append(self.canvas.create_rectangle(x + 24, y + 22, x + 54, y + 38, fill="#0F172A", outline=color, width=1))
            self.ptr_ids.append(self.canvas.create_text(x + 39, y + 30, text="AI", fill="#FFFFFF", font=(UI_FONT, 8, "bold")))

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
                    self.hud_canvas.itemconfig(self._status_id, text=text[:26], fill="#CBD5E1" if running else "#94A3B8")
                    self.hud_canvas.itemconfig(self._orb_core, fill=color)
                    self.hud_canvas.itemconfig(
                        self._mic_bg,
                        fill="#DC2626" if running else "#0EA5E9",
                        outline="#FCA5A5" if running else "#7DD3FC",
                    )
                    self.hud_canvas.itemconfig(
                        self._mic_txt,
                        text="■ Stop" if running else "● Mic",
                        fill="#FFFFFF" if running else "#04101D",
                    )
                elif kind == "pointer":
                    _, nx, ny, pulse, color, mode = item
                    tx, ty = self.vision.to_px(nx, ny)
                    self.ptr_tx, self.ptr_ty, self.ptr_color, self.ptr_mode = tx, ty, color, mode
                    self.ptr_hide_at = now + 4.0
                    if pulse and self._has_overlay_canvas:
                        self._ripples.append({"x": tx, "y": ty, "t0": now, "color": "#22C55E", "ids": []})
                elif kind == "begin_group":
                    self._groups.append([])
                elif kind == "pen_stroke":
                    _, pts, color, width, fill_poly = item
                    if self._has_overlay_canvas and len(pts) >= 2:
                        self._pen_queue.append({
                            "pts": pts,
                            "idx": 1,
                            "color": color,
                            "width": width,
                            "fill": fill_poly,
                            "group": self._current_group(),
                        })
                elif kind == "text":
                    if self._has_overlay_canvas:
                        _, px, py, text, color, font_size, pill = item
                        grp = self._current_group()
                        if pill:
                            tw = max(60, len(text) * int(font_size * 0.65) + 26)
                            th = int(font_size * 1.8)
                            grp.append(self.canvas.create_rectangle(px - tw // 2, py - th // 2, px + tw // 2, py + th // 2, fill="#0F172A", outline=color, width=2))
                        grp.append(self.canvas.create_text(px, py, text=text, fill=color if not pill else "#FFFFFF", font=(UI_FONT, font_size, "bold")))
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

        if self._has_overlay_canvas:
            # Progress active human-like pen stroke
            if self._pen_queue:
                st = self._pen_queue[0]
                pts = st["pts"]
                grp = st["group"]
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

        # Pulsing Liquid Glass Energy Orb
        if self._live_active:
            self._pulse_phase += 0.16
            wave1 = math.sin(self._pulse_phase) * 2.5
            wave2 = math.sin(self._pulse_phase - 0.9) * 3.2
            self.hud_canvas.coords(self._orb_ring1, 20 - wave1, 20 - wave1, 38 + wave1, 38 + wave1)
            self.hud_canvas.coords(self._orb_ring2, 16 - wave2, 16 - wave2, 42 + wave2, 42 + wave2)
            self.hud_canvas.itemconfig(self._orb_ring1, outline=self._dot_color)
            self.hud_canvas.itemconfig(self._orb_ring2, outline="#1E4B7A")
        else:
            self.hud_canvas.coords(self._orb_ring1, 20, 20, 38, 38)
            self.hud_canvas.coords(self._orb_ring2, 16, 16, 42, 42)
            self.hud_canvas.itemconfig(self._orb_ring1, outline="#334155")
            self.hud_canvas.itemconfig(self._orb_ring2, outline="#1E293B")

        self.root.after(16, self._tick)

    def run(self):
        self.root.mainloop()
