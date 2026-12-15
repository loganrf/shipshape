//! `bonjean`: Bonjean curves (HS-04) in the plugin, and the Bonjean sheet.
//!
//! The section areas come from the station sections of the lines plan (`export::lines_data`):
//! each section is a closed outline of the cut face of the hull mesh, in the ship frame. The
//! area below a draft is the area of the outline clipped at that draft. The error is of the
//! order of the chord tolerance of the mesh (default 0.25 mm) times the girth.
//!
//! The sheet shows the profile of the hull with the station lines, and at each station the
//! curve of section area against draft, drawn forward of the station line, as in the classic
//! Bonjean diagram. A second sheet has the table of the areas.

use serde_json::{Value, json};

use crate::draw::{self, Art, CAP, CAP_SMALL, Rect, TITLE_BLOCK};
use crate::export::{self, LinesData};
use crate::hydro::Hull;
use crate::lines::Poly;
use crate::units::{self, Q};
use crate::{PluginError, invalid};

pub const DRAWING: &str = "Shipshape bonjean";
pub const NOTE: &str = "Shipshape: Bonjean curves";

/// The area (mm²) of the closed outlines below the height `t` (mm): each outline is clipped at
/// z = t and its area is taken in the y-z plane. Outlines that are not closed are closed by a
/// straight line.
pub fn area_below(polys: &[Poly], t: f64) -> f64 {
    let mut total = 0.0;
    for poly in polys {
        let mut pts: Vec<[f64; 2]> = poly.iter().map(|q| [q[1], q[2]]).collect();
        if pts.len() > 1 && pts[0] == pts[pts.len() - 1] {
            pts.pop();
        }
        if pts.len() < 3 {
            continue;
        }
        // Sutherland-Hodgman: keep the part with z <= t.
        let mut out: Vec<[f64; 2]> = Vec::with_capacity(pts.len() + 2);
        for i in 0..pts.len() {
            let (a, b) = (pts[i], pts[(i + 1) % pts.len()]);
            let (ina, inb) = (a[1] <= t, b[1] <= t);
            if ina {
                out.push(a);
            }
            if ina != inb {
                let s = (t - a[1]) / (b[1] - a[1]);
                out.push([a[0] + s * (b[0] - a[0]), t]);
            }
        }
        let n = out.len();
        if n < 3 {
            continue;
        }
        let twice: f64 = (0..n).map(|i| { let (a, b) = (out[i], out[(i + 1) % n]); a[0] * b[1] - b[0] * a[1] }).sum();
        total += twice.abs() / 2.0;
    }
    total
}

/// The drafts (mm): `count` equal steps from the lowest point of the hull to `top_mm` (blank:
/// the highest point), and the DWL if there is one.
fn drafts(p: &Value, d: &LinesData) -> Result<Vec<f64>, PluginError> {
    let n = p["count"].as_u64().unwrap_or(10) as usize;
    if !(1..=30).contains(&n) {
        return Err(invalid("count", "give 1 to 30 drafts"));
    }
    let top = p["top_mm"].as_f64().filter(|t| *t > 0.0).unwrap_or(d.hi[2]);
    let low = d.lo[2].max(0.0);
    if top <= low {
        return Err(invalid("top_mm", format!("give a top above the lowest point of the hull ({:.0} mm)", low)));
    }
    let mut out: Vec<f64> = (1..=n).map(|j| low + (top - low) * j as f64 / n as f64).collect();
    if let Some(t) = d.dwl {
        out.push(t);
        out.sort_by(f64::total_cmp);
        out.dedup_by(|a, b| (*a - *b).abs() < 1e-6);
    }
    Ok(out)
}

/// `bonjean`: the section area below each draft at each station (m²), the sectional area curve
/// at the DWL, and the drawing.
pub fn run(p: &Value, hull: &Hull) -> Result<Value, PluginError> {
    let chord = p["chord_mm"].as_f64().filter(|c| *c > 0.0).unwrap_or(0.25);
    let d = export::lines_data(p, hull, chord)?;
    let ts = drafts(&crate::extents::lengths(p, &hull.ext)?, &d)?;
    let areas: Vec<Vec<f64>> = d.sections.iter().map(|s| ts.iter().map(|&t| area_below(s, t) * 1e-6).collect()).collect();
    let names: Vec<String> = (0..d.n_st).map(|i| station_name(i, d.n_st)).collect();
    let mut out = json!({
        "stations": d.xs.iter().map(|x| x / 1000.0).collect::<Vec<_>>(),
        "station_names": names,
        "drafts": ts.iter().map(|t| t / 1000.0).collect::<Vec<_>>(),
        "areas": areas,
        "chord_mm": d.chord, "lpp": d.lbp / 1000.0,
    });
    if let Some(t) = d.dwl {
        let j = ts.iter().position(|x| (x - t).abs() < 1e-6).unwrap_or(0);
        out["dwl"] = json!(t / 1000.0);
        out["sac"] = json!(d.xs.iter().zip(&areas).map(|(x, a)| json!({"x": x / 1000.0, "area": a[j]})).collect::<Vec<_>>());
    }
    out["drawing"] = if p["draw"].as_bool().unwrap_or(true) { sheet(p, hull, &d, &ts, &areas)? } else { Value::Null };
    Ok(out)
}

fn station_name(i: usize, n: usize) -> String {
    if i == 0 { "AP".into() } else if i == n - 1 { "FP".into() } else { i.to_string() }
}

/// The note text.
pub fn text(out: &Value) -> String {
    let u = units::load().ok();
    let mut s = format!("{NOTE}\nSection areas ({}) below each draft. Stations from AP.\n",
                        u.map(|u| u.name(Q::Area)).unwrap_or_else(|| "m²".into()));
    let drafts: Vec<f64> = out["drafts"].as_array().into_iter().flatten().filter_map(Value::as_f64).collect();
    let fmt = |v: f64, q: Q, dp: usize| u.map(|u| u.val(v, q, dp)).unwrap_or_else(|| format!("{v:.dp$}"));
    s.push_str(&format!("Station / T: {}\n", drafts.iter().map(|t| fmt(*t, Q::Len, 3)).collect::<Vec<_>>().join("  ")));
    let names = out["station_names"].as_array().cloned().unwrap_or_default();
    for (name, row) in names.iter().zip(out["areas"].as_array().into_iter().flatten()) {
        let vals: Vec<String> = row.as_array().into_iter().flatten().filter_map(Value::as_f64).map(|a| fmt(a, Q::Area, 3)).collect();
        s.push_str(&format!("{}: {}\n", name.as_str().unwrap_or("?"), vals.join("  ")));
    }
    s
}

/// The Bonjean sheet and the table sheet.
fn sheet(p: &Value, hull: &Hull, d: &LinesData, ts: &[f64], areas: &[Vec<f64>]) -> Result<Value, PluginError> {
    let paper_name = p["paper"].as_str().unwrap_or("a2").to_ascii_lowercase();
    let [w, h] = draw::paper_size(&paper_name).ok_or_else(|| invalid("paper", "use a3, a2 or a1"))?;
    let u = units::load()?;
    let amax = areas.iter().flatten().fold(0.0f64, |m, a| m.max(*a));
    // The room for the diagram: under the title line, inside the border, clear of the title
    // block, with room for the labels on the left and below and for the last curve on the right.
    let (left, bottom, right, top) = (34.0, 14.0 + TITLE_BLOCK[1], w - 16.0, h - 30.0);
    let x0 = d.lo[0].min(0.0);
    let x1 = d.hi[0].max(d.lbp);
    let z0 = d.lo[2].min(0.0);
    let z1 = d.hi[2].max(*ts.last().unwrap_or(&0.0));
    let spacing = if d.n_st > 1 { d.lbp / (d.n_st - 1) as f64 } else { d.lbp };
    // The model fits with one station spacing more on the right, for the curve of the last station.
    let n = draw::SCALES.into_iter().find(|n| (x1 - x0 + spacing) / n <= right - left && (z1 - z0) / n <= top - bottom)
        .ok_or_else(|| invalid("paper", "the Bonjean curves do not fit this sheet at 1:5000"))?;
    // The heights have a larger scale (at most 10 times), so that the drafts are clear: the
    // largest scale at which the depth fits 0.8 of the room.
    let nz = draw::SCALES.into_iter().find(|m| *m >= n / 10.0 && (z1 - z0) / m <= 0.8 * (top - bottom)).unwrap_or(n).min(n);
    let ox = left + ((right - left) - (x1 - x0 + spacing) / n).max(0.0) / 2.0;
    let oy = bottom + ((top - bottom) - (z1 - z0) / nz).max(0.0) / 2.0;
    let map = |x: f64, z: f64| [ox + (x - x0) / n, oy + (z - z0) / nz];
    // Area scale: the largest area spans about 0.9 of a station spacing on paper, at a round
    // number of area units for each 10 mm.
    let per10 = if amax > 0.0 { draw::nice_step(u.num(amax, Q::Area) / (0.9 * spacing / n / 10.0)) } else { 1.0 };
    let k = 10.0 / per10; // mm on paper for one area unit of the sheet

    let mut art = Art::default();
    // The profile of the hull (the centreplane outline), the baseline and the DWL.
    for poly in &d.profile {
        let pts: Vec<[f64; 2]> = poly.iter().map(|q| map(q[0], q[2])).collect();
        art.line(&draw::thin(&pts, 0.05), "visible");
    }
    art.line(&[map(x0, 0.0), map(x1 + spacing, 0.0)], "thin");
    art.text([map(x0, 0.0)[0] - 2.0, map(x0, 0.0)[1]], "BL", CAP_SMALL, "right");
    if let Some(t) = d.dwl {
        art.line(&[map(x0, t), map(x1 + spacing, t)], "centre");
        art.text([map(x1 + spacing, t)[0] + 1.0, map(x0, t)[1]], "DWL", CAP_SMALL, "left");
    }
    // The drafts: thin lines and their values on the left.
    let mut labels = draw::Labels::default();
    for &t in ts {
        art.line(&[map(x0, t), map(x1 + spacing, t)], "thin");
        let q = map(x0, t);
        labels.put(&mut art, [q[0] - 2.0, q[1]], [q[0] - 2.0, q[1]], &u.val(t / 1000.0, Q::Len, 2), CAP_SMALL, "right");
    }
    art.text([map(x0, z1)[0] - 2.0, map(x0, z1)[1] + 6.0], &format!("T ({})", u.name(Q::Len)), CAP_SMALL, "right");
    // Each station: its line, its name and its curve.
    for (i, (&x, row)) in d.xs.iter().zip(areas).enumerate() {
        let (keel, sheer) = (d.keel[i].unwrap_or(z0), d.sheer[i].unwrap_or(z1));
        art.line(&[map(x, keel.min(0.0)), map(x, sheer.max(*ts.last().unwrap_or(&sheer)))], "thin");
        art.text([map(x, 0.0)[0], map(x, z0)[1] - 4.0], &station_name(i, d.n_st), CAP_SMALL, "centre");
        let mut pts = vec![map(x, keel)];
        for (&t, &a) in ts.iter().zip(row) {
            if t < keel {
                continue;
            }
            let q = map(x, t);
            pts.push([q[0] + u.num(a, Q::Area) * k, q[1]]);
        }
        if pts.len() > 1 && row.iter().any(|a| *a > 0.0) {
            art.line(&pts, "visible");
        }
    }
    // The area scale bar.
    let bar = [map(x0, z0)[0], oy - 10.0];
    art.line(&[bar, [bar[0] + 10.0, bar[1]]], "visible");
    art.line(&[[bar[0], bar[1] - 1.0], [bar[0], bar[1] + 1.0]], "visible");
    art.line(&[[bar[0] + 10.0, bar[1] - 1.0], [bar[0] + 10.0, bar[1] + 1.0]], "visible");
    art.text([bar[0] + 12.0, bar[1]], &format!("Area scale: 10 mm = {} {}", draw::cell(&json!(per10), 3).trim_end_matches('0').trim_end_matches('.'), u.name(Q::Area)), CAP_SMALL, "left");
    let name = hull.bodies.join(", ");
    art.text([18.0, h - 16.0], &format!(
        "Bonjean curves: {name}. Scale 1:{n}{}. At each station, the curve gives the section area below a draft: its distance forward of the station line is the area. {} stations.",
        if nz < n { format!(", heights 1:{nz}") } else { String::new() }, d.n_st), CAP, "left");
    let (dr, first) = draw::start_on(DRAWING, &paper_name)?;
    let mut symbols = draw::place(DRAWING, &first, art)?;
    let mut sheets = vec![first];

    if p["table"].as_bool().unwrap_or(true) {
        let sheet2 = draw::add_sheet("Areas")?;
        let mut art = Art::default();
        let names: Vec<String> = (0..d.n_st).map(|i| station_name(i, d.n_st)).collect();
        let mut cols = vec![("Station".to_string(), names), (u.head("x", Q::Len), d.xs.iter().map(|x| u.val(x / 1000.0, Q::Len, 3)).collect())];
        let room = ((w - 36.0) / 15.0) as usize;
        for (j, t) in ts.iter().enumerate().take(room.saturating_sub(2)) {
            let head = if Some(*t) == d.dwl { format!("DWL {}", u.val(t / 1000.0, Q::Len, 3)) } else { format!("T {}", u.val(t / 1000.0, Q::Len, 3)) };
            cols.push((head, areas.iter().map(|r| u.val(r[j], Q::Area, 3)).collect()));
        }
        let r = Rect { x: 18.0, y: TITLE_BLOCK[1] + 6.0, w: w - 36.0, h: h - 30.0 - TITLE_BLOCK[1] - 6.0 };
        let cap = draw::table_cap(r, &cols, 5.0);
        draw::table_up_to(&mut art, r, &format!("Section areas ({}) below each draft (T, {})", u.name(Q::Area), u.name(Q::Len)), &cols, cap);
        art.text([18.0, h - 16.0], &format!("Bonjean table: {name}. x is from AP. Area of the whole section (both sides)."), CAP, "left");
        symbols += draw::place(&format!("{DRAWING} table"), &sheet2, art)?;
        sheets.push(sheet2);
    }
    Ok(json!({"drawing": dr, "sheets": sheets, "name": DRAWING, "paper": paper_name, "scale": format!("1:{n}"),
              "height_scale": format!("1:{nz}"), "area_per_10mm": per10, "symbols": symbols}))
}
