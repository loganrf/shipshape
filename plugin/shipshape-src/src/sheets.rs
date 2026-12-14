//! Drawing sheets (spec phase 4): the lines plan with the table of offsets (EX-01, EX-04), the
//! arrangement views (EX-05) and the tank calibration tables (WT-05, EX-11).
//!
//! Lines, texts and tables are drawing symbols in paper mm, as in `draw`. The arrangement views
//! are SolidCraft's own drawing views of the model, with a symbol on top for the names.

use serde_json::{Value, json};

use crate::draw::{self, Art, CAP, CAP_SMALL, Rect, TITLE_BLOCK, cell, col};
use crate::frame::{cross, dot, scale};
use crate::host::{Body, call, num};
use crate::hydro::Hull;
use crate::lines::Prim;
use crate::units::{self, Q};
use crate::{PluginError, export, invalid, loading};

pub const LINES: &str = "Shipshape lines";
pub const ARRANGEMENT: &str = "Shipshape arrangement";
pub const TANKS: &str = "Shipshape tanks";

/// The sheet of the form: its name and its width and height (mm).
fn paper(p: &Value, default: &'static str) -> Result<(String, [f64; 2]), PluginError> {
    let name = p["paper"].as_str().unwrap_or(default).to_ascii_lowercase();
    let size = draw::paper_size(&name).ok_or_else(|| invalid("paper", "use a3, a2 or a1"))?;
    Ok((name, size))
}

fn in_block(q: [f64; 2], w: f64) -> bool {
    q[0] > w - TITLE_BLOCK[0] && q[1] < TITLE_BLOCK[1]
}

/// `lines-drawing`: the lines plan on a drawing sheet (profile with buttocks, half-breadth plan
/// with waterlines, body plan), at the largest preset scale that fits, and the table of offsets
/// on a second sheet.
pub fn lines_sheet(p: &Value, hull: &Hull) -> Result<Value, PluginError> {
    let (paper_name, [w, h]) = paper(p, "a2")?;
    let chord = p["chord_mm"].as_f64().filter(|c| *c > 0.0).unwrap_or(1.0);
    let data = export::lines_data(p, hull, chord)?;
    let u = units::load()?;
    // Waterline and buttock names, offsets and stations in the small length unit (mm by default).
    let small = move |v: f64| u.val(v, Q::Small, 0);
    // The drawing room: under the title line, inside the border.
    let (left, bottom, right, top) = (18.0, 14.0, w - 12.0, h - 24.0);
    // The largest scale at which the plan fits, with the body plan on the right of the profile
    // or under the half-breadth plan. At that scale, the plan goes in the middle of the room, or
    // as near to the middle as it can be and stay clear of the title block.
    let mut found = None;
    'scales: for n in draw::SCALES {
        for below in [false, true] {
            // The text height of the plan is such that the labels are CAP_SMALL high on paper.
            let plan = export::plan_with(&data, CAP_SMALL * n, below, &small);
            let (lo, hi) = plan.bounds();
            let (pw, ph) = ((hi[0] - lo[0]) / n, (hi[1] - lo[1]) / n);
            if pw > right - left || ph > top - bottom {
                continue;
            }
            let (cx, cy) = (left + (right - left - pw) / 2.0, bottom + (top - bottom - ph) / 2.0);
            for (ox, oy) in [(cx, cy), (cx, top - ph), (left, cy), (left, top - ph)] {
                let map = move |q: [f64; 2]| [ox + (q[0] - lo[0]) / n, oy + (q[1] - lo[1]) / n];
                let hit = plan.prims.iter().any(|pr| match pr {
                    Prim::Line(_, a, b) => in_block(map(*a), w) || in_block(map(*b), w),
                    Prim::Poly(_, pts) => pts.iter().any(|q| in_block(map(*q), w)),
                    Prim::Text(_, at, th, t) => in_block(map(*at), w)
                        || in_block(map([at[0] + 0.7 * th * t.chars().count() as f64, at[1]]), w),
                });
                if !hit {
                    found = Some((n, plan, lo, [ox, oy]));
                    break 'scales;
                }
            }
        }
    }
    let (n, plan, lo, [ox, oy]) = found.ok_or_else(|| invalid("paper", "the lines plan does not fit this sheet at 1:5000"))?;
    let map = |q: [f64; 2]| [ox + (q[0] - lo[0]) / n, oy + (q[1] - lo[1]) / n];
    let mut art = Art::default();
    for pr in &plan.prims {
        match pr {
            Prim::Line(layer, a, b) => art.line(&[map(*a), map(*b)], kind(layer)),
            Prim::Poly(layer, pts) => {
                let on_paper: Vec<[f64; 2]> = pts.iter().map(|q| map(*q)).collect();
                art.line(&draw::thin(&on_paper, 0.05), kind(layer));
            }
            Prim::Text(_, at, th, t) => {
                let cap = th / n;
                let q = map(*at);
                art.text([q[0], q[1] + cap / 2.0], t, cap, "left");
            }
        }
    }
    let name = hull.bodies.join(", ");
    let st = data.sections.iter().filter(|s| !s.is_empty()).count();
    art.text([18.0, h - 16.0], &format!(
        "Lines plan: {name}. Scale 1:{n}. {st} stations, {} waterlines, {} buttocks{}, the deck edge{}. Chord tolerance {:.2} mm.",
        data.wls.len(), data.bts.len(), if data.dwl.is_some() { ", DWL" } else { "" },
        match data.diagonals.len() { 0 => String::new(), k => format!(" and {k} diagonal{} at {:.0}° (developed above the centreline of the half-breadth plan)", if k > 1 { "s" } else { "" }, data.diagonals[0].angle) },
        data.chord), CAP, "left");
    let (dr, sheet) = draw::start_on(LINES, &paper_name)?;
    let mut symbols = draw::place(LINES, &sheet, art)?;
    let mut sheets = vec![sheet];

    if p["offsets_table"].as_bool().unwrap_or(true) {
        let sheet2 = draw::add_sheet("Offsets")?;
        let mut art = Art::default();
        let label = |i: usize| if i == 0 { "AP".to_string() } else if i == data.n_st - 1 { "FP".to_string() } else { i.to_string() };
        let st: Vec<String> = (0..data.n_st).map(label).collect();
        let xs: Vec<String> = data.xs.iter().map(|x| small(*x)).collect();
        let opt = |v: &Option<f64>| v.map(small).unwrap_or_else(|| "-".into());
        // As many columns as the sheet is wide.
        let room = ((w - 36.0) / 15.0) as usize;
        let mut cols = vec![("Station".to_string(), st.clone()), ("x".to_string(), xs.clone())];
        for (j, z) in data.levels.iter().enumerate().take(room.saturating_sub(2)) {
            let head = if Some(*z) == data.dwl { format!("DWL {}", small(*z)) } else { format!("WL {}", small(*z)) };
            cols.push((head, data.half_breadths.iter().map(|r| opt(&r[j])).collect()));
        }
        let half = (h - 24.0 - bottom) / 2.0;
        let half_cols = cols;
        let mut cols = vec![("Station".to_string(), st), ("x".to_string(), xs),
                            ("Keel".to_string(), data.keel.iter().map(opt).collect())];
        let room = ((w - TITLE_BLOCK[0] - 30.0) / 15.0) as usize;
        for (j, y) in data.bts.iter().enumerate().take(room.saturating_sub(4)) {
            cols.push((format!("Butt {}", small(*y)), data.heights.iter().map(|r| opt(&r[j])).collect()));
        }
        cols.push(("Sheer".to_string(), data.sheer.iter().map(opt).collect()));
        let upper = Rect { x: 18.0, y: bottom + half + 4.0, w: w - 36.0, h: half - 8.0 };
        let lower = Rect { x: 18.0, y: bottom, w: w - TITLE_BLOCK[0] - 24.0, h: half - 4.0 };
        // The tables of offsets are the data of the sheet: they can use a larger text (5 mm).
        // Both tables use the same text height.
        let cap = draw::table_cap(upper, &half_cols, 5.0).min(draw::table_cap(lower, &cols, 5.0));
        let s = u.small;
        draw::table_up_to(&mut art, upper, &format!("Half-breadths ({s}) at each station and waterline"), &half_cols, cap);
        draw::table_up_to(&mut art, lower, &format!("Heights above the baseline ({s}) at each station and buttock"), &cols, cap);
        art.text([18.0, h - 16.0], &format!("Table of offsets: {name}. Lengths in the ship frame, in {s}. x is from AP. A dash: the line does not meet the section."), CAP, "left");
        symbols += draw::place(&format!("{LINES} offsets"), &sheet2, art)?;
        sheets.push(sheet2);
    }
    Ok(json!({
        "drawing": dr, "sheets": sheets, "name": LINES, "paper": paper_name, "scale": format!("1:{n}"), "symbols": symbols,
        "chord_mm": data.chord, "triangles": data.triangles,
        "curves": {"stations": st, "waterlines": data.wl_curves.iter().filter(|c| !c.is_empty()).count(),
                   "buttocks": data.bt_curves.iter().filter(|c| !c.is_empty()).count(),
                   "deck_edge_points": data.deck.len(), "diagonals": data.diagonals.len()},
    }))
}

fn kind(layer: &str) -> &'static str {
    match layer {
        "GRID" => "thin",
        "DWL" => "centre",
        _ => "visible",
    }
}

/// The range of all bodies along a ship axis.
fn extent(hull: &Hull, all: &[Body], k: usize) -> (f64, f64) {
    all.iter().map(|b| hull.frame.extent(b.lo, b.hi, k))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)))
}

/// `arrangement-drawing`: the profile, the plan and transverse sections of all bodies of the
/// design, with hidden lines, and the names of the tanks and the weight items of the loading
/// data (EX-05).
pub fn arrangement(p: &Value, hull: &Hull, whole: &[Body], all: &[Body]) -> Result<Value, PluginError> {
    let (paper_name, [w, h]) = paper(p, "a2")?;
    let fr = hull.frame;
    let ((x0, x1), (y0, y1), (z0, z1)) = (extent(hull, all, 0), extent(hull, all, 1), extent(hull, all, 2));
    let (hx0, hx1) = extent(hull, whole, 0);
    // Sections: x in m from AP. Blank: one at the middle of the hull. `none`: no sections.
    let mut cuts: Vec<f64> = Vec::new();
    let text = p["sections"].as_str().unwrap_or("").trim().to_lowercase();
    let none = text == "none";
    for word in text.split(|c: char| c.is_whitespace() || c == ';').filter(|s| !s.is_empty() && !none) {
        let x = word.replace(',', ".").parse::<f64>().map_err(|_| invalid("sections", format!("`{word}` is not a number")))? * 1000.0;
        if !(hx0 + 1.0 < x && x < hx1 - 1.0) {
            return Err(invalid("sections", format!("the section at {word} m is not inside the hull ({:.3} m to {:.3} m)", hx0 / 1000.0, hx1 / 1000.0)));
        }
        cuts.push(x);
    }
    if cuts.is_empty() && !none {
        cuts.push((hx0 + hx1) / 2.0);
    }
    if cuts.len() > 4 {
        return Err(invalid("sections", "give 4 sections at most"));
    }
    let (len, beam, depth) = (x1 - x0, y1 - y0, z1 - z0);
    let (gap_x, gap_y) = (26.0, 30.0);
    // The room for the views: under the title, inside the border, with space for the labels.
    let (room_l, room_r, room_b, room_t) = (34.0, w - 14.0, 20.0, h - 32.0);
    // The views fit at 1:n with the top left corner of the profile at (left, top), and stay
    // clear of the title block.
    let fits = |n: f64, left: f64, top: f64| {
        let (l, b, d) = (len / n, beam / n, depth / n);
        let wide = left + l + if cuts.is_empty() { 0.0 } else { gap_x + b } <= room_r;
        let plan_bottom = top - d - gap_y - b;
        let plan_clear = plan_bottom >= room_b && (left + l + 14.0 <= w - TITLE_BLOCK[0] || plan_bottom >= TITLE_BLOCK[1] + 6.0);
        let sections_bottom = top - cuts.len() as f64 * (d + gap_y);
        wide && plan_clear && (cuts.is_empty() || sections_bottom >= TITLE_BLOCK[1])
    };
    // The largest scale at which the views fit. Then the views go in the middle of the room, or
    // as near to the middle as they can be and stay clear of the title block.
    let n = draw::SCALES.into_iter().find(|n| fits(*n, room_l, room_t))
        .ok_or_else(|| invalid("paper", "the arrangement does not fit this sheet at 1:5000"))?;
    let (gw, gh) = {
        let (l, b, d) = (len / n, beam / n, depth / n);
        let k = cuts.len() as f64;
        (l + if cuts.is_empty() { 0.0 } else { gap_x + b }, (d + gap_y + b).max(k * (d + gap_y) - gap_y))
    };
    let (cl, ct) = (room_l + (room_r - room_l - gw).max(0.0) / 2.0, room_t - (room_t - room_b - gh).max(0.0) / 2.0);
    let (left, top) = [(cl, ct), (cl, room_t), (room_l, ct)].into_iter().find(|(l, t)| fits(n, *l, *t)).unwrap_or((room_l, room_t));
    let (l, b, d) = (len / n, beam / n, depth / n);
    let style = if p["hidden_lines"].as_bool().unwrap_or(true) { "visible_hidden" } else { "visible" };
    let u = units::load()?;
    let (dr, sheet) = draw::start_on(ARRANGEMENT, &paper_name)?;
    let stbd = cross(fr.fwd, fr.up);
    let view = |direction: [f64; 3], up: [f64; 3], centre: [f64; 2]| call("drawing.view.base", json!({
        "sheet": sheet, "view": {"direction": direction, "up": up}, "scale": format!("1:{n}"),
        "position_mm": centre, "visual_style": style}));
    // Profile from starboard: forward is to the right. Plan from above: port is up the paper.
    let prof = view(scale(stbd, -1.0), fr.up, [left + l / 2.0, top - d / 2.0])?;
    let plan = view(scale(fr.up, -1.0), fr.port, [left + l / 2.0, top - d - gap_y - b / 2.0])?;
    let corner = |v: &Value| [num(&v["boundary_mm"]["min"][0]), num(&v["boundary_mm"]["min"][1])];
    let k = num(&prof["scale"]["factor"]);
    let (p0, q0) = (corner(&prof), corner(&plan));
    let pp = |x: f64, z: f64| [p0[0] + (x - x0) * k, p0[1] + (z - z0) * k];
    let pl = |x: f64, y: f64| [q0[0] + (x - x0) * k, q0[1] + (y - y0) * k];
    let mut art = Art::default();
    art.text([p0[0], top + 7.0], "PROFILE (from starboard)", CAP, "left");
    art.text([q0[0], top - d - gap_y + 7.0], "PLAN (port side up)", CAP, "left");
    // A name on the centreline of the plan goes above the line.
    let clear = |q: [f64; 2]| if (q[1] - (q0[1] + (0.0 - y0) * k)).abs() < 2.0 { [q[0], q[1] + 2.6] } else { q };

    // Sections, looking forward: starboard is on the right. Each is a section view of the profile.
    let mut views = vec![prof["view"].clone(), plan["view"].clone()];
    for (i, x) in cuts.iter().enumerate() {
        let at = |z: f64| { let m = fr.to_model([*x, 0.0, z]); [dot(m, fr.fwd), dot(m, fr.up)] };
        let centre = [left + l + gap_x + b / 2.0, top - d / 2.0 - i as f64 * (d + gap_y)];
        let v = call("drawing.view.section", json!({
            "parent": prof["view"], "line": {"kind": "full", "points": [at(z0 - 3.0 * n), at(z1 + 3.0 * n)], "arrows": "right"},
            "place": {"at": centre}}))?;
        let letter = v["letter"].as_str().unwrap_or("").to_string();
        // SolidCraft puts the letters above the view: the place of the cut goes below it.
        art.text([centre[0], centre[1] - d / 2.0 - 5.0],
                 &format!("Section {letter}-{letter} at x = {}, looking forward", u.with(x / 1000.0, Q::Len, 3)), CAP_SMALL, "centre");
        views.push(v["view"].clone());
    }

    // Reference lines on the profile and the plan.
    let over = 4.0 / k;
    art.line(&[pp(x0 - over, 0.0), pp(x1 + over, 0.0)], "thin");
    art.text([pp(x0 - over, 0.0)[0] - 1.0, pp(0.0, 0.0)[1]], "BL", CAP_SMALL, "right");
    art.line(&[pl(x0 - over, 0.0), pl(x1 + over, 0.0)], "centre");
    art.text([pl(x0 - over, 0.0)[0] - 1.0, pl(0.0, 0.0)[1]], "CL", CAP_SMALL, "right");
    if let Some(t) = p["draft_mm"].as_f64().filter(|t| *t > z0 && *t < z1) {
        art.line(&[pp(x0 - over, t), pp(x1 + over, t)], "centre");
        art.text([pp(x1 + over, t)[0] + 1.0, pp(0.0, t)[1]], &format!("DWL {}", u.with(t / 1000.0, Q::Len, 3)), CAP_SMALL, "left");
    }
    let mut marks = vec![(0.0, "AP")];
    if let Some(lpp) = hull.lpp {
        marks.push((lpp, "FP"));
    }
    for (x, label) in marks {
        art.line(&[pp(x, z0 - over), pp(x, z1 + over)], "thin");
        art.text([pp(x, 0.0)[0], pp(x, z0 - over)[1] - 2.5], label, CAP_SMALL, "centre");
        art.line(&[pl(x, y0 - over), pl(x, y1 + over)], "thin");
    }

    // All names go through draw::Labels, so that they do not overlap.
    let mut labels = draw::Labels::default();
    // The letters that SolidCraft draws at the ends of each section line, and the names of
    // the views and the reference lines, stay clear of the names.
    for x in &cuts {
        let (a, b) = (pp(*x, z1), pp(*x, z0));
        labels.keep([a[0] - 1.5, a[1], a[0] + 7.0, a[1] + 10.0]);
        labels.keep([b[0] - 1.5, b[1] - 10.0, b[0] + 7.0, b[1]]);
    }
    for (q, n) in [([p0[0], top + 7.0], 25), ([q0[0], top - d - gap_y + 7.0], 20)] {
        labels.keep([q[0], q[1] - CAP, q[0] + draw::text_width(n, CAP), q[1] + CAP]);
    }

    // The sub-assemblies (A5): a box round the bodies of each weight group, its name and mass,
    // and its centre of gravity. Only in a design that has roles.
    let mut groups: Vec<String> = Vec::new();
    if p["sub_assemblies"].as_bool().unwrap_or(true) {
        let asm = crate::assembly::read(&fr, &Default::default())?;
        if asm.parts.values().any(|part| !part.role.is_empty()) {
            for g in asm.groups() {
                let name = g["name"].as_str().unwrap_or_default().to_string();
                let members: Vec<&Body> = asm.bodies.iter()
                    .filter(|b| b.group == name && b.roles.iter().any(|r| crate::assembly::WINDAGE_ROLES.contains(&r.as_str())))
                    .filter_map(|b| all.iter().find(|x| x.name == b.name)).collect();
                let label = format!("{} ({})", crate::assembly::cut(&name, 30), u.with(num(&g["mass"]), Q::Mass, 2));
                let c = [num(&g["lcg"]) * 1000.0, num(&g["tcg"]) * 1000.0, num(&g["vcg"]) * 1000.0];
                if !members.is_empty() {
                    let ext = |k: usize| members.iter().map(|b| fr.extent(b.lo, b.hi, k))
                        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
                    let (rx, ry, rz) = (ext(0), ext(1), ext(2));
                    art.line(&[pp(rx.0, rz.0), pp(rx.1, rz.0), pp(rx.1, rz.1), pp(rx.0, rz.1), pp(rx.0, rz.0)], "thin");
                    art.line(&[pl(rx.0, ry.0), pl(rx.1, ry.0), pl(rx.1, ry.1), pl(rx.0, ry.1), pl(rx.0, ry.0)], "thin");
                    // The name goes above the box in the profile and in the plan.
                    for q in [pp(rx.0, rz.1), pl(rx.0, ry.1)] {
                        labels.put(&mut art, q, [q[0], q[1] + 1.8], &label, CAP_SMALL, "left");
                    }
                } else {
                    // A mass item with no body: its name at its centre of gravity.
                    let (a, b) = (pp(c[0], c[2]), pl(c[0], c[1]));
                    labels.put(&mut art, a, [a[0] + 2.0, a[1]], &label, CAP_SMALL, "left");
                    labels.put(&mut art, b, clear([b[0] + 2.0, b[1]]), &label, CAP_SMALL, "left");
                }
                // The centre of gravity: a circle with a cross, as a weight symbol.
                for q in [pp(c[0], c[2]), pl(c[0], c[1])] {
                    let ring: Vec<[f64; 2]> = (0..=16).map(|i| {
                        let t = i as f64 * std::f64::consts::PI / 8.0;
                        [q[0] + 1.5 * t.cos(), q[1] + 1.5 * t.sin()]
                    }).collect();
                    art.line(&ring, "visible");
                    art.line(&[[q[0] - 1.5, q[1]], [q[0] + 1.5, q[1]]], "visible");
                    art.line(&[[q[0], q[1] - 1.5], [q[0], q[1] + 1.5]], "visible");
                    labels.keep([q[0] - 1.5, q[1] - 1.5, q[0] + 1.5, q[1] + 1.5]);
                }
                groups.push(name);
            }
        }
    }

    // The tanks and the weight items of the loading data.
    let mut names = 0;
    if p["labels"].as_bool().unwrap_or(true) {
        let mut tank_names: Vec<(String, [f64; 2], [f64; 2])> = Vec::new();
        let doc = loading::load()?;
        let body_box = |name: &str| all.iter().find(|b| b.name == name)
            .map(|b| (fr.extent(b.lo, b.hi, 0), fr.extent(b.lo, b.hi, 1), fr.extent(b.lo, b.hi, 2)));
        let mid = |r: (f64, f64)| (r.0 + r.1) / 2.0;
        for t in doc["tanks"].as_array().into_iter().flatten() {
            let name = t["name"].as_str().unwrap_or_default();
            let bx = match t["body"].as_str() {
                Some(body) => body_box(body),
                None => {
                    // A box tank has no body: draw its box, cut to the hull's own box.
                    let (hx, hy, hz) = (extent(hull, whole, 0), extent(hull, whole, 1), extent(hull, whole, 2));
                    let side = |key: &str, ext: (f64, f64)| match t["box"][key].as_array() {
                        Some(r) => ((num(&r[0]) * 1000.0).max(ext.0), (num(&r[1]) * 1000.0).min(ext.1)),
                        None => ext,
                    };
                    let (rx, ry, rz) = (side("x", hx), side("y", hy), side("z", hz));
                    art.line(&[pp(rx.0, rz.0), pp(rx.1, rz.0), pp(rx.1, rz.1), pp(rx.0, rz.1), pp(rx.0, rz.0)], "hidden");
                    art.line(&[pl(rx.0, ry.0), pl(rx.1, ry.0), pl(rx.1, ry.1), pl(rx.0, ry.1), pl(rx.0, ry.0)], "hidden");
                    Some((rx, ry, rz))
                }
            };
            if let Some((rx, ry, rz)) = bx {
                tank_names.push((name.to_string(), pp(mid(rx), mid(rz)), pl(mid(rx), mid(ry))));
                names += 1;
            }
        }
        let mut crosses: Vec<(String, [f64; 2], [f64; 2])> = Vec::new();
        for it in doc["items"].as_array().into_iter().flatten() {
            let name = it["name"].as_str().unwrap_or_default();
            // A sub-assembly drawn above replaces the lightship items of its group (the
            // items of the assembly and of the estimate), as in the compare.
            if it["group"] == "lightship" && groups.contains(&crate::compare::group_name(it)) {
                continue;
            }
            let at = match (it["lcg"].as_f64(), it["tcg"].as_f64(), it["vcg"].as_f64()) {
                (Some(x), Some(y), Some(z)) => Some([x * 1000.0, y * 1000.0, z * 1000.0]),
                _ => it["body"].as_str().and_then(body_box).map(|(rx, ry, rz)| [mid(rx), mid(ry), mid(rz)]),
            };
            let Some(c) = at else { continue };
            crosses.push((name.to_string(), pp(c[0], c[2]), pl(c[0], c[1])));
            names += 1;
        }
        // Many weight items have their centres near each other (on the centreline of the plan
        // above all). The names go where they do not overlap, with leader lines (draw::Labels).
        // The crosses and the tank names are placed first, so that no name covers them.
        for (_, a, b) in &crosses {
            for q in [a, b] {
                art.line(&[[q[0] - 1.2, q[1]], [q[0] + 1.2, q[1]]], "visible");
                art.line(&[[q[0], q[1] - 1.2], [q[0], q[1] + 1.2]], "visible");
                labels.keep([q[0] - 1.2, q[1] - 1.2, q[0] + 1.2, q[1] + 1.2]);
            }
        }
        for (name, a, b) in &tank_names {
            labels.put(&mut art, *a, *a, name, CAP_SMALL, "centre");
            labels.put(&mut art, *b, clear(*b), name, CAP_SMALL, "centre");
        }
        // From aft to forward, so that the names that move go the same way.
        crosses.sort_by(|a, b| a.1[0].total_cmp(&b.1[0]));
        for (name, a, b) in &crosses {
            labels.put(&mut art, *a, [a[0] + 2.0, a[1]], name, CAP_SMALL, "left");
            labels.put(&mut art, *b, clear([b[0] + 2.0, b[1]]), name, CAP_SMALL, "left");
        }
    }
    art.text([18.0, h - 16.0], &format!(
        "General arrangement: {}. Scale 1:{n}. {}A cross is the centre of gravity of a weight item.{}",
        hull.bodies.join(", "), if style == "visible_hidden" { "Hidden lines show the bodies inside the hull. " } else { "" },
        if groups.is_empty() { "" } else { " Thin box: a sub-assembly. Circled cross: its centre of gravity." }), CAP, "left");
    let symbols = draw::place(ARRANGEMENT, &sheet, art)?;
    Ok(json!({"drawing": dr, "sheet": sheet, "name": ARRANGEMENT, "paper": paper_name, "scale": format!("1:{n}"),
              "views": views, "sections": cuts.iter().map(|x| x / 1000.0).collect::<Vec<_>>(), "names": names, "symbols": symbols,
              "sub_assemblies": groups}))
}

/// The places of the tank tables on A3 sheets, as many as fit on a sheet. There are two columns:
/// the left one (full height) and the right one (above the title block). Each table goes in the
/// column with the larger part of its height free, so that the two columns fill equally. A sheet
/// with 3 tables or less uses the panels of `draw::panels`, so that the tables are larger.
fn tank_places(tanks: &[Value]) -> Vec<Vec<Rect>> {
    let columns = [Rect { x: 18.0, y: 14.0, w: 200.0, h: 251.0 }, Rect { x: 226.0, y: 80.0, w: 182.0, h: 185.0 }];
    let mut sheets: Vec<Vec<Rect>> = vec![Vec::new()];
    let mut used = [0.0f64; 2];
    for t in tanks {
        let rows = t["rows"].as_array().map_or(0, Vec::len);
        // The height at 2.5 mm, but not more than a full column (a long table shows every n-th row).
        let need = (draw::table_height(rows, 2.5) + 4.0).min(columns[1].h);
        let free = |c: usize, used: &[f64; 2]| (columns[c].h - used[c]) / columns[c].h;
        let pick = |used: &[f64; 2]| [0, 1].into_iter().filter(|c| used[*c] + need <= columns[*c].h)
            .max_by(|a, b| free(*a, used).total_cmp(&free(*b, used)));
        let c = match pick(&used) {
            Some(c) => c,
            None => {
                sheets.push(Vec::new());
                used = [0.0; 2];
                0
            }
        };
        let col = columns[c];
        sheets.last_mut().unwrap().push(Rect { x: col.x, y: col.y + col.h - used[c] - need, w: col.w, h: need });
        used[c] += need;
    }
    sheets.into_iter().filter(|s| !s.is_empty())
        .map(|s| if s.len() <= 3 { draw::panels(s.len()) } else { s })
        .collect()
}

/// `tank-table`: the calibration table of each tank, as many tables on an A3 sheet as fit.
pub fn tank_tables(tanks: &[Value], hull: &str) -> Result<Value, PluginError> {
    let u = units::load()?;
    let (dr, first) = draw::start(TANKS)?;
    let mut sheets = Vec::new();
    let mut rest = tanks;
    for (i, places) in tank_places(tanks).into_iter().enumerate() {
        let (group, next) = rest.split_at(places.len().min(rest.len()));
        rest = next;
        let sheet = if i == 0 { first.clone() } else { draw::add_sheet(&format!("Tanks {}", i + 1))? };
        let mut art = Art::default();
        // All the tables on a sheet have the same text height.
        let tables: Vec<(Rect, String, Vec<(String, Vec<String>)>)> = group.iter().zip(places).map(|(t, r)| {
            let rows = t["rows"].as_array().cloned().unwrap_or_default();
            let c = |h: &str, key: &str, q: Q| (u.head(h, q), u.col(&rows, key, q, 3));
            (r, format!(
                "Tank {}: capacity {} {}, content {} {}", t["name"].as_str().unwrap_or_default(), u.cell(&t["capacity"], Q::Volume, 3), u.name(Q::Volume),
                u.cell(&t["density"], Q::Density, 3), u.name(Q::Density)),
             vec![c("Sounding", "sounding", Q::Len), c("Ullage", "ullage", Q::Len), c("Volume", "volume", Q::Volume),
                  ("Fill (%)".to_string(), col(&rows, "percent", 1)),
                  c("Mass", "mass", Q::Mass), c("LCG", "lcg", Q::Len), c("TCG", "tcg", Q::Len), c("VCG", "vcg", Q::Len), c("FSM", "fsm", Q::Moment)])
        }).collect();
        let cap = tables.iter().map(|(r, _, cols)| draw::table_cap(*r, cols, 3.5)).fold(f64::INFINITY, f64::min);
        for (r, title, cols) in &tables {
            draw::table_up_to(&mut art, *r, title, cols, cap);
        }
        art.text([18.0, 297.0 - 16.0], &format!(
            "Tank calibration tables: {hull}. Sounding from the lowest point of the tank; ullage from its highest point. Centres in {} in the ship frame.", u.length), CAP, "left");
        draw::place(&if i == 0 { TANKS.to_string() } else { format!("{TANKS} sheet {}", i + 1) }, &sheet, art)?;
        sheets.push(sheet);
    }
    Ok(json!({"drawing": dr, "sheets": sheets, "name": TANKS}))
}

/// The tank tables as text for the note. A note holds a limited number of characters: if all
/// the rows do not fit, each table shows every 2nd, 3rd, ... row (and always the last row).
pub fn tank_text(title: &str, tanks: &[Value]) -> String {
    let most = tanks.iter().map(|t| t["rows"].as_array().map_or(0, Vec::len)).max().unwrap_or(0).max(2);
    let mut text = String::new();
    for every in 1..most {
        text = tank_text_every(title, tanks, every);
        if text.chars().count() <= crate::note::ROOM {
            break;
        }
    }
    text
}

fn tank_text_every(title: &str, tanks: &[Value], every: usize) -> String {
    let mut t = format!("{title}\n");
    if every > 1 {
        t.push_str(&format!("The note shows one row of each {every}. The drawing and a table of one tank have all the rows.\n"));
    }
    for tank in tanks {
        t.push_str(&format!("Tank {}: capacity {} m³, content {} t/m³\n", tank["name"].as_str().unwrap_or_default(),
                            cell(&tank["capacity"], 3), cell(&tank["density"], 3)));
        t.push_str("Sound. (m)  Ullage (m)  Vol. (m³)  Fill (%)  Mass (t)  LCG (m)  TCG (m)  VCG (m)  FSM (t·m)\n");
        let rows: Vec<&Value> = tank["rows"].as_array().into_iter().flatten().collect();
        for (i, r) in rows.iter().enumerate() {
            if i % every != 0 && i + 1 != rows.len() {
                continue;
            }
            t.push_str(&format!("{:>10}  {:>10}  {:>9}  {:>8}  {:>8}  {:>7}  {:>7}  {:>7}  {:>9}\n",
                                cell(&r["sounding"], 3), cell(&r["ullage"], 3), cell(&r["volume"], 3), cell(&r["percent"], 1),
                                cell(&r["mass"], 3), cell(&r["lcg"], 3), cell(&r["tcg"], 3), cell(&r["vcg"], 3), cell(&r["fsm"], 3)));
        }
    }
    t.trim_end().to_string()
}
