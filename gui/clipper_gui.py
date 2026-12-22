#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont

CONFIG_PATH = Path.home() / ".config/clipper/config.json"
DEFAULT_CFG = {
    "target": "screen",
    "fps": 60,
    "length_sec": 30,
    "audio": "default_output",
    "encoder": "h264",
    "fallback_cpu": False,
}

BG = "#0d0f12"
SURFACE = "#161b22"
SURFACE_HOVER = "#1e2631"
BORDER = "#30363d"
BORDER_HOVER = "#475569"
DIVIDER = "#1f242c"
TEXT = "#e6edf3"
TEXT_BRIGHT = "#f8fafc"
MUTED = "#8b949e"
SUBTEXT = "#94a3b8"
CYAN = "#67e8f9"
ACCENT = "#38bdf8"
GREEN_BG = "#052e16"
GREEN_BORDER = "#22c55e"
GREEN_TEXT = "#4ade80"
RED_BG = "#2a0f12"
RED_BORDER = "#ef4444"
RED_TEXT = "#f87171"
AMBER_BG = "#27200a"
AMBER_BORDER = "#eab308"
AMBER_TEXT = "#facc15"


def run_out(cmd, timeout=3):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except Exception:
        return 1, "", ""


def pick_mono_font(root):
    fams = set(tkfont.families(root))
    for name in (
        "JetBrains Mono",
        "JetBrainsMono Nerd Font",
        "JetBrainsMono NF",
        "Fira Code",
        "Cascadia Mono",
        "DejaVu Sans Mono",
        "Liberation Mono",
        "monospace",
    ):
        if name in fams:
            return name
    return "TkFixedFont"


def draw_rounded_rect(canvas, x1, y1, x2, y2, r, **kwargs):
    r = max(1, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [
        x1 + r, y1,
        x1 + r, y1,
        x2 - r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, splinesteps=24, **kwargs)


def load_config():
    cfg = dict(DEFAULT_CFG)
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                cfg.update(data)
        except Exception:
            pass
    return cfg


def save_config(cfg):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def detect_monitors():
    items = []
    seen = set()

    if shutil.which("hyprctl"):
        rc, out, _ = run_out(["hyprctl", "monitors", "-j"])
        if rc == 0 and out:
            try:
                for m in json.loads(out):
                    name = str(m.get("name", "")).strip()
                    if not name or name in seen:
                        continue
                    w = int(m.get("width", 0))
                    h = int(m.get("height", 0))
                    rr = round(float(m.get("refreshRate", 0)))
                    label = f"{name} ({w}x{h}@{rr}Hz)" if w and h and rr else name
                    items.append((name, label))
                    seen.add(name)
            except Exception:
                pass

    if not items and shutil.which("gpu-screen-recorder"):
        rc, out, _ = run_out(["gpu-screen-recorder", "--list-monitors"])
        if rc == 0 and out:
            for line in out.splitlines():
                parts = [p.strip() for p in line.split("|")]
                name = parts[0].split()[0] if parts and parts[0] else ""
                if not name or name in seen:
                    continue
                label = f"{name} ({parts[1]})" if len(parts) > 1 and parts[1] else name
                items.append((name, label))
                seen.add(name)

    if not items:
        drm = Path("/sys/class/drm")
        if drm.exists():
            for st in sorted(drm.glob("card*-*/status")):
                try:
                    if st.read_text(errors="ignore").strip() == "connected":
                        conn = st.parent.name.split("-", 1)[1]
                        if conn and conn not in seen:
                            items.append((conn, conn))
                            seen.add(conn)
                except Exception:
                    pass

    for fallback in ("screen", "focused"):
        if fallback not in seen:
            items.append((fallback, fallback))
            seen.add(fallback)
    return items


def detect_hw_codecs():
    if not shutil.which("gpu-screen-recorder"):
        return []
    rc, out, _ = run_out(["gpu-screen-recorder", "--info"])
    if rc != 0:
        return []
    codecs = []
    in_sec = False
    for line in out.splitlines():
        if line.startswith("section="):
            in_sec = line.strip() == "section=video_codecs"
            continue
        if in_sec:
            c = line.strip()
            if c and not c.endswith("_software") and c not in codecs:
                codecs.append(c)
    return codecs


def find_clipper_bin():
    for cand in (
        Path.home() / ".local/bin/clipper",
        Path(__file__).resolve().parent.parent / "target/release/clipper",
    ):
        if cand.exists() and os.access(cand, os.X_OK):
            return str(cand)
    return shutil.which("clipper") or str(Path.home() / ".local/bin/clipper")


class InlinePopup:
    def __init__(self, app, anchor, options, current_val, on_pick, text_color=TEXT):
        self.app = app
        self.anchor = anchor
        self.frame = tk.Frame(app.root, bg=BORDER, bd=0, highlightthickness=0)
        inner = tk.Frame(self.frame, bg=SURFACE)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        for val, label in options:
            is_sel = val == current_val
            row = tk.Label(
                inner,
                text=f"  {label}",
                anchor="w",
                bg=SURFACE_HOVER if is_sel else SURFACE,
                fg=CYAN if is_sel else text_color,
                font=(app.mono, 10, "bold" if is_sel else "normal"),
                padx=8,
                pady=6,
                cursor="hand2",
            )
            row.pack(fill="x")
            row.bind("<Enter>", lambda e, w=row: w.configure(bg=SURFACE_HOVER))
            row.bind("<Leave>", lambda e, w=row, s=is_sel: w.configure(bg=SURFACE_HOVER if s else SURFACE))
            row.bind("<Button-1>", lambda e, v=val, lbl=label: self._choose(on_pick, v, lbl))

        app.root.update_idletasks()
        root_w = app.root.winfo_width()
        root_h = app.root.winfo_height()
        ax = anchor.winfo_rootx() - app.root.winfo_rootx()
        ay = anchor.winfo_rooty() - app.root.winfo_rooty()
        aw = max(anchor.winfo_width(), 180)
        ah = anchor.winfo_height()
        ph = self.frame.winfo_reqheight()

        space_below = root_h - (ay + ah + 8)
        space_above = ay - 8
        if space_below >= ph or space_below >= space_above:
            py = min(ay + ah + 4, max(8, root_h - ph - 8))
        else:
            py = max(8, ay - ph - 4)

        px = max(8, min(ax, max(8, root_w - aw - 8)))
        pw = min(aw, max(120, root_w - 16))
        self.frame.place(x=px, y=py, width=pw)
        self.frame.lift()

    def _choose(self, cb, val, label):
        self.close()
        cb(val, label)
        return "break"

    def close(self):
        if self.app.active_popup is self:
            self.app.active_popup = None
        try:
            self.frame.destroy()
        except Exception:
            pass


class RoundedButton(tk.Canvas):
    def __init__(
        self,
        parent,
        text,
        command,
        mono,
        width=140,
        height=34,
        bg_fill=SURFACE,
        hover_fill=SURFACE_HOVER,
        border=BORDER,
        fg=TEXT,
        bold=True,
        radius=6,
    ):
        super().__init__(parent, width=width, height=height, bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        self._text = text
        self._cmd = command
        self._mono = mono
        self._bg_fill = bg_fill
        self._hover_fill = hover_fill
        self._border = border
        self._fg = fg
        self._bold = bold
        self._radius = radius
        self._hovered = False
        self._draw()

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Configure>", lambda e: self._draw())

    def _draw(self):
        self.delete("all")
        w = max(self.winfo_width(), int(self["width"]))
        h = max(self.winfo_height(), int(self["height"]))
        fill = self._hover_fill if self._hovered else self._bg_fill
        draw_rounded_rect(self, 1, 1, w - 2, h - 2, self._radius, fill=fill, outline=self._border, width=1)
        weight = "bold" if self._bold else "normal"
        fsize = 9 if h < 32 else 10
        self.create_text(w / 2, h / 2, text=self._text, fill=self._fg, font=(self._mono, fsize, weight))

    def _on_enter(self, _):
        self._hovered = True
        self._draw()

    def _on_leave(self, _):
        self._hovered = False
        self._draw()

    def _on_click(self, _):
        if callable(self._cmd):
            self._cmd()
        return "break"


class StatusBadge(tk.Canvas):
    def __init__(self, parent, mono, on_click=None):
        super().__init__(parent, width=136, height=28, bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        self._mono = mono
        self._state = "inactive"
        self._draw()
        if on_click:
            self.bind("<Button-1>", lambda e: on_click())

    def set_state(self, state):
        self._state = state
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = 136, 28
        if self._state == "active":
            fill, border, fg, txt = GREEN_BG, GREEN_BORDER, GREEN_TEXT, "SVC: ACTIVE"
        elif self._state == "starting":
            fill, border, fg, txt = AMBER_BG, AMBER_BORDER, AMBER_TEXT, "SVC: STARTING"
        else:
            fill, border, fg, txt = RED_BG, RED_BORDER, RED_TEXT, "SVC: INACTIVE"
        draw_rounded_rect(self, 1, 1, w - 2, h - 2, 6, fill=fill, outline=border, width=1)
        self.create_text(w / 2, h / 2, text=txt, fill=fg, font=(self._mono, 9, "bold"))


class RoundedDropdown(tk.Canvas):
    def __init__(self, parent, app, options, value, fg=TEXT):
        super().__init__(parent, height=32, bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        self.app = app
        self.options = options
        self.fg = fg
        self._hovered = False
        self.value = value
        self.label = self._label_for(value)
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._open_menu)

    def _label_for(self, val):
        for v, lbl in self.options:
            if v == val:
                return lbl
        return str(val)

    def set_value(self, val, lbl=None):
        self.value = val
        self.label = lbl if lbl is not None else self._label_for(val)
        self._draw()

    def _draw(self):
        self.delete("all")
        w = max(self.winfo_width(), 160)
        h = max(self.winfo_height(), 26)
        border = BORDER_HOVER if self._hovered else BORDER
        draw_rounded_rect(self, 1, 1, w - 2, h - 2, 5, fill=SURFACE, outline=border, width=1)
        fsize = 9 if h < 29 else 10
        max_chars = max(12, int((w - 42) / (fsize * 0.72)))
        txt = self.label if len(self.label) <= max_chars else self.label[: max_chars - 1] + "…"
        self.create_text(13, h / 2, anchor="w", text=txt, fill=self.fg, font=(self.app.mono, fsize))
        self.create_text(w - 13, h / 2, anchor="e", text="▾", fill=MUTED, font=(self.app.mono, fsize))

    def _on_enter(self, _):
        self._hovered = True
        self._draw()

    def _on_leave(self, _):
        self._hovered = False
        self._draw()

    def _open_menu(self, _):
        if self.app.active_popup is not None and self.app.active_popup.anchor is self:
            self.app.close_popup()
            return "break"
        self.app.open_popup(self, self.options, self.value, self.set_value, text_color=self.fg)
        return "break"


class RoundedComboEntry(tk.Canvas):
    def __init__(self, parent, app, presets, value):
        super().__init__(parent, height=32, bg=BG, highlightthickness=0, bd=0)
        self.app = app
        self.presets = [(str(p), str(p)) for p in presets]
        self._focused = False
        self._hovered = False
        self.var = tk.StringVar(value=str(value))

        self.entry = tk.Entry(
            self,
            textvariable=self.var,
            bg=SURFACE,
            fg=TEXT,
            insertbackground=ACCENT,
            selectbackground="#1d4ed8",
            selectforeground=TEXT_BRIGHT,
            font=(app.mono, 10),
            bd=0,
            highlightthickness=0,
            relief="flat",
        )
        self._win_id = self.create_window(12, 16, anchor="w", window=self.entry, height=22)

        self.arrow = tk.Label(
            self,
            text="▾",
            bg=SURFACE,
            fg=MUTED,
            font=(app.mono, 10),
            cursor="hand2",
            padx=6,
        )
        self._arr_id = self.create_window(180, 16, anchor="e", window=self.arrow, height=22)

        self.entry.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._set_focus(False))
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.arrow.bind("<Button-1>", self._open_menu)
        self.bind("<Configure>", lambda e: self._draw())

    def get(self):
        return self.var.get().strip()

    def _set_focus(self, state):
        self._focused = state
        self._draw()

    def _set_hover(self, state):
        self._hovered = state
        self._draw()

    def _draw(self):
        self.delete("bg_rect")
        w = max(self.winfo_width(), 160)
        h = max(self.winfo_height(), 26)
        fsize = 9 if h < 29 else 10
        self.entry.configure(font=(self.app.mono, fsize))
        self.arrow.configure(font=(self.app.mono, fsize))
        border = ACCENT if self._focused else (BORDER_HOVER if self._hovered else BORDER)
        draw_rounded_rect(self, 1, 1, w - 2, h - 2, 5, fill=SURFACE, outline=border, width=1, tags="bg_rect")
        self.tag_lower("bg_rect")
        inner_h = max(18, h - 8)
        self.coords(self._win_id, 13, h / 2)
        self.itemconfigure(self._win_id, width=max(60, w - 44), height=inner_h)
        self.coords(self._arr_id, w - 8, h / 2)
        self.itemconfigure(self._arr_id, height=inner_h)

    def _open_menu(self, _):
        if self.app.active_popup is not None and self.app.active_popup.anchor is self:
            self.app.close_popup()
            return "break"
        self.app.open_popup(
            self,
            self.presets,
            self.get(),
            lambda v, _l: self.var.set(v),
            text_color=TEXT,
        )
        return "break"


class RoundedCheckbox(tk.Frame):
    def __init__(self, parent, text, mono, initial=False):
        super().__init__(parent, bg=BG, cursor="hand2")
        self.checked = bool(initial)
        self.box = tk.Canvas(self, width=18, height=18, bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        self.box.pack(side="left")
        self.lbl = tk.Label(
            self,
            text=text,
            bg=BG,
            fg=SUBTEXT,
            font=(mono, 9),
            cursor="hand2",
            padx=10,
        )
        self.lbl.pack(side="left")
        self._draw()
        for w in (self, self.box, self.lbl):
            w.bind("<Button-1>", self.toggle)

    def _draw(self):
        self.box.delete("all")
        if self.checked:
            draw_rounded_rect(self.box, 1, 1, 16, 16, 3, fill=ACCENT, outline=ACCENT, width=1)
            self.box.create_line(4, 9, 7.5, 12.5, 13.5, 5, fill=BG, width=2, capstyle="round", joinstyle="round")
        else:
            draw_rounded_rect(self.box, 1, 1, 16, 16, 3, fill=SURFACE, outline=BORDER_HOVER, width=1)

    def toggle(self, _=None):
        self.checked = not self.checked
        self._draw()
        return "break"


class ClipperApp:
    def __init__(self):
        self.root = tk.Tk(className="Clipper")
        self.root.title("Clipper")
        self.root.configure(bg=BG)

        self.mono = pick_mono_font(self.root)
        self.active_popup = None
        self._layout_mode = None
        self.cfg = load_config()
        self.monitors = detect_monitors()
        self.hw_codecs = detect_hw_codecs()

        self._build_ui()
        self.root.update_idletasks()

        init_w = max(760, self.root.winfo_reqwidth())
        init_h = max(420, self.root.winfo_reqheight() + 8)
        self.root.geometry(f"{init_w}x{init_h}")
        self.root.minsize(560, 320)

        self.root.bind("<Button-1>", self._on_root_click)
        self.root.bind("<Escape>", lambda e: self.close_popup())
        self.root.bind("<Configure>", self._on_resize)
        self._poll_service()

    def _build_ui(self):
        self.outer = tk.Frame(self.root, bg=BG, padx=26, pady=18)
        self.outer.pack(fill="both", expand=True)
        self.outer.columnconfigure(0, weight=1)
        self.outer.rowconfigure(2, weight=1)

        # Row 0: Header
        self.hdr = tk.Frame(self.outer, bg=BG)
        self.hdr.grid(row=0, column=0, sticky="ew")
        tk.Label(
            self.hdr,
            text="CLIPPER",
            bg=BG,
            fg=TEXT_BRIGHT,
            font=(self.mono, 16, "bold"),
        ).pack(side="left")
        self.badge = StatusBadge(self.hdr, self.mono, on_click=self._refresh_service_once)
        self.badge.pack(side="right")

        # Row 1: Divider
        self.divider = tk.Frame(self.outer, bg=DIVIDER, height=1)
        self.divider.grid(row=1, column=0, sticky="ew", pady=(12, 12))

        # Row 2: Form grid
        self.form = tk.Frame(self.outer, bg=BG)
        self.form.grid(row=2, column=0, sticky="nsew")
        self.form.columnconfigure(0, minsize=148)
        self.form.columnconfigure(1, weight=1)
        for r in range(5):
            self.form.rowconfigure(r, weight=1)

        self._labels = []
        self._fields = []

        def add_label(text, row):
            lbl = tk.Label(
                self.form,
                text=text,
                bg=BG,
                fg=MUTED,
                anchor="w",
                font=(self.mono, 10),
            )
            lbl.grid(row=row, column=0, sticky="w", pady=5)
            self._labels.append(lbl)

        # 0: MONITOR
        add_label("MONITOR", 0)
        cur_target = str(self.cfg.get("target", "screen"))
        mon_opts = list(self.monitors)
        if all(v != cur_target for v, _ in mon_opts):
            mon_opts.insert(0, (cur_target, cur_target))
        self.mon_dd = RoundedDropdown(self.form, self, mon_opts, cur_target, fg=TEXT)
        self.mon_dd.grid(row=0, column=1, sticky="ew", pady=5)
        self._fields.append(self.mon_dd)

        # 1: FPS
        add_label("FPS", 1)
        self.fps_inp = RoundedComboEntry(self.form, self, [60, 30, 120, 144], self.cfg.get("fps", 60))
        self.fps_inp.grid(row=1, column=1, sticky="ew", pady=5)
        self._fields.append(self.fps_inp)

        # 2: BUFFER (SEC)
        add_label("BUFFER (SEC)", 2)
        self.buf_inp = RoundedComboEntry(self.form, self, [30, 15, 45, 60], self.cfg.get("length_sec", 30))
        self.buf_inp.grid(row=2, column=1, sticky="ew", pady=5)
        self._fields.append(self.buf_inp)

        # 3: AUDIO DEV
        add_label("AUDIO DEV", 3)
        audio_presets = ["default_output", "default_output|default_input", "default_input"]
        cur_audio = str(self.cfg.get("audio", "default_output"))
        if cur_audio and cur_audio not in audio_presets:
            audio_presets.insert(0, cur_audio)
        self.audio_inp = RoundedComboEntry(self.form, self, audio_presets, cur_audio)
        self.audio_inp.grid(row=3, column=1, sticky="ew", pady=5)
        self._fields.append(self.audio_inp)

        # 4: ENCODER
        add_label("ENCODER", 4)
        enc_opts = []
        for codec in ("h264", "hevc", "av1"):
            if not self.hw_codecs or codec in self.hw_codecs:
                enc_opts.append((codec, f"{codec} (hardware VA-API / NVENC)"))
            else:
                enc_opts.append((codec, f"{codec} (not detected on GPU)"))
        cur_enc = str(self.cfg.get("encoder", "h264")) or "h264"
        self.enc_dd = RoundedDropdown(self.form, self, enc_opts, cur_enc, fg=CYAN)
        self.enc_dd.grid(row=4, column=1, sticky="ew", pady=5)
        self._fields.append(self.enc_dd)

        # Row 3: Checkbox
        self.fb_chk = RoundedCheckbox(
            self.outer,
            "CPU FALLBACK ON ENCODER ERROR (выключено ради FPS)",
            self.mono,
            initial=bool(self.cfg.get("fallback_cpu", False)),
        )
        self.fb_chk.grid(row=3, column=0, sticky="w", pady=(12, 12))

        # Row 4: Bottom buttons
        self.btns = tk.Frame(self.outer, bg=BG)
        self.btns.grid(row=4, column=0, sticky="ew")

        self.btn_apply = RoundedButton(
            self.btns,
            text="APPLY & RESTART",
            command=self.apply_and_restart,
            mono=self.mono,
            width=168,
            height=36,
            bg_fill=TEXT_BRIGHT,
            hover_fill="#e2e8f0",
            border=TEXT_BRIGHT,
            fg="#0b0f17",
            bold=True,
        )
        self.btn_apply.pack(side="left")

        self.btn_save = RoundedButton(
            self.btns,
            text="SAVE CLIP",
            command=self.save_clip,
            mono=self.mono,
            width=126,
            height=36,
            bg_fill=SURFACE,
            hover_fill=SURFACE_HOVER,
            border=ACCENT,
            fg=ACCENT,
            bold=True,
        )
        self.btn_save.pack(side="left", padx=(12, 0))

        self.toast = tk.Label(self.btns, text="", bg=BG, fg=GREEN_TEXT, font=(self.mono, 9))
        self.toast.pack(side="left", padx=14)

        self.btn_quit = RoundedButton(
            self.btns,
            text="QUIT",
            command=self.root.destroy,
            mono=self.mono,
            width=90,
            height=36,
            bg_fill=SURFACE,
            hover_fill=SURFACE_HOVER,
            border=BORDER,
            fg=SUBTEXT,
            bold=False,
        )
        self.btn_quit.pack(side="right")

    def _on_resize(self, event):
        if event.widget is not self.root:
            return
        if self.active_popup is not None:
            self.close_popup()
        h = event.height
        if h >= 410:
            mode = ("normal", 18, 12, 5, 32, 12, 36)
        elif h >= 360:
            mode = ("compact", 12, 8, 3, 28, 8, 32)
        else:
            mode = ("tight", 8, 5, 2, 26, 6, 28)

        if mode[0] == self._layout_mode:
            return
        self._layout_mode = mode[0]
        _, outer_py, div_py, row_py, field_h, chk_py, btn_h = mode
        self.outer.configure(pady=outer_py)
        self.divider.grid_configure(pady=(div_py, div_py))
        for lbl in self._labels:
            lbl.grid_configure(pady=row_py)
        for fld in self._fields:
            fld.configure(height=field_h)
            fld.grid_configure(pady=row_py)
        self.fb_chk.grid_configure(pady=(chk_py, chk_py))
        for b in (self.btn_apply, self.btn_save, self.btn_quit):
            b.configure(height=btn_h)

    def open_popup(self, anchor, options, current_val, on_pick, text_color=TEXT):
        self.close_popup()
        self.active_popup = InlinePopup(self, anchor, options, current_val, on_pick, text_color=text_color)

    def close_popup(self):
        if self.active_popup is not None:
            self.active_popup.close()

    def _is_in_popup(self, widget):
        if self.active_popup is None:
            return False
        w = widget
        while w is not None:
            if w is self.active_popup.frame:
                return True
            w = getattr(w, "master", None)
        return False

    def _on_root_click(self, event):
        if not self._is_in_popup(event.widget):
            self.close_popup()

    def _show_toast(self, text, color=GREEN_TEXT, ms=3000):
        self.toast.configure(text=text, fg=color)
        if ms:
            self.root.after(ms, lambda t=text: self.toast.configure(text="") if self.toast.cget("text") == t else None)

    def _refresh_service_once(self):
        def worker():
            rc, out, _ = run_out(["systemctl", "--user", "is-active", "clipper.service"])
            st = "active" if (rc == 0 and out == "active") else ("starting" if out == "activating" else "inactive")
            self.root.after(0, lambda: self.badge.set_state(st))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_service(self):
        self._refresh_service_once()
        self.root.after(3000, self._poll_service)

    def apply_and_restart(self):
        self.close_popup()
        try:
            fps = max(15, min(240, int(self.fps_inp.get())))
        except ValueError:
            self._show_toast("Invalid FPS", RED_TEXT)
            return
        try:
            length_sec = max(5, min(300, int(self.buf_inp.get())))
        except ValueError:
            self._show_toast("Invalid BUFFER", RED_TEXT)
            return

        new_cfg = {
            "target": self.mon_dd.value or "screen",
            "fps": fps,
            "audio": self.audio_inp.get() or "default_output",
            "length_sec": length_sec,
            "encoder": self.enc_dd.value or "h264",
            "fallback_cpu": bool(self.fb_chk.checked),
        }
        try:
            save_config(new_cfg)
        except Exception as e:
            self._show_toast(f"Write error: {e}", RED_TEXT)
            return

        self.badge.set_state("starting")
        self._show_toast("Restarting service...", AMBER_TEXT, ms=0)

        def worker():
            run_out(["systemctl", "--user", "reset-failed", "clipper.service"], timeout=5)
            rc, _, err = run_out(["systemctl", "--user", "restart", "clipper.service"], timeout=8)
            rc2, out2, _ = run_out(["systemctl", "--user", "is-active", "clipper.service"], timeout=4)
            active = rc == 0 and rc2 == 0 and out2 == "active"
            self.root.after(0, lambda: self.badge.set_state("active" if active else "inactive"))
            if active:
                self.root.after(0, lambda: self._show_toast("Applied & restarted", GREEN_TEXT))
            else:
                msg = err.splitlines()[0] if err else "Service failed"
                self.root.after(0, lambda: self._show_toast(msg[:32], RED_TEXT))

        threading.Thread(target=worker, daemon=True).start()

    def save_clip(self):
        self.close_popup()
        self._show_toast("Saving clip...", ACCENT, ms=0)

        def worker():
            clipper = find_clipper_bin()
            rc, out, _ = run_out([clipper, "save"], timeout=10)
            if rc == 0 and out:
                name = Path(out.splitlines()[-1]).name
                self.root.after(0, lambda: self._show_toast(f"Saved: {name}", GREEN_TEXT))
            else:
                self.root.after(0, lambda: self._show_toast("Buffer not running", RED_TEXT))

        threading.Thread(target=worker, daemon=True).start()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    ClipperApp().run()
