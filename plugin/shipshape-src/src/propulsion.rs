//! Propulsion (spec RP-05 to RP-08, phase 5 step R3), as `shipshape.propulsion`.
//!
//! - `holtrop_factors`: w, t and ηR of Holtrop and Mennen (1982), single and twin screw.
//! - `kt_kq`: the Wageningen B-series polynomials (Oosterveld and van Oossanen 1975), with the
//!   full-scale correction of the 1982 paper (`scale_correction`).
//! - `keller`: the smallest AE/A0 against cavitation.
//! - `propulsion`: the operating point at each row of a resistance table, the fuel use and the
//!   range. The result has the keys of `propulsion.Result.as_dict()`.

use serde_json::{Value, json};

use crate::PluginError;
use crate::host::num;
use crate::resistance::{G, Particulars};

pub const P0_MINUS_PV: f64 = 99047.0;
pub const KP: f64 = 30e-6;
pub const Z_RANGE: (u32, u32) = (2, 7);
pub const EAR_RANGE: (f64, f64) = (0.30, 1.05);
pub const PD_RANGE: (f64, f64) = (0.5, 1.4);

const KT_TERMS: [(f64, i32, i32, i32, i32); 39] = [
    (8.80496e-03, 0, 0, 0, 0), (-2.04554e-01, 1, 0, 0, 0), (1.66351e-01, 0, 1, 0, 0),
    (1.58114e-01, 0, 2, 0, 0), (-1.47581e-01, 2, 0, 1, 0), (-4.81497e-01, 1, 1, 1, 0),
    (4.15437e-01, 0, 2, 1, 0), (1.44043e-02, 0, 0, 0, 1), (-5.30054e-02, 2, 0, 0, 1),
    (1.43481e-02, 0, 1, 0, 1), (6.06826e-02, 1, 1, 0, 1), (-1.25894e-02, 0, 0, 1, 1),
    (1.09689e-02, 1, 0, 1, 1), (-1.33698e-01, 0, 3, 0, 0), (6.38407e-03, 0, 6, 0, 0),
    (-1.32718e-03, 2, 6, 0, 0), (1.68496e-01, 3, 0, 1, 0), (-5.07214e-02, 0, 0, 2, 0),
    (8.54559e-02, 2, 0, 2, 0), (-5.04475e-02, 3, 0, 2, 0), (1.04650e-02, 1, 6, 2, 0),
    (-6.48272e-03, 2, 6, 2, 0), (-8.41728e-03, 0, 3, 0, 1), (1.68424e-02, 1, 3, 0, 1),
    (-1.02296e-03, 3, 3, 0, 1), (-3.17791e-02, 0, 3, 1, 1), (1.86040e-02, 1, 0, 2, 1),
    (-4.10798e-03, 0, 2, 2, 1), (-6.06848e-04, 0, 0, 0, 2), (-4.98190e-03, 1, 0, 0, 2),
    (2.59830e-03, 2, 0, 0, 2), (-5.60528e-04, 3, 0, 0, 2), (-1.63652e-03, 1, 2, 0, 2),
    (-3.28787e-04, 1, 6, 0, 2), (1.16502e-04, 2, 6, 0, 2), (6.90904e-04, 0, 0, 1, 2),
    (4.21749e-03, 0, 3, 1, 2), (5.65229e-05, 3, 6, 1, 2), (-1.46564e-03, 0, 3, 2, 2),
];
const KQ_TERMS: [(f64, i32, i32, i32, i32); 47] = [
    (3.79368e-03, 0, 0, 0, 0), (8.86523e-03, 2, 0, 0, 0), (-3.22410e-02, 1, 1, 0, 0),
    (3.44778e-03, 0, 2, 0, 0), (-4.08811e-02, 0, 1, 1, 0), (-1.08009e-01, 1, 1, 1, 0),
    (-8.85381e-02, 2, 1, 1, 0), (1.88561e-01, 0, 2, 1, 0), (-3.70871e-03, 1, 0, 0, 1),
    (5.13696e-03, 0, 1, 0, 1), (2.09449e-02, 1, 1, 0, 1), (4.74319e-03, 2, 1, 0, 1),
    (-7.23408e-03, 2, 0, 1, 1), (4.38388e-03, 1, 1, 1, 1), (-2.69403e-02, 0, 2, 1, 1),
    (5.58082e-02, 3, 0, 1, 0), (1.61886e-02, 0, 3, 1, 0), (3.18086e-03, 1, 3, 1, 0),
    (1.58960e-02, 0, 0, 2, 0), (4.71729e-02, 1, 0, 2, 0), (1.96283e-02, 3, 0, 2, 0),
    (-5.02782e-02, 0, 1, 2, 0), (-3.00550e-02, 3, 1, 2, 0), (4.17122e-02, 2, 2, 2, 0),
    (-3.97722e-02, 0, 3, 2, 0), (-3.50024e-03, 0, 6, 2, 0), (-1.06854e-02, 3, 0, 0, 1),
    (1.10903e-03, 3, 3, 0, 1), (-3.13912e-04, 0, 6, 0, 1), (3.58950e-03, 3, 0, 1, 1),
    (-1.42121e-03, 0, 6, 1, 1), (-3.83637e-03, 1, 0, 2, 1), (1.26803e-02, 0, 2, 2, 1),
    (-3.18278e-03, 2, 3, 2, 1), (3.34268e-03, 0, 6, 2, 1), (-1.83491e-03, 1, 1, 0, 2),
    (1.12451e-04, 3, 2, 0, 2), (-2.97228e-05, 3, 6, 0, 2), (2.69551e-04, 1, 0, 1, 2),
    (8.32650e-04, 2, 0, 1, 2), (1.55334e-03, 0, 2, 1, 2), (3.02683e-04, 0, 6, 1, 2),
    (-1.84300e-04, 0, 0, 2, 2), (-4.25399e-04, 0, 3, 2, 2), (8.69243e-05, 3, 3, 2, 2),
    (-4.65900e-04, 0, 6, 2, 2), (5.54194e-05, 1, 6, 2, 2),
];

fn poly(terms: &[(f64, i32, i32, i32, i32)], j: f64, pd: f64, ear: f64, z: f64) -> f64 {
    terms.iter().map(|&(c, s, t, u, v)| c * j.powi(s) * pd.powi(t) * ear.powi(u) * z.powi(v)).sum()
}

pub fn kt_kq(j: f64, pd: f64, ear: f64, z: u32) -> (f64, f64) {
    (poly(&KT_TERMS, j, pd, ear, z as f64), poly(&KQ_TERMS, j, pd, ear, z as f64))
}

pub fn scale_correction(pd: f64, ear: f64, z: u32, d: f64) -> (f64, f64) {
    let zf = z as f64;
    let c = 2.073 * ear * d / zf;
    let tc = (0.0185 - 0.00125 * zf) * d / c;
    let dcd = (2.0 + 4.0 * tc) * (0.003605 - (1.89 + 1.62 * (c / KP).log10()).powf(-2.5));
    (dcd * 0.3 * pd * c * zf / d, dcd * 0.25 * c * zf / d)
}

/// The smallest AE/A0 by Keller; thrust of one propeller in kN, h: shaft immersion (m).
pub fn keller(thrust_kn: f64, d: f64, z: u32, h: f64, k: f64, rho: f64) -> f64 {
    (1.3 + 0.3 * z as f64) * thrust_kn * 1e3 / (d * d * (P0_MINUS_PV + rho * G * h)) + k
}

#[derive(Clone, Debug)]
pub struct Propeller {
    pub d: f64,
    pub z: u32,
    pub count: u32,
    pub hub: Option<f64>,
    pub ear: Option<f64>,
    pub pd: Option<f64>,
    pub rpm: Option<f64>,
    pub keller_k: Option<f64>,
    pub eta_s: f64,
    pub eta_g: f64,
    pub scale: bool,
}

impl Propeller {
    pub fn hub_height(&self) -> f64 {
        self.hub.unwrap_or(self.d / 2.0 + 0.2)
    }
    pub fn k(&self) -> f64 {
        self.keller_k.unwrap_or(if self.count == 1 { 0.2 } else { 0.1 })
    }
    pub fn to_json(&self) -> Value {
        json!({"D": self.d, "Z": self.z, "count": self.count, "hub": self.hub, "ear": self.ear, "pd": self.pd,
               "rpm": self.rpm, "keller_k": self.keller_k, "eta_s": self.eta_s, "eta_g": self.eta_g, "scale": self.scale})
    }
}

#[derive(Clone, Debug)]
pub struct Fuel {
    pub mass: f64,
    pub sfc: f64,
    pub reserve: f64,
    pub aux_kw: f64,
    pub margin: f64,
}

impl Fuel {
    pub fn to_json(&self) -> Value {
        json!({"mass": self.mass, "sfc": self.sfc, "reserve": self.reserve, "aux_kw": self.aux_kw, "margin": self.margin})
    }
}

/// w, t, ηR at one resistance row.
pub fn holtrop_factors(p: &Particulars, row: &Value, prop: &Propeller, pd: f64, ear: f64) -> (f64, f64, f64) {
    let (l, b, t, ta) = (p.l, p.b, p.t(), p.ta);
    let (cb, cp, lcb, d) = (p.cb(), p.cp(), p.lcb, prop.d);
    let (rf, ra, cf, k1) = (num(&row["rf"]), num(&row["ra"]), num(&row["cf"]), num(&row["k1"]));
    let ca = if rf > 0.0 { ra / rf * cf } else { 0.0 };
    let cv = k1 * cf + ca;
    if prop.count == 2 {
        let w = 0.3095 * cb + 10.0 * cv * cb - 0.23 * d / (b * t).sqrt();
        let tt = 0.325 * cb - 0.1885 * d / (b * t).sqrt();
        let etar = 0.9737 + 0.111 * (cp - 0.0225 * lcb) - 0.06325 * pd;
        return (w, tt, etar);
    }
    let s = p.s.unwrap_or_else(|| p.s_formula());
    let cs = p.cstern;
    let c8 = if b / ta < 5.0 { b * s / (l * d * ta) } else { s * (7.0 * b / ta - 25.0) / (l * d * (b / ta - 3.0)) };
    let c9 = if c8 < 28.0 { c8 } else { 32.0 - 16.0 / (c8 - 24.0) };
    let c11 = if ta / d < 2.0 { ta / d } else { 0.0833333 * (ta / d).powi(3) + 1.33333 };
    let cp1 = 1.45 * cp - 0.315 - 0.0225 * lcb;
    let w = c9 * cv * l / ta * (0.0661875 + 1.21756 * c11 * cv / (1.0 - cp1))
        + 0.24558 * (b / (l * (1.0 - cp1))).sqrt() - 0.09726 / (0.95 - cp) + 0.11434 / (0.95 - cb)
        + 0.75 * cs * cv + 0.002 * cs;
    let c10 = if l / b > 5.2 { b / l } else { 0.25 - 0.003328402 / (b / l - 0.134615385) };
    let tt = 0.001979 * l / (b - b * cp1) + 1.0585 * c10 - 0.00524 - 0.1418 * d * d / (b * t) + 0.0015 * cs;
    let etar = 0.9922 - 0.05908 * ear + 0.07424 * (cp - 0.0225 * lcb);
    (w, tt, etar)
}

fn open_water(j: f64, pd: f64, ear: f64, prop: &Propeller) -> (f64, f64) {
    let (mut kt, mut kq) = kt_kq(j, pd, ear, prop.z);
    if prop.scale {
        let (dkt, dkq) = scale_correction(pd, ear, prop.z, prop.d);
        kt -= dkt;
        kq -= dkq;
    }
    (kt, kq)
}

fn solve_j(c: f64, pd: f64, ear: f64, prop: &Propeller) -> Option<f64> {
    let (mut lo, mut hi) = (1e-6, 2.0);
    if open_water(lo, pd, ear, prop).0 - c * lo * lo <= 0.0 {
        return None;
    }
    for _ in 0..100 {
        let m = (lo + hi) / 2.0;
        if open_water(m, pd, ear, prop).0 - c * m * m > 0.0 { lo = m } else { hi = m }
    }
    Some((lo + hi) / 2.0)
}

fn eta0(j: f64, kt: f64, kq: f64) -> f64 {
    if kq > 0.0 { j * kt / (2.0 * std::f64::consts::PI * kq) } else { 0.0 }
}

fn eta0_at(c: f64, pd: f64, ear: f64, prop: &Propeller) -> f64 {
    match solve_j(c, pd, ear, prop) {
        Some(j) => {
            let (kt, kq) = open_water(j, pd, ear, prop);
            eta0(j, kt, kq)
        }
        None => 0.0,
    }
}

fn bisect(f: impl Fn(f64) -> f64, mut lo: f64, mut hi: f64) -> Option<f64> {
    let mut a = f(lo);
    if a * f(hi) > 0.0 {
        return None;
    }
    for _ in 0..100 {
        let m = (lo + hi) / 2.0;
        let fm = f(m);
        if (fm > 0.0) == (a > 0.0) { lo = m; a = fm } else { hi = m }
    }
    Some((lo + hi) / 2.0)
}

fn golden(f: impl Fn(f64) -> f64, lo: f64, hi: f64) -> f64 {
    let g = (5f64.sqrt() - 1.0) / 2.0;
    let (mut a, mut b) = (lo, hi);
    let (mut c, mut d) = (b - g * (b - a), a + g * (b - a));
    let (mut fc, mut fd) = (f(c), f(d));
    for _ in 0..80 {
        if fc > fd {
            b = d; d = c; fd = fc;
            c = b - g * (b - a);
            fc = f(c);
        } else {
            a = c; c = d; fc = fd;
            d = a + g * (b - a);
            fd = f(d);
        }
    }
    (a + b) / 2.0
}

/// Thrust of one propeller (N) and the advance speed (m/s).
fn requirement(row: &Value, w: f64, t: f64, prop: &Propeller) -> (f64, f64) {
    (num(&row["rt"]) * 1e3 / ((1.0 - t) * prop.count as f64), num(&row["v"]) * (1.0 - w))
}

fn invalid(reason: String) -> PluginError {
    crate::invalid("propeller", reason)
}

pub fn propulsion(p: &Particulars, rows: &[Value], prop: &Propeller, design_speed: Option<f64>, fuel: Option<&Fuel>,
                  max_power_kw: Option<f64>, wake: Option<(f64, f64)>) -> Result<Value, PluginError> {
    // `wake` (w, t): fixed factors with ηR 1 in place of Holtrop's (the planing path, EL3).
    if wake.is_some_and(|(w, t)| !((0.0..1.0).contains(&w) && (0.0..1.0).contains(&t))) {
        return Err(crate::invalid("wake_w", "wake fraction w and thrust deduction t: 0 to below 1"));
    }
    let factors = |r: &Value, pd: f64, ear: f64| match wake {
        Some((w, t)) => (w, t, 1.0),
        None => holtrop_factors(p, r, prop, pd, ear),
    };
    if max_power_kw.is_some_and(|m| !(m > 0.0)) {
        return Err(crate::invalid("max_power_kw", "the installed power must be above 0"));
    }
    let rows: Vec<&Value> = rows.iter().filter(|r| num(&r["v"]) > 0.0).collect();
    if rows.is_empty() {
        return Err(crate::invalid("speed_first_kn", "no speed above 0"));
    }
    let (rho, d, z) = (p.rho, prop.d, prop.z);
    let mut notes: Vec<String> = Vec::new();
    let h = p.ta - prop.hub_height();
    if h <= 0.0 {
        return Err(invalid(format!("the shaft centre ({:.3} m) is above the waterline at AP ({:.3} m)", prop.hub_height(), p.ta)));
    }
    if prop.hub_height() + d / 2.0 > p.ta {
        notes.push("the propeller tip comes above the waterline at AP".into());
    }
    if p.sapp <= 0.0 && wake.is_none() {
        notes.push("SAPP is 0: RT has no drag of shafts, struts, rudders or thruster bodies; \
                    give the appendages, they can be a large part of RT on a small craft".into());
    }
    let ds = design_speed.unwrap_or_else(|| rows.iter().map(|r| num(&r["speed"])).fold(f64::MIN, f64::max));
    let drow = *rows.iter().min_by(|a, b| (num(&a["speed"]) - ds).abs().total_cmp(&(num(&b["speed"]) - ds).abs())).unwrap();
    if (num(&drow["speed"]) - ds).abs() > 1e-9 {
        notes.push(format!("the design speed {ds} kn is not a row: the row at {} kn is used", num(&drow["speed"])));
    }
    let mut ear = prop.ear.unwrap_or(0.6);
    let mut pd = prop.pd.unwrap_or(1.0);
    let mut optimum = false;
    for _ in 0..30 {
        let (w, t, _) = factors(drow, pd, ear);
        let (thrust, va) = requirement(drow, w, t, prop);
        let old = (pd, ear);
        if prop.ear.is_none() {
            ear = keller(thrust / 1e3, d, z, h, prop.k(), rho).clamp(EAR_RANGE.0, EAR_RANGE.1);
        }
        let c = thrust / (rho * va * va * d * d);
        if let Some(x) = prop.pd {
            pd = x;
        } else if let Some(rpm) = prop.rpm {
            let j = va / (rpm / 60.0 * d);
            pd = bisect(|x| open_water(j, x, ear, prop).0 - c * j * j, PD_RANGE.0, PD_RANGE.1).ok_or_else(|| invalid(
                format!("no P/D in {PD_RANGE:?} gives the thrust at {rpm} rpm: change the rpm or D")))?;
        } else {
            pd = golden(|x| eta0_at(c, x, ear, prop), PD_RANGE.0, PD_RANGE.1);
            optimum = true;
        }
        if (pd - old.0).abs() < 1e-9 && (ear - old.1).abs() < 1e-9 {
            break;
        }
    }
    if optimum && (pd - PD_RANGE.0).min(PD_RANGE.1 - pd) < 1e-3 {
        notes.push(format!("the highest η0 is at the end of the P/D range ({pd:.2}): give the rpm or the P/D"));
    }
    if prop.ear.is_none() && ear <= EAR_RANGE.0 + 1e-9 {
        notes.push(format!("Keller gives less than AE/A0 {}: the smallest B-series AE/A0 is used", EAR_RANGE.0));
    }
    if !(Z_RANGE.0..=Z_RANGE.1).contains(&z) {
        notes.push(format!("Z = {z} is outside the B-series ({} to {})", Z_RANGE.0, Z_RANGE.1));
    }
    if !(EAR_RANGE.0 - 1e-9..=EAR_RANGE.1 + 1e-9).contains(&ear) {
        notes.push(format!("AE/A0 = {ear:.3} is outside the B-series ({} to {})", EAR_RANGE.0, EAR_RANGE.1));
    }
    if !(PD_RANGE.0 - 1e-9..=PD_RANGE.1 + 1e-9).contains(&pd) {
        notes.push(format!("P/D = {pd:.3} is outside the B-series ({} to {})", PD_RANGE.0, PD_RANGE.1));
    }

    let mut points = Vec::new();
    for r in &rows {
        let (w, t, etar) = factors(r, pd, ear);
        let (thrust, va) = requirement(r, w, t, prop);
        let c = thrust / (rho * va * va * d * d);
        let j = solve_j(c, pd, ear, prop).ok_or_else(|| invalid(format!("P/D {pd:.3}: the propeller gives no thrust")))?;
        let (kt, kq) = open_water(j, pd, ear, prop);
        let n = va / (j * d);
        let e0 = eta0(j, kt, kq);
        let etah = (1.0 - t) / (1.0 - w);
        let etad = e0 * etah * etar;
        let pe = num(&r["pe"]);
        let pdk = pe / etad;
        let ps = pdk / prop.eta_s;
        let pb = ps / prop.eta_g;
        let kel = keller(thrust / 1e3, d, z, h, prop.k(), rho);
        let mut pn: Vec<String> = Vec::new();
        if ear < kel - 1e-9 {
            pn.push(format!("AE/A0 {ear:.3} is below Keller's {kel:.3}: risk of cavitation"));
        }
        if !(0.05..=1.6).contains(&j) {
            pn.push(format!("J = {j:.3} is near the end of the B-series data"));
        }
        let speed = num(&r["speed"]);
        if let Some(m) = max_power_kw.filter(|m| pb > *m) {
            pn.push(format!("PB {pb:.3} kW is above the installed power {m:.3} kW: the ship cannot make {speed:.2} kn"));
        }
        let (fkh, end, range) = match fuel {
            Some(f) => {
                let fkh = (pb * (1.0 + f.margin / 100.0) + f.aux_kw) * f.sfc / 1e3;
                let end = f.mass * 1e3 * (1.0 - f.reserve / 100.0) / fkh;
                (json!(fkh), json!(end), json!(end * speed))
            }
            None => (Value::Null, Value::Null, Value::Null),
        };
        points.push(json!({"speed": speed, "rt": r["rt"], "pe": pe, "w": w, "t": t, "etar": etar, "J": j, "kt": kt,
            "kq": kq, "eta0": e0, "etah": etah, "etad": etad, "rpm": n * 60.0, "thrust": thrust / 1e3,
            "torque": kq * rho * n * n * d.powi(5) / 1e3, "pd_kw": pdk, "ps_kw": ps, "pb_kw": pb, "keller": kel,
            "fuel_kg_h": fkh, "endurance_h": end, "range_nm": range, "notes": pn}));
    }
    Ok(json!({"D": d, "Z": z, "count": prop.count, "pd": pd, "ear": ear, "design_speed": num(&drow["speed"]),
              "hub_immersion": h, "points": points, "notes": notes}))
}

/// The propulsion result as text for a note.
pub fn text(title: &str, res: &Value, cond: &Value, fuel: &Value, u: crate::units::Units) -> String {
    let n = |v: &Value| num(v);
    let screws = if n(&res["count"]) > 1.5 { "twin screw" } else { "single screw" };
    let mut out = format!("{title} (Holtrop-Mennen 1982, Wageningen B-series, Keller)\n");
    if let Some(c) = cond["condition"].as_str() {
        out.push_str(&format!("Condition {c}: T AP {:.3} m, T FP {:.3} m\n", n(&cond["draft_ap"]), n(&cond["draft_fp"])));
    }
    out.push_str(&format!("{screws}: D {:.3} m  Z {}  P/D {:.3}  AE/A0 {:.3}  design speed {} kn  shaft immersion {:.3} m\n",
        n(&res["D"]), n(&res["Z"]), n(&res["pd"]), n(&res["ear"]), n(&res["design_speed"]), n(&res["hub_immersion"])));
    if !fuel.is_null() {
        out.push_str(&format!("Fuel {:.2} t, SFC {} g/kWh, reserve {} %, sea margin {} %, other loads {} kW\n",
            n(&fuel["mass"]), n(&fuel["sfc"]), n(&fuel["reserve"]), n(&fuel["margin"]), n(&fuel["aux_kw"])));
    }
    let pts = res["points"].as_array().cloned().unwrap_or_default();
    let (k, _, pu) = u.force_power(pts.iter().map(|q| n(&q["pb_kw"])).fold(0.0, f64::max) < 1.0);
    out.push_str(&format!("V (kn)  w      t      J      η0     ηD     rpm     PB ({pu})  Range (nm)\n"));
    let pts = crate::resistance::scaled(&pts, &["pb_kw"], k);
    for q in &pts {
        let range = q["range_nm"].as_f64().map(|v| format!("{v:.0}")).unwrap_or_else(|| "-".into());
        out.push_str(&format!("{:6.2}  {:.3}  {:.3}  {:.3}  {:.3}  {:.3}  {:6.1}  {:7.1}  {range}\n",
            n(&q["speed"]), n(&q["w"]), n(&q["t"]), n(&q["J"]), n(&q["eta0"]), n(&q["etad"]), n(&q["rpm"]), n(&q["pb_kw"])));
    }
    let mut notes: Vec<String> = Vec::new();
    for v in res["notes"].as_array().into_iter().flatten().chain(pts.iter().flat_map(|q| q["notes"].as_array().into_iter().flatten())) {
        if let Some(t) = v.as_str().filter(|t| !notes.iter().any(|n| n == t)) {
            notes.push(t.to_string());
        }
    }
    if !notes.is_empty() {
        out.push_str(&format!("Notes: {}\n", notes.join("; ")));
    }
    out.trim_end().to_string()
}

// -- battery (EL1) ------------------------------------------------------------------------------

use marinekit_core::energy::{Battery, BatteryInput, Drive, EnergyResult, InputError, MotorEta, battery_range};

/// The η_G below which a note says that the motor loss can be counted two times.
pub const ETA_G_BATTERY: f64 = 0.9;

/// The dialog field of a `marinekit_core::energy` input.
fn field_of(e: &InputError) -> &'static str {
    match e.field {
        "energy" => "battery_kwh",
        "voltage" => "pack_v",
        "dod" => "dod_pct",
        "soh" => "soh_pct",
        "reserve" => "battery_reserve_pct",
        "motor_rated" => "motor_rated_kw",
        "hotel" => "hotel_kw",
        "margin" => "margin_pct",
        f => f,
    }
}

fn input_error(e: InputError) -> PluginError {
    crate::invalid(field_of(&e), e.reason)
}

/// The battery and the drive of a `propulsion` run with `power_source` "battery", or None.
pub fn battery_inputs(p: &Value) -> Result<Option<(Battery, Drive)>, PluginError> {
    if p["power_source"].as_str() != Some("battery") {
        return Ok(None);
    }
    let n = |k: &str| p[k].as_f64();
    let energy = n("battery_kwh").filter(|v| *v > 0.0).ok_or_else(|| crate::invalid("battery_kwh", "give the battery energy"))?;
    let battery = Battery::new(&BatteryInput {
        energy, voltage: n("pack_v"), chemistry: p["chemistry"].as_str().map(str::to_string), dod: n("dod_pct"),
        soh: n("soh_pct"), temp_factor: n("temp_factor"), eta_bus: n("eta_bus"), c_rate: n("c_rate"),
        peukert: n("peukert"), rated_hours: n("rated_hours"), reserve: n("battery_reserve_pct"),
    }).map_err(input_error)?;
    let motor_eta = match &p["motor_eta"] {
        Value::Null => MotorEta::Constant(0.92),
        Value::Number(x) => MotorEta::parse(&x.to_string()).map_err(input_error)?,
        v => MotorEta::parse(v.as_str().unwrap_or("")).map_err(input_error)?,
    };
    let drive = Drive {
        motor_rated: n("motor_rated_kw").filter(|v| *v > 0.0), motor_eta, ctrl_eta: n("ctrl_eta").unwrap_or(0.97),
        hotel: n("hotel_kw").unwrap_or(0.0), margin: n("margin_pct").unwrap_or(15.0), electrical: false,
    };
    drive.check().map_err(input_error)?;
    Ok(Some((battery, drive)))
}

/// The battery result at each point of the `propulsion` result `res` (as Python `add_battery`): it
/// fills `endurance_h` and `range_nm` of the points and adds the battery notes.
pub fn add_battery(res: &mut Value, battery: &Battery, drive: &Drive, eta_g: f64) -> Result<EnergyResult, PluginError> {
    let rows: Vec<(f64, Option<f64>)> = res["points"].as_array().into_iter().flatten()
        .map(|q| (num(&q["speed"]), q["pb_kw"].as_f64())).collect();
    let energy = battery_range(&rows, battery, drive).map_err(input_error)?;
    for q in res["points"].as_array_mut().into_iter().flatten() {
        let v = num(&q["speed"]);
        if let Some(e) = energy.points.iter().find(|e| e.speed == v) {
            q["endurance_h"] = json!(e.endurance_h);
            q["range_nm"] = json!(e.range_nm);
            let notes = q["notes"].as_array_mut().expect("notes");
            for t in &e.notes {
                if !notes.iter().any(|x| x == t) {
                    notes.push(json!(t));
                }
            }
        }
    }
    let notes = res["notes"].as_array_mut().expect("notes");
    let mut add = |t: String| {
        if !notes.iter().any(|x| *x == t) {
            notes.push(json!(t));
        }
    };
    if eta_g < ETA_G_BATTERY {
        add(format!("ηG {eta_g} and the motor efficiency are both below 1: the motor loss can be counted two times \
                     (with a battery, put the motor in the motor efficiency and keep ηG for a gearbox)"));
    }
    if let Some(mid) = energy.points.get(energy.points.len() / 2) {
        if drive.hotel / battery.eta_bus > 0.5 * mid.p_draw_kw {
            add(format!("the hotel load is more than half of the battery power at {} kn", mid.speed));
        }
    }
    for t in &energy.notes {
        add(t.clone());
    }
    Ok(energy)
}

/// The battery part of the propulsion note.
pub fn battery_text(energy: &Value, u: crate::units::Units) -> String {
    let n = |v: &Value| num(v);
    let b = &energy["battery"];
    let d = &energy["drive"];
    let pts = energy["points"].as_array().cloned().unwrap_or_default();
    let small = pts.iter().map(|q| n(&q["p_draw_kw"])).fold(0.0, f64::max) < 1.0;
    let (k, _, pu) = u.force_power(small);
    let eu = if pu == "W" { "Wh" } else { "kWh" };
    let chem = match b["chemistry"].as_str().unwrap_or("") { "lfp" => "LFP", "nmc" => "NMC", "lead" => "lead-acid", c => c };
    let eta = match &d["motor_eta"] {
        Value::Array(a) => a.iter().map(|x| format!("{}:{}", n(&x[0]), n(&x[1]))).collect::<Vec<_>>().join(", "),
        v => format!("{}", n(v)),
    };
    let mut out = format!("Battery {chem}: {:.1} {eu} nominal, {:.1} {eu} usable (DoD {} %, SoH {} %, cold factor {}, reserve {} %), {} V\n",
        n(&b["energy"]) * k, n(&b["usable_energy"]) * k, n(&b["dod"]), n(&b["soh"]), n(&b["temp_factor"]), n(&b["reserve"]), n(&b["voltage"]));
    out.push_str(&format!("Drive: motor efficiency {eta}, controller {}, BMS and cables {}, hotel {:.1} {pu}, sea margin {} %\n",
        n(&d["ctrl_eta"]), n(&b["eta_bus"]), n(&d["hotel"]) * k, n(&d["margin"])));
    out.push_str(&format!("V (kn)  P batt ({pu})  I (A)    C-rate  Endurance (h)  Range (nm)  {eu}/nm\n"));
    for q in &pts {
        out.push_str(&format!("{:6.2}  {:12.1}  {:7.1}  {:6.2}  {:13.2}  {:10.1}  {:.2}\n", n(&q["speed"]), n(&q["p_draw_kw"]) * k,
            n(&q["current_a"]), n(&q["c_rate"]), n(&q["endurance_h"]), n(&q["range_nm"]), n(&q["energy_per_nm"]) * k));
    }
    if let Some(best) = energy["best_range"].as_object() {
        out.push_str(&format!("Best range {:.1} nm at {:.2} kn{}\n", n(&best["range_nm"]), n(&best["speed_kn"]),
            if best["from_fit"].as_bool() == Some(true) { "" } else { " (a row of the table)" }));
    }
    out.trim_end().to_string()
}

// -- thrusters from a data sheet (EL2) ---------------------------------------------------------------

use marinekit_core::thruster::{SAFE_SIDE_NOTE, Thruster, thruster_points};

/// The built-in thruster table: Blue Robotics T200 at 16 V (public performance data, September 2019).
pub const T200_16V: &str = include_str!("../data/t200-16v.csv");

/// The thruster of a `propulsion` run with `drive` "thruster" (as Python `thruster_inputs`).
/// `read` gives the text of a CSV file in the export folder.
pub fn thruster_inputs(p: &Value, read: impl Fn(&str) -> Result<String, PluginError>) -> Result<Thruster, PluginError> {
    let text = match p["thruster_data"].as_str().unwrap_or("t200_16v") {
        "t200_16v" => T200_16V.to_string(),
        _ => {
            let name = p["thruster_file"].as_str().map(str::trim).filter(|s| !s.is_empty())
                .ok_or_else(|| crate::invalid("thruster_file", "give the CSV file name in the export folder"))?;
            if name.contains("..") || name.starts_with('/') {
                return Err(crate::invalid("thruster_file", "give a file name in the export folder"));
            }
            read(name)?
        }
    };
    let count = p["thruster_count"].as_u64().unwrap_or(1) as u32;
    let v_max = p["thruster_vmax_kn"].as_f64().unwrap_or(7.0);
    let voltage = p["thruster_volts"].as_f64().filter(|v| *v > 0.0)
        .or((p["thruster_data"].as_str().unwrap_or("t200_16v") == "t200_16v").then_some(16.0));
    Thruster::from_csv(&text, v_max, count, voltage, None).map_err(|e| crate::invalid(match e.field {
        "thruster_table" => "thruster_file", f => f }, e.reason))
}

/// The thruster points at each resistance row, as JSON, and the notes (as Python `thruster_notes`).
pub fn thruster_run(rows: &[Value], th: &Thruster, w: f64, t: f64, margin: f64) -> Result<(Vec<Value>, Vec<String>), PluginError> {
    let rows: Vec<(f64, f64, f64)> = rows.iter().map(|r| (num(&r["speed"]), num(&r["rt"]), num(&r["pe"]))).collect();
    let pts = thruster_points(&rows, th, w, t, margin).map_err(|e| crate::invalid("thruster_w", e.reason))?;
    let mut notes = th.notes.clone();
    if th.speed_table.is_none() {
        notes.push(SAFE_SIDE_NOTE.to_string());
    }
    let slow: Vec<String> = pts.iter().filter(|q| q.power_w.is_none()).map(|q| format!("{}", q.speed)).collect();
    if !slow.is_empty() {
        notes.push(format!("the thrusters cannot give the thrust at {} kn", slow.join(", ")));
    }
    Ok((pts.iter().map(|q| q.to_json()).collect(), notes))
}

/// The thruster part of the propulsion note.
pub fn thruster_text(out: &Value, u: crate::units::Units) -> String {
    let th = &out["thruster"];
    let mut s = format!("Thrusters from a data sheet: {} x, {} table points, zero thrust at {} kn (full power).\n",
                        th["count"], th["points"], th["v_max"]);
    let (k, _, pu) = u.force_power(out["points"].as_array().into_iter().flatten()
        .map(|q| q["pb_kw"].as_f64().unwrap_or(0.0)).fold(0.0, f64::max) < 1.0);
    for q in out["points"].as_array().into_iter().flatten() {
        match q["pb_kw"].as_f64() {
            Some(pb) => s.push_str(&format!("{} kn: thrust {:.1} N each, {:.0} W each, {:.0} % load, all {:.3} {pu}\n",
                                            q["speed"], num(&q["thrust"]) * 1e3, num(&q["power_w"]), num(&q["load_pct"]), pb * k)),
            None => s.push_str(&format!("{} kn: the thrusters cannot give the thrust\n", q["speed"])),
        }
    }
    s
}

// -- planing hulls (EL3) -----------------------------------------------------------------------------

/// The Savitsky rows with a result, as rows for `propulsion` and the thrusters (speed, v, rt, pe,
/// notes), and a note for the speeds with none (as Python `planing_rows`).
pub fn planing_rows(rows: &[Value]) -> (Vec<Value>, Vec<String>) {
    let (mut out, mut none) = (Vec::new(), Vec::new());
    for r in rows {
        match (r["rt"].as_f64(), r["pe"].as_f64()) {
            (Some(rt), Some(pe)) => {
                let v = num(&r["speed"]);
                out.push(json!({"speed": v, "v": v * 1852.0 / 3600.0, "rt": rt, "pe": pe, "notes": r["notes"]}));
            }
            _ => none.push(format!("{}", num(&r["speed"]))),
        }
    }
    let notes = if none.is_empty() { vec![] } else { vec![format!("Savitsky gives no result at {} kn: no power there", none.join(", "))] };
    (out, notes)
}

/// Bow-up trim (degrees) from the largest thrust above which `drive_checks` gives a note (as Python).
pub const TRIM_LIMIT: f64 = 2.0;
/// Tip immersion (fraction of D) below which `drive_checks` gives a ventilation note (as Python).
pub const TIP_LIMIT: f64 = 0.25;

/// The thrust against the weight of the craft and the propeller tip immersion, as Python
/// `drive_checks`: the trim is T·(VCG − z) / (Δ·g·GMl), GMl = KB + BMl − VCG; G at the mean draft
/// when there is no VCG. `waterplane`: (KB, BMl) at the mean draft. `trim` false: planing hull.
#[allow(clippy::too_many_arguments)]
pub fn drive_checks(thrust_n: f64, z_shaft: f64, d: f64, draft_ap: f64, draft: f64, displacement_t: f64,
                    waterplane: Option<(f64, f64)>, vcg: Option<f64>, trim: bool) -> (Value, Vec<String>) {
    let weight = displacement_t * 1000.0 * G;
    let zg = vcg.unwrap_or(draft);
    let g_from = if vcg.is_none() { "waterline" } else { "VCG" };
    let tip = draft_ap - z_shaft - d / 2.0;
    let mut out = json!({"thrust_n": thrust_n, "weight_n": weight,
        "thrust_weight": if weight > 0.0 { json!(thrust_n / weight) } else { Value::Null },
        "shaft_height": z_shaft, "g_height": zg, "g_from": g_from, "gml": null, "trim_deg": null,
        "tip_immersion": tip, "tip_immersion_d": tip / d});
    let mut notes = Vec::new();
    if (0.0..TIP_LIMIT * d).contains(&tip) {
        notes.push(format!("the propeller tip is only {tip:.3} m ({:.2} D) below the waterline at AP: it can ventilate \
                            at heavy loading (low speed, full power) or in waves; put the shaft deeper than {:.3} m above the keel",
                           tip / d, draft_ap - TIP_LIMIT * d - d / 2.0));
    }
    if let (true, Some((kb, bml)), true) = (trim, waterplane, weight > 0.0) {
        let gml = kb + bml - zg;
        out["gml"] = json!(gml);
        if gml > 0.0 {
            let deg = (thrust_n * (zg - z_shaft) / (weight * gml)).to_degrees();
            out["trim_deg"] = json!(deg);
            if deg > TRIM_LIMIT {
                notes.push(format!("at full thrust ({thrust_n:.0} N, {:.2} of the weight) the thrust line {:.3} m below G trims \
                                    the craft {deg:.1}° bow-up (static estimate, G from the {g_from}): put the thrust line nearer \
                                    to G, or limit the thrust", thrust_n / weight, zg - z_shaft));
            }
        }
    }
    (out, notes)
}

#[cfg(test)]
mod drive_check_tests {
    use super::*;

    #[test]
    fn drive_checks_by_hand() {
        let (out, notes) = drive_checks(2000.0, 0.1, 0.3, 0.6, 0.5, 1.0, Some((0.3, 5.0)), Some(0.5), true);
        let deg = (2000.0 * 0.4 / (1000.0 * G * 4.8)).to_degrees();
        assert!((out["trim_deg"].as_f64().unwrap() - deg).abs() < 1e-12 && notes.is_empty());
        let (out, notes) = drive_checks(20000.0, 0.1, 0.3, 0.6, 0.5, 1.0, Some((0.3, 5.0)), None, true);
        assert!(out["trim_deg"].as_f64().unwrap() > TRIM_LIMIT && notes.len() == 1 && notes[0].contains("bow-up"));
        let (_, notes) = drive_checks(200.0, 0.40, 0.3, 0.6, 0.5, 1.0, Some((0.3, 5.0)), Some(0.5), true);
        assert!(notes[0].contains("ventilate") && notes[0].contains("0.375 m above the keel"));
        let (out, _) = drive_checks(2000.0, 0.1, 0.3, 0.6, 0.5, 1.0, Some((0.3, 5.0)), Some(0.5), false);
        assert!(out["trim_deg"].is_null());
    }
}
