//! The severe wind and rolling criterion (weather criterion) of the 2008 IS Code, Part A, 2.3,
//! as `shipshape.weather`, and the design inputs that it needs: the hull's windage profile
//! (`weather.windage`) and the deck edge points (`stability.deck_edge`).
//!
//! The 2.3.4 tables are the same as in the Python code. They were typed from the IS Code, not
//! copied from a file in this project (docs/is-code-check.md).

use serde_json::{Value, json};

use crate::criteria::Spline;
use crate::frame::{Frame, V3, cross, dot};
use crate::host;
use crate::hydro::Hull;
use crate::PluginError;

/// Wind pressure (Pa) and g (m/s²) of 2.3.2.
const P_WIND: f64 = 504.0;
const G: f64 = 9.81;

type Table = (&'static [f64], &'static [f64]);
/// Table 2.3.4-1: X1 from B/d.
const TABLE_X1: Table = (&[2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 3.0, 3.1, 3.2, 3.4, 3.5],
                         &[1.00, 0.98, 0.96, 0.95, 0.93, 0.91, 0.90, 0.88, 0.86, 0.82, 0.80]);
/// Table 2.3.4-2: X2 from Cb.
const TABLE_X2: Table = (&[0.45, 0.50, 0.55, 0.60, 0.65, 0.70], &[0.75, 0.82, 0.89, 0.95, 0.97, 1.00]);
/// Table 2.3.4-3: k from Ak·100 / (L·B).
const TABLE_K: Table = (&[0.0, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0], &[1.00, 0.98, 0.95, 0.88, 0.79, 0.74, 0.72, 0.70]);
/// Table 2.3.4-4: s from the roll period T (s).
const TABLE_S: Table = (&[6.0, 7.0, 8.0, 12.0, 14.0, 16.0, 18.0, 20.0],
                        &[0.100, 0.098, 0.093, 0.065, 0.053, 0.044, 0.038, 0.035]);

/// Linear interpolation in a table; the end values hold beyond its ends (as numpy.interp).
fn table(t: Table, v: f64) -> f64 {
    let (x, y) = t;
    if v <= x[0] {
        return y[0];
    }
    for i in 1..x.len() {
        if v <= x[i] {
            return y[i - 1] + (y[i] - y[i - 1]) * (v - x[i - 1]) / (x[i] - x[i - 1]);
        }
    }
    y[y.len() - 1]
}

/// What 2.3 needs besides the GZ curve. Lengths in m, Δ in t.
#[derive(Clone, Debug)]
pub struct Inputs {
    pub displacement: f64,
    pub windage_area: f64,
    pub windage_z: f64,
    pub underwater_z: f64,
    pub breadth: f64,
    pub draft: f64,
    pub lwl: f64,
    pub cb: f64,
    pub kg: f64,
    pub gm: f64,
    pub bilge_keel_area: f64,
    pub sharp_bilge: bool,
    pub roll_period: Option<f64>,
    pub deck_edge_angle: Option<f64>,
}

/// θ1 (degrees) and the table values (2.3.4): (θ1, x1, x2, k, s, r, T).
fn roll_angle(w: &Inputs) -> Result<(f64, [f64; 6]), String> {
    let (b, d) = (w.breadth, w.draft);
    let x1 = table(TABLE_X1, b / d);
    let x2 = table(TABLE_X2, w.cb);
    let k = if w.sharp_bilge { 0.7 } else { table(TABLE_K, w.bilge_keel_area * 100.0 / (w.lwl * b)) };
    let r = 0.73 + 0.6 * (w.kg - d) / d;
    let t = match w.roll_period {
        Some(t) => t,
        None => {
            if !(w.gm > 0.0) {
                return Err("the roll period needs GM > 0".into());
            }
            let c = 0.373 + 0.023 * (b / d) - 0.043 * (w.lwl / 100.0);
            2.0 * c * b / w.gm.sqrt()
        }
    };
    let s = table(TABLE_S, t);
    Ok((109.0 * k * x1 * x2 * (r * s).sqrt(), [x1, x2, k, s, r, t]))
}

/// The zeros of f on [lo, hi], each with the sign of f's change (+1: from − to +).
pub fn roots(f: &dyn Fn(f64) -> f64, lo: f64, hi: f64) -> Vec<(f64, i32)> {
    let n = 2000;
    let ts: Vec<f64> = (0..=n).map(|i| lo + (hi - lo) * i as f64 / n as f64).collect();
    let vs: Vec<f64> = ts.iter().map(|&t| f(t)).collect();
    let mut out = Vec::new();
    for i in 0..n {
        let (a, b, fa, fb) = (ts[i], ts[i + 1], vs[i], vs[i + 1]);
        if fa == 0.0 || fa * fb < 0.0 {
            let (mut x0, mut x1) = (a, b);
            for _ in 0..80 {
                let m = (x0 + x1) / 2.0;
                if (f(m) > 0.0) == (fa > 0.0) {
                    x0 = m;
                } else {
                    x1 = m;
                }
            }
            out.push(((x0 + x1) / 2.0, if fb > fa { 1 } else { -1 }));
        }
    }
    out
}

/// 2.3 for one side: `gz` is GZ of the heel (degrees, + to the side the wind heels the ship),
/// `area(a, b)` its integral in m·degree, on `range`. The result has the keys of
/// `weather.WeatherResult`.
pub fn assess(gz: &dyn Fn(f64) -> f64, area: &dyn Fn(f64, f64) -> f64, range: (f64, f64), w: &Inputs,
              flooding_angle: Option<f64>, direction: &str) -> Result<Value, String> {
    let mut warnings: Vec<String> = Vec::new();
    let z = w.windage_z - w.underwater_z;
    let lw1 = P_WIND * w.windage_area * z / (1000.0 * G * w.displacement);
    let lw2 = 1.5 * lw1;
    let (theta1, [x1, x2, k, s, r, t]) = roll_angle(w)?;
    let (b, d) = (w.breadth, w.draft);
    if !(b / d < 3.5) {
        warnings.push(format!("B/d = {:.2} is not less than 3.5 (2.3.5)", b / d));
    }
    if !(-0.3 < w.kg / d - 1.0 && w.kg / d - 1.0 < 0.5) {
        warnings.push(format!("KG/d − 1 = {:.2} is outside −0.3 to 0.5 (2.3.5)", w.kg / d - 1.0));
    }
    if !(t < 20.0) {
        warnings.push(format!("T = {t:.1} s is not less than 20 s (2.3.5)"));
    }
    let (lo, hi) = range;
    let theta0 = roots(&|p| gz(p) - lw1, lo, hi).into_iter().find(|r| r.1 > 0).map(|r| r.0)
        .ok_or("the GZ curve does not reach lw1: the ship capsizes in the steady wind")?;
    let r2 = roots(&|p| gz(p) - lw2, theta0, hi);
    let theta_e = r2.iter().find(|r| r.1 > 0).map(|r| r.0);
    let theta_c = theta_e.and_then(|e| r2.iter().find(|r| r.1 < 0 && r.0 > e).map(|r| r.0));
    let theta2 = [Some(50.0), flooding_angle, theta_c].into_iter().flatten().fold(f64::INFINITY, f64::min);
    let start = theta0 - theta1;
    if start < lo {
        return Err(format!("area a needs the GZ curve from {start:.1}°; it starts at {lo:.1}°"));
    }
    let rad = std::f64::consts::PI / 180.0;
    let (area_a, area_b, te) = match theta_e {
        None => {
            warnings.push("lw2 is above the GZ curve at all heels".into());
            ((lw2 * (hi - start) - area(start, hi)) * rad, 0.0, f64::NAN)
        }
        Some(e) => {
            let a = (lw2 * (e - start) - area(start, e)) * rad;
            let bb = if theta2 > e { (area(e, theta2) - lw2 * (theta2 - e)) * rad } else { 0.0 };
            (a, bb, e)
        }
    };
    let limit0 = match w.deck_edge_angle {
        Some(a) => 16f64.min(0.8 * a),
        None => {
            warnings.push("no deck edge immersion angle: the θ0 limit is 16°".into());
            16.0
        }
    };
    Ok(json!({"lw1": lw1, "lw2": lw2, "z": z, "theta0": theta0, "theta1": theta1, "theta_e": te,
              "theta_c": theta_c, "theta2": theta2, "area_a": area_a, "area_b": area_b, "theta0_limit": limit0,
              "x1": x1, "x2": x2, "k": k, "s": s, "r": r, "roll_period": t, "direction": direction,
              "warnings": warnings}))
}

/// The named views of `inspect.silhouette`: (name, right, up) in model axes.
const VIEWS: [(&str, V3, V3); 6] = [
    ("front", [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]), ("back", [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]),
    ("left", [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]), ("right", [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]),
    ("top", [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]), ("bottom", [1.0, 0.0, 0.0], [0.0, -1.0, 0.0]),
];

/// The named view that looks square to the centreplane.
pub fn side_view(fr: &Frame) -> Result<&'static str, PluginError> {
    VIEWS.iter().find(|(_, r, u)| dot(cross(*r, *u), fr.port).abs() > 0.999).map(|v| v.0)
        .ok_or_else(|| crate::invalid("forward", "no side view for this ship frame: forward and up must be model axes"))
}

/// The lateral area of `bodies` above and below a waterline: (area above m², z above m, area
/// below m², z below m), from their side silhouette (`inspect.silhouette`), as
/// `weather.silhouette` (AS-10). The bodies can be anywhere; where bodies are behind each other,
/// the area counts once. `waterline(x)` is the level (m) at x (m from AP).
pub fn silhouette(bodies: &[String], fr: &Frame, waterline: &dyn Fn(f64) -> f64) -> Result<(f64, f64, f64, f64), PluginError> {
    let s = host::call("inspect.silhouette", json!({"view": side_view(fr)?, "bodies": bodies, "rows": 1024}))?;
    let (right, up) = (host::v3(&s["right"]), host::v3(&s["up"]));
    let px = host::num(&s["mm_per_px"]);
    let (u0, v1) = (host::num(&s["box_mm"][0][0]), host::num(&s["box_mm"][1][1]));
    let split = dot(up, fr.up).abs() > 0.999;
    let (mut s_up, mut s_dn, mut m_up, mut m_dn) = (0.0, 0.0, 0.0, 0.0);
    for (i, runs) in s["mask"].as_array().into_iter().flatten().enumerate() {
        let v = v1 - (i as f64 + 0.5) * px;
        for run in runs.as_array().into_iter().flatten() {
            let (a, b) = (run[0].as_u64().unwrap_or(0), run[1].as_u64().unwrap_or(0));
            for j in a..b {
                let u = u0 + (j as f64 + 0.5) * px;
                let q = fr.to_ship([u * right[0] + v * up[0], u * right[1] + v * up[1], u * right[2] + v * up[2]]);
                let (x, z) = (q[0], q[2]);
                let wl = waterline(x * 1e-3) * 1e3;
                if split {
                    // A column of height px, split at the waterline.
                    let (lo, hi) = (z - px / 2.0, z + px / 2.0);
                    let (a_lo, a_hi) = (lo.max(wl), hi.max(wl));
                    let (b_lo, b_hi) = (lo.min(wl), hi.min(wl));
                    s_up += a_hi - a_lo;
                    m_up += (a_hi - a_lo) * (a_hi + a_lo) / 2.0;
                    s_dn += b_hi - b_lo;
                    m_dn += (b_hi - b_lo) * (b_hi + b_lo) / 2.0;
                } else if z > wl {
                    s_up += px;
                    m_up += px * z;
                } else {
                    s_dn += px;
                    m_dn += px * z;
                }
            }
        }
    }
    let z_of = |m: f64, a: f64| if a > 0.0 { m / a * 1e-3 } else { f64::NAN };
    Ok((s_up * px * 1e-6, z_of(m_up, s_up), s_dn * px * 1e-6, z_of(m_dn, s_dn)))
}

/// The hull's profile area on the centreplane above and below a waterline: (area above m²,
/// z above m, area below m², z below m), as `weather.windage`. `waterline(x)` is the level (m)
/// at x (m from AP).
pub fn windage(hull: &Hull, waterline: &dyn Fn(f64) -> f64) -> Result<(f64, f64, f64, f64), PluginError> {
    let (n, m, tol) = (81usize, 33usize, 1.0);
    let fr = hull.frame;
    let whole = host::measure(&hull.bodies)?;
    let ext = |k: usize| whole.iter().map(|b| fr.extent(b.lo, b.hi, k))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let ((x0, x1), (z0, z1)) = (ext(0), ext(2));
    let mut xs: Vec<f64> = (0..n).map(|i| x0 + (x1 - x0) * i as f64 / (n - 1) as f64).collect();
    xs[0] += 0.5;
    xs[n - 1] -= 0.5;
    let mut zs: Vec<f64> = (0..m).map(|i| z0 + (z1 - z0) * i as f64 / (m - 1) as f64).collect();
    zs[0] += 0.5;
    zs[m - 1] -= 0.5;
    let inside = |pts: &[(f64, f64)]| -> Result<Vec<bool>, PluginError> {
        let model: Vec<V3> = pts.iter().map(|&(x, z)| fr.to_model([x, 0.0, z])).collect();
        let mut hit = vec![false; pts.len()];
        for body in &hull.bodies {
            for (c, chunk) in model.chunks(256).enumerate() {
                let r = host::call("inspect.classify_points", json!({"body": body, "points": chunk}))?;
                for (j, e) in r["results"].as_array().into_iter().flatten().enumerate() {
                    if e["class"] != "outside" {
                        hit[c * 256 + j] = true;
                    }
                }
            }
        }
        Ok(hit)
    };
    let grid_pts: Vec<(f64, f64)> = xs.iter().flat_map(|&x| zs.iter().map(move |&z| (x, z))).collect();
    let grid = inside(&grid_pts)?;
    let mut bottom = vec![f64::NAN; n];
    let mut top = vec![f64::NAN; n];
    let cols: Vec<usize> = (0..n).filter(|&i| grid[i * m..(i + 1) * m].iter().any(|&h| h)).collect();
    if !cols.is_empty() {
        let (mut lo_out, mut lo_in, mut hi_in, mut hi_out) = (vec![], vec![], vec![], vec![]);
        for &i in &cols {
            let col = &grid[i * m..(i + 1) * m];
            let a = col.iter().position(|&h| h).unwrap();
            let b = col.iter().rposition(|&h| h).unwrap();
            lo_out.push(if a > 0 { zs[a - 1] } else { z0 - 1.0 });
            lo_in.push(zs[a]);
            hi_in.push(zs[b]);
            hi_out.push(if b < m - 1 { zs[b + 1] } else { z1 + 1.0 });
        }
        let span = (0..cols.len()).map(|j| (lo_in[j] - lo_out[j]).max(hi_out[j] - hi_in[j])).fold(tol, f64::max);
        let steps = (span / tol).log2().ceil() as usize + 1;
        let k = cols.len();
        for _ in 0..steps {
            let mid_lo: Vec<f64> = (0..k).map(|j| (lo_out[j] + lo_in[j]) / 2.0).collect();
            let mid_hi: Vec<f64> = (0..k).map(|j| (hi_in[j] + hi_out[j]) / 2.0).collect();
            let pts: Vec<(f64, f64)> = cols.iter().zip(&mid_lo).map(|(&i, &z)| (xs[i], z))
                .chain(cols.iter().zip(&mid_hi).map(|(&i, &z)| (xs[i], z))).collect();
            let r = inside(&pts)?;
            for j in 0..k {
                if r[j] { lo_in[j] = mid_lo[j] } else { lo_out[j] = mid_lo[j] }
                if r[k + j] { hi_in[j] = mid_hi[j] } else { hi_out[j] = mid_hi[j] }
            }
        }
        for (j, &i) in cols.iter().enumerate() {
            bottom[i] = (lo_out[j] + lo_in[j]) / 2.0;
            top[i] = (hi_in[j] + hi_out[j]) / 2.0;
        }
    }
    let trapz = |y: &[f64]| -> f64 { (1..n).map(|i| (y[i] + y[i - 1]) * (xs[i] - xs[i - 1]) / 2.0).sum() };
    let (mut h_up, mut m_up, mut h_dn, mut m_dn) = (vec![0.0; n], vec![0.0; n], vec![0.0; n], vec![0.0; n]);
    for i in 0..n {
        if bottom[i].is_nan() {
            continue;
        }
        let wl = waterline(xs[i] * 1e-3) * 1e3;
        let (b, t) = (bottom[i], top[i]);
        let a_lo = b.max(wl);
        h_up[i] = (t - a_lo).max(0.0);
        m_up[i] = h_up[i] * (t + a_lo) / 2.0;
        let b_hi = t.min(wl);
        h_dn[i] = (b_hi - b).max(0.0);
        m_dn[i] = h_dn[i] * (b + b_hi) / 2.0;
    }
    let (a_up, a_dn) = (trapz(&h_up), trapz(&h_dn));
    let z_up = if a_up > 0.0 { trapz(&m_up) / a_up } else { f64::NAN };
    let z_dn = if a_dn > 0.0 { trapz(&m_dn) / a_dn } else { f64::NAN };
    Ok((a_up * 1e-6, z_up * 1e-3, a_dn * 1e-6, z_dn * 1e-3))
}

/// Deck-edge points (m, ship frame) at 11 stations along the hull, on both sides, as
/// `stability.deck_edge`: at each station, the corner of the section's box (the highest point
/// and the largest half breadth).
pub fn deck_edge(hull: &Hull) -> Result<Vec<(String, V3)>, PluginError> {
    let n = 10;
    let fr = hull.frame;
    let whole = host::measure(&hull.bodies)?;
    let (x0, x1) = whole.iter().map(|b| fr.extent(b.lo, b.hi, 0))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let cp0 = host::checkpoint()?;
    let mut out = Vec::new();
    for i in 0..=n {
        let x = x0 + (x1 - x0) * (0.02 + 0.96 * i as f64 / n as f64);
        let (mut top, mut half) = (f64::NEG_INFINITY, 0f64);
        let mut cut = false;
        for b in &whole {
            let (bx0, bx1) = fr.extent(b.lo, b.hi, 0);
            if !(bx0 < x && x < bx1) {
                continue;
            }
            cut = true;
            for piece in host::split(&b.name, fr.to_model([x, 0.0, 0.0]), fr.fwd)? {
                for f in host::faces(&piece)? {
                    let Some(nrm) = f.normal else { continue };
                    if crate::frame::dot(nrm, fr.fwd) < 1.0 - 1e-9 || (fr.to_ship(f.centroid)[0] - x).abs() > crate::hydro::ON_PLANE {
                        continue;
                    }
                    let prism = host::extrude_face(&piece, &f.point, 1.0, &format!("__ss_deck_{i}"))?;
                    let pb = &host::measure(&[prism])?[0];
                    top = top.max(fr.extent(pb.lo, pb.hi, 2).1);
                    let (y0, y1) = fr.extent(pb.lo, pb.hi, 1);
                    half = half.max(y1).max(-y0);
                }
            }
        }
        if cut {
            host::restore(&cp0, true)?;
        }
        if top > f64::NEG_INFINITY {
            out.push((format!("deck_p{i:02}"), [x * 1e-3, half * 1e-3, top * 1e-3]));
            out.push((format!("deck_s{i:02}"), [x * 1e-3, -half * 1e-3, top * 1e-3]));
        }
    }
    host::restore(&cp0, false)?;
    Ok(out)
}

/// Spline-based GZ for 2.3 on both sides; see `stability._weather_both_sides`.
pub struct Sides<'a> {
    pub spline: &'a Spline,
    pub lo: f64,
    pub hi: f64,
}

impl Sides<'_> {
    /// The 2.3 result for the wind to starboard (sign +1) or port (−1).
    pub fn side(&self, sign: f64, w: &Inputs, flooding_angle: Option<f64>) -> Result<Value, String> {
        let sp = self.spline;
        let gz = |p: f64| sign * sp.at(sign * p);
        if sign > 0.0 {
            assess(&gz, &|a, b| sp.integral(a, b), (self.lo, self.hi), w, flooding_angle, "starboard")
        } else {
            assess(&gz, &|a, b| -sp.integral(-b, -a), (-self.hi, -self.lo), w, flooding_angle, "port")
        }
    }
}
