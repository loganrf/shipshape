//! Stability criteria (spec ST-04 to ST-06), as `shipshape.criteria`.
//!
//! The plugin has two sets: `is2008-2.2` (IMO 2008 IS Code, Part A, 2.2) and `is2008-general`
//! (2.2 and the weather criterion of 2.3, from `weather`).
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

pub const GENERAL_NAME: &str = "IMO 2008 IS Code, Part A, chapter 2 (general criteria: 2.2 and 2.3)";
pub const GENERAL_NOTE: &str = "2.3 uses the tables of 2.3.4. Check its windage inputs: the hull's profile comes from the design; add deckhouses, masts and deck cargo as windage items.";

/// The largest heel (degrees) that the set needs on the GZ curve.
pub const NEEDS_HEEL: f64 = 40.0;
/// The largest heel that the weather criterion needs (θ2 is 50° or less).
pub const NEEDS_HEEL_WEATHER: f64 = 50.0;

/// Checks a GZ curve (degrees, m) against IS Code Part A, 2.2 (ST-04). The result has the keys
/// of `criteria.Assessment.as_dict`.
/// With `weather` (one 2.3 result for each side, from `weather::assess`), the set is
/// `is2008-general`, with the checks 2.3.1.1 and 2.3.1.2 for the worse side.
/// `gz_tol` (m): a largest GZ of this value or less is not positive (the angle of maximum GZ is
/// then not defined). Each check has a `flag`, as `criteria.Check.flag`: "", "edge" (the largest
/// GZ is at the last heel, so the value is a lower limit) or "undefined".
pub fn assess(heels: &[f64], gz: &[f64], gm0: f64, flooding_angle: Option<f64>, displacement: f64, kg_fluid: f64,
              weather: Option<&[Value]>, gz_tol: f64) -> Result<Value, String> {
    let sp = Spline::new(heels, gz)?;
    let end = *heels.last().unwrap();
    let rad = std::f64::consts::PI / 180.0;
    let mut checks = Vec::new();
    let mut all = true;
    for (id, text, kind, from, to, to_flooding, limit, unit) in IS_CODE_2_2 {
        let mut detail = String::new();
        let mut flag = "";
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
                    if at_edge(at, stop, end) {
                        flag = "edge";
                        detail.push_str(" (the last heel: GZ can be larger at a larger heel)");
                    }
                    v
                } else {
                    detail = "at nan°".into();
                    f64::NAN
                }
            }
            "angle_of_max_gz" => {
                let (top, at) = sp.maximum(heels[0], stop);
                if !(top > gz_tol) {
                    flag = "undefined";
                    detail = "GZ is not positive at any heel: the angle of maximum GZ is not defined".into();
                    f64::NAN
                } else {
                    if at_edge(at, stop, end) {
                        flag = "edge";
                        detail = format!("the last heel: the true angle is {end:.1}° or more");
                    }
                    at
                }
            }
            _ => gm0,
        };
        let passed = !value.is_nan() && value >= limit;
        all &= passed;
        checks.push(json!({"id": id, "text": text, "value": value, "limit": limit, "unit": unit,
                           "margin": value - limit, "passed": passed, "detail": detail, "flag": flag}));
    }
    let (name, note) = match weather {
        Some(w) => {
            for c in weather_checks(w)? {
                all &= c["passed"] == true;
                checks.push(c);
            }
            (GENERAL_NAME, GENERAL_NOTE)
        }
        None => (SET_NAME, SET_NOTE),
    };
    Ok(json!({"set_name": name, "note": note, "condition": "", "displacement": displacement,
              "kg_fluid": kg_fluid, "gm0": gm0, "flooding_angle": flooding_angle, "checks": checks,
              "weather": weather.unwrap_or(&[]), "passed": all}))
}

/// True when a maximum at `at` is at the last computed heel `end` (not at a stop before it, such
/// as the downflooding angle), as `criteria._at_edge`.
pub fn at_edge(at: f64, stop: f64, end: f64) -> bool {
    at.is_finite() && stop >= end && at >= end - 1e-3
}

/// 2.3.1.1 (θ0 ≤ 16° and 80 % of the deck edge angle) and 2.3.1.2 (area b ≥ area a), each for
/// the worse side, as `criteria._weather_check`.
fn weather_checks(results: &[Value]) -> Result<Vec<Value>, String> {
    let f = |w: &Value, k: &str| w[k].as_f64().unwrap_or(f64::NAN);
    let worst = |key: &dyn Fn(&Value) -> f64| -> &Value {
        results.iter().fold(None::<&Value>, |best, w| match best {
            Some(b) if key(b) >= key(w) => Some(b),
            _ => Some(w),
        }).unwrap()
    };
    if results.is_empty() {
        return Err("the weather criterion needs its inputs".into());
    }
    let warn = |w: &Value| {
        let ws: Vec<&str> = w["warnings"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
        if ws.is_empty() { String::new() } else { format!("; {}", ws.join("; ")) }
    };
    let heel = worst(&|w| f(w, "theta0") - f(w, "theta0_limit").min(16.0));
    let limit = f(heel, "theta0_limit").min(16.0);
    let m1 = limit - f(heel, "theta0");
    let area = worst(&|w| -(f(w, "area_b") - f(w, "area_a")));
    let m2 = f(area, "area_b") - f(area, "area_a");
    Ok(vec![
        json!({"id": "2.3.1.1", "text": "Steady wind heel θ0", "value": f(heel, "theta0"), "limit": limit, "unit": "°",
               "margin": m1, "passed": m1 >= 0.0,
               "detail": format!("wind to {}; lw1 = {:.4} m{}", heel["direction"].as_str().unwrap_or(""), f(heel, "lw1"), warn(heel))}),
        json!({"id": "2.3.1.2", "text": "Area b ≥ area a", "value": f(area, "area_b"), "limit": f(area, "area_a"),
               "unit": "m·rad", "margin": m2, "passed": m2 >= 0.0,
               "detail": format!("wind to {}; θ1 = {:.1}°, θ2 = {:.1}°, lw2 = {:.4} m{}", area["direction"].as_str().unwrap_or(""),
                                 f(area, "theta1"), f(area, "theta2"), f(area, "lw2"), warn(area))}),
    ])
}

#[cfg(test)]
mod tests {
    use super::*;

    fn heels(end: f64) -> Vec<f64> {
        (0..=(end as usize / 5)).map(|i| i as f64 * 5.0).collect()
    }

    fn check<'a>(a: &'a Value, id: &str) -> &'a Value {
        a["checks"].as_array().unwrap().iter().find(|c| c["id"] == id).unwrap()
    }

    /// A circular section with G at its centre: GZ = 0 (with noise) at all heels. The angle of
    /// maximum GZ is not defined, and 2.2.3 fails (it was "pass" at the argmax of the noise).
    #[test]
    fn zero_gz_has_no_angle_of_max() {
        let hs = heels(80.0);
        let gz: Vec<f64> = hs.iter().enumerate().map(|(i, _)| if i % 2 == 0 { 0.0 } else { 3e-9 }).collect();
        let a = assess(&hs, &gz, 0.0, None, 0.005, 0.0, None, 1e-6).unwrap();
        let c = check(&a, "2.2.3");
        assert_eq!(c["flag"], "undefined");
        assert!(c["value"].is_null());
        assert_eq!(c["passed"], false);
        assert_eq!(a["passed"], false);
    }

    /// G 0.050 m below the centre of a circular section: GZ = 0.05 sin φ. Its maximum (90°) is
    /// after the last heel (80°): 2.2.2 and 2.2.3 have the flag "edge"; to 180° they do not.
    #[test]
    fn maximum_at_the_last_heel_is_flagged() {
        let gz = |hs: &[f64]| hs.iter().map(|h| 0.05 * h.to_radians().sin()).collect::<Vec<_>>();
        let hs = heels(80.0);
        let a = assess(&hs, &gz(&hs), 0.05, None, 0.005, -0.05, None, 1e-6).unwrap();
        assert_eq!(check(&a, "2.2.2")["flag"], "edge");
        let c = check(&a, "2.2.3");
        assert_eq!(c["flag"], "edge");
        assert!((c["value"].as_f64().unwrap() - 80.0).abs() < 1e-3);
        let hs = heels(180.0);
        let a = assess(&hs, &gz(&hs), 0.05, None, 0.005, -0.05, None, 1e-6).unwrap();
        assert_eq!(check(&a, "2.2.2")["flag"], "");
        let c = check(&a, "2.2.3");
        assert_eq!(c["flag"], "");
        assert!((c["value"].as_f64().unwrap() - 90.0).abs() < 0.2, "{}", c["value"]);
    }

    /// A maximum at the downflooding angle (before the last heel) is not at the edge.
    #[test]
    fn stop_at_flooding_is_not_the_edge() {
        let hs = heels(80.0);
        let gz: Vec<f64> = hs.iter().map(|h| 0.05 * h.to_radians().sin()).collect();
        assert!(!at_edge(40.0, 40.0, 80.0));
        assert!(at_edge(80.0, 80.0, 80.0));
        let a = assess(&hs, &gz, 0.05, Some(40.0), 0.005, -0.05, None, 1e-6).unwrap();
        // 2.2.3 does not stop at φf, so it is still at the edge; the areas stop at φf.
        assert_eq!(check(&a, "2.2.3")["flag"], "edge");
    }
}
