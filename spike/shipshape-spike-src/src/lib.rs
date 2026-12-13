//! The phase 1 plugin spike (spec Q-01, Q-02, Q-03).
//!
//! One run cuts a hull body at a series of waterplanes, measures the submerged piece and the
//! waterplane, and then goes back to a checkpoint, so that the design is as it was. This is the
//! same method as `shipshape.hydrostatics.upright`, without the midship cut.
//!
//! Each run first cuts the hull in two at midship, across its length, and then cuts the two
//! halves at each waterplane. On a lofted hull, SolidCraft 0.62's kernel refuses some whole-hull
//! cuts near the keel; the halves take them (see `halves`). The plugin cannot retry a refused cut,
//! because in 0.62 a failed host command fails the whole run, also when the plugin handles the error.
//! Up is +z. The hull's length is along x or y, the longer side of its bounding box, with the
//! bow at the + end. Lengths are in mm.
//!
//! The result also tells how much of the run's budgets the run used: host calls, guest time
//! (from `craft:host/limits`) and fuel. Native CAD work is not guest time.

wit_bindgen::generate!({ path: "wit", world: "spike", generate_all });

use std::cell::Cell;

use craft::host::limits;
use craft::plugin::commands;
use craft::plugin::types::{FieldFailure, PluginError};
use exports::craft::plugin::entry::Guest;
use serde_json::{Value, json};

/// Distance (mm) in which a face counts as on the cut plane.
const ON_PLANE: f64 = 1e-3;
/// Thickness (mm) of the prism made from a waterplane face. It has no effect on the result.
const SLAB: f64 = 10.0;

thread_local! {
    static CALLS: Cell<u32> = const { Cell::new(0) };
}

struct Plugin;

impl Guest for Plugin {
    fn execute(entry: String, params: String) -> Result<String, PluginError> {
        CALLS.with(|c| c.set(0));
        let start = limits::get();
        let p: Value = serde_json::from_str(&params).map_err(|e| invalid("params", e))?;
        let hull = hull_name(&p)?;
        let finish = p["finish"].as_str().unwrap_or("restore").to_string();
        if !matches!(finish.as_str(), "restore" | "keep" | "fail") {
            return Err(invalid("finish", "use restore, keep or fail"));
        }
        let preview = call("plugin.preview", json!({}))?["preview"].as_bool().unwrap_or(false);
        let whole = measure(&[hull.clone()])?.into_iter().next()
            .ok_or_else(|| invalid("hull", format!("cannot measure {hull}")))?;
        let (z_lo, z_hi) = z_range(&whole);
        let mut result = match entry.as_str() {
            "waterplane" | "waterplane-job" => {
                let drafts = drafts(&p, z_lo, z_hi)?;
                waterplanes(&hull, &whole, &drafts, &finish)?
            }
            "splits" => {
                let n = p["count"].as_u64().unwrap_or(60).max(1) as usize;
                let drafts: Vec<f64> = (1..=n).map(|i| z_lo + (z_hi - z_lo) * i as f64 / (n + 1) as f64).collect();
                splits(&hull, &whole, &drafts, &finish)?
            }
            _ => return Err(invalid("entry", format!("no entry `{entry}`"))),
        };
        if finish == "fail" {
            return Err(invalid("finish", format!(
                "the spike stops with an error on purpose, after {} host calls", calls())));
        }
        // Show the results: a note on the design and a line in the plugin log.
        let text = summary(&entry, &result);
        // The log takes at most 1024 bytes, so it gets the first line only.
        let head = text.lines().next().unwrap_or_default();
        craft::plugin::log::log(craft::plugin::log::Level::Info,
                                &format!("{head}: done, {} host calls", calls()));
        // A preview shows the note too; the app drops it with the rest of the preview.
        if p["note"].as_bool().unwrap_or(true) {
            show_note(&whole, &text)?;
        }
        // The results drawing: not in a preview, which the app drops.
        if p["drawing"].as_bool().unwrap_or(false) && !preview {
            result["drawing"] = drawing(&p, &entry, &hull, &whole, &result)?;
        }
        let end = limits::get();
        result["preview"] = json!(preview);
        result["budget"] = json!({
            "host_calls": calls(),
            "guest_ms_used": start.deadline_ms.saturating_sub(end.deadline_ms),
            "guest_ms_left": end.deadline_ms,
            "fuel_used": start.fuel_left.saturating_sub(end.fuel_left),
            "fuel": end.fuel,
            "memory_bytes": end.memory_bytes,
        });
        Ok(result.to_string())
    }
}

// -- the two entries ------------------------------------------------------------------------

/// Q-01 and Q-03: hydrostatics at each draft, then back to the checkpoint. With `keep`, the
/// temporary bodies of the last draft stay in the design (a control for the Q-01 test).
fn waterplanes(hull: &str, whole: &Value, drafts: &[f64], finish: &str) -> Result<Value, PluginError> {
    let cp0 = call("edit.checkpoint", json!({}))?["checkpoint"].clone();
    let parts = halves(hull, whole)?;
    let cp = call("edit.checkpoint", json!({}))?["checkpoint"].clone();
    let mut rows = Vec::new();
    let mut n = 0;
    for (i, &t) in drafts.iter().enumerate() {
        if i > 0 {
            call("edit.restore_checkpoint", json!({"checkpoint": cp, "keep": true}))?;
        }
        let pieces = cut(&parts, t)?;
        let bodies = measure(&pieces)?;
        let sub: Vec<&Value> = bodies.iter().filter(|b| z_range(b).1 <= t + ON_PLANE).collect();
        let vol: f64 = sub.iter().map(|b| num(&b["volume_mm3"])).sum();
        if vol <= 0.0 {
            return Err(invalid("hull", format!("no closed volume below {t} mm")));
        }
        let mut cob = [0.0; 3];
        for b in &sub {
            let v = num(&b["volume_mm3"]);
            for k in 0..3 {
                cob[k] += v * num(&b["center_of_mass"][k]) / vol;
            }
        }
        // The waterplane: the cut faces of the submerged pieces, with normal +z.
        let mut faces = Vec::new();
        for b in &sub {
            let name = b["name"].as_str().unwrap_or_default().to_string();
            for f in call("model.faces", json!({"body": name}))?["faces"].as_array().cloned().unwrap_or_default() {
                let on = f["surface_type"] == "plane"
                    && num(&f["plane_normal"][2]) > 1.0 - 1e-9
                    && (num(&f["centroid"][2]) - t).abs() <= ON_PLANE;
                if on {
                    faces.push((name.clone(), f));
                }
            }
        }
        let awp: f64 = faces.iter().map(|(_, f)| num(&f["area"])).sum();
        if awp <= 0.0 {
            return Err(invalid("hull", format!("no waterplane face at {t} mm")));
        }
        // Second moments: a prism from each face; its inertia tensor gives them exactly, and its
        // centre of mass gives the face's centroid (model.faces' centroid is not exact, which
        // matters when the waterplane has more than one face).
        let mut slabs = Vec::new();
        for (body, f) in &faces {
            n += 1;
            let name = format!("__ss_slab_{n}");
            call("solid.extrude", json!({"face": f["point"], "face_body": body, "distance": SLAB,
                                          "operation": "new", "body_name": name}))?;
            slabs.push((name, f));
        }
        let props = call("component.properties", json!({"component": 0, "descendants": true}))?;
        let mut parts = Vec::new(); // (area, centroid x, centroid y, ∫ x² dA, ∫ y² dA about it)
        for (name, f) in &slabs {
            let b = props["bodies"].as_array().into_iter().flatten().find(|b| b["name"] == name.as_str())
                .ok_or_else(|| invalid("hull", format!("no mass properties for {name}")))?;
            let i = &b["inertia_g_mm2"];
            let tr = num(&i[0][0]) + num(&i[1][1]) + num(&i[2][2]);
            let a = num(&f["area"]);
            let rho_t = num(&b["mass_g"]) / a;
            parts.push((a, num(&b["center_of_mass"][0]), num(&b["center_of_mass"][1]),
                        (0.5 * tr - num(&i[0][0])) / rho_t, (0.5 * tr - num(&i[1][1])) / rho_t));
        }
        let mut cf = [0.0; 2];
        for &(a, x, y, _, _) in &parts {
            cf[0] += a * x / awp;
            cf[1] += a * y / awp;
        }
        // ∫ x² dA and ∫ y² dA about the centre of flotation. IL is the moment along the length
        // and IT across it; the length is along x or y (see `length_axis`).
        let (mut ixx_t, mut iyy_t) = (0.0, 0.0);
        for &(a, x, y, ixx, iyy) in &parts {
            ixx_t += ixx + a * (x - cf[0]).powi(2);
            iyy_t += iyy + a * (y - cf[1]).powi(2);
        }
        let (il, it) = if length_axis(whole) == 0 { (ixx_t, iyy_t) } else { (iyy_t, ixx_t) };
        rows.push(json!({
            "draft_mm": t, "volume_mm3": vol, "cob_mm": cob, "kb_mm": cob[2], "awp_mm2": awp, "cf_mm": cf,
            "it_mm4": it, "il_mm4": il, "bmt_mm": it / vol, "bml_mm": il / vol,
        }));
    }
    if finish != "keep" {
        call("edit.restore_checkpoint", json!({"checkpoint": cp0}))?;
    }
    Ok(json!({"rows": rows}))
}

/// Q-03: many splits in one run. Each split is measured and then undone. With `keep`, the
/// pieces of the last split stay in the design.
fn splits(hull: &str, whole: &Value, drafts: &[f64], finish: &str) -> Result<Value, PluginError> {
    let cp0 = call("edit.checkpoint", json!({}))?["checkpoint"].clone();
    let parts = halves(hull, whole)?;
    let cp = call("edit.checkpoint", json!({}))?["checkpoint"].clone();
    let mut volumes = Vec::new();
    for (i, &t) in drafts.iter().enumerate() {
        if i > 0 {
            call("edit.restore_checkpoint", json!({"checkpoint": cp, "keep": true}))?;
        }
        let bodies = measure(&cut(&parts, t)?)?;
        let below: f64 = bodies.iter().filter(|b| z_range(b).1 <= t + ON_PLANE).map(|b| num(&b["volume_mm3"])).sum();
        volumes.push(json!([t, below]));
    }
    if finish != "keep" {
        call("edit.restore_checkpoint", json!({"checkpoint": cp0}))?;
    }
    Ok(json!({"splits": drafts.len(), "volumes": volumes}))
}

// -- results on the design ------------------------------------------------------------------

/// The first line of the spike's note. A later run replaces the note that starts with it.
const NOTE_TITLE: &str = "Shipshape spike";

/// The results as text for the note and the log.
fn summary(entry: &str, result: &Value) -> String {
    let mut out = String::new();
    if entry == "splits" {
        out.push_str(&format!("{NOTE_TITLE}: Many splits ({} cuts)\nDraft (mm)   Volume below (m³)\n",
                              result["splits"]));
        for v in result["volumes"].as_array().into_iter().flatten() {
            out.push_str(&format!("{:9.1}   {:12.4}\n", num(&v[0]), num(&v[1]) * 1e-9));
        }
    } else {
        out.push_str(&format!("{NOTE_TITLE}: Waterplanes\nDraft (mm)   Volume (m³)   KB (m)   BMt (m)   BMl (m)\n"));
        for r in result["rows"].as_array().into_iter().flatten() {
            out.push_str(&format!("{:9.1}   {:11.4}   {:6.3}   {:7.3}   {:7.3}\n", num(&r["draft_mm"]),
                                  num(&r["volume_mm3"]) * 1e-9, num(&r["kb_mm"]) * 1e-3,
                                  num(&r["bmt_mm"]) * 1e-3, num(&r["bml_mm"]) * 1e-3));
        }
    }
    out.trim_end().to_string()
}

/// Put the text in a note above the hull, in place of the note of an earlier run.
fn show_note(whole: &Value, text: &str) -> Result<(), PluginError> {
    let notes = call("note.list", json!({}))?;
    let old = notes["notes"].as_array().into_iter().flatten()
        .find(|n| n["text"].as_str().is_some_and(|t| t.starts_with(NOTE_TITLE)))
        .map(|n| n["id"].clone());
    match old {
        Some(id) => {
            call("note.update", json!({"note": id, "text": text, "hidden": false}))?;
        }
        None => {
            let lo = |k: usize| num(&whole["bbox"]["min"][k]);
            let hi = |k: usize| num(&whole["bbox"]["max"][k]);
            let anchor = [(lo(0) + hi(0)) / 2.0, (lo(1) + hi(1)) / 2.0, hi(2)];
            call("note.add", json!({"anchor": anchor, "text": text}))?;
        }
    }
    Ok(())
}

// -- results drawing ------------------------------------------------------------------------

/// The name of the results drawing. A later run replaces the drawing with this name.
const DRAWING_NAME: &str = "Shipshape results";
/// Text heights on the sheet (mm).
const CAP: f64 = 2.5;
const CAP_SMALL: f64 = 2.0;
/// The most waterlines on the side view, and the most rows in the table.
const MAX_LINES: usize = 10;
const MAX_ROWS: usize = 30;
/// The plot frame on the A3 sheet (mm from its lower-left corner): x, y, width, height.
const PLOT: [f64; 4] = [265.0, 95.0, 115.0, 80.0];
/// The top left of the table (mm).
const TABLE: [f64; 2] = [25.0, 175.0];

/// One waterline of the drawing: draft (mm), displacement (t), and the row of the
/// waterplane entry when the line is at one of its drafts.
struct Line {
    draft: f64,
    disp: f64,
    row: Option<Value>,
}

/// A drawing of the results on one A3 sheet: a side view of the hull with a line at each
/// waterline and the design waterline (DWL), a table, and a plot of displacement against draft.
fn drawing(p: &Value, entry: &str, hull: &str, whole: &Value, result: &Value) -> Result<Value, PluginError> {
    let rho = p["density"].as_f64().unwrap_or(1.025);
    if !(rho > 0.0) {
        return Err(invalid("density", "give a density more than 0"));
    }
    let side = p["side"].as_str().unwrap_or("starboard");
    if !matches!(side, "starboard" | "port") {
        return Err(invalid("side", "use starboard or port"));
    }
    let dwl_t = p["displacement_t"].as_f64().unwrap_or(0.0);
    let (z_lo, _) = z_range(whole);

    // The curve: displacement (t) at each draft, from 0 at the keel.
    let mut curve = vec![(z_lo, 0.0, None)];
    if entry == "splits" {
        for v in result["volumes"].as_array().into_iter().flatten() {
            curve.push((num(&v[0]), num(&v[1]) * 1e-9 * rho, None));
        }
    } else {
        for r in result["rows"].as_array().into_iter().flatten() {
            curve.push((num(&r["draft_mm"]), num(&r["volume_mm3"]) * 1e-9 * rho, Some(r.clone())));
        }
    }
    let (t_max, d_max) = curve.last().map(|c| (c.0, c.1)).unwrap_or((z_lo, 0.0));
    let at = |d: f64| -> Option<f64> {
        curve.windows(2).find(|w| w[0].1 <= d && d <= w[1].1)
            .map(|w| if w[1].1 > w[0].1 { w[0].0 + (w[1].0 - w[0].0) * (d - w[0].1) / (w[1].1 - w[0].1) } else { w[1].0 })
    };

    // The waterlines: at round displacements when there are many drafts, else at each draft.
    let mut lines: Vec<Line> = Vec::new();
    if curve.len() > MAX_LINES + 1 {
        let step = nice_step(d_max / 8.0);
        let mut d = step;
        while d <= d_max + 1e-9 && lines.len() < MAX_LINES {
            if let Some(t) = at(d) {
                lines.push(Line { draft: t, disp: d, row: None });
            }
            d += step;
        }
    } else {
        for c in curve.iter().skip(1) {
            lines.push(Line { draft: c.0, disp: c.1, row: c.2.clone() });
        }
    }
    let dwl = if dwl_t > 0.0 { at(dwl_t) } else { None };

    // A new drawing in place of the drawing of an earlier run.
    for d in call("drawing.list", json!({}))?["drawings"].as_array().cloned().unwrap_or_default() {
        if d["name"] == DRAWING_NAME {
            call("drawing.delete", json!({"drawing": d["id"]}))?;
        }
    }
    let dr = call("drawing.create", json!({"name": DRAWING_NAME}))?;
    let sheet = dr["sheets"][0]["id"].clone();

    // The side view. Up is +z; the hull's length is along its longer horizontal axis, with the
    // bow at +x or +y. Starboard is forward x up.
    let lo = |k: usize| num(&whole["bbox"]["min"][k]);
    let hi = |k: usize| num(&whole["bbox"]["max"][k]);
    let along_x = length_axis(whole) == 0;
    let fwd = if along_x { [1.0, 0.0, 0.0] } else { [0.0, 1.0, 0.0] };
    let stbd = [fwd[1], -fwd[0], 0.0];
    let (dir, sign) = if side == "starboard" { ([-stbd[0], -stbd[1], 0.0], 1.0) } else { (stbd, -1.0) };
    // Model coordinate across the paper (left to right): the bow is on the right from starboard.
    let k = if along_x { 0 } else { 1 };
    let (u0, u1) = if sign > 0.0 { (lo(k), hi(k)) } else { (-hi(k), -lo(k)) };
    let v = call("drawing.view.base", json!({"sheet": sheet, "view": {"direction": dir, "up": [0.0, 0.0, 1.0]},
                                             "position_mm": [215.0, 235.0]}))?;
    let view = v["view"].clone();
    let f = num(&v["scale"]["factor"]);
    let b0 = [num(&v["boundary_mm"]["min"][0]), num(&v["boundary_mm"]["min"][1])];
    let paper = |u: f64, z: f64| [b0[0] + (u - u0) * f, b0[1] + (z - lo(2)) * f];

    // Everything else is one symbol on the sheet, in paper mm. A sheet sketch would need the
    // app's Drawing workspace, and a plugin cannot switch to it.
    let mut art = Art::default();

    // The waterlines across the view.
    let over = 0.04 * (u1 - u0);
    for l in &lines {
        art.line(&[paper(u0 - over, l.draft), paper(u1 + over, l.draft)], "thin");
    }
    if let Some(t) = dwl {
        art.line(&[paper(u0 - 2.0 * over, t), paper(u1 + over, t)], "visible");
    }
    let label_x = paper(u1 + over, 0.0)[0] + 2.0;
    for l in &lines {
        let y = paper(0.0, l.draft)[1] - CAP_SMALL / 2.0;
        art.text([label_x, y], &format!("{:.0} t  T {:.3} m", l.disp, l.draft * 1e-3), CAP_SMALL, "left");
    }
    if let Some(t) = dwl {
        let y = paper(0.0, t)[1] - CAP_SMALL / 2.0;
        art.text([paper(u0 - 2.0 * over, 0.0)[0] - 2.0, y],
             &format!("DWL {dwl_t:.0} t  T {:.3} m", t * 1e-3), CAP_SMALL, "right");
    }

    // The title.
    let what = if entry == "splits" { "Many splits" } else { "Waterplanes" };
    let mut title = format!("{what}: {hull}, seen from {side}. Density {rho} t/m³. Drafts and KB from z = 0 of the model (the baseline).");
    if dwl_t > 0.0 && dwl.is_none() {
        title.push_str(&format!("\nNo DWL: {dwl_t} t is more than the largest displacement, {d_max:.0} t."));
    }
    art.text([25.0, 275.0], &title, CAP, "left");

    // The table: one text for each column.
    let step = lines.len().div_ceil(MAX_ROWS).max(1);
    let rows: Vec<&Line> = lines.iter().step_by(step).collect();
    let mut cols: Vec<(&str, Vec<String>)> = vec![
        ("Displacement (t)", rows.iter().map(|l| format!("{:.1}", l.disp)).collect()),
        ("Draft (m)", rows.iter().map(|l| format!("{:.3}", l.draft * 1e-3)).collect()),
    ];
    if rows.iter().all(|l| l.row.is_some()) && !rows.is_empty() {
        let col = |key: &str, scale: f64, dp: usize| -> Vec<String> {
            rows.iter().map(|l| format!("{:.dp$}", num(&l.row.as_ref().unwrap()[key]) * scale)).collect()
        };
        cols.push(("Volume (m³)", col("volume_mm3", 1e-9, 2)));
        cols.push(("KB (m)", col("kb_mm", 1e-3, 3)));
        cols.push(("BMt (m)", col("bmt_mm", 1e-3, 3)));
        cols.push(("BMl (m)", col("bml_mm", 1e-3, 2)));
    }
    let mut x = TABLE[0];
    for (head, vals) in &cols {
        let w = (head.chars().count().max(8) as f64) * CAP * 0.62;
        let text = format!("{head}\n{}", vals.join("\n"));
        art.text([x + w, TABLE[1]], &text, CAP, "right");
        x += w + 4.0;
    }

    // The plot: displacement (x) against draft (y), with a tick at each waterline.
    let [px, py, pw, ph] = PLOT;
    let sx = |d: f64| px + d / d_max.max(1e-9) * pw;
    let sy = |t: f64| py + (t - z_lo) / (t_max - z_lo).max(1e-9) * ph;
    art.line(&[[px, py], [px + pw, py], [px + pw, py + ph], [px, py + ph], [px, py]], "visible");
    let pts: Vec<[f64; 2]> = curve.iter().map(|c| [sx(c.1), sy(c.0)]).collect();
    art.line(&pts, "visible");
    for l in &lines {
        art.line(&[[sx(l.disp), py], [sx(l.disp), py + 2.0]], "visible");
    }
    if let Some(t) = dwl {
        art.line(&[[px, sy(t)], [sx(dwl_t), sy(t)], [sx(dwl_t), py]], "thin");
    }
    art.text([px, py - 5.0], "0", CAP_SMALL, "centre");
    art.text([px + pw, py - 5.0], &format!("{d_max:.0}"), CAP_SMALL, "centre");
    art.text([px + pw / 2.0, py - 9.0], "Displacement (t)", CAP, "centre");
    art.text([px - 2.0, py - CAP_SMALL / 2.0], &format!("{:.2}", if z_lo.abs() < 5.0 { 0.0 } else { z_lo * 1e-3 }), CAP_SMALL, "right");
    art.text([px - 2.0, py + ph - CAP_SMALL / 2.0], &format!("{:.2}", t_max * 1e-3), CAP_SMALL, "right");
    art.text([px, py + ph + 3.0], "Draft (m)", CAP, "left");
    if let Some(t) = dwl {
        art.text([px + 2.0, sy(t) + 1.5], &format!("DWL {:.3} m", t * 1e-3), CAP_SMALL, "left");
    }

    let sym = call("drawing.symbol.define", json!({"name": DRAWING_NAME, "pieces": art.pieces}))?;
    call("drawing.symbol.place", json!({"symbol": sym["symbol"], "anchor": {"sheet": sheet}, "at": [0.0, 0.0]}))?;

    Ok(json!({"drawing": dr["id"], "sheet": sheet, "view": view, "lines": lines.len(),
              "dwl_mm": dwl, "scale": v["scale"]["text"]}))
}

/// The pieces of a drawing symbol, in paper mm: lines and texts.
#[derive(Default)]
struct Art {
    pieces: Vec<Value>,
}

impl Art {
    /// A polyline. `kind`: visible, thin, hidden or centre. A zero-length segment is left out.
    fn line(&mut self, pts: &[[f64; 2]], kind: &str) {
        let path: Vec<Value> = pts.windows(2)
            .filter(|w| (w[0][0] - w[1][0]).abs() > 1e-6 || (w[0][1] - w[1][1]).abs() > 1e-6)
            .map(|w| json!({"type": "line", "a": w[0], "b": w[1]}))
            .collect();
        if !path.is_empty() {
            self.pieces.push(json!({"stroke": {"path": path, "line": kind}}));
        }
    }

    /// A text, its lines split at "\n". `align`: left, centre or right of `at`.
    fn text(&mut self, at: [f64; 2], text: &str, cap: f64, align: &str) {
        self.pieces.push(json!({"text": {"at": at, "content": [{"text": text}], "cap_mm": cap, "align": align}}));
    }
}

/// A round step (1, 2 or 5 times a power of 10) near `x`.
fn nice_step(x: f64) -> f64 {
    if !(x > 0.0) {
        return 1.0;
    }
    let p = 10f64.powf(x.log10().floor());
    let m = x / p;
    p * if m < 1.5 { 1.0 } else if m < 3.5 { 2.0 } else if m < 7.5 { 5.0 } else { 10.0 }
}

// -- commands -------------------------------------------------------------------------------

fn call(command: &str, args: Value) -> Result<Value, PluginError> {
    CALLS.with(|c| c.set(c.get() + 1));
    let reply = commands::run(command, &args.to_string())?;
    serde_json::from_str(&reply).map_err(|e| PluginError::Trap(format!("{command}: reply is not JSON: {e}")))
}

fn calls() -> u32 {
    CALLS.with(|c| c.get())
}

fn measure(names: &[String]) -> Result<Vec<Value>, PluginError> {
    Ok(call("inspect.measure", json!({"bodies": names}))?["bodies"].as_array().cloned().unwrap_or_default())
}

/// A part of the hull: its body name and its z range (mm).
struct Part {
    name: String,
    z_lo: f64,
    z_hi: f64,
}

/// The hull cut in two at the middle of its length, by a vertical plane across the longer
/// horizontal side of its box. With SolidCraft 0.62, on the 100 ft test hull, 4 of 60 whole-hull
/// cuts below 0.3 m fail ("two proto edges overlap along less than their definitions can
/// split"); the halves take all 60, and all but one cut on a 5 mm grid from 0 to 0.4 m.
fn halves(hull: &str, whole: &Value) -> Result<Vec<Part>, PluginError> {
    let lo = |k: usize| num(&whole["bbox"]["min"][k]);
    let hi = |k: usize| num(&whole["bbox"]["max"][k]);
    let k = length_axis(whole);
    let mut normal = [0.0; 3];
    normal[k] = 1.0;
    let centre: Vec<f64> = (0..3).map(|i| (lo(i) + hi(i)) / 2.0).collect();
    let names = split_plane(hull, json!(centre), json!(normal))?;
    Ok(measure(&names)?.iter().map(|b| {
        let (z_lo, z_hi) = z_range(b);
        Part { name: b["name"].as_str().unwrap_or_default().to_string(), z_lo, z_hi }
    }).collect())
}

/// The model axis along the hull's length: 0 (x) or 1 (y), the longer side of its bounding box.
fn length_axis(whole: &Value) -> usize {
    let size = |k: usize| num(&whole["bbox"]["max"][k]) - num(&whole["bbox"]["min"][k]);
    if size(0) >= size(1) { 0 } else { 1 }
}

/// All the pieces of the parts at the plane z = t. A part on one side of the plane is not cut.
fn cut(parts: &[Part], t: f64) -> Result<Vec<String>, PluginError> {
    let mut out = Vec::new();
    for p in parts {
        if p.z_lo >= t - ON_PLANE || p.z_hi <= t + ON_PLANE {
            out.push(p.name.clone());
        } else {
            out.extend(split_plane(&p.name, json!([0.0, 0.0, t]), json!([0.0, 0.0, 1.0]))?);
        }
    }
    Ok(out)
}

/// All the pieces of a body cut by a plane: the original name first.
fn split_plane(body: &str, origin: Value, normal: Value) -> Result<Vec<String>, PluginError> {
    let r = call("solid.split_body", json!({"body": body, "plane": {"origin": origin, "normal": normal}}))?;
    let mut out = vec![body.to_string()];
    for b in r["created_bodies"].as_array().into_iter().flatten() {
        if let Some(n) = b.as_str() {
            if n != body {
                out.push(n.to_string());
            }
        }
    }
    Ok(out)
}

// -- inputs ---------------------------------------------------------------------------------

/// The hull from a body selection field: `[{"type": "body", "name": "Hull"}]`.
fn hull_name(p: &Value) -> Result<String, PluginError> {
    p["hull"][0]["name"].as_str().map(str::to_string)
        .ok_or_else(|| invalid("hull", "pick one hull body"))
}

/// `count` drafts (mm) from `first_mm` to `last_mm`. They must be inside the hull.
fn drafts(p: &Value, z_lo: f64, z_hi: f64) -> Result<Vec<f64>, PluginError> {
    let first = p["first_mm"].as_f64().ok_or_else(|| invalid("first_mm", "give the first draft"))?;
    let last = p["last_mm"].as_f64().unwrap_or(first);
    let n = p["count"].as_u64().unwrap_or(1).max(1) as usize;
    let out: Vec<f64> = (0..n).map(|i| if n == 1 { first } else { first + (last - first) * i as f64 / (n - 1) as f64 }).collect();
    if let Some(t) = out.iter().find(|t| !(z_lo < **t && **t < z_hi)) {
        return Err(invalid("first_mm", format!("draft {t} mm is outside the hull, {z_lo} mm to {z_hi} mm")));
    }
    Ok(out)
}

fn z_range(body: &Value) -> (f64, f64) {
    (num(&body["bbox"]["min"][2]), num(&body["bbox"]["max"][2]))
}

fn num(v: &Value) -> f64 {
    v.as_f64().unwrap_or(f64::NAN)
}

fn invalid(field: &str, reason: impl ToString) -> PluginError {
    PluginError::InvalidInput(FieldFailure { field: field.into(), reason: reason.to_string() })
}

export!(Plugin);
