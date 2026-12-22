use serde::Deserialize;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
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
    #[serde(default)]
    fallback_cpu: bool,
}

fn def_enc() -> String {
    "h264".into()
}

fn home() -> PathBuf {
    env::var("HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from("."))
}

fn uid() -> String {
    fs::read_to_string("/proc/self/status")
        .ok()
        .and_then(|s| {
            s.lines()
                .find(|l| l.starts_with("Uid:"))
                .and_then(|l| l.split_whitespace().nth(1))
                .map(|v| v.to_string())
        })
        .unwrap_or_else(|| "1000".into())
}

fn runtime_dir() -> PathBuf {
    env::var("XDG_RUNTIME_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(format!("/run/user/{}", uid())))
}

fn pid_file() -> PathBuf {
    runtime_dir().join("clipper-gsr.pid")
}

fn first_render_node() -> String {
    let mut nodes: Vec<String> = fs::read_dir("/dev/dri")
        .ok()
        .into_iter()
        .flatten()
        .flatten()
        .filter_map(|e| e.file_name().into_string().ok())
        .filter(|n| n.starts_with("renderD"))
        .map(|n| format!("/dev/dri/{n}"))
        .collect();
    nodes.sort();
    nodes
        .into_iter()
        .next()
        .unwrap_or_else(|| "/dev/dri/renderD128".into())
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
            fallback_cpu: false,
        })
}

fn notify(urgency: &str, title: &str, body: &str) {
    let _ = Command::new("notify-send")
        .args(["-u", urgency, "-a", "Clipper", title, body])
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
}

fn find_wayland_display(rt: &Path) -> Option<String> {
    if let Ok(wd) = env::var("WAYLAND_DISPLAY") {
        if !wd.is_empty() && rt.join(&wd).exists() {
            return Some(wd);
        }
    }
    let mut cands: Vec<String> = fs::read_dir(rt)
        .ok()?
        .flatten()
        .filter_map(|e| e.file_name().into_string().ok())
        .filter(|n| n.starts_with("wayland-") && !n.ends_with(".lock"))
        .collect();
    cands.sort();
    cands.into_iter().next()
}

fn audio_ready(rt: &Path) -> bool {
    rt.join("pulse/native").exists() || rt.join("pipewire-0").exists()
}

fn monitor_ready(target: &str, _wayland: &str) -> bool {
    if matches!(target, "screen" | "focused" | "portal" | "region")
        || target.starts_with("/dev/video")
    {
        return true;
    }
    let Ok(entries) = fs::read_dir("/sys/class/drm") else {
        return true;
    };
    let mut found = false;
    for e in entries.flatten() {
        let name = e.file_name();
        let name = name.to_string_lossy();
        if let Some((card, conn)) = name.split_once("-") {
            if card.starts_with("card") && conn == target {
                found = true;
                if let Ok(st) = fs::read_to_string(e.path().join("status")) {
                    if st.trim() == "connected" {
                        return true;
                    }
                }
            }
        }
    }
    !found
}

fn wait_ready(target: &str) -> Option<String> {
    let rt = runtime_dir();
    let mut warned_mon = false;
    let mut waited = false;
    loop {
        if let Some(wd) = find_wayland_display(&rt) {
            if audio_ready(&rt) {
                if monitor_ready(target, &wd) {
                    if waited {
                        thread::sleep(Duration::from_secs(2));
                    }
                    return Some(wd);
                }
                if !warned_mon {
                    eprintln!("clipper: waiting for monitor {target}");
                    warned_mon = true;
                }
            }
        } else if env::var("DISPLAY").map(|d| !d.is_empty()).unwrap_or(false) && audio_ready(&rt) {
            if waited {
                thread::sleep(Duration::from_secs(2));
            }
            return None;
        }
        waited = true;
        thread::sleep(Duration::from_secs(2));
    }
}

fn collect_mp4(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(entries) = fs::read_dir(dir) else {
        return;
    };
    for e in entries.flatten() {
        let p = e.path();
        if p.is_dir() {
            collect_mp4(&p, out);
        } else if p
            .extension()
            .and_then(|s| s.to_str())
            .map(|s| s.eq_ignore_ascii_case("mp4"))
            .unwrap_or(false)
        {
            out.push(p);
        }
    }
}

fn newest_mp4(dir: &Path) -> Option<PathBuf> {
    let mut files = Vec::new();
    collect_mp4(dir, &mut files);
    files
        .into_iter()
        .max_by_key(|p| fs::metadata(p).and_then(|m| m.modified()).ok())
}

fn daemon() {
    let c = cfg();
    let saved = home().join("Videos/Clips/saved");
    let _ = fs::create_dir_all(&saved);
    let pf = pid_file();
    let mut notified_start = false;

    loop {
        let wd = wait_ready(&c.target);
        let ts = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        let out = saved.join(format!("clip_{ts}.mp4"));
        let fb = if c.fallback_cpu { "yes" } else { "no" };

        let mut cmd = Command::new("gpu-screen-recorder");
        cmd.args([
            "-w", &c.target,
            "-f", &c.fps.to_string(),
            "-a", &c.audio,
            "-c", "mp4",
            "-k", &c.encoder,
            "-tune", "performance",
            "-fallback-cpu-encoding", fb,
            "-r", &c.length_sec.to_string(),
            "-o", &out.to_string_lossy(),
        ]);
        if let Some(ref wayland) = wd {
            cmd.env("WAYLAND_DISPLAY", wayland)
                .env("XDG_SESSION_TYPE", "wayland");
        }

        if !notified_start {
            eprintln!(
                "clipper: starting {} {}fps {}s enc={} fb_cpu={}",
                c.target, c.fps, c.length_sec, c.encoder, fb
            );
            notify(
                "low",
                "Clipper",
                &format!("Buffer {}s ({}fps) started", c.length_sec, c.fps),
            );
            notified_start = true;
        }

        let mut child = match cmd.spawn() {
            Ok(ch) => ch,
            Err(e) => {
                eprintln!("clipper: spawn failed: {e}");
                notify("critical", "Clipper", "Failed to start gpu-screen-recorder");
                std::process::exit(1);
            }
        };
        let _ = fs::write(&pf, child.id().to_string());
        let st = child.wait();
        let _ = fs::remove_file(&pf);

        match st {
            Ok(s) if s.success() => break,
            Ok(s) if s.code() == Some(54) && !c.fallback_cpu => {
                eprintln!(
                    "clipper: hardware codec unavailable (exit 54), aborting to avoid CPU fallback"
                );
                notify(
                    "critical",
                    "Clipper",
                    "Hardware encoder unavailable (exit 54). Run install.sh to install GPU VA-API/NVENC drivers.",
                );
                std::process::exit(54);
            }
            _ => {
                eprintln!("clipper: gpu-screen-recorder exited, restarting in 5s");
                thread::sleep(Duration::from_secs(5));
            }
        }
    }
}

fn flatten_nested_clips(saved: &Path) -> Option<PathBuf> {
    let entries: Vec<PathBuf> = fs::read_dir(saved)
        .ok()?
        .flatten()
        .map(|e| e.path())
        .collect();

    for entry in entries {
        if entry.is_dir() {
            if let Some(inner) = newest_mp4(&entry) {
                let ts = SystemTime::now()
                    .duration_since(UNIX_EPOCH)
                    .unwrap_or_default()
                    .as_secs();
                let dst = saved.join(format!("clip_{ts}.mp4"));
                let _ = fs::copy(&inner, &dst);
                let _ = fs::remove_dir_all(&entry);
            }
        }
    }
    newest_mp4(saved)
}

fn save_clip() {
    notify("normal", "Clipper", "Saving replay buffer...");
    let ok = fs::read_to_string(pid_file())
        .ok()
        .and_then(|s| s.trim().parse::<u32>().ok())
        .and_then(|pid| {
            Command::new("kill")
                .args(["-USR1", &pid.to_string()])
                .status()
                .ok()
        })
        .map(|s| s.success())
        .unwrap_or(false)
        || Command::new("pkill")
            .args(["-USR1", "-x", "gpu-screen-reco"])
            .status()
            .map(|s| s.success())
            .unwrap_or(false);

    if !ok {
        notify(
            "critical",
            "Clipper",
            "Replay buffer is not running (gpu-screen-recorder not found)",
        );
        return;
    }

    thread::sleep(Duration::from_millis(1400));
    let saved_dir = home().join("Videos/Clips/saved");
    let _ = fs::create_dir_all(&saved_dir);

    if let Some(saved) = flatten_nested_clips(&saved_dir) {
        let name = saved
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("clip.mp4");
        notify("normal", "Clipper", &format!("Saved to saved/: {name}"));
        println!("{}", saved.display());
    } else {
        notify("critical", "Clipper", "Signal sent, but clip file not found");
    }
}

fn to_vertical(src: &str) {
    let p = PathBuf::from(src);
    let input = if p.is_dir() {
        newest_mp4(&p).unwrap_or(p)
    } else if !p.exists() {
        let saved = home().join("Videos/Clips/saved");
        newest_mp4(&saved).unwrap_or(p)
    } else {
        p
    };

    let out_dir = home().join("Videos/Clips/tiktok");
    let _ = fs::create_dir_all(&out_dir);
    let name = input
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("clip.mp4")
        .to_string();
    let dst = out_dir.join(&name);

    notify("normal", "Clipper", &format!("Rendering 9:16: {name}"));
    let vf = "split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[bg];[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2";
    let vf_vaapi = format!("{vf},format=nv12,hwupload");
    let render_node = first_render_node();
    let inp = input.to_string_lossy().to_string();
    let out = dst.to_string_lossy().to_string();

    let ok = Command::new("ffmpeg")
        .args([
            "-y", "-i", &inp, "-vf", vf, "-c:v", "h264_nvenc", "-cq", "23", "-c:a", "aac", "-b:a",
            "192k", &out,
        ])
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
        || Command::new("ffmpeg")
            .args([
                "-y",
                "-vaapi_device",
                &render_node,
                "-i",
                &inp,
                "-vf",
                &vf_vaapi,
                "-c:v",
                "h264_vaapi",
                "-qp",
                "23",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                &out,
            ])
            .status()
            .map(|s| s.success())
            .unwrap_or(false)
        || Command::new("ffmpeg")
            .args([
                "-y", "-i", &inp, "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-c:a", "aac", "-b:a", "192k", &out,
            ])
            .status()
            .map(|s| s.success())
            .unwrap_or(false);

    if ok {
        notify("normal", "Clipper", &format!("9:16 ready: {name}"));
    } else {
        notify("critical", "Clipper", &format!("ffmpeg 9:16 error: {name}"));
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
