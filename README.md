# Clipper

Replay-буфер на базе `gpu-screen-recorder` для Linux / Hyprland с CLI на Rust, фоновым `systemd`-демоном, автоконвертацией откатов в вертикальный формат `9:16` через `ffmpeg` и монохромным GUI для настройки.

## Возможности

* **Фоновый буфер (`clipper daemon`)** — держит кольцевой откат записи (`gpu-screen-recorder`), читает параметры из `~/.config/clipper/config.json`.
* **Сохранение отката (`clipper save`)** — отправляет `SIGUSR1` процессу `gpu-screen-recorder`, ждёт запись в `~/Videos/Clips/raw/` и показывает уведомление через `notify-send`.
* **Вертикальный экспорт (`clipper vertical [file]`)** — берёт указанный клип или последний элемент из `raw/` (включая директории вида `clip_*.mp4/Replay_*.mp4`), собирает `9:16` с размытым фоном через `ffmpeg` (`h264_nvenc` с фолбэком на `libx264`) и кладёт результат в `~/Videos/Clips/tiktok/`.
* **Монохромный GUI (`gui/clipper_gui.py`)** — выбор монитора из `hyprctl monitors -j` (`eDP-1`, `HDMI-A-1`), FPS, длины буфера, аудио-синка (`pactl`), кодека и `fallback_cpu`, перезапуск `clipper.service` и ручное сохранение клипа.

## Структура репозитория

* `src/main.rs` — логика `daemon`, `save`, `vertical`, чтения конфига и уведомлений.
* `Cargo.toml`, `Cargo.lock` — манифест и зависимости Rust-бинарника.
* `gui/clipper_gui.py` — монохромный интерфейс настройки.
* `gui/clipper-gui.desktop` — ярлык для лаунчера приложений.
* `.gitignore` — исключения для `/target`, временных файлов и кэша Python.

## Зависимости

* Rust / `cargo`
* `gpu-screen-recorder`
* `ffmpeg` / `ffprobe`
* `hyprctl` (Hyprland)
* `libnotify` (`notify-send`)
* `pulseaudio` / `pipewire-pulse` (`pactl`, опционально)
* Python 3 с `tkinter` (для GUI)

## Сборка и установка

```bash
cd ~/project/clipper
cargo build --release

mkdir -p ~/.local/bin ~/.local/share/applications
chmod +x gui/clipper_gui.py
ln -sf ~/project/clipper/gui/clipper_gui.py ~/.local/bin/clipper-gui
ln -sf ~/project/clipper/gui/clipper-gui.desktop ~/.local/share/applications/clipper-gui.desktop
cat <<'SCRIPT' > ~/finalize_clipper.sh && chmod +x ~/finalize_clipper.sh && ~/finalize_clipper.sh
#!/usr/bin/env bash
set -euo pipefail

REPO="/home/zyki/project/clipper"
cd "$REPO"

cat <<'EOF' > README.md
# Clipper

Replay-буфер на базе `gpu-screen-recorder` для Linux / Hyprland с CLI на Rust, фоновым `systemd`-демоном, автоконвертацией откатов в вертикальный формат `9:16` через `ffmpeg` и монохромным GUI для настройки.

## Возможности

* **Фоновый буфер (`clipper daemon`)** — держит кольцевой откат записи (`gpu-screen-recorder`), читает параметры из `~/.config/clipper/config.json`.
* **Сохранение отката (`clipper save`)** — отправляет `SIGUSR1` процессу `gpu-screen-recorder`, ждёт запись в `~/Videos/Clips/raw/` и показывает уведомление через `notify-send`.
* **Вертикальный экспорт (`clipper vertical [file]`)** — берёт указанный клип или последний элемент из `raw/` (включая директории вида `clip_*.mp4/Replay_*.mp4`), собирает `9:16` с размытым фоном через `ffmpeg` (`h264_nvenc` с фолбэком на `libx264`) и кладёт результат в `~/Videos/Clips/tiktok/`.
* **Монохромный GUI (`gui/clipper_gui.py`)** — выбор монитора из `hyprctl monitors -j` (`eDP-1`, `HDMI-A-1`), FPS, длины буфера, аудио-синка (`pactl`), кодека и `fallback_cpu`, перезапуск `clipper.service` и ручное сохранение клипа.

## Структура репозитория

* `src/main.rs` — логика `daemon`, `save`, `vertical`, чтения конфига и уведомлений.
* `Cargo.toml`, `Cargo.lock` — манифест и зависимости Rust-бинарника.
* `gui/clipper_gui.py` — монохромный интерфейс настройки.
* `gui/clipper-gui.desktop` — ярлык для лаунчера приложений.
* `.gitignore` — исключения для `/target`, временных файлов и кэша Python.

## Зависимости

* Rust / `cargo`
* `gpu-screen-recorder`
* `ffmpeg` / `ffprobe`
* `hyprctl` (Hyprland)
* `libnotify` (`notify-send`)
* `pulseaudio` / `pipewire-pulse` (`pactl`, опционально)
* Python 3 с `tkinter` (для GUI)

## Сборка и установка

```bash
cd ~/project/clipper
cargo build --release

mkdir -p ~/.local/bin ~/.local/share/applications
chmod +x gui/clipper_gui.py
ln -sf ~/project/clipper/gui/clipper_gui.py ~/.local/bin/clipper-gui
ln -sf ~/project/clipper/gui/clipper-gui.desktop ~/.local/share/applications/clipper-gui.desktop
```

## Конфигурация

`~/.config/clipper/config.json`:

```json
{
  "target": "HDMI-A-1",
  "fps": 60,
  "audio": "default_output",
  "length_sec": 30,
  "encoder": "h264",
  "fallback_cpu": true
}
```

## systemd user-сервис

`~/.config/systemd/user/clipper.service`:

```ini
[Unit]
Description=Clipper 30s Replay Buffer
After=graphical-session.target

[Service]
Type=simple
ExecStart=%h/project/clipper/target/release/clipper daemon
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now clipper.service
```

## Хоткеи (Hyprland)

`~/.config/hypr/config/keybinds.lua`:

```lua
hl.bind(mainMod .. " + Alt + S", hl.dsp.exec_cmd("/home/zyki/project/clipper/target/release/clipper save"))
hl.bind(mainMod .. " + Alt + V", hl.dsp.exec_cmd("/home/zyki/project/clipper/target/release/clipper vertical"))
hl.bind(mainMod .. " + Alt + C", hl.dsp.exec_cmd("clipper-gui"))
```

## Использование

```bash
~/project/clipper/target/release/clipper save
~/project/clipper/target/release/clipper vertical
clipper-gui
```
