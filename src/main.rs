use serde::Deserialize;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::thread;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

#[derive(Deserialize)]
struct Cfg {
    target: String,
    fps: u32,
    audio: String,
    length_sec: u32,
    #[serde(default = "def_enc")]
    encoder: String,
    #[serde(default = "def_true")]
    fallback_cpu: bool,
}

fn def_enc() -> String { "h264".into() }
fn def_true() -> bool { true }

fn home() -> PathBuf {
    PathBuf::from(env::var("HOME").unwrap_or_else(|_| "/home/zyki".into()))
}

fn cfg() -> Cfg {
    let p = home().join(".config/clipper/config.json");
    fs::read_to_string(p)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or(Cfg {
            target: "screen".into(),
            fps: 60,
            audio: "default_output".into(),
            length_sec: 30,
            encoder: "h264".into(),
            fallback_cpu: true,
        })
}

fn notify(urgency: &str, title: &str, body: &str) {
    let _ = Command::new("notify-send")
        .args(["-u", urgency, "-a", "Clipper", title, body])
        .status();
}

fn collect_mp4(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(entries) = fs::read_dir(dir) else { return; };
    for e in entries.flatten() {
        let p = e.path();
        if p.is_dir() {
            collect_mp4(&p, out);
        } else if p.extension().and_then(|s| s.to_str()).map(|s| s.eq_ignore_ascii_case("mp4")).unwrap_or(false) {
            out.push(p);
        }
    }
}

fn newest_mp4(dir: &Path) -> Option<PathBuf> {
    let mut files = Vec::new();
    collect_mp4(dir, &mut files);
    files.into_iter().max_by_key(|p| {
        fs::metadata(p).and_then(|m| m.modified()).ok()
    })
}

fn daemon() {
    let c = cfg();
    let raw = home().join("Videos/Clips/raw");
    let _ = fs::create_dir_all(&raw);
    notify("low", "Clipper", &format!("Буфер {}s запущен", c.length_sec));

    loop {
        let ts = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs();
        let out = raw.join(format!("clip_{ts}.mp4"));
        let fb = if c.fallback_cpu { "yes" } else { "no" };

        let mut cmd = Command::new("gpu-screen-recorder");
        cmd.args([
            "-w", &c.target,
            "-f", &c.fps.to_string(),
            "-a", &c.audio,
            "-c", "mp4",
            "-k", &c.encoder,
            "-fallback-cpu-encoding", fb,
            "-r", &c.length_sec.to_string(),
            "-o", &out.to_string_lossy(),
        ]);

        if env::var("__NV_PRIME_RENDER_OFFLOAD").is_err() {
            cmd.env("__NV_PRIME_RENDER_OFFLOAD", "1")
                .env("__GLX_VENDOR_LIBRARY_NAME", "nvidia");
        }

        let st = cmd.status();
        if matches!(st, Ok(s) if s.success()) {
            break;
        }
        notify("critical", "Clipper", "gpu-screen-recorder упал, рестарт через 3s...");
        thread::sleep(Duration::from_secs(3));
    }
}

fn flatten_latest_clip(raw: &Path, flat_dir: &Path) -> Option<PathBuf> {
    let _ = fs::create_dir_all(flat_dir);
    let src = newest_mp4(raw)?;
    let ts = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs();
    let dst = flat_dir.join(format!("clip_{ts}.mp4"));

    if src.parent() == Some(raw) {
        let _ = fs::rename(&src, &dst).or_else(|_| fs::copy(&src, &dst).map(|_| ()));
    } else {
        let _ = fs::copy(&src, &dst);
        if let Some(parent_dir) = src.parent() {
            if parent_dir != raw {
                let _ = fs::remove_dir_all(parent_dir);
            }
        }
    }
    Some(dst)
}

fn save_clip() {
    notify("normal", "Clipper", "Сохраняю последний откат...");
    let ok = Command::new("pkill")
        .args(["-USR1", "-f", "gpu-screen-recorder"])
        .status()
        .map(|s| s.success())
        .unwrap_or(false);

    if !ok {
        notify("critical", "Clipper", "Буфер не отвечает (gpu-screen-recorder не найден)");
        return;
    }

    thread::sleep(Duration::from_millis(1400));
    let raw = home().join("Videos/Clips/raw");
    let flat = home().join("Videos/Clips/saved");

    if let Some(saved) = flatten_latest_clip(&raw, &flat) {
        let name = saved.file_name().and_then(|s| s.to_str()).unwrap_or("clip.mp4");
        notify("normal", "Clipper", &format!("Сохранено в saved/: {name}"));
        println!("{}", saved.display());
    } else {
        notify("critical", "Clipper", "Сигнал ушёл, но файл не найден");
    }
}

fn to_vertical(src: &str) {
    let p = PathBuf::from(src);
    let input = if p.is_dir() {
        newest_mp4(&p).unwrap_or(p)
    } else if !p.exists() {
        let flat = home().join("Videos/Clips/saved");
        let raw = home().join("Videos/Clips/raw");
        newest_mp4(&flat).or_else(|| newest_mp4(&raw)).unwrap_or(p)
    } else {
        p
    };

    let out_dir = home().join("Videos/Clips/tiktok");
    let _ = fs::create_dir_all(&out_dir);
    let name = input.file_name().and_then(|s| s.to_str()).unwrap_or("clip.mp4").to_string();
    let dst = out_dir.join(&name);

    notify("normal", "Clipper", &format!("Режу 9:16: {name}"));
    let vf = "split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[bg];[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2";
    let inp = input.to_string_lossy().to_string();
    let out = dst.to_string_lossy().to_string();

    let ok = Command::new("ffmpeg")
        .args(["-y", "-i", &inp, "-vf", vf, "-c:v", "h264_nvenc", "-cq", "23", "-c:a", "aac", "-b:a", "192k", &out])
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
        || Command::new("ffmpeg")
            .args(["-y", "-i", &inp, "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-c:a", "aac", "-b:a", "192k", &out])
            .status()
            .map(|s| s.success())
            .unwrap_or(false);

    if ok {
        notify("normal", "Clipper", &format!("Готово для TikTok: {name}"));
    } else {
        notify("critical", "Clipper", &format!("Ошибка ffmpeg (9:16): {name}"));
    }
}

fn main() {
    let mut args = env::args().skip(1);
    match args.next().as_deref() {
        Some("daemon") => daemon(),
        Some("save") => save_clip(),
        Some("vertical") => {
            let target = args.next().unwrap_or_default();
            to_vertical(&target);
        }
        _ => eprintln!("usage: clipper <daemon|save|vertical [file]>"),
    }
}
