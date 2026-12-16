//! The results drawing of each entry: the charts and tables that the user picks with the
//! `draw_*` check boxes.

use serde_json::Value;

use crate::PluginError;
use serde_json::json;

use crate::draw::{self, Art, CAP, CAP_SMALL, Rect, Series, chart, col, f, table};
use crate::host::{Body, call, num};
use crate::hydro::Hull;
use crate::units::{self, Q, Units};

/// The drawing names. A new run replaces the drawing of the same name.
pub const HYDRO: &str = "Shipshape hydrostatics";
pub const STAB: &str = "Shipshape stability";
pub const KN: &str = "Shipshape KN";
pub const RESISTANCE: &str = "Shipshape resistance";
pub const PROPULSION: &str = "Shipshape propulsion";
pub const PLANING: &str = "Shipshape planing";
pub const CFD: &str = "Shipshape CFD";

/// True when the check box `key` is on.
pub fn on(p: &Value, key: &str) -> bool {
    p[key].as_bool().unwrap_or(false)
}

fn arr(v: &Value) -> Vec<Value> {
    v.as_array().cloned().unwrap_or_default()
}

/// `hydro-table`: the side view with the waterlines, the hydrostatic curves and the table.
pub fn hydro(p: &Value, out: &Value, hull: &Hull, whole: &[Body]) -> Result<Option<Value>, PluginError> {
    let (side, curves, tab) = (on(p, "draw_side"), on(p, "draw_curves"), on(p, "draw_table"));
    if !side && !curves && !tab {
        return Ok(None);
    }
    let rows = arr(&out["rows"]);
    // The side view is long and low: it goes in a band across the top of the sheet. The table
    // and the curves share the room under it (the table on the left, the curves on the right,
    // above the title block). With no side view, they use the panels of `draw::panels`.
    let (band, left, right, whole_w) = if side {
        (Rect { x: 18.0, y: 200.0, w: 390.0, h: 65.0 }, Rect { x: 18.0, y: 14.0, w: 205.0, h: 180.0 },
         Rect { x: 226.0, y: 80.0, w: 182.0, h: 114.0 }, Rect { x: 18.0, y: 80.0, w: 390.0, h: 114.0 })
    } else {
        let p2 = draw::panels(2);
        (Rect { x: 0.0, y: 0.0, w: 0.0, h: 0.0 }, Rect { w: 205.0, ..p2[0] }, p2[1], draw::panels(1)[0])
    };
    let u = units::load()?;
    let mut art = Art::default();
    let (dr, sheet) = draw::start(HYDRO)?;
    let mut title = format!("Upright hydrostatics: {}. Density {}. Drafts from the baseline.",
                            hull.bodies.join(", "), u.with(f(&out["density"]), Q::Density, 3));
    if side {
        title.push_str(&side_view(p, &rows, hull, whole, &sheet, band, &mut art, u)?);
    }
    // The checks of the table, in short, under the title (the design note has them in full).
    for (i, n) in arr(&out["notes"]).iter().filter_map(|n| n.as_str()).take(3).enumerate() {
        let first = n.split(". ").next().unwrap_or(n).trim_end_matches('.');
        art.text([18.0, 277.5 - 3.2 * i as f64], &format!("Check: {first}."), CAP_SMALL, "left");
    }
    // Drafts too shallow to use set the scale of the curves (BMt goes to infinity at the keel).
    let skip = crate::hydro::shallow_rows(&rows, crate::hydro::z_range(&hull.frame, whole));
    let deep = if skip < rows.len() { &rows[skip..] } else { &rows[..] };
    if curves {
        let r = if tab { right } else { whole_w };
        // Each quantity as a part of its largest value, so that all fit on one scale (curves of form).
        let tpc = if u.length == "ft" { "TPI" } else { "TPC" };
        let qty: [(&str, &str, Q, usize); 8] = [
            ("displacement", "Δ", Q::Mass, 1), ("kb", "KB", Q::Len, 3), ("bmt", "BMt", Q::Len, 3),
            ("bml", "BMl", Q::Len, 2), ("lcb", "LCB", Q::Len, 3), ("lcf", "LCF", Q::Len, 3),
            ("tpc", tpc, Q::Immersion, 3), ("mct", "MCT", Q::Mct, 3),
        ];
        let series: Vec<Series> = qty.iter().enumerate().map(|(i, (k, name, q, dp))| {
            let top = deep.iter().map(|r| f(&r[*k]).abs()).fold(0.0, f64::max).max(1e-12);
            Series {
                label: format!("{name} (max {})", u.with_sig(top, *q, *dp)),
                points: deep.iter().map(|r| [f(&r[*k]) / top, u.num(f(&r["draft"]), Q::Len)]).collect(),
                kind: "visible",
                label_at: Some((i as f64 + 0.5) / 8.0),
            }
        }).collect();
        let _ = chart(&mut art, Rect { w: r.w - 30.0, ..r }, "Hydrostatic curves", "Part of the largest value",
              &u.head("Draft T", Q::Len), &series, None, None);
    }
    if tab {
        let r = if curves { left } else { whole_w };
        let c = |h: &str, k: &str, q: Q, dp: usize| (u.head(h, q), u.col(&rows, k, q, dp));
        let n = |h: &str, k: &str, dp: usize| (h.to_string(), col(&rows, k, dp));
        let tpc = if u.length == "ft" { "TPI" } else { "TPC" };
        table(&mut art, r, "Upright hydrostatics", &[
            c("T", "draft", Q::Len, 3), c("Δ", "displacement", Q::Mass, 2), c("Volume", "volume", Q::Volume, 2), c("KB", "kb", Q::Len, 3),
            c("BMt", "bmt", Q::Len, 3), c("BMl", "bml", Q::Len, 2), c("KMt", "kmt", Q::Len, 3), c("LCB", "lcb", Q::Len, 3),
            c("LCF", "lcf", Q::Len, 3), c("Awp", "awp", Q::Area, 2), c(tpc, "tpc", Q::Immersion, 3), c("MCT", "mct", Q::Mct, 3),
            c("WSA", "wsa", Q::Area, 2), n("Cb", "cb", 3), n("Cwp", "cwp", 3),
        ]);
    }
    draw::finish(HYDRO, dr, sheet, &title, art).map(Some)
}

/// The most waterlines in the side view.
const MAX_LINES: usize = 8;

/// The side view in `r`, seen from starboard (bow on the right) or port, with a line at each
/// draft of the table (at most MAX_LINES) and the DWL for a design displacement. Returns a note
/// for the title.
#[allow(clippy::too_many_arguments)]
fn side_view(p: &Value, rows: &[Value], hull: &Hull, whole: &[Body], sheet: &Value, r: Rect, art: &mut Art, u: Units) -> Result<String, PluginError> {
    let side = p["side"].as_str().unwrap_or("starboard");
    if !matches!(side, "starboard" | "port") {
        return Err(crate::invalid("side", "use starboard or port"));
    }
    let fr = hull.frame;
    let ext = |k: usize| whole.iter().map(|b| fr.extent(b.lo, b.hi, k))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let ((x0, x1), (z0, z1)) = (ext(0), ext(2));
    // Starboard is forward x up. The view direction is from the viewer into the model.
    let stbd = crate::frame::cross(fr.fwd, fr.up);
    let (dir, sign) = if side == "starboard" { (crate::frame::scale(stbd, -1.0), 1.0) } else { (stbd, -1.0) };
    let (u0, u1) = if sign > 0.0 { (x0, x1) } else { (-x1, -x0) };
    // Room for the DWL label on the left (36 mm) and the waterline labels on the right (40 mm).
    let room = [r.w - 76.0, r.h - 30.0];
    let n = draw::preset_scale([u1 - u0, z1 - z0], room);
    let centre = [r.x + 36.0 + room[0] / 2.0, r.y + 12.0 + room[1] / 2.0];
    let v = call("drawing.view.base", json!({"sheet": sheet, "view": {"direction": dir, "up": fr.up},
                                             "scale": format!("1:{n}"), "position_mm": centre}))?;
    let k = num(&v["scale"]["factor"]);
    let b0 = [num(&v["boundary_mm"]["min"][0]), num(&v["boundary_mm"]["min"][1])];
    let paper = |u: f64, z: f64| [b0[0] + (u - u0) * k, b0[1] + (z - z0) * k];
    art.text([r.x, r.y + r.h - CAP], &format!("Side view from {side}, scale {}", v["scale"]["text"].as_str().unwrap_or("")), CAP, "left");

    // The curve of displacement (t) against draft (mm), from 0 at the keel.
    let mut curve = vec![(z0, 0.0)];
    curve.extend(rows.iter().map(|q| (f(&q["draft"]) * 1e3, f(&q["displacement"]))));
    let at = |d: f64| curve.windows(2).find(|w| w[0].1 <= d && d <= w[1].1)
        .map(|w| if w[1].1 > w[0].1 { w[0].0 + (w[1].0 - w[0].0) * (d - w[0].1) / (w[1].1 - w[0].1) } else { w[1].0 });
    let step = rows.len().div_ceil(MAX_LINES).max(1);
    let over = 0.04 * (u1 - u0);
    let end_x = paper(u1 + over, 0.0)[0];
    let label_x = end_x + 8.0;
    let lines: Vec<&Value> = rows.iter().step_by(step).collect();
    // The labels in a column, spread so that they do not cover each other, with a leader to
    // the end of each line.
    let want: Vec<f64> = lines.iter().map(|q| paper(0.0, f(&q["draft"]) * 1e3)[1]).collect();
    let ys = draw::spread(&want, CAP_SMALL * 1.6);
    for ((q, y), w) in lines.iter().zip(&ys).zip(&want) {
        let t = f(&q["draft"]) * 1e3;
        art.line(&[paper(u0 - over, t), paper(u1 + over, t)], "thin");
        art.line(&[[end_x, *w], [label_x - 1.0, *y]], "thin");
        art.text([label_x, *y], &format!("{}  T {}", u.with_sig(f(&q["displacement"]), Q::Mass, 0), u.with(t * 1e-3, Q::Len, 3)), CAP_SMALL, "left");
    }
    let dwl_t = p["dwl_t"].as_f64().unwrap_or(0.0);
    let mut note = String::new();
    if dwl_t > 0.0 {
        match at(dwl_t) {
            Some(t) => {
                art.line(&[paper(u0 - 2.0 * over, t), paper(u1 + over, t)], "visible");
                art.text([paper(u0 - 2.0 * over, 0.0)[0] - 1.0, paper(0.0, t)[1]], &format!("DWL {}\nT {}", u.with_sig(dwl_t, Q::Mass, 0), u.with(t * 1e-3, Q::Len, 3)), CAP_SMALL, "right");
                note = format!(" DWL for {} at T {}, freeboard to the top of the hull {}.", u.with_sig(dwl_t, Q::Mass, 2),
                               u.with(t * 1e-3, Q::Len, 3), u.with_sig((z1 - t) * 1e-3, Q::Len, 3));
                if let Some(i) = crate::hydro::awp_peak(rows) {
                    let tp = f(&rows[i]["draft"]);
                    if t * 1e-3 > tp {
                        note.push_str(&format!(" The DWL is above the widest waterplane (T {}).", u.with(tp, Q::Len, 3)));
                    }
                }
            }
            None => note = format!(" No DWL: {} is not in the range of the table (0 to {}).", u.with_sig(dwl_t, Q::Mass, 2), u.with_sig(curve.last().unwrap().1, Q::Mass, 1)),
        }
    }
    Ok(note)
}

/// `stab-gz`: the GZ curve, the GZ table and the criteria table.
pub fn stab(p: &Value, out: &Value, hull: &str) -> Result<Option<Value>, PluginError> {
    let picks = [on(p, "draw_gz"), on(p, "draw_gz_table"), on(p, "draw_criteria") && out["assessment"].is_object()];
    let n = picks.iter().filter(|b| **b).count();
    if n == 0 {
        return Ok(None);
    }
    let (fl, c, a) = (&out["equilibrium"], &out["curve"], &out["assessment"]);
    let pts = arr(&c["points"]);
    let u = units::load()?;
    let kl = u.k(Q::Len);
    let mut art = Art::default();
    let mut slots = draw::panels(n).into_iter();
    if picks[0] {
        let r = slots.next().unwrap();
        let gz: Vec<[f64; 2]> = pts.iter().map(|q| [f(&q["heel"]), f(&q["gz"]) * kl]).collect();
        let heel_end = gz.last().map(|q| q[0]).unwrap_or(0.0);
        let gm = f(&fl["gmt"]) * kl;
        let mut series = vec![Series { label: String::new(), points: gz.clone(), kind: "visible", label_at: None }];
        // GM: the slope at 0°, drawn to 57.3° (1 rad).
        let gm_ok = gm.is_finite() && gm > 0.0;
        let ymax = gz.iter().map(|q| q[1]).fold(0.0, f64::max);
        let ymin = gz.iter().map(|q| q[1]).fold(0.0, f64::min);
        let rad_deg = 180.0 / std::f64::consts::PI;
        let gm_top = if gm_ok { gm * rad_deg.min(heel_end).to_radians() } else { 0.0 };
        let ytop = ymax.max(gm_top.min(ymax * 1.6));
        // The line stops at 1 rad, at the end of the curve, or at the top of the chart.
        let gm_end = if gm_ok { rad_deg.min(heel_end).min((ytop / gm).to_degrees()) } else { 0.0 };
        if gm_ok {
            series.push(Series { label: String::new(), points: vec![[0.0, 0.0], [gm_end, gm * gm_end.to_radians()]], kind: "hidden", label_at: None });
        }
        let map = chart(&mut art, r, "GZ curve (free trim)", "Heel (°)", &u.head("GZ", Q::Len), &series, Some((0.0, heel_end)), Some((ymin, ytop)));
        // The frame of the chart (as draw::chart): the labels stay inside it.
        let (frame_r, frame_t) = (r.x + r.w - 4.0, r.y + r.h - 8.0);
        // No "-0.000" for a GM of about 0.
        let gm_text = format!("GM {:.3} {}", if gm.abs() < 5e-4 { 0.0 } else { gm }, u.length);
        let o = map(0.0, 0.0);
        let q = map(gm_end, gm * gm_end.to_radians());
        if gm_ok && (q[0] - o[0]).hypot(q[1] - o[1]) >= 8.0 {
            // Above and to the left of the end of the line (the line and the curve are under
            // it), or to the right when the line stops at the top of the chart.
            if q[1] + 1.0 + CAP_SMALL > frame_t {
                art.text([q[0] + 1.5, q[1] - 1.0 - CAP_SMALL], &gm_text, CAP_SMALL, "left");
            } else {
                art.text([q[0] - 1.0, q[1] + 1.0], &gm_text, CAP_SMALL, "right");
            }
        } else if gm.is_finite() {
            // No room for the line (GM is about 0 or less): the value goes at the top left,
            // clear of the tick labels.
            art.text([o[0] + 2.0, frame_t - 2.0 - CAP_SMALL], &gm_text, CAP_SMALL, "left");
        }
        if let Some(phi) = c["flooding_angle"].as_f64() {
            let (b, t) = (map(phi, ymin), map(phi, ytop));
            art.line(&[b, t], "centre");
            art.text([t[0] + 1.0, t[1] - 3.0], &format!("φf {phi:.1}°"), CAP_SMALL, "left");
        }
        // The largest GZ, from the criteria when there are some.
        // No mark when the angle is not defined (no positive GZ).
        if let Some(k) = arr(&a["checks"]).iter().find(|k| k["id"] == "2.2.3" && k["value"].as_f64().is_some_and(f64::is_finite)) {
            let at = f(&k["value"]);
            let top = pts.iter().map(|q| f(&q["gz"]) * kl).fold(f64::NEG_INFINITY, f64::max);
            let m = map(at, top);
            art.line(&[[m[0], m[1] - 2.0], [m[0], m[1] + 2.0]], "visible");
            let text = if k["flag"] == "edge" { format!("max at {at:.1}° (last heel)") } else { format!("max at {at:.1}°") };
            let w = draw::text_width(text.chars().count(), CAP_SMALL);
            // Centred over the mark, else against it on the side away from the right of the frame;
            // under the mark when there is no room above it.
            let (x, anchor) = if m[0] + w / 2.0 > frame_r - 1.0 { (m[0] - 1.0, "right") } else { (m[0], "centre") };
            let y = if m[1] + 3.0 + CAP_SMALL > frame_t { m[1] - 3.0 - CAP_SMALL } else { m[1] + 3.0 };
            art.text([x, y], &text, CAP_SMALL, anchor);
        }
    }
    if picks[1] {
        let r = slots.next().unwrap();
        let c = |h: &str, k: &str| (u.head(h, Q::Len), u.col(&pts, k, Q::Len, 3));
        table(&mut art, r, "GZ curve", &[
            ("Heel (°)".to_string(), col(&pts, "heel", 1)), c("GZ", "gz"), c("Draft", "draft"), c("Trim", "trim"),
            c("LCB", "lcb"), c("TCB", "tcb"), c("VCB", "vcb"),
        ]);
    }
    if picks[2] {
        let r = slots.next().unwrap();
        let checks = arr(&a["checks"]);
        let txt = |k: &str| checks.iter().map(|x| x[k].as_str().unwrap_or_default().to_string()).collect::<Vec<_>>();
        let res: Vec<String> = checks.iter().map(crate::note::result).collect();
        let verdict = if a["passed"].as_bool() == Some(true) { "PASS" } else { "FAIL" };
        table(&mut art, r, &format!("{}: {verdict}", a["set_name"].as_str().unwrap_or_default()), &[
            ("Item".into(), txt("id")), ("Criterion".into(), txt("text")), ("Value".into(), col(&checks, "value", 3)),
            ("Limit".into(), col(&checks, "limit", 3)), ("Unit".into(), txt("unit")), ("Result".into(), res),
        ]);
        art.text([r.x, r.y + 2.0], a["note"].as_str().unwrap_or_default(), CAP_SMALL, "left");
    }
    // The first three warnings, in short, under the two lines of the title (the design note has
    // them in full).
    for (i, w) in arr(&out["warnings"]).iter().filter_map(|w| w.as_str()).take(3).enumerate() {
        let first = w.split(". ").next().unwrap_or(w).trim_end_matches('.');
        art.text([18.0, 274.0 - 3.2 * i as f64], &format!("Warning: {first}."), CAP_SMALL, "left");
    }
    let l = |v: &Value| u.with(f(v), Q::Len, 3);
    let mut title = format!("Stability: {hull}. Δ {}, KG {} (with free surface), LCG {}, TCG {}.",
                            u.with(f(&c["displacement"]), Q::Mass, 2), l(&c["kg"]), l(&c["lcg"]), l(&c["tcg"]));
    title.push_str(&format!("\nEquilibrium: T {}, T AP {}, T FP {}, heel {:.2}°, GMt {} {}.",
                            l(&fl["draft"]), l(&fl["draft_ap"]), l(&fl["draft_fp"]), f(&fl["heel"]), u.cell(&fl["gmt"], Q::Len, 3), u.length));
    draw::publish(STAB, &title, art).map(Some)
}

/// `kn-table`: the KN cross curves and the table.
pub fn kn(p: &Value, out: &Value, hull: &str) -> Result<Option<Value>, PluginError> {
    let (curves, tab) = (on(p, "draw_kn"), on(p, "draw_table"));
    if !curves && !tab {
        return Ok(None);
    }
    let disps: Vec<f64> = arr(&out["displacements"]).iter().map(f).collect();
    let heels: Vec<f64> = arr(&out["heels"]).iter().map(f).collect();
    let u = units::load()?;
    let (km, kl) = (u.k(Q::Mass), u.k(Q::Len));
    let kn: Vec<Vec<f64>> = arr(&out["kn"]).iter().map(|r| arr(r).iter().map(|v| f(v) * kl).collect()).collect();
    let disps: Vec<f64> = disps.iter().map(|d| d * km).collect();
    let mut art = Art::default();
    let mut slots = draw::panels(curves as usize + tab as usize).into_iter();
    // At most 10 heels in the chart labels and the table, so that the texts fit.
    let step = heels.len().div_ceil(10).max(1);
    let shown: Vec<usize> = (0..heels.len()).step_by(step).collect();
    if curves {
        let r = slots.next().unwrap();
        let series: Vec<Series> = if disps.len() >= 2 {
            // Cross curves: KN against displacement, one curve for each heel.
            (0..heels.len()).filter(|j| heels[*j] > 0.0).map(|j| Series {
                label: if shown.contains(&j) { format!("{:.0}°", heels[j]) } else { String::new() },
                points: disps.iter().zip(&kn).map(|(d, row)| [*d, row[j]]).collect(),
                kind: "visible",
                label_at: None,
            }).collect()
        } else {
            vec![Series { label: String::new(), points: heels.iter().zip(&kn[0]).map(|(h, v)| [*h, *v]).collect(), kind: "visible", label_at: None }]
        };
        let x_title = if disps.len() >= 2 { u.head("Displacement", Q::Mass) } else { "Heel (°)".to_string() };
        let _ = chart(&mut art, Rect { w: r.w - 8.0, ..r }, "KN cross curves", &x_title, &u.head("KN", Q::Len), &series, None, None);
    }
    if tab {
        let r = slots.next().unwrap();
        let dp = u.dp(Q::Mass, 1);
        let mut cols = vec![(u.head("Δ", Q::Mass), disps.iter().map(|d| format!("{d:.dp$}")).collect::<Vec<_>>())];
        for &j in &shown {
            cols.push((format!("{:.0}°", heels[j]), kn.iter().map(|row| draw::cell(&serde_json::json!(row[j]), 3)).collect()));
        }
        let used = table(&mut art, r, &u.head("KN", Q::Len), &cols);
        if step > 1 {
            art.text([r.x, (r.y + r.h - used - 4.0).max(r.y + 2.0)], &format!("One heel in {step} is shown; the reply has all heels."), CAP_SMALL, "left");
        }
    }
    let lcg: Vec<String> = arr(&out["lcg"]).iter().map(|v| u.val(f(v), Q::Len, 3)).collect();
    let title = format!("KN cross curves: {hull}. Free trim; G on the baseline at the upright LCB ({} {}). GZ = KN − KG sin φ.",
                        lcg.join(", "), u.length);
    draw::publish(KN, &title, art).map(Some)
}

/// The drawing name of the loading report.
pub const LOADING: &str = "Shipshape loading";

/// `loading-report`: a table of the conditions and, for the first one, a table of its weights.
pub fn loading(p: &Value, out: &Value, hull: &str) -> Result<Option<Value>, PluginError> {
    if !on(p, "draw_table") {
        return Ok(None);
    }
    let conds = arr(&out["conditions"]);
    let u = units::load()?;
    let mut art = Art::default();
    let txt = |rows: &[Value], k: &str| rows.iter().map(|r| r[k].as_str().unwrap_or_default().to_string()).collect::<Vec<_>>();
    let c = |rows: &[Value], h: &str, k: &str, q: Q, dp: usize| (u.head(h, q), u.col(rows, k, q, dp));
    // The table of the conditions is at the top, and the table of the weights is under it.
    let top = Rect { x: 18.0, y: 145.0, w: 390.0, h: 120.0 };
    let used = table(&mut art, top, "Loading conditions", &[
        ("Condition".into(), txt(&conds, "name")), c(&conds, "Δ", "displacement", Q::Mass, 2), c(&conds, "LCG", "lcg", Q::Len, 3),
        c(&conds, "TCG", "tcg", Q::Len, 3), c(&conds, "KG", "kg", Q::Len, 3), c(&conds, "FSM", "fsm", Q::Moment, 2),
        c(&conds, "KG fluid", "kg_fluid", Q::Len, 3),
    ]);
    if let Some(first) = conds.first() {
        let lines = arr(&first["lines"]);
        let pct: Vec<String> = lines.iter().map(|l| l["percent"].as_f64().map(|v| format!("{v:.0}")).unwrap_or_default()).collect();
        let y = top.y + top.h - used - 6.0;
        table(&mut art, Rect { x: 18.0, y: 80.0, w: 390.0, h: (y - 80.0).max(40.0) }, &format!("Weights: {}", first["name"].as_str().unwrap_or_default()), &[
            ("Item or tank".into(), txt(&lines, "name")), ("Group".into(), txt(&lines, "group")), ("Fill (%)".into(), pct),
            c(&lines, "Mass", "mass", Q::Mass, 2), c(&lines, "LCG", "lcg", Q::Len, 3), c(&lines, "TCG", "tcg", Q::Len, 3),
            c(&lines, "VCG", "vcg", Q::Len, 3), c(&lines, "FSM", "fsm", Q::Moment, 2),
        ]);
    }
    let title = format!("Loading conditions: {hull}. Masses in {}, centres in {} in the ship frame. KG fluid = KG + FSM / Δ.", u.mass, u.length);
    draw::publish(LOADING, &title, art).map(Some)
}

/// The callouts of the marked speeds (cruise, top) for the value `key` of `out["marked"]`,
/// times `scale` (the scale of the chart's values, for example 1000 for N in place of kN).
fn marks(out: &Value, key: &str, unit: &str, dp: usize, scale: f64) -> Vec<(String, f64, f64)> {
    arr(&out["marked"]).iter().filter(|m| m[key].is_number()).map(|m| {
        let (v, y) = (f(&m["speed"]), f(&m[key]) * scale);
        (format!("{} {} kn: {y:.dp$} {unit}", m["name"].as_str().unwrap_or(""), draw::cell(&json!(v), if v.fract().abs() < 1e-9 { 0 } else { 1 })), v, y)
    }).collect()
}

/// `resistance`: the speed-power chart (RT and PE against speed) and the table.
pub fn resistance(p: &Value, out: &Value, hull: &str) -> Result<Option<Value>, PluginError> {
    let (curves, tab) = (on(p, "draw_chart"), on(p, "draw_table"));
    if !curves && !tab {
        return Ok(None);
    }
    let rows = arr(&out["rows"]);
    let (k, fu, pu) = crate::resistance::units_for(units::load()?, rows.iter().map(|r| f(&r["rt"])).fold(0.0, f64::max));
    let rows = crate::resistance::scaled(&rows, &crate::resistance::FORCE_KEYS, k);
    let mut art = Art::default();
    let charts = curves && rows.len() >= 2;
    let mut slots = draw::panels(2 * charts as usize + tab as usize).into_iter();
    let pts = |k: &str| rows.iter().map(|r| [f(&r["speed"]), f(&r[k])]).collect::<Vec<_>>();
    // A chart needs two speeds or more.
    if charts {
        let r = slots.next().unwrap();
        let rt = vec![Series { label: "RT".into(), points: pts("rt"), kind: "visible", label_at: None },
                      Series { label: "RF (1+k1)".into(), points: rows.iter().map(|r| [f(&r["speed"]), f(&r["rf"]) * f(&r["k1"])]).collect(),
                               kind: "thin", label_at: None },
                      Series { label: "RW".into(), points: pts("rw"), kind: "hidden", label_at: None }];
        let map = chart(&mut art, Rect { w: r.w - 8.0, ..r }, "Resistance", "Speed (kn)", &format!("R ({fu})"), &rt, None, None);
        draw::callouts(&mut art, &map, &marks(out, "rt", fu, 2, k));
        let r = slots.next().unwrap();
        let pe = vec![Series { label: "PE".into(), points: pts("pe"), kind: "visible", label_at: None }];
        let map = chart(&mut art, Rect { w: r.w - 8.0, ..r }, "Effective power", "Speed (kn)", &format!("PE ({pu})"), &pe, None, None);
        draw::callouts(&mut art, &map, &marks(out, "pe", pu, 1, k));
    }
    if tab {
        let r = slots.next().unwrap();
        let c = |h: &str, k: &str, dp: usize| (h.to_string(), col(&rows, k, dp));
        table(&mut art, r, "Resistance", &[
            c("V (kn)", "speed", 2), c("Fn", "fn", 3), c(&format!("RF ({fu})"), "rf", 2), c(&format!("RW ({fu})"), "rw", 2),
            c(&format!("RTR ({fu})"), "rtr", 2), c(&format!("RA ({fu})"), "ra", 2), c(&format!("RT ({fu})"), "rt", 2),
            c(&format!("PE ({pu})"), "pe", 1),
        ]);
    }
    let (u, du) = (&out["used"], units::load()?);
    let mut title = format!("Resistance: {hull}. {}. L {}, T {}, ∇ {}, S {}, iE {:.1}°, AT {}.",
                            out["method"].as_str().unwrap_or("Holtrop-Mennen (1982), ITTC-1957"), du.with(f(&u["L"]), Q::Len, 2),
                            du.with(f(&u["T"]), Q::Len, 3), du.with_sig(f(&u["volume"]), Q::Volume, 0),
                            du.with_sig(u["S"].as_f64().unwrap_or(f(&u["s_formula"])), Q::Area, 0), u["ie"].as_f64().unwrap_or(f(&u["ie_formula"])),
                            du.with_sig(f(&u["at"]), Q::Area, 0));
    if let Some(c) = out["condition"]["condition"].as_str() {
        title.push_str(&format!(" Condition {c}."));
    }
    draw::publish(RESISTANCE, &title, art).map(Some)
}

/// `propulsion`: the power chart (PE, PD and PB against speed), the range chart when there is
/// fuel, and the table.
pub fn propulsion(p: &Value, out: &Value, hull: &str) -> Result<Option<Value>, PluginError> {
    let (curves, tab) = (on(p, "draw_chart"), on(p, "draw_table"));
    if !curves && !tab {
        return Ok(None);
    }
    let res = &out["result"];
    let battery = !out["energy"].is_null();
    // Thrusters from a data sheet (EL2): the points are in `points`, one row per speed.
    let thr = out["drive"].as_str() == Some("thruster");
    // With a battery (EL1): the battery columns of each speed with the propulsion columns.
    let mut pts = arr(if thr { &out["points"] } else { &res["points"] });
    for q in pts.iter_mut().filter(|q| q["thrust"].is_number()) {
        q["thrust_n"] = json!(f(&q["thrust"]) * 1e3);
    }
    if battery {
        let e = arr(&out["energy"]["points"]);
        for q in pts.iter_mut() {
            if let Some(b) = e.iter().find(|b| f(&b["speed"]) == f(&q["speed"])) {
                for key in ["p_draw_kw", "current_a", "c_rate", "energy_per_nm"] {
                    q[key] = b[key].clone();
                }
            }
        }
    }
    // The power unit of Drawing units; "auto": W for a small craft (PB below 1 kW at all speeds).
    let (k, _, pu) = units::load()?.force_power(pts.iter().map(|q| f(&q["pb_kw"])).fold(0.0, f64::max) < 1.0);
    let eu = if pu == "W" { "Wh" } else { "kWh" };
    let pts = crate::resistance::scaled(&pts, &["pe", "pd_kw", "ps_kw", "pb_kw", "p_draw_kw", "energy_per_nm"], k);
    let fuel = !out["fuel"].is_null();
    let ranged = fuel || battery;
    let charts = curves && pts.len() >= 2;
    let n = if charts { 1 + ranged as usize } else { 0 } + tab as usize;
    let mut art = Art::default();
    let mut slots = draw::panels(n).into_iter();
    let xy = |k: &str| pts.iter().filter(|q| q[k].is_number()).map(|q| [f(&q["speed"]), f(&q[k])]).collect::<Vec<_>>();
    if charts {
        let r = slots.next().unwrap();
        let mut s = if thr {
            vec![Series { label: "P thrusters".into(), points: xy("pb_kw"), kind: "visible", label_at: None },
                 Series { label: "PE".into(), points: xy("pe"), kind: "hidden", label_at: None }]
        } else {
            vec![Series { label: "PB".into(), points: xy("pb_kw"), kind: "visible", label_at: None },
                 Series { label: "PD".into(), points: xy("pd_kw"), kind: "thin", label_at: None },
                 Series { label: "PE".into(), points: xy("pe"), kind: "hidden", label_at: None }]
        };
        if battery {
            s.insert(0, Series { label: "P batt".into(), points: xy("p_draw_kw"), kind: "visible", label_at: None });
        }
        let map = chart(&mut art, Rect { w: r.w - 8.0, ..r }, "Power", "Speed (kn)", &format!("P ({pu})"), &s, None, None);
        let mut m = marks(out, "pb_kw", &format!("{pu} PB"), 1, k);
        m.extend(marks(out, "pe", &format!("{pu} PE"), 1, k));
        draw::callouts(&mut art, &map, &m);
        if ranged {
            let r = slots.next().unwrap();
            let s = vec![Series { label: "Range".into(), points: xy("range_nm"), kind: "visible", label_at: None }];
            let map = chart(&mut art, Rect { w: r.w - 8.0, ..r }, "Range", "Speed (kn)", "Range (nm)", &s, None, None);
            let mut m = marks(out, "range_nm", "nm", 0, 1.0);
            m.extend(best_range_mark(out));
            draw::callouts(&mut art, &map, &m);
        }
    }
    if tab {
        let r = slots.next().unwrap();
        let c = |h: &str, k: &str, dp: usize| (h.to_string(), col(&pts, k, dp));
        // With a battery, the hull factors and PD give way to the battery columns: a drawing has at
        // most 64 texts (draw::finish).
        let mut cols = if thr {
            // Thrust and power of one thruster, then the power of all.
            vec![c("V (kn)", "speed", 2), c("T each (N)", "thrust_n", 1), c("P each (W)", "power_w", 0),
                 c("rpm", "rpm", 0), c("Load (%)", "load_pct", 0), c(&format!("P all ({pu})"), "pb_kw", 1)]
        } else if battery {
            vec![c("V (kn)", "speed", 2), c("η0", "eta0", 3), c("ηD", "etad", 3), c("rpm", "rpm", 1),
                 c(&format!("PB ({pu})"), "pb_kw", 1)]
        } else {
            vec![c("V (kn)", "speed", 2), c("w", "w", 3), c("t", "t", 3), c("J", "J", 3), c("η0", "eta0", 3),
                 c("ηD", "etad", 3), c("rpm", "rpm", 1), c(&format!("PD ({pu})"), "pd_kw", 1),
                 c(&format!("PB ({pu})"), "pb_kw", 1)]
        };
        if fuel {
            cols.push(c("Fuel (kg/h)", "fuel_kg_h", 1));
            cols.push(c("Range (nm)", "range_nm", 0));
        }
        if battery {
            cols.push(c(&format!("P batt ({pu})"), "p_draw_kw", 1));
            cols.push(c("I (A)", "current_a", 1));
            cols.push(c("Range (nm)", "range_nm", 1));
            cols.push(c(&format!("{eu}/nm"), "energy_per_nm", 2));
        }
        table(&mut art, r, "Propulsion", &cols);
    }
    let screws = if f(&res["count"]) > 1.5 { "twin screw" } else { "single screw" };
    let du = units::load()?;
    let mut title = if thr {
        let th = &out["thruster"];
        format!("Propulsion: {hull}. Thrusters from a data sheet: {} x, zero thrust at {} kn.", th["count"], th["v_max"])
    } else { format!("Propulsion: {hull}. {}, B-series, {screws}: D {}, Z {}, P/D {:.3}, AE/A0 {:.3}.",
                     if out["resistance_method"] == "savitsky" { "Savitsky (1964), w = t = 0" } else { "Holtrop-Mennen (1982)" },
                            du.with_sig(f(&res["D"]), Q::Len, 0), f(&res["Z"]), f(&res["pd"]), f(&res["ear"])) };
    if let Some(c) = out["condition"]["condition"].as_str() {
        title.push_str(&format!(" Condition {c}."));
    }
    if fuel {
        title.push_str(&format!(" Fuel {}.", du.with_sig(f(&out["fuel"]["mass"]), Q::Mass, 2)));
    }
    if battery {
        let b = &out["battery"];
        title.push_str(&format!(" Battery {} {:.1} {eu} ({:.1} {eu} usable), {} V.", b["chemistry"].as_str().unwrap_or("").to_uppercase(),
                                f(&b["energy"]) * k, f(&b["usable_energy"]) * k, f(&b["voltage"])));
    }
    draw::publish(PROPULSION, &title, art).map(Some)
}

/// The best-range point of a battery run, for the range chart.
fn best_range_mark(out: &Value) -> Vec<(String, f64, f64)> {
    let b = &out["best_range"];
    if !b.is_object() {
        return Vec::new();
    }
    vec![(format!("best range {:.1} nm at {:.2} kn", f(&b["range_nm"]), f(&b["speed_kn"])), f(&b["speed_kn"]), f(&b["range_nm"]))]
}

/// `cfd-import`: RT of the CFD runs (and Holtrop at the same speeds) against speed, and the table.
pub fn cfd(p: &Value, out: &Value, hull: &str) -> Result<Option<Value>, PluginError> {
    let (curves, tab) = (on(p, "draw_chart"), on(p, "draw_table"));
    let runs = arr(&out["runs"]);
    if (!curves && !tab) || runs.is_empty() {
        return Ok(None);
    }
    let (k, fu, pu) = crate::resistance::units_for(units::load()?, runs.iter().map(|r| f(&r["RT"])).fold(0.0, f64::max));
    let runs = crate::resistance::scaled(&runs, &["RT", "RP", "RV", "PE"], k);
    let mut base: Vec<&Value> = runs.iter().filter(|r| r["mesh"] == "mesh").collect();
    base.sort_by(|a, b| f(&a["speed_kn"]).total_cmp(&f(&b["speed_kn"])));
    let hol = crate::resistance::scaled(&arr(&out["holtrop"]), &["rt"], k);
    let charts = curves && base.len() >= 2;
    let mut art = Art::default();
    let mut slots = draw::panels(charts as usize + tab as usize).into_iter();
    if charts {
        let r = slots.next().unwrap();
        let mut s = vec![Series { label: "CFD".into(), points: base.iter().map(|r| [f(&r["speed_kn"]), f(&r["RT"])]).collect(),
                                  kind: "visible", label_at: None }];
        if hol.len() >= 2 {
            s.push(Series { label: "Holtrop".into(), points: hol.iter().map(|r| [f(&r["speed"]), f(&r["rt"])]).collect(),
                            kind: "hidden", label_at: None });
        }
        let _ = chart(&mut art, Rect { w: r.w - 8.0, ..r }, "Resistance", "Speed (kn)", &format!("RT ({fu})"), &s, None, None);
    }
    if tab {
        let r = slots.next().unwrap();
        let c = |h: &str, k: &str, dp: usize| (h.to_string(), col(&runs, k, dp));
        let mut cols = vec![c("V (kn)", "speed_kn", 2), c("Fn", "Fn", 3), c(&format!("RT ({fu})"), "RT", 3), c(&format!("RP ({fu})"), "RP", 3),
                            c(&format!("RV ({fu})"), "RV", 3), c(&format!("PE ({pu})"), "PE", 1), c("Spread %", "spread", 1)];
        cols.push(("CT x1000".into(), runs.iter().map(|r| format!("{:.3}", f(&r["CT"]) * 1e3)).collect()));
        cols.push(("Mesh".into(), runs.iter().map(|r| r["mesh"].as_str().unwrap_or("-").to_string()).collect()));
        table(&mut art, r, "CFD runs", &cols);
    }
    let st = &out["setup"];
    let du = units::load()?;
    let title = format!("CFD resistance: {hull}. OpenFOAM incompressibleVoF, hull fixed. L {}, T {}, S {}.",
                        du.with(f(&st["L"]), Q::Len, 2), du.with(f(&st["T"]), Q::Len, 3), du.with_sig(f(&st["S"]), Q::Area, 1));
    draw::publish(CFD, &title, art).map(Some)
}

/// `planing`: RT and trim against speed, and the table.
pub fn planing(p: &Value, out: &Value, hull: &str) -> Result<Option<Value>, PluginError> {
    let (curves, tab) = (on(p, "draw_chart"), on(p, "draw_table"));
    let rows: Vec<Value> = arr(&out["rows"]).into_iter().filter(|r| r["tau"].is_number()).collect();
    if (!curves && !tab) || rows.is_empty() {
        return Ok(None);
    }
    let du = units::load()?;
    let (k, fu, pu) = crate::resistance::units_for(du, rows.iter().map(|r| f(&r["rt"])).fold(0.0, f64::max));
    let rows = crate::resistance::scaled(&rows, &["rt", "rt_bf", "df", "pe"], k);
    let charts = curves && rows.len() >= 2;
    let mut art = Art::default();
    let mut slots = draw::panels(2 * charts as usize + tab as usize).into_iter();
    let pts = |k: &str| rows.iter().map(|r| [f(&r["speed"]), f(&r[k])]).collect::<Vec<_>>();
    if charts {
        let r = slots.next().unwrap();
        let some = |k: &str| rows.iter().filter(|r| r[k].is_number()).map(|r| [f(&r["speed"]), f(&r[k])]).collect::<Vec<_>>();
        let mut s = vec![Series { label: "RT".into(), points: pts("rt"), kind: "visible", label_at: None },
                         Series { label: "Df".into(), points: pts("df"), kind: "thin", label_at: None }];
        if some("rt_bf").len() >= 2 {
            s.push(Series { label: "RT Blount-Fox".into(), points: some("rt_bf"), kind: "hidden", label_at: None });
        }
        let map = chart(&mut art, Rect { w: r.w - 8.0, ..r }, "Resistance", "Speed (kn)", &format!("R ({fu})"), &s, None, None);
        let mut m = marks(out, "rt", fu, 2, k);
        for q in m.iter_mut() {
            if let Some(pe) = arr(&out["marked"]).iter().find(|x| f(&x["speed"]) == q.1).and_then(|x| x["pe"].as_f64()) {
                q.0.push_str(&format!(", {:.1} {pu}", pe * k));
            }
        }
        draw::callouts(&mut art, &map, &m);
        let r = slots.next().unwrap();
        let mut s = vec![Series { label: "Trim".into(), points: pts("tau"), kind: "visible", label_at: None }];
        if some("tau_crit").len() >= 2 {
            s.push(Series { label: "Porpoising limit".into(), points: some("tau_crit"), kind: "hidden", label_at: None });
        }
        let _ = chart(&mut art, Rect { w: r.w - 8.0, ..r }, "Running trim", "Speed (kn)", "Trim (deg)", &s, None, None);
    }
    if tab {
        let r = slots.next().unwrap();
        let c = |h: &str, k: &str, dp: usize| (h.to_string(), col(&rows, k, dp));
        table(&mut art, r, "Planing", &[
            c("V (kn)", "speed", 1), c("CV", "cv", 2), c("Fn vol", "fnv", 2), c("Trim (deg)", "tau", 2),
            c("Porp. limit (deg)", "tau_crit", 2), c("Lambda", "lam", 2), (du.head("LK", Q::Len), du.col(&rows, "lk", Q::Len, 2)), c(&format!("Df ({fu})"), "df", 2),
            c(&format!("RT ({fu})"), "rt", 2), c(&format!("RT B-F ({fu})"), "rt_bf", 2), c(&format!("PE ({pu})"), "pe", 1), c("RT/W", "rt_w", 3),
        ]);
    }
    let i = &out["inputs"];
    let title = format!("Planing resistance: {hull}. Savitsky (1964). W {}, b {}, deadrise {:.1} deg, LCG {} from the transom.",
                        du.with_sig(f(&i["displacement"]), Q::Mass, 2), du.with(f(&i["beam"]), Q::Len, 3), f(&i["deadrise"]),
                        du.with(f(&i["lcg"]), Q::Len, 3));
    draw::publish(PLANING, &title, art).map(Some)
}
