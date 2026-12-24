use eframe::egui::*;

const fn rgb(hex: u32) -> Color32 {
    Color32::from_rgb((hex >> 16) as u8, (hex >> 8) as u8, hex as u8)
}
pub const BG: Color32 = rgb(0x111216);
pub const LINE: Color32 = rgb(0x2a2b31);
pub const FIELD: Color32 = rgb(0x1b1c22);
pub const HOVER: Color32 = rgb(0x25262d);
pub const EDGE: Color32 = rgb(0x35363f);
pub const TEXT: Color32 = rgb(0xf5f5f7);
pub const MUTED: Color32 = rgb(0xa5a6b1);
pub const ORANGE: Color32 = rgb(0xff8b54);
pub const GOLD: Color32 = rgb(0xffbf72);
pub const DARK: Color32 = rgb(0x28160e);
pub const GREEN: Color32 = rgb(0x63dfae);
pub const RED: Color32 = rgb(0xff817c);
pub const SELECTED: Color32 = rgb(0x3c2922);
pub const ORANGE_EDGE: Color32 = rgb(0x885035);

pub fn semibold(size: f32) -> FontId {
    FontId::new(size, FontFamily::Name("medium".into()))
}
pub fn bold(size: f32) -> FontId {
    FontId::new(size, FontFamily::Name("bold".into()))
}

pub fn configure(ctx: &Context) {
    let mut fonts = FontDefinitions::default();
    for (name, file, family) in [
        (
            "regular",
            include_bytes!("fonts/OpenSans-Regular.ttf").as_slice(),
            FontFamily::Proportional,
        ),
        (
            "medium",
            include_bytes!("fonts/OpenSans-SemiBold.ttf").as_slice(),
            semibold(14.).family,
        ),
        (
            "bold",
            include_bytes!("fonts/OpenSans-Bold.ttf").as_slice(),
            bold(14.).family,
        ),
    ] {
        fonts
            .font_data
            .insert(name.into(), FontData::from_static(file));
        fonts
            .families
            .entry(family)
            .or_default()
            .insert(0, name.into());
    }
    ctx.set_fonts(fonts);
    ctx.style_mut(|s| {
        s.explanation_tooltips = false;
        s.text_styles
            .insert(TextStyle::Body, FontId::proportional(15.));
        s.text_styles.insert(TextStyle::Button, semibold(15.));
        s.visuals = Visuals::dark();
        s.visuals.override_text_color = Some(TEXT);
        s.visuals.window_fill = FIELD;
        s.visuals.window_stroke = Stroke::new(1.0_f32, EDGE);
        s.visuals.window_rounding = 10.0.into();
        s.visuals.extreme_bg_color = BG;
        s.visuals.selection.bg_fill = rgb(0x77412e);
        s.visuals.selection.stroke = Stroke::new(1.0_f32, ORANGE);
        s.visuals.widgets.hovered.weak_bg_fill = HOVER;
        s.visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, ORANGE);
        s.visuals.widgets.active.bg_stroke = Stroke::new(1.0_f32, ORANGE);
        s.spacing.menu_margin = Margin::same(6.);
        s.spacing.item_spacing.y = 3.;
    });
}

pub fn hit(ui: &Ui, rect: Rect, id: impl std::hash::Hash) -> Response {
    ui.interact(rect, ui.id().with(id), Sense::click())
        .on_hover_cursor(CursorIcon::PointingHand)
}
pub fn centered(p: Pos2, w: f32, h: f32) -> Rect {
    Rect::from_center_size(p, vec2(w, h))
}

pub fn logo(p: &Painter, at: Pos2) {
    for (x, color) in [(0., ORANGE), (11., GOLD)] {
        let points = [(0., -12.), (8., -12.), (1., 12.), (-7., 12.)];
        p.add(Shape::convex_polygon(
            points.map(|(a, b)| at + vec2(x + a, b)).to_vec(),
            color,
            Stroke::NONE,
        ));
    }
    p.add(Shape::convex_polygon(
        vec![at + vec2(23., -8.), at + vec2(33., 0.), at + vec2(18., 8.)],
        TEXT,
        Stroke::NONE,
    ));
}

#[derive(Clone, Copy)]
pub enum Icon {
    Screen,
    Fps,
    Audio,
    Chip,
    Cpu,
    Folder,
    Save,
    Restart,
    Close,
    Down,
    Pen,
    Check,
}

pub fn icon(p: &Painter, kind: Icon, center: Pos2, color: Color32) {
    let point = |x: f32, y: f32| center + vec2(x, y);
    let s = Stroke::new(1.65_f32, color);
    let line = |coords: &[(f32, f32)]| {
        p.add(Shape::line(
            coords.iter().map(|&(x, y)| point(x, y)).collect(),
            s,
        ));
    };
    let outline = |x: f32, y: f32, w: f32, h: f32, r: f32| {
        p.rect_stroke(centered(point(x, y), w, h), r, s);
    };
    match kind {
        Icon::Screen => {
            outline(0., -1.5, 18., 13., 2.5);
            line(&[(0., 5.), (0., 8.)]);
            line(&[(-5., 8.), (5., 8.)]);
        }
        Icon::Fps => {
            let arc = (0..=36)
                .map(|i| center + Vec2::angled(2.7 + i as f32 * 0.112) * 9. + vec2(0., 2.))
                .collect();
            p.add(Shape::line(arc, s));
            line(&[(0., 2.), (4., -3.)]);
            p.circle_filled(point(0., 2.), 1.8, color);
        }
        Icon::Audio => {
            for (x, h) in [(-8., 2.), (-4., 6.), (0., 9.), (4., 4.), (8., 2.)] {
                line(&[(x, -h), (x, h)]);
            }
        }
        Icon::Chip => {
            outline(0., 0., 18., 15., 2.5);
            line(&[(-2., -3.7), (4., 0.), (-2., 3.7), (-2., -3.7)]);
        }
        Icon::Cpu => {
            outline(0., 0., 13., 13., 2.);
            outline(0., 0., 5., 5., 0.7);
            for i in [-4., 0., 4.] {
                for j in [-1., 1.] {
                    line(&[(i, j * 6.5), (i, j * 9.5)]);
                    line(&[(j * 6.5, i), (j * 9.5, i)]);
                }
            }
        }
        Icon::Folder => {
            line(&[
                (-8., -3.),
                (-8., -7.),
                (-2., -7.),
                (1., -4.),
                (8., -4.),
                (8., 6.),
                (7., 7.),
                (-7., 7.),
                (-8., 6.),
                (-8., -3.),
            ]);
            line(&[(-8., -1.), (8., -1.)]);
        }
        Icon::Save => {
            line(&[(-8., 2.), (-8., 7.), (8., 7.), (8., 2.)]);
            line(&[(0., -9.), (0., 2.)]);
            line(&[(-4.5, -2.), (0., 2.5), (4.5, -2.)]);
        }
        Icon::Restart => {
            p.add(Shape::line(
                (0..=38)
                    .map(|i| center + Vec2::angled(-2.55 + i as f32 * 0.14) * 7.7)
                    .collect(),
                s,
            ));
            line(&[(-7., -9.), (-7., -3.), (-1., -3.)]);
        }
        Icon::Close => {
            line(&[(-5.5, -5.5), (5.5, 5.5)]);
            line(&[(-5.5, 5.5), (5.5, -5.5)]);
        }
        Icon::Down => line(&[(-4.5, -2.), (0., 2.5), (4.5, -2.)]),
        Icon::Pen => line(&[
            (-6., 6.),
            (-5., 2.),
            (3., -6.),
            (6., -3.),
            (-2., 5.),
            (-6., 6.),
        ]),
        Icon::Check => line(&[(-6., 0.), (-2., 4.), (6., -5.)]),
    }
}

pub fn action(ui: &Ui, r: Rect, kind: Icon, label: &str, primary: bool, enabled: bool) -> Response {
    let resp = if enabled {
        hit(ui, r, label)
    } else {
        ui.interact(r, ui.id().with(label), Sense::hover())
    };
    let hover = resp.hovered() && enabled;
    let p = ui.painter();
    let (fill, stroke, fg) = if !enabled {
        (FIELD, EDGE, MUTED)
    } else if primary {
        (if hover { GOLD } else { ORANGE }, ORANGE, DARK)
    } else {
        (
            if hover { HOVER } else { FIELD },
            if hover { MUTED } else { EDGE },
            TEXT,
        )
    };
    p.rect(r, 10., fill, Stroke::new(1.0_f32, stroke));
    let font = semibold(if r.height() > 39. { 16. } else { 14.5 });
    let text = p.layout_no_wrap(label.into(), font, fg);
    let start = r.center().x - (text.size().x + 28.) * 0.5;
    icon(p, kind, pos2(start + 9., r.center().y), fg);
    p.galley(
        pos2(start + 28., r.center().y - text.size().y * 0.5),
        text,
        fg,
    );
    resp
}
