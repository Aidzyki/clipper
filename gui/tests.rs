use super::*;
use eframe::egui::Event as Input;

struct Window {
    ctx: Context,
    app: Clipper,
}

impl Window {
    fn frame(&mut self, events: Vec<Input>) {
        let input = RawInput {
            screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(760., 420.))),
            events,
            ..Default::default()
        };
        let _ = self.ctx.run(input, |ctx| self.app.draw(ctx));
    }
    fn click(&mut self, x: f32, y: f32) {
        let pos = pos2(x, y);
        self.frame(vec![Input::PointerMoved(pos)]);
        for pressed in [true, false] {
            self.frame(vec![Input::PointerButton {
                pos,
                button: PointerButton::Primary,
                pressed,
                modifiers: Default::default(),
            }]);
        }
        self.frame(vec![]);
    }
    fn new() -> Self {
        let ctx = Context::default();
        configure(&ctx);
        let mut window = Self {
            ctx,
            app: Clipper::new(Config::default()),
        };
        window.frame(vec![]);
        window
    }
}

#[test]
fn settings_and_reset() {
    let mut win = Window::new();
    win.click(230., 320.);
    assert_eq!(win.app.settings.cfg.length_sec, 60);
    win.click(172., 268.);
    assert_eq!(win.app.settings.cfg.length_sec, 61);
    win.click(660., 147.);
    assert_eq!(win.app.settings.cfg.fps, 144);
    win.click(600., 260.);
    assert_eq!(win.app.settings.cfg.encoder, "hevc");
    win.click(710., 312.);
    assert!(win.app.settings.cfg.fallback_cpu);
    win.click(350., 385.);
    assert_eq!(win.app.settings.cfg, Config::default());
}

#[test]
fn manual_input() {
    let mut win = Window::new();
    win.click(142., 186.);
    win.frame(vec![Input::Text("247".into())]);
    win.click(716., 146.);
    assert_eq!(win.app.settings.cfg.length_sec, 247);
    assert!(win.app.settings.edit_fps);
    win.click(556., 145.);
    win.frame(vec![Input::Text("88".into())]);
    win.click(716., 146.);
    assert_eq!(win.app.settings.cfg.fps, 88);
    assert!(!win.app.settings.edit_fps);
    win.click(479., 145.);
    assert_eq!(win.app.settings.cfg.fps, 30);
}
#[test]
fn audio_dropdown() {
    let mut win = Window::new();
    win.click(712., 205.);
    assert!(win.ctx.memory(|m| m.any_popup_open()));
    win.click(530., 267.);
    assert_eq!(win.app.settings.cfg.audio, "default_output|default_input");
}

#[test]
fn custom_audio_and_back() {
    let mut win = Window::new();
    win.click(712., 205.);
    win.click(530., 318.);
    assert!(win.app.settings.edit_audio);
    win.click(540., 205.);
    win.frame(vec![Input::Text("my-mic|default_output".into())]);
    assert_eq!(win.app.settings.cfg.audio, "my-mic|default_output");
    win.click(712., 205.);
    win.click(530., 242.);
    assert_eq!(win.app.settings.cfg.audio, "default_output");
    assert!(!win.app.settings.edit_audio);
}

#[test]
fn monitor_and_dial() {
    let mut win = Window::new();
    win.app
        .settings
        .devices
        .monitors
        .push(("DP-1".into(), "DP-1 · 144 Гц".into()));
    win.click(708., 93.);
    win.click(520., 132.);
    assert_eq!(win.app.settings.cfg.target, "DP-1");
    win.click(142., 76.);
    assert_eq!(win.app.settings.cfg.length_sec, 26);
}
