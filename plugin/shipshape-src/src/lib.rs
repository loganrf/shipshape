//! The Shipshape plugin for SolidCraft (spec phase 3).
//!
//! The solvers are ports of the Python prototype in `src/shipshape`. They call the same
//! SolidCraft commands. Lengths in the model are mm; results are SI (m, m², m³, m⁴, t, t/cm,
//! t·m/cm), with the same keys as the Python results.
//!
//! Entries:
//! - `hydro-table`: the upright hydrostatic table (HS-01 to HS-03, HS-07).

wit_bindgen::generate!({ path: "wit", world: "shipshape", generate_all });

pub mod frame;
pub mod host;
pub mod hydro;
pub mod note;

use craft::host::limits;
use craft::plugin::types::{FieldFailure, PluginError};
use craft::plugin::{commands, control};
use exports::craft::plugin::entry::Guest;
use serde_json::{Value, json};

use frame::{Frame, V3};

struct Plugin;

impl Guest for Plugin {
    fn execute(entry: String, params: String) -> Result<String, PluginError> {
        host::reset_calls();
        let start = limits::get();
        let p: Value = serde_json::from_str(&params).map_err(|e| invalid("params", e))?;
        let mut result = match entry.as_str() {
            "hydro-table" => hydro_table(&p)?,
            _ => return Err(invalid("entry", format!("no entry `{entry}`"))),
        };
        let end = limits::get();
        result["budget"] = json!({
            "host_calls": host::calls(),
            "guest_ms_used": start.deadline_ms.saturating_sub(end.deadline_ms),
            "fuel_used": start.fuel_left.saturating_sub(end.fuel_left),
        });
        Ok(result.to_string())
    }
}

/// `hydro-table`: the upright hydrostatic table, and a note with it on the design.
fn hydro_table(p: &Value) -> Result<Value, PluginError> {
    let bodies = hull_bodies(p)?;
    let whole = host::measure(&bodies)?;
    let frame = ship_frame(p, &whole)?;
    let density = p["density"].as_f64().unwrap_or(1.025);
    if !(0.5..=2.0).contains(&density) {
        return Err(invalid("density", "give a density from 0.5 to 2.0 t/m³"));
    }
    let hull = hydro::Hull {
        bodies,
        frame,
        density,
        midship_x: p["midship_mm"].as_f64(),
        lpp: p["lpp_mm"].as_f64().filter(|l| *l > 0.0),
    };
    let drafts = drafts(p)?;
    let sums = hydro::upright(&hull, &drafts, |f| control::progress(f as f32, "hydrostatics"))?;
    let rows: Vec<Value> = sums.iter().map(|s| hydro::row(s, density, hull.lpp)).collect();
    if p["note"].as_bool().unwrap_or(true) {
        let lo = whole.iter().fold([f64::INFINITY; 3], |a, b| [a[0].min(b.lo[0]), a[1].min(b.lo[1]), a[2].min(b.lo[2])]);
        let hi = whole.iter().fold([f64::NEG_INFINITY; 3], |a, b| [a[0].max(b.hi[0]), a[1].max(b.hi[1]), a[2].max(b.hi[2])]);
        note::show(note::HYDRO, &note::hydro_text(&rows, density), lo, hi)?;
    }
    Ok(json!({"rows": rows, "frame": frame.to_json(), "density": density}))
}

// -- inputs ---------------------------------------------------------------------------------

/// The hull from a body selection field: `[{"type": "body", "name": "Hull"}, ...]`.
fn hull_bodies(p: &Value) -> Result<Vec<String>, PluginError> {
    let out: Vec<String> = p["hull"].as_array().into_iter().flatten()
        .filter_map(|b| b["name"].as_str().map(str::to_string)).collect();
    if out.is_empty() {
        return Err(invalid("hull", "pick the hull body"));
    }
    Ok(out)
}

/// The ship frame from `forward`, `up` and `origin_*_mm`. `forward: "auto"` takes the longer
/// horizontal side of the hull's bounding box, + end forward.
fn ship_frame(p: &Value, whole: &[host::Body]) -> Result<Frame, PluginError> {
    let up = frame::axis(p["up"].as_str().unwrap_or("+Z")).ok_or_else(|| invalid("up", "use +X, -X, +Y, -Y, +Z or -Z"))?;
    let fwd_name = p["forward"].as_str().unwrap_or("auto");
    let fwd = if fwd_name == "auto" {
        let size = |k: usize| whole.iter().map(|b| b.hi[k]).fold(f64::NEG_INFINITY, f64::max)
            - whole.iter().map(|b| b.lo[k]).fold(f64::INFINITY, f64::min);
        let k_up = (0..3).find(|&k| up[k] != 0.0).unwrap_or(2);
        let (a, b) = match k_up { 0 => (1, 2), 1 => (0, 2), _ => (0, 1) };
        let k = if size(a) >= size(b) { a } else { b };
        let mut v = [0.0; 3];
        v[k] = 1.0;
        v
    } else {
        frame::axis(fwd_name).ok_or_else(|| invalid("forward", "use auto, +X, -X, +Y, -Y, +Z or -Z"))?
    };
    let origin: V3 = [
        p["origin_x_mm"].as_f64().unwrap_or(0.0),
        p["origin_y_mm"].as_f64().unwrap_or(0.0),
        p["origin_z_mm"].as_f64().unwrap_or(0.0),
    ];
    Frame::new(origin, fwd, up).map_err(|e| invalid("up", e))
}

/// `count` drafts (mm) from `first_mm` to `last_mm`.
fn drafts(p: &Value) -> Result<Vec<f64>, PluginError> {
    let first = p["first_mm"].as_f64().ok_or_else(|| invalid("first_mm", "give the first draft"))?;
    let last = p["last_mm"].as_f64().unwrap_or(first);
    let n = p["count"].as_u64().unwrap_or(1).clamp(1, 200) as usize;
    Ok((0..n).map(|i| if n == 1 { first } else { first + (last - first) * i as f64 / (n - 1) as f64 }).collect())
}

pub fn invalid(field: &str, reason: impl ToString) -> PluginError {
    PluginError::InvalidInput(FieldFailure { field: field.into(), reason: reason.to_string() })
}

export!(Plugin);
