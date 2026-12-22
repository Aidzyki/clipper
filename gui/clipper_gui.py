#!/usr/bin/env python3
import json
import subprocess
import tkinter as tk
from tkinter import ttk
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
    "fallback_cpu": False,
}

def run_cmd(args):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=4)
        return p.returncode == 0, p.stdout.strip(), p.stderr.strip()
    except Exception as e:
        return False, "", str(e)

def get_monitors():
    ok, out, _ = run_cmd(["hyprctl", "monitors", "-j"])
    found = []
    if ok and out:
        try:
            data = json.loads(out)
            for m in data:
                name = str(m.get("name", "")).strip()
                if not name:
                    continue
                w, h = m.get("width", 0), m.get("height", 0)
                hz = int(round(m.get("refreshRate", 60)))
                found.append((name, f"{name} ({w}x{h}@{hz}Hz)"))
        except Exception:
            pass
    for fallback in ("HDMI-A-1", "eDP-1", "DP-1", "screen"):
        if all(k != fallback for k, _ in found):
            found.append((fallback, fallback))
    return found

def get_audio_devices():
    items = ["default_output", "default_input"]
    for cmd in (["pactl", "list", "short", "sources"], ["pactl", "list", "short", "sinks"]):
        ok, out, _ = run_cmd(cmd)
        if ok and out:
            for line in out.splitlines():
                parts = line.split("\t")
                if len(parts) >= 2:
                    dev = parts[1].strip()
                    if dev and dev not in items:
                        items.append(dev)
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

def main():
    cfg = load_cfg()
    mons = get_monitors()
    mon_keys = [k for k, _ in mons]
    mon_labels = [lbl for _, lbl in mons]
    audio_items = get_audio_devices()

    root = tk.Tk()
    root.title("CLIPPER // CONFIG")
    root.configure(bg=BG)
    root.geometry("580x450")
    root.minsize(520, 420)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure(
        "Mono.TCombobox",
        fieldbackground=PANEL,
        background=BG,
        foreground=FG,
        arrowcolor=FG,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
    )
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", BG)

    header = tk.Frame(root, bg=BG, highlightbackground=BORDER, highlightthickness=1)
    header.pack(fill="x", padx=16, pady=(16, 10))
    tk.Label(header, text="CLIPPER", bg=BG, fg=FG, font=("JetBrains Mono", 14, "bold")).pack(side="left", padx=12, pady=10)
    st, w_now = service_state()
    status_lbl = tk.Label(header, text=f"SVC: {st.upper()}  ·  -w {w_now}", bg=BG, fg=MUTED, font=("JetBrains Mono", 9))
    status_lbl.pack(side="right", padx=12)

    body = tk.Frame(root, bg=BG)
    body.pack(fill="both", expand=True, padx=16)
    body.columnconfigure(1, weight=1)

    def row_label(text, r):
        tk.Label(body, text=text, bg=BG, fg=MUTED, font=("JetBrains Mono", 9), anchor="w").grid(
            row=r, column=0, sticky="w", pady=8, padx=(0, 12)
        )

    row_label("MONITOR", 0)
    current_target = str(cfg.get("target", mon_keys[0]))
    initial_mon_label = next((lbl for k, lbl in mons if k == current_target), current_target)
    mon_var = tk.StringVar(value=initial_mon_label)
    mon_values = list(mon_labels)
    if current_target not in mon_keys:
        mon_values.insert(0, current_target)
    mon_cb = ttk.Combobox(body, textvariable=mon_var, values=mon_values, style="Mono.TCombobox", font=("JetBrains Mono", 10))
    mon_cb.grid(row=0, column=1, sticky="ew", pady=8)

    row_label("FPS", 1)
    fps_var = tk.StringVar(value=str(cfg.get("fps", 60)))
    ttk.Combobox(body, textvariable=fps_var, values=["30", "60", "120", "144"], style="Mono.TCombobox", font=("JetBrains Mono", 10)).grid(
        row=1, column=1, sticky="ew", pady=8
    )

    row_label("BUFFER (SEC)", 2)
    len_var = tk.StringVar(value=str(cfg.get("length_sec", 30)))
    ttk.Combobox(body, textvariable=len_var, values=["15", "30", "45", "60", "90", "120"], style="Mono.TCombobox", font=("JetBrains Mono", 10)).grid(
        row=2, column=1, sticky="ew", pady=8
    )

    row_label("AUDIO DEV", 3)
    audio_var = tk.StringVar(value=str(cfg.get("audio", "default_output")))
    ttk.Combobox(body, textvariable=audio_var, values=audio_items, style="Mono.TCombobox", font=("JetBrains Mono", 10)).grid(
        row=3, column=1, sticky="ew", pady=8
    )

    row_label("ENCODER", 4)
    enc_var = tk.StringVar(value=str(cfg.get("encoder", "h264")))
    ttk.Combobox(body, textvariable=enc_var, values=["h264", "hevc", "av1"], state="readonly", style="Mono.TCombobox", font=("JetBrains Mono", 10)).grid(
        row=4, column=1, sticky="ew", pady=8
    )

    fb_var = tk.BooleanVar(value=bool(cfg.get("fallback_cpu", False)))
    tk.Checkbutton(
        body, text="CPU FALLBACK ON ENCODER ERROR", variable=fb_var,
        bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG, activeforeground=ACCENT,
        font=("JetBrains Mono", 9), highlightthickness=0, bd=0
    ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 4))

    log_lbl = tk.Label(root, text=f"CONFIG: {CFG_PATH}", bg=BG, fg=MUTED, font=("JetBrains Mono", 8), anchor="w")
    log_lbl.pack(fill="x", padx=18, pady=(4, 8))

    def refresh_status():
        s, w = service_state()
        status_lbl.config(text=f"SVC: {s.upper()}  ·  -w {w}")

    def parse_monitor_name(raw_val):
        raw_val = raw_val.strip()
        if not raw_val:
            return "HDMI-A-1"
        for k, lbl in mons:
            if raw_val == lbl or raw_val == k:
                return k
        return raw_val.split(" ")[0]

    def apply_cfg(restart=True):
        try:
            fps_val = int(fps_var.get().strip())
            len_val = int(len_var.get().strip())
            if fps_val <= 0 or len_val <= 0:
                raise ValueError
        except ValueError:
            log_lbl.config(fg="#d4d4d4", text="ERR: FPS и BUFFER должны быть положительными числами")
            return

        picked_mon = parse_monitor_name(mon_var.get())
        cfg["target"] = picked_mon
        cfg["fps"] = fps_val
        cfg["length_sec"] = len_val
        cfg["audio"] = audio_var.get().strip() or "default_output"
        cfg["encoder"] = enc_var.get().strip() or "h264"
        cfg["fallback_cpu"] = bool(fb_var.get())

        CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")

        if restart:
            ok, _, err = run_cmd(["systemctl", "--user", "restart", "clipper.service"])
            root.after(1000, refresh_status)
            if ok:
                log_lbl.config(fg=ACCENT, text=f"APPLIED: {picked_mon} @ {cfg['fps']}fps · audio={cfg['audio']}")
            else:
                log_lbl.config(fg="#d4d4d4", text=f"SAVED, RESTART ERR: {err[:90]}")
        else:
            log_lbl.config(fg=ACCENT, text=f"SAVED: {picked_mon}")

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
