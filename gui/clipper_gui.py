#!/usr/bin/env python3
import json
import subprocess
import tkinter as tk
from pathlib import Path

CFG_PATH = Path.home() / ".config/clipper/config.json"

BG = "#0a0a0a"
PANEL = "#111111"
BORDER = "#2a2a2a"
FG = "#f2f2f2"
MUTED = "#7a7a7a"
ACCENT = "#ffffff"

DEFAULTS = {
    "target": "HDMI-A-1",
    "fps": 60,
    "audio": "default_output",
    "length_sec": 30,
    "encoder": "h264",
    "fallback_cpu": True,
}

def run_cmd(args):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=4)
        return p.returncode == 0, p.stdout.strip(), p.stderr.strip()
    except Exception as e:
        return False, "", str(e)

def get_monitors():
    ok, out, _ = run_cmd(["hyprctl", "monitors", "-j"])
    if not ok or not out:
        return [("screen", "Default Screen")]
    try:
        data = json.loads(out)
        res = []
        for m in data:
            name = m.get("name", "screen")
            w, h = m.get("width", 0), m.get("height", 0)
            hz = int(round(m.get("refreshRate", 60)))
            res.append((name, f"{name}  ·  {w}x{h}@{hz}Hz"))
        return res or [("screen", "Default Screen")]
    except Exception:
        return [("screen", "Default Screen")]

def get_audio_sinks():
    items = ["default_output"]
    ok, out, _ = run_cmd(["pactl", "list", "short", "sinks"])
    if ok and out:
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and parts[1].strip():
                name = parts[1].strip()
                if name not in items:
                    items.append(name)
    return items

def load_cfg():
    cfg = dict(DEFAULTS)
    if CFG_PATH.exists():
        try:
            loaded = json.loads(CFG_PATH.read_text())
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except Exception:
            pass
    return cfg

def service_state():
    ok, out, _ = run_cmd(["systemctl", "--user", "is-active", "clipper.service"])
    state = out if out else ("active" if ok else "inactive")
    _, gsr, _ = run_cmd(["pgrep", "-fa", "gpu-screen-recorder"])
    active_w = "—"
    if gsr:
        parts = gsr.split()
        if "-w" in parts:
            i = parts.index("-w")
            if i + 1 < len(parts):
                active_w = parts[i + 1]
    return state, active_w

class MonoSelect(tk.Frame):
    def __init__(self, parent, values, initial, on_change=None):
        super().__init__(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        self.values = list(values)
        self.idx = 0
        for i, v in enumerate(self.values):
            if str(v) == str(initial):
                self.idx = i
                break
        self.on_change = on_change
        self.lbl = tk.Label(self, text="", bg=PANEL, fg=FG, font=("JetBrains Mono", 10), anchor="w", padx=10)
        self.lbl.pack(side="left", fill="x", expand=True)
        btn_prev = tk.Button(self, text="<", bg=BG, fg=MUTED, activebackground=PANEL, activeforeground=FG,
                             bd=0, padx=8, font=("JetBrains Mono", 10), command=self.prev)
        btn_next = tk.Button(self, text=">", bg=BG, fg=MUTED, activebackground=PANEL, activeforeground=FG,
                             bd=0, padx=8, font=("JetBrains Mono", 10), command=self.next)
        btn_next.pack(side="right")
        btn_prev.pack(side="right")
        self._sync()

    def _sync(self):
        self.lbl.config(text=str(self.values[self.idx]) if self.values else "")
        if self.on_change:
            self.on_change(self.get())

    def prev(self):
        if not self.values:
            return
        self.idx = (self.idx - 1) % len(self.values)
        self._sync()

    def next(self):
        if not self.values:
            return
        self.idx = (self.idx + 1) % len(self.values)
        self._sync()

    def get(self):
        return self.values[self.idx] if self.values else ""

def main():
    cfg = load_cfg()
    mons = get_monitors()
    mon_keys = [k for k, _ in mons]
    mon_labels = [lbl for _, lbl in mons]
    sinks = get_audio_sinks()

    root = tk.Tk()
    root.title("CLIPPER // CONFIG")
    root.configure(bg=BG)
    root.geometry("540x430")
    root.minsize(500, 410)

    header = tk.Frame(root, bg=BG, highlightbackground=BORDER, highlightthickness=1)
    header.pack(fill="x", padx=16, pady=(16, 10))
    tk.Label(header, text="CLIPPER", bg=BG, fg=FG, font=("JetBrains Mono", 14, "bold")).pack(side="left", padx=12, pady=10)
    st, w_now = service_state()
    status_lbl = tk.Label(header, text=f"SVC: {st.upper()}  ·  -w {w_now}", bg=BG, fg=MUTED, font=("JetBrains Mono", 9))
    status_lbl.pack(side="right", padx=12)

    body = tk.Frame(root, bg=BG)
    body.pack(fill="both", expand=True, padx=16)

    def row_label(text, r):
        tk.Label(body, text=text, bg=BG, fg=MUTED, font=("JetBrains Mono", 9), anchor="w").grid(
            row=r, column=0, sticky="w", pady=7, padx=(0, 12)
        )

    body.columnconfigure(1, weight=1)

    row_label("MONITOR", 0)
    cur_mon = str(cfg.get("target", mon_keys[0]))
    cur_lbl = next((lbl for k, lbl in mons if k == cur_mon), mon_labels[0])
    mon_sel = MonoSelect(body, mon_labels, cur_lbl)
    mon_sel.grid(row=0, column=1, sticky="ew", pady=7)

    row_label("FPS", 1)
    fps_sel = MonoSelect(body, [30, 60, 120, 144], cfg.get("fps", 60))
    fps_sel.grid(row=1, column=1, sticky="ew", pady=7)

    row_label("BUFFER (SEC)", 2)
    len_sel = MonoSelect(body, [15, 30, 45, 60, 90, 120], cfg.get("length_sec", 30))
    len_sel.grid(row=2, column=1, sticky="ew", pady=7)

    row_label("AUDIO SINK", 3)
    audio_sel = MonoSelect(body, sinks, cfg.get("audio", "default_output"))
    audio_sel.grid(row=3, column=1, sticky="ew", pady=7)

    row_label("ENCODER", 4)
    enc_sel = MonoSelect(body, ["h264", "hevc", "av1"], cfg.get("encoder", "h264"))
    enc_sel.grid(row=4, column=1, sticky="ew", pady=7)

    fb_var = tk.BooleanVar(value=bool(cfg.get("fallback_cpu", True)))
    fb_btn = tk.Checkbutton(
        body, text="CPU FALLBACK ON ENCODER ERROR", variable=fb_var,
        bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG, activeforeground=ACCENT,
        font=("JetBrains Mono", 9), highlightthickness=0, bd=0
    )
    fb_btn.grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 4))

    log_lbl = tk.Label(root, text=str(CFG_PATH), bg=BG, fg=MUTED, font=("JetBrains Mono", 8), anchor="w")
    log_lbl.pack(fill="x", padx=18, pady=(4, 8))

    def refresh_status():
        s, w = service_state()
        status_lbl.config(text=f"SVC: {s.upper()}  ·  -w {w}")

    def apply_cfg(restart=True):
        picked_mon = mon_sel.get().split("  ·  ")[0].strip()
        cfg["target"] = picked_mon
        cfg["fps"] = int(fps_sel.get())
        cfg["length_sec"] = int(len_sel.get())
        cfg["audio"] = str(audio_sel.get())
        cfg["encoder"] = str(enc_sel.get())
        cfg["fallback_cpu"] = bool(fb_var.get())

        CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")

        if restart:
            ok, _, err = run_cmd(["systemctl", "--user", "restart", "clipper.service"])
            root.after(800, refresh_status)
            if ok:
                log_lbl.config(fg=ACCENT, text=f"APPLIED: {picked_mon} @ {cfg['fps']}fps · service restarted")
            else:
                log_lbl.config(fg="#d4d4d4", text=f"SAVED, RESTART ERR: {err[:90]}")
        else:
            log_lbl.config(fg=ACCENT, text=f"SAVED: {CFG_PATH}")

    def save_clip_now():
        ok, out, _ = run_cmd(["/home/zyki/project/clipper/target/release/clipper", "save"])
        log_lbl.config(fg=ACCENT if ok else "#d4d4d4", text=out or ("SAVE SENT" if ok else "SAVE FAILED"))

    actions = tk.Frame(root, bg=BG)
    actions.pack(fill="x", padx=16, pady=(0, 16))

    def mk_btn(text, cmd, primary=False):
        return tk.Button(
            actions, text=text, command=cmd,
            bg=ACCENT if primary else PANEL,
            fg=BG if primary else FG,
            activebackground="#d4d4d4" if primary else "#1d1d1d",
            activeforeground=BG if primary else ACCENT,
            relief="flat", bd=0, padx=14, pady=9,
            font=("JetBrains Mono", 9, "bold" if primary else "normal"),
            highlightbackground=BORDER, highlightthickness=1
        )

    mk_btn("APPLY & RESTART", lambda: apply_cfg(True), primary=True).pack(side="left", padx=(0, 8))
    mk_btn("SAVE CLIP", save_clip_now).pack(side="left", padx=(0, 8))
    mk_btn("QUIT", root.destroy).pack(side="right")

    root.mainloop()

if __name__ == "__main__":
    main()
