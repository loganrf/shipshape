//! Hull form setup and loft (spec HF-01 to HF-07, HF-09 to HF-12), as `shipshape.hullform`.
//!
//! `setup` writes the principal dimensions as model parameters (`ss_...`) and makes the station,
//! waterline and buttock planes that follow them, with a construction box on each station. All
//! of it goes into the timeline folder `Shipshape`. A second run changes the dimensions and the
//! plane list: a station keeps its plane when the new list has a station at the same place.
//!
//! `loft` makes the hull through the section sketches (`Sec_<station>`), mirrors a half hull
//! about the centreplane, and gives the sectional area curve and the design waterline.

use std::collections::BTreeMap;

use serde_json::{Map, Value, json};

use crate::frame::{self, Frame, V3, cross, dot, scale, sub};
use crate::host::{self, call, num, v3};
use crate::hydro::Hull;
use crate::{PluginError, invalid, lines, loading, note};

pub const FOLDER: &str = "Shipshape";
pub const HULL_FOLDER: &str = "Shipshape hull";
pub const LOFT: &str = "SS_Loft";
pub const MIRROR: &str = "SS_Mirror";

/// Principal dimension -> (parameter name, comment). Lengths in m.
const PARAMS: [(&str, &str, &str); 12] = [
    ("loa", "ss_LOA", "length overall"),
    ("lwl", "ss_LWL", "length on the design waterline"),
    ("lbp", "ss_LBP", "length between perpendiculars"),
    ("beam", "ss_B", "maximum beam"),
    ("bwl", "ss_BWL", "beam on the design waterline"),
    ("depth", "ss_D", "depth to the sheer amidships"),
    ("draft", "ss_T", "design draft"),
    ("sheer_ap", "ss_sheer_AP", "sheer height above the baseline at AP"),
    ("sheer_fp", "ss_sheer_FP", "sheer height above the baseline at FP"),
    ("transom_width", "ss_transom_B", "transom width"),
    ("transom_height", "ss_transom_H", "transom height above the baseline"),
    ("keel_rise", "ss_keel_rise", "keel rise forward"),
];
const ANGLES: [(&str, &str, &str); 2] = [
    ("stem_rake", "ss_stem_rake", "stem rake from the vertical"),
    ("deadrise", "ss_deadrise", "deadrise amidships"),
];

/// A number with `sig` significant digits and no zeros at the end (as Python's `%g`).
pub fn g(x: f64, sig: usize) -> String {
    if x == 0.0 || !x.is_finite() {
        return "0".into();
    }
    let v: f64 = format!("{:.*e}", sig - 1, x).parse().unwrap_or(x);
    format!("{v}")
}

/// Principal dimensions (HF-01). Lengths in m, angles in degrees.
pub struct Dims {
    v: BTreeMap<&'static str, f64>,
    /// Optional targets (cb, cp, cm, lcb in m from AP). They drive no geometry.
    pub targets: Map<String, Value>,
}

impl Dims {
    pub fn f(&self, k: &str) -> f64 {
        self.v.get(k).copied().unwrap_or(0.0)
    }

    /// From the form: `loa_m`, ..., `stem_rake_deg`, `deadrise_deg`, `target_cb`, ...
    pub fn read(p: &Value) -> Result<Dims, PluginError> {
        let mut v = BTreeMap::new();
        for k in ["loa", "lwl", "lbp", "beam", "bwl", "depth", "draft"] {
            let field = format!("{k}_m");
            let x = p[&field].as_f64().ok_or_else(|| invalid(&field, "give this dimension in m"))?;
            v.insert(k, x);
        }
        let depth = v["depth"];
        v.insert("sheer_ap", p["sheer_ap_m"].as_f64().filter(|x| *x > 0.0).unwrap_or(depth));
        v.insert("sheer_fp", p["sheer_fp_m"].as_f64().filter(|x| *x > 0.0).unwrap_or(depth));
        for k in ["transom_width", "transom_height", "keel_rise"] {
            v.insert(k, p[format!("{k}_m")].as_f64().unwrap_or(0.0));
        }
        for k in ["stem_rake", "deadrise"] {
            v.insert(k, p[format!("{k}_deg")].as_f64().unwrap_or(0.0));
        }
        let mut targets = Map::new();
        for (k, field) in [("cb", "target_cb"), ("cp", "target_cp"), ("cm", "target_cm"), ("lcb", "target_lcb_m")] {
            if let Some(x) = p[field].as_f64().filter(|x| *x > 0.0) {
                targets.insert(k.into(), json!(x));
            }
        }
        let d = Dims { v, targets };
        d.check()?;
        Ok(d)
    }

    fn check(&self) -> Result<(), PluginError> {
        let f = |k| self.f(k);
        for k in ["loa", "lwl", "lbp", "beam", "bwl", "depth", "draft"] {
            if !(f(k) > 0.0) {
                return Err(invalid(&format!("{k}_m"), "this dimension must be more than 0"));
            }
        }
        if f("lbp") > f("loa") || f("lwl") > f("loa") {
            return Err(invalid("loa_m", "LBP and LWL must not be more than LOA"));
        }
        if f("bwl") > f("beam") {
            return Err(invalid("bwl_m", "BWL must not be more than the maximum beam"));
        }
        if f("draft") >= f("depth") {
            return Err(invalid("draft_m", "the design draft must be less than the depth"));
        }
        if f("sheer_ap").min(f("sheer_fp")) <= f("draft") {
            return Err(invalid("sheer_ap_m", "the sheer must be above the design draft at AP and FP"));
        }
        if !(0.0..80.0).contains(&f("stem_rake")) {
            return Err(invalid("stem_rake_deg", "the stem rake must be 0 to 80 degrees"));
        }
        if !(0.0..60.0).contains(&f("deadrise")) {
            return Err(invalid("deadrise_deg", "the deadrise must be 0 to 60 degrees"));
        }
        if f("transom_width") > f("beam") || f("transom_width") < 0.0 {
            return Err(invalid("transom_width_m", "the transom width must be 0 to the maximum beam"));
        }
        if f("transom_height") < 0.0 || f("keel_rise") < 0.0 {
            return Err(invalid("transom_height_m", "the transom height and the keel rise must not be less than 0"));
        }
        for (k, x) in &self.targets {
            let x = x.as_f64().unwrap_or(0.0);
            if k != "lcb" && !(0.0..=1.0).contains(&x) {
                return Err(invalid(&format!("target_{k}"), "a form coefficient is from 0 to 1"));
            }
        }
        Ok(())
    }

    /// Model parameters (HF-02): (name, expression, comment).
    pub fn parameters(&self) -> Vec<(&'static str, String, &'static str)> {
        let mut out = Vec::new();
        for (k, name, comment) in PARAMS {
            out.push((name, format!("{} m", g(self.f(k), 6)), comment));
        }
        for (k, name, comment) in ANGLES {
            out.push((name, format!("{} deg", g(self.f(k), 6)), comment));
        }
        out
    }

    pub fn to_json(&self) -> Value {
        let mut m = Map::new();
        for (k, x) in &self.v {
            m.insert((*k).into(), json!(x));
        }
        m.insert("targets".into(), Value::Object(self.targets.clone()));
        Value::Object(m)
    }

    /// The sheer height (m) at a fraction ξ of LBP: the parabola through the sheer at AP, the
    /// depth amidships and the sheer at FP.
    pub fn sheer(&self, xi: f64) -> f64 {
        let (a, b, c) = sheer_terms(xi);
        a * self.f("sheer_ap") + b * self.f("depth") + c * self.f("sheer_fp")
    }
}

fn sheer_terms(xi: f64) -> (f64, f64, f64) {
    ((1.0 - xi) * (1.0 - 2.0 * xi), 4.0 * xi * (1.0 - xi), xi * (2.0 * xi - 1.0))
}

/// The sheer height at a fraction ξ of LBP, as an expression of the parameters.
pub fn sheer_expression(xi: f64) -> String {
    let (a, b, c) = sheer_terms(xi);
    lin(&[(a, "ss_sheer_AP"), (b, "ss_D"), (c, "ss_sheer_FP")], 0.0)
}

/// An expression a1*e1 + a2*e2 + c, without the zero terms.
fn lin(terms: &[(f64, &str)], constant: f64) -> String {
    let mut parts = Vec::new();
    for (a, e) in terms {
        if a.abs() < 1e-12 {
            continue;
        }
        parts.push(if (a - 1.0).abs() < 1e-12 {
            format!("({e})")
        } else if (a + 1.0).abs() < 1e-12 {
            format!("-({e})")
        } else {
            format!("{} * ({e})", g(*a, 12))
        });
    }
    if constant.abs() > 1e-9 || parts.is_empty() {
        parts.push(format!("{} mm", g(constant, 9)));
    }
    parts.join(" + ").replace("+ -", "- ")
}

fn signed(sign: f64, expr: &str) -> String {
    if sign > 0.0 { format!("({expr})") } else { format!("-({expr})") }
}

/// A station: its name, its place as a fraction of LBP and the offset expression from AP.
#[derive(Clone, Debug)]
pub struct Station {
    pub name: String,
    pub xi: f64,
    pub expr: String,
}

/// Numbers in a text field, with spaces or `;` between them. A comma is a decimal comma.
fn numbers(p: &Value, field: &str) -> Result<Vec<f64>, PluginError> {
    if let Some(list) = p[field].as_array() {
        return Ok(list.iter().filter_map(Value::as_f64).collect());
    }
    let mut out = Vec::new();
    for w in p[field].as_str().unwrap_or("").split(|c: char| c.is_whitespace() || c == ';').filter(|w| !w.is_empty()) {
        out.push(w.replace(',', ".").parse::<f64>().map_err(|_| invalid(field, format!("`{w}` is not a number")))?);
    }
    Ok(out)
}

/// The stations (HF-03), aft to forward: `stations` equal spaces, with half stations at the
/// ends, or the custom list (m from AP).
pub fn stations(p: &Value, lbp: f64) -> Result<Vec<Station>, PluginError> {
    let mut custom = numbers(p, "custom_stations")?;
    if !custom.is_empty() {
        if custom.len() < 2 || custom.len() > 100 {
            return Err(invalid("custom_stations", "give 2 to 100 station positions"));
        }
        custom.sort_by(f64::total_cmp);
        custom.dedup_by(|a, b| (*a - *b).abs() < 1e-6);
        return Ok(custom.iter().enumerate().map(|(i, x)| Station {
            name: format!("St{i:02}"), xi: x / lbp, expr: format!("{} m", g(*x, 6)),
        }).collect());
    }
    let n = p["stations"].as_u64().unwrap_or(10) as usize;
    if !(2..=99).contains(&n) {
        return Err(invalid("stations", "the number of station spaces must be 2 to 99"));
    }
    let mut out: Vec<Station> = (0..=n).map(|i| {
        let xi = i as f64 / n as f64;
        Station { name: format!("St{i:02}"), xi, expr: format!("ss_LBP * {}", g(xi, 12)) }
    }).collect();
    if p["half_stations"].as_bool().unwrap_or(false) {
        for k in [0, 1, n - 2, n - 1] {
            let name = format!("St{k:02}_5");
            if !out.iter().any(|s| s.name == name) {
                let xi = (k as f64 + 0.5) / n as f64;
                out.push(Station { name, xi, expr: format!("ss_LBP * {}", g(xi, 12)) });
            }
        }
    }
    out.sort_by(|a, b| a.xi.total_cmp(&b.xi));
    Ok(out)
}

/// Waterline or buttock planes (HF-05): (name, offset expression), from a spacing up to `end`
/// and a list of more positions, all in m.
fn plane_list(p: &Value, prefix: &str, spacing: &str, list: &str, end: f64) -> Result<Vec<(String, String)>, PluginError> {
    let mut at = numbers(p, list)?;
    let s = p[spacing].as_f64().unwrap_or(0.0);
    if s < 0.0 || (s > 0.0 && end / s > 60.0) {
        return Err(invalid(spacing, "give 0 (none) or a spacing that makes 60 planes at most"));
    }
    if s > 0.0 {
        let mut k = 1.0;
        while k * s < end - 1e-9 {
            at.push(k * s);
            k += 1.0;
        }
    }
    let mut out: Vec<(String, String)> = Vec::new();
    at.sort_by(f64::total_cmp);
    for x in at {
        if !(x > 0.0) {
            return Err(invalid(list, "each position must be more than 0"));
        }
        let name = format!("{prefix}{:05}", (x * 1000.0).round() as i64);
        if !out.iter().any(|(n, _)| *n == name) {
            out.push((name, format!("{} m", g(x, 6))));
        }
    }
    Ok(out)
}

/// The model plane normal to an axis direction, and +1 or -1 for the direction of its normal.
fn model_plane(axis: V3) -> Result<(&'static str, f64), PluginError> {
    for (name, n) in [("YZ", [1.0, 0.0, 0.0]), ("XZ", [0.0, 1.0, 0.0]), ("XY", [0.0, 0.0, 1.0])] {
        let d = dot(axis, n);
        if (d.abs() - 1.0).abs() < 1e-12 {
            return Ok((name, d));
        }
    }
    Err(invalid("forward", "hull setup needs a frame whose axes are model axes"))
}

/// The frame of the form: `forward` (auto: +X), `up` and the origin.
fn frame_from(p: &Value) -> Result<Frame, PluginError> {
    let up = frame::axis(p["up"].as_str().unwrap_or("+Z")).ok_or_else(|| invalid("up", "use +X, -X, +Y, -Y, +Z or -Z"))?;
    let name = p["forward"].as_str().unwrap_or("auto");
    let fwd = frame::axis(if name == "auto" { "+X" } else { name }).ok_or_else(|| invalid("forward", "use +X, -X, +Y or -Y"))?;
    let o = |k: &str| p[k].as_f64().unwrap_or(0.0);
    Frame::new([o("origin_x_mm"), o("origin_y_mm"), o("origin_z_mm")], fwd, up).map_err(|e| invalid("up", e))
}

/// The frame that an earlier setup kept in the design.
pub fn stored_frame(doc: &Value) -> Option<Frame> {
    let f = &doc["hull"]["frame"];
    if !f["origin"].is_array() {
        return None;
    }
    Frame::new(v3(&f["origin"]), v3(&f["forward"]), v3(&f["up"])).ok()
}

/// The features of the timeline, in order, and its folders.
pub struct Timeline {
    pub feats: Vec<(i64, String, String)>,
    folders: Vec<Value>,
}

impl Timeline {
    pub fn read() -> Result<Timeline, PluginError> {
        let r = call("document.inspect", json!({"bodies": false, "timeline": "summary"}))?;
        let feats = r["timeline"].as_array().into_iter().flatten().map(|f| (
            f["id"].as_i64().unwrap_or(-1),
            f["name"].as_str().unwrap_or_default().to_string(),
            f["type"].as_str().unwrap_or_default().to_string(),
        )).collect();
        Ok(Timeline { feats, folders: r["timeline_folders"].as_array().cloned().unwrap_or_default() })
    }

    pub fn id(&self, name: &str) -> Option<i64> {
        self.feats.iter().find(|f| f.1 == name).map(|f| f.0)
    }

    /// A folder by name: its id and the ids of its features.
    fn folder(&self, name: &str) -> Option<(i64, Vec<i64>)> {
        let f = self.folders.iter().find(|f| f["name"] == name)?;
        Some((f["id"].as_i64()?, f["features"].as_array().into_iter().flatten().filter_map(Value::as_i64).collect()))
    }

    /// Planes whose name is `prefix` and digits (and `_5` for a half station).
    fn planes(&self, prefix: &str) -> Vec<(i64, String)> {
        self.feats.iter().filter(|f| f.2 == "ConstructionPlane" && {
            let rest = f.1.strip_prefix(prefix).unwrap_or("");
            let rest = rest.strip_suffix("_5").unwrap_or(rest);
            !rest.is_empty() && rest.chars().all(|c| c.is_ascii_digit())
        }).map(|f| (f.0, f.1.clone())).collect()
    }
}

/// The name start of the rail sketches (HF-08), and the keel rail that `hull-loft` can make.
pub const RAIL_PREFIX: &str = "Rail_";
pub const KEEL_RAIL: &str = "Rail_Keel";

/// The curves of a rail sketch, in order from aft to forward (by the middle of each curve).
fn rail_curves(id: i64, fr: &Frame, name: &str) -> Result<Vec<String>, PluginError> {
    let r = call("sketch.inspect", json!({"sketch": id}))?;
    let pl = &r["world_plane"];
    let (o, sx, sy) = (v3(&pl["origin"]), v3(&pl["x_dir"]), v3(&pl["y_dir"]));
    let world = |q: &Value| [o[0] + num(&q[0]) * sx[0] + num(&q[1]) * sy[0], o[1] + num(&q[0]) * sx[1] + num(&q[1]) * sy[1],
                             o[2] + num(&q[0]) * sx[2] + num(&q[1]) * sy[2]];
    let mut curves: Vec<(f64, String)> = Vec::new();
    for c in r["curves"].as_array().into_iter().flatten().filter(|c| c["construction"] != true) {
        let ends: Vec<&Value> = match c["points_at"].as_array() {
            Some(pts) if !pts.is_empty() => vec![&pts[0], &pts[pts.len() - 1]],
            _ => vec![&c["start_at"], &c["end_at"]],
        };
        if ends.iter().any(|e| !e.is_array()) {
            continue;
        }
        let mid = (fr.to_ship(world(ends[0]))[0] + fr.to_ship(world(ends[1]))[0]) / 2.0;
        curves.push((mid, c["id"].as_str().unwrap_or_default().to_string()));
    }
    if curves.is_empty() {
        return Err(invalid("rail_prefix", format!("the rail sketch {name} has no curves")));
    }
    curves.sort_by(|a, b| a.0.total_cmp(&b.0));
    Ok(curves.into_iter().map(|c| c.1).collect())
}

/// HF-08: the keel rail. A spline on the centreplane through the lowest point of each section
/// on the centreplane, from aft to forward, in the sketch `Rail_Keel` (made, or changed in place).
fn keel_rail(fr: &Frame, secs: &[(String, i64, V3, V3)], tl: &Timeline) -> Result<i64, PluginError> {
    let mut keel: Vec<V3> = Vec::new();
    for (name, id, _, _) in secs {
        let r = call("sketch.inspect", json!({"sketch": id}))?;
        let low = r["points"].as_array().into_iter().flatten()
            .filter(|q| q["id"] != "origin" && q["world"].is_array())
            .map(|q| fr.to_ship(v3(&q["world"])))
            .filter(|q| q[1].abs() < 0.5)
            .min_by(|a, b| a[2].total_cmp(&b[2]))
            .ok_or_else(|| invalid("keel_rail", format!("the section {name} has no point on the centreplane")))?;
        keel.push(fr.to_model(low));
    }
    let id = match tl.id(KEEL_RAIL) {
        Some(id) => {
            let r = call("sketch.inspect", json!({"sketch": id}))?;
            let old: Vec<Value> = r["curves"].as_array().into_iter().flatten().filter_map(|c| c.get("id").cloned()).collect();
            if !old.is_empty() {
                call("sketch.delete", json!({"entities": old, "sketch": id}))?;
            }
            id
        }
        None => {
            if tl.id("SS_CL").is_none() {
                return Err(invalid("keel_rail", "the keel rail needs the centreplane SS_CL of Hull setup"));
            }
            let (id, _, _, _) = sketch_on("SS_CL", KEEL_RAIL)?;
            call("sketch.finish", json!({}))?;
            id
        }
    };
    // A spline through the keel points alone can dip below a flat keel where the keel starts to
    // rise. So the spline goes through points of a monotone (PCHIP) curve through the keel
    // points: flat where the keel is flat, with no overshoot.
    let ship: Vec<V3> = keel.iter().map(|q| fr.to_ship(*q)).collect();
    let dense = pchip(&ship.iter().map(|q| [q[0], q[2]]).collect::<Vec<_>>(), (480 / ship.len().max(2)).max(1));
    let pl = call("sketch.inspect", json!({"sketch": id}))?["world_plane"].clone();
    let (o, sx, sy) = (v3(&pl["origin"]), v3(&pl["x_dir"]), v3(&pl["y_dir"]));
    let uv: Vec<Value> = dense.iter().map(|q| { let d = sub(fr.to_model([q[0], 0.0, q[1]]), o); json!([dot(d, sx), dot(d, sy)]) }).collect();
    call("sketch.spline.fit_point", json!({"points": uv, "sketch": id}))?;
    Ok(id)
}

/// Points of the monotone cubic (Fritsch-Carlson PCHIP) through `pts` (rising x): each given
/// point, and `per - 1` points between each two.
fn pchip(pts: &[[f64; 2]], per: usize) -> Vec<[f64; 2]> {
    let n = pts.len();
    if n < 3 {
        return pts.to_vec();
    }
    let h: Vec<f64> = (0..n - 1).map(|i| pts[i + 1][0] - pts[i][0]).collect();
    let dl: Vec<f64> = (0..n - 1).map(|i| (pts[i + 1][1] - pts[i][1]) / h[i]).collect();
    let mut m = vec![0.0; n];
    for i in 1..n - 1 {
        if dl[i - 1] * dl[i] > 0.0 {
            let (w1, w2) = (2.0 * h[i] + h[i - 1], h[i] + 2.0 * h[i - 1]);
            m[i] = (w1 + w2) / (w1 / dl[i - 1] + w2 / dl[i]);
        }
    }
    for i in [0, n - 1] {
        // The ends: a three-point formula, kept monotone.
        let (h0, h1, d0, d1) = if i == 0 { (h[0], h[1], dl[0], dl[1]) } else { (h[n - 2], h[n - 3], dl[n - 2], dl[n - 3]) };
        let mut e = ((2.0 * h0 + h1) * d0 - h0 * d1) / (h0 + h1);
        if e * d0 <= 0.0 {
            e = 0.0;
        } else if d0 * d1 <= 0.0 && e.abs() > 3.0 * d0.abs() {
            e = 3.0 * d0;
        }
        m[i] = e;
    }
    let mut out = Vec::with_capacity((n - 1) * per + 1);
    for i in 0..n - 1 {
        for s in 0..per {
            let t = s as f64 / per as f64;
            let (h00, h10, h01, h11) = (2.0 * t.powi(3) - 3.0 * t * t + 1.0, t.powi(3) - 2.0 * t * t + t, -2.0 * t.powi(3) + 3.0 * t * t, t.powi(3) - t * t);
            out.push([pts[i][0] + t * h[i], h00 * pts[i][1] + h10 * h[i] * m[i] + h01 * pts[i + 1][1] + h11 * h[i] * m[i + 1]]);
        }
    }
    out.push(pts[n - 1]);
    out
}

fn offset_plane(name: &str, base: &str, offset: &str) -> Result<i64, PluginError> {
    let r = call("construct.plane.offset", json!({"base": base, "offset": offset, "name": name}))?;
    r["feature"].as_i64().ok_or_else(|| PluginError::Trap(format!("no feature id for the plane {name}")))
}

/// A new sketch on a plane: its id, and the model origin and axes of the sketch.
fn sketch_on(plane: &str, name: &str) -> Result<(i64, V3, V3, V3), PluginError> {
    let r = call("sketch.create", json!({"plane": plane, "name": name}))?;
    let id = r["sketch"].as_i64().or(r["feature"].as_i64()).or(r["id"].as_i64())
        .ok_or_else(|| PluginError::Trap(format!("no id for the sketch {name}")))?;
    let pl = call("sketch.inspect", json!({"sketch": id}))?["plane"].clone();
    Ok((id, v3(&pl["origin"]), v3(&pl["x_dir"]), v3(&pl["y_dir"])))
}

/// The construction box of a station (HF-06): centreline, baseline, DWL line, sheer point and a
/// half-beam by sheer-height box. Sketch x and y are the station plane's own axes.
fn box_sketch(fr: &Frame, st: &Station, lbp_mm: f64) -> Result<i64, PluginError> {
    let (id, so, sx, sy) = sketch_on(&st.name, &format!("Box_{}", st.name))?;
    let p0 = sub(fr.to_model([st.xi * lbp_mm, 0.0, 0.0]), so);
    let uv = |y: &str, z: &str| json!([
        lin(&[(dot(fr.port, sx), y), (dot(fr.up, sx), z)], dot(p0, sx)),
        lin(&[(dot(fr.port, sy), y), (dot(fr.up, sy), z)], dot(p0, sy)),
    ]);
    let h = sheer_expression(st.xi);
    let half = "ss_B / 2";
    let zero = "0 * ss_B"; // an expression that names a parameter fixes the point
    let corners = json!([uv(zero, "0 * ss_T"), uv(half, "0 * ss_T"), uv(half, &h), uv(zero, &h)]);
    call("sketch.line", json!({"points": corners, "closed": true, "construction": true, "sketch": id}))?;
    call("sketch.line", json!({"points": [uv(zero, "ss_T"), uv(half, "ss_T")], "construction": true, "sketch": id}))?;
    call("sketch.point", json!({"point": uv(half, &h), "sketch": id}))?;
    call("sketch.finish", json!({}))?;
    Ok(id)
}

/// The starting section library (HF-07).
#[derive(Clone, Copy, PartialEq)]
pub enum Kind {
    None,
    Round,
    Chine,
    DoubleChine,
}

pub struct Starting {
    pub kind: Kind,
    /// m; 0: from the section size.
    pub bilge_radius: f64,
    /// m above the keel; 0: from the section size.
    pub chine_height: f64,
}

impl Starting {
    fn read(p: &Value) -> Result<Starting, PluginError> {
        let kind = match p["section"].as_str().unwrap_or("none") {
            "none" | "" => Kind::None,
            "round-bilge" => Kind::Round,
            "single-chine" => Kind::Chine,
            "double-chine" => Kind::DoubleChine,
            other => return Err(invalid("section", format!("`{other}`: use none, round-bilge, single-chine or double-chine"))),
        };
        Ok(Starting {
            kind,
            bilge_radius: p["bilge_radius_m"].as_f64().unwrap_or(0.0).max(0.0),
            chine_height: p["chine_height_m"].as_f64().unwrap_or(0.0).max(0.0),
        })
    }

    fn label(&self) -> &'static str {
        match self.kind {
            Kind::None => "none",
            Kind::Round => "round bilge",
            Kind::Chine => "single chine",
            Kind::DoubleChine => "double chine",
        }
    }
}

/// The half-breadth at the sheer, the sheer height and the keel height (m) of the starting
/// hull at a fraction ξ of LBP. The plan form is full from 0.35 to 0.55 LBP. It goes to the
/// transom width at AP and to a small flat (2 % of the beam) at FP, on parabolas. The keel goes
/// up to the transom height aft of 0.25 LBP and by the keel rise forward of 0.5 LBP.
pub fn local(d: &Dims, xi: f64) -> (f64, f64, f64) {
    let half = d.f("beam") / 2.0;
    let end = 0.02 * d.f("beam");
    let bt = (d.f("transom_width") / 2.0).max(end);
    let b = if xi < 0.35 {
        let u = (xi / 0.35).clamp(0.0, 1.0);
        bt + (half - bt) * (1.0 - (1.0 - u) * (1.0 - u))
    } else if xi > 0.55 {
        let u = ((xi - 0.55) / 0.45).clamp(0.0, 1.0);
        end + (half - end) * (1.0 - u * u)
    } else {
        half
    };
    let h = d.sheer(xi);
    let mut k = 0.0;
    if xi < 0.25 {
        let u = 1.0 - (xi / 0.25).max(0.0);
        k = d.f("transom_height") * u * u;
    } else if xi > 0.5 {
        let u = ((xi - 0.5) / 0.5).min(1.0);
        k = d.f("keel_rise") * u * u;
    }
    (b, h, k.min(h - 0.2 * d.f("depth")))
}

/// The points of a starting half section in (y, z), m, from the keel to the sheer. For a round
/// bilge they are the control points of one cubic spline: it starts along the bottom, ends
/// along the side, and stays inside its control polygon, so it does not go below the keel.
pub fn section_points(s: &Starting, d: &Dims, xi: f64) -> Vec<[f64; 2]> {
    let (b, h, k) = local(d, xi);
    let room = h - k;
    let mut tan = d.f("deadrise").to_radians().tan();
    // The bottom must meet the side below 0.6 of the section height.
    if b * tan > 0.6 * room {
        tan = 0.6 * room / b;
    }
    let (cos, sin) = { let a = tan.atan(); (a.cos(), a.sin()) };
    match s.kind {
        Kind::None => Vec::new(),
        Kind::Round => {
            let zc = k + b * tan; // the corner of the bottom line and the side
            let mut r = if s.bilge_radius > 0.0 { s.bilge_radius } else { 0.3 * b.min(room) };
            r = r.min(0.9 * b / cos).min(0.9 * (h - zc));
            let a = [b - r * cos, zc - r * sin];
            let dd = [b, zc + r];
            vec![[0.0, k], [a[0] / 2.0, (k + a[1]) / 2.0], a, [b, zc], dd, [b, (dd[1] + h) / 2.0], [b, h]]
        }
        Kind::Chine => {
            let ch = (if s.chine_height > 0.0 { s.chine_height } else { 0.3 * room }).min(0.8 * room);
            let (yc, zc) = if tan > 1e-6 {
                let y = (ch / tan).min(0.92 * b);
                (y, k + y * tan)
            } else {
                (0.85 * b, k)
            };
            vec![[0.0, k], [yc, zc], [b, h]]
        }
        Kind::DoubleChine => {
            let y1 = 0.6 * b;
            let z1 = k + (y1 * tan).min(0.35 * room);
            let ch = if s.chine_height > 0.0 { s.chine_height } else { 0.5 * room };
            let z2 = (k + ch).clamp(z1 + 0.05 * room, k + 0.85 * room);
            vec![[0.0, k], [y1, z1], [0.93 * b, z2], [b, h]]
        }
    }
}

/// A starting section in the sketch `Sec_<station>`: one closed half section on the port side,
/// as normal sketch curves that the designer can change.
fn section_sketch(fr: &Frame, st: &Station, d: &Dims, s: &Starting) -> Result<i64, PluginError> {
    let (id, so, sx, sy) = sketch_on(&st.name, &format!("Sec_{}", st.name))?;
    let p0 = sub(fr.to_model([st.xi * d.f("lbp") * 1000.0, 0.0, 0.0]), so);
    let uv = |q: [f64; 2]| {
        let (y, z) = (q[0] * 1000.0, q[1] * 1000.0);
        json!([dot(p0, sx) + y * dot(fr.port, sx) + z * dot(fr.up, sx), dot(p0, sy) + y * dot(fr.port, sy) + z * dot(fr.up, sy)])
    };
    let pts = section_points(s, d, st.xi);
    let (keel, sheer) = (pts[0], pts[pts.len() - 1]);
    let deck = [0.0, sheer[1]];
    if s.kind == Kind::Round {
        let ctrl: Vec<Value> = pts.iter().map(|q| uv(*q)).collect();
        call("sketch.spline.control_point", json!({"points": ctrl, "sketch": id}))?;
        call("sketch.line", json!({"points": [uv(sheer), uv(deck), uv(keel)], "sketch": id}))?;
    } else {
        let mut all: Vec<Value> = pts.iter().map(|q| uv(*q)).collect();
        all.push(uv(deck));
        call("sketch.line", json!({"points": all, "closed": true, "sketch": id}))?;
    }
    call("sketch.finish", json!({}))?;
    Ok(id)
}

/// Adds the missing user parameters and changes the others in one rebuild.
fn set_parameters(d: &Dims) -> Result<(), PluginError> {
    let have = call("parameters.list", json!({"filter": "user"}))?;
    let have: Vec<&str> = have["parameters"].as_array().into_iter().flatten().filter_map(|p| p["name"].as_str()).collect();
    let mut change = Map::new();
    for (name, expr, comment) in d.parameters() {
        if have.contains(&name) {
            change.insert(name.into(), json!(expr));
        } else {
            call("parameters.add", json!({"name": name, "expression": expr, "comment": comment}))?;
        }
    }
    if !change.is_empty() {
        call("parameters.change", json!({"changes": change}))?;
    }
    Ok(())
}

fn squeeze(s: &str) -> String {
    s.chars().filter(|c| !c.is_whitespace()).collect()
}

/// What needs a feature, by name, apart from `own`.
fn users(id: i64, own: &[String]) -> Result<Vec<String>, PluginError> {
    let r = call("timeline.dependents", json!({"feature": id}))?;
    let mut out = Vec::new();
    for k in ["would_fail", "deleted_with_it"] {
        for n in r[k].as_array().into_iter().flatten() {
            let n = n.as_str().map(str::to_string).unwrap_or_else(|| n.to_string());
            if !own.contains(&n) && !out.contains(&n) {
                out.push(n);
            }
        }
    }
    Ok(out)
}

/// `hull-setup`: the parameters, the planes and the construction boxes (HF-01 to HF-07, HF-11),
/// or, on a design that has them, the changes to them (HF-12).
pub fn setup(p: &Value, mut progress: impl FnMut(f64)) -> Result<Value, PluginError> {
    let d = Dims::read(p)?;
    let start = Starting::read(p)?;
    let lbp_mm = d.f("lbp") * 1000.0;
    let sts = stations(p, d.f("lbp"))?;
    if let Some(s) = sts.iter().find(|s| s.xi < -1e-9 || s.xi > 1.0 + 1e-9) {
        return Err(invalid("custom_stations", format!("station {} is not between AP and FP", s.name)));
    }
    let wls = plane_list(p, "WL", "waterline_spacing_m", "waterlines", d.f("depth").max(d.f("sheer_ap")).max(d.f("sheer_fp")))?;
    let bls = plane_list(p, "BL", "buttock_spacing_m", "buttocks", d.f("beam") / 2.0)?;
    let mut doc = loading::load()?;
    let tl = Timeline::read()?;
    let rerun = tl.id("SS_AP").is_some();
    let fr = match stored_frame(&doc) {
        Some(f) if rerun => f,
        _ => frame_from(p)?,
    };
    let (base_x, s_x) = model_plane(fr.fwd)?;
    let (base_z, s_z) = model_plane(fr.up)?;
    let (base_y, s_y) = model_plane(fr.port)?;
    set_parameters(&d)?;

    let mut made: Vec<i64> = Vec::new(); // new features, in timeline order
    let (mut added, mut removed, mut renamed, mut sections) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
    let total = sts.len().max(1) as f64;
    if !rerun {
        let off = |axis: V3, sign: f64| format!("{} mm", g(dot(fr.origin, scale(axis, sign)), 9));
        made.push(offset_plane("SS_AP", base_x, &off(fr.fwd, s_x))?); // x = 0: aft perpendicular
        made.push(offset_plane("SS_BL", base_z, &off(fr.up, s_z))?); // z = 0: baseline
        made.push(offset_plane("SS_CL", base_y, &off(fr.port, s_y))?); // y = 0: centreplane
        made.push(offset_plane("SS_FP", "SS_AP", &signed(s_x, "ss_LBP"))?);
        made.push(offset_plane("SS_DWL", "SS_BL", &signed(s_z, "ss_T"))?);
        for st in &sts {
            made.push(offset_plane(&st.name, "SS_AP", &signed(s_x, &st.expr))?);
        }
        for (name, expr) in &wls {
            made.push(offset_plane(name, "SS_BL", &signed(s_z, expr))?);
        }
        for (name, expr) in &bls {
            made.push(offset_plane(name, "SS_CL", &signed(s_y, expr))?);
        }
        for (i, st) in sts.iter().enumerate() {
            made.push(box_sketch(&fr, st, lbp_mm)?);
            progress(0.9 * (i + 1) as f64 / total);
        }
        if start.kind != Kind::None {
            for st in &sts {
                made.push(section_sketch(&fr, st, &d, &start)?);
                sections.push(format!("Sec_{}", st.name));
            }
        }
        call("timeline.group", json!({"name": FOLDER, "features": made}))?;
        added = sts.iter().map(|s| s.name.clone()).collect();
    } else {
        // Stations: a plane stays when the new list has a station with the same offset.
        let mut old: Vec<(i64, String, String, bool)> = Vec::new(); // id, name, offset, used
        for (id, name) in tl.planes("St") {
            let r = call("timeline.inspect", json!({"feature": id}))?;
            old.push((id, name, squeeze(r["definition"]["plane"]["distance"].as_str().unwrap_or("")), false));
        }
        let mut renames: Vec<(String, String)> = Vec::new();
        let mut fresh: Vec<&Station> = Vec::new();
        for st in &sts {
            let want = squeeze(&signed(s_x, &st.expr));
            match old.iter_mut().find(|o| !o.3 && o.2 == want) {
                Some(o) => {
                    o.3 = true;
                    if o.1 != st.name {
                        renames.push((o.1.clone(), st.name.clone()));
                    }
                }
                None => fresh.push(st),
            }
        }
        let mut delete: Vec<i64> = Vec::new();
        for (id, name, _, used) in &old {
            if *used {
                continue;
            }
            let own = format!("Box_{name}");
            let others = users(*id, std::slice::from_ref(&own))?;
            if !others.is_empty() {
                return Err(invalid("stations", format!(
                    "the new list has no station at {name}, but these features need its plane: {}. Keep that station (use the custom list), or delete those features",
                    others.join(", "))));
            }
            delete.extend(tl.id(&own));
            delete.push(*id);
            removed.push(name.clone());
        }
        for (prefix, base, sign, new) in [("WL", "SS_BL", s_z, &wls), ("BL", "SS_CL", s_y, &bls)] {
            for (id, name) in tl.planes(prefix) {
                if new.iter().any(|(n, _)| *n == name) {
                    continue;
                }
                let others = users(id, &[])?;
                if !others.is_empty() {
                    return Err(invalid(if prefix == "WL" { "waterlines" } else { "buttocks" }, format!(
                        "the new list does not have {name}, but these features need its plane: {}. Keep it in the list, or delete those features",
                        others.join(", "))));
                }
                delete.push(id);
                removed.push(name);
            }
            for (name, expr) in new.iter().filter(|(n, _)| tl.id(n).is_none()) {
                made.push(offset_plane(name, base, &signed(sign, expr))?);
                added.push(name.clone());
            }
        }
        if !delete.is_empty() {
            call("timeline.delete", json!({"features": delete}))?;
        }
        // New numbers for the stations that stay: first to temporary names, so that no two
        // features have the same name at any time.
        let mut moves: Vec<(i64, String)> = Vec::new();
        for (i, (from, to)) in renames.iter().enumerate() {
            for prefix in ["", "Box_", "Sec_"] {
                if let Some(id) = tl.id(&format!("{prefix}{from}")) {
                    call("timeline.rename", json!({"feature": id, "name": format!("SS_tmp{i}_{prefix}")}))?;
                    moves.push((id, format!("{prefix}{to}")));
                }
            }
        }
        for (id, name) in &moves {
            call("timeline.rename", json!({"feature": id, "name": name}))?;
        }
        renamed = renames.iter().map(|(a, b)| json!([a, b])).collect();
        for (i, st) in fresh.iter().enumerate() {
            made.push(offset_plane(&st.name, "SS_AP", &signed(s_x, &st.expr))?);
            made.push(box_sketch(&fr, st, lbp_mm)?);
            added.push(st.name.clone());
            progress(0.9 * (i + 1) as f64 / fresh.len() as f64);
        }
        // Starting sections only where there is no section sketch: a re-run does not change
        // the designer's curves.
        if start.kind != Kind::None {
            let has: Vec<String> = Timeline::read()?.feats.into_iter().map(|f| f.1).collect();
            for st in &sts {
                let name = format!("Sec_{}", st.name);
                if !has.contains(&name) {
                    made.push(section_sketch(&fr, st, &d, &start)?);
                    sections.push(name);
                }
            }
        }
        // The new features go into the folder, after its last feature.
        if !made.is_empty() {
            let now = Timeline::read()?;
            if let Some((fid, feats)) = now.folder(FOLDER) {
                let pos = now.feats.iter().rposition(|f| feats.contains(&f.0)).map(|i| i + 1).unwrap_or(0);
                call("timeline.move_many", json!({"features": made, "group": fid, "position": pos}))?;
            }
        }
    }

    let planes_json = json!({
        "stations": sts.iter().map(|s| json!({"name": s.name, "xi": s.xi})).collect::<Vec<_>>(),
        "waterlines": wls.iter().map(|w| w.0.clone()).collect::<Vec<_>>(),
        "buttocks": bls.iter().map(|w| w.0.clone()).collect::<Vec<_>>(),
    });
    doc["hull"] = json!({"dims": d.to_json(), "frame": fr.to_json(), "planes": planes_json, "section": start.label()});
    loading::save(&doc)?;
    let out = json!({
        "rerun": rerun,
        "parameters": d.parameters().iter().map(|(n, e, _)| (n.to_string(), json!(e))).collect::<Map<String, Value>>(),
        "stations": sts.iter().map(|s| s.name.clone()).collect::<Vec<_>>(),
        "waterlines": planes_json["waterlines"], "buttocks": planes_json["buttocks"],
        "added": added, "removed": removed, "renamed": renamed, "sections": sections,
        "section": start.label(), "frame": fr.to_json(),
    });
    if p["note"].as_bool().unwrap_or(true) {
        let a = fr.to_model([0.0, 0.0, 0.0]);
        let b = fr.to_model([lbp_mm, d.f("beam") * 500.0, d.f("depth") * 1000.0]);
        let lo = [a[0].min(b[0]), a[1].min(b[1]), a[2].min(b[2])];
        let hi = [a[0].max(b[0]), a[1].max(b[1]), a[2].max(b[2])];
        note::show(note::HULL, &setup_text(&out, &d), lo, hi)?;
    }
    progress(1.0);
    Ok(out)
}

fn names(v: &Value) -> Vec<String> {
    v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(str::to_string)).collect()
}

fn setup_text(out: &Value, d: &Dims) -> String {
    let sts = names(&out["stations"]);
    let mut t = format!("{}\n", note::HULL);
    t.push_str(&format!("LOA {} m, LBP {} m, B {} m, D {} m, T {} m\n", g(d.f("loa"), 6), g(d.f("lbp"), 6), g(d.f("beam"), 6),
                        g(d.f("depth"), 6), g(d.f("draft"), 6)));
    t.push_str(&format!("Stations: {} ({} to {}). Waterlines: {}. Buttocks: {}.\n", sts.len(),
                        sts.first().cloned().unwrap_or_default(), sts.last().cloned().unwrap_or_default(),
                        names(&out["waterlines"]).len(), names(&out["buttocks"]).len()));
    if out["rerun"] == true {
        let renamed: Vec<String> = out["renamed"].as_array().into_iter().flatten()
            .map(|r| format!("{} is now {}", r[0].as_str().unwrap_or(""), r[1].as_str().unwrap_or(""))).collect();
        for (label, list) in [("New planes", names(&out["added"])), ("Removed planes", names(&out["removed"])), ("New numbers", renamed)] {
            if !list.is_empty() {
                t.push_str(&format!("{label}: {}.\n", list.join(", ")));
            }
        }
    }
    let secs = names(&out["sections"]);
    if secs.is_empty() {
        t.push_str("Next: draw one closed half section (port side) on each station plane, in a sketch with the name Sec_<station>. Then run Hull loft.");
    } else {
        t.push_str(&format!("Starting sections ({}): {} sketches, Sec_<station>. Change the curves, then run Hull loft.", out["section"].as_str().unwrap_or(""), secs.len()));
    }
    t
}

// -- loft ---------------------------------------------------------------------------------------

/// The area of a closed polygon in (y, z) below z = `top`.
fn area_below(poly: &[V3], top: f64) -> f64 {
    let n = poly.len();
    if n < 3 {
        return 0.0;
    }
    let mut cut: Vec<[f64; 2]> = Vec::with_capacity(n + 4);
    for i in 0..n {
        let (a, b) = (poly[i], poly[(i + 1) % n]);
        let (ia, ib) = (a[2] <= top, b[2] <= top);
        if ia {
            cut.push([a[1], a[2]]);
        }
        if ia != ib {
            let f = (top - a[2]) / (b[2] - a[2]);
            cut.push([a[1] + f * (b[1] - a[1]), top]);
        }
    }
    let m = cut.len();
    let mut s = 0.0;
    for i in 0..m {
        let (a, b) = (cut[i], cut[(i + 1) % m]);
        s += a[0] * b[1] - b[0] * a[1];
    }
    s.abs() / 2.0
}

/// The names of the stations where the curvature of a curve changes sign.
fn inflections(v: &[f64], names: &[String]) -> Vec<String> {
    let top = v.iter().fold(0.0_f64, |a, b| a.max(b.abs()));
    let mut out = Vec::new();
    let mut last = 0.0;
    for i in 1..v.len().saturating_sub(1) {
        let d2 = v[i - 1] - 2.0 * v[i] + v[i + 1];
        if d2.abs() < 2e-3 * top {
            continue;
        }
        if last != 0.0 && d2.signum() != last {
            out.push(names[i].clone());
        }
        last = d2.signum();
    }
    out
}

/// `hull-loft`: the hull through the section sketches (HF-09), and the sectional area curve
/// and the design waterline of the result (HF-10).
pub fn loft(p: &Value, mut progress: impl FnMut(f64)) -> Result<Value, PluginError> {
    let prefix = p["prefix"].as_str().map(str::trim).filter(|s| !s.is_empty()).unwrap_or("Sec_");
    let body = p["body_name"].as_str().map(str::trim).filter(|s| !s.is_empty()).unwrap_or("Hull").to_string();
    let doc = loading::load()?;
    let tl = Timeline::read()?;
    // The section sketches, with their planes.
    let mut secs: Vec<(String, i64, V3, V3)> = Vec::new(); // name, id, origin, normal
    for (id, name, kind) in &tl.feats {
        if kind != "Sketch" || !name.starts_with(prefix) {
            continue;
        }
        let r = call("sketch.inspect", json!({"sketch": id}))?;
        if r["profiles"].as_array().map_or(0, Vec::len) == 0 {
            return Err(invalid("prefix", format!("the sketch {name} has no closed section. Close its curves, or change its name")));
        }
        let pl = &r["plane"];
        secs.push((name.clone(), *id, v3(&pl["origin"]), cross(v3(&pl["x_dir"]), v3(&pl["y_dir"]))));
    }
    if secs.len() < 2 || secs.len() > 50 {
        return Err(invalid("prefix", format!("a loft needs 2 to 50 section sketches whose name starts with `{prefix}`; the design has {}", secs.len())));
    }
    let n0 = secs[0].3;
    if let Some(s) = secs.iter().find(|s| dot(s.3, n0).abs() < 1.0 - 1e-9) {
        return Err(invalid("prefix", format!("the sketch {} is not parallel to {}", s.0, secs[0].0)));
    }
    let fr = match stored_frame(&doc) {
        Some(f) => f,
        None => {
            // No setup data: forward is the normal of the sections, up is +Z, the centreplane
            // is through the model origin.
            let (_, s) = model_plane(n0).map_err(|_| invalid("prefix", "the section sketches must be on planes normal to a model axis"))?;
            Frame::new([0.0; 3], scale(n0, s), [0.0, 0.0, 1.0]).map_err(|e| invalid("prefix", e))?
        }
    };
    secs.sort_by(|a, b| dot(a.2, fr.fwd).total_cmp(&dot(b.2, fr.fwd)));
    let sections: Vec<Value> = secs.iter().map(|s| json!({"sketch": s.1, "profiles": "all"})).collect();
    progress(0.05);

    // HF-08: guide curves as loft rails. The keel rail first (if asked), then all rail sketches.
    let rerun = tl.id(LOFT).is_some();
    let keel = if p["keel_rail"].as_bool().unwrap_or(false) { Some(keel_rail(&fr, &secs, &tl)?) } else { None };
    let rail_prefix = p["rail_prefix"].as_str().map(str::trim).filter(|s| !s.is_empty()).unwrap_or(RAIL_PREFIX);
    let tl = if keel.is_some() { Timeline::read()? } else { tl };
    let mut rails: Vec<Value> = Vec::new();
    let mut rail_names: Vec<String> = Vec::new();
    for (id, name, kind) in &tl.feats {
        if kind == "Sketch" && name.starts_with(rail_prefix) && !name.starts_with(prefix) {
            rails.push(json!({"sketch": id, "curves": rail_curves(*id, &fr, name)?}));
            rail_names.push(name.clone());
        }
    }
    if rails.len() > 16 {
        return Err(invalid("rail_prefix", format!("a loft takes 16 rails at most; the design has {} sketches whose name starts with `{rail_prefix}`", rails.len())));
    }
    let mut def = json!({"sections": sections});
    if !rails.is_empty() || rerun {
        def["rails"] = json!(rails);
    }

    if rerun {
        // The loft stays, with its later features: only its section and rail lists change. A new
        // rail sketch goes before the loft.
        if let (Some(k), Some(pos)) = (keel, tl.feats.iter().position(|f| f.1 == LOFT)) {
            if tl.feats.iter().position(|f| f.0 == k).is_some_and(|i| i > pos) {
                let mut mv = json!({"features": [k], "position": pos});
                if let Some((fid, _)) = tl.folder(HULL_FOLDER) {
                    mv["group"] = json!(fid);
                }
                call("timeline.move_many", mv)?;
            }
        }
        if rails.is_empty() && tl.feats.iter().all(|f| !f.1.starts_with(rail_prefix)) {
            def.as_object_mut().unwrap().remove("rails");
        }
        call("timeline.edit", json!({"feature": LOFT, "set": def}))?;
    } else {
        let mut args = json!({"sections": sections, "body_name": body, "name": LOFT});
        if !rails.is_empty() {
            args["rails"] = json!(rails);
        }
        call("solid.loft", args)?;
    }
    let name = if rerun {
        let r = call("timeline.inspect", json!({"feature": LOFT}))?;
        r["definition"]["body_names"][0].as_str().unwrap_or(&body).to_string()
    } else {
        body
    };
    let one = [name.clone()];
    let mut m = host::measure(&one)?.pop().ok_or_else(|| PluginError::Trap("the loft made no body".into()))?;
    // A half hull has one side on the centreplane.
    let mut mirrored = tl.id(MIRROR).is_some();
    if !mirrored {
        let (lo, hi) = fr.extent(m.lo, m.hi, 1);
        let half = (lo.abs() < 0.01 && hi > 0.01) || (hi.abs() < 0.01 && lo < -0.01);
        let want = match p["mirror"].as_str().unwrap_or("auto") {
            "yes" => true,
            "no" => false,
            _ => half,
        };
        if want {
            let plane = if tl.id("SS_CL").is_some() { json!("SS_CL") } else { json!({"origin": fr.origin, "normal": fr.port}) };
            call("solid.mirror", json!({"bodies": [name], "plane": plane, "combine": true, "name": MIRROR}))?;
            mirrored = true;
            m = host::measure(&one)?.pop().ok_or_else(|| PluginError::Trap("the mirror made no body".into()))?;
        }
        if !rerun {
            let mut feats: Vec<&str> = if want { vec![LOFT, MIRROR] } else { vec![LOFT] };
            if keel.is_some() {
                feats.insert(0, KEEL_RAIL);
            }
            call("timeline.group", json!({"name": HULL_FOLDER, "features": feats}))?;
        }
    }
    progress(0.2);

    let (zlo, _) = fr.extent(m.lo, m.hi, 2);
    let (xlo, xhi) = fr.extent(m.lo, m.hi, 0);
    let (ylo, yhi) = fr.extent(m.lo, m.hi, 1);
    let mut out = json!({
        "body": name, "rerun": rerun, "mirrored": mirrored,
        "sections": secs.iter().map(|s| s.0.clone()).collect::<Vec<_>>(),
        "volume": m.volume / 1e9, "area": m.area / 1e6,
        "length": (xhi - xlo) / 1000.0, "beam": (yhi - ylo) / 1000.0,
        "lowest": zlo / 1000.0, "below_baseline": zlo < -0.01, "rails": rail_names,
        "frame": fr.to_json(),
    });

    // HF-10: the sectional area curve and the design waterline, from station cuts.
    let draft = p["draft_mm"].as_f64().filter(|t| *t > 0.0)
        .or(doc["hull"]["dims"]["draft"].as_f64().map(|t| t * 1000.0));
    if let (Some(t), true) = (draft, p["curves"].as_bool().unwrap_or(true)) {
        let xs: Vec<f64> = secs.iter().map(|s| fr.to_ship(s.2)[0]).collect();
        let labels: Vec<String> = secs.iter().map(|s| s.0.strip_prefix(prefix).unwrap_or(&s.0).to_string()).collect();
        let hull = Hull { bodies: vec![name.clone()], frame: fr, density: 1.025, midship_x: None, lpp: None,
                          ext: crate::extents::Box3 { lo: [0.0; 3], hi: [0.0; 3] } };
        let chord = p["chord_mm"].as_f64().filter(|c| *c > 0.0).unwrap_or(1.0);
        let parts = lines::parts(&hull, &xs, chord, |f| progress(0.2 + 0.75 * f))?;
        let (mut area, mut half) = (Vec::new(), Vec::new());
        for &x in &xs {
            let polys = parts.section(x);
            area.push(polys.iter().map(|q| area_below(q, t)).sum::<f64>() / 1e6);
            half.push(lines::crossings(&polys, 2, t, 1).iter().fold(0.0_f64, |a, y| a.max(y.abs())) / 1000.0);
        }
        let (mut vol, mut mom) = (0.0, 0.0);
        for i in 1..xs.len() {
            let dx = (xs[i] - xs[i - 1]) / 1000.0;
            vol += dx * (area[i] + area[i - 1]) / 2.0;
            mom += dx * (area[i] * xs[i] + area[i - 1] * xs[i - 1]) / 2000.0;
        }
        let amax = area.iter().fold(0.0_f64, |a, b| a.max(*b));
        let bwl = 2.0 * half.iter().fold(0.0_f64, |a, b| a.max(*b));
        let len = doc["hull"]["dims"]["lbp"].as_f64().unwrap_or((xs[xs.len() - 1] - xs[0]) / 1000.0);
        let tm = t / 1000.0;
        let ok = vol > 0.0 && amax > 0.0 && bwl > 0.0;
        out["curves"] = json!({
            "draft": tm, "stations": labels, "x": xs.iter().map(|x| x / 1000.0).collect::<Vec<_>>(),
            "area": area, "half_breadth": half, "chord_mm": parts.chord,
            "volume": vol, "lcb": if ok { json!(mom / vol) } else { Value::Null },
            "bwl": bwl, "length": len,
            "cb": if ok { json!(vol / (len * bwl * tm)) } else { Value::Null },
            "cp": if ok { json!(vol / (amax * len)) } else { Value::Null },
            "cm": if ok { json!(amax / (bwl * tm)) } else { Value::Null },
            "area_inflections": inflections(&area, &labels),
            "waterline_inflections": inflections(&half, &labels),
            "targets": doc["hull"]["dims"]["targets"],
        });
    }
    if p["note"].as_bool().unwrap_or(true) {
        note::show(note::LOFT, &loft_text(&out), m.lo, m.hi)?;
    }
    progress(1.0);
    Ok(out)
}

fn loft_text(out: &Value) -> String {
    let mut t = format!("{}\n", note::LOFT);
    t.push_str(&format!("Body {}: {} sections{}. Volume {:.3} m³, length {:.3} m, beam {:.3} m.\n",
                        out["body"].as_str().unwrap_or(""), names(&out["sections"]).len(),
                        if out["mirrored"] == true { ", mirrored about the centreplane" } else { "" },
                        num(&out["volume"]), num(&out["length"]), num(&out["beam"])));
    if out["below_baseline"] == true {
        t.push_str(&format!("WARNING: the hull goes {:.1} mm below the baseline. Change the sections near the keel.\n", -num(&out["lowest"]) * 1000.0));
    }
    let c = &out["curves"];
    if c.is_object() {
        t.push_str(&format!("At the design draft {:.3} m (areas from station cuts, volume by the trapezoid rule):\n", num(&c["draft"])));
        t.push_str("Station   x (m)   Area (m²)  Half-breadth (m)\n");
        let st = names(&c["stations"]);
        for (i, s) in st.iter().enumerate() {
            t.push_str(&format!("{:<7} {:7.3}  {:9.3}  {:9.3}\n", s, num(&c["x"][i]), num(&c["area"][i]), num(&c["half_breadth"][i])));
        }
        if c["cb"].is_number() {
            t.push_str(&format!("∇ {:.2} m³, LCB {:.3} m, BWL {:.3} m, Cb {:.3}, Cp {:.3}, Cm {:.3} (L = {:.3} m)\n",
                                num(&c["volume"]), num(&c["lcb"]), num(&c["bwl"]), num(&c["cb"]), num(&c["cp"]), num(&c["cm"]), num(&c["length"])));
        }
        let tg = &c["targets"];
        let list: Vec<String> = [("cb", "Cb"), ("cp", "Cp"), ("cm", "Cm"), ("lcb", "LCB")].iter()
            .filter_map(|(k, label)| tg[*k].as_f64().map(|x| format!("{label} {}", g(x, 4)))).collect();
        if !list.is_empty() {
            t.push_str(&format!("Targets: {}\n", list.join(", ")));
        }
        for (key, label) in [("area_inflections", "sectional area curve"), ("waterline_inflections", "design waterline")] {
            let at = names(&c[key]);
            if !at.is_empty() {
                t.push_str(&format!("The curvature of the {label} changes sign near: {}\n", at.join(", ")));
            }
        }
    }
    t.trim_end().to_string()
}
