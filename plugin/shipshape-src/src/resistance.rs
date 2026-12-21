//! Calm-water resistance (spec RP-01 to RP-04, phase 5 step R2), as `shipshape.resistance`.
//!
//! - `holtrop_mennen`: ITTC-1957 and the resistance components of Holtrop and Mennen (1982).
//! - `measure`: the inputs, measured on the B-rep at a draft: the upright hydrostatics (`hydro`),
//!   the ends of the waterline, the immersed transom area AT, the bulb area ABT and its height hB,
//!   the appendage wetted area SAPP and the half-angle of entrance iE.
//!
//! As in `hydro`, the hull is cut at midship first and there are no R-03 retries (a failed host
//! command fails the run). Lengths in the model are mm; results are SI with the keys of the
//! Python results.

use serde_json::{Value, json};

use crate::PluginError;
use crate::frame::{dot, scale};
use crate::host::{self, Body};
use crate::hydro::{self, Hull, ON_PLANE};

pub const G: f64 = 9.81;
pub const KNOT: f64 = 1852.0 / 3600.0;
pub const NU_SEAWATER_15C: f64 = 1.18831e-6;
pub const NU_FRESHWATER_15C: f64 = 1.13902e-6;
/// Above this Froude number the 1982 wave resistance formula is outside its data.
pub const FN_MAX: f64 = 0.45;
/// Above this Froude number a hull is near the resistance hump (`resistance.FN_HUMP`).
pub const FN_HUMP: f64 = 0.5;
/// The envelope of the Holtrop-Mennen limits table (`resistance.HOLTROP_RANGE`, docs/validity.md).
const HOLTROP_RANGE: [(&str, f64, f64); 3] = [("Cp", 0.55, 0.85), ("L/B", 3.9, 9.5), ("B/T", 2.1, 4.0)];
/// The usual highest 1+k1 of ships (`resistance.K1_MAX`).
pub const K1_MAX: f64 = 1.5;
/// Below this Reynolds number the flow can be laminar (`resistance.RN_LAMINAR`).
pub const RN_LAMINAR: f64 = 1e6;
/// The iE fit: half-breadths at these parts of LWL aft of FP.
pub const IE_FIT: [f64; 5] = [0.01, 0.02, 0.03, 0.04, 0.05];
/// Bisection tolerance (mm) of the half-breadths, as `offsets.offsets`.
const HB_TOL: f64 = 0.05;

/// Cstern of the 1982 paper.
pub fn cstern(name: &str) -> Option<f64> {
    match name {
        "pram" => Some(-25.0),
        "v" => Some(-10.0),
        "normal" => Some(0.0),
        "u" => Some(10.0),
        _ => None,
    }
}

pub fn viscosity(density_t_m3: f64) -> f64 {
    if density_t_m3 >= 1.01 { NU_SEAWATER_15C } else { NU_FRESHWATER_15C }
}

pub fn cf_ittc57(rn: f64) -> f64 {
    0.075 / (rn.log10() - 2.0).powi(2)
}

/// Python's `{:.6g}`, for the messages of `check`.
fn g6(x: f64) -> String {
    if x == 0.0 || !x.is_finite() {
        return if x == 0.0 { "0".into() } else { format!("{x}") };
    }
    let e = x.abs().log10().floor() as i32;
    let t = if (-5..6).contains(&e) {
        let d = (5 - e).max(0) as usize;
        let t = format!("{x:.d$}");
        if t.contains('.') { t.trim_end_matches('0').trim_end_matches('.').to_string() } else { t }
    } else {
        format!("{x:.5e}")
    };
    t
}

/// Stop with a clear message when an input cannot give a valid resistance, as `resistance.check`.
pub fn check(p: &Particulars) -> Result<(), PluginError> {
    for (name, value, unit) in [("L", p.l, "m"), ("B", p.b, "m"), ("T", p.t(), "m"), ("volume", p.volume, "m³")] {
        if !(value > 0.0) {
            return Err(crate::invalid("hull", format!("{name} is {} {unit}: it must be above 0; check the draft and the hull bodies", g6(value))));
        }
    }
    if let Some(s) = p.s {
        if !(s > 0.0) {
            return Err(crate::invalid("hull", format!("S is {} m²: it must be above 0", g6(s))));
        }
    }
    for (name, value) in [("Cm", p.cm), ("Cwp", p.cwp), ("Cb", p.cb())] {
        if !(value > 0.0 && value <= 1.0 + 1e-9) {
            return Err(crate::invalid("hull", format!("{name} is {value:.4}: it must be above 0 and not above 1; check the hull and the draft")));
        }
    }
    if p.tf < 0.0 || p.ta < 0.0 {
        return Err(crate::invalid("hull", format!("the drafts at FP and AP ({:.4} m, {:.4} m) must not be below 0", p.tf, p.ta)));
    }
    if p.at < 0.0 || p.abt < 0.0 || p.sapp < 0.0 {
        return Err(crate::invalid("hull", "AT, ABT and SAPP must not be below 0"));
    }
    Ok(())
}

/// The speed (kn) at a Froude number for a waterline length L (m).
pub fn speed_at_fn(l: f64, fnum: f64) -> f64 {
    fnum * (G * l).sqrt() / KNOT
}

/// A note when Rn is below `RN_LAMINAR`, as `resistance.laminar_note`.
pub fn laminar_note(rn: f64) -> Option<String> {
    (rn > 0.0 && rn < RN_LAMINAR).then(|| format!(
        "Rn {:.2}·10⁶ is below {}·10⁶: the flow can be laminar on a large part of the hull, and ITTC-1957 is for turbulent flow",
        rn / 1e6, RN_LAMINAR / 1e6))
}

/// The notes on the hull form for Holtrop-Mennen, as `resistance.holtrop_hull_notes`.
pub fn holtrop_hull_notes(p: &Particulars) -> Vec<String> {
    let mut notes = range_notes(&[p.cp(), p.l / p.b, p.b / p.t()], &HOLTROP_RANGE, "Holtrop-Mennen");
    let k1 = p.k1();
    if k1 > K1_MAX {
        notes.push(format!("1+k1 = {k1:.3} is above {K1_MAX}, the usual value of ships (T/L = {:.3}): RF(1+k1) is probably too high",
                           p.t() / p.l));
    }
    notes
}

/// The inputs of the method (m, m², m³, degrees, kg/m³), with the keys of `resistance.Particulars`.
#[derive(Clone, Debug)]
pub struct Particulars {
    pub l: f64,
    pub b: f64,
    pub tf: f64,
    pub ta: f64,
    pub volume: f64,
    /// % of L, + forward of 0.5 L
    pub lcb: f64,
    pub cm: f64,
    pub cwp: f64,
    pub s: Option<f64>,
    pub abt: f64,
    pub hb: f64,
    pub at: f64,
    pub sapp: f64,
    pub k2: f64,
    pub cstern: f64,
    pub ie: Option<f64>,
    pub rho: f64,
    pub nu: f64,
    /// % of L, + forward of 0.5 L (DSYHS)
    pub lcf: f64,
    /// Equal demihulls (a multihull): the values above are of one demihull.
    pub hulls: u32,
}

impl Particulars {
    pub fn t(&self) -> f64 {
        (self.tf + self.ta) / 2.0
    }
    pub fn cb(&self) -> f64 {
        self.volume / (self.l * self.b * self.t())
    }
    pub fn cp(&self) -> f64 {
        self.cb() / self.cm
    }
    pub fn lr(&self) -> f64 {
        let cp = self.cp();
        self.l * (1.0 - cp + 0.06 * cp * self.lcb / (4.0 * cp - 1.0))
    }
    pub fn ie_formula(&self) -> f64 {
        let (l, b, cp) = (self.l, self.b, self.cp());
        1.0 + 89.0 * (-(l / b).powf(0.80856) * (1.0 - self.cwp).powf(0.30484)
            * (1.0 - cp - 0.0225 * self.lcb).powf(0.6367)
            * (self.lr() / b).powf(0.34574) * (100.0 * self.volume / l.powi(3)).powf(0.16302)).exp()
    }
    pub fn s_formula(&self) -> f64 {
        let (l, b, t, cm, cb) = (self.l, self.b, self.t(), self.cm, self.cb());
        l * (2.0 * t + b) * cm.sqrt()
            * (0.453 + 0.4425 * cb - 0.2862 * cm - 0.003467 * b / t + 0.3696 * self.cwp)
            + 2.38 * self.abt / cb
    }
    pub fn k1(&self) -> f64 {
        let tl = self.t() / self.l;
        let c12 = if tl > 0.05 {
            tl.powf(0.2228446)
        } else if tl > 0.02 {
            48.20 * (tl - 0.02).powf(2.078) + 0.479948
        } else {
            0.479948
        };
        let c13 = 1.0 + 0.003 * self.cstern;
        let cp = self.cp();
        c13 * (0.93 + c12 * (self.b / self.lr()).powf(0.92497) * (0.95 - cp).powf(-0.521448)
            * (1.0 - cp + 0.0225 * self.lcb).powf(0.6906))
    }

    pub fn to_json(&self) -> Value {
        json!({
            "L": self.l, "B": self.b, "TF": self.tf, "TA": self.ta, "volume": self.volume, "lcb": self.lcb,
            "cm": self.cm, "cwp": self.cwp, "S": self.s, "abt": self.abt, "hb": self.hb, "at": self.at,
            "sapp": self.sapp, "k2": self.k2, "cstern": self.cstern, "ie": self.ie, "rho": self.rho, "nu": self.nu,
            "lcf": self.lcf, "hulls": self.hulls, "T": self.t(), "cb": self.cb(), "cp": self.cp(), "lr": self.lr(), "k1": self.k1(),
            "ie_formula": self.ie_formula(), "s_formula": self.s_formula(),
        })
    }
}

/// The highest Cp of the method: the form factor has (0.95 − Cp) to a negative power.
pub const CP_MAX: f64 = 0.95;

/// The resistance at each speed (kn), with the keys of `resistance.Row` (forces kN, power kW).
pub fn holtrop_mennen(p: &Particulars, speeds_kn: &[f64]) -> Result<Vec<Value>, PluginError> {
    check(p)?;
    if !(p.cp() < CP_MAX) {
        return Err(crate::invalid("hull", format!("Cp is {:.3}: Holtrop-Mennen is for ship forms with Cp below {CP_MAX}", p.cp())));
    }
    let hull_notes = holtrop_hull_notes(p);
    let (l, b, t, tf, v) = (p.l, p.b, p.t(), p.tf, p.volume);
    let (cp, cb, cm) = (p.cp(), p.cb(), p.cm);
    let s = p.s.unwrap_or_else(|| p.s_formula());
    let ie = p.ie.unwrap_or_else(|| p.ie_formula());
    let k1 = p.k1();
    let rho = p.rho;

    let bl = b / l;
    let c7 = if bl < 0.11 { 0.229577 * bl.powf(0.33333) } else if bl < 0.25 { bl } else { 0.5 - 0.0625 * l / b };
    let c1 = 2223105.0 * c7.powf(3.78613) * (t / b).powf(1.07961) * (90.0 - ie).powf(-1.37565);
    let c3 = if p.abt > 0.0 { 0.56 * p.abt.powf(1.5) / (b * t * (0.31 * p.abt.sqrt() + tf - p.hb)) } else { 0.0 };
    let c2 = (-1.89 * c3.sqrt()).exp();
    let c5 = 1.0 - 0.8 * p.at / (b * t * cm);
    let c16 = if cp < 0.8 { 8.07981 * cp - 13.8673 * cp * cp + 6.984388 * cp.powi(3) } else { 1.73014 - 0.7067 * cp };
    let m1 = 0.0140407 * l / t - 1.75254 * v.cbrt() / l - 4.79323 * b / l - c16;
    let r = l.powi(3) / v;
    let c15 = if r < 512.0 { -1.69385 } else if r > 1727.0 { 0.0 } else { -1.69385 + (l / v.cbrt() - 8.0) / 2.36 };
    let lam = if l / b < 12.0 { 1.446 * cp - 0.03 * l / b } else { 1.446 * cp - 0.36 };
    let c4 = (tf / l).min(0.04);
    let ca = 0.006 * (l + 100.0).powf(-0.16) - 0.00205 + 0.003 * (l / 7.5).sqrt() * cb.powi(4) * c2 * (0.04 - c4);

    Ok(speeds_kn.iter().map(|&kn| {
        let vs = kn * KNOT;
        if !(vs > 0.0) {
            return json!({"speed": kn, "v": vs, "fn": 0.0, "rn": 0.0, "cf": 0.0, "k1": k1, "rf": 0.0, "rapp": 0.0,
                          "rw": 0.0, "rb": 0.0, "rtr": 0.0, "ra": 0.0, "rt": 0.0, "pe": 0.0, "ct": 0.0, "notes": hull_notes});
        }
        let q = 0.5 * rho * vs * vs;
        let fnum = vs / (G * l).sqrt();
        let rn = vs * l / p.nu;
        let cf = cf_ittc57(rn);
        let rf = q * s * cf;
        let rapp = q * p.sapp * p.k2 * cf;
        let m2 = c15 * cp * cp * (-0.1 * fnum.powi(-2)).exp();
        let rw = c1 * c2 * c5 * v * rho * G * (m1 * fnum.powf(-0.9) + m2 * (lam * fnum.powi(-2)).cos()).exp();
        let rb = if p.abt > 0.0 {
            let pb = 0.56 * p.abt.sqrt() / (tf - 1.5 * p.hb);
            let fni = vs / (G * (tf - p.hb - 0.25 * p.abt.sqrt()) + 0.15 * vs * vs).sqrt();
            0.11 * (-3.0 * pb.powi(-2)).exp() * fni.powi(3) * p.abt.powf(1.5) * rho * G / (1.0 + fni * fni)
        } else {
            0.0
        };
        let rtr = if p.at > 0.0 {
            let fnt = vs / (2.0 * G * p.at / (b + b * p.cwp)).sqrt();
            q * p.at * if fnt < 5.0 { 0.2 * (1.0 - 0.2 * fnt) } else { 0.0 }
        } else {
            0.0
        };
        let ra = q * s * ca;
        let rt = rf * k1 + rapp + rw + rb + rtr + ra;
        let mut notes = hull_notes.clone();
        if fnum > FN_MAX {
            notes.push(format!("Fn {fnum:.3} is above {FN_MAX}: the 1982 wave resistance formula is outside its data"));
            notes.push(format!("Fn {FN_MAX} is {:.2} kn at this LWL: speeds above it are extrapolated", speed_at_fn(l, FN_MAX)));
        }
        if fnum > FN_HUMP {
            notes.push(format!("Fn {fnum:.3} is above {FN_HUMP}: the resistance hump, trim and sinkage are not in the method; \
                                use planing for a planing form, else a tow test or CFD"));
        }
        notes.extend(laminar_note(rn));
        json!({"speed": kn, "v": vs, "fn": fnum, "rn": rn, "cf": cf, "k1": k1, "rf": rf / 1e3, "rapp": rapp / 1e3,
               "rw": rw / 1e3, "rb": rb / 1e3, "rtr": rtr / 1e3, "ra": ra / 1e3, "rt": rt / 1e3, "pe": rt * vs / 1e3,
               "ct": rt / (q * s), "notes": notes})
    }).collect())
}

// -- other methods (RP-09, RP-10, phase 5 step R4), as `resistance.dsyhs` and `oortmerssen` ---------

pub const DSYHS_FN: [f64; 13] = [0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75];
const DSYHS_A: [[f64; 8]; 13] = [
    [-0.0005, 0.0023, -0.0086, -0.0015, 0.0061, 0.0010, 0.0001, 0.0052],
    [-0.0003, 0.0059, -0.0064, 0.0070, 0.0014, 0.0013, 0.0005, -0.0020],
    [-0.0002, -0.0156, 0.0031, -0.0021, -0.0070, 0.0148, 0.0010, -0.0043],
    [-0.0009, 0.0016, 0.0337, -0.0285, -0.0367, 0.0218, 0.0015, -0.0172],
    [-0.0026, -0.0567, 0.0446, -0.1091, -0.0707, 0.0914, 0.0021, -0.0078],
    [-0.0064, -0.4034, -0.1250, 0.0273, -0.1341, 0.3578, 0.0045, 0.1115],
    [-0.0218, -0.5261, -0.2945, 0.2485, -0.2428, 0.6293, 0.0081, 0.2086],
    [-0.0388, -0.5986, -0.3038, 0.6033, -0.0430, 0.8332, 0.0106, 0.1336],
    [-0.0347, -0.4764, -0.2361, 0.8726, 0.4219, 0.8990, 0.0096, -0.2272],
    [-0.0361, 0.0037, -0.2960, 0.9661, 0.6123, 0.7534, 0.0100, -0.3352],
    [0.0008, 0.3728, -0.3667, 1.3957, 1.0343, 0.3230, 0.0072, -0.4632],
    [0.0108, -0.1238, -0.2026, 1.1282, 1.1836, 0.4973, 0.0038, -0.4477],
    [0.1023, 0.7726, 0.5040, 1.7867, 2.1934, -1.5479, -0.0115, -0.0977],
];
const DSYHS_RANGE: [(&str, f64, f64); 6] = [("Cp", 0.52, 0.60), ("Cm", 0.65, 0.78), ("L/B", 2.73, 5.00),
    ("B/Tc", 2.46, 19.38), ("L/vol^(1/3)", 4.34, 8.50), ("LCB from FP / L", 0.50, 0.56)];
const OORTMERSSEN_D: [[f64; 4]; 12] = [
    [79.32134, 6714.88397, -908.44371, 3012.14549],
    [-0.09287, 19.83000, 2.52704, 2.71437],
    [-0.00209, 2.66997, -0.35794, 0.25521],
    [-246.45896, -19662.02400, 755.18660, -9198.80840],
    [187.13664, 14099.90400, -48.93952, 6886.60416],
    [-1.42893, 137.33613, 9.86873, -159.92694],
    [0.11898, -13.36938, -0.77652, 16.23621],
    [0.15727, -4.49852, 3.79020, -0.82014],
    [-0.00064, 0.02100, -0.01879, 0.00225],
    [-2.52862, 216.44923, -9.24399, 236.37970],
    [0.50619, -35.07602, 1.28571, -44.17820],
    [1.62851, -128.72535, 250.64910, 207.25580],
];
const OORTMERSSEN_RANGE: [(&str, f64, f64); 8] = [("L", 8.0, 80.0), ("volume", 5.0, 3000.0), ("L/B", 3.0, 6.2),
    ("B/T", 1.9, 4.0), ("Cp", 0.50, 0.73), ("Cm", 0.70, 0.97), ("lcb", -7.0, 2.8), ("iE", 10.0, 46.0)];
pub const OORTMERSSEN_CA: f64 = 0.00035;
pub const OORTMERSSEN_FN_MAX: f64 = 0.5;

fn range_notes(values: &[f64], ranges: &[(&str, f64, f64)], method: &str) -> Vec<String> {
    values.iter().zip(ranges).filter(|(v, (_, lo, hi))| !(**v >= lo - 1e-9 && **v <= hi + 1e-9))
        .map(|(v, (k, lo, hi))| format!("{k} = {v:.3} is outside the {method} data ({lo} to {hi})")).collect()
}

fn row_json(kn: f64, vs: f64, fnum: f64, rn: f64, cf: f64, k1: f64, r: [f64; 6], s: f64, rho: f64, notes: Vec<String>) -> Value {
    let [rf, rapp, rw, rtr, ra, rt] = r;
    let q = 0.5 * rho * vs * vs;
    json!({"speed": kn, "v": vs, "fn": fnum, "rn": rn, "cf": cf, "k1": k1, "rf": rf / 1e3, "rapp": rapp / 1e3,
           "rw": rw / 1e3, "rb": 0.0, "rtr": rtr / 1e3, "ra": ra / 1e3, "rt": rt / 1e3, "pe": rt * vs / 1e3,
           "ct": if q > 0.0 { rt / (q * s) } else { 0.0 }, "notes": notes})
}

/// The DSYHS residuary resistance (N) at Fn, and its notes.
pub fn dsyhs_rr(p: &Particulars, fnum: f64) -> (f64, Vec<String>) {
    let mut notes = Vec::new();
    let (l, b, t, v) = (p.l, p.b, p.t(), p.volume);
    let x = [0.5 - p.lcb / 100.0, p.cp(), v.powf(2.0 / 3.0) / (p.cwp * l * b), b / l,
             (0.5 - p.lcb / 100.0) / (0.5 - p.lcf / 100.0), b / t, p.cm];
    let poly = |a: &[f64; 8]| a[0] + v.cbrt() / l * a[1..].iter().zip(&x).map(|(ai, xi)| ai * xi).sum::<f64>();
    let last = DSYHS_FN[12];
    let mut f = fnum;
    if fnum > last {
        notes.push(format!("Fn {fnum:.3} is above {last}: RR of Fn {last} is used"));
        f = last;
    }
    let mut r = if f < DSYHS_FN[0] {
        poly(&DSYHS_A[0]) * f / DSYHS_FN[0]
    } else {
        let i = (((f - DSYHS_FN[0]) / 0.05 + 1e-9) as usize).min(11);
        let u = (f - DSYHS_FN[i]) / 0.05;
        (1.0 - u) * poly(&DSYHS_A[i]) + u * poly(&DSYHS_A[i + 1])
    };
    if r < 0.0 {
        notes.push(format!("Fn {fnum:.3}: the DSYHS polynomial gives RR below 0; 0 is used"));
        r = 0.0;
    }
    (r * p.rho * G * v, notes)
}

pub fn dsyhs(p: &Particulars, speeds_kn: &[f64]) -> Result<Vec<Value>, PluginError> {
    check(p)?;
    let s = p.s.unwrap_or_else(|| p.s_formula());
    let hull_notes = range_notes(&[p.cp(), p.cm, p.l / p.b, p.b / p.t(), p.l / p.volume.cbrt(), 0.5 - p.lcb / 100.0],
                                 &DSYHS_RANGE, "DSYHS");
    Ok(speeds_kn.iter().map(|&kn| {
        let vs = kn * KNOT;
        if !(vs > 0.0) {
            return row_json(kn, vs, 0.0, 0.0, 0.0, 1.0, [0.0; 6], s, p.rho, hull_notes.clone());
        }
        let q = 0.5 * p.rho * vs * vs;
        let fnum = vs / (G * p.l).sqrt();
        let rn = vs * 0.7 * p.l / p.nu;
        let cf = cf_ittc57(rn);
        let (rf, rapp) = (q * s * cf, q * p.sapp * p.k2 * cf);
        let (rr, n) = dsyhs_rr(p, fnum);
        let mut notes = hull_notes.clone();
        notes.extend(n);
        notes.extend(laminar_note(rn));
        row_json(kn, vs, fnum, rn, cf, 1.0, [rf, rapp, rr, 0.0, 0.0, rf + rapp + rr], s, p.rho, notes)
    }).collect())
}

pub fn oortmerssen(p: &Particulars, speeds_kn: &[f64]) -> Result<Vec<Value>, PluginError> {
    check(p)?;
    let s = p.s.unwrap_or_else(|| p.s_formula());
    let ie = p.ie.unwrap_or_else(|| p.ie_formula());
    let (l, b, t, cp) = (p.l, p.b, p.t(), p.cp());
    let cwl = ie * l / b;
    let x = [1.0, p.lcb, p.lcb * p.lcb, cp, cp * cp, l / b, (l / b).powi(2), cwl, cwl * cwl, b / t, (b / t).powi(2), p.cm];
    let c: Vec<f64> = (0..4).map(|i| (0..12).map(|k| OORTMERSSEN_D[k][i] * x[k]).sum::<f64>() * 1e-3).collect();
    let m = 0.14347 * cp.powf(-2.1976);
    let hull_notes = range_notes(&[l, p.volume, l / b, b / t, cp, p.cm, p.lcb, ie], &OORTMERSSEN_RANGE, "van Oortmerssen");
    Ok(speeds_kn.iter().map(|&kn| {
        let vs = kn * KNOT;
        if !(vs > 0.0) {
            return row_json(kn, vs, 0.0, 0.0, 0.0, 1.0, [0.0; 6], s, p.rho, hull_notes.clone());
        }
        let q = 0.5 * p.rho * vs * vs;
        let fnum = vs / (G * l).sqrt();
        let rn = vs * l / p.nu;
        let cf = cf_ittc57(rn);
        let f2 = fnum.powi(-2);
        let rr = p.rho * G * p.volume * (c[0] * (-m * f2 / 9.0).exp()
            + (-m * f2).exp() * (c[1] + c[2] * f2.sin() + c[3] * f2.cos()));
        let (rf, ra, rapp) = (q * s * cf, q * s * OORTMERSSEN_CA, q * p.sapp * p.k2 * cf);
        let mut notes = hull_notes.clone();
        if fnum > OORTMERSSEN_FN_MAX {
            notes.push(format!("Fn {fnum:.3} is above {OORTMERSSEN_FN_MAX}: outside the van Oortmerssen data"));
        }
        notes.extend(laminar_note(rn));
        row_json(kn, vs, fnum, rn, cf, 1.0, [rf, rapp, rr, 0.0, ra, rf + rapp + rr + ra], s, p.rho, notes)
    }).collect())
}

/// The method's name in replies, as `resistance.METHOD_NAMES`.
pub fn method_name(method: &str) -> Option<&'static str> {
    match method {
        "holtrop" => Some("Holtrop and Mennen (1982), ITTC-1957"),
        "dsyhs" => Some("DSYHS, Keuning and Katgert (2008), ITTC-1957 at 0.7 LWL"),
        "oortmerssen" => Some("van Oortmerssen (1971), ITTC-1957 + 0.00035"),
        _ => None,
    }
}

/// The marked speeds of the form: ("Cruise", kn) and ("Top", kn), for the ones above 0.
pub fn speed_marks(p: &Value) -> Vec<(String, f64)> {
    [("Cruise", "cruise_speed_kn"), ("Top", "top_speed_kn")].iter()
        .filter_map(|(n, k)| p[*k].as_f64().filter(|v| *v > 0.0).map(|v| (n.to_string(), v))).collect()
}

/// The speeds with the marked speeds added, in order, as Python `with_marks`.
pub fn with_marks(speeds: &[f64], marks: &[(String, f64)]) -> Vec<f64> {
    let mut v: Vec<f64> = speeds.to_vec();
    for (_, s) in marks {
        if !v.iter().any(|x| (x - s).abs() < 1e-9) {
            v.push(*s);
        }
    }
    v.sort_by(f64::total_cmp);
    v
}

/// The rows at the marked speeds: {name, speed, and `keys` of the row}, as Python
/// `marked_points`. A marked speed with no row (left out above the hull speed) gives a note.
pub fn marked_points(rows: &[Value], marks: &[(String, f64)], keys: &[&str], notes: &mut Vec<String>) -> Value {
    let mut out = Vec::new();
    for (name, s) in marks {
        match rows.iter().find(|r| (host::num(&r["speed"]) - s).abs() < 1e-9) {
            Some(r) => {
                let mut q = json!({"name": name, "speed": s});
                for k in keys {
                    q[*k] = r[*k].clone();
                }
                out.push(q);
            }
            None => notes.push(format!("the {} speed {} kn has no result", name.to_lowercase(), s)),
        }
    }
    json!(out)
}

/// kn per √(LWL in ft): the classic hull speed, Fn 0.40.
pub const HULL_SPEED_RATIO: f64 = 1.34;

/// kn, the hull speed 1.34 √LWL (LWL in ft) of the waterline length `lwl` (m), to 0.01 kn.
pub fn hull_speed(lwl: f64) -> f64 {
    (HULL_SPEED_RATIO * (lwl / 0.3048).sqrt() * 100.0).round() / 100.0
}

/// The speeds not above the hull speed. When speeds are left out, the hull speed becomes the
/// last speed. Also gives a note when speeds are left out (as Python `up_to_hull_speed`).
pub fn up_to_hull_speed(speeds_kn: &[f64], lwl: f64) -> (Vec<f64>, Option<String>) {
    let vh = hull_speed(lwl);
    let mut kept: Vec<f64> = speeds_kn.iter().copied().filter(|v| *v <= vh + 1e-9).collect();
    if kept.len() == speeds_kn.len() {
        return (kept, None);
    }
    if kept.iter().copied().fold(f64::NEG_INFINITY, f64::max) < vh - 1e-6 {
        kept.push(vh);
    }
    (kept, Some(format!("speeds above the hull speed {vh:.2} kn (1.34 √LWL ft) are left out")))
}

pub fn resistance(p: &Particulars, speeds_kn: &[f64], method: &str) -> Result<Vec<Value>, PluginError> {
    let rows = match method {
        "holtrop" => holtrop_mennen(p, speeds_kn),
        "dsyhs" => dsyhs(p, speeds_kn),
        "oortmerssen" => oortmerssen(p, speeds_kn),
        _ => Err(crate::invalid("method", "use holtrop, dsyhs or oortmerssen")),
    }?;
    // A multihull: the forces and powers of all demihulls (CT does not change).
    Ok(if p.hulls > 1 { scaled(&rows, &FORCE_KEYS, p.hulls as f64) } else { rows })
}

/// Demihull volumes that differ by more than this fraction are not "equal" (`demihulls`).
pub const DEMIHULL_TOL: f64 = 0.02;

/// The particulars of one demihull when the hull below the waterline is in separate parts side by
/// side, as Python `resistance.demihulls`. `parts`: (y min, y max, volume), y in m.
pub fn demihulls(p: Particulars, parts: &[(f64, f64, f64)]) -> (Particulars, Vec<String>) {
    let mut sorted = parts.to_vec();
    sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let mut groups: Vec<(f64, f64, f64)> = Vec::new();
    for (lo, hi, vol) in sorted {
        match groups.last_mut() {
            Some(g) if lo <= g.1 + 1e-6 => {
                g.1 = g.1.max(hi);
                g.2 += vol;
            }
            _ => groups.push((lo, hi, vol)),
        }
    }
    let n = groups.len();
    if n <= 1 {
        return (p, Vec::new());
    }
    let vmax = groups.iter().map(|g| g.2).fold(f64::NEG_INFINITY, f64::max);
    let vmin = groups.iter().map(|g| g.2).fold(f64::INFINITY, f64::min);
    if vmax > (1.0 + DEMIHULL_TOL) * vmin {
        let note = format!("the hull has {n} separate parts below the waterline with unequal volumes: the resistance \
                            is for one hull of breadth {:.3} m, which is not correct for a multihull", p.b);
        return (p, vec![note]);
    }
    let nf = n as f64;
    let b = groups.iter().map(|g| g.1 - g.0).sum::<f64>() / nf;
    let (am, awp) = (p.cm * p.b * p.t(), p.cwp * p.l * p.b);
    let centres: Vec<f64> = groups.iter().map(|g| (g.0 + g.1) / 2.0).collect();
    let spacing = (centres[n - 1] - centres[0]) / (nf - 1.0);
    let q = Particulars { b, volume: p.volume / nf, cm: am / nf / (b * p.t()), cwp: awp / nf / (p.l * b),
                          s: p.s.map(|v| v / nf), abt: p.abt / nf, at: p.at / nf, sapp: p.sapp / nf, hulls: n as u32,
                          ie: None, ..p };
    (q, vec![format!("a multihull of {n} equal hulls ({spacing:.3} m apart, centre to centre): the resistance is \
                      {n} × that of one demihull (B {b:.3} m), with no interference between the hulls; the true \
                      resistance can be higher or lower, check it with CFD or a tow test; iE is from Holtrop's formula")])
}

// -- measurement on the B-rep (RP-03) --------------------------------------------------------------

/// What `measure` found.
pub struct Measured {
    pub particulars: Particulars,
    /// m, ship frame
    pub x_ap: f64,
    pub x_fp: f64,
    pub notes: Vec<String>,
}

impl Measured {
    pub fn to_json(&self) -> Value {
        json!({"particulars": self.particulars.to_json(), "x_ap": self.x_ap, "x_fp": self.x_fp,
               "ie_fit": IE_FIT.iter().map(|k| k * (self.x_fp - self.x_ap)).collect::<Vec<_>>(), "notes": self.notes})
    }
}

fn faces_on(body: &str, hull: &Hull, axis: usize, value: f64, normal: [f64; 3]) -> Result<Vec<host::Face>, PluginError> {
    let fr = hull.frame;
    Ok(host::faces(body)?.into_iter()
        .filter(|f| f.normal.is_some_and(|n| dot(n, normal) >= 1.0 - 1e-9))
        .filter(|f| (fr.to_ship(f.centroid)[axis] - value).abs() <= ON_PLANE)
        .collect())
}

/// The pieces of bodies below the waterplane at `t` (mm), each body cut at `xm` first when it
/// crosses it (docs/plugin-spike.md rule 8).
fn below(hull: &Hull, names: &[String], t: f64, xm: Option<f64>) -> Result<Vec<Body>, PluginError> {
    let fr = hull.frame;
    let mut parts = Vec::new();
    for b in host::measure(names)? {
        let x = fr.extent(b.lo, b.hi, 0);
        match xm {
            Some(xm) if x.0 + ON_PLANE < xm && xm < x.1 - ON_PLANE => parts.extend(host::split(&b.name, fr.to_model([xm, 0.0, 0.0]), fr.fwd)?),
            _ => parts.push(b.name.clone()),
        }
    }
    let mut pieces = Vec::new();
    for b in host::measure(&parts)? {
        let z = fr.extent(b.lo, b.hi, 2);
        if z.1 <= t + ON_PLANE {
            pieces.push(b.name.clone());
        } else if z.0 < t - ON_PLANE {
            pieces.extend(host::split(&b.name, fr.to_model([0.0, 0.0, t]), fr.up)?);
        }
    }
    Ok(host::measure(&pieces)?.into_iter().filter(|b| fr.extent(b.lo, b.hi, 2).1 <= t + ON_PLANE).collect())
}

/// Half-breadths (mm) at the points (x, z) in mm, by bisection with `inspect.classify_points`,
/// as `offsets.offsets`.
pub fn half_breadths(hull: &Hull, whole: &[Body], pts: &[(f64, f64)]) -> Result<Vec<f64>, PluginError> {
    let fr = hull.frame;
    let y_out = whole.iter().map(|b| { let y = fr.extent(b.lo, b.hi, 1); y.0.abs().max(y.1.abs()) })
        .fold(0.0, f64::max) * 1.01 + 1.0;
    let n = (y_out / HB_TOL).log2().ceil() as usize + 1;
    let mut best = vec![0.0; pts.len()];
    for body in &hull.bodies {
        let inside = |ys: &[f64]| -> Result<Vec<bool>, PluginError> {
            let model: Vec<[f64; 3]> = pts.iter().zip(ys).map(|(&(x, z), &y)| fr.to_model([x, y, z])).collect();
            let r = host::call("inspect.classify_points", json!({"body": body, "points": model}))?;
            Ok(r["results"].as_array().into_iter().flatten().map(|e| e["class"] != "outside").collect())
        };
        let hit = inside(&vec![0.0; pts.len()])?;
        let (mut lo, mut hi) = (vec![0.0; pts.len()], vec![y_out; pts.len()]);
        for _ in 0..n {
            let mid: Vec<f64> = lo.iter().zip(&hi).map(|(a, b)| (a + b) / 2.0).collect();
            let ins = inside(&mid)?;
            for k in 0..pts.len() {
                if ins[k] { lo[k] = mid[k] } else { hi[k] = mid[k] }
            }
        }
        for k in 0..pts.len() {
            if hit[k] {
                best[k] = f64::max(best[k], (lo[k] + hi[k]) / 2.0);
            }
        }
    }
    Ok(best)
}

/// The Holtrop-Mennen inputs of the hull upright at an even-keel draft (mm), as `resistance.measure`.
pub fn measure(hull: &Hull, t: f64, cstern: f64, appendages: &[String], k2: f64, sapp: Option<f64>) -> Result<Measured, PluginError> {
    let fr = hull.frame;
    let mut notes = Vec::new();
    let s = hydro::upright(hull, &[t], |_| {})?.remove(0);
    let row = hydro::row(&s, hull.density, hull.lpp);
    let (x_ap, x_fp) = s.wx;
    let whole = host::measure(&hull.bodies)?;
    let cp = host::checkpoint()?;
    // Midship: the given one, else the middle of the waterline (as `hydrostatics.upright`; the
    // `hydro` table uses the middle of the hull). The section there gives Cm.
    // The hull is cut in two at the middle of its length first, as in `hydro` (the waterplane
    // cuts that `hydro` made work then), and the piece at midship is cut there afterwards.
    let xm = hull.midship_x.unwrap_or((x_ap + x_fp) / 2.0);
    let (mut hx0, mut hx1) = (f64::INFINITY, f64::NEG_INFINITY);
    for b in &whole {
        let x = fr.extent(b.lo, b.hi, 0);
        hx0 = hx0.min(x.0);
        hx1 = hx1.max(x.1);
    }
    let x_half = hull.midship_x.unwrap_or((hx0 + hx1) / 2.0);
    let sub = below(hull, &hull.bodies, t, Some(x_half))?;
    let parts: Vec<(f64, f64, f64)> = sub.iter().map(|b| {
        let y = fr.extent(b.lo, b.hi, 1);
        (y.0 * 1e-3, y.1 * 1e-3, b.volume)
    }).collect();
    // Transom: faces on the aft end plane of the waterline, normal aft.
    let aft = scale(fr.fwd, -1.0);
    let mut at = 0.0;
    for b in &sub {
        if (fr.extent(b.lo, b.hi, 0).0 - x_ap).abs() <= ON_PLANE {
            at += faces_on(&b.name, hull, 0, x_ap, aft)?.iter().map(|f| f.area).sum::<f64>();
        }
    }
    let mut am = 0.0;
    let mut names: Vec<String> = Vec::new();
    for b in &sub {
        let x = fr.extent(b.lo, b.hi, 0);
        if (x.1 - xm).abs() <= ON_PLANE {
            am += faces_on(&b.name, hull, 0, xm, fr.fwd)?.iter().map(|f| f.area).sum::<f64>();
        } else if x.0 + ON_PLANE < xm && xm < x.1 - ON_PLANE {
            for piece in host::split(&b.name, fr.to_model([xm, 0.0, 0.0]), fr.fwd)? {
                am += faces_on(&piece, hull, 0, xm, fr.fwd)?.iter().map(|f| f.area).sum::<f64>();
                names.push(piece);
            }
            continue;
        }
        names.push(b.name.clone());
    }
    // The pieces after the midship cut.
    let sub = host::measure(&names)?;
    // Bulb: the section at FP of the pieces that go forward of it.
    let (mut abt, mut moment) = (0.0, 0.0);
    for b in sub.iter().filter(|b| fr.extent(b.lo, b.hi, 0).1 > x_fp + ON_PLANE) {
        let x = fr.extent(b.lo, b.hi, 0);
        let faces = if x.0 + ON_PLANE < x_fp {
            let mut v = Vec::new();
            for piece in host::split(&b.name, fr.to_model([x_fp, 0.0, 0.0]), fr.fwd)? {
                v.extend(faces_on(&piece, hull, 0, x_fp, fr.fwd)?);
            }
            v
        } else {
            faces_on(&b.name, hull, 0, x_fp, aft)?
        };
        for f in faces {
            abt += f.area;
            moment += f.area * fr.to_ship(f.centroid)[2];
        }
    }
    let hb = if abt > 0.0 { moment / abt } else { 0.0 };
    // Appendages: wetted area below the waterplane, the waterplane faces left out.
    let s_app = match sapp {
        Some(v) => v,
        None if !appendages.is_empty() => {
            let mut a = 0.0;
            for b in below(hull, appendages, t, None)? {
                a += b.area - faces_on(&b.name, hull, 2, t, fr.up)?.iter().map(|f| f.area).sum::<f64>();
            }
            a * 1e-6
        }
        None => 0.0,
    };
    host::restore(&cp, false)?;
    // iE: a least-squares line through the half-breadths near FP.
    let lwl = x_fp - x_ap;
    let xs: Vec<f64> = IE_FIT.iter().map(|k| x_fp - k * lwl).collect();
    let hbs = half_breadths(hull, &whole, &xs.iter().map(|&x| (x, t)).collect::<Vec<_>>())?;
    let n = xs.len() as f64;
    let (mx, my) = (xs.iter().sum::<f64>() / n, hbs.iter().sum::<f64>() / n);
    let slope = -xs.iter().zip(&hbs).map(|(x, y)| (x - mx) * (y - my)).sum::<f64>()
        / xs.iter().map(|x| (x - mx).powi(2)).sum::<f64>();
    if slope <= 0.0 {
        notes.push("the waterline does not narrow toward the bow near FP: iE is 0; give iE or use the formula".into());
    }
    let ie = slope.max(0.0).atan().to_degrees();
    let num = |k: &str| host::num(&row[k]);
    let p = Particulars {
        l: num("lwl"), b: num("bwl"), tf: t * 1e-3, ta: t * 1e-3, volume: num("volume"),
        lcb: (num("lcb") - (x_ap + x_fp) / 2.0 * 1e-3) / num("lwl") * 100.0, cm: am * 1e-6 / (num("bwl") * t * 1e-3), cwp: num("cwp"),
        s: Some(num("wsa")), abt: abt * 1e-6, hb: hb * 1e-3, at: at * 1e-6, sapp: s_app, k2, cstern,
        ie: Some(ie), rho: hull.density * 1000.0, nu: viscosity(hull.density),
        lcf: (num("lcf") - (x_ap + x_fp) / 2.0 * 1e-3) / num("lwl") * 100.0, hulls: 1,
    };
    let (p, extra) = demihulls(p, &parts);
    if p.hulls > 1 {
        notes.retain(|n: &String| !n.starts_with("the waterline does not narrow"));
    }
    notes.extend(extra);
    Ok(Measured { particulars: p, x_ap: x_ap * 1e-3, x_fp: x_fp * 1e-3, notes })
}

/// The units of a table of forces (kN) and powers (kW): the power unit of Drawing units, and
/// with "auto", N and W when the largest force is below 1 kN (a small craft), else kN and kW.
/// Gives the factor on the kN and kW values and the names.
pub fn units_for(u: crate::units::Units, largest_kn: f64) -> (f64, &'static str, &'static str) {
    u.force_power(largest_kn < 1.0)
}

/// The rows with the forces and powers of `keys` times `k` (for `units_for`).
pub fn scaled(rows: &[Value], keys: &[&str], k: f64) -> Vec<Value> {
    rows.iter().map(|r| {
        let mut r = r.clone();
        for key in keys {
            if let Some(v) = r[*key].as_f64() {
                r[*key] = json!(v * k);
            }
        }
        r
    }).collect()
}

/// The force and power keys of a resistance row.
pub const FORCE_KEYS: [&str; 8] = ["rf", "rapp", "rw", "rb", "rtr", "ra", "rt", "pe"];

/// A number with `n` significant digits and no exponent (a small volume is not 0.00).
pub fn sig(x: f64, n: usize) -> String {
    if x == 0.0 || !x.is_finite() {
        return format!("{x}");
    }
    let e = x.abs().log10().floor() as i64;
    let d = (n as i64 - 1 - e).max(0) as usize;
    format!("{x:.d$}")
}

/// The resistance result as text for a note.
pub fn text(title: &str, method: &str, m: &Value, rows: &[Value], cond: &Value, u: crate::units::Units) -> String {
    let p = &m["particulars"];
    let n = |v: &Value| host::num(v);
    let mut out = format!("{title} ({method})\n");
    if let Some(c) = cond["condition"].as_str() {
        out.push_str(&format!("Condition {c}: T AP {:.3} m, T FP {:.3} m\n", n(&cond["draft_ap"]), n(&cond["draft_fp"])));
    }
    out.push_str(&format!(
        "L {:.3} m  B {:.3} m  T {:.3} m  ∇ {} m³ ({} kg)  LCB {:+.2} %L  Cp {:.3}  Cm {:.3}\nS {} m²  AT {} m²  ABT {} m²  iE {:.1}°  SAPP {} m²  1+k1 {:.3}\n",
        n(&p["L"]), n(&p["B"]), n(&p["T"]), sig(n(&p["volume"]), 4), sig(n(&p["volume"]) * n(&p["rho"]), 4),
        n(&p["lcb"]), n(&p["cp"]), n(&p["cm"]),
        sig(p["S"].as_f64().unwrap_or(n(&p["s_formula"])), 4), sig(n(&p["at"]), 3), sig(n(&p["abt"]), 3),
        p["ie"].as_f64().unwrap_or(n(&p["ie_formula"])), sig(n(&p["sapp"]), 3), n(&p["k1"])));
    let (k, fu, pu) = units_for(u, rows.iter().map(|r| n(&r["rt"])).fold(0.0, f64::max));
    let rows = &scaled(rows, &FORCE_KEYS, k);
    let rr = if method.starts_with("Holtrop") { "RW" } else { "RR" };
    out.push_str(&format!("V (kn)  Fn     RF ({fu})  {rr} ({fu})  RTR ({fu})  RA ({fu})  RT ({fu})  PE ({pu})\n"));
    for r in rows {
        out.push_str(&format!("{:6.2}  {:.3}  {:7.2}  {:7.2}  {:8.2}  {:7.2}  {:7.2}  {:7.1}\n",
            n(&r["speed"]), n(&r["fn"]), n(&r["rf"]), n(&r["rw"]), n(&r["rtr"]), n(&r["ra"]), n(&r["rt"]), n(&r["pe"])));
    }
    let notes: Vec<String> = m["notes"].as_array().into_iter().flatten()
        .chain(rows.iter().flat_map(|r| r["notes"].as_array().into_iter().flatten()))
        .filter_map(|v| v.as_str().map(str::to_string)).collect();
    let mut seen = std::collections::HashSet::new();
    let notes: Vec<String> = notes.into_iter().filter(|n| seen.insert(n.clone())).collect();
    if !notes.is_empty() {
        out.push_str(&format!("Notes: {}\n", notes.join("; ")));
    }
    out.trim_end().to_string()
}


#[cfg(test)]
mod tests {
    //! The notes of `resistance` for the small hull of `tests/test_validity.py` (the strings
    //! that Python gives), and the messages of `check`.
    use super::*;

    fn small() -> Particulars {
        Particulars { l: 0.58, b: 0.20, tf: 0.10, ta: 0.10, volume: 0.0077, lcb: 0.0, cm: 0.85, cwp: 0.80, s: Some(0.20), hulls: 1,
                      abt: 0.0, hb: 0.0, at: 0.0, sapp: 0.0, k2: 1.5, cstern: 0.0, ie: None, rho: 1025.0,
                      nu: NU_SEAWATER_15C, lcf: 0.0 }
    }

    fn notes(rows: &[Value]) -> Value {
        Value::Array(rows.iter().map(|r| r["notes"].clone()).collect())
    }

    #[test]
    fn notes_are_the_python_notes() {
        let speeds = [1.0, 2.2, 12.0];
        for method in ["holtrop", "dsyhs", "oortmerssen"] {
            let want: Value = serde_json::from_str(match method {
                "holtrop" => HOLTROP,
                "dsyhs" => DSYHS,
                _ => OORTMERSSEN,
            }).unwrap();
            assert_eq!(notes(&resistance(&small(), &speeds, method).unwrap()), want, "{method}");
        }
    }

    #[test]
    fn bad_inputs_stop() {
        for (p, want) in [(Particulars { volume: 0.0, ..small() }, "volume is 0 m³: it must be above 0; check the draft and the hull bodies"),
                          (Particulars { volume: -0.0012, ..small() }, "volume is -0.0012 m³: it must be above 0; check the draft and the hull bodies"),
                          (Particulars { volume: 0.02, ..small() }, "Cb is 1.7241: it must be above 0 and not above 1; check the hull and the draft")] {
            match check(&p) {
                Err(PluginError::InvalidInput(f)) => assert_eq!(f.reason, want),
                other => panic!("{other:?}"),
            }
        }
    }

    #[test]
    fn small_numbers() {
        assert_eq!(sig(0.0077, 4), "0.007700");
        assert_eq!(sig(7.8925, 4), "7.893");
        assert_eq!(sig(1234.6, 4), "1235");
        let u = crate::units::Units::default();
        assert_eq!(units_for(u, 0.14), (1e3, "N", "W"));
        assert_eq!(units_for(u, 7.4), (1.0, "kN", "kW"));
        assert_eq!(units_for(crate::units::Units { power: "W", ..u }, 7.4), (1e3, "N", "W"));
        assert_eq!(units_for(crate::units::Units { power: "kW", ..u }, 0.14), (1.0, "kN", "kW"));
    }

    const HOLTROP: &str = "[[\"L/B = 2.900 is outside the Holtrop-Mennen data (3.9 to 9.5)\", \"B/T = 2.000 is outside the Holtrop-Mennen data (2.1 to 4)\", \"1+k1 = 1.840 is above 1.5, the usual value of ships (T/L = 0.172): RF(1+k1) is probably too high\", \"Rn 0.25·10⁶ is below 1·10⁶: the flow can be laminar on a large part of the hull, and ITTC-1957 is for turbulent flow\"], [\"L/B = 2.900 is outside the Holtrop-Mennen data (3.9 to 9.5)\", \"B/T = 2.000 is outside the Holtrop-Mennen data (2.1 to 4)\", \"1+k1 = 1.840 is above 1.5, the usual value of ships (T/L = 0.172): RF(1+k1) is probably too high\", \"Fn 0.474 is above 0.45: the 1982 wave resistance formula is outside its data\", \"Fn 0.45 is 2.09 kn at this LWL: speeds above it are extrapolated\", \"Rn 0.55·10⁶ is below 1·10⁶: the flow can be laminar on a large part of the hull, and ITTC-1957 is for turbulent flow\"], [\"L/B = 2.900 is outside the Holtrop-Mennen data (3.9 to 9.5)\", \"B/T = 2.000 is outside the Holtrop-Mennen data (2.1 to 4)\", \"1+k1 = 1.840 is above 1.5, the usual value of ships (T/L = 0.172): RF(1+k1) is probably too high\", \"Fn 2.588 is above 0.45: the 1982 wave resistance formula is outside its data\", \"Fn 0.45 is 2.09 kn at this LWL: speeds above it are extrapolated\", \"Fn 2.588 is above 0.5: the resistance hump, trim and sinkage are not in the method; use planing for a planing form, else a tow test or CFD\"]]";
    const DSYHS: &str = "[[\"Cp = 0.781 is outside the DSYHS data (0.52 to 0.6)\", \"Cm = 0.850 is outside the DSYHS data (0.65 to 0.78)\", \"B/Tc = 2.000 is outside the DSYHS data (2.46 to 19.38)\", \"L/vol^(1/3) = 2.937 is outside the DSYHS data (4.34 to 8.5)\", \"Rn 0.18·10⁶ is below 1·10⁶: the flow can be laminar on a large part of the hull, and ITTC-1957 is for turbulent flow\"], [\"Cp = 0.781 is outside the DSYHS data (0.52 to 0.6)\", \"Cm = 0.850 is outside the DSYHS data (0.65 to 0.78)\", \"B/Tc = 2.000 is outside the DSYHS data (2.46 to 19.38)\", \"L/vol^(1/3) = 2.937 is outside the DSYHS data (4.34 to 8.5)\", \"Rn 0.39·10⁶ is below 1·10⁶: the flow can be laminar on a large part of the hull, and ITTC-1957 is for turbulent flow\"], [\"Cp = 0.781 is outside the DSYHS data (0.52 to 0.6)\", \"Cm = 0.850 is outside the DSYHS data (0.65 to 0.78)\", \"B/Tc = 2.000 is outside the DSYHS data (2.46 to 19.38)\", \"L/vol^(1/3) = 2.937 is outside the DSYHS data (4.34 to 8.5)\", \"Fn 2.588 is above 0.75: RR of Fn 0.75 is used\"]]";
    const OORTMERSSEN: &str = "[[\"L = 0.580 is outside the van Oortmerssen data (8 to 80)\", \"volume = 0.008 is outside the van Oortmerssen data (5 to 3000)\", \"L/B = 2.900 is outside the van Oortmerssen data (3 to 6.2)\", \"Cp = 0.781 is outside the van Oortmerssen data (0.5 to 0.73)\", \"iE = 50.391 is outside the van Oortmerssen data (10 to 46)\", \"Rn 0.25·10⁶ is below 1·10⁶: the flow can be laminar on a large part of the hull, and ITTC-1957 is for turbulent flow\"], [\"L = 0.580 is outside the van Oortmerssen data (8 to 80)\", \"volume = 0.008 is outside the van Oortmerssen data (5 to 3000)\", \"L/B = 2.900 is outside the van Oortmerssen data (3 to 6.2)\", \"Cp = 0.781 is outside the van Oortmerssen data (0.5 to 0.73)\", \"iE = 50.391 is outside the van Oortmerssen data (10 to 46)\", \"Rn 0.55·10⁶ is below 1·10⁶: the flow can be laminar on a large part of the hull, and ITTC-1957 is for turbulent flow\"], [\"L = 0.580 is outside the van Oortmerssen data (8 to 80)\", \"volume = 0.008 is outside the van Oortmerssen data (5 to 3000)\", \"L/B = 2.900 is outside the van Oortmerssen data (3 to 6.2)\", \"Cp = 0.781 is outside the van Oortmerssen data (0.5 to 0.73)\", \"iE = 50.391 is outside the van Oortmerssen data (10 to 46)\", \"Fn 2.588 is above 0.5: outside the van Oortmerssen data\"]]";
}
