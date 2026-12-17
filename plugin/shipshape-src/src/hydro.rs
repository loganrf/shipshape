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
//!
//! The waterplane cut (`Hull`, `Sums`, `upright`, `row`) is in marinekit (`marinekit_host::hydro`,
//! Shipshape 0.8.0). The notes of the hydrostatic table stay here.

use serde_json::Value;

use crate::frame::Frame;
use crate::host::Body;

pub use marinekit_host::hydro::*;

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
    use serde_json::json;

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
