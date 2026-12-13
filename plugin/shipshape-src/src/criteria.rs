//! Stability criteria (spec ST-04 to ST-06), as `shipshape.criteria`.
//!
//! The plugin has the IMO 2008 IS Code, Part A, 2.2 set. The weather criterion (Part A, 2.3)
//! needs the windage of the design, which is not in the plugin yet (docs/phase3.md).
//! Between the computed heels, GZ is a natural cubic spline.

use serde_json::{Value, json};

/// A natural cubic spline through (x, y).
pub struct Spline {
    x: Vec<f64>,
    y: Vec<f64>,
    m: Vec<f64>,
}

impl Spline {
    pub fn new(x: &[f64], y: &[f64]) -> Result<Spline, String> {
        let n = x.len();
        if n < 2 || x.windows(2).any(|w| w[1] <= w[0]) {
            return Err("the heels must rise".into());
        }
        let h: Vec<f64> = x.windows(2).map(|w| w[1] - w[0]).collect();
        let mut m = vec![0.0; n];
        if n > 2 {
            // The tridiagonal system for the inside points (m = 0 at the ends), by the Thomas method.
            let k = n - 2;
            let (mut c, mut d) = (vec![0.0; k], vec![0.0; k]);
            for j in 0..k {
                let i = j + 1;
                let a = h[i - 1];
                let b = 2.0 * (h[i - 1] + h[i]);
                let cc = h[i];
                let r = 6.0 * ((y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1]);
                let (cp, dp) = if j == 0 { (0.0, 0.0) } else { (c[j - 1], d[j - 1]) };
                let den = b - if j == 0 { 0.0 } else { a * cp };
                c[j] = cc / den;
                d[j] = (r - if j == 0 { 0.0 } else { a * dp }) / den;
            }
            for j in (0..k).rev() {
                m[j + 1] = d[j] - if j + 1 < k { c[j] * m[j + 2] } else { 0.0 };
            }
        }
        Ok(Spline { x: x.to_vec(), y: y.to_vec(), m })
    }

    fn seg(&self, t: f64) -> usize {
        let first_ge = self.x.iter().position(|&v| v >= t).unwrap_or(self.x.len());
        (first_ge as isize - 1).clamp(0, self.x.len() as isize - 2) as usize
    }

    pub fn at(&self, t: f64) -> f64 {
        let i = self.seg(t);
        let (x, y, m) = (&self.x, &self.y, &self.m);
        let h = x[i + 1] - x[i];
        let (a, b) = (x[i + 1] - t, t - x[i]);
        m[i] * a.powi(3) / (6.0 * h) + m[i + 1] * b.powi(3) / (6.0 * h)
            + (y[i] / h - m[i] * h / 6.0) * a + (y[i + 1] / h - m[i + 1] * h / 6.0) * b
    }

    /// ∫ from lo to hi, exact for the spline (Simpson's rule on each cubic piece).
    pub fn integral(&self, lo: f64, hi: f64) -> f64 {
        if hi <= lo {
            return 0.0;
        }
        let mut cuts = vec![lo];
        cuts.extend(self.x.iter().copied().filter(|&v| lo < v && v < hi));
        cuts.push(hi);
        cuts.windows(2).map(|w| (w[1] - w[0]) / 6.0 * (self.at(w[0]) + 4.0 * self.at((w[0] + w[1]) / 2.0) + self.at(w[1]))).sum()
    }

    /// The largest value on [lo, hi] and where it is (dense search, then golden section).
    pub fn maximum(&self, lo: f64, hi: f64) -> (f64, f64) {
        let n = 2001;
        let ts: Vec<f64> = (0..n).map(|i| lo + (hi - lo) * i as f64 / (n - 1) as f64).collect();
        let mut k = 0;
        let mut best = f64::NEG_INFINITY;
        for (i, &t) in ts.iter().enumerate() {
            let v = self.at(t);
            if v > best {
                best = v;
                k = i;
            }
        }
        let (mut a, mut b) = (ts[k.saturating_sub(1)], ts[(k + 1).min(n - 1)]);
        let g = (5f64.sqrt() - 1.0) / 2.0;
        for _ in 0..60 {
            let (c, d) = (b - g * (b - a), a + g * (b - a));
            if self.at(c) > self.at(d) {
                b = d;
            } else {
                a = c;
            }
        }
        let t = (a + b) / 2.0;
        (self.at(t), t)
    }
}

/// One criterion: (id, text, kind, from, to, to_flooding, min, unit).
type Criterion = (&'static str, &'static str, &'static str, f64, f64, bool, f64, &'static str);

/// IMO Resolution MSC.267(85), Part A, 2.2 (the same set as `criteria.IS_CODE_2_2`).
const IS_CODE_2_2: [Criterion; 6] = [
    ("2.2.1.1", "Area 0° to 30°", "area", 0.0, 30.0, false, 0.055, "m·rad"),
    ("2.2.1.2", "Area 0° to 40° or φf", "area", 0.0, 40.0, true, 0.090, "m·rad"),
    ("2.2.1.3", "Area 30° to 40° or φf", "area", 30.0, 40.0, true, 0.030, "m·rad"),
    ("2.2.2", "GZ at 30° or more", "gz_max_from", 30.0, 0.0, false, 0.20, "m"),
    ("2.2.3", "Angle of maximum GZ", "angle_of_max_gz", 0.0, 0.0, false, 25.0, "°"),
    ("2.2.4", "Initial GM0", "gm0", 0.0, 0.0, false, 0.15, "m"),
];

pub const SET_NAME: &str = "IMO 2008 IS Code, Part A, 2.2";
pub const SET_NOTE: &str = "Part A, 2.3 (severe wind and rolling, the weather criterion) is also mandatory and is not checked here.";

/// The largest heel (degrees) that the set needs on the GZ curve.
pub const NEEDS_HEEL: f64 = 40.0;

/// Checks a GZ curve (degrees, m) against IS Code Part A, 2.2 (ST-04). The result has the keys
/// of `criteria.Assessment.as_dict`.
pub fn assess(heels: &[f64], gz: &[f64], gm0: f64, flooding_angle: Option<f64>, displacement: f64, kg_fluid: f64) -> Result<Value, String> {
    let sp = Spline::new(heels, gz)?;
    let end = *heels.last().unwrap();
    let rad = std::f64::consts::PI / 180.0;
    let mut checks = Vec::new();
    let mut all = true;
    for (id, text, kind, from, to, to_flooding, limit, unit) in IS_CODE_2_2 {
        let mut detail = String::new();
        let stop = match flooding_angle {
            Some(f) if to_flooding => end.min(f),
            _ => end,
        };
        let value = match kind {
            "area" => {
                let mut hi = to;
                if let Some(f) = flooding_angle.filter(|f| to_flooding && *f < hi) {
                    hi = f;
                    detail = format!("to φf = {f:.2}°");
                }
                if hi > end {
                    return Err(format!("criterion {id} needs the GZ curve to {hi}°; it ends at {end}°"));
                }
                sp.integral(from, hi) * rad
            }
            "gz_max_from" => {
                if stop > from {
                    let (v, at) = sp.maximum(from, stop);
                    detail = format!("at {at:.1}°");
                    v
                } else {
                    detail = "at nan°".into();
                    f64::NAN
                }
            }
            "angle_of_max_gz" => sp.maximum(heels[0], stop).1,
            _ => gm0,
        };
        let passed = !value.is_nan() && value >= limit;
        all &= passed;
        checks.push(json!({"id": id, "text": text, "value": value, "limit": limit, "unit": unit,
                           "margin": value - limit, "passed": passed, "detail": detail}));
    }
    Ok(json!({"set_name": SET_NAME, "note": SET_NOTE, "condition": "", "displacement": displacement,
              "kg_fluid": kg_fluid, "gm0": gm0, "flooding_angle": flooding_angle, "checks": checks,
              "weather": [], "passed": all}))
}
