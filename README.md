<div align="center">

<img src="assets/banner.svg" alt="Clipper Banner" width="100%" />

<br/>

![Linux](https://img.shields.io/badge/OS-Linux-111827?style=for-the-badge&logo=linux&logoColor=white)
![Rust](https://img.shields.io/badge/Core-Rust-111827?style=for-the-badge&logo=rust&logoColor=orange)
![Wayland &amp; X11](https://img.shields.io/badge/Display-Wayland%20%26%20X11-111827?style=for-the-badge&logo=wayland&logoColor=22d3ee)
![GPU](https://img.shields.io/badge/GPU-AMD%20%7C%20Intel%20%7C%20NVIDIA-111827?style=for-the-badge&logo=amd&logoColor=4ade80)
![License](https://img.shields.io/badge/License-MIT-111827?style=for-the-badge)

**Простой и быстрый аналог NVIDIA ShadowPlay / AMD ReLive для Linux.**  
Пишет последние 30 секунд экрана в фоне через видеокарту — **без просадок FPS**, без танцев с бубном и с нарезкой в 9:16 для TikTok / Shorts.

[Что это такое](#-что-это-вообще-такое) • [Как скачать и поставить](#-как-скачать-и-установить-пошагово) • [Как пользоваться](#-как-пользоваться) • [Если что-то не работает](#-частые-вопросы) • [Удаление](#-как-удалить)

</div>

---

## 🎯 Что это вообще такое?

Ты играешь, делаешь жёсткий клатч или происходит смешной момент — но запись экрана не была включена.  
**Clipper** решает это одной кнопкой:

<div align="center">
  <img src="assets/workflow.svg" alt="Как работает Clipper" width="100%" />
</div>

### Почему он не убивает FPS в играх?
* **Только аппаратное кодирование (GPU):** запись идёт через встроенный видеочип видеокарты (**AMD VA-API**, **Intel QuickSync**, **NVIDIA NVENC**). Нагрузка на процессор — около **1–5%**, а оперативки уходит ~100–200 МБ.
* **Никакого скрытого падения на CPU:** если в системе нет драйверов видеокодирования, `Clipper` не будет тихо грузить процессор на 100%, а честно предупредит об этом — установщик сам подтянет нужные драйверы под твою видеокарту.
* **Нормальный автозапуск:** при старте ПК сервис не падает в ошибку, а спокойно дожидается запуска Wayland/X11, звука PipeWire и нужного монитора.
* **Умная работа на ноутбуках:** сам видит, к какой видеокарте подключён монитор (например, Intel iGPU + NVIDIA RTX), и ставит правильные драйверы.

---

## 🚀 Как скачать и установить (пошагово)

> [!TIP]
> **Вообще не шаришь в Linux?** Не страшно. Просто скопируй одну команду ниже, вставь в терминал и в появившемся меню два раза нажми **Enter**. Установщик сам определит твой дистрибутив, видеокарту и поставит всё нужное.

### Шаг 1. Открой терминал и запусти установку

```bash
git clone https://github.com/aidzyki/clipper.git && cd clipper && ./install.sh
```

### Шаг 2. Выбери нужное в терминальном меню

Откроется интерактивный установщик прямо в терминале:

<div align="center">
  <img src="assets/tui_preview.svg" alt="Терминальный установщик Clipper" width="90%" />
</div>

**Управление в меню (5 клавиш):**
* `↑` / `↓` — двигаться по списку
* `Пробел` — включить или выключить пункт `[x]` / `[ ]`
* `←` / `→` — поменять параметр (монитор, FPS, секунды, кодек, звук)
* `Enter` — перейти дальше / начать установку
* `Q` — выйти без изменений

> [!NOTE]
> Установщик запросит пароль от `sudo` только если не хватает драйверов или системных пакетов (`ffmpeg`, `gpu-screen-recorder`, `libnotify`). На Arch Linux пакеты не обновляются частично, чтобы ничего не сломать в системе.

### Какие системы и видеокарты поддерживаются?

| Дистрибутив | Менеджер пакетов | Автодрайверы GPU |
| :--- | :--- | :--- |
| **Arch Linux / CachyOS / EndeavourOS** | `pacman` + `paru` / `yay` | AMD (`mesa`, `vulkan-radeon`), Intel (`intel-media-driver`, `vulkan-intel`), NVIDIA (`nvidia-utils`) |
| **Ubuntu / Debian / Mint / Pop!_OS** | `apt` | AMD (`mesa-va-drivers`), Intel (`intel-media-va-driver`), проверка NVIDIA |
| **Fedora** | `dnf` | AMD (`mesa-va-drivers`), Intel (`intel-media-driver`), подсказка по RPM Fusion |
| **openSUSE** | `zypper` | AMD (`Mesa-libva`), Intel (`intel-media-driver`) |

Дополнительные режимы установщика:
* `./install.sh` — обычная установка с красивым меню в терминале
* `./install.sh --cli` — текстовые вопросы `Y/n` (если терминал старый)
* `./install.sh --uninstall` — полное удаление программы (твои клипы останутся на месте)

---

## 🎮 Как пользоваться

### 1. Сохранить откат (самое главное)

* **Нажми горячую клавишу:** если в установщике отметил пункт для Hyprland, просто жми **`SUPER + F9`** прямо в игре.
* **Или на любой другой оболочке (KDE / GNOME / Sway / i3):** зайди в настройки горячих клавиш своей системы и повесь на любую удобную кнопку команду:
  ```bash
  ~/.local/bin/clipper save
  ```
* Придёт уведомление, и последние **30 секунд** появятся в папке:
  ```text
  ~/Videos/Clips/saved/
  ```

### 2. Окно настроек (Desktop GUI)

Запусти **Clipper** из меню приложений или командой `clipper-gui`:

<div align="center">
  <img src="assets/gui_preview.svg" alt="Окно настроек Clipper GUI" width="82%" />
</div>

* **MONITOR** — какой экран записывать (`HDMI-A-1`, `DP-1`, `eDP-1` или `screen`).
* **FPS** — `60` идеально для плавной картинки без потери FPS в играх.
* **BUFFER (SEC)** — сколько последних секунд держать в памяти (`30`–`60`).
* **AUDIO DEV** — `default_output` (только звук ПК/игр) или `default_output|default_input` (звук ПК + микрофон).
* **ENCODER** — `h264` (самый совместимый), `hevc` или `av1`.
* **APPLY & RESTART** — применить настройки и перезапустить фоновую запись.
* **SAVE CLIP** — сразу сохранить последний откат.

### 3. Все команды терминала (шпаргалка)

| Команда | Что делает |
| :--- | :--- |
| `clipper save` | Сохраняет последний откат в `~/Videos/Clips/saved/` |
| `clipper vertical` | Берёт последний клип и делает вертикальное видео **9:16** с размытым фоном в `~/Videos/Clips/tiktok/` |
| `clipper vertical файл.mp4` | Конвертирует конкретное видео в 9:16 (через NVENC → VA-API → x264) |
| `clipper-gui` | Открывает графическое окно настроек |
| `systemctl --user status clipper.service` | Показывает, работает ли фоновый буфер |
| `systemctl --user restart clipper.service` | Перезапускает буфер вручную |

---

## ⚙️ Ручная настройка (`config.json`)

Все настройки лежат в файле `~/.config/clipper/config.json`:

```json
{
  "target": "HDMI-A-1",
  "fps": 60,
  "length_sec": 30,
  "encoder": "h264",
  "audio": "default_output|default_input",
  "fallback_cpu": false
}
```

После правки файла вручную перезапусти сервис: `systemctl --user restart clipper.service`.

---

## ❓ Частые вопросы

<details>
<summary><b>Пишет «command not found: clipper»</b></summary>

Добавь `~/.local/bin` в `PATH` (один раз в терминале):
```bash
echo "export PATH="\$HOME/.local/bin:\$PATH"" >> ~/.bashrc
```
*(Если у тебя `zsh`, замени `~/.bashrc` на `~/.zshrc`, затем перезапусти терминал.)*
</details>

<details>
<summary><b>Вылезает ошибка «Hardware encoder unavailable (exit 54)»</b></summary>

В системе не установлены драйверы VA-API (для AMD/Intel) или проприетарный драйвер NVIDIA.  
Запусти `./install.sh` ещё раз с включённым пунктом **Install GPU Hardware Encoding Drivers** и перезагрузи ПК.
</details>

<details>
<summary><b>Как посмотреть логи, если что-то пошло не так?</b></summary>

```bash
journalctl --user -u clipper.service -n 30 --no-pager
```
</details>

<details>
<summary><b>Можно ли заменить картинки в README на свои реальные скриншоты?</b></summary>

Да — просто замени файлы в папке `assets/` или закинь свои PNG и поправь пути в `README.md`.
</details>

---

## 🗑️ Как удалить

Из папки `clipper` выполни:

```bash
./install.sh --uninstall
```

Это остановит и удалит сервис, бинарники и ярлык из меню. **Твои сохранённые клипы в `~/Videos/Clips/` и конфиг останутся нетронутыми.**

---

## ⚠️ Отказ от ответственности

> [!CAUTION]
> **Автор не несёт никакой ответственности** за любые возможные ошибки, баги, сломанные пакеты, просадки FPS, потерю клипов или любые другие последствия использования этого репозитория.  
> Весь этот проект, код, установщик и документация были написаны с помощью **Gemini Neon на максимальном уровне** — вы используете всё это исключительно на свой страх и риск.
