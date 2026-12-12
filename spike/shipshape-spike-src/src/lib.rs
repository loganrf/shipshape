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
//! The model axes are the ship axes: x forward, y to port, z up. Lengths are in mm.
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
        let (mut it, mut il) = (0.0, 0.0);
        for &(a, x, y, ixx, iyy) in &parts {
            il += ixx + a * (x - cf[0]).powi(2);
            it += iyy + a * (y - cf[1]).powi(2);
        }
        rows.push(json!({
            "draft_mm": t, "volume_mm3": vol, "cob_mm": cob, "awp_mm2": awp, "cf_mm": cf,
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
        out.push_str(&format!("{NOTE_TITLE}: Waterplanes\nDraft (mm)   Volume (m³)   BMt (m)   BMl (m)\n"));
        for r in result["rows"].as_array().into_iter().flatten() {
            out.push_str(&format!("{:9.1}   {:11.4}   {:7.3}   {:7.3}\n", num(&r["draft_mm"]),
                                  num(&r["volume_mm3"]) * 1e-9, num(&r["bmt_mm"]) * 1e-3, num(&r["bml_mm"]) * 1e-3));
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
    let k = if hi(0) - lo(0) >= hi(1) - lo(1) { 0 } else { 1 };
    let mut normal = [0.0; 3];
    normal[k] = 1.0;
    let centre: Vec<f64> = (0..3).map(|i| (lo(i) + hi(i)) / 2.0).collect();
    let names = split_plane(hull, json!(centre), json!(normal))?;
    Ok(measure(&names)?.iter().map(|b| {
        let (z_lo, z_hi) = z_range(b);
        Part { name: b["name"].as_str().unwrap_or_default().to_string(), z_lo, z_hi }
    }).collect())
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
