#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_DIR"

echo "[1/4] Сборка release-бинарника clipper..."
cargo build --release

echo "[2/4] Установка GUI и директорий..."
mkdir -p ~/.local/bin ~/.local/share/applications ~/.config/clipper ~/.config/systemd/user ~/Videos/Clips/saved ~/Videos/Clips/tiktok
chmod +x "$REPO_DIR/gui/clipper_gui.py"
ln -sf "$REPO_DIR/gui/clipper_gui.py" ~/.local/bin/clipper-gui
ln -sf "$REPO_DIR/gui/clipper-gui.desktop" ~/.local/share/applications/clipper-gui.desktop

if [ ! -f ~/.config/clipper/config.json ]; then
  cat > ~/.config/clipper/config.json <<'CFG'
{
  "target": "HDMI-A-1",
  "fps": 60,
  "audio": "default_output",
  "length_sec": 30,
  "encoder": "h264",
  "fallback_cpu": true
}
CFG
fi

echo "[3/4] Перезапуск user-сервиса..."
if [ -f ~/.config/systemd/user/clipper.service ]; then
  systemctl --user daemon-reload
  systemctl --user restart clipper.service || true
fi

echo "[4/4] Готово."
