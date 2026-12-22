#!/usr/bin/env python3
import curses
import glob
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
HOME = Path.home()
BIN_DIR = HOME / ".local/bin"
CONFIG_DIR = HOME / ".config/clipper"
CONFIG_FILE = CONFIG_DIR / "config.json"
UNIT_DIR = HOME / ".config/systemd/user"
UNIT_FILE = UNIT_DIR / "clipper.service"
APP_DIR = HOME / ".local/share/applications"
DESKTOP_FILE = APP_DIR / "clipper-gui.desktop"

VENDOR_MAP = {
    "0x8086": "intel",
    "0x1002": "amd",
    "0x10de": "nvidia",
}


def run_out(cmd):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        return res.returncode, res.stdout.strip(), res.stderr.strip()
    except Exception:
        return 1, "", ""


def run_live(cmd):
    print("\n$ " + " ".join(cmd))
    return subprocess.run(cmd).returncode == 0


def detect_distro():
    pretty = "Linux"
    ids = []
    os_release = Path("/etc/os-release")
    if os_release.exists():
        for line in os_release.read_text(errors="ignore").splitlines():
            if line.startswith("PRETTY_NAME="):
                pretty = line.split("=", 1)[1].strip().strip("\"")
            elif line.startswith(("ID=", "ID_LIKE=")):
                val = line.split("=", 1)[1].strip().strip("\"")
                ids.extend(val.lower().split())

    pkg_mgr = "unknown"
    if shutil.which("pacman") or "arch" in ids:
        pkg_mgr = "pacman"
    elif shutil.which("apt-get") or "debian" in ids or "ubuntu" in ids:
        pkg_mgr = "apt"
    elif shutil.which("dnf") or "fedora" in ids:
        pkg_mgr = "dnf"
    elif shutil.which("zypper") or "opensuse" in ids or "suse" in ids:
        pkg_mgr = "zypper"

    aur_helper = None
    if pkg_mgr == "pacman":
        for h in ("paru", "yay"):
            if shutil.which(h):
                aur_helper = h
                break

    return {
        "pretty": pretty,
        "ids": ids,
        "pkg_mgr": pkg_mgr,
        "aur_helper": aur_helper,
    }


def detect_gpus():
    vendors = set()
    display_vendors = set()
    drm_monitors = []

    for card_path in sorted(glob.glob("/sys/class/drm/card[0-9]*")):
        base = os.path.basename(card_path)
        if "-" in base:
            continue
        vfile = Path(card_path) / "device/vendor"
        vendor = "unknown"
        if vfile.exists():
            raw = vfile.read_text(errors="ignore").strip().lower()
            vendor = VENDOR_MAP.get(raw, raw)
            if vendor in ("intel", "amd", "nvidia"):
                vendors.add(vendor)

        for st_file in sorted(glob.glob(f"/sys/class/drm/{base}-*/status")):
            try:
                if Path(st_file).read_text(errors="ignore").strip() == "connected":
                    if vendor in ("intel", "amd", "nvidia"):
                        display_vendors.add(vendor)
                    conn_dir = os.path.basename(os.path.dirname(st_file))
                    mon_name = conn_dir[len(base) + 1 :]
                    if mon_name and mon_name not in drm_monitors:
                        drm_monitors.append(mon_name)
            except Exception:
                pass

    names = []
    if shutil.which("lspci"):
        rc, out, _ = run_out(["lspci", "-nn"])
        if rc == 0:
            for line in out.splitlines():
                low = line.lower()
                if any(k in low for k in ("vga compatible", "3d controller", "display controller")):
                    part = line.split(":", 2)[-1].strip()
                    names.append(part)
                    if "[1002:" in low or "radeon" in low or "amd/ati" in low or "advanced micro devices" in low:
                        vendors.add("amd")
                    if "[8086:" in low:
                        vendors.add("intel")
                    if "[10de:" in low:
                        vendors.add("nvidia")

    monitors = []
    if shutil.which("gpu-screen-recorder"):
        rc, out, _ = run_out(["gpu-screen-recorder", "--list-monitors"])
        if rc == 0:
            for line in out.splitlines():
                m = line.split("|")[0].strip().split()[0] if line.strip() else ""
                if m and m not in monitors:
                    monitors.append(m)
    if not monitors and shutil.which("hyprctl"):
        rc, out, _ = run_out(["hyprctl", "monitors"])
        if rc == 0:
            for line in out.splitlines():
                if line.startswith("Monitor "):
                    m = line.split()[1].strip()
                    if m and m not in monitors:
                        monitors.append(m)
    for m in drm_monitors:
        if m not in monitors:
            monitors.append(m)
    for fallback in ("screen", "focused"):
        if fallback not in monitors:
            monitors.append(fallback)

    session = "wayland" if os.environ.get("WAYLAND_DISPLAY") else ("x11" if os.environ.get("DISPLAY") else "tty")
    compositor = os.environ.get("XDG_CURRENT_DESKTOP") or ("Hyprland" if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") else "Unknown")

    return {
        "vendors": sorted(vendors),
        "display_vendors": sorted(display_vendors),
        "names": names,
        "monitors": monitors,
        "session": session,
        "compositor": compositor,
    }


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


def load_existing_config():
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except Exception:
            pass
    return {}


def safe_add(win, y, x, text, attr=0):
    h, w = win.getmaxyx()
    if y < 0 or y >= h or x >= w:
        return
    avail = max(0, w - x - 1)
    if avail <= 0:
        return
    try:
        win.addstr(y, x, text[:avail], attr)
    except curses.error:
        pass


def curses_wizard(sysinfo, gpus, hw_codecs):
    def _inner(stdscr):
        curses.curs_set(0)
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_CYAN)
        curses.init_pair(2, curses.COLOR_CYAN, -1)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
        curses.init_pair(4, curses.COLOR_YELLOW, -1)
        curses.init_pair(5, curses.COLOR_WHITE, curses.COLOR_BLUE)

        gpu_label = ", ".join(v.upper() for v in gpus["vendors"]) if gpus["vendors"] else "Unknown"
        disp_label = ", ".join(v.upper() for v in gpus["display_vendors"]) if gpus["display_vendors"] else gpu_label
        codec_label = ", ".join(hw_codecs) if hw_codecs else "not detected yet (drivers needed)"
        os_pretty = sysinfo["pretty"]
        pkg_mgr = sysinfo["pkg_mgr"]
        sess_str = gpus["session"]
        comp_str = gpus["compositor"]
        is_hypr = "hypr" in comp_str.lower() or bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))

        items = [
            {"id": "drivers", "label": f"Install GPU Hardware Encoding Drivers ({gpu_label})", "checked": True, "desc": "VA-API / Vulkan / NVENC packages for AMD, Intel, or NVIDIA"},
            {"id": "deps", "label": "Install Core Dependencies (gpu-screen-recorder, ffmpeg, libnotify)", "checked": True, "desc": "Installs missing packages via system package manager"},
            {"id": "build", "label": "Build & Install Clipper CLI/Daemon (~/.local/bin/clipper)", "checked": True, "desc": "Compiles Rust release binary and installs to ~/.local/bin"},
            {"id": "gui", "label": "Install Desktop GUI & App Menu Entry (clipper-gui)", "checked": True, "desc": "Installs clipper-gui launcher and .desktop entry"},
            {"id": "service", "label": "Setup & Enable Systemd User Autostart (clipper.service)", "checked": True, "desc": "Auto-starts replay buffer after Wayland & PipeWire are ready"},
            {"id": "config", "label": "Configure Replay Buffer (Monitor / FPS / Codec / Audio)", "checked": True, "desc": "Interactive setup of ~/.config/clipper/config.json"},
            {"id": "hypr", "label": "Add Hyprland Keybind & Float Rule (SUPER+F9 + GUI float)", "checked": False, "desc": "Appends bind to ~/.config/hypr/hyprland.conf" if is_hypr else "Optional Hyprland keybind snippet"},
        ]

        idx = 0
        while True:
            stdscr.erase()
            h, w = stdscr.getmaxyx()
            title = " CLIPPER INSTALLER  |  Step 1/2: Select Components "
            safe_add(stdscr, 0, 0, title.ljust(max(1, w - 1)), curses.color_pair(1) | curses.A_BOLD)

            safe_add(stdscr, 2, 2, f"OS:          {os_pretty} ({pkg_mgr})", curses.color_pair(2))
            safe_add(stdscr, 3, 2, f"Session:     {sess_str} / {comp_str}", curses.color_pair(2))
            safe_add(stdscr, 4, 2, f"GPUs:        {gpu_label}  (Display GPU: {disp_label})", curses.color_pair(3))
            safe_add(stdscr, 5, 2, f"HW Codecs:   {codec_label}", curses.color_pair(3 if hw_codecs else 4))
            safe_add(stdscr, 6, 2, "-" * max(10, min(w - 4, 78)))

            y = 8
            for i, it in enumerate(items):
                mark = "[x]" if it["checked"] else "[ ]"
                lbl = it["label"]
                line = f" {mark} {lbl}"
                if i == idx:
                    safe_add(stdscr, y + i, 2, line.ljust(max(10, min(w - 4, 78))), curses.color_pair(5) | curses.A_BOLD)
                else:
                    safe_add(stdscr, y + i, 2, line)

            desc_y = y + len(items) + 1
            cur_desc = items[idx]["desc"]
            safe_add(stdscr, desc_y, 2, f"Info: {cur_desc}", curses.color_pair(4))
            safe_add(stdscr, h - 2, 2, "Up/Down: Move | Space: Toggle | A: Toggle All | Enter: Continue | Q: Quit", curses.A_DIM)
            stdscr.refresh()

            ch = stdscr.getch()
            if ch in (curses.KEY_UP, ord("k")):
                idx = (idx - 1) % len(items)
            elif ch in (curses.KEY_DOWN, ord("j")):
                idx = (idx + 1) % len(items)
            elif ch == ord(" "):
                items[idx]["checked"] = not items[idx]["checked"]
            elif ch in (ord("a"), ord("A")):
                target_state = not all(x["checked"] for x in items)
                for x in items:
                    x["checked"] = target_state
            elif ch in (10, 13, curses.KEY_ENTER):
                break
            elif ch in (ord("q"), ord("Q"), 27):
                return None, None

        selected = {it["id"]: it["checked"] for it in items}
        old_cfg = load_existing_config()
        monitors = gpus["monitors"]
        def_mon = old_cfg.get("target") if old_cfg.get("target") in monitors else monitors[0]

        settings = [
            {"key": "target", "label": "Capture Target", "options": monitors, "val": def_mon},
            {"key": "fps", "label": "Replay FPS", "options": [60, 30, 120, 144], "val": old_cfg.get("fps", 60) if old_cfg.get("fps", 60) in (30, 60, 120, 144) else 60},
            {"key": "length_sec", "label": "Buffer Length (sec)", "options": [30, 45, 60, 15], "val": old_cfg.get("length_sec", 30) if old_cfg.get("length_sec", 30) in (15, 30, 45, 60) else 30},
            {"key": "encoder", "label": "Video Codec", "options": ["h264", "hevc", "av1"], "val": old_cfg.get("encoder", "h264") if old_cfg.get("encoder", "h264") in ("h264", "hevc", "av1") else "h264"},
            {"key": "audio", "label": "Audio Track", "options": ["default_output", "default_output|default_input"], "val": old_cfg.get("audio", "default_output") if old_cfg.get("audio", "default_output") in ("default_output", "default_output|default_input") else "default_output"},
            {"key": "fallback_cpu", "label": "Allow CPU Fallback", "options": [False, True], "val": False},
        ]

        if selected.get("config"):
            sidx = 0
            while True:
                stdscr.erase()
                h, w = stdscr.getmaxyx()
                title = " CLIPPER INSTALLER  |  Step 2/2: Replay Buffer Settings "
                safe_add(stdscr, 0, 0, title.ljust(max(1, w - 1)), curses.color_pair(1) | curses.A_BOLD)
                safe_add(stdscr, 2, 2, "Recommended for max game FPS: 60 FPS, 30s, h264, CPU Fallback = False", curses.color_pair(3))
                safe_add(stdscr, 3, 2, "-" * max(10, min(w - 4, 78)))

                y = 5
                for i, st in enumerate(settings):
                    val_str = str(st["val"])
                    slbl = st["label"]
                    line = f" {slbl:<24} < {val_str} >"
                    if i == sidx:
                        safe_add(stdscr, y + i, 2, line.ljust(max(10, min(w - 4, 78))), curses.color_pair(5) | curses.A_BOLD)
                    else:
                        safe_add(stdscr, y + i, 2, line)

                safe_add(stdscr, h - 2, 2, "Up/Down: Move | Left/Right/Space: Change Value | Enter: Install | Q: Quit", curses.A_DIM)
                stdscr.refresh()

                ch = stdscr.getch()
                if ch in (curses.KEY_UP, ord("k")):
                    sidx = (sidx - 1) % len(settings)
                elif ch in (curses.KEY_DOWN, ord("j")):
                    sidx = (sidx + 1) % len(settings)
                elif ch in (curses.KEY_RIGHT, ord("l"), ord(" ")):
                    opts = settings[sidx]["options"]
                    cur = opts.index(settings[sidx]["val"])
                    settings[sidx]["val"] = opts[(cur + 1) % len(opts)]
                elif ch in (curses.KEY_LEFT, ord("h")):
                    opts = settings[sidx]["options"]
                    cur = opts.index(settings[sidx]["val"])
                    settings[sidx]["val"] = opts[(cur - 1) % len(opts)]
                elif ch in (10, 13, curses.KEY_ENTER):
                    break
                elif ch in (ord("q"), ord("Q"), 27):
                    return None, None

        cfg_dict = {st["key"]: st["val"] for st in settings}
        return selected, cfg_dict

    return curses.wrapper(_inner)


def cli_wizard(sysinfo, gpus, hw_codecs):
    os_pretty = sysinfo["pretty"]
    pkg_mgr = sysinfo["pkg_mgr"]
    gpu_list = gpus["vendors"] or ["unknown"]
    disp_list = gpus["display_vendors"] or gpu_list
    mons = gpus["monitors"]
    codecs_list = hw_codecs or ["none yet"]

    print("==========================================")
    print("  CLIPPER INSTALLER (CLI Mode)")
    print("==========================================")
    print(f"OS:        {os_pretty} ({pkg_mgr})")
    print(f"GPUs:      {gpu_list} (Display: {disp_list})")
    print(f"Monitors:  {mons}")
    print(f"HW Codecs: {codecs_list}")
    print()

    def ask_yn(prompt, default=True):
        suf = "[Y/n]" if default else "[y/N]"
        ans = input(f"{prompt} {suf}: ").strip().lower()
        if not ans:
            return default
        return ans.startswith("y") or ans.startswith("д")

    selected = {
        "drivers": ask_yn("Install GPU hardware encoding drivers (AMD/Intel/NVIDIA)?", True),
        "deps": ask_yn("Install core dependencies (gpu-screen-recorder, ffmpeg, libnotify)?", True),
        "build": ask_yn("Build & install clipper CLI/daemon (~/.local/bin/clipper)?", True),
        "gui": ask_yn("Install Desktop GUI & .desktop entry?", True),
        "service": ask_yn("Enable systemd autostart service?", True),
        "config": ask_yn("Write optimized config.json (60 FPS, 30s, HW-only)?", True),
        "hypr": ask_yn("Add Hyprland keybind (SUPER + F9 -> save clip)?", False),
    }

    old_cfg = load_existing_config()
    cfg_dict = {
        "target": old_cfg.get("target", gpus["monitors"][0]),
        "fps": 60,
        "length_sec": 30,
        "encoder": old_cfg.get("encoder", "h264"),
        "audio": old_cfg.get("audio", "default_output"),
        "fallback_cpu": False,
    }
    return selected, cfg_dict


def pacman_has_pkg(pkg):
    rc, _, _ = run_out(["pacman", "-Si", pkg])
    return rc == 0


def apt_has_pkg(pkg):
    rc, _, _ = run_out(["apt-cache", "show", pkg])
    return rc == 0


def install_gpu_drivers(sysinfo, gpus):
    print("\n=== [1] GPU Hardware Encoding Drivers ===")
    pm = sysinfo["pkg_mgr"]
    vendors = set(gpus["vendors"]) | set(gpus["display_vendors"])
    if not vendors:
        print("No AMD/Intel/NVIDIA GPU detected via /sys/class/drm or lspci. Skipping driver install.")
        return

    pkgs = []
    notes = []

    if pm == "pacman":
        if "intel" in vendors:
            pkgs += ["intel-media-driver", "vulkan-intel", "libva-utils"]
        if "amd" in vendors:
            pkgs += ["mesa", "vulkan-radeon", "libva-utils"]
            if pacman_has_pkg("libva-mesa-driver"):
                pkgs.append("libva-mesa-driver")
        if "nvidia" in vendors:
            pkgs += ["nvidia-utils"]
            if pacman_has_pkg("libva-nvidia-driver"):
                pkgs.append("libva-nvidia-driver")
        pkgs = sorted(set(p for p in pkgs if pacman_has_pkg(p)))
        missing = [p for p in pkgs if run_out(["pacman", "-Qq", p])[0] != 0]
        if missing:
            run_live(["sudo", "pacman", "-Syu", "--needed"] + missing)
        else:
            print("[OK] All required GPU driver packages are already installed.")

    elif pm == "apt":
        run_live(["sudo", "apt-get", "update"])
        if "intel" in vendors:
            if apt_has_pkg("intel-media-va-driver-non-free"):
                pkgs.append("intel-media-va-driver-non-free")
            else:
                pkgs.append("intel-media-va-driver")
            pkgs += ["mesa-vulkan-drivers", "vainfo"]
        if "amd" in vendors:
            pkgs += ["mesa-va-drivers", "mesa-vulkan-drivers", "vainfo"]
        if "nvidia" in vendors and not shutil.which("nvidia-smi"):
            notes.append("NVIDIA GPU detected without nvidia-smi: install proprietary NVIDIA driver for NVENC.")
        pkgs = sorted(set(pkgs))
        if pkgs:
            run_live(["sudo", "apt-get", "install", "-y"] + pkgs)

    elif pm == "dnf":
        if "intel" in vendors:
            pkgs += ["intel-media-driver", "mesa-vulkan-drivers", "libva-utils"]
        if "amd" in vendors:
            pkgs += ["mesa-va-drivers", "mesa-vulkan-drivers", "libva-utils"]
            notes.append("Fedora note (AMD): for patented H.264/HEVC VA-API, install mesa-va-drivers-freeworld from RPM Fusion or use AV1/Flatpak gpu-screen-recorder.")
        if "nvidia" in vendors and not shutil.which("nvidia-smi"):
            notes.append("NVIDIA GPU detected without nvidia-smi: install akmod-nvidia + xorg-x11-drv-nvidia-cuda from RPM Fusion.")
        pkgs = sorted(set(pkgs))
        if pkgs:
            run_live(["sudo", "dnf", "install", "-y"] + pkgs)

    elif pm == "zypper":
        if "intel" in vendors:
            pkgs += ["intel-media-driver", "libvulkan_intel", "libva-utils"]
        if "amd" in vendors:
            pkgs += ["Mesa-libva", "libvulkan_radeon", "libva-utils"]
            notes.append("openSUSE note (AMD): for H.264/HEVC VA-API you may need Packman Mesa-libva.")
        pkgs = sorted(set(pkgs))
        if pkgs:
            run_live(["sudo", "zypper", "install", "-y"] + pkgs)
    else:
        notes.append("Unsupported package manager. Install VA-API drivers (mesa/intel-media-driver) or NVIDIA proprietary drivers manually.")

    for n in notes:
        print(f"[NOTE] {n}")


def install_core_deps(sysinfo):
    print("\n=== [2] Core Dependencies ===")
    pm = sysinfo["pkg_mgr"]
    need_cargo = not shutil.which("cargo")
    need_gsr = not shutil.which("gpu-screen-recorder")

    if pm == "pacman":
        base = ["ffmpeg", "libnotify"]
        if need_cargo:
            base.append("rust")
        if need_gsr and pacman_has_pkg("gpu-screen-recorder"):
            base.append("gpu-screen-recorder")
            need_gsr = False
        missing_base = [p for p in base if run_out(["pacman", "-Qq", p])[0] != 0]
        if missing_base:
            run_live(["sudo", "pacman", "-Syu", "--needed"] + missing_base)
        else:
            print("[OK] Core dependencies are already installed.")
        if need_gsr:
            if sysinfo["aur_helper"]:
                run_live([sysinfo["aur_helper"], "-S", "--needed", "gpu-screen-recorder"])
            else:
                print("[WARN] gpu-screen-recorder not in main repos and no yay/paru found.")
                print("       Install via AUR (yay -S gpu-screen-recorder) or Flatpak.")

    elif pm == "apt":
        base = ["ffmpeg", "libnotify-bin", "python3-tk"]
        if need_cargo:
            base.append("cargo")
        if need_gsr and apt_has_pkg("gpu-screen-recorder"):
            base.append("gpu-screen-recorder")
            need_gsr = False
        run_live(["sudo", "apt-get", "install", "-y"] + base)
        if need_gsr:
            print("[WARN] gpu-screen-recorder is not in default apt repos. Install via Flatpak:")
            print("       flatpak install flathub com.dec05eba.gpu_screen_recorder")

    elif pm == "dnf":
        base = ["ffmpeg-free", "libnotify"]
        if need_cargo:
            base.append("cargo")
        run_live(["sudo", "dnf", "install", "-y"] + base)
        if need_gsr:
            print("[WARN] Install gpu-screen-recorder via COPR or Flatpak:")
            print("       flatpak install flathub com.dec05eba.gpu_screen_recorder")

    elif pm == "zypper":
        base = ["ffmpeg", "libnotify-tools"]
        if need_cargo:
            base.append("cargo")
        run_live(["sudo", "zypper", "install", "-y"] + base)
        if need_gsr:
            print("[WARN] Install gpu-screen-recorder via OBS/Flatpak.")


def build_and_install_bin():
    print("\n=== [3] Building Clipper (Rust release) ===")
    if not shutil.which("cargo"):
        print("[ERROR] cargo not found. Install Rust toolchain first.")
        return False
    ok = run_live(["cargo", "build", "--release", "--manifest-path", str(REPO_DIR / "Cargo.toml")])
    if not ok:
        print("[ERROR] cargo build failed.")
        return False
    src = REPO_DIR / "target/release/clipper"
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    dst = BIN_DIR / "clipper"
    tmp = BIN_DIR / ".clipper.tmp"
    shutil.copy2(src, tmp)
    tmp.chmod(tmp.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    os.replace(tmp, dst)
    print(f"Installed binary: {dst}")
    return True


def install_gui():
    print("\n=== [4] Installing Desktop GUI ===")
    gui_src = REPO_DIR / "gui/clipper_gui.py"
    if not gui_src.exists():
        print("[SKIP] gui/clipper_gui.py not found in repo.")
        return
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    wrapper = BIN_DIR / "clipper-gui"
    if wrapper.is_symlink() or wrapper.exists():
        wrapper.unlink()
    wrapper.write_text(f"#!/usr/bin/env bash\nexec python3 \"{gui_src}\" \"$@\"\n")
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    APP_DIR.mkdir(parents=True, exist_ok=True)
    desktop = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Clipper\n"
        "Comment=GPU Replay Buffer & Clip Manager\n"
        f"Exec={wrapper}\n"
        "Icon=camera-video\n"
        "Terminal=false\n"
        "Categories=AudioVideo;Video;Recorder;\n"
    )
    if DESKTOP_FILE.is_symlink() or DESKTOP_FILE.exists():
        DESKTOP_FILE.unlink()
    DESKTOP_FILE.write_text(desktop)
    print(f"Installed GUI wrapper: {wrapper}")
    print(f"Installed desktop entry: {DESKTOP_FILE}")


def write_config(cfg_dict):
    print("\n=== [5] Writing Configuration ===")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    (HOME / "Videos/Clips/saved").mkdir(parents=True, exist_ok=True)
    (HOME / "Videos/Clips/tiktok").mkdir(parents=True, exist_ok=True)
    hw_codecs = detect_hw_codecs()
    sel_enc = cfg_dict["encoder"]
    if hw_codecs and sel_enc not in hw_codecs:
        new_enc = hw_codecs[0]
        print(f"[INFO] Selected codec {sel_enc} not in HW list {hw_codecs}, switching to {new_enc}")
        cfg_dict["encoder"] = new_enc
    CONFIG_FILE.write_text(json.dumps(cfg_dict, indent=2) + "\n")
    print(f"Saved config to {CONFIG_FILE}:")
    print(json.dumps(cfg_dict, indent=2))


def setup_service():
    print("\n=== [6] Setting Up Systemd User Service ===")
    UNIT_DIR.mkdir(parents=True, exist_ok=True)
    bin_path = "%h/.local/bin/clipper" if (BIN_DIR / "clipper").exists() else str(REPO_DIR / "target/release/clipper")
    unit = (
        "[Unit]\n"
        "Description=Clipper Replay Buffer\n"
        "After=graphical-session.target pipewire.service pipewire-pulse.service wireplumber.service\n"
        "StartLimitIntervalSec=60\n"
        "StartLimitBurst=3\n\n"
        "[Service]\n"
        "Type=simple\n"
        f"ExecStart={bin_path} daemon\n"
        "Restart=on-failure\n"
        "RestartSec=5\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )
    UNIT_FILE.write_text(unit)
    run_live(["systemctl", "--user", "daemon-reload"])
    run_live(["systemctl", "--user", "reset-failed", "clipper.service"])
    run_live(["systemctl", "--user", "enable", "--now", "clipper.service"])
    run_live(["systemctl", "--user", "restart", "clipper.service"])


def setup_hypr_bind():
    print("\n=== [7] Hyprland Keybind & Float Window Rule ===")
    hlua = HOME / ".config/hypr/hyprland.lua"
    hconf = HOME / ".config/hypr/hyprland.conf"

    if hlua.exists():
        txt = hlua.read_text(errors="ignore")
        add = []
        if "clipper save" not in txt:
            add.append("\n-- Clipper replay save\nhl.bind(\"SUPER + F9\", hl.dsp.exec_cmd(\"~/.local/bin/clipper save\"))\n")
        if "clipper-gui-float" not in txt:
            add.append(
                "\n-- Clipper GUI floating window\n"
                "hl.window_rule({\n"
                "    name = \"clipper-gui-float\",\n"
                "    match = { class = \"^[Cc]lipper$\" },\n"
                "    float = true,\n"
                "    center = true,\n"
                "    size = { 760, 420 },\n"
                "})\n"
            )
        if add:
            lines = txt.rstrip().splitlines()
            blob = "".join(add)
            if lines and lines[-1].lstrip().startswith("return"):
                out = "\n".join(lines[:-1]) + "\n" + blob + "\n" + lines[-1] + "\n"
            else:
                out = txt.rstrip() + "\n" + blob
            hlua.write_text(out, encoding="utf-8")
            print(f"Updated {hlua} (keybind + float rule)")
        else:
            print(f"[OK] {hlua} already configured for Clipper.")
        return

    if hconf.exists():
        txt = hconf.read_text(errors="ignore")
        add = []
        if "clipper save" not in txt:
            add.append("\n# Clipper replay save\nbind = SUPER, F9, exec, ~/.local/bin/clipper save\n")
        if "clipper-gui-float" not in txt and "^[Cc]lipper$" not in txt:
            add.append("\n# Clipper GUI floating window\nwindowrule = float on, center on, size 760 420, match:class ^[Cc]lipper$\n")
        if add:
            with hconf.open("a", encoding="utf-8") as f:
                f.write("".join(add))
            print(f"Updated {hconf} (keybind + float rule)")
        else:
            print(f"[OK] {hconf} already configured for Clipper.")
        return

    print("[INFO] Hyprland config not found. Add keybind for ~/.local/bin/clipper save manually.")



def verify_install():
    print("\n=== [VERIFY] Hardware Encoder & Service Health ===")
    hw_codecs = detect_hw_codecs()
    if hw_codecs:
        codecs_str = ", ".join(hw_codecs)
        print(f"[OK] Hardware codecs available: {codecs_str}")
    else:
        print("[WARN] No hardware codecs detected by gpu-screen-recorder --info.")
        print("       Check vainfo / nvidia-smi or reboot after driver installation.")
    rc, st, _ = run_out(["systemctl", "--user", "is-active", "clipper.service"])
    st_val = st or "inactive"
    print(f"[SERVICE] clipper.service: {st_val}")
    if str(BIN_DIR) not in os.environ.get("PATH", "").split(":"):
        print(f"[TIP] Add {BIN_DIR} to PATH in ~/.bashrc or ~/.zshrc:")
        print("      export PATH=\"$HOME/.local/bin:$PATH\"")


def uninstall():
    print("=== Uninstalling Clipper ===")
    run_live(["systemctl", "--user", "disable", "--now", "clipper.service"])
    for p in (UNIT_FILE, BIN_DIR / "clipper", BIN_DIR / "clipper-gui", DESKTOP_FILE):
        if p.exists():
            p.unlink()
            print(f"Removed: {p}")
    run_live(["systemctl", "--user", "daemon-reload"])
    print("Done! Your clips in ~/Videos/Clips and config in ~/.config/clipper were kept.")


def main():
    if "--uninstall" in sys.argv:
        uninstall()
        return

    sysinfo = detect_distro()
    gpus = detect_gpus()
    hw_codecs = detect_hw_codecs()

    use_cli = "--cli" in sys.argv or not sys.stdin.isatty() or not sys.stdout.isatty()
    if use_cli:
        selected, cfg_dict = cli_wizard(sysinfo, gpus, hw_codecs)
    else:
        try:
            selected, cfg_dict = curses_wizard(sysinfo, gpus, hw_codecs)
        except Exception as e:
            print(f"[INFO] TUI unavailable ({e}), falling back to CLI mode.")
            selected, cfg_dict = cli_wizard(sysinfo, gpus, hw_codecs)

    if not selected:
        print("Installation cancelled.")
        return

    if selected.get("drivers"):
        install_gpu_drivers(sysinfo, gpus)
    if selected.get("deps"):
        install_core_deps(sysinfo)
    if selected.get("build"):
        build_and_install_bin()
    if selected.get("gui"):
        install_gui()
    if selected.get("config"):
        write_config(cfg_dict)
    if selected.get("service"):
        setup_service()
    if selected.get("hypr"):
        setup_hypr_bind()

    verify_install()
    print("\nInstallation complete!")


if __name__ == "__main__":
    main()
