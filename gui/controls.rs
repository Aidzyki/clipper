use crate::{backend::Devices, style::*};
use clipper::Config;
use eframe::egui::*;
use std::f32::consts::{PI, TAU};

fn surface(ui: &Ui, r: Rect, id: impl std::hash::Hash, selected: bool) -> Response {
    let resp = hit(ui, r, id);
    let (fill, edge) = if selected {
        (SELECTED, ORANGE_EDGE)
    } else if resp.hovered() {
        (HOVER, MUTED)
    } else {
        (FIELD, EDGE)
    };
    ui.painter().rect(
        r,
        8.,
        fill,
        Stroke::new(1.0_f32, if resp.has_focus() { ORANGE } else { edge }),
    );
    resp
}

fn preset(ui: &Ui, r: Rect, name: &str, value: u32, num: &mut u32, suffix: &str) {
    let active = *num == value;
    if surface(ui, r, (name, value), active).clicked() {
        *num = value;
    }
    ui.painter().text(
        r.center(),
        Align2::CENTER_CENTER,
        format!("{value}{suffix}"),
        semibold(15.),
        if active { ORANGE } else { TEXT },
    );
}

fn numeric(
    ui: &mut Ui,
    r: Rect,
    n: &mut u32,
    range: std::ops::RangeInclusive<u32>,
    font: FontId,
    tip: &str,
) {
    ui.scope_builder(UiBuilder::new().max_rect(r), |ui| {
        ui.set_clip_rect(r.expand(2.));
        let s = ui.style_mut();
        s.spacing.interact_size = r.size();
        s.spacing.button_padding = Vec2::ZERO;
        s.text_styles.insert(TextStyle::Button, font);
        s.visuals.button_frame = false;
        s.visuals.widgets.inactive.weak_bg_fill = Color32::TRANSPARENT;
        s.visuals.widgets.hovered.weak_bg_fill = Color32::TRANSPARENT;
        s.visuals.widgets.active.weak_bg_fill = Color32::TRANSPARENT;
        ui.put(r, DragValue::new(n).speed(0.5).range(range))
            .on_hover_text(tip);
    });
}

// Reserve most of the dial for short clips, keeping the full five-minute range.
fn fraction(n: u32) -> f32 {
    if n <= 30 {
        (n as f32 - 5.) / 25. * 0.6
    } else if n <= 60 {
        0.6 + (n as f32 - 30.) / 150.
    } else {
        0.8 + (n as f32 - 60.) / 1200.
    }
}
fn seconds(f: f32) -> u32 {
    let n = if f <= 0.6 {
        5. + f * 25. / 0.6
    } else if f <= 0.8 {
        30. + (f - 0.6) * 150.
    } else {
        60. + (f - 0.8) * 1200.
    };
    n.round().clamp(5., 300.) as u32
}
fn glow(p: &Painter, center: Pos2, radius: f32, color: Color32) {
    let mut m = Mesh::default();
    m.colored_vertex(center, color);
    for i in 0..=64 {
        m.colored_vertex(
            center + Vec2::angled(TAU * i as f32 / 64.) * radius,
            Color32::TRANSPARENT,
        );
        if i > 0 {
            m.add_triangle(0, i, i + 1);
        }
    }
    p.add(m);
}

pub fn duration(ui: &mut Ui, panel: Rect, n: &mut u32) {
    let p = ui.painter().with_clip_rect(panel);
    let h = panel.height();
    let radius = ((h - 76.) * 0.5).min(panel.width() * 0.39).min(141.);
    let c = panel.center() - vec2(0., 23.);
    let start = PI * 0.72;
    let sweep = PI * 1.56;
    let dir = |f: f32| Vec2::angled(start + sweep * f);
    let ring = ui.interact(
        Rect::from_center_size(c, Vec2::splat(radius * 2. + 22.)),
        ui.id().with("dial"),
        Sense::click_and_drag(),
    );
    if let Some(pos) = ring.hover_pos() {
        if ((pos - c).length() - radius).abs() < 18. {
            ui.ctx().set_cursor_icon(CursorIcon::PointingHand);
        }
    }
    if let Some(pos) = ring.interact_pointer_pos() {
        let delta = pos - c;
        if delta.length() > radius * 0.70 {
            let a = (delta.angle() - start).rem_euclid(TAU);
            if a <= sweep {
                *n = seconds(a / sweep);
            }
        }
    }
    let f = ui.ctx().animate_value_with_time(
        ring.id,
        fraction(*n),
        if ring.dragged() { 0. } else { 0.16 },
    );
    glow(
        &p,
        c,
        radius * 1.48,
        Color32::from_rgba_unmultiplied(255, 112, 49, 12),
    );
    let arc = |end: f32| {
        (0..=160)
            .map(|i| c + dir(end * i as f32 / 160.) * radius)
            .collect::<Vec<_>>()
    };
    p.add(Shape::line(arc(1.), Stroke::new(5.0_f32, EDGE)));
    for i in 0..=80 {
        let t = i as f32 / 80.;
        let color = if t <= f {
            if i % 5 == 0 {
                GOLD
            } else {
                ORANGE_EDGE
            }
        } else {
            EDGE
        };
        let d = dir(t);
        p.line_segment(
            [
                c + d * (radius - 11.),
                c + d * (radius - if i % 5 == 0 { 21. } else { 16. }),
            ],
            Stroke::new(1.5_f32, color),
        );
    }
    p.add(Shape::line(
        arc(f),
        Stroke::new(14.0_f32, Color32::from_rgba_unmultiplied(255, 104, 40, 8)),
    ));
    let lit = arc(f);
    for (i, pair) in lit.windows(2).enumerate() {
        let shade = Color32::from_rgb(255, 105 + (i * 79 / 160) as u8, 62 + (i * 40 / 160) as u8);
        p.line_segment([pair[0], pair[1]], Stroke::new(5.0_f32, shade));
    }
    let knob = c + dir(f) * radius;
    p.circle_filled(c + dir(0.) * radius, 2.5, Color32::from_rgb(255, 105, 62));
    glow(
        &p,
        knob,
        28.,
        Color32::from_rgba_unmultiplied(255, 116, 36, 140),
    );
    p.circle(knob, 8., GOLD, Stroke::new(2.0_f32, ORANGE));
    p.circle_filled(knob, 3.5, TEXT);
    let size = (radius * 0.54).min(70.);
    p.text(
        c - vec2(0., size * 0.76),
        Align2::CENTER_CENTER,
        "Длина клипа",
        semibold(15.),
        MUTED,
    );
    numeric(
        ui,
        centered(c - vec2(0., size * 0.12), size * 1.65, size * 1.1),
        n,
        5..=300,
        bold(size),
        "Введи от 5 до 300 секунд или потяни число",
    );
    let unit = match (*n % 100, *n % 10) {
        (11..=14, _) => "секунд",
        (_, 1) => "секунда",
        (_, 2..=4) => "секунды",
        _ => "секунд",
    };
    p.text(
        c + vec2(0., size * 0.71),
        Align2::CENTER_CENTER,
        unit,
        FontId::proportional(15.),
        MUTED,
    );
    for (sign, offset) in [(-1, -0.28), (1, 0.28)] {
        let pos = c + vec2(radius * offset, radius * 0.81);
        let response = hit(ui, centered(pos, 32., 32.), ("inc", sign));
        if response.clicked() {
            *n = n.saturating_add_signed(sign).clamp(5, 300);
        }
        let col = if response.hovered() { ORANGE } else { MUTED };
        p.circle(
            pos,
            14.,
            if response.hovered() { HOVER } else { FIELD },
            Stroke::new(1.0_f32, EDGE),
        );
        p.line_segment(
            [pos - vec2(5., 0.), pos + vec2(5., 0.)],
            Stroke::new(1.6_f32, col),
        );
        if sign == 1 {
            p.line_segment(
                [pos - vec2(0., 5.), pos + vec2(0., 5.)],
                Stroke::new(1.6_f32, col),
            );
        }
    }
    let w = (panel.width() - 48.).min(300.);
    for (i, sec) in [15, 30, 45, 60].iter().enumerate() {
        let pos = pos2(c.x + (i as f32 - 1.5) * w / 4., panel.bottom() - h * 0.102);
        preset(ui, centered(pos, w / 4. - 7., 34.), "sec", *sec, n, " с");
    }
}

fn dropdown(
    ui: &mut Ui,
    r: Rect,
    key: &str,
    selected: Option<&str>,
    options: &[(String, String)],
) -> Option<String> {
    let id = ui.id().with(("popup", key));
    let resp = surface(ui, r, key, false);
    let editing = selected.is_none();
    let selected = selected.unwrap_or_default();
    if resp.clicked()
        && (!editing
            || resp
                .interact_pointer_pos()
                .is_none_or(|pos| pos.x >= r.right() - 36.))
    {
        ui.memory_mut(|m| m.toggle_popup(id));
    }
    if !editing {
        let label = options
            .iter()
            .find(|(k, _)| k == selected)
            .map(|(_, v)| v.as_str())
            .unwrap_or(selected);
        let mut job = text::LayoutJob::simple_singleline(label.into(), semibold(15.), TEXT);
        job.wrap = text::TextWrapping::truncate_at_width(r.width() - 46.);
        let galley = ui.painter().layout_job(job);
        if galley.elided {
            resp.clone().on_hover_text(label);
        }
        ui.painter().galley(
            r.left_center() + vec2(13., -galley.size().y / 2.),
            galley,
            TEXT,
        );
    }
    icon(
        ui.painter(),
        Icon::Down,
        r.right_center() - vec2(18., 0.),
        MUTED,
    );
    let mut choice = None;
    popup::popup_below_widget(
        ui,
        id,
        &resp,
        popup::PopupCloseBehavior::CloseOnClick,
        |ui| {
            ScrollArea::vertical().max_height(162.).show(ui, |ui| {
                for (k, label) in options {
                    if ui.selectable_label(k == selected, label).clicked() {
                        choice = Some(k.clone());
                    }
                }
            });
        },
    );
    choice
}

pub struct Settings {
    pub cfg: Config,
    pub devices: Devices,
    pub edit_audio: bool,
    pub edit_fps: bool,
}

pub const AUDIO: [(&str, &str); 3] = [
    ("default_output", "Системный звук"),
    ("default_output|default_input", "Система и микрофон"),
    ("default_input", "Микрофон"),
];
impl Settings {
    pub fn new(mut cfg: Config) -> Self {
        cfg.fps = cfg.fps.clamp(15, 240);
        cfg.length_sec = cfg.length_sec.clamp(5, 300);
        let edit_audio = !AUDIO.iter().any(|(k, _)| *k == cfg.audio);

        Self {
            cfg,
            devices: Devices::default(),
            edit_audio,
            edit_fps: false,
        }
    }
    pub fn draw(&mut self, ui: &mut Ui, panel: Rect) {
        let gap = if panel.height() > 320. { 18. } else { 8. };
        let row = (panel.height() - gap * 2.) / 5.;
        let pad = (panel.width() * 0.056).min(36.);
        let left = panel.left() + pad;
        let right = panel.right() - pad;
        let width = (right - left - 146.).min(440.);
        let p = ui.painter().clone();
        let field = |i: usize, symbol: Icon, label: &str| {
            let y = panel.top() + gap + row * (i as f32 + 0.5);
            icon(&p, symbol, pos2(left + 10., y), MUTED);
            p.text(
                pos2(left + 32., y),
                Align2::LEFT_CENTER,
                label,
                semibold(15.5),
                TEXT,
            );
            centered(pos2(right - width / 2., y), width, (row - 14.).min(41.))
        };
        let r = field(0, Icon::Screen, "Монитор");
        if let Some(t) = dropdown(
            ui,
            r,
            "monitor",
            Some(&self.cfg.target),
            &self.devices.monitors,
        ) {
            self.cfg.target = t;
        }
        let r = field(1, Icon::Fps, "Частота, FPS");
        let edit = centered(r.right_center() - vec2(19., 0.), 38., r.height());
        if surface(ui, edit, "fps-edit", self.edit_fps)
            .on_hover_text("Своя частота кадров")
            .clicked()
        {
            self.edit_fps = !self.edit_fps;
        }
        icon(
            &p,
            if self.edit_fps {
                Icon::Check
            } else {
                Icon::Pen
            },
            edit.center(),
            if self.edit_fps { ORANGE } else { MUTED },
        );
        if self.edit_fps {
            let custom = Rect::from_min_max(r.min, r.max - vec2(44., 0.));
            p.rect(custom.expand(2.), 6., BG, Stroke::NONE);
            p.rect(custom, 8., FIELD, Stroke::new(1.0_f32, ORANGE_EDGE));
            numeric(
                ui,
                custom.shrink(3.),
                &mut self.cfg.fps,
                15..=240,
                semibold(16.),
                "От 15 до 240 кадров в секунду",
            );
        } else {
            let mut choices = vec![30, 60, 120, 144];
            if !choices.contains(&self.cfg.fps) {
                choices.push(self.cfg.fps);
                choices.sort_unstable();
            }
            let w = (width - 39.) / choices.len() as f32;
            for (i, fps) in choices.into_iter().enumerate() {
                let cell = centered(
                    r.left_center() + vec2((i as f32 + 0.5) * w - 2.5, 0.),
                    w - 5.,
                    r.height(),
                );
                preset(ui, cell, "fps", fps, &mut self.cfg.fps, "");
            }
        }
        let r = field(2, Icon::Audio, "Звук");
        let mut audio: Vec<_> = AUDIO
            .iter()
            .map(|(k, v)| (k.to_string(), v.to_string()))
            .collect();
        audio.push(("".to_owned(), "Своё устройство…".to_owned()));
        if let Some(a) = dropdown(
            ui,
            r,
            "audio",
            (!self.edit_audio).then_some(self.cfg.audio.as_str()),
            &audio,
        ) {
            self.edit_audio = a.is_empty();
            if !self.edit_audio {
                self.cfg.audio = a;
            } else if AUDIO.iter().any(|(k, _)| *k == self.cfg.audio) {
                self.cfg.audio.clear();
            }
        }
        if self.edit_audio {
            let edit = Rect::from_min_max(r.min + vec2(7., 4.), r.max - vec2(36., 4.));
            p.rect_filled(edit, 0., FIELD);
            ui.put(
                edit,
                TextEdit::singleline(&mut self.cfg.audio)
                    .frame(false)
                    .hint_text("Имя устройства"),
            )
            .on_hover_text("Имена источников через |");
        }
        let r = field(3, Icon::Chip, "Кодек");
        for (i, (k, v)) in [("h264", "H.264"), ("hevc", "HEVC"), ("av1", "AV1")]
            .into_iter()
            .enumerate()
        {
            let w = (width + 6.) / 3.;
            let rect = centered(
                r.left_center() + vec2((i as f32 + 0.5) * w - 3., 0.),
                w - 6.,
                r.height(),
            );
            let active = self.cfg.encoder == k;
            let unavailable =
                !self.devices.codecs.is_empty() && !self.devices.codecs.iter().any(|s| s == k);
            let resp = surface(ui, rect, k, active);
            if resp.clicked() {
                self.cfg.encoder = k.into();
            }
            p.text(
                rect.center(),
                Align2::CENTER_CENTER,
                v,
                semibold(15.),
                if active { ORANGE } else { TEXT },
            );
            if unavailable {
                p.circle_filled(rect.right_top() + vec2(-8., 8.), 2.5, GOLD);
                resp.on_hover_text("Этот кодек не обнаружен на видеокарте");
            } else if !self.devices.codecs.is_empty() {
                resp.on_hover_text("Доступно аппаратное кодирование");
            }
        }
        let y = panel.bottom() - gap - row / 2. + 3.;
        p.hline(left..=right, y - row / 2., Stroke::new(1.0_f32, LINE));
        icon(&p, Icon::Cpu, pos2(left + 10., y), MUTED);
        p.text(
            pos2(left + 32., y - 10.),
            Align2::LEFT_CENTER,
            "Резервное кодирование",
            semibold(15.5),
            TEXT,
        );
        p.text(
            pos2(left + 32., y + 11.),
            Align2::LEFT_CENTER,
            "Использовать CPU при ошибке GPU",
            FontId::proportional(13.5),
            MUTED,
        );
        let resp = hit(
            ui,
            centered(pos2((left + right) / 2., y), right - left, row - 4.),
            "fallback",
        );
        if resp.clicked() {
            self.cfg.fallback_cpu = !self.cfg.fallback_cpu;
        }
        let t = ui.ctx().animate_bool(resp.id, self.cfg.fallback_cpu);
        let sw = pos2(right - 22., y);
        p.rect_filled(
            centered(sw, 44., 24.),
            12.,
            if self.cfg.fallback_cpu { ORANGE } else { EDGE },
        );
        p.circle_filled(
            sw + vec2(-10. + 20. * t, 0.),
            9.,
            if self.cfg.fallback_cpu { DARK } else { TEXT },
        );
        resp.on_hover_text("Запасной режим может снизить FPS в игре");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn all_durations_are_reachable() {
        for n in 5..=300 {
            assert_eq!(seconds(fraction(n)), n);
        }
    }
}
