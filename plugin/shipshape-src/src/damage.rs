//! Damaged stability by lost buoyancy and the floodable length (spec DS-01 to DS-06), as
//! `shipshape.damage`.
//!
//! The compartments and the damage cases are in the loading data (`compartments`,
//! `damage_cases`), with the JSON of a Python loading file. A compartment is the hull's inside
//! cut by a box of ship planes, or a closed body, with a permeability μ (default 0.95).
//!
//! Method: the displacement and the centre of gravity do not change. Each piece of the hull has
//! a buoyancy weight: 1 − μ in a flooded box, −μ for a flooded compartment body, 1 for the rest
//! (`stab::Floater::flooded`). The damage criteria are 46 CFR 42.20-12 (`cfr42-damage`).
//!
//! The damage core (compartments, the flooded hull, the damaged GZ curve on one side, the
//! floodable length) is in marinekit (`marinekit_host::damage`, Shipshape 0.8.0). The 46 CFR
//! 42.20-12 criteria stay here.

use serde_json::{Value, json};

use crate::criteria::Spline;

pub use marinekit_host::damage::*;

pub const CFR42_NAME: &str = "46 CFR 42.20-12, conditions of equilibrium after flooding";
pub const CFR42_NOTE: &str = "Paragraphs (b) (progressive flooding through pipes and ducts) and (f) (intermediate stages of flooding) are not checked. The range ends where a downflooding point goes under: give only openings that are not weathertight.";

/// The damage criteria of 46 CFR 42.20-12 for a damaged curve (as `damage.assess`).
pub fn assess(s: &Side, gm_upright: f64, openings: &[(String, f64)], deck_dry: bool, displacement: f64, kg_fluid: f64,
              condition: &str) -> Result<Value, String> {
    let sp = Spline::new(&s.heels, &s.gz)?;
    let rad = std::f64::consts::PI / 180.0;
    let end = *s.heels.last().unwrap();
    let stop = [s.phi_v, s.phi_f].into_iter().flatten().fold(end, f64::min);
    let stop_note = if s.phi_v == Some(stop) { "φv" } else if s.phi_f == Some(stop) { "φf" } else { "the end of the curve" };
    let mut checks = Vec::new();
    let mut push = |id: &str, text: &str, value: f64, limit: f64, unit: &str, margin: f64, passed: bool, detail: String| {
        checks.push(json!({"id": id, "text": text, "value": value, "limit": limit, "unit": unit, "margin": margin,
                           "passed": passed, "detail": detail}));
    };
    let (oname, ovalue) = openings.iter().min_by(|a, b| a.1.total_cmp(&b.1)).map(|(n, v)| (n.clone(), *v))
        .unwrap_or((String::new(), f64::INFINITY));
    let odetail = if openings.is_empty() { "no downflooding points given".to_string() } else { format!("lowest: {oname}") };
    push("(a)", "Openings above the final waterline", ovalue, 0.0, "m", ovalue, ovalue >= 0.0, odetail);
    let hl = if deck_dry { 17.0 } else { 15.0 };
    push("(c)", "Angle of heel", s.phi_e, hl, "°", hl - s.phi_e, s.phi_e <= hl,
         format!("to {}; deck edge {} the water", s.side, if deck_dry { "out of" } else { "in" }));
    push("(d)", "GM upright, damaged", gm_upright, 0.0, "m", gm_upright, gm_upright > 0.0, String::new());
    let range = (stop - s.phi_e).max(0.0);
    let mut rdetail = format!("φe {:.2}° to {stop_note} {stop:.2}°", s.phi_e);
    if stop == end && s.phi_v.is_none() {
        rdetail += " (GZ is still positive there: the true range is larger)";
    }
    push("(e)", "Range of positive GZ beyond φe", range, 20.0, "°", range - 20.0, range >= 20.0, rdetail);
    let hi = (s.phi_e + 20.0).min(stop);
    let (gmax, at) = if hi > s.phi_e { sp.maximum(s.phi_e, hi) } else { (0.0, s.phi_e) };
    push("(e)", "Maximum GZ in the range", gmax, 0.1, "m", gmax - 0.1, gmax >= 0.1, format!("at {at:.1}°"));
    let area = if hi > s.phi_e { sp.integral(s.phi_e, hi) * rad } else { 0.0 };
    push("(e)", "Area in the range", area, 0.0175, "m·rad", area - 0.0175, area >= 0.0175,
         format!("φe {:.2}° to {hi:.2}°", s.phi_e));
    let passed = checks.iter().all(|c| c["passed"].as_bool() == Some(true));
    Ok(json!({"set_name": CFR42_NAME, "note": CFR42_NOTE, "condition": condition, "displacement": displacement,
              "kg_fluid": kg_fluid, "gm0": gm_upright, "flooding_angle": s.phi_f, "checks": checks, "passed": passed}))
}
