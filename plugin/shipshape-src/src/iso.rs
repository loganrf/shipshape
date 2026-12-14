//! ISO 12217-1:2015 (non-sailing boats) and ISO 12217-2:2013 (sailing boats) by calculation,
//! as `shipshape.iso12217` (spec IS-01 and IS-03). The inputs are the `iso12217` object of the
//! Python module; the result has the keys of `Iso12217Result.as_dict`.
//!
//! Lengths are m in the ship frame, areas of openings are mm², masses kg in the formulae and t
//! in the conditions. See docs/iso12217.md for the tests and their limits.

use serde_json::{Map, Value, json};

use crate::PluginError;
use crate::criteria::Spline;
use crate::frame::V3;
use crate::host::{self, num};
use crate::hydro::{self, Hull};
use crate::{invalid, loading, stab, weather};

/// g of E.3.5 and 3.5.10.
pub const G_ISO: f64 = 9.806;
/// The density of water of 3.4.7 (kg/m³).
pub const RHO_ISO: f64 = 1025.0;
/// B.3.2.2: 85 kg a person in the offset-load test.
pub const CREW_TEST: f64 = 85.0;

const NOT_CHECKED: [&str; 8] = [
    "6.1.1 Downflooding openings (closing appliances, ISO 12216)",
    "6.1.2 Figures 3 and 4 (Shipshape uses Annex A)",
    "6.2 Full method of the offset-load test (B.3.3); Shipshape uses the simplified method (B.3.2)",
    "6.5.3 Direct calculation of recess size; 6.5.4 drainage of recesses (option 6)",
    "6.6 Habitable multihulls, 6.7 Motor sailers",
    "6.8 Flotation requirements and Annex G",
    "6.9 Detection and removal of water; Annex H owner's manual",
    "Crew limit (ISO 14946), mass and VCG methods (E.2)",
];

const NOT_CHECKED_2: [&str; 7] = [
    "6.2.1 Downflooding openings (closing appliances, ISO 12216)",
    "6.2.2 Figure 2 (Shipshape uses Annex A)",
    "6.3.3 Direct calculation of recess size",
    "6.5.2 b) to h) (reserve of buoyancy, compartments, signs) when category B uses 6.5.2",
    "6.1.4 Asymmetric ballast, 6.7 knockdown-recovery test, 6.9 flotation, 6.10 capsize-recovery test",
    "6.11 Detection and removal of water; Annexes E, F, G and H",
    "Multihulls (clause 7)",
];

/// Calculation wind speeds (m/s): 6.3.2 (A, B) and 6.4.2 (C, D).
fn wind(cat: char) -> f64 {
    match cat { 'A' => 28.0, 'B' => 21.0, 'C' => 17.0, _ => 13.0 }
}

/// Table 2: the categories that each option can give.
fn option_categories(part: u8, option: u8) -> Option<&'static str> {
    match (part, option) {
        (1, 1) => Some("AB"),
        (1, 3) => Some("B"),
        (1, 2 | 4 | 5 | 6) => Some("CD"),
        (2, 1) => Some("AB"),
        (2, 2..=7) => Some("CD"),
        _ => None,
    }
}

/// Table A.1 (min, max) of hD(R) (m).
fn table_a1(part: u8, cat: char, option: u8) -> (f64, Option<f64>) {
    if part == 2 {
        return match cat { 'A' => (0.5, Some(1.41)), 'B' => (0.4, Some(1.41)), 'C' => (0.3, Some(0.75)), _ => (0.2, Some(0.4)) };
    }
    match (cat, option) {
        ('A', _) => (0.5, Some(1.41)),
        ('B', _) => (0.4, Some(1.41)),
        ('C', 6) => (0.5, Some(0.75)),
        ('C', _) => (0.3, Some(0.75)),
        ('D', 6) => (0.4, None),
        _ => (0.2, Some(0.4)),
    }
}

fn recess_k(cat: char) -> f64 {
    match cat { 'A' => 250.0, 'B' => 550.0, _ => 1200.0 }
}

// -- inputs ---------------------------------------------------------------------------------------

pub struct Opening {
    pub name: String,
    pub point: V3,
    pub area: f64,
    pub keep_shut: bool,
    pub periphery: bool,
    pub outboard: bool,
    pub recess: Value,
    pub kind: Option<String>,
    pub casing: bool,
}

pub struct Recess {
    pub name: String,
    pub sma: Option<f64>,
    pub length: Option<f64>,
    pub breadth: Option<f64>,
    pub freeboards: Vec<f64>,
}

impl Recess {
    /// F_R of formula (5).
    fn fr(&self) -> Result<f64, String> {
        match self.freeboards[..] {
            [fa, fs, ff] => Ok((fa + 2.0 * fs + ff) / 4.0),
            _ => Err(format!("recess {:?}: give 'freeboards': [F_A, F_S, F_F] (m)", self.name)),
        }
    }
}

pub struct Inputs {
    pub part: u8,
    pub option: u8,
    pub crew_limit: f64,
    pub conditions: Map<String, Value>,
    pub crew_area: Value,
    pub openings: Vec<Opening>,
    pub windage: Vec<(f64, f64)>,
    pub hull_windage: bool,
    pub recesses: Vec<Recess>,
    pub sail_area: f64,
    pub length: Option<f64>,
    pub beam: Option<f64>,
    pub categories: String,
    pub sail_centre_z: Option<f64>,
    pub standard_sail_area: Option<f64>,
    pub standard_sail_centre_z: Option<f64>,
    pub h_lp: Option<f64>,
    pub alternative_b: bool,
    pub fdf_bonus: bool,
}

const KEYS: [&str; 19] = ["option", "crew_limit", "conditions", "crew_area", "openings", "windage", "hull_windage",
                          "recesses", "sail_area", "length", "beam", "categories", "part", "sail_centre_z",
                          "standard_sail_area", "standard_sail_centre_z", "h_lp", "alternative_b", "fdf_bonus"];

fn point(v: &Value) -> Option<V3> {
    let a = v.as_array()?;
    if a.len() != 3 {
        return None;
    }
    Some([a[0].as_f64()?, a[1].as_f64()?, a[2].as_f64()?])
}

impl Inputs {
    /// The `iso12217` object (or the object that holds it), as `IsoInputs.from_json`.
    pub fn from_json(v: &Value) -> Result<Inputs, String> {
        let d = if v["iso12217"].is_object() { &v["iso12217"] } else { v };
        let m = d.as_object().ok_or("the ISO 12217 inputs must be a JSON object")?;
        if let Some(k) = m.keys().find(|k| !KEYS.contains(&k.as_str())) {
            return Err(format!("unknown key {k:?} in the ISO 12217 inputs"));
        }
        let b = |k: &str| d[k].as_bool().unwrap_or(false);
        let f = |k: &str| d[k].as_f64();
        let part = d["part"].as_u64().unwrap_or(1) as u8;
        if part != 1 && part != 2 {
            return Err(format!("part {part}: Shipshape has ISO 12217-1 and -2"));
        }
        let option = d["option"].as_u64().ok_or("give 'option' (Table 2)")? as u8;
        let allowed = option_categories(part, option)
            .ok_or_else(|| format!("option {option}: Table 2 of part {part} has options 1 to {}", if part == 1 { 6 } else { 7 }))?;
        if part == 2 && ![1, 2, 5, 6].contains(&option) {
            return Err(format!("option {option} of ISO 12217-2: its main tests are physical tests (knockdown, flotation, \
                                capsize recovery); Shipshape calculates options 1, 2, 5 and 6"));
        }
        let categories = match d["categories"].as_str().filter(|s| !s.is_empty()) {
            Some(c) => {
                let bad: String = c.chars().filter(|x| !allowed.contains(*x)).collect();
                if !bad.is_empty() {
                    return Err(format!("option {option} can give categories {allowed}, not {bad}"));
                }
                c.to_string()
            }
            None => allowed.to_string(),
        };
        let mut openings = Vec::new();
        for o in d["openings"].as_array().into_iter().flatten() {
            let name = o["name"].as_str().ok_or("each opening needs a name")?.to_string();
            let p = point(&o["point"]).ok_or_else(|| format!("opening {name:?}: give 'point': [x, y, z] (m)"))?;
            openings.push(Opening {
                point: p, area: o["area"].as_f64().unwrap_or(0.0), keep_shut: o["keep_shut"].as_bool().unwrap_or(false),
                periphery: o["periphery"].as_bool().unwrap_or(false), outboard: o["outboard"].as_bool().unwrap_or(false),
                recess: o["recess"].clone(), kind: o["kind"].as_str().map(String::from),
                casing: o["casing"].as_bool().unwrap_or(false), name,
            });
        }
        let mut recesses = Vec::new();
        for r in d["recesses"].as_array().into_iter().flatten() {
            recesses.push(Recess {
                name: r["name"].as_str().ok_or("each recess needs a name")?.to_string(),
                sma: r["sma"].as_f64(), length: r["length"].as_f64(), breadth: r["breadth"].as_f64(),
                freeboards: r["freeboards"].as_array().into_iter().flatten().filter_map(Value::as_f64).collect(),
            });
        }
        let mut windage = Vec::new();
        for w in d["windage"].as_array().into_iter().flatten() {
            windage.push((w["area"].as_f64().ok_or("each windage item needs 'area' (m²)")?,
                          w["z"].as_f64().ok_or("each windage item needs 'z' (m)")?));
        }
        Ok(Inputs {
            part, option,
            crew_limit: d["crew_limit"].as_f64().ok_or("give 'crew_limit' (CL)")?,
            conditions: d["conditions"].as_object().cloned().ok_or("give 'conditions'")?,
            crew_area: d["crew_area"].clone(),
            openings, windage, recesses,
            hull_windage: d["hull_windage"].as_bool().unwrap_or(true),
            sail_area: f("sail_area").unwrap_or(0.0),
            length: f("length"), beam: f("beam"), categories,
            sail_centre_z: f("sail_centre_z"), standard_sail_area: f("standard_sail_area"),
            standard_sail_centre_z: f("standard_sail_centre_z"), h_lp: f("h_lp"),
            alternative_b: b("alternative_b"), fdf_bonus: b("fdf_bonus"),
        })
    }

    fn condition(&self, key: &str) -> Result<&str, String> {
        self.conditions.get(key).and_then(Value::as_str).ok_or_else(|| format!("iso12217 'conditions' needs {key:?}"))
    }
}

// -- the checks -------------------------------------------------------------------------------------

#[allow(clippy::too_many_arguments)]
fn check(clause: &str, text: &str, value: Option<f64>, limit: Option<f64>, unit: &str, passed: bool, kind: &str,
         condition: &str, detail: &str) -> Value {
    json!({"clause": clause, "text": text, "value": value, "limit": limit, "unit": unit, "passed": passed,
           "kind": kind, "condition": condition, "detail": detail})
}

// -- the separate calculations ----------------------------------------------------------------------

/// φO(R) of 6.2.3 a) and Table 4 (degrees).
pub fn offset_heel_limit(lh: f64) -> f64 {
    11.5 + (24.0 - lh).powi(3) / 520.0
}

/// Table 5 (m), or None where it does not apply.
pub fn freeboard_margin_limit(cat: char, option: u8, lh: f64) -> Option<f64> {
    if cat == 'A' || cat == 'B' || option == 1 || option == 3 {
        return None;
    }
    if option == 2 || option == 4 {
        return Some(if cat == 'C' { (0.014 * lh).max(0.1) } else { 0.010 });
    }
    Some(if cat == 'C' { 0.110 * lh.sqrt() } else { 0.070 * lh.sqrt() })
}

/// hD(R) of Annex A with 6.1.2.2 b) and c) (part 1) or 6.2.2.2 c) (part 2), and the factors.
#[allow(clippy::too_many_arguments)]
pub fn required_height(op: &Opening, cat: char, option: u8, lh: f64, bh: f64, fm: f64, m_ldc: f64, x_aft: f64,
                       half_breadth: f64, a: Option<f64>, part: u8) -> Result<(f64, Value), String> {
    let (x, y) = (op.point[0], op.point[1]);
    let x_fwd = x_aft + lh;
    let xd = (x - x_aft).min(x_fwd - x).max(0.0);
    let xd_fwd = (x_fwd - x).max(0.0);
    let yd = (half_breadth - y.abs()).max(0.0);
    let h1 = lh / 15.0;
    let f1 = if op.periphery { 1.0 } else { (1.0 - xd / lh).max(1.0 - yd / bh) };
    let f2 = match a {
        Some(a) if a < (30.0 * lh).powi(2) => 1.0 + xd_fwd / lh * (a.sqrt() / (75.0 * lh) - 0.4),
        _ => 1.0,
    };
    let f3 = if op.recess.is_null() || op.recess.as_object().is_some_and(|m| m.is_empty()) {
        1.0
    } else if op.recess["quick_draining"].as_bool() == Some(true) {
        0.7
    } else {
        let v = op.recess["volume"].as_f64()
            .ok_or_else(|| format!("opening {:?}: a recess needs 'quick_draining' or 'volume' (m³)", op.name))?;
        (0.7 + (v / (lh * bh * fm)).sqrt()).min(1.2)
    };
    let vd = m_ldc / RHO_ISO;
    let f4 = (10.0 * vd / (lh * bh * bh)).cbrt();
    let f5 = if option == 3 || option == 4 { 0.8 } else { 1.0 };
    let (lo, hi) = table_a1(part, cat, option);
    let mut h = (h1 * f1 * f2 * f3 * f4 * f5).max(lo);
    if let Some(hi) = hi {
        h = h.min(hi);
    }
    if part == 2 {
        let half = if op.casing { 0.5 } else { 1.0 };
        return Ok((h * half, json!({"H1": h1, "F1": f1, "F2": f2, "F3": f3, "F4": f4, "F5": f5, "casing": half,
                                   "xD": xd, "x'D": xd_fwd, "yD": yd, "a": a})));
    }
    let late = option == 3 || option == 4 || option == 6;
    let bow = if late && xd_fwd < lh / 3.0 { 1.0 + 0.15 * (1.0 - xd_fwd / (lh / 3.0)) } else { 1.0 };
    let out = if op.outboard && late { 0.8 } else { 1.0 };
    Ok((h * bow * out, json!({"H1": h1, "F1": f1, "F2": f2, "F3": f3, "F4": f4, "F5": f5, "bow": bow, "outboard": out,
                              "xD": xd, "x'D": xd_fwd, "yD": yd, "a": a})))
}

/// φDA: the heel at which the openings that go under have a combined area of more than
/// `limit_cm2`. `angles` are for the openings that count; areas in mm².
pub fn downflooding_angle_area(angles: &[(f64, f64)], limit_cm2: f64) -> Option<f64> {
    let mut v: Vec<(f64, f64)> = angles.to_vec();
    v.sort_by(|a, b| a.0.total_cmp(&b.0));
    let mut total = 0.0;
    for (phi, area) in v {
        total += area / 100.0;
        if total > limit_cm2 {
            return Some(phi);
        }
    }
    None
}

/// Table 3 of part 1 (options 1 and 3).
pub fn required_downflooding_angle(cat: char, phi_o: f64) -> f64 {
    if cat == 'A' { (phi_o + 25.0).max(30.0) } else { (phi_o + 15.0).max(25.0) }
}

/// B.3.2.4: the crew heeling moment at 0° (N·m).
pub fn crew_moment(crew_limit: f64, breadth: f64, narrow: bool) -> f64 {
    if narrow { 480.0 * crew_limit * breadth } else { 961.0 * crew_limit * (breadth / 2.0 - 0.2) }
}

/// 6.3.2: MW (N·m), the smaller of formulae (2) and (3).
pub fn wind_moment(area: f64, h: Option<f64>, lwl: f64, tm: f64, vw: f64) -> (f64, Value) {
    let mw2 = 0.30 * area * (area / lwl + tm) * vw * vw;
    let mw1 = h.map(|h| 0.53 * area * h * vw * vw);
    let mw = mw1.map_or(mw2, |m| m.min(mw2));
    let formula = if mw1.is_some_and(|m| m <= mw2) { "2" } else { "3" };
    (mw, json!({"MW1": mw1, "MW2": mw2, "formula": formula}))
}

/// φR of formula (4).
pub fn roll_angle(cat: char, vd: f64) -> f64 {
    (if cat == 'A' { 25.0 } else { 20.0 }) + 20.0 / vd
}

fn ups(f: &dyn Fn(f64) -> f64, lo: f64, hi: f64) -> Vec<f64> {
    weather::roots(f, lo, hi).into_iter().filter(|r| r.1 > 0).map(|r| r.0).collect()
}

fn linspace(lo: f64, hi: f64, n: usize) -> Vec<f64> {
    (0..n).map(|i| lo + (hi - lo) * i as f64 / (n - 1) as f64).collect()
}

/// The first largest value of f on the points: (t, f(t)).
fn arg_max(ts: &[f64], f: &dyn Fn(f64) -> f64) -> (f64, f64) {
    let mut best = (ts[0], f(ts[0]));
    for &t in &ts[1..] {
        let v = f(t);
        if v > best.1 {
            best = (t, v);
        }
    }
    best
}

/// 6.5.2 (part 1) or 6.3.2 (part 2): the loss of GM_T (%) and the clause.
pub fn recess_loss(rc: &Recess, lh: f64, bh: f64, m_la: f64, gmt: f64, part: u8) -> Result<(f64, &'static str), String> {
    if let Some(sma) = rc.sma {
        return Ok((102500.0 * sma / (m_la * gmt), if part == 1 { "6.5.2.2" } else { "6.3.2.2" }));
    }
    let (Some(l), Some(b)) = (rc.length, rc.breadth) else {
        return Err(format!("recess {:?}: give 'sma' (m⁴) or 'length' and 'breadth' (m)", rc.name));
    };
    let k = if part == 1 { 270.0 } else { 240.0 };
    Ok((k * (l * b.powi(3) / (lh * bh.powi(3))).powf(0.7), if part == 1 { "6.5.2.4" } else { "6.3.2.4" }))
}

/// Part 2: Table 5 (6.5.1), or 6.5.2 a) for category B (m in kg).
pub fn vanishing_angle_required(cat: char, m: f64, alternative_b: bool) -> f64 {
    match cat {
        'A' => (130.0 - 0.002 * m).max(100.0),
        'B' => (130.0 - 0.005 * m).max(if alternative_b { 75.0 } else { 95.0 }),
        'C' => 90.0,
        _ => 75.0,
    }
}

fn clamp(v: f64, lo: f64, hi: f64) -> f64 {
    v.max(lo).min(hi)
}

fn least(v: &[Option<f64>]) -> Option<f64> {
    v.iter().flatten().copied().reduce(f64::min)
}

/// STIX of ISO 12217-2:2013, 6.6 (formulae 5 to 20), as `iso12217.stix`.
#[allow(clippy::too_many_arguments)]
pub fn stix(lh: f64, lwl: f64, bh: f64, bwl: f64, m: f64, agz: f64, phi_v: f64, gz90: f64, sail_area: f64, h_ce: f64,
            phi_dc: Option<f64>, phi_dh: Option<f64>, phi_da: Option<f64>, gz_dw: Option<f64>, h_ce_lp: Option<f64>,
            fdf_bonus: bool) -> Result<Value, String> {
    let mut raw: Vec<(&str, f64)> = Vec::new();
    let mut f: Vec<(&str, f64)> = Vec::new();
    let fds = (agz / (15.81 * lh.sqrt())).powf(0.3);
    raw.push(("FDS", fds));
    f.push(("FDS", clamp(fds, 0.5, 1.5)));
    let fir = if m < 40000.0 { phi_v / (125.0 - m / 1600.0) } else { phi_v / 100.0 };
    raw.push(("FIR", fir));
    f.push(("FIR", clamp(fir, 0.4, 1.5)));
    let fr = if sail_area > 0.0 && h_ce > 0.0 { gz90 * m / (2.0 * sail_area * h_ce) } else { f64::INFINITY };
    let fkr = if phi_v < 90.0 { 0.5 } else if fr >= 1.5 { 0.875 + 0.0833 * fr } else { 0.5 + 0.333 * fr };
    raw.push(("FKR", fkr));
    f.push(("FKR", clamp(fkr, 0.5, 1.5)));
    let lbs = (2.0 * lwl + lh) / 3.0;
    let fl = (lbs / 11.0).powf(0.2);
    let fdl = (0.6 + 15.0 * m * fl / (lbs.powi(3) * (333.0 - 8.0 * lbs))).sqrt();
    raw.push(("FDL", fdl));
    f.push(("FDL", clamp(fdl, 0.75, 1.25)));
    let fb = 3.3 * bh / (0.03 * m).cbrt();
    let fbd = if fb > 2.20 {
        (13.31 * bwl / (bh * fb.powi(3))).sqrt()
    } else if fb < 1.45 {
        (bwl * fb * fb / (1.682 * bh)).sqrt()
    } else {
        1.118 * (bwl / bh).sqrt()
    };
    raw.push(("FBD", fbd));
    f.push(("FBD", clamp(fbd, 0.75, 1.25)));
    let phi_dw = least(&[phi_dc, phi_dh]);
    let mut vaw = None;
    let fwm = match phi_dw {
        Some(dw) if dw < 90.0 => {
            let (Some(gz), Some(h)) = (gz_dw, h_ce_lp) else {
                return Err("FWM needs GZ at φDW, hCE + hLP and the sail area".into());
            };
            if !(sail_area > 0.0) {
                return Err("FWM needs GZ at φDW, hCE + hLP and the sail area".into());
            }
            let v = ((13.0 * m * gz).max(0.0) / (sail_area * h * dw.to_radians().cos().abs().powf(1.3))).sqrt();
            vaw = Some(v);
            v / 17.0
        }
        _ => 1.0,
    };
    raw.push(("FWM", fwm));
    f.push(("FWM", clamp(fwm, 0.5, 1.0)));
    let phi_df = least(&[phi_dc, phi_dh, phi_da, Some(phi_v)]).unwrap_or(phi_v);
    raw.push(("FDF", phi_df / 90.0));
    let mut fdf = clamp(phi_df / 90.0, 0.5, 1.25);
    if fdf_bonus {
        fdf *= 1.2;
    }
    f.push(("FDF", fdf));
    let prod: f64 = f.iter().map(|x| x.1).product();
    let value = (7.0 + 2.25 * lbs) * prod.sqrt();
    let detail = f.iter().map(|(k, v)| format!("{k} {v:.3}")).collect::<Vec<_>>().join(", ") + &format!(", LBS {lbs:.2} m");
    let obj = |v: &[(&str, f64)]| -> Value { Value::Object(v.iter().map(|(k, x)| (k.to_string(), json!(x))).collect()) };
    Ok(json!({"stix": value, "factors": obj(&f), "raw": obj(&raw), "LBS": lbs, "FL": fl,
              "FR": if fr.is_finite() { json!(fr) } else { Value::Null }, "FB": fb, "phi_dw": phi_dw, "vAW": vaw,
              "phi_df": phi_df, "detail": detail}))
}

/// Part 2, 6.8.3: the heel at which RM + 294 BH cos φ (N·m) is equal to
/// 0.75 vW² A′S (h′CE + hLP) cos^1.3 φ, and the limit (the least of φD and 45°).
pub fn wind_stiffness(rm: &dyn Fn(f64) -> f64, hi: f64, bh: f64, area: f64, h: f64, vw: f64, phi_d: Option<f64>)
                      -> (Option<f64>, f64) {
    let f = |p: f64| {
        let c = p.to_radians().cos();
        rm(p) + 294.0 * bh * c - 0.75 * vw * vw * area * h * c.abs().powf(1.3)
    };
    let lim = phi_d.map_or(45.0, |d| d.min(45.0));
    if f(0.0) >= 0.0 {
        return (Some(0.0), lim);
    }
    (ups(&f, 0.0, hi.min(89.0)).first().copied(), lim)
}

// -- from the design ------------------------------------------------------------------------------

struct Cond {
    disp: f64,
    lcg: f64,
    tcg: f64,
    kg: f64,
}

fn condition(doc: &Value, hull: &Hull, name: &str) -> Result<Cond, PluginError> {
    let r = loading::evaluate(doc, hull, name)?;
    Ok(Cond { disp: num(&r["displacement"]), lcg: num(&r["lcg"]), tcg: num(&r["tcg"]),
              kg: num(&r["kg_fluid"]) })
}

/// The points and their mirror images (name + "~").
fn mirror(ops: &[Opening]) -> Vec<(String, V3)> {
    let mut out: Vec<(String, V3)> = ops.iter().map(|o| (o.name.clone(), o.point)).collect();
    out.extend(ops.iter().map(|o| (format!("{}~", o.name), [o.point[0], -o.point[1], o.point[2]])));
    out
}

fn flood_angle(curve: &stab::GzCurve, name: &str) -> Option<f64> {
    let get = |n: &str| curve.flooding.iter().find(|(k, _)| k == n).and_then(|(_, a)| *a);
    least(&[get(name), get(&format!("{name}~"))])
}

/// The righting moment (kN·m) as a spline of the heel, mirrored to negative heels; lo, hi.
fn rm_spline(curve: &stab::GzCurve, mass_kg: f64) -> Result<(Spline, f64, f64), String> {
    let mut hs: Vec<f64> = curve.points.iter().map(|p| p.heel).collect();
    hs.extend(curve.points.iter().map(|p| -p.heel));
    hs.sort_by(f64::total_cmp);
    hs.dedup();
    let w = mass_kg * G_ISO / 1000.0;
    let gz = |h: f64| curve.points.iter().find(|p| p.heel == h.abs()).map_or(0.0, |p| p.gz);
    let ys: Vec<f64> = hs.iter().map(|&h| if h >= 0.0 { gz(h) } else { -gz(h) } * w).collect();
    Ok((Spline::new(&hs, &ys)?, hs[0], hs[hs.len() - 1]))
}

fn gz_spline(curve: &stab::GzCurve) -> Result<Spline, String> {
    let mut pts: Vec<(f64, f64)> = curve.points.iter().map(|p| (p.heel, p.gz)).collect();
    pts.sort_by(|a, b| a.0.total_cmp(&b.0));
    Spline::new(&pts.iter().map(|p| p.0).collect::<Vec<_>>(), &pts.iter().map(|p| p.1).collect::<Vec<_>>())
}

/// φV: the first heel after the upright at which GZ goes from + to 0 or less.
fn vanishing(curve: &stab::GzCurve) -> Result<Option<f64>, String> {
    let sp = gz_spline(curve)?;
    let mut pts: Vec<(f64, f64)> = curve.points.iter().map(|p| (p.heel, p.gz)).collect();
    pts.sort_by(|a, b| a.0.total_cmp(&b.0));
    for w in pts.windows(2) {
        let (mut a, mut b) = (w[0].0, w[1].0);
        if w[0].1 > 0.0 && 0.0 >= w[1].1 {
            for _ in 0..60 {
                let m = (a + b) / 2.0;
                if sp.at(m) > 0.0 { a = m } else { b = m }
            }
            return Ok(Some((a + b) / 2.0));
        }
    }
    Ok(None)
}

fn height(p: &stab::GzPoint, name: &str) -> f64 {
    num(&p.json["heights"][name])
}

/// Total area and its centre height from (area, z) parts.
fn combine(parts: &[(f64, f64)]) -> (f64, f64) {
    let a: f64 = parts.iter().map(|p| p.0).sum();
    (a, if a > 0.0 { parts.iter().map(|p| p.0 * p.1).sum::<f64>() / a } else { f64::NAN })
}

fn fin(x: f64) -> Option<f64> {
    x.is_finite().then_some(x)
}

/// One condition: equilibrium, GZ, the opening angles, φD, φDA, φV and the windage.
struct Analysed {
    name: String,
    mass: f64,
    gmt: f64,
    curve: stab::GzCurve,
    rm: Spline,
    lo: f64,
    hi: f64,
    phi_d: Option<f64>,
    phi_da: Option<f64>,
    phi_v: Option<f64>,
    alv: f64,
    parts: Vec<(f64, f64)>,
    under_z: Option<f64>,
    h: Option<f64>,
    tm: f64,
    angles: Vec<(String, Option<f64>)>,
    lwl: f64,
    bwl: f64,
    wl_mid: f64,
}

struct Ctx<'a> {
    hull: &'a Hull,
    doc: &'a Value,
    iso: &'a Inputs,
    x_ref: Option<f64>,
    pts: Vec<(String, V3)>,
    lh: f64,
    bh: f64,
    fm: f64,
    x1: f64,
}

fn err(e: String) -> PluginError {
    invalid("data", e)
}

fn analyse(c: &Ctx, name: &str, heels: &[f64], progress: &mut dyn FnMut(f64)) -> Result<(Analysed, Value), PluginError> {
    let r = condition(c.doc, c.hull, name)?;
    let g = [r.lcg, r.tcg, r.kg];
    let fl = stab::equilibrium(c.hull, r.disp, g, c.x_ref, true)?;
    let cv = stab::gz_curve(c.hull, r.disp, g, heels, &c.pts, c.x_ref, true, |f| progress(f))?;
    let (rm, lo, hi) = rm_spline(&cv, r.disp * 1000.0).map_err(err)?;
    let angles: Vec<(String, Option<f64>)> = c.iso.openings.iter().map(|o| (o.name.clone(), flood_angle(&cv, &o.name))).collect();
    let phi_d = least(&angles.iter().map(|a| a.1).collect::<Vec<_>>());
    let lim_cm2 = 1.2 * c.lh * c.bh * c.fm;
    let counted: Vec<(f64, f64)> = c.iso.openings.iter().zip(&angles)
        .filter(|(o, a)| !o.keep_shut && a.1.is_some()).map(|(o, a)| (a.1.unwrap(), o.area)).collect();
    let phi_da = downflooding_angle_area(&counted, lim_cm2);
    let phi_v = vanishing(&cv).map_err(err)?;
    let (ap, fp) = (num(&fl["draft_ap"]), num(&fl["draft_fp"]));
    let l = c.hull.lpp.map_or(c.x1, |v| v * 1e-3);
    let mut parts = c.iso.windage.clone();
    let mut under_z = None;
    if c.iso.hull_windage {
        let (a_up, z_up, _, z_dn) = weather::windage(c.hull, &|x| ap + (fp - ap) * x / l)?;
        parts.push((a_up, if a_up > 0.0 { z_up } else { f64::NAN }));
        under_z = Some(z_dn);
    }
    let (alv, z_alv) = combine(&parts);
    let h = match under_z {
        Some(u) if alv > 0.0 => fin(z_alv - u),
        _ => None,
    };
    let tm = num(&fl["draft"]);
    let wl_mid = (ap + fp) / 2.0;
    let sums = hydro::upright(c.hull, &[wl_mid * 1e3], |_| {})?;
    let (lwl, bwl) = (sums[0].lwl * 1e-3, sums[0].bwl * 1e-3);
    let gmt = num(&fl["gmt"]);
    let summary = json!({
        "name": name, "displacement": r.disp, "kg_fluid": r.kg, "gmt": gmt, "phi_d": phi_d, "phi_da": phi_da,
        "phi_da_area_cm2": lim_cm2, "phi_v": phi_v, "alv": alv, "z_alv": fin(z_alv), "h": h, "tm": tm,
        "lwl": lwl, "bwl": bwl,
        "angles": angles.iter().map(|(k, a)| (k.clone(), json!(a))).collect::<Map<String, Value>>(),
        "gz": cv.points.iter().map(|p| json!({"heel": p.heel, "gz": p.gz})).collect::<Vec<_>>(),
    });
    let a = Analysed { name: name.into(), mass: r.disp * 1000.0, gmt, curve: cv, rm, lo, hi, phi_d, phi_da, phi_v,
                       alv, parts, under_z: under_z.and_then(fin), h, tm, angles, lwl, bwl, wl_mid };
    Ok((a, summary))
}

fn interp(x: f64, xs: &[f64], ys: &[f64]) -> f64 {
    if x <= xs[0] {
        return ys[0];
    }
    for i in 1..xs.len() {
        if x <= xs[i] {
            return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1]);
        }
    }
    ys[ys.len() - 1]
}

/// The heels: 0 to `max` in steps, with 0 (and 90 for part 2, options 1 and 2).
pub fn heel_list(max: f64, step: f64, part: u8, option: u8) -> Vec<f64> {
    let n = (max / step + 1e-9).floor() as usize;
    let mut out: Vec<f64> = (0..=n).map(|i| i as f64 * step).collect();
    if max - out[n] > 1e-9 {
        out.push(max);
    }
    if part == 2 && (option == 1 || option == 2) && max >= 90.0 && !out.iter().any(|h| (h - 90.0).abs() < 1e-9) {
        out.push(90.0);
        out.sort_by(f64::total_cmp);
    }
    out
}

/// The assessment (part 1 or 2) of the design, as `iso12217.assess`.
pub fn assess(hull: &Hull, doc: &Value, iso: &Inputs, heels: &[f64], x_ref: Option<f64>,
              mut progress: impl FnMut(f64, &str)) -> Result<Value, PluginError> {
    let mut warnings: Vec<String> = Vec::new();
    if iso.part == 2 {
        if iso.option <= 2 && (!(iso.sail_area > 0.0) || iso.sail_centre_z.is_none()) {
            return Err(err("STIX needs 'sail_area' (AS) and 'sail_centre_z' (the centre of AS, m above the baseline)".into()));
        }
        if iso.option >= 5 && (!(iso.standard_sail_area.unwrap_or(0.0) > 0.0) || iso.standard_sail_centre_z.is_none()) {
            return Err(err("6.8 needs 'standard_sail_area' (A′S) and 'standard_sail_centre_z'".into()));
        }
    }
    // -- common: LH, BH, deck edge, maximum load -------------------------------------------------
    let fr = hull.frame;
    let whole = host::measure(&hull.bodies)?;
    let ext = |k: usize| whole.iter().map(|b| fr.extent(b.lo, b.hi, k))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let ((x0, x1), (y0, y1)) = (ext(0), ext(1));
    let (x0, x1, y0, y1) = (x0 * 1e-3, x1 * 1e-3, y0 * 1e-3, y1 * 1e-3);
    let lh = iso.length.unwrap_or(x1 - x0);
    let bh = iso.beam.unwrap_or(y1 - y0);
    if iso.part == 1 && !(6.0..=24.0).contains(&lh) {
        warnings.push(format!("LH = {lh:.2} m: ISO 12217-1 is for boats of 6 m to 24 m hull length (clause 1)"));
    }
    if iso.part == 2 && lh < 6.0 {
        warnings.push(format!("LH = {lh:.2} m: ISO 12217-2 is for boats of 6 m hull length and more (clause 1)"));
    }
    let mut needed = vec!["maximum_load", "loaded_arrival", "minimum_operating"];
    if iso.part == 1 {
        needed.push("offset_load");
    } else if iso.option >= 5 {
        needed.push("wind_stiffness");
    }
    for k in &needed {
        iso.condition(k).map_err(err)?;
    }
    let cats: Vec<char> = iso.categories.chars().collect();

    progress(0.0, "deck edge");
    let deck = weather::deck_edge(hull)?;
    let mut port: Vec<V3> = deck.iter().filter(|(k, _)| k.starts_with("deck_p")).map(|(_, v)| *v).collect();
    port.sort_by(|a, b| a[0].total_cmp(&b[0]));
    if port.is_empty() {
        return Err(invalid("hull", "no deck edge: the hull has no sections"));
    }
    let deck_x: Vec<f64> = port.iter().map(|v| v[0]).collect();
    let deck_y: Vec<f64> = port.iter().map(|v| v[1]).collect();
    let deck_zs: Vec<f64> = port.iter().map(|v| v[2]).collect();
    let pts = mirror(&iso.openings);

    progress(0.1, "maximum load");
    let ml_name = iso.condition("maximum_load").map_err(err)?;
    let ml = condition(doc, hull, ml_name)?;
    let m_ldc = ml.disp * 1000.0;
    let g_ml = [ml.lcg, ml.tcg, ml.kg];
    let fl_ml = stab::equilibrium(hull, ml.disp, g_ml, x_ref, true)?;
    let xm = (x0 + x1) / 2.0;
    let mut probe = pts.clone();
    probe.push(("_deck_mid".into(), [xm, 0.0, interp(xm, &deck_x, &deck_zs)]));
    let c0 = stab::gz_curve(hull, ml.disp, g_ml, &[num(&fl_ml["heel"])], &probe, x_ref, true, |_| {})?;
    let p0 = &c0.points[0];
    let fm = height(p0, "_deck_mid");
    let d_mean = (num(&fl_ml["draft_ap"]) + num(&fl_ml["draft_fp"])) / 2.0;
    let lwl = hydro::upright(hull, &[d_mean * 1e3], |_| {})?[0].lwl * 1e-3;
    if ml.tcg.abs() > 1e-6 {
        warnings.push("TCG ≠ 0: the boat is taken as symmetric (an opening is checked on both sides)".into());
    }

    // -- 6.1.2 / 6.2.2 downflooding height --------------------------------------------------------
    let hd: Vec<f64> = iso.openings.iter()
        .map(|o| height(p0, &o.name).min(height(p0, &format!("{}~", o.name)))).collect();
    let mut open_rows: Vec<Value> = Vec::new();
    let mut checks_by_cat: Vec<Vec<Value>> = vec![Vec::new(); cats.len()];
    let clause_h = if iso.part == 1 { "6.1.2" } else { "6.2.2" };
    for (i, op) in iso.openings.iter().enumerate() {
        let below: Vec<usize> = (0..hd.len()).filter(|&j| hd[j] <= hd[i] + 1e-9).collect();
        let a = if below.iter().all(|&j| iso.openings[j].area > 0.0) {
            Some(below.iter().map(|&j| iso.openings[j].area).sum::<f64>())
        } else {
            None
        };
        let mut req = Map::new();
        for (ci, &cat) in cats.iter().enumerate() {
            let (h, mut fac) = required_height(op, cat, iso.option, lh, bh, fm, m_ldc, x0,
                                               interp(op.point[0], &deck_x, &deck_y), a, iso.part).map_err(err)?;
            fac["height"] = json!(h);
            req.insert(cat.to_string(), fac);
            checks_by_cat[ci].push(check(clause_h, &format!("Downflooding height, {}", op.name), Some(hd[i]), Some(h), "m",
                                         hd[i] >= h, "min", ml_name,
                                         &format!("Annex A{}", if a.is_none() { ", F2 = 1 (no area)" } else { "" })));
        }
        open_rows.push(json!({"name": op.name, "height": hd[i], "area": op.area, "required": req}));
    }
    let ctx = Ctx { hull, doc, iso, x_ref, pts: pts.clone(), lh, bh, fm, x1 };
    let mut conditions = Map::new();
    let mut offset = Vec::new();
    let mut cond: Vec<(String, Analysed)> = Vec::new();

    if iso.part == 1 {
        conditions.insert("maximum_load".into(), json!({"name": ml_name, "displacement": ml.disp, "kg_fluid": ml.kg,
                                                       "gmt": fl_ml["gmt"], "draft_ap": fl_ml["draft_ap"],
                                                       "draft_fp": fl_ml["draft_fp"]}));
        // -- 6.2 offset-load test (simplified) -----------------------------------------------------
        let ca = &iso.crew_area;
        for k in ["x", "breadth", "z"] {
            if ca[k].is_null() {
                return Err(err(format!("iso12217 'crew_area' needs {k:?} (B.3.2)")));
            }
        }
        let ol = condition(doc, hull, iso.condition("offset_load").map_err(err)?)?;
        let m_crew = iso.crew_limit * CREW_TEST / 1000.0;
        let m0 = crew_moment(iso.crew_limit, num(&ca["breadth"]), ca["narrow_side_decks"].as_bool().unwrap_or(false)) / 1000.0;
        let (xa, xf) = (num(&ca["x"][0]), num(&ca["x"][1]));
        for (k, (lc, frac)) in [("LC1", 0.75), ("LC2", 0.25)].into_iter().enumerate() {
            let disp = ol.disp + m_crew;
            let xc = xa + frac * (xf - xa);
            let lcg = (ol.disp * ol.lcg + m_crew * xc) / disp;
            let tcg = ol.disp * ol.tcg / disp;
            let kg = (ol.disp * ol.kg + m_crew * num(&ca["z"])) / disp;
            let cv = stab::gz_curve(hull, disp, [lcg, tcg, kg], heels, &pts, x_ref, true,
                                    |f| progress(0.15 + 0.15 * (k as f64 + f), &format!("offset-load test {lc}")))?;
            let (rm, _, hi) = rm_spline(&cv, disp * 1000.0).map_err(err)?;
            let phi_d = least(&iso.openings.iter().map(|o| flood_angle(&cv, &o.name)).collect::<Vec<_>>());
            let f = |p: f64| rm.at(p) - m0 * p.to_radians().cos();
            let phi_o = ups(&f, 0.0, hi).first().copied();
            let top = phi_d.map_or(hi, |d| d.min(hi));
            let (phi_max, rm_max) = arg_max(&linspace(0.0, top, 801), &|t| rm.at(t));
            let (mut margin, mut opening) = (None, None);
            if let (Some(po), false) = (phi_o, pts.is_empty()) {
                let hs: Vec<f64> = cv.points.iter().map(|p| p.heel).collect();
                for (n, _) in &pts {
                    let s = Spline::new(&hs, &cv.points.iter().map(|p| height(p, n)).collect::<Vec<_>>()).map_err(err)?;
                    let v = s.at(po);
                    if margin.is_none_or(|m| v < m) {
                        margin = Some(v);
                        opening = Some(n.clone());
                    }
                }
            }
            offset.push(json!({"name": lc, "phi_o": phi_o, "heeling_moment": m0,
                               "heeling_at_phi_o": phi_o.map(|p| m0 * p.to_radians().cos()), "rm_max": rm_max,
                               "phi_rm_max": phi_max, "phi_d": phi_d, "margin": margin, "margin_opening": opening}));
            conditions.insert(format!("offset_{lc}"), json!({"displacement": disp, "lcg": lcg, "kg_fluid": kg, "crew_x": xc,
                "gz": cv.points.iter().map(|p| json!({"heel": p.heel, "gz": p.gz})).collect::<Vec<_>>()}));
        }
    } else {
        conditions.insert("maximum_load".into(), json!({"name": ml_name, "displacement": ml.disp, "gmt": fl_ml["gmt"]}));
    }

    // -- the conditions --------------------------------------------------------------------------------
    let mut keys = vec!["minimum_operating", "loaded_arrival"];
    if iso.part == 2 && iso.option >= 5 {
        keys.push("wind_stiffness");
    }
    let (start, span) = if iso.part == 1 { (0.45, 0.45) } else { (0.15, 0.75) };
    for (k, key) in keys.iter().enumerate() {
        let label = key.replace('_', " ");
        let hs: Vec<f64> = if *key == "wind_stiffness" { heels.iter().copied().filter(|h| *h <= 90.0).collect() } else { heels.to_vec() };
        let n = keys.len() as f64;
        let (cd, mut summary) = analyse(&ctx, iso.condition(key).map_err(err)?, &hs,
                                        &mut |f| progress(start + span * (k as f64 + f) / n, &label))?;
        if iso.part == 1 && !(cd.alv > 0.0) {
            warnings.push(format!("{}: no windage area (give 'windage' items or use the hull's)", cd.name));
        }
        if iso.part == 2 {
            let under = match iso.h_lp {
                Some(h) => h,
                None => cd.wl_mid - cd.under_z.ok_or_else(|| err("hLP needs the hull's profile ('hull_windage': true) or 'h_lp'".into()))?,
            };
            summary["h_lp"] = json!(under);
            if *key != "wind_stiffness" {
                let top_h = heels[heels.len() - 1];
                let gz = gz_spline(&cd.curve).map_err(err)?;
                let top = cd.phi_v.unwrap_or(top_h);
                if cd.phi_v.is_none() {
                    warnings.push(format!("{}: GZ is positive to {top_h}°; φV and AGZ use {top_h}°", cd.name));
                }
                let agz = gz.integral(0.0, top);
                let pick = |kind: &str| least(&iso.openings.iter().zip(&cd.angles)
                    .filter(|(o, _)| o.kind.as_deref() == Some(kind)).map(|(_, a)| a.1).collect::<Vec<_>>());
                let (phi_dh, phi_dc) = (pick("hatch"), pick("cockpit"));
                let phi_dw = least(&[phi_dc, phi_dh]);
                let sz = iso.sail_centre_z.unwrap_or(0.0);
                let h_ce = sz - cd.wl_mid;
                let mut parts = cd.parts.clone();
                parts.push((iso.sail_area, sz));
                let (_, above_z) = combine(&parts);
                let h_ce_lp = above_z - (cd.wl_mid - under);
                let gz_dw = phi_dw.filter(|d| *d < 90.0).map(|d| gz.at(d));
                let st = stix(lh, cd.lwl, bh, cd.bwl, cd.mass, agz, top, gz.at(90.0), iso.sail_area, h_ce, phi_dc, phi_dh,
                              cd.phi_da, gz_dw, fin(h_ce_lp), iso.fdf_bonus).map_err(err)?;
                for (k2, v) in [("agz", json!(agz)), ("phi_dc", json!(phi_dc)), ("phi_dh", json!(phi_dh)),
                                ("gz90", json!(gz.at(90.0))), ("h_ce", json!(h_ce)), ("h_ce_lp", json!(fin(h_ce_lp))),
                                ("stix", st)] {
                    summary[k2] = v;
                }
            }
        }
        conditions.insert(key.to_string(), summary);
        cond.push((key.to_string(), cd));
    }
    let get = |k: &str| cond.iter().find(|c| c.0 == k).map(|c| &c.1).expect("analysed");

    // -- each category -----------------------------------------------------------------------------
    let mut results = Vec::new();
    progress(0.92, "checks");
    for (ci, &cat) in cats.iter().enumerate() {
        let mut checks = Vec::new();
        if iso.part == 1 {
            let lim = 0.07 * m_ldc.powf(2.0 / 3.0);
            checks.push(check("5.2", "Non-sailing: reference sail area", Some(iso.sail_area), Some(lim), "m²",
                              iso.sail_area < lim, "max", "",
                              "AS < 0.07 m_LDC^(2/3); a sailing boat is assessed by ISO 12217-2"));
        }
        checks.extend(checks_by_cat[ci].iter().cloned());
        if iso.part == 1 {
            part1_checks(&mut checks, &mut conditions, cat, iso, &offset, lh, bh, lwl, &get)?;
        } else {
            part2_checks(&mut checks, &mut conditions, cat, iso, lh, bh, heels, &get)?;
        }
        let passed = checks.iter().all(|c| c["passed"] == true);
        results.push(json!({"category": cat.to_string(), "passed": passed, "checks": checks}));
    }
    for o in open_rows.iter_mut() {
        let name = o["name"].as_str().unwrap_or_default().to_string();
        let a: Map<String, Value> = cond.iter()
            .map(|(k, cd)| (k.clone(), json!(cd.angles.iter().find(|x| x.0 == name).and_then(|x| x.1)))).collect();
        o["angles"] = Value::Object(a);
    }
    let best = results.iter().filter(|r| r["passed"] == true).filter_map(|r| r["category"].as_str()).min().map(String::from);
    let not_checked: Vec<&str> = if iso.part == 1 { NOT_CHECKED.to_vec() } else { NOT_CHECKED_2.to_vec() };
    Ok(json!({
        "standard": if iso.part == 1 { "ISO 12217-1:2015" } else { "ISO 12217-2:2013" }, "option": iso.option,
        "category": best, "lh": lh, "bh": bh, "fm": fm, "lwl": lwl, "m_ldc": m_ldc, "categories": results,
        "offset_load": offset, "conditions": conditions,
        "openings": open_rows, "warnings": warnings, "not_checked": not_checked,
    }))
}

#[allow(clippy::too_many_arguments)]
fn part1_checks<'a>(checks: &mut Vec<Value>, conditions: &mut Map<String, Value>, cat: char, iso: &Inputs,
                    offset: &[Value], lh: f64, bh: f64, lwl: f64, get: &dyn Fn(&str) -> &'a Analysed)
                    -> Result<(), PluginError> {
    let phi_o_lim = offset_heel_limit(lh);
    // 6.2
    for o in offset {
        let cn = format!("offset-load {}", o["name"].as_str().unwrap_or_default());
        let Some(phi_o) = o["phi_o"].as_f64() else {
            checks.push(check("6.2", "Offset-load heel φO", None, Some(phi_o_lim), "°", false, "max", &cn,
                              "the crew moment is more than the righting moment at all heels"));
            continue;
        };
        let enclosed = iso.option == 1 || iso.option == 2;
        if !(cat == 'D' && !enclosed) {
            checks.push(check("6.2.3 a)", "Offset-load heel φO", Some(phi_o), Some(phi_o_lim), "°", phi_o <= phi_o_lim, "max",
                              &cn, &format!("crew moment {:.3} kN·m at 0°", num(&o["heeling_moment"]))));
        }
        let (rm_max, at) = (num(&o["rm_max"]), num(&o["heeling_at_phi_o"]));
        let detail = format!("at {:.1}°{}", num(&o["phi_rm_max"]),
                             o["phi_d"].as_f64().map(|d| format!(", φD {d:.1}°")).unwrap_or_default());
        checks.push(check("B.3.2.5", "Largest righting moment up to φD", Some(rm_max), Some(at), "kN·m", rm_max > at, "min",
                          &cn, &detail));
        if let Some(need) = freeboard_margin_limit(cat, iso.option, lh) {
            match o["margin"].as_f64() {
                None => checks.push(check("6.2.3 b)", "Freeboard margin at φO", None, Some(need), "m", false, "min", &cn,
                                          "no openings: give the openings and the gunwale points")),
                Some(m) => checks.push(check("6.2.3 b)", "Freeboard margin at φO", Some(m), Some(need), "m", m >= need, "min",
                                             &cn, &format!("to {}", o["margin_opening"].as_str().unwrap_or_default()
                                                                     .trim_end_matches('~')))),
            }
        }
    }
    let phis: Vec<Option<f64>> = offset.iter().map(|o| o["phi_o"].as_f64()).collect();
    let phi_o = if phis.iter().all(Option::is_some) { phis.iter().flatten().copied().reduce(f64::max) } else { None };
    // 6.1.3
    if iso.option == 1 || iso.option == 3 {
        if let Some(phi_o) = phi_o {
            for key in ["minimum_operating", "loaded_arrival"] {
                let cd = get(key);
                let need = required_downflooding_angle(cat, phi_o);
                let v = cd.phi_da;
                checks.push(check("6.1.3", "Downflooding angle φDA", v, Some(need), "°", v.is_none_or(|v| v > need), "min",
                                  &cd.name, &if v.is_none() { "no openings of that area go under".into() }
                                            else { format!("φO {phi_o:.2}°") }));
            }
        }
    }
    // 6.3
    if cat == 'A' || cat == 'B' {
        for key in ["minimum_operating", "loaded_arrival"] {
            let cd = get(key);
            let alv = cd.alv.max(0.5 * lh * bh);
            let (mw, info) = wind_moment(alv, cd.h, lwl, cd.tm, wind(cat));
            let mw = mw / 1000.0;
            let vd = cd.mass / RHO_ISO;
            let phi_r = roll_angle(cat, vd);
            let f = |p: f64| cd.rm.at(p) - mw;
            let roots = weather::roots(&f, 0.0, cd.hi);
            let phi_e = roots.iter().find(|r| r.1 > 0).map(|r| r.0);
            let phi_2 = phi_e.and_then(|e| roots.iter().find(|r| r.1 < 0 && r.0 > e).map(|r| r.0));
            let (a1, a2, phi_a2) = match phi_e {
                None => (f64::INFINITY, 0.0, None),
                Some(e) => {
                    let start = e - phi_r;
                    if start < cd.lo {
                        return Err(invalid("heel_max_deg", format!("area A1 needs the righting moment curve from {start:.1}°; \
                                                                    it starts at {:.1}°", cd.lo)));
                    }
                    let pa2 = least(&[Some(50.0), cd.phi_da, phi_2]).unwrap();
                    let a1 = mw * phi_r - cd.rm.integral(start, e);
                    let a2 = if pa2 > e { cd.rm.integral(e, pa2) - mw * (pa2 - e) } else { 0.0 };
                    (a1, a2, Some(pa2))
                }
            };
            let lim = least(&[Some(50.0), cd.phi_da, cd.phi_v]).unwrap();
            let (phi_gz_max, rm_max) = arg_max(&linspace(0.0, lim, 1001), &|t| cd.rm.at(t));
            let w = cd.mass * G_ISO / 1000.0;
            let (rm_30, gz_max, gz_30) = (cd.rm.at(30.0), rm_max / w, cd.rm.at(30.0) / w);
            let mut ww = json!({"mw": mw, "phi_r": phi_r, "phi_e": phi_e, "phi_2": phi_2, "phi_a2": phi_a2,
                                "a1": fin(a1), "a2": a2, "phi_gz_max": phi_gz_max, "rm_max": rm_max, "gz_max": gz_max,
                                "rm_30": rm_30, "gz_30": gz_30, "limit_angle": lim, "a_lv_used": alv});
            for (k, v) in info.as_object().unwrap() {
                ww[k] = v.clone();
            }
            conditions[key]["waves_wind"][cat.to_string()] = ww;
            let detail = format!("MW {mw:.3} kN·m, φR {phi_r:.2}°, φe {}{}",
                                 phi_e.map_or("none (capsize)".into(), |e| format!("{e:.2}°")),
                                 phi_a2.map(|p| format!(", φA2 {p:.2}°")).unwrap_or_default());
            checks.push(check("6.3.2", "Area A2 (more than A1)", Some(a2), fin(a1), "kN·m·°", a2 > a1, "min", &cd.name, &detail));
            if phi_gz_max >= 30.0 {
                let need = if cat == 'A' { 25.0 } else { 7.0 };
                checks.push(check("6.3.3 a)", "Righting moment at 30°", Some(rm_30), Some(need), "kN·m", rm_30 >= need, "min",
                                  &cd.name, &format!("maximum at {phi_gz_max:.1}°")));
                checks.push(check("6.3.3 a)", "Righting lever at 30°", Some(gz_30), Some(0.2), "m", gz_30 >= 0.2, "min",
                                  &cd.name, ""));
            } else {
                let phi = phi_gz_max.max(1e-6);
                let need = (if cat == 'A' { 750.0 } else { 210.0 }) / phi;
                checks.push(check("6.3.3 b)", "Maximum righting moment", Some(rm_max), Some(need), "kN·m", rm_max >= need, "min",
                                  &cd.name, &format!("at {phi_gz_max:.1}° (less than 30°)")));
                checks.push(check("6.3.3 b)", "Maximum righting lever", Some(gz_max), Some(6.0 / phi), "m", gz_max >= 6.0 / phi,
                                  "min", &cd.name, ""));
            }
        }
    }
    // 6.4
    if (cat == 'C' || cat == 'D') && [2, 4, 5, 6].contains(&iso.option) && get("minimum_operating").alv >= 0.5 * lh * bh {
        for key in ["minimum_operating", "loaded_arrival"] {
            let cd = get(key);
            let (mw, info) = wind_moment(cd.alv, cd.h, lwl, cd.tm, wind(cat));
            let mw = mw / 1000.0;
            let phi_w = ups(&|p| cd.rm.at(p) - mw, 0.0, cd.hi).first().copied();
            let mut wh = json!({"mw": mw, "phi_w": phi_w});
            for (k, v) in info.as_object().unwrap() {
                wh[k] = v.clone();
            }
            conditions[key]["wind_heel"][cat.to_string()] = wh;
            let lim = 0.7 * phi_o_lim;
            checks.push(check("6.4.3", "Wind heel φW (less than 70 % of φO(R))", phi_w, Some(lim), "°",
                              phi_w.is_some_and(|p| p < lim), "max", &cd.name,
                              &format!("MW {mw:.3} kN·m (formula {})", info["formula"].as_str().unwrap_or_default())));
            if let Some(d) = cd.phi_d {
                checks.push(check("6.4.3", "Wind heel φW (less than 70 % of φD)", phi_w, Some(0.7 * d), "°",
                                  phi_w.is_some_and(|p| p < 0.7 * d), "max", &cd.name, ""));
            }
        }
    }
    // 6.5.2
    if !iso.recesses.is_empty() && (iso.option == 1 || (iso.option == 2 && cat == 'C')) {
        let cd = get("loaded_arrival");
        for rc in &iso.recesses {
            let (loss, how) = recess_loss(rc, lh, bh, cd.mass, cd.gmt, 1).map_err(err)?;
            let frv = rc.fr().map_err(err)?;
            let lim = recess_k(cat) * frv / lh;
            checks.push(check(how, &format!("Loss of GM, {}", rc.name), Some(loss), Some(lim), "%", loss <= lim, "max", &cd.name,
                              &format!("FR {frv:.3} m, GMT {:.3} m", cd.gmt)));
        }
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
fn part2_checks<'a>(checks: &mut Vec<Value>, conditions: &mut Map<String, Value>, cat: char, iso: &Inputs, lh: f64,
                    bh: f64, heels: &[f64], get: &dyn Fn(&str) -> &'a Analysed) -> Result<(), PluginError> {
    let (mo, la) = (get("minimum_operating"), get("loaded_arrival"));
    let top_h = heels[heels.len() - 1];
    if iso.option <= 2 {
        let need = match cat { 'A' | 'B' => 40.0, 'C' => 35.0, _ => 30.0 };
        for cd in [mo, la] {
            let v = cd.phi_d;
            checks.push(check("6.2.3", "Downflooding angle φD", v, Some(need), "°", v.is_none_or(|v| v > need), "min", &cd.name,
                              if v.is_none() { "no opening goes under" } else { "" }));
        }
        if cat == 'A' || cat == 'B' {
            let agz = num(&conditions["minimum_operating"]["agz"]);
            let e = mo.mass * agz;
            let need = if cat == 'A' { 172000.0 } else { 57000.0 };
            checks.push(check("6.4", "Righting energy m_MO × AGZ", Some(e), Some(need), "kg·m·°", e > need, "min", &mo.name, ""));
        }
        let alt = iso.alternative_b && cat == 'B';
        for cd in [mo, la] {
            let need = vanishing_angle_required(cat, cd.mass, alt);
            let v = cd.phi_v;
            checks.push(check(if alt { "6.5.2 a)" } else { "6.5.1" }, "Angle of vanishing stability φV", Some(v.unwrap_or(top_h)),
                              Some(need), "°", v.is_none_or(|v| v >= need), "min", &cd.name,
                              &if v.is_some() { String::new() } else { format!("GZ > 0 to {top_h}°") }));
        }
        for (key, cd) in [("minimum_operating", mo), ("loaded_arrival", la)] {
            let st = &conditions[key]["stix"];
            let need = match cat { 'A' => 32.0, 'B' => 23.0, 'C' => 14.0, _ => 5.0 };
            let v = num(&st["stix"]);
            checks.push(check("6.6", "STIX", Some(v), Some(need), "-", v > need, "min", &cd.name,
                              st["detail"].as_str().unwrap_or_default()));
        }
    }
    let recess_applies = (cat == 'B' && iso.alternative_b && la.phi_v.is_some_and(|v| v < 90.0))
        || (iso.option >= 5 && cat == 'C');
    if !iso.recesses.is_empty() && recess_applies {
        for rc in &iso.recesses {
            let (loss, how) = recess_loss(rc, lh, bh, la.mass, la.gmt, 2).map_err(err)?;
            let frv = rc.fr().map_err(err)?;
            let lim = recess_k(cat) * frv / lh;
            checks.push(check(how, &format!("Loss of GM, {}", rc.name), Some(loss), Some(lim), "%", loss <= lim, "max", &la.name,
                              &format!("FR {frv:.3} m, GMT {:.3} m", la.gmt)));
        }
    }
    if iso.option >= 5 {
        let ws = get("wind_stiffness");
        let vw = match (iso.option, cat) { (5, 'C') => 13.0, (5, _) => 8.0, (_, 'C') => 11.0, _ => 6.0 };
        let h_lp = num(&conditions["wind_stiffness"]["h_lp"]);
        let h = iso.standard_sail_centre_z.unwrap_or(0.0) - ws.wl_mid + h_lp;
        let (phi, lim) = wind_stiffness(&|p| ws.rm.at(p) * 1000.0, ws.hi, bh, iso.standard_sail_area.unwrap_or(0.0), h, vw,
                                        ws.phi_d);
        conditions["wind_stiffness"]["stiffness"][cat.to_string()] = json!({"vw": vw, "phi": phi, "limit": lim, "h_ce_lp": h});
        checks.push(check("6.8.3", &format!("Wind stiffness: heel at {vw} m/s"), phi, Some(lim), "°",
                          phi.is_some_and(|p| p < lim), "max", &ws.name, &format!("h′CE + hLP {h:.3} m")));
    }
    Ok(())
}

/// The result as note text: the category, each category's verdict and the checks that fail,
/// and the main values.
pub fn note_text(title: &str, out: &Value) -> String {
    let f = |v: &Value, d: usize| v.as_f64().map(|x| format!("{x:.d$}")).unwrap_or_else(|| "-".into());
    let mut s = format!("{title}: {}, option {}\nLH {} m, BH {} m, FM {} m, LWL {} m, m_LDC {} kg\n",
                        out["standard"].as_str().unwrap_or_default(), out["option"], f(&out["lh"], 2), f(&out["bh"], 2),
                        f(&out["fm"], 3), f(&out["lwl"], 2), f(&out["m_ldc"], 0));
    s.push_str(&format!("Design category: {}\n", out["category"].as_str().unwrap_or("none (no category passes)")));
    for o in out["offset_load"].as_array().into_iter().flatten() {
        s.push_str(&format!("Offset load {}: φO {}°, crew moment {} kN·m\n", o["name"].as_str().unwrap_or_default(),
                            f(&o["phi_o"], 2), f(&o["heeling_moment"], 3)));
    }
    for (k, c) in out["conditions"].as_object().into_iter().flatten() {
        if c["stix"].is_object() {
            s.push_str(&format!("{}: STIX {}, φV {}°, AGZ {} m·°\n", c["name"].as_str().unwrap_or(k), f(&c["stix"]["stix"], 1),
                                f(&c["phi_v"], 1), f(&c["agz"], 1)));
        }
    }
    for r in out["categories"].as_array().into_iter().flatten() {
        let checks = r["checks"].as_array().cloned().unwrap_or_default();
        let bad: Vec<&Value> = checks.iter().filter(|c| c["passed"] != true).collect();
        s.push_str(&format!("Category {}: {} ({} checks, {} fail)\n", r["category"].as_str().unwrap_or_default(),
                            if r["passed"] == true { "PASS" } else { "FAIL" }, checks.len(), bad.len()));
        for c in bad {
            s.push_str(&format!("  {} {}: {} ({} {}) {}  {}\n", c["clause"].as_str().unwrap_or_default(),
                                c["text"].as_str().unwrap_or_default(), f(&c["value"], 3), c["kind"].as_str().unwrap_or_default(),
                                f(&c["limit"], 3), c["unit"].as_str().unwrap_or_default(), c["condition"].as_str().unwrap_or_default()));
        }
    }
    for w in out["warnings"].as_array().into_iter().flatten() {
        s.push_str(&format!("Warning: {}\n", w.as_str().unwrap_or_default()));
    }
    s.push_str(&format!("Not checked: {} items (see the result). The calculation does not replace the physical tests \
                         and the declaration of the builder.", out["not_checked"].as_array().map_or(0, Vec::len)));
    s
}
