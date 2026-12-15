//! Planing hull resistance by Savitsky (1964), as `shipshape.planing`. See that module for the
//! equations and the two cases (simple: all forces through G; general: VCG, f and ε given).

use serde_json::{Value, json};

use crate::hydro::Hull;
use crate::{PluginError, host};

pub const KNOT: f64 = 1852.0 / 3600.0;
pub const G: f64 = 9.81;
const CV_PLANING: f64 = 1.5;
const TAU_MIN: f64 = 0.2;
const TAU_MAX: f64 = 25.0;

#[derive(Clone, Debug)]
pub struct Planing {
    pub displacement: f64,
    pub beam: f64,
    pub deadrise: f64,
    pub lcg: f64,
    pub vcg: Option<f64>,
    pub f: f64,
    pub epsilon: f64,
    pub rho: f64,
    pub nu: f64,
    pub dcf: f64,
}

impl Planing {
    pub fn to_json(&self) -> Value {
        json!({"displacement": self.displacement, "beam": self.beam, "deadrise": self.deadrise, "lcg": self.lcg,
               "vcg": self.vcg, "f": self.f, "epsilon": self.epsilon, "rho": self.rho, "nu": self.nu, "dcf": self.dcf})
    }
}

fn ittc(re: f64) -> f64 {
    0.075 / (re.log10() - 2.0).powi(2)
}

pub fn cl0_of(clb: f64, beta: f64) -> f64 {
    if beta == 0.0 || clb <= 0.0 {
        return clb.max(0.0);
    }
    let (mut lo, mut hi) = (clb, clb + 0.0065 * beta * clb.max(1e-6).powf(0.6) * 4.0 + 1.0);
    for _ in 0..200 {
        let mid = 0.5 * (lo + hi);
        if mid - 0.0065 * beta * mid.powf(0.6) < clb { lo = mid } else { hi = mid }
    }
    0.5 * (lo + hi)
}

pub fn lam_of(cl0: f64, tau: f64, cv: f64) -> f64 {
    let t = tau.powf(1.1);
    let g = |l: f64| t * (0.012 * l.sqrt() + 0.0055 * l.powf(2.5) / (cv * cv));
    let (mut lo, mut hi) = (0.0, 1.0);
    while g(hi) < cl0 && hi < 1e4 {
        hi *= 2.0;
    }
    for _ in 0..200 {
        let mid = 0.5 * (lo + hi);
        if g(mid) < cl0 { lo = mid } else { hi = mid }
    }
    0.5 * (lo + hi)
}

struct State {
    lam: f64,
    lp: f64,
    vm: f64,
    re: f64,
    cf: f64,
    s: f64,
    df: f64,
}

fn state(p: &Planing, v: f64, tau: f64, cv: f64, cl0: f64) -> State {
    let (b, beta) = (p.beam, p.deadrise);
    let lam = lam_of(cl0, tau, cv);
    let lp = lam * b * (0.75 - 1.0 / (5.21 * cv * cv / (lam * lam) + 2.39));
    let t = tau.to_radians();
    let x = (0.012 * tau.powf(1.1) * lam.powf(-0.5) - 0.0065 * beta * (0.012 * lam.sqrt() * tau.powf(1.1)).powf(0.6)) / (lam * t.cos());
    let vm = v * (1.0 - x).max(0.0).sqrt();
    let re = vm * lam * b / p.nu;
    let cf = ittc(re.max(1e5));
    let s = lam * b * b / beta.to_radians().cos();
    let df = 0.5 * p.rho * vm * vm * s * (cf + p.dcf);
    State { lam, lp, vm, re, cf, s, df }
}

fn moment(p: &Planing, w: f64, tau: f64, st: &State) -> f64 {
    let Some(vcg) = p.vcg else { return st.lp - p.lcg };
    let (t, e) = (tau.to_radians(), p.epsilon.to_radians());
    let c = p.lcg - st.lp;
    let a = vcg - p.beam * p.deadrise.to_radians().tan() / 4.0;
    w * (c * (1.0 - t.sin() * (t + e).sin()) / t.cos() - p.f * t.sin()) + st.df * (a - p.f)
}

fn resistance(p: &Planing, w: f64, tau: f64, df: f64) -> f64 {
    let t = tau.to_radians();
    if p.vcg.is_none() {
        return w * t.tan() + df / t.cos();
    }
    let th = t + p.epsilon.to_radians();
    let det = t.cos() * th.cos() + t.sin() * th.sin();
    let thrust = (t.cos() * df * t.cos() + t.sin() * (w + df * t.sin())) / det;
    thrust * th.cos()
}

/// Python's "{:g}": 6 significant digits, no trailing zeros.
fn g(v: f64) -> String {
    if v == 0.0 {
        return "0".into();
    }
    let dp = (5 - v.abs().log10().floor() as i32).max(0) as usize;
    let s = format!("{v:.dp$}");
    if s.contains('.') { s.trim_end_matches('0').trim_end_matches('.').to_string() } else { s }
}

/// The factor M of Blount and Fox (1976) on the Savitsky resistance near and above the hump, as
/// `planing.blount_fox`. `lcg_b`: LCG / chine beam.
pub fn blount_fox(lcg_b: f64, fnv: f64) -> f64 {
    0.98 + 2.0 * lcg_b.powf(1.45) * (-2.0 * (fnv - 0.85)).exp() - 3.0 * lcg_b * (-3.0 * (fnv - 0.85)).exp()
}

/// Degrees: the porpoising limit trim (Day and Haag 1952, in Savitsky 1964; cubic fits from
/// OpenPlaning), as `planing.tau_crit`.
pub fn tau_crit(clb: f64, beta: f64) -> f64 {
    let x = (clb / 2.0).sqrt();
    let t0 = -376.37 * x.powi(3) + 329.74 * x * x - 38.485 * x + 1.3415;
    let t10 = -356.05 * x.powi(3) + 314.36 * x * x - 41.674 * x + 3.5786;
    let t20 = -254.51 * x.powi(3) + 239.65 * x * x - 23.936 * x + 3.0195;
    let b = beta;
    t0 * (b - 10.0) * (b - 20.0) / 200.0 - t10 * b * (b - 20.0) / 100.0 + t20 * b * (b - 10.0) / 200.0
}

/// Fn∇, the Blount-Fox factor and the porpoising check of a row with a trim, as `planing.extra`.
fn extra(p: &Planing, row: &mut Value, v: f64, notes: &mut Vec<String>) {
    let kn = host::num(&row["speed"]);
    let vol = p.displacement * 1000.0 / p.rho;
    let fnv = v / (G * vol.cbrt()).sqrt();
    row["fnv"] = json!(fnv);
    if fnv >= 1.0 {
        let m = blount_fox(p.lcg / p.beam, fnv);
        row["m_bf"] = json!(m);
        row["rt_bf"] = json!(m * host::num(&row["rt"]));
        row["pe_bf"] = json!(m * host::num(&row["pe"]));
    } else {
        notes.push(format!("{} kn: Fn∇ {fnv:.2} is below 1.0: no Blount-Fox factor", g(kn)));
    }
    let clb = host::num(&row["clb"]);
    let x = (clb / 2.0).sqrt();
    if x > 0.30 {
        notes.push(format!("{} kn: √(CLβ/2) {x:.3} is above 0.30: no porpoising check (too slow)", g(kn)));
        return;
    }
    let tc = tau_crit(clb, p.deadrise);
    let tau = host::num(&row["tau"]);
    row["tau_crit"] = json!(tc);
    row["porpoising"] = json!(tau > tc);
    if tau > tc {
        notes.push(format!("{} kn: trim {tau:.2}° is above the porpoising limit {tc:.2}°", g(kn)));
    }
    if x < 0.13 {
        notes.push(format!("{} kn: √(CLβ/2) {x:.3} is below 0.13: the porpoising limit is extrapolated", g(kn)));
    }
}

/// The rows (JSON, the keys of `planing.Row`), as `planing.savitsky`.
pub fn savitsky(p: &Planing, speeds: &[f64]) -> Vec<Value> {
    let w = p.displacement * 1000.0 * G;
    let (b, beta) = (p.beam, p.deadrise);
    let mut notes_beta: Vec<String> = if (10.0..=30.0).contains(&beta) { vec![] } else { vec![format!("deadrise {}° is outside 10° to 30°", g(beta))] };
    if beta > 20.0 {
        notes_beta.push(format!("deadrise {}° is above 20°: the porpoising limit is extrapolated", g(beta)));
    }
    let mut rows = Vec::new();
    for &kn in speeds {
        let v = kn * KNOT;
        if v <= 0.0 {
            continue;
        }
        let cv = v / (G * b).sqrt();
        let clb = w / (0.5 * p.rho * v * v * b * b);
        let cl0 = cl0_of(clb, beta);
        let grid: Vec<f64> = (0..=120).map(|i| TAU_MIN + (TAU_MAX - TAU_MIN) * i as f64 / 120.0).collect();
        let vals: Vec<f64> = grid.iter().map(|&t| moment(p, w, t, &state(p, v, t, cv, cl0))).collect();
        let mut tau = None;
        for i in 0..120 {
            if vals[i] == 0.0 || vals[i] * vals[i + 1] < 0.0 {
                let (mut lo, mut hi, mut flo) = (grid[i], grid[i + 1], vals[i]);
                for _ in 0..80 {
                    let mid = 0.5 * (lo + hi);
                    let fm = moment(p, w, mid, &state(p, v, mid, cv, cl0));
                    if fm == 0.0 || (fm < 0.0) == (flo < 0.0) { lo = mid; flo = fm } else { hi = mid }
                }
                tau = Some(0.5 * (lo + hi));
                break;
            }
        }
        let Some(tau) = tau else {
            let mut notes = notes_beta.clone();
            notes.push(format!("{} kn: no trim from 0.2° to 25° balances the moments (LCG too far forward or aft)", g(kn)));
            rows.push(json!({"speed": kn, "cv": cv, "clb": clb, "cl0": cl0, "tau": null, "lam": null, "lp": null, "lk": null,
                             "lc": null, "draft": null, "vm": null, "re": null, "cf": null, "s": null, "df": null, "rt": null,
                             "pe": null, "rt_w": null, "fnv": null, "m_bf": null, "rt_bf": null, "pe_bf": null,
                             "tau_crit": null, "porpoising": null, "notes": notes}));
            continue;
        };
        let st = state(p, v, tau, cv, cl0);
        let rt = resistance(p, w, tau, st.df);
        let t = tau.to_radians();
        let k = b * beta.to_radians().tan() / (2.0 * std::f64::consts::PI * t.tan());
        let (lk, lc) = (st.lam * b + k, st.lam * b - k);
        let mut notes = notes_beta.clone();
        if cv < CV_PLANING {
            notes.push(format!("{} kn: CV {cv:.2} is below {CV_PLANING}: the hull is not planing yet (hump or slower)", g(kn)));
        } else if !(0.60..=13.0).contains(&cv) {
            notes.push(format!("{} kn: CV {cv:.2} is outside 0.6 to 13", g(kn)));
        }
        if !(2.0..=15.0).contains(&tau) {
            notes.push(format!("{} kn: trim {tau:.2}° is outside 2° to 15°", g(kn)));
        }
        if st.lam > 4.0 {
            notes.push(format!("{} kn: λ {:.2} is more than 4", g(kn), st.lam));
        }
        if lc < 0.0 {
            notes.push(format!("{} kn: the chines are dry (wetted chine length < 0)", g(kn)));
        }
        let mut row = json!({"speed": kn, "cv": cv, "clb": clb, "cl0": cl0, "tau": tau, "lam": st.lam, "lp": st.lp, "lk": lk,
                         "lc": lc, "draft": lk * t.sin(), "vm": st.vm, "re": st.re, "cf": st.cf, "s": st.s, "df": st.df / 1000.0,
                         "rt": rt / 1000.0, "pe": rt * v / 1000.0, "rt_w": rt / w, "fnv": null, "m_bf": null, "rt_bf": null,
                         "pe_bf": null, "tau_crit": null, "porpoising": null});
        extra(p, &mut row, v, &mut notes);
        row["notes"] = json!(notes);
        rows.push(row);
    }
    rows
}

/// The transom, the chine beam and the deadrise at the section at the LCG (m, ship frame), as
/// `planing.measure`.
pub fn measure(hull: &Hull, lcg: f64) -> Result<Value, PluginError> {
    let fr = hull.frame;
    let whole = host::measure(&hull.bodies)?;
    let ext = |k: usize| whole.iter().map(|b| fr.extent(b.lo, b.hi, k)).fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let x0 = ext(0).0;
    let (z_lo, z_hi) = ext(2);
    let x = lcg * 1000.0;
    let zs: Vec<f64> = (0..161).map(|i| z_lo + (z_hi - z_lo) * i as f64 / 160.0).collect();
    let hb = crate::resistance::half_breadths(hull, &whole, &zs.iter().map(|&z| (x, z)).collect::<Vec<_>>())?;
    let Some(i0) = hb.iter().position(|v| *v > 0.0) else {
        return Err(crate::invalid("lcg_m", format!("no hull section at the LCG (x = {lcg:.3} m)")));
    };
    let keel = zs[i0.saturating_sub(1)];
    let beam = hb.iter().copied().fold(0.0, f64::max) * 2.0;
    let (h1, h2) = (keel + 0.03 * beam, keel + 0.10 * beam);
    let y = crate::resistance::half_breadths(hull, &whole, &[(x, h1), (x, h2)])?;
    let mut notes = vec!["the chine beam is the largest breadth of the section at the LCG; for a flared hull give the chine beam".to_string()];
    let beta = if y[1] <= y[0] {
        notes.push("the bottom does not widen above the keel at the LCG: deadrise 0; give the deadrise".into());
        0.0
    } else {
        (h2 - h1).atan2(y[1] - y[0]).to_degrees()
    };
    Ok(json!({"x_transom": x0 / 1000.0, "beam": beam / 1000.0, "deadrise": beta, "keel": keel / 1000.0, "notes": notes}))
}

/// The note text.
pub fn text(title: &str, out: &Value, u: crate::units::Units) -> String {
    let i = &out["inputs"];
    let mut t = format!("{title}\nSavitsky (1964); RT B-F = Blount-Fox (1976); τ lim = porpoising limit (Day and Haag). Δ {:.2} t, b {:.3} m, β {:.1}°, LCG {:.3} m from the transom{}\n",
                        host::num(&i["displacement"]), host::num(&i["beam"]), host::num(&i["deadrise"]), host::num(&i["lcg"]),
                        i["vcg"].as_f64().map(|v| format!(", VCG {v:.3} m")).unwrap_or_else(|| ", simple case".into()));
    let (k, fu, pu) = crate::resistance::units_for(u, out["rows"].as_array().into_iter().flatten()
        .filter_map(|r| r["rt"].as_f64()).fold(0.0, f64::max));
    t.push_str(&format!("V (kn)  CV     Fn∇    τ (°)  τ lim  λ      RT ({fu})  RT B-F   PE ({pu})  RT/Δ\n"));
    let mut notes: Vec<String> = Vec::new();
    for r in out["rows"].as_array().into_iter().flatten() {
        match r["tau"].as_f64() {
            Some(tau) => {
                let opt = |key: &str, w: usize, dp: usize, s: f64| r[key].as_f64().map(|v| format!("{:w$.dp$}", v * s)).unwrap_or_else(|| format!("{:>w$}", "-"));
                t.push_str(&format!("{:6.1}  {:5.2}  {}  {tau:5.2}  {}  {:5.2}  {:7.2}  {}  {:7.1}  {:.3}\n", host::num(&r["speed"]),
                                    host::num(&r["cv"]), opt("fnv", 5, 2, 1.0), opt("tau_crit", 5, 2, 1.0), host::num(&r["lam"]),
                                    host::num(&r["rt"]) * k, opt("rt_bf", 7, 2, k), host::num(&r["pe"]) * k, host::num(&r["rt_w"])))
            }
            None => t.push_str(&format!("{:6.1}  {:5.2}  -\n", host::num(&r["speed"]), host::num(&r["cv"]))),
        }
        for n in r["notes"].as_array().into_iter().flatten().filter_map(Value::as_str) {
            if !notes.iter().any(|m| m == n) {
                notes.push(n.to_string());
            }
        }
    }
    if !notes.is_empty() {
        t.push_str(&format!("Notes: {}\n", notes.join("; ")));
    }
    t.push_str("Results are not from approved software. Check them before design use.");
    t
}
