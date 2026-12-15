//! Upright hydrostatics on the exact B-rep (spec HS-01 to HS-03, HS-07), as
//! `shipshape.hydrostatics.upright`.
//!
//! Method: cut the hull at the waterplane and measure the submerged pieces. The waterplane is
//! the cut faces. Their second moments come from thin prisms extruded from them: for a prism,
//! the in-plane block of ½ tr(I) 1 - I is ρ·t times the area second moments, with no
//! approximation. A checkpoint undoes all the temporary geometry at the end.
//!
//! One difference from the Python code: there are no R-03 retries, because in SolidCraft 0.62 a
//! failed command fails the whole run. The hull is cut at midship first (docs/plugin-spike.md
//! rule 8), and the midship section area comes from the faces of that cut. So the midship is
//! one station for all drafts: the given one, else the middle of the hull's length.

use serde_json::{Value, json};

use crate::PluginError;
use crate::frame::{Frame, V3, dot, scale, sub};
use crate::host::{self, Body};

/// Distance (mm) within which a face counts as on a cut plane.
pub const ON_PLANE: f64 = 1e-3;
/// Thickness (mm) of the prism made from a waterplane face. It has no effect on the result.
pub const SLAB: f64 = 10.0;

pub struct Hull {
    pub bodies: Vec<String>,
    pub frame: Frame,
    /// t/m³
    pub density: f64,
    /// mm from AP; None: the middle of the hull's length.
    pub midship_x: Option<f64>,
    /// mm; the length for MCT; None: LWL.
    pub lpp: Option<f64>,
    /// The analysis box (ship frame, mm) that percent inputs refer to.
    pub ext: crate::extents::Box3,
}

/// The sums that one draft gives, in mm and the ship frame.
#[derive(Clone, Debug, Default)]
pub struct Sums {
    pub draft: f64,
    pub vol: f64,
    pub cob: V3,
    pub awp: f64,
    pub cf: [f64; 2],
    pub it: f64,
    pub il: f64,
    pub wsa: f64,
    pub lwl: f64,
    pub bwl: f64,
    pub am: f64,
    /// mm, the aft and forward ends of the waterline (ship x).
    pub wx: (f64, f64),
}

/// One part of the hull after the midship cut, with its ranges in the ship frame.
struct Part {
    name: String,
    z: (f64, f64),
}

/// The upright table at each draft (mm above the baseline). `progress` gets the fraction done.
pub fn upright(hull: &Hull, drafts: &[f64], mut progress: impl FnMut(f64)) -> Result<Vec<Sums>, PluginError> {
    let fr = hull.frame;
    let whole = host::measure(&hull.bodies)?;
    let (mut z_lo, mut z_hi, mut x_lo, mut x_hi) = (f64::INFINITY, f64::NEG_INFINITY, f64::INFINITY, f64::NEG_INFINITY);
    for b in &whole {
        let z = fr.extent(b.lo, b.hi, 2);
        let x = fr.extent(b.lo, b.hi, 0);
        z_lo = z_lo.min(z.0);
        z_hi = z_hi.max(z.1);
        x_lo = x_lo.min(x.0);
        x_hi = x_hi.max(x.1);
    }
    for &t in drafts {
        if !(z_lo < t && t < z_hi) {
            return Err(crate::invalid("first_mm", format!(
                "draft {t} mm is outside the hull, {z_lo:.1} mm to {z_hi:.1} mm above the baseline")));
        }
    }
    let xm = hull.midship_x.unwrap_or((x_lo + x_hi) / 2.0);
    let cp0 = host::checkpoint()?;

    // The midship cut: each body that crosses the midship plane, in two.
    let mut names = Vec::new();
    for b in &whole {
        let x = fr.extent(b.lo, b.hi, 0);
        if x.0 + ON_PLANE < xm && xm < x.1 - ON_PLANE {
            names.extend(host::split(&b.name, fr.to_model([xm, 0.0, 0.0]), fr.fwd)?);
        } else {
            names.push(b.name.clone());
        }
    }
    let parts: Vec<Part> = host::measure(&names)?.into_iter()
        .map(|b| Part { z: fr.extent(b.lo, b.hi, 2), name: b.name }).collect();
    let cp = host::checkpoint()?;

    let mut out = Vec::new();
    let mut slab_n = 0;
    for (i, &t) in drafts.iter().enumerate() {
        if i > 0 {
            host::restore(&cp, true)?;
        }
        // 1. Cut the parts at the waterplane; keep the pieces below it.
        let mut pieces = Vec::new();
        for p in &parts {
            if p.z.1 <= t + ON_PLANE || p.z.0 >= t - ON_PLANE {
                pieces.push(p.name.clone());
            } else {
                pieces.extend(host::split(&p.name, fr.to_model([0.0, 0.0, t]), fr.up)?);
            }
        }
        let sub_: Vec<Body> = host::measure(&pieces)?.into_iter()
            .filter(|b| fr.extent(b.lo, b.hi, 2).1 <= t + ON_PLANE).collect();
        let vol: f64 = sub_.iter().map(|b| b.volume).sum();
        if !(vol > 0.0) {
            return Err(crate::invalid("hull", format!("no closed volume below {t} mm")));
        }
        let mut c = [0.0; 3];
        for b in &sub_ {
            for k in 0..3 {
                c[k] += b.volume * b.center[k] / vol;
            }
        }
        let cob = fr.to_ship(c);

        // 2. The faces of the cuts: the waterplane (normal up, at z = t) and the midship
        //    section (normal along x, at x = xm). Both sides of the midship cut are inside
        //    the hull; the aft side (normal forward) gives the section area.
        let mut wp: Vec<(String, host::Face)> = Vec::new();
        let (mut am, mut seam) = (0.0, 0.0);
        let mut area = 0.0;
        for b in &sub_ {
            area += b.area;
            for f in host::faces(&b.name)? {
                let Some(n) = f.normal else { continue };
                let s = fr.to_ship(f.centroid);
                if dot(n, fr.up) > 1.0 - 1e-9 && (s[2] - t).abs() <= ON_PLANE {
                    wp.push((b.name.clone(), f));
                } else if dot(n, fr.fwd).abs() > 1.0 - 1e-9 && (s[0] - xm).abs() <= ON_PLANE {
                    seam += f.area;
                    if dot(n, fr.fwd) > 0.0 {
                        am += f.area;
                    }
                }
            }
        }
        let awp: f64 = wp.iter().map(|(_, f)| f.area).sum();
        if !(awp > 0.0) {
            return Err(crate::invalid("hull", format!("no waterplane face at {t} mm")));
        }

        // 3. The waterplane's centroid and second moments, from thin prisms.
        let mut slabs = Vec::new();
        for (body, f) in &wp {
            slab_n += 1;
            slabs.push(host::extrude_face(body, &f.point, SLAB, &format!("__ss_slab_{slab_n}"))?);
        }
        let props = host::inertia(&slabs)?;
        let mut parts_wp = Vec::new(); // (area, centroid in the ship frame, ship-frame moments)
        for ((_, f), (mass, com, inertia)) in wp.iter().zip(&props) {
            let tr = inertia[0][0] + inertia[1][1] + inertia[2][2];
            let mut cov = [[0.0; 3]; 3];
            for a in 0..3 {
                for b in 0..3 {
                    cov[a][b] = if a == b { 0.5 * tr } else { 0.0 } - inertia[a][b];
                }
            }
            let rho_t = mass / f.area;
            let m = fr.tensor_to_ship(cov);
            let centroid = fr.to_ship(sub(*com, scale(fr.up, 0.5 * SLAB)));
            parts_wp.push((f.area, centroid, [m[0][0] / rho_t, m[1][1] / rho_t]));
        }
        let mut cf = [0.0; 2];
        for (a, c, _) in &parts_wp {
            cf[0] += a * c[0] / awp;
            cf[1] += a * c[1] / awp;
        }
        let (mut il, mut it) = (0.0, 0.0);
        for (a, c, m) in &parts_wp {
            il += m[0] + a * (c[0] - cf[0]).powi(2);
            it += m[1] + a * (c[1] - cf[1]).powi(2);
        }

        // 4. Waterline length and breadth from the prisms' extents.
        let (mut wx, mut wy) = ((f64::INFINITY, f64::NEG_INFINITY), (f64::INFINITY, f64::NEG_INFINITY));
        for b in host::measure(&slabs)? {
            let x = fr.extent(b.lo, b.hi, 0);
            let y = fr.extent(b.lo, b.hi, 1);
            wx = (wx.0.min(x.0), wx.1.max(x.1));
            wy = (wy.0.min(y.0), wy.1.max(y.1));
        }
        out.push(Sums {
            draft: t, vol, cob, awp, cf, it, il, wsa: area - awp - seam,
            lwl: wx.1 - wx.0, bwl: wy.1 - wy.0, am, wx,
        });
        progress((i + 1) as f64 / drafts.len() as f64);
    }
    host::restore(&cp0, false)?;
    Ok(out)
}

/// One row of the table in SI units, with the same keys as `shipshape.hydrostatics.Row`.
pub fn row(s: &Sums, rho: f64, lpp_mm: Option<f64>) -> Value {
    let v = s.vol * 1e-9;
    let t = s.draft * 1e-3;
    let l = s.lwl * 1e-3;
    let bw = s.bwl * 1e-3;
    let am = s.am * 1e-6;
    let awp = s.awp * 1e-6;
    let (it, il) = (s.it * 1e-12, s.il * 1e-12);
    let kb = s.cob[2] * 1e-3;
    let (bmt, bml) = (it / v, il / v);
    let disp = rho * v;
    let lref = lpp_mm.unwrap_or(s.lwl) * 1e-3;
    json!({
        "draft": t, "volume": v, "displacement": disp,
        "lcb": s.cob[0] * 1e-3, "tcb": s.cob[1] * 1e-3, "kb": kb,
        "awp": awp, "lcf": s.cf[0] * 1e-3, "tcf": s.cf[1] * 1e-3,
        "it": it, "il": il, "bmt": bmt, "bml": bml, "kmt": kb + bmt, "kml": kb + bml,
        "tpc": rho * awp / 100.0, "mct": disp * bml / (100.0 * lref),
        "wsa": s.wsa * 1e-6, "lwl": l, "bwl": bw, "am": am,
        "cb": v / (l * bw * t), "cp": if am > 0.0 { json!(v / (am * l)) } else { Value::Null },
        "cm": am / (bw * t), "cwp": awp / (l * bw),
    })
}

/// The part of the hull depth (from the keel) below which a draft is too shallow for the table.
pub const SHALLOW: f64 = 0.05;
/// Cwp above this: the waterplane fills its LWL × BWL rectangle.
pub const CWP_FULL: f64 = 0.99;
/// ... and Cwp below this at another draft.
pub const CWP_OTHER: f64 = 0.95;

/// The keel and the top of the hull (mm above the baseline) from the bodies' extents.
pub fn z_range(fr: &Frame, whole: &[Body]) -> (f64, f64) {
    whole.iter().map(|b| fr.extent(b.lo, b.hi, 2))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)))
}

/// The number of rows at the start of the table (drafts in m) that are less than `SHALLOW` of
/// the depth above the keel (`z` in mm).
pub fn shallow_rows(rows: &[Value], z: (f64, f64)) -> usize {
    let limit = z.0 + SHALLOW * (z.1 - z.0);
    rows.iter().take_while(|r| r["draft"].as_f64().unwrap_or(0.0) * 1e3 < limit).count()
}

/// The index of the row with the largest Awp, if a deeper row has a smaller Awp (by more than
/// 0.5 %): the table goes past the widest waterplane.
pub fn awp_peak(rows: &[Value]) -> Option<usize> {
    let awp: Vec<f64> = rows.iter().map(|r| r["awp"].as_f64().unwrap_or(0.0)).collect();
    let (mut i, top) = awp.iter().copied().enumerate().fold((0, f64::NEG_INFINITY), |a, (i, v)| if v > a.1 { (i, v) } else { a });
    // The deepest draft of a flat top (wall sides): the waterplane is as wide there.
    while i + 1 < awp.len() && awp[i + 1] >= top * 0.995 {
        i += 1;
    }
    (i + 1 < awp.len() && awp[i + 1..].iter().any(|v| *v < top * 0.995)).then_some(i)
}

fn m(v: f64) -> String {
    format!("{:.*} m", crate::units::sig_dp(v.abs(), 3), v)
}

/// Notes on the table (SI, as the notes on the design): drafts too shallow to use, a table
/// that goes past the widest waterplane, and a waterplane that fills its rectangle. `z` is the
/// keel and the top of the hull in mm above the baseline.
pub fn table_notes(rows: &[Value], z: (f64, f64)) -> Vec<String> {
    let mut notes = Vec::new();
    let depth = z.1 - z.0;
    let d = |r: &Value| r["draft"].as_f64().unwrap_or(0.0);
    let n = shallow_rows(rows, z);
    if n > 0 && depth > 0.0 {
        let t = d(&rows[0]);
        notes.push(format!(
            "T {} is {:.1} % of the hull depth above the keel. At {} the waterplane is a small \
             patch: BMt, BMl, Cb and Cwp have no practical use there. Start the table at \
             approximately {} ({:.0} % of the depth). The hydrostatic curves do not show the \
             drafts below that.",
            m(t), 100.0 * (t * 1e3 - z.0) / depth,
            if n == 1 { "this draft".to_string() } else { format!("the first {n} drafts") },
            m((z.0 + SHALLOW * depth) * 1e-3), 100.0 * SHALLOW));
    }
    if let Some(i) = awp_peak(rows) {
        let step = if rows.len() > 1 { (d(&rows[rows.len() - 1]) - d(&rows[0])) / (rows.len() - 1) as f64 } else { 0.0 };
        notes.push(format!(
            "Awp is largest at T {} ({:.4} m²) and is smaller at the deeper drafts. Above that \
             draft, KMt and TPC decrease as the draft increases, and the topsides give less \
             reserve buoyancy. Make sure that the design waterline is not above it. The draft \
             step is {}: use a smaller step near T {} to find the widest waterplane.",
            m(d(&rows[i])), rows[i]["awp"].as_f64().unwrap_or(0.0), m(step), m(d(&rows[i]))));
    }
    // A box (Cwp 1 at all drafts) is correct. A hull that is not rectangular in plan at the
    // other drafts and fills the rectangle at one is not usual.
    let cwp = |r: &Value| r["cwp"].as_f64().unwrap_or(0.0);
    let full = rows.iter().skip(n).find(|r| cwp(r) > CWP_FULL);
    let other = rows.iter().skip(n).any(|r| cwp(r) < CWP_OTHER);
    if let Some(r) = full.filter(|_| other) {
        notes.push(format!(
            "Cwp is {:.3} at T {}: the waterplane fills the rectangle LWL × BWL ({} × {}), \
             where LWL and BWL are the length and breadth of the waterplane. This is correct only \
             if the hull is rectangular in plan view at this draft. If it is not, examine the \
             hull bodies at this draft.",
            r["cwp"].as_f64().unwrap_or(0.0), m(d(r)), m(r["lwl"].as_f64().unwrap_or(0.0)), m(r["bwl"].as_f64().unwrap_or(0.0))));
    }
    notes
}

#[cfg(test)]
mod tests {
    use super::*;

    fn row(t: f64, awp: f64, cwp: f64) -> Value {
        json!({"draft": t, "awp": awp, "cwp": cwp, "lwl": 0.5, "bwl": 0.4})
    }

    /// The 0.6 m drone hull of the shared review: depth 0.25 m, first draft 0.001 m, Awp largest
    /// at 0.15 m, Cwp 1.000 at 0.20 m.
    fn drone() -> Vec<Value> {
        vec![row(0.001, 0.002, 0.6), row(0.051, 0.05, 0.7), row(0.101, 0.12, 0.8), row(0.150, 0.22, 0.9), row(0.200, 0.20, 1.0)]
    }

    #[test]
    fn drone_hull_notes() {
        let z = (0.0, 250.0);
        assert_eq!(shallow_rows(&drone(), z), 1);
        assert_eq!(awp_peak(&drone()), Some(3));
        let notes = table_notes(&drone(), z);
        assert_eq!(notes.len(), 3, "{notes:?}");
        assert!(notes[0].starts_with("T 0.00100 m is 0.4 % of the hull depth"), "{}", notes[0]);
        assert!(notes[0].contains("approximately 0.0125 m (5 % of the depth)"), "{}", notes[0]);
        assert!(notes[1].starts_with("Awp is largest at T 0.150 m (0.2200 m²)"), "{}", notes[1]);
        assert!(notes[1].contains("The draft step is 0.0498 m"), "{}", notes[1]);
        assert!(notes[2].starts_with("Cwp is 1.000 at T 0.200 m"), "{}", notes[2]);
    }

    #[test]
    fn ship_table_has_no_notes() {
        let rows: Vec<Value> = (1..=5).map(|i| row(0.5 * i as f64, 100.0 + i as f64, 0.8)).collect();
        assert!(table_notes(&rows, (0.0, 4000.0)).is_empty());
        // A box: Cwp 1 at all drafts.
        let boxed: Vec<Value> = (1..=5).map(|i| row(0.5 * i as f64, 100.0, 1.0)).collect();
        assert!(table_notes(&boxed, (0.0, 4000.0)).is_empty());
        // A flat Awp at the top (wall sides) is not a peak.
        let mut flat = rows.clone();
        flat.push(row(3.0, 105.0, 0.8));
        assert_eq!(awp_peak(&flat), None);
        // Wall sides to 0.101 m, then narrower: the peak is the deepest row of the flat part.
        let step: Vec<Value> = [0.2, 0.2, 0.2, 0.135, 0.135].iter().enumerate().map(|(i, a)| row(0.001 + 0.05 * i as f64, *a, 1.0)).collect();
        assert_eq!(awp_peak(&step), Some(2));
    }
}
