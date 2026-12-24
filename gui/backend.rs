use clipper::{config_path, home, Config};
use serde::Deserialize;
use std::{env, fs, io, path::Path, process::Command};

pub type Choices = Vec<(String, String)>;

#[derive(Default)]
pub struct Devices {
    pub monitors: Choices,
    pub codecs: Vec<String>,
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Service {
    Unknown,
    Starting,
    Active,
    Stopped,
}

pub type Outcome = Result<String, String>;

fn run(seconds: &str, program: &str, args: &[&str]) -> Outcome {
    let output = Command::new("timeout")
        .args(["-k", "1", seconds, program])
        .args(args)
        .output()
        .map_err(|e| e.to_string())?;
    if output.status.success() {
        Ok(String::from_utf8_lossy(&output.stdout).trim().to_string())
    } else if output.status.code() == Some(124) {
        Err("Время ожидания истекло".into())
    } else {
        Err(String::from_utf8_lossy(&output.stderr)
            .lines()
            .next()
            .unwrap_or("Команда завершилась с ошибкой")
            .to_string())
    }
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Monitor {
    name: String,
    width: u32,
    height: u32,
    refresh_rate: f64,
}

fn monitors() -> Choices {
    let mut items = Choices::new();
    let json = run("3", "hyprctl", &["-j", "monitors"]).unwrap_or_default();
    for m in serde_json::from_str::<Vec<Monitor>>(&json).unwrap_or_default() {
        let label = format!(
            "{}  ·  {}×{}  {:.0} Гц",
            m.name, m.width, m.height, m.refresh_rate
        );
        items.push((m.name, label));
    }
    if items.is_empty() {
        if let Ok(out) = run("3", "gpu-screen-recorder", &["--list-monitors"]) {
            for line in out.lines() {
                if let Some(name) = line.split(['|', ' ']).next().filter(|s| !s.is_empty()) {
                    items.push((name.into(), line.replace('|', "  ·  ")));
                }
            }
        }
    }
    if items.is_empty() {
        for entry in fs::read_dir("/sys/class/drm")
            .into_iter()
            .flatten()
            .flatten()
        {
            if let Some((_, name)) = entry.file_name().to_string_lossy().split_once('-') {
                if fs::read_to_string(entry.path().join("status"))
                    .is_ok_and(|s| s.trim() == "connected")
                {
                    items.push((name.into(), name.into()));
                }
            }
        }
        items.sort();
        items.dedup();
    }
    items.extend([
        ("screen".into(), "Весь экран".into()),
        ("focused".into(), "Активное окно".into()),
    ]);
    items
}

fn codecs(info: &str) -> Vec<String> {
    info.lines()
        .map(str::trim)
        .skip_while(|s| *s != "section=video_codecs")
        .skip(1)
        .take_while(|s| !s.starts_with("section="))
        .filter(|s| !s.is_empty() && !s.ends_with("_software"))
        .map(str::to_owned)
        .collect()
}

pub fn detect() -> Devices {
    Devices {
        monitors: monitors(),
        codecs: codecs(&run("4", "gpu-screen-recorder", &["--info"]).unwrap_or_default()),
    }
}

pub fn status() -> Service {
    match run(
        "3",
        "systemctl",
        &[
            "--user",
            "show",
            "-p",
            "ActiveState",
            "--value",
            "clipper.service",
        ],
    )
    .as_deref()
    {
        Ok("active") => Service::Active,
        Ok("activating" | "reloading") => Service::Starting,
        Ok(_) => Service::Stopped,
        Err(_) => Service::Unknown,
    }
}

fn write_config(path: &Path, cfg: &Config) -> io::Result<()> {
    let parent = path.parent().unwrap();
    fs::create_dir_all(parent)?;
    let temp = parent.join(format!(".config-{}.tmp", std::process::id()));
    let data = serde_json::to_string_pretty(cfg)? + "\n";
    fs::write(&temp, data)?;
    fs::rename(temp, path)
}

pub fn apply(cfg: &Config) -> Outcome {
    write_config(&config_path(), cfg).map_err(|e| format!("Ошибка записи настроек · {e}"))?;
    let _ = run(
        "5",
        "systemctl",
        &["--user", "reset-failed", "clipper.service"],
    );
    run("8", "systemctl", &["--user", "restart", "clipper.service"])
        .map_err(|e| format!("Настройки сохранены, перезапуск не удался · {e}"))?;
    if status() != Service::Active {
        return Err("Настройки сохранены, сервис не запустился".into());
    }
    Ok("Настройки применены, сервис перезапущен".into())
}

pub fn save_clip() -> Outcome {
    let bin = env::current_exe()
        .ok()
        .map(|p| p.with_file_name("clipper"))
        .filter(|p| p.is_file())
        .unwrap_or_else(|| home().join(".local/bin/clipper"));
    let exe = if bin.is_file() {
        bin.to_str().unwrap_or("clipper")
    } else {
        "clipper"
    };
    let output = run("10", exe, &["save"])?;
    let file = output
        .lines()
        .last()
        .and_then(|s| Path::new(s).file_name())
        .ok_or("Клип не сохранён. Проверь, запущен ли буфер")?;
    Ok(format!("Клип сохранён · {}", file.to_string_lossy()))
}

pub fn open_folder() -> Outcome {
    let folder = home().join("Videos/Clips/saved");
    fs::create_dir_all(&folder).map_err(|e| e.to_string())?;
    Command::new("xdg-open")
        .arg(folder)
        .status()
        .map_err(|e| e.to_string())?
        .success()
        .then(String::new)
        .ok_or("Не удалось открыть папку".into())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn gpu_only() {
        assert_eq!(
            codecs("section=video_codecs\nh264\nav1_software\nhevc\nsection=audio\naac"),
            ["h264", "hevc"]
        );
    }
    #[test]
    fn config_roundtrip() {
        let dir = env::temp_dir().join(format!("clipper-test-{}", std::process::id()));
        let path = dir.join("config.json");
        let mut cfg: Config =
            serde_json::from_str(r#"{"target":"HDMI-A-1","custom":"ok","audio":"foo|bar"}"#)
                .unwrap();
        assert_eq!(cfg.length_sec, 30);
        cfg.fps = 144;
        write_config(&path, &cfg).unwrap();
        let data = fs::read_to_string(&path).unwrap();
        assert!(data.contains("custom"));
        assert_eq!(serde_json::from_str::<Config>(&data).unwrap(), cfg);
        fs::remove_file(path).unwrap();
        fs::remove_dir(dir).unwrap();
    }
}
