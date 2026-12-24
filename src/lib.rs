//! Shared replay settings used by the recorder and the desktop app.
use serde::{Deserialize, Serialize};
use std::{env, fs, io, path::PathBuf};

pub fn home() -> PathBuf {
    env::var_os("HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."))
}

pub fn config_path() -> PathBuf {
    home().join(".config/clipper/config.json")
}

#[derive(Clone, Debug, PartialEq, Deserialize, Serialize)]
#[serde(default)]
pub struct Config {
    pub target: String,
    pub fps: u32,
    pub audio: String,
    pub length_sec: u32,
    pub encoder: String,
    pub fallback_cpu: bool,
    #[serde(flatten)]
    extra: serde_json::Map<String, serde_json::Value>,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            target: "screen".into(),
            fps: 60,
            audio: "default_output".into(),
            length_sec: 30,
            encoder: "h264".into(),
            fallback_cpu: false,
            extra: Default::default(),
        }
    }
}

impl Config {
    pub fn load() -> io::Result<Self> {
        match fs::read(config_path()) {
            Ok(bytes) => Ok(serde_json::from_slice(&bytes)?),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(Self::default()),
            Err(e) => Err(e),
        }
    }
}
