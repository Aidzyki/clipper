# Clipper

Монохромный replay-буфер для Linux / Hyprland поверх `gpu-screen-recorder`: фоновый демон на Rust, сохранение клипов плоским списком в `~/Videos/Clips/saved/`, автоконвертация в 9:16 (`~/Videos/Clips/tiktok/`) через `ffmpeg` и GUI-настройщик (`clipper-gui`).

## Быстрый старт

    git clone https://github.com/Aidzyki/clipper.git ~/project/clipper
    cd ~/project/clipper
    chmod +x install.sh && ./install.sh

## Что внутри

- `src/main.rs` — команды `daemon`, `save` (`SIGUSR1` и плоский вывод в `saved/`), `vertical` (9:16 с размытым фоном, `h264_nvenc` с фолбэком на `libx264`).
- `gui/clipper_gui.py` — интерфейс настройки: выбор монитора из `hyprctl monitors -j`, FPS, буфер, аудиоисточник, кодек, перезапуск `clipper.service`.
- `install.sh` — сборка, установка ярлыков, конфиг по умолчанию, генерация `LICENSE` и `README.md`.
- `LICENSE` — лицензия MIT.

## systemd и хоткеи Hyprland

    systemctl --user daemon-reload && systemctl --user enable --now clipper.service

## Лицензия

MIT — см. [LICENSE](LICENSE).
