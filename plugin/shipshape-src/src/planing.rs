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
    /// m, radius of gyration in pitch; None: no dynamic porpoising check.
    pub r_g: Option<f64>,
}

impl Planing {
    pub fn to_json(&self) -> Value {
        json!({"displacement": self.displacement, "beam": self.beam, "deadrise": self.deadrise, "lcg": self.lcg,
               "vcg": self.vcg, "f": self.f, "epsilon": self.epsilon, "rho": self.rho, "nu": self.nu, "dcf": self.dcf, "r_g": self.r_g})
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
    dynamic_check(p, row, v, notes);
}

/// The dynamic porpoising check of a row, as `planing.dynamic_check`: the heave and pitch modes
/// of the running hull (Faltinsen 2005, section 9.4.1, as coded in OpenPlaning, MIT licence).
fn dynamic_check(p: &Planing, row: &mut Value, v: f64, notes: &mut Vec<String>) {
    let kn = host::num(&row["speed"]);
    let Some(r_g) = p.r_g.filter(|r| *r > 0.0) else { return };
    let Some(vcg) = p.vcg else {
        notes.push(format!("{} kn: no dynamic porpoising check: give the VCG (the general case)", g(kn)));
        return;
    };
    if !(4.0..=40.0).contains(&p.deadrise) {
        notes.push(format!("{} kn: no dynamic porpoising check: deadrise {}° is outside 4° to 40°", g(kn), g(p.deadrise)));
        return;
    }
    let (tau, lk, lc, lam) = (host::num(&row["tau"]), host::num(&row["lk"]), host::num(&row["lc"]), host::num(&row["lam"]));
    if !(lc > 0.0) {
        notes.push(format!("{} kn: no dynamic porpoising check: the chines are dry", g(kn)));
        return;
    }
    let (m, b, c) = eom(p, vcg, r_g, tau, lk, lc, lam, v);
    let worst = modes(m, b, c).iter().map(|r| r.0).fold(f64::NEG_INFINITY, f64::max);
    row["dyn_stable"] = json!(worst < 0.0);
    row["settling"] = if worst < 0.0 { json!(3.0 / -worst) } else { Value::Null };
    if worst >= 0.0 {
        notes.push(format!("{} kn: the dynamic check finds a heave-pitch mode that grows: porpoising", g(kn)));
    }
}

/// Γ(x) for x > 0 (Lanczos, g = 7).
fn gamma(x: f64) -> f64 {
    const C: [f64; 9] = [0.999_999_999_999_809_9, 676.520_368_121_885_1, -1_259.139_216_722_402_8, 771.323_428_777_653_1,
                         -176.615_029_162_140_6, 12.507_343_278_686_905, -0.138_571_095_265_720_12,
                         9.984_369_578_019_572e-6, 1.505_632_735_149_311_6e-7];
    if x < 0.5 {
        return std::f64::consts::PI / ((std::f64::consts::PI * x).sin() * gamma(1.0 - x));
    }
    let x = x - 1.0;
    let mut a = C[0];
    let t = x + 7.5;
    for (i, c) in C.iter().enumerate().skip(1) {
        a += c / (x + i as f64);
    }
    (2.0 * std::f64::consts::PI).sqrt() * t.powf(x + 0.5) * (-t).exp() * a
}

/// K of Faltinsen (2005), eq. 9.63 (β degrees).
fn wedge_k(beta: f64) -> f64 {
    let br = beta.to_radians();
    (std::f64::consts::PI / br.sin() * gamma(1.5 - beta / 180.0) / (gamma(1.0 - beta / 180.0).powi(2) * gamma(0.5 + beta / 180.0)) - 1.0) / br.tan()
}

/// The vertical force (N) and the moment about G (N m) at heave `e3` (m) and pitch `e5` (°), as
/// `planing.forces`.
fn forces(p: &Planing, vcg: f64, v: f64, z_wl: f64, tau: f64, e3: f64, e5: f64) -> (f64, f64) {
    let (b, beta, lcg) = (p.beam, p.deadrise, p.lcg);
    let w = p.displacement * 1000.0 * G;
    let t = tau + e5;
    let tr = t.to_radians();
    let lk = (lcg + vcg / tr.tan() - (z_wl + e3) / tr.sin()).max(0.0);
    let mut xs = b / std::f64::consts::PI * beta.to_radians().tan() / tr.tan();
    let mut lc = lk - xs;
    if lc < 0.0 {
        lc = 0.0;
        xs = lk;
    }
    let lam = (lk + lc) / (2.0 * b);
    let cv = v / (G * b).sqrt();
    let cl0 = t.powf(1.1) * (0.012 * lam.sqrt() + 0.0055 * lam.powf(2.5) / (cv * cv));
    let clb = cl0 - 0.0065 * beta * cl0.powf(0.6);
    let mut fz = clb * 0.5 * p.rho * v * v * b * b;
    let mut fx = fz * tr.tan();
    let lp = lam * b * (0.75 - 1.0 / (5.21 * (cv / lam).powi(2) + 2.39));
    let mut m = -fz / tr.cos() * (lcg - lp);
    let st = state(p, v, tau, cv, cl0);
    let alpha = if xs > 0.0 { (b / (2.0 * xs)).atan() } else { std::f64::consts::FRAC_PI_2 };
    let cb = beta.to_radians().cos();
    let (s1, s2) = (xs * xs * alpha.tan() / cb, b * lc / cb);
    let rf = 0.5 * p.rho * st.vm * st.vm * (s1 + s2) * (st.cf + p.dcf);
    let tb = beta.to_radians().tan();
    let lf = if s1 + s2 > 0.0 { (b / 4.0 * tb * s2 + b / 6.0 * tb * s1) / (s1 + s2) } else { 0.0 };
    fx += rf * tr.cos();
    fz -= rf * tr.sin();
    m += rf * (lf - vcg);
    fz -= w;
    let e = p.epsilon.to_radians();
    let thrust = fx / (e + tr).cos();
    fz += thrust * (e + tr).sin();
    m += thrust * p.f;
    (fz, m)
}

type M2 = [[f64; 2]; 2];

/// The mass, damping and restoring matrices, as `planing.eom`.
#[allow(clippy::too_many_arguments)]
fn eom(p: &Planing, vcg: f64, r_g: f64, tau: f64, lk: f64, lc: f64, lam: f64, v: f64) -> (M2, M2, M2) {
    use std::f64::consts::PI;
    let (b, beta, lcg, rho) = (p.beam, p.deadrise, p.lcg, p.rho);
    let mass = p.displacement * 1000.0;
    let tr = tau.to_radians();
    let xs = lk - lc;
    let z_wl = (lcg + vcg / tr.tan() - lk) * tr.sin();
    let tb = beta.to_radians().tan();
    let zmax = 0.5 * b * tb / (xs * tr) - 1.0;
    let k = wedge_k(beta);
    let xg = lk - lcg;
    let kappa = (1.0 + zmax) * tr;
    let a33 = rho * kappa * kappa * k * xs.powi(3) / 3.0;
    let a35 = a33 * (xg - xs * 0.75);
    let a55 = a33 * (xg * xg - 1.5 * xg * xs + 0.6 * xs * xs);
    let c1 = 2.0 * tb * tb / PI * k;
    let (lkb, xsb, xgb) = (lk / b, xs / b, xg / b);
    let w33 = rho * b.powi(3) * c1 * PI / 8.0 * lc / b;
    let w35 = rho * b.powi(4) * (-c1 * PI / 16.0 * (lkb * lkb - xsb * xsb) + xgb * w33 / (rho * b.powi(3)));
    let w55 = rho * b.powi(5) * (c1 * PI / 24.0 * (lkb.powi(3) - xsb.powi(3)) - c1 / 8.0 * PI * xgb * (lkb * lkb - xsb * xsb)
                                 + xgb * xgb * w33 / (rho * b.powi(3)));
    let (aa33, aa35, aa55) = (a33 + w33, a35 + w35, a55 + w55);
    let mm = [[aa33 + mass, aa35], [aa35, aa55 + mass * r_g * r_g]];
    let d = 0.5 * b * tb;
    let a2d = rho * d * d * k;
    let cl0 = tau.powf(1.1) * 0.012 * lam.sqrt();
    let dcl0 = (180.0 / PI).powf(1.1) * 0.0132 * tr.powf(0.1) * lam.sqrt();
    let dclb = dcl0 * (1.0 - 0.0039 * beta * cl0.powf(-0.4));
    let b33 = rho / 2.0 * v * b * b * dclb;
    let bb = [[b33, -v * (aa33 + lcg * a2d)], [b33 * (0.75 * lam * b - lcg), v * lcg * lcg * a2d]];
    let (h3, h5) = (1e-4 * b, 1e-3);
    let diff = |i3: f64, i5: f64, h: f64| {
        let (fp, mp) = forces(p, vcg, v, z_wl, tau, i3 * h3, i5 * h5);
        let (fm, mn) = forces(p, vcg, v, z_wl, tau, -i3 * h3, -i5 * h5);
        ((fp - fm) / (2.0 * h), (mp - mn) / (2.0 * h))
    };
    let (f3, m3) = diff(1.0, 0.0, h3);
    let (f5, m5) = diff(0.0, 1.0, h5);
    let per_rad = 180.0 / PI;
    (mm, bb, [[-f3, -f5 * per_rad], [-m3, -m5 * per_rad]])
}

/// The 4 roots (re, im) of det(M s² + B s + C) = 0, as `planing.modes`.
pub fn modes(m: M2, b: M2, c: M2) -> Vec<(f64, f64)> {
    let poly = |i: usize, j: usize| [m[i][j], b[i][j], c[i][j]];
    let mul = |a: [f64; 3], q: [f64; 3]| {
        let mut out = [0.0; 5];
        for (i, x) in a.iter().enumerate() {
            for (j, y) in q.iter().enumerate() {
                out[i + j] += x * y;
            }
        }
        out
    };
    let (pa, pb) = (mul(poly(0, 0), poly(1, 1)), mul(poly(0, 1), poly(1, 0)));
    let coef: Vec<f64> = pa.iter().zip(pb.iter()).map(|(x, y)| x - y).collect();
    quartic_roots(&coef)
}

/// Durand-Kerner, as `planing.quartic_roots`. Complex numbers as (re, im).
fn quartic_roots(c: &[f64]) -> Vec<(f64, f64)> {
    let mulc = |a: (f64, f64), b: (f64, f64)| (a.0 * b.0 - a.1 * b.1, a.0 * b.1 + a.1 * b.0);
    let divc = |a: (f64, f64), b: (f64, f64)| {
        let d = b.0 * b.0 + b.1 * b.1;
        ((a.0 * b.0 + a.1 * b.1) / d, (a.1 * b.0 - a.0 * b.1) / d)
    };
    let a: Vec<f64> = c.iter().map(|x| x / c[0]).collect();
    let n = a.len() - 1;
    let mut roots: Vec<(f64, f64)> = Vec::new();
    let mut z = (1.0, 0.0);
    for _ in 0..n {
        roots.push(z);
        z = mulc(z, (0.4, 0.9));
    }
    for _ in 0..500 {
        let mut done = true;
        for i in 0..n {
            let mut num = (0.0, 0.0);
            for &ak in a.iter() {
                num = mulc(num, roots[i]);
                num.0 += ak;
            }
            let mut den = (1.0, 0.0);
            for j in 0..n {
                if j != i {
                    den = mulc(den, (roots[i].0 - roots[j].0, roots[i].1 - roots[j].1));
                }
            }
            let step = divc(num, den);
            roots[i] = (roots[i].0 - step.0, roots[i].1 - step.1);
            if (step.0 * step.0 + step.1 * step.1).sqrt() > 1e-12 * (1.0 + (roots[i].0.powi(2) + roots[i].1.powi(2)).sqrt()) {
                done = false;
            }
        }
        if done {
            break;
        }
    }
    roots
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn modes_of_the_openplaning_example() {
        // OpenPlaning README (v0.4.9): its EOM matrices give a settling time of 7.097941 s.
        let m = [[501800.8, 67648.82], [67648.82, 2.046024e+07]];
        let b = [[447299.8, -8182636.0], [3078703.0, 2.909537e+07]];
        let c = [[1325673.0, -2390482.0], [4940227.0, 5.375431e+07]];
        let worst = modes(m, b, c).iter().map(|r| r.0).fold(f64::NEG_INFINITY, f64::max);
        assert!((3.0 / -worst - 7.097941).abs() < 1e-4);
    }

    #[test]
    fn gamma_and_k() {
        assert!((gamma(0.5) - std::f64::consts::PI.sqrt()).abs() < 1e-12);
        assert!((gamma(5.0) - 24.0).abs() < 1e-10);
    }

    #[test]
    fn added_mass_and_damping_of_the_openplaning_example() {
        let p = Planing { displacement: 827400.0 / 9.8066 / 1000.0, beam: 7.315, deadrise: 15.0, lcg: 10.67, vcg: Some(7.315 / 7.0),
                          f: 0.0, epsilon: 0.0, rho: 1025.87, nu: 1.19e-6, dcf: 0.0, r_g: Some(6.095) };
        let (m, b, _) = eom(&p, 7.315 / 7.0, 6.095, 2.878945, 28.69256, 17.67617, 3.199428, 13.07);
        let want_m = [[501800.8, 67648.82], [67648.82, 2.046024e+07]];
        let want_b = [[447299.8, -8182636.0], [3078703.0, 2.909537e+07]];
        for i in 0..2 {
            for j in 0..2 {
                assert!((m[i][j] / want_m[i][j] - 1.0).abs() < 1e-5, "M {i}{j}: {}", m[i][j]);
                assert!((b[i][j] / want_b[i][j] - 1.0).abs() < 1e-5, "B {i}{j}: {}", b[i][j]);
            }
        }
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
                             "tau_crit": null, "porpoising": null, "dyn_stable": null, "settling": null, "notes": notes}));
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
                         "pe_bf": null, "tau_crit": null, "porpoising": null, "dyn_stable": null, "settling": null});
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
    let x1 = ext(0).1;
    Ok(json!({"x_transom": x0 / 1000.0, "beam": beam / 1000.0, "deadrise": beta, "keel": keel / 1000.0, "notes": notes,
              "length": (x1 - x0) / 1000.0}))
}

/// The note text.
pub fn text(title: &str, out: &Value, u: crate::units::Units) -> String {
    let i = &out["inputs"];
    let mut t = format!("{title}\nSavitsky (1964); RT B-F = Blount-Fox (1976); τ lim = porpoising limit (Day and Haag); Ts = settling time of the slowest heave-pitch mode (dynamic check, Faltinsen 2005; - : no check or porpoising). Δ {:.2} t, b {:.3} m, β {:.1}°, LCG {:.3} m from the transom{}\n",
                        host::num(&i["displacement"]), host::num(&i["beam"]), host::num(&i["deadrise"]), host::num(&i["lcg"]),
                        i["vcg"].as_f64().map(|v| format!(", VCG {v:.3} m")).unwrap_or_else(|| ", simple case".into()));
    let (k, fu, pu) = crate::resistance::units_for(u, out["rows"].as_array().into_iter().flatten()
        .filter_map(|r| r["rt"].as_f64()).fold(0.0, f64::max));
    t.push_str(&format!("V (kn)  CV     Fn∇    τ (°)  τ lim  Ts (s)  λ      RT ({fu})  RT B-F   PE ({pu})  RT/Δ\n"));
    let mut notes: Vec<String> = Vec::new();
    for r in out["rows"].as_array().into_iter().flatten() {
        match r["tau"].as_f64() {
            Some(tau) => {
                let opt = |key: &str, w: usize, dp: usize, s: f64| r[key].as_f64().map(|v| format!("{:w$.dp$}", v * s)).unwrap_or_else(|| format!("{:>w$}", "-"));
                t.push_str(&format!("{:6.1}  {:5.2}  {}  {tau:5.2}  {}  {}  {:5.2}  {:7.2}  {}  {:7.1}  {:.3}\n", host::num(&r["speed"]),
                                    host::num(&r["cv"]), opt("fnv", 5, 2, 1.0), opt("tau_crit", 5, 2, 1.0), opt("settling", 6, 1, 1.0),
                                    host::num(&r["lam"]),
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
