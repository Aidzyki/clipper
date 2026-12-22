# Clipper

Lightweight Linux replay buffer daemon and clip manager powered by `gpu-screen-recorder` and Rust.
Designed for **zero-overhead hardware encoding** (AMD VA-API, Intel QuickSync VA-API, NVIDIA NVENC) with no silent CPU fallback.

## Features

- **Interactive Terminal GUI (TUI) Installer** (`./install.sh`) with component selection and replay buffer configurator
- **Auto GPU & Driver Detection** for **AMD**, **Intel**, **NVIDIA**, and **hybrid laptops** across Arch, Debian/Ubuntu, Fedora, and openSUSE
- **Hardware-Only Encoding by Default** — prevents `libx264` CPU fallback from tanking game FPS
- **Reliable Autostart** — waits for Wayland/X11, PipeWire, and target monitor before launching
- **Instant Replay Save & 9:16 Vertical Render** (supports `h264_nvenc`, `h264_vaapi`, and `libx264` fallback)

## Installation

```bash
git clone https://github.com/aidzyki/clipper.git
cd clipper
./install.sh
```

Options:
- `./install.sh` — interactive terminal GUI (arrows, Space to toggle, Enter to confirm)
- `./install.sh --cli` — plain text prompts
- `./install.sh --uninstall` — remove service, binaries, and desktop entry (keeps saved clips)

## Usage

```bash
clipper daemon            # Run replay buffer daemon (normally managed by systemd)
clipper save              # Save last N seconds to ~/Videos/Clips/saved/
clipper vertical [file]   # Render 9:16 vertical clip to ~/Videos/Clips/tiktok/
clipper-gui               # Launch desktop GUI
```

## Configuration

Stored in `~/.config/clipper/config.json`:

```json
{
  "target": "HDMI-A-1",
  "fps": 60,
  "length_sec": 30,
  "encoder": "h264",
  "audio": "default_output",
  "fallback_cpu": false
}
```
