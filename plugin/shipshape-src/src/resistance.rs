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
            "T": self.t(), "cb": self.cb(), "cp": self.cp(), "lr": self.lr(), "k1": self.k1(),
            "ie_formula": self.ie_formula(), "s_formula": self.s_formula(),
        })
    }
}

/// The highest Cp of the method: the form factor has (0.95 − Cp) to a negative power.
pub const CP_MAX: f64 = 0.95;

/// The resistance at each speed (kn), with the keys of `resistance.Row` (forces kN, power kW).
pub fn holtrop_mennen(p: &Particulars, speeds_kn: &[f64]) -> Result<Vec<Value>, PluginError> {
    if !(p.cp() < CP_MAX) {
        return Err(crate::invalid("hull", format!("Cp is {:.3}: Holtrop-Mennen is for ship forms with Cp below {CP_MAX}", p.cp())));
    }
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
                          "rw": 0.0, "rb": 0.0, "rtr": 0.0, "ra": 0.0, "rt": 0.0, "pe": 0.0, "ct": 0.0, "notes": []});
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
        let mut notes = Vec::new();
        if fnum > FN_MAX {
            notes.push(format!("Fn {fnum:.3} is above {FN_MAX}: the 1982 wave resistance formula is outside its data"));
        }
        json!({"speed": kn, "v": vs, "fn": fnum, "rn": rn, "cf": cf, "k1": k1, "rf": rf / 1e3, "rapp": rapp / 1e3,
               "rw": rw / 1e3, "rb": rb / 1e3, "rtr": rtr / 1e3, "ra": ra / 1e3, "rt": rt / 1e3, "pe": rt * vs / 1e3,
               "ct": rt / (q * s), "notes": notes})
    }).collect())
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
fn half_breadths(hull: &Hull, whole: &[Body], pts: &[(f64, f64)]) -> Result<Vec<f64>, PluginError> {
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
    };
    Ok(Measured { particulars: p, x_ap: x_ap * 1e-3, x_fp: x_fp * 1e-3, notes })
}

/// The resistance result as text for a note.
pub fn text(title: &str, m: &Value, rows: &[Value], cond: &Value) -> String {
    let p = &m["particulars"];
    let n = |v: &Value| host::num(v);
    let mut out = format!("{title} (Holtrop-Mennen 1982, ITTC-1957)\n");
    if let Some(c) = cond["condition"].as_str() {
        out.push_str(&format!("Condition {c}: T AP {:.3} m, T FP {:.3} m\n", n(&cond["draft_ap"]), n(&cond["draft_fp"])));
    }
    out.push_str(&format!(
        "L {:.3} m  B {:.3} m  T {:.3} m  ∇ {:.2} m³  LCB {:+.2} %L  Cp {:.3}  Cm {:.3}\nS {:.2} m²  AT {:.3} m²  ABT {:.3} m²  iE {:.1}°  SAPP {:.2} m²  1+k1 {:.3}\n",
        n(&p["L"]), n(&p["B"]), n(&p["T"]), n(&p["volume"]), n(&p["lcb"]), n(&p["cp"]), n(&p["cm"]),
        p["S"].as_f64().unwrap_or(n(&p["s_formula"])), n(&p["at"]), n(&p["abt"]),
        p["ie"].as_f64().unwrap_or(n(&p["ie_formula"])), n(&p["sapp"]), n(&p["k1"])));
    out.push_str("V (kn)  Fn     RF (kN)  RW (kN)  RTR (kN)  RA (kN)  RT (kN)  PE (kW)\n");
    for r in rows {
        out.push_str(&format!("{:6.2}  {:.3}  {:7.2}  {:7.2}  {:8.2}  {:7.2}  {:7.2}  {:7.1}\n",
            n(&r["speed"]), n(&r["fn"]), n(&r["rf"]), n(&r["rw"]), n(&r["rtr"]), n(&r["ra"]), n(&r["rt"]), n(&r["pe"])));
    }
    let notes: Vec<String> = m["notes"].as_array().into_iter().flatten()
        .chain(rows.iter().flat_map(|r| r["notes"].as_array().into_iter().flatten()))
        .filter_map(|v| v.as_str().map(str::to_string)).collect();
    if !notes.is_empty() {
        out.push_str(&format!("Notes: {}\n", notes.join("; ")));
    }
    out.trim_end().to_string()
}
