//! Results on the design: a note above the hull. The app does not show the reply of an entry
//! (docs/plugin-spike.md rule 10). A new run replaces the note of the same kind.
//!
//! The note kit (`fit`, `show_at`, `result`) is in marinekit (`marinekit_host::note`). This
//! module keeps the Shipshape titles and texts (Shipshape 0.8.0 took them out of marinekit).

use serde_json::Value;

use crate::PluginError;
use crate::frame::V3;
use crate::host::num;

pub use marinekit_host::note::{ROOM, fit, result};

/// The first words of the hydrostatics note.
pub const HYDRO: &str = "Shipshape: upright hydrostatics";

/// The first words of the lines export note.
pub const LINES: &str = "Shipshape: lines plan export";
/// The first words of the hull setup and hull loft notes.
pub const HULL: &str = "Shipshape: hull setup";
pub const LOFT: &str = "Shipshape: hull loft";
/// The first words of the tank tables note.
pub const TANKS: &str = "Shipshape: tank calibration tables";
/// The first words of the lightship estimate note.
pub const LIGHTSHIP: &str = "Shipshape: lightship estimate";
/// The first words of the resistance note.
pub const RESISTANCE: &str = "Shipshape: resistance";
/// The first words of the propulsion note.
pub const PROPULSION: &str = "Shipshape: propulsion";
/// The first words of the planing note.
pub const PLANING: &str = "Shipshape: planing";
/// The first words of the assembly weights note.
pub const ASSEMBLY: &str = "Shipshape: assembly weights";
/// The first words of the baseline and compare notes.
pub const BASELINE: &str = "Shipshape: baseline";
pub const COMPARE: &str = "Shipshape: compare with baseline";
/// The first words of the CFD export note.
pub const CFD: &str = "Shipshape: CFD export";
/// The first words of the OpenFOAM case and CFD import notes.
pub const CFD_CASE: &str = "Shipshape: OpenFOAM case";
pub const CFD_IMPORT: &str = "Shipshape: CFD results";

/// The table as text: one line for each draft.
pub fn hydro_text(rows: &[Value], density: f64) -> String {
    let mut out = format!("{HYDRO} (density {density} t/m³)\n");
    out.push_str("T (m)    Δ (t)     KB (m)  BMt (m)  BMl (m)   LCB (m)  LCF (m)  TPC (t/cm)  MCT (t·m/cm)\n");
    // The decimal places of each column: at least the usual ones, and enough to show the
    // largest value with 3 significant figures (a small craft has Δ and MCT far below 1 t).
    let cols: [(&str, usize, usize); 9] = [("draft", 6, 3), ("displacement", 8, 2), ("kb", 6, 3), ("bmt", 7, 3), ("bml", 8, 2),
                                           ("lcb", 7, 3), ("lcf", 7, 3), ("tpc", 9, 3), ("mct", 11, 3)];
    let dps: Vec<usize> = cols.iter().map(|(k, _, dp)| {
        crate::units::col_dp(rows.iter().map(|r| num(&r[*k])), *dp)
    }).collect();
    for r in rows {
        let cells: Vec<String> = cols.iter().zip(&dps).map(|((k, w, _), dp)| format!("{:w$.dp$}", num(&r[*k]))).collect();
        out.push_str(&cells.join("  "));
        out.push('\n');
    }
    out.trim_end().to_string()
}

/// Puts the text in a note at the top of the box `lo`..`hi`, in place of an earlier note that
/// starts with `title`.
pub fn show(title: &str, text: &str, lo: V3, hi: V3) -> Result<(), PluginError> {
    // Each kind of note at its own place along the box, so that they do not cover each other.
    let t = match title {
        STAB => 0.2,
        KN => 0.8,
        LOADING => 0.05,
        REPORT => 0.35,
        CFD => 0.65,
        LINES => 0.95,
        HULL => 0.1,
        TANKS => 0.55,
        LIGHTSHIP => 0.75,
        LOFT => 0.45,
        RESISTANCE => 0.3,
        PROPULSION => 0.4,
        ASSEMBLY => 0.85,
        BASELINE => 0.15,
        COMPARE => 0.9,
        _ => 0.5,
    };
    marinekit_host::note::show_at(title, text, lo, hi, t)
}

/// The first words of the stability note.
pub const STAB: &str = "Shipshape: stability";
/// The first words of the loading notes.
pub const LOADING: &str = "Shipshape: loading data";
pub const REPORT: &str = "Shipshape: loading conditions";
/// The first words of the KN note.
pub const KN: &str = "Shipshape: KN cross curves";

/// No "-0.000" in the tables.
fn clean(x: f64) -> f64 {
    if x.abs() < 5e-4 { 0.0 } else { x }
}

fn opt(v: &Value, digits: usize) -> String {
    v.as_f64().map(|x| format!("{x:.digits$}")).unwrap_or_else(|| "-".into())
}

/// The `stab-gz` result as text: the equilibrium, the GZ curve and the criteria.
pub fn stab_text(out: &Value) -> String {
    let (fl, c, a) = (&out["equilibrium"], &out["curve"], &out["assessment"]);
    let mut s = format!("{STAB} (Δ {:.2} t, KG {:.3} m, LCG {:.3} m, TCG {:.3} m)\n",
                        num(&c["displacement"]), num(&c["kg"]), num(&c["lcg"]), num(&c["tcg"]));
    if let Some(n) = out["condition"]["name"].as_str() {
        s.push_str(&format!("Loading condition: {n} (KG includes FSM {:.2} t·m)\n", num(&out["condition"]["fsm"])));
    }
    s.push_str(&format!("Equilibrium: T {:.3} m, T AP {:.3} m, T FP {:.3} m, heel {:.2}°, GMt {} m\n",
                        num(&fl["draft"]), num(&fl["draft_ap"]), num(&fl["draft_fp"]), num(&fl["heel"]), opt(&fl["gmt"], 3)));
    s.push_str("Heel (°)  GZ (m)  Trim (m)\n");
    for q in c["points"].as_array().into_iter().flatten() {
        s.push_str(&format!("{:7.1}  {:6.3}  {:7.3}\n", num(&q["heel"]), clean(num(&q["gz"])), clean(num(&q["trim"]))));
    }
    for (k, v) in c["flooding"].as_object().into_iter().flatten() {
        s.push_str(&format!("{k} goes under at {}°\n", opt(v, 1)));
    }
    if a.is_object() {
        let verdict = if a["passed"].as_bool() == Some(true) { "PASS" } else { "FAIL" };
        s.push_str(&format!("{}: {verdict}\n", a["set_name"].as_str().unwrap_or_default()));
        for k in a["checks"].as_array().into_iter().flatten() {
            let bound = if k["id"] == "2.3.1.1" { "max" } else { "min" };
            s.push_str(&format!("{} {}: {} ({bound} {:.3}) {}  {}\n", k["id"].as_str().unwrap_or_default(),
                                k["text"].as_str().unwrap_or_default(), opt(&k["value"], 3), num(&k["limit"]),
                                k["unit"].as_str().unwrap_or_default(),
                                result(k)));
        }
        for w in a["weather"].as_array().into_iter().flatten() {
            s.push_str(&format!("  Wind to {}: lw1 {:.4} m, θ0 {:.2}°, θ1 {:.2}°, θ2 {:.2}°, area a {:.4}, area b {:.4} m·rad\n",
                                w["direction"].as_str().unwrap_or_default(), num(&w["lw1"]), num(&w["theta0"]),
                                num(&w["theta1"]), num(&w["theta2"]), num(&w["area_a"]), num(&w["area_b"])));
            for t in w["warnings"].as_array().into_iter().flatten() {
                s.push_str(&format!("    Warning: {}\n", t.as_str().unwrap_or_default()));
            }
        }
        s.push_str(a["note"].as_str().unwrap_or_default());
        s.push('\n');
    }
    for w in out["warnings"].as_array().into_iter().flatten() {
        s.push_str(&format!("Warning: {}\n", w.as_str().unwrap_or_default()));
    }
    s.trim_end().to_string()
}

/// The `kn-table` result as text: one line for each displacement.
pub fn kn_text(out: &Value) -> String {
    let heels: Vec<f64> = out["heels"].as_array().into_iter().flatten().map(num).collect();
    let mut s = format!("{KN} (KN in m)\nΔ (t)     ");
    for h in &heels {
        s.push_str(&format!("{h:6.0}°"));
    }
    s.push('\n');
    for (d, row) in out["displacements"].as_array().into_iter().flatten().zip(out["kn"].as_array().into_iter().flatten()) {
        s.push_str(&format!("{:8.2}  ", num(d)));
        for v in row.as_array().into_iter().flatten() {
            s.push_str(&format!("{:7.3}", num(v)));
        }
        s.push('\n');
    }
    s.trim_end().to_string()
}

/// The first words of the damage notes.
pub const DAMAGE: &str = "Shipshape: damaged stability";
pub const FLOODABLE: &str = "Shipshape: floodable length";
/// The first words of the ISO 12217 note.
pub const ISO: &str = "Shipshape: ISO 12217";

/// The `damage-stability` result as text: the damaged equilibrium, the GZ curve and the criteria.
pub fn damage_text(out: &Value) -> String {
    let (fl, a) = (&out["floating"], &out["criteria"]);
    let comps: Vec<String> = out["compartments"].as_array().into_iter().flatten()
        .map(|c| format!("{} (μ {:.2})", c["name"].as_str().unwrap_or_default(),
                         c["permeability"].as_f64().unwrap_or(0.95))).collect();
    let mut s = format!("{DAMAGE}: {} at {}\nFlooded: {}\n", out["case"].as_str().unwrap_or_default(),
                        out["condition"]["name"].as_str().unwrap_or_default(), comps.join(", "));
    s.push_str(&format!("Equilibrium: T {:.3} m, T AP {:.3} m, T FP {:.3} m, heel {:.2}°, GMt {} m, GM upright {:.3} m\n",
                        num(&fl["draft"]), num(&fl["draft_ap"]), num(&fl["draft_fp"]), num(&fl["heel"]),
                        opt(&fl["gmt"], 3), num(&out["gm_upright"])));
    s.push_str(&format!("GZ to {} (Heel °, GZ m):", out["side"].as_str().unwrap_or_default()));
    for q in out["gz"].as_array().into_iter().flatten() {
        s.push_str(&format!(" {:.0} {:.3};", num(&q["heel"]), clean(num(&q["gz"]))));
    }
    s.push('\n');
    for (k, v) in out["openings"].as_object().into_iter().flatten() {
        s.push_str(&format!("{k}: {} m above the final waterline\n", opt(v, 3)));
    }
    let verdict = if a["passed"].as_bool() == Some(true) { "PASS" } else { "FAIL" };
    s.push_str(&format!("{}: {verdict}\n", a["set_name"].as_str().unwrap_or_default()));
    for k in a["checks"].as_array().into_iter().flatten() {
        let bound = if k["text"] == "Angle of heel" { "max" } else { "min" };
        s.push_str(&format!("{} {}: {} ({bound} {}) {}  {}  {}\n", k["id"].as_str().unwrap_or_default(),
                            k["text"].as_str().unwrap_or_default(), opt(&k["value"], 3), num(&k["limit"]),
                            k["unit"].as_str().unwrap_or_default(),
                            if k["passed"].as_bool() == Some(true) { "pass" } else { "FAIL" },
                            k["detail"].as_str().unwrap_or_default()));
    }
    s.push_str(a["note"].as_str().unwrap_or_default());
    s.trim_end().to_string()
}

/// The `floodable-length` result as text: one line for each centre.
pub fn floodable_text(out: &Value) -> String {
    let mut s = format!("{FLOODABLE} (μ {:.2}, Δ {:.2} t, LCG {:.3} m, KG {:.3} m)\nCentre x (m)  Floodable length (m)\n",
                        num(&out["permeability"]), num(&out["displacement"]), num(&out["lcg"]), num(&out["kg"]));
    for p in out["points"].as_array().into_iter().flatten() {
        s.push_str(&format!("{:10.3}  {:10.3}{}\n", num(&p["x"]), num(&p["length"]),
                            if p["limited"].as_bool() == Some(true) { "  (to the end of the hull)" } else { "" }));
    }
    s.push_str(&format!("Margin line: {:.0} mm below the deck edge. Least clearance, intact: {:.3} m",
                        num(&out["margin_mm"]), num(&out["intact_clearance"])));
    s.trim_end().to_string()
}
