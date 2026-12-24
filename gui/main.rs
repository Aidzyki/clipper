mod backend;
mod controls;
mod style;

use backend::{Devices, Outcome, Service};
use clipper::Config;
use controls::Settings;
use eframe::egui::*;
use std::{
    sync::mpsc::{self, Receiver, Sender},
    thread,
    time::{Duration, Instant},
};
use style::*;

enum Event {
    Devices(Devices),
    Status(Service),
    Saved(Outcome),
    Applied(Config, Outcome),
    Folder(Outcome),
}

struct Clipper {
    settings: Settings,
    applied: Config,
    status: Service,
    pending_status: bool,
    next_status: Instant,
    saving: bool,
    restarting: bool,
    config_error: Option<String>,
    notice: Option<(Outcome, Instant)>,
    tx: Sender<Event>,
    rx: Receiver<Event>,
}

impl Clipper {
    fn new(cfg: Config) -> Self {
        let (tx, rx) = mpsc::channel();
        Self {
            settings: Settings::new(cfg.clone()),
            applied: cfg,
            status: Service::Unknown,
            pending_status: false,
            next_status: Instant::now(),
            saving: false,
            restarting: false,
            config_error: None,
            notice: None,
            tx,
            rx,
        }
    }
    fn start(ctx: &Context) -> Self {
        configure(ctx);
        let loaded = Config::load();
        let error = loaded
            .as_ref()
            .err()
            .map(|e| format!("Не удалось прочитать config.json · {e}"));
        let mut app = Self::new(loaded.unwrap_or_default());
        app.config_error = error;
        app.spawn(ctx, || Event::Devices(backend::detect()));
        app
    }
    fn spawn(&self, ctx: &Context, task: impl FnOnce() -> Event + Send + 'static) {
        let tx = self.tx.clone();
        let ctx = ctx.clone();
        thread::spawn(move || {
            let _ = tx.send(task());
            ctx.request_repaint();
        });
    }
    fn refresh(&mut self, ctx: &Context) {
        if !self.pending_status && !self.restarting {
            self.pending_status = true;
            self.spawn(ctx, || Event::Status(backend::status()));
        }
    }
    fn poll(&mut self, ctx: &Context) {
        while let Ok(event) = self.rx.try_recv() {
            let result = match event {
                Event::Devices(devices) => {
                    self.settings.devices = devices;
                    continue;
                }
                Event::Status(status) => {
                    self.pending_status = false;
                    if !self.restarting {
                        self.status = status;
                    }
                    self.next_status = Instant::now() + Duration::from_secs(3);
                    continue;
                }
                Event::Saved(result) => {
                    self.saving = false;
                    result
                }
                Event::Applied(cfg, result) => {
                    self.restarting = false;
                    if result.is_ok() {
                        self.applied = cfg;
                    }
                    self.next_status = Instant::now();
                    result
                }
                Event::Folder(result) => result,
            };
            if !matches!(&result,Ok(s) if s.is_empty()) {
                self.notice = Some((result, Instant::now() + Duration::from_secs(5)));
            }
        }
        if !self.pending_status && !self.restarting {
            if Instant::now() >= self.next_status {
                self.refresh(ctx);
            } else {
                ctx.request_repaint_after(
                    self.next_status.saturating_duration_since(Instant::now()),
                );
            }
        }
    }

    fn header(&mut self, ui: &Ui, r: Rect) {
        let p = ui.painter();
        let y = r.center().y;
        let drag = ui.interact(r, ui.id().with("title"), Sense::drag());
        if drag.drag_started() {
            ui.ctx().send_viewport_cmd(ViewportCommand::StartDrag);
        }
        logo(p, pos2(32., y));
        p.text(
            pos2(75., y - 1.),
            Align2::LEFT_CENTER,
            "Clipper",
            bold(25.),
            TEXT,
        );
        if self.notice.is_none() && self.config_error.is_none() {
            let (text, color) = match self.status {
                Service::Unknown => ("Нет данных", MUTED),
                Service::Active => ("Сервис активен", GREEN),
                Service::Stopped => ("Сервис выключен", RED),
                Service::Starting => ("Запуск сервиса", GOLD),
            };
            let tag = p.layout_no_wrap(text.into(), semibold(13.5), color);
            let badge = Rect::from_min_size(pos2(180., y - 13.5), vec2(tag.size().x + 35., 27.));
            let resp = hit(ui, badge, "status").on_hover_text("Обновить статус clipper.service");
            if resp.clicked() {
                self.refresh(ui.ctx());
            }
            p.rect_filled(
                badge,
                14.,
                color.gamma_multiply(if resp.hovered() { 0.18 } else { 0.09 }),
            );
            p.circle_filled(badge.left_center() + vec2(14., 0.), 3.5, color);
            p.galley(pos2(badge.left() + 24., y - tag.size().y / 2.), tag, color);
        }
        let x = r.right();
        let folder = centered(pos2(x - 145., y), 135., 35.);
        let resp = hit(ui, folder, "folder").on_hover_text("~/Videos/Clips/saved");
        if resp.hovered() {
            p.rect_filled(folder, 8., HOVER);
        }
        if resp.clicked() {
            self.spawn(ui.ctx(), || Event::Folder(backend::open_folder()));
        }
        icon(p, Icon::Folder, folder.left_center() + vec2(20., 0.), MUTED);
        p.text(
            folder.left_center() + vec2(39., 0.),
            Align2::LEFT_CENTER,
            "Мои клипы",
            semibold(15.),
            TEXT,
        );
        p.vline(x - 64., (y - 10.)..=y + 10., Stroke::new(1.0_f32, EDGE));
        let close = centered(pos2(x - 32., y), 32., 32.);
        let resp = hit(ui, close, "close").on_hover_text("Закрыть окно");
        if resp.hovered() {
            p.rect_filled(close, 8., HOVER);
        }
        icon(
            p,
            Icon::Close,
            close.center(),
            if resp.hovered() { TEXT } else { MUTED },
        );
        if resp.clicked() {
            ui.ctx().send_viewport_cmd(ViewportCommand::Close);
        }
    }

    fn footer(&mut self, ui: &Ui, r: Rect, split: f32) {
        let busy = self.saving || self.restarting;
        let y = r.center().y;
        let h = (r.height() * 0.60).min(47.);
        let save = centered(pos2(split * 0.5, y), split - 52., h);
        let label = if self.saving {
            "Сохранение…"
        } else {
            "Сохранить клип"
        };
        if action(ui, save, Icon::Save, label, true, !busy)
            .on_hover_text(format!(
                "Сохранить из текущего буфера ({} с)",
                self.applied.length_sec
            ))
            .clicked()
        {
            self.saving = true;
            self.spawn(ui.ctx(), || Event::Saved(backend::save_clip()));
        }
        let right = r.right() - 26.;
        let apply = centered(pos2(right - 150., y), 300., h);
        let dirty = self.settings.cfg != self.applied;
        if dirty {
            let reset = centered(pos2((split + apply.left()) * 0.5, y), 98., h);
            let resp = hit(ui, reset, "reset").on_hover_text("Отменить изменения");
            ui.painter().text(
                reset.center(),
                Align2::CENTER_CENTER,
                "Отменить",
                semibold(14.5),
                if resp.hovered() { TEXT } else { MUTED },
            );
            if resp.clicked() && !busy {
                let devices = std::mem::take(&mut self.settings.devices);
                self.settings = Settings::new(self.applied.clone());
                self.settings.devices = devices;
            }
        }
        let label = if self.restarting {
            "Перезапуск…"
        } else {
            "Применить и перезапустить"
        };
        if action(
            ui,
            apply,
            Icon::Restart,
            label,
            false,
            !busy && self.config_error.is_none(),
        )
        .on_hover_text("Перезапуск очистит текущий буфер")
        .clicked()
        {
            let mut cfg = self.settings.cfg.clone();
            cfg.audio = cfg.audio.trim().to_string();
            if cfg.audio.is_empty() {
                cfg.audio = "default_output".into();
            }
            self.settings.cfg = cfg.clone();
            self.restarting = true;
            self.status = Service::Starting;
            self.spawn(ui.ctx(), move || {
                let result = backend::apply(&cfg);
                Event::Applied(cfg, result)
            });
        }
    }
    fn message(&mut self, ui: &Ui, r: Rect) {
        let now = Instant::now();
        if self.notice.as_ref().is_some_and(|(_, until)| now >= *until) {
            self.notice = None;
        }
        let (msg, color) = if let Some(error) = &self.config_error {
            (error, RED)
        } else if let Some((result, until)) = &self.notice {
            ui.ctx().request_repaint_after(*until - now);
            match result {
                Ok(msg) => (msg, GREEN),
                Err(msg) => (msg, RED),
            }
        } else {
            return;
        };
        let p = ui.painter();
        let mut job = text::LayoutJob::simple_singleline(msg.clone(), semibold(14.), color);
        job.wrap = text::TextWrapping::truncate_at_width(r.width() - 30.);
        let text = p.layout_job(job);
        let rect = centered(
            r.left_center() + vec2(text.size().x / 2. + 15., 0.),
            text.size().x + 30.,
            34.,
        );
        p.rect(rect, 9., FIELD, Stroke::new(1.0_f32, EDGE));
        p.galley(rect.center() - text.size() * 0.5, text, color);
        ui.interact(rect, ui.id().with("notice"), Sense::hover())
            .on_hover_text(msg);
    }

    fn draw(&mut self, ctx: &Context) {
        CentralPanel::default()
            .frame(Frame::none().fill(BG))
            .show(ctx, |ui| {
                let r = ui.max_rect();
                let top = (r.height() * 0.14).clamp(58., 74.);
                let bottom = r.height() - (r.height() * 0.17).clamp(67., 88.);
                let split = (r.width() * 0.375).round();
                let panel = Rect::from_min_max(pos2(0., top), pos2(split, bottom));
                self.header(ui, Rect::from_min_max(r.min, pos2(r.right(), top)));
                controls::duration(ui, panel, &mut self.settings.cfg.length_sec);
                self.settings.draw(
                    ui,
                    Rect::from_min_max(pos2(split, top), pos2(r.right(), bottom)),
                );
                let p = ui.painter();
                p.hline(r.x_range(), top, Stroke::new(1.0_f32, LINE));
                p.hline(r.x_range(), bottom, Stroke::new(1.0_f32, LINE));
                p.vline(split, top..=bottom, Stroke::new(1.0_f32, LINE));
                self.footer(ui, Rect::from_min_max(pos2(0., bottom), r.max), split);
                self.message(
                    ui,
                    Rect::from_min_max(pos2(177., 0.), pos2(r.right() - 218., top)),
                );
            });
    }
}

impl eframe::App for Clipper {
    fn update(&mut self, ctx: &Context, _: &mut eframe::Frame) {
        self.poll(ctx);
        self.draw(ctx);
    }
}
fn main() -> eframe::Result<()> {
    let options = eframe::NativeOptions {
        viewport: ViewportBuilder::default()
            .with_title("Clipper")
            .with_app_id("Clipper")
            .with_decorations(false)
            .with_inner_size([880., 520.])
            .with_min_inner_size([760., 420.]),
        centered: true,
        ..Default::default()
    };
    eframe::run_native(
        "Clipper",
        options,
        Box::new(|cc| Ok(Box::new(Clipper::start(&cc.egui_ctx)))),
    )
}
#[cfg(test)]
mod tests;
