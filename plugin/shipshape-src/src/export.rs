//! The exporters (spec EX-06 to EX-09): files in the folder that the user approved for the
//! plugin (the folder grant `exports` of the manifest).
//!
//! A plugin cannot call `file.export_stl` or `file.export_step` with a path: SolidCraft 0.62
//! refuses the path. So the plugin makes the STL from `model.mesh` and writes it with the
//! `files` interface. For STEP, use File > Export in the app (EX-06).

use serde_json::{Value, json};

use crate::craft::plugin::files;
use crate::hydro::{self, Hull, ON_PLANE};
use crate::mesh::{self, Mesh};
use crate::frame::V3;
use crate::{PluginError, host, invalid};

/// The name of the folder grant in the manifest.
pub const GRANT: &str = "exports";

/// Writes a file in the approved folder. `path` is relative to it.
pub fn write(path: &str, data: &[u8]) -> Result<(), PluginError> {
    files::write_file(GRANT, path, data)
}

/// A file name stem from the form: letters, digits, `-` and `_` only.
pub fn stem(p: &Value, default: &str) -> Result<String, PluginError> {
    let s = p["name"].as_str().map(str::trim).filter(|s| !s.is_empty()).unwrap_or(default);
    if s.len() > 64 || !s.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
        return Err(invalid("name", "use at most 64 letters, digits, - and _ for the file name"));
    }
    Ok(s.to_string())
}

/// The mesh of the hull (or of its port half), in model mm, and the chord tolerance used.
/// The half is the part with y ≥ 0 in the ship frame, closed on the centreplane.
pub fn hull_mesh(hull: &Hull, half: bool, chord: f64) -> Result<(Mesh, f64), PluginError> {
    let fr = hull.frame;
    let cp0 = host::checkpoint()?;
    let mut names: Vec<String> = Vec::new();
    if half {
        for b in host::measure(&hull.bodies)? {
            let y = fr.extent(b.lo, b.hi, 1);
            if y.0 + ON_PLANE < 0.0 && 0.0 < y.1 - ON_PLANE {
                let pieces = host::split(&b.name, fr.to_model([0.0, 0.0, 0.0]), fr.port)?;
                for q in host::measure(&pieces)? {
                    if fr.to_ship(q.center)[1] > 0.0 {
                        names.push(q.name);
                    }
                }
            } else if y.0 >= -ON_PLANE {
                names.push(b.name);
            }
        }
        if names.is_empty() {
            return Err(invalid("half", "no part of the hull is on the port side of the centreplane"));
        }
    } else {
        names = hull.bodies.clone();
    }
    let mut all = Mesh::default();
    let mut used: f64 = 0.0;
    for b in host::measure(&names)? {
        let d = [b.hi[0] - b.lo[0], b.hi[1] - b.lo[1], b.hi[2] - b.lo[2]];
        let size = (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt();
        let (m, t) = mesh::fit(&b.name, chord, size)?;
        used = used.max(t);
        all.add(&m);
    }
    host::restore(&cp0, false)?;
    Ok((all, used))
}

fn foam_header(class: &str, object: &str) -> String {
    format!("FoamFile\n{{\n    version     2.0;\n    format      ascii;\n    class       {class};\n    object      {object};\n}}\n\n")
}

/// `blockMeshDict`: a box domain from the hull size (m). x: 1.5 L ahead of the bow and 3 L
/// astern; y: 1.5 L to each side (0 to 1.5 L for a half hull); z: 1.5 L below the baseline and
/// 0.5 L above the top of the hull. Cells of about L / 20.
fn block_mesh(lo: [f64; 3], hi: [f64; 3], half: bool) -> String {
    let l = hi[0] - lo[0];
    let (x0, x1) = (lo[0] - 3.0 * l, hi[0] + 1.5 * l);
    let (y0, y1) = (if half { 0.0 } else { -1.5 * l }, 1.5 * l);
    let (z0, z1) = (lo[2] - 1.5 * l, hi[2] + 0.5 * l);
    let cell = l / 20.0;
    let n = |a: f64, b: f64| ((b - a) / cell).round().max(1.0) as u32;
    let side = if half { "symmetryPlane" } else { "patch" };
    format!("{}// Made by the Shipshape plugin from the hull size. Check the domain and the cell size.\n\
scale 1;\n\nvertices\n(\n    ({x0:.4} {y0:.4} {z0:.4})\n    ({x1:.4} {y0:.4} {z0:.4})\n    ({x1:.4} {y1:.4} {z0:.4})\n    ({x0:.4} {y1:.4} {z0:.4})\n    \
({x0:.4} {y0:.4} {z1:.4})\n    ({x1:.4} {y0:.4} {z1:.4})\n    ({x1:.4} {y1:.4} {z1:.4})\n    ({x0:.4} {y1:.4} {z1:.4})\n);\n\n\
blocks\n(\n    hex (0 1 2 3 4 5 6 7) ({} {} {}) simpleGrading (1 1 1)\n);\n\nedges\n(\n);\n\n\
boundary\n(\n    inlet\n    {{\n        type patch;\n        faces ((1 2 6 5));\n    }}\n    outlet\n    {{\n        type patch;\n        faces ((0 4 7 3));\n    }}\n    \
bottom\n    {{\n        type patch;\n        faces ((0 3 2 1));\n    }}\n    atmosphere\n    {{\n        type patch;\n        faces ((4 5 6 7));\n    }}\n    \
side\n    {{\n        type patch;\n        faces ((3 7 6 2));\n    }}\n    midPlane\n    {{\n        type {side};\n        faces ((0 1 5 4));\n    }}\n);\n",
            foam_header("dictionary", "blockMeshDict"), n(x0, x1), n(y0, y1), n(z0, z1))
}

/// A `snappyHexMeshDict` skeleton for the hull surface.
fn snappy(name: &str, lo: [f64; 3], hi: [f64; 3]) -> String {
    let l = hi[0] - lo[0];
    // A point in the water, outside the hull: ahead of the bow, below the baseline.
    let (px, py, pz) = (hi[0] + 0.5 * l, 0.25 * l, lo[2] - 0.25 * l);
    format!("{}// A skeleton made by the Shipshape plugin. Set the refinement levels and the layers for your case.\n\
castellatedMesh true;\nsnap            true;\naddLayers       false;\n\n\
geometry\n{{\n    {name}.stl\n    {{\n        type triSurfaceMesh;\n        name hull;\n    }}\n}}\n\n\
castellatedMeshControls\n{{\n    maxLocalCells 1000000;\n    maxGlobalCells 4000000;\n    minRefinementCells 0;\n    nCellsBetweenLevels 3;\n    \
features ();\n    refinementSurfaces\n    {{\n        hull\n        {{\n            level (3 4);\n            patchInfo {{ type wall; }}\n        }}\n    }}\n    \
resolveFeatureAngle 45;\n    refinementRegions {{}}\n    locationInMesh ({px:.4} {py:.4} {pz:.4});\n    allowFreeStandingZoneFaces true;\n}}\n\n\
snapControls\n{{\n    nSmoothPatch 3;\n    tolerance 2.0;\n    nSolveIter 100;\n    nRelaxIter 5;\n}}\n\n\
addLayersControls\n{{\n    relativeSizes true;\n    layers {{}}\n    expansionRatio 1.2;\n    finalLayerThickness 0.5;\n    minThickness 0.1;\n    nGrow 0;\n    \
featureAngle 60;\n    nRelaxIter 5;\n    nSmoothSurfaceNormals 1;\n    nSmoothNormals 3;\n    nSmoothThickness 10;\n    maxFaceThicknessRatio 0.5;\n    \
maxThicknessToMedialRatio 0.3;\n    minMedialAxisAngle 90;\n    nBufferCellsNoExtrude 0;\n    nLayerIter 50;\n}}\n\n\
meshQualityControls\n{{\n    maxNonOrtho 65;\n    maxBoundarySkewness 20;\n    maxInternalSkewness 4;\n    maxConcave 80;\n    minVol 1e-13;\n    minTetQuality 1e-30;\n    \
minArea -1;\n    minTwist 0.05;\n    minDeterminant 0.001;\n    minFaceWeight 0.05;\n    minVolRatio 0.01;\n    minTriangleTwist -1;\n    nSmoothScale 4;\n    errorReduction 0.75;\n}}\n\n\
mergeTolerance 1e-6;\n", foam_header("dictionary", "snappyHexMeshDict"))
}

/// `export-cfd`: the hull as a closed STL (EX-07), a sidecar JSON (EX-08) and, when asked for,
/// an OpenFOAM case stub (EX-09). Returns what it wrote.
pub fn cfd(p: &Value, hull: &Hull) -> Result<Value, PluginError> {
    let name = stem(p, "hull")?;
    let half = p["half"].as_bool().unwrap_or(false);
    let chord = p["chord_mm"].as_f64().unwrap_or(1.0);
    if !(0.001..=1000.0).contains(&chord) {
        return Err(invalid("chord_mm", "give a chord tolerance from 0.001 mm to 1000 mm"));
    }
    let units = p["units"].as_str().unwrap_or("m");
    let scale = match units {
        "m" => 1e-3,
        "mm" => 1.0,
        _ => return Err(invalid("units", "use m or mm")),
    };
    let ship = p["ship_frame"].as_bool().unwrap_or(true);
    let write_files = p["write_files"].as_bool().unwrap_or(true);
    let openfoam = p["openfoam"].as_bool().unwrap_or(false);

    crate::control::progress(0.05, "mesh");
    let (model, used) = hull_mesh(hull, half, chord)?;
    let mut m = if ship { model.to_ship(&hull.frame, scale) } else { model.scaled(scale) };
    if m.signed_volume() < 0.0 {
        m.flip();
    }
    let open = m.open_edges();
    let (lo, hi) = m.bounds();
    let unit3 = scale * scale * scale;
    let volume_m3 = m.signed_volume() / unit3 * 1e-9;
    let area_m2 = m.area() / (scale * scale) * 1e-6;

    // The floating condition for the sidecar: upright at even keel, at the draft of the form.
    let mut floating = Value::Null;
    if let Some(t) = p["draft_mm"].as_f64().filter(|t| *t > 0.0) {
        crate::control::progress(0.5, "hydrostatics");
        let rows = hydro::upright(hull, &[t], |_| {})?;
        let r = hydro::row(&rows[0], hull.density, hull.lpp);
        let lcg = p["lcg_m"].as_f64().unwrap_or(host::num(&r["lcb"]));
        floating = json!({
            "draft": r["draft"], "trim": 0.0, "heel": 0.0, "lwl": r["lwl"], "bwl": r["bwl"],
            "volume": r["volume"], "displacement": r["displacement"], "wetted_surface": r["wsa"],
            "lcb": r["lcb"], "kb": r["kb"], "lcg": lcg, "density": hull.density,
        });
    }
    let mut files: Vec<String> = vec![format!("{name}.stl"), format!("{name}.json")];
    let side = json!({
        "format": "shipshape-cfd/1",
        "stl": {"file": format!("{name}.stl"), "units": units, "triangles": m.t.len(), "closed": open == 0,
                "open_edges": open, "normals": "outward", "chord_mm": used, "chord_asked_mm": chord,
                "half": half, "half_side": if half { json!("port (y >= 0), closed on the centreplane") } else { Value::Null },
                "box_min": lo, "box_max": hi, "volume_m3": volume_m3, "area_m2": area_m2},
        "frame": if ship {
            json!({"name": "ship", "x": "forward from AP", "y": "to port from the centreplane", "z": "up from the baseline",
                   "reference_point": [0.0, 0.0, 0.0], "model": hull.frame.to_json()})
        } else {
            json!({"name": "model", "reference_point": hull.frame.to_json()["origin"], "model": hull.frame.to_json()})
        },
        "units": {"stl": units, "floating": "m, m², m³, t, t/m³"},
        "floating": floating,
        "note": "Results are not from approved software. Check them before design use.",
    });
    if write_files {
        crate::control::progress(0.8, "files");
        write(&format!("{name}.stl"), &m.stl(&name))?;
        write(&format!("{name}.json"), serde_json::to_string_pretty(&side).unwrap_or_default().as_bytes())?;
    }
    if openfoam {
        // OpenFOAM takes metres, in the ship frame.
        let mut f = model.to_ship(&hull.frame, 1e-3);
        if f.signed_volume() < 0.0 {
            f.flip();
        }
        let (flo, fhi) = f.bounds();
        let case = format!("{name}-openfoam");
        let parts: Vec<(String, Vec<u8>)> = vec![
            (format!("{case}/constant/triSurface/{name}.stl"), f.stl(&name)),
            (format!("{case}/system/blockMeshDict"), block_mesh(flo, fhi, half).into_bytes()),
            (format!("{case}/system/snappyHexMeshDict"), snappy(&name, flo, fhi).into_bytes()),
            (format!("{case}/README.txt"), format!(
                "OpenFOAM case stub from the Shipshape plugin.\n\nconstant/triSurface/{name}.stl  the hull in m, ship frame (x forward from AP, y to port, z up from the baseline)\n\
system/blockMeshDict           a box domain from the hull size\nsystem/snappyHexMeshDict       a skeleton: set the refinement and the layers\n\n\
This is not a complete case. Add controlDict, fvSchemes, fvSolution and the fields for your solver.\n").into_bytes()),
        ];
        for (path, data) in &parts {
            if write_files {
                write(path, data)?;
            }
            files.push(path.clone());
        }
    }
    Ok(json!({"files": files, "written": write_files, "sidecar": side}))
}

/// The result as text for the note.
pub fn cfd_text(title: &str, out: &Value) -> String {
    let s = &out["sidecar"]["stl"];
    let mut t = format!("{title}\n");
    t.push_str(&format!("{} triangles, {}, chord {:.3} mm", s["triangles"], if s["closed"] == true { "closed" } else { "NOT closed" },
                        host::num(&s["chord_mm"])));
    if host::num(&s["chord_mm"]) > host::num(&s["chord_asked_mm"]) * 1.001 {
        t.push_str(&format!(" (asked {} mm: the plugin gets at most {} triangles for one body)", s["chord_asked_mm"], mesh::BUDGET));
    }
    t.push_str(&format!("\nUnits {}; volume {:.3} m³; area {:.2} m²\n", s["units"].as_str().unwrap_or(""), host::num(&s["volume_m3"]),
                        host::num(&s["area_m2"])));
    t.push_str(if out["written"] == true { "Files in the plugin's export folder:\n" } else { "Files (not written):\n" });
    for f in out["files"].as_array().into_iter().flatten() {
        t.push_str(&format!("  {}\n", f.as_str().unwrap_or("")));
    }
    t.trim_end().to_string()
}

// -- lines plan (EX-01 to EX-04) ---------------------------------------------------------------

use crate::draw::nice_step;
use crate::lines::{self, Dxf, Poly};

const LAYERS: [(&str, u8); 10] = [("STATIONS", 1), ("WATERLINES", 5), ("BUTTOCKS", 3), ("DWL", 4), ("GRID", 8),
                                 ("PROFILE", 7), ("TEXT", 7), ("0", 7), ("DECK", 6), ("DIAGONALS", 2)];

/// Values from `step` in steps of `step`, below `end` (not nearer to it than 1 % of the step).
fn steps(step: f64, end: f64) -> Vec<f64> {
    let mut out = Vec::new();
    let mut v = step;
    while v < end - 0.01 * step && out.len() < 60 {
        out.push(v);
        v += step;
    }
    out
}

fn num(v: f64) -> String {
    if (v - v.round()).abs() < 1e-6 { format!("{}", v.round() as i64) } else { format!("{v:.1}") }
}

/// The curves and the offsets of the lines plan, in mm in the ship frame.
pub struct LinesData {
    pub n_st: usize,
    pub lbp: f64,
    pub xs: Vec<f64>,
    pub wls: Vec<f64>,
    pub bts: Vec<f64>,
    pub dwl: Option<f64>,
    /// The waterlines of the table of offsets: `wls` and the DWL.
    pub levels: Vec<f64>,
    pub sections: Vec<Vec<Poly>>,
    pub wl_curves: Vec<Vec<Poly>>,
    pub dwl_curves: Option<Vec<Poly>>,
    pub bt_curves: Vec<Vec<Poly>>,
    pub profile: Vec<Poly>,
    pub lo: V3,
    pub hi: V3,
    pub half_b: f64,
    pub chord: f64,
    pub triangles: usize,
    pub half_breadths: Vec<Vec<Option<f64>>>,
    pub heights: Vec<Vec<Option<f64>>>,
    pub keel: Vec<Option<f64>>,
    pub sheer: Vec<Option<f64>>,
    /// The deck edge in the plan: (x, half-breadth) from aft to forward.
    pub deck: Vec<[f64; 2]>,
    pub diagonals: Vec<Diagonal>,
}

/// A diagonal: the plane through the centreline at the height `z`, down and out at `angle`
/// (degrees) from the horizontal in the body plan. `pts`: (x, distance from the centreline in
/// that plane) of the hull curve, from aft to forward: the developed diagonal.
pub struct Diagonal {
    pub z: f64,
    pub angle: f64,
    pub pts: Vec<[f64; 2]>,
}

impl Diagonal {
    /// The largest distance along the diagonal to the hull (mm).
    pub fn reach(&self) -> f64 {
        self.pts.iter().fold(0.0, |m, q| m.max(q[1]))
    }
}

/// The deck edge of a section (outlines in the ship frame): the point on the port side (y > 0)
/// that is farthest up and out, in the direction (1 / half breadth, 1 / depth).
fn deck_point(polys: &[Poly], half_b: f64, depth: f64) -> Option<[f64; 2]> {
    polys.iter().flatten().filter(|q| q[1] >= 0.0)
        .max_by(|a, b| (a[1] / half_b + a[2] / depth).total_cmp(&(b[1] / half_b + b[2] / depth)))
        .map(|q| [q[0], q[1]])
}

/// The farthest point where the ray from (0, z) down and out at `angle` meets the outlines in
/// the y-z plane: its distance from (0, z).
fn diagonal_hit(polys: &[Poly], z: f64, angle: f64) -> Option<f64> {
    let (dy, dz) = (angle.to_radians().cos(), -angle.to_radians().sin());
    let mut best: Option<f64> = None;
    for poly in polys {
        for w in poly.windows(2) {
            let (a, b) = ([w[0][1], w[0][2] - z], [w[1][1], w[1][2] - z]);
            let (ex, ez) = (b[0] - a[0], b[1] - a[1]);
            let den = dy * ez - dz * ex;
            if den.abs() < 1e-12 {
                continue;
            }
            // a + s e = t d
            let t = (a[0] * ez - a[1] * ex) / den;
            let s = (a[0] * dz - a[1] * dy) / den;
            if t >= 0.0 && (-1e-9..=1.0 + 1e-9).contains(&s) {
                best = Some(best.map_or(t, |m: f64| m.max(t)));
            }
        }
    }
    best
}

/// The heights (mm) of the diagonals: `auto` (one at the DWL, or at half the depth), `none`, or
/// heights in mm.
fn diagonal_heights(p: &Value, dwl: Option<f64>, lo: f64, hi: f64) -> Result<Vec<f64>, PluginError> {
    let text = p["diagonals"].as_str().unwrap_or("auto").trim().to_lowercase();
    match text.as_str() {
        "" | "auto" => Ok(vec![dwl.unwrap_or((lo.max(0.0) + hi) / 2.0)]),
        "none" => Ok(Vec::new()),
        _ => {
            let mut out = Vec::new();
            for w in text.split(|c: char| c.is_whitespace() || c == ';').filter(|s| !s.is_empty()) {
                let z = w.replace(',', ".").parse::<f64>().map_err(|_| invalid("diagonals", format!("`{w}` is not a height in mm")))?;
                if !(lo < z && z < hi) {
                    return Err(invalid("diagonals", format!("the height {w} mm is not inside the hull ({lo:.0} mm to {hi:.0} mm)")));
                }
                out.push(z);
            }
            if out.len() > 4 {
                return Err(invalid("diagonals", "give 4 diagonals at most"));
            }
            Ok(out)
        }
    }
}

/// Cuts and meshes the hull, and takes the curves of the lines plan from the meshes.
pub fn lines_data(p: &Value, hull: &Hull, chord: f64) -> Result<LinesData, PluginError> {
    let p = &crate::extents::lengths(p, &hull.ext)?;
    if !(0.001..=1000.0).contains(&chord) {
        return Err(invalid("chord_mm", "give a chord tolerance from 0.001 mm to 1000 mm"));
    }
    let n_st = p["stations"].as_u64().unwrap_or(11) as usize;
    if !(2..=41).contains(&n_st) {
        return Err(invalid("stations", "give 2 to 41 stations"));
    }
    let whole = host::measure(&hull.bodies)?;
    let fr = hull.frame;
    let ext = |k: usize| whole.iter().map(|b| fr.extent(b.lo, b.hi, k))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let (_, x_hi) = ext(0);
    // LBP: the form's (in mm or % of the box), else the box's length (the saved length or the
    // bow end of the hull), else the bow end.
    let box_len = if hull.ext.hi[0] > 0.0 { hull.ext.hi[0] } else { x_hi };
    let lbp = p["lpp_mm"].as_f64().filter(|l| *l > 0.0).or(hull.lpp).unwrap_or(box_len);
    if !(lbp > 0.0) {
        return Err(invalid("lpp_mm", "give the length between perpendiculars, or put AP at the origin"));
    }
    let xs: Vec<f64> = (0..n_st).map(|i| lbp * i as f64 / (n_st - 1) as f64).collect();

    let parts = lines::parts(hull, &xs, chord, |f| crate::control::progress(f as f32, "sections"))?;
    let (lo, hi) = (parts.lo, parts.hi);
    let half_b = hi[1].max(-lo[1]);
    let wl_step = p["waterline_spacing_mm"].as_f64().filter(|s| *s > 0.0).unwrap_or_else(|| nice_step((hi[2] - lo[2].max(0.0)) / 6.0));
    let bt_step = p["buttock_spacing_mm"].as_f64().filter(|s| *s > 0.0).unwrap_or_else(|| nice_step(half_b / 3.0));
    let wls = steps(wl_step, hi[2]);
    let bts = steps(bt_step, half_b);
    let dwl = p["dwl_mm"].as_f64().filter(|t| *t > 0.0 && *t < hi[2]);

    let sections: Vec<Vec<Poly>> = xs.iter().map(|&x| parts.section(x)).collect();
    let wl_curves: Vec<Vec<Poly>> = wls.iter().map(|&z| lines::clip(&parts.slice(2, z), 1, 1.0)).collect();
    let dwl_curves = dwl.map(|z| lines::clip(&parts.slice(2, z), 1, 1.0));
    let bt_curves: Vec<Vec<Poly>> = bts.iter().map(|&y| parts.slice(1, y)).collect();
    let profile = parts.slice(1, 0.0);

    // The table of offsets, from the station sections.
    let largest = |v: Vec<f64>| v.into_iter().fold(None, |m: Option<f64>, x| Some(m.map_or(x, |m| m.max(x))));
    let least = |v: Vec<f64>| v.into_iter().fold(None, |m: Option<f64>, x| Some(m.map_or(x, |m| m.min(x))));
    let mut levels = wls.clone();
    if let Some(z) = dwl {
        levels.push(z);
        levels.sort_by(f64::total_cmp);
        levels.dedup_by(|a, b| (*a - *b).abs() < 1e-6);
    }
    let half_breadths: Vec<Vec<Option<f64>>> = sections.iter()
        .map(|s| levels.iter().map(|&z| largest(lines::crossings(s, 2, z, 1))).collect()).collect();
    let heights: Vec<Vec<Option<f64>>> = sections.iter()
        .map(|s| bts.iter().map(|&y| least(lines::crossings(s, 1, y, 2))).collect()).collect();
    let keel: Vec<Option<f64>> = sections.iter().map(|s| least(s.iter().flatten().map(|q| q[2]).collect())).collect();
    let sheer: Vec<Option<f64>> = sections.iter().map(|s| largest(s.iter().flatten().map(|q| q[2]).collect())).collect();

    // The deck edge and the diagonals, from the sections at the stations and at 80 more places
    // (cuts of the meshes, no host calls).
    let mut cuts: Vec<(f64, Vec<Poly>)> = xs.iter().copied().zip(sections.iter().cloned()).collect();
    for i in 1..80 {
        let x = lo[0] + (hi[0] - lo[0]) * i as f64 / 80.0;
        if xs.iter().all(|s| (s - x).abs() > 1.0) {
            cuts.push((x, parts.slice(0, x)));
        }
    }
    cuts.sort_by(|a, b| a.0.total_cmp(&b.0));
    let depth = (hi[2] - lo[2].max(0.0)).max(1.0);
    let mut deck: Vec<[f64; 2]> = cuts.iter().filter_map(|(_, s)| deck_point(s, half_b.max(1.0), depth)).collect();
    // The stem: the deck edge ends on the centreline at the forward end of the sheer.
    if let Some(q) = profile.iter().flatten().filter(|q| q[2] > hi[2] - depth / 3.0).max_by(|a, b| a[0].total_cmp(&b[0])) {
        if deck.last().is_some_and(|l| q[0] > l[0] + 1.0) {
            deck.push([q[0], 0.0]);
        }
    }
    let angle = p["diagonal_angle_deg"].as_f64().unwrap_or(45.0);
    if !(10.0..=80.0).contains(&angle) {
        return Err(invalid("diagonal_angle_deg", "give an angle from 10 to 80 degrees"));
    }
    let diagonals: Vec<Diagonal> = diagonal_heights(p, dwl, lo[2], hi[2])?.into_iter().map(|z| Diagonal {
        z, angle,
        pts: cuts.iter().filter_map(|(x, s)| diagonal_hit(s, z, angle).map(|t| [*x, t])).collect(),
    }).collect();
    Ok(LinesData {
        n_st, lbp, xs, wls, bts, dwl, levels, sections, wl_curves, dwl_curves, bt_curves, profile, lo, hi, half_b,
        chord: parts.chord, triangles: parts.triangles, half_breadths, heights, keel, sheer, deck, diagonals,
    })
}

/// The frame of the plan for a text height `th` (mm at 1:1): z0, z1 and x0, x1 of the grid.
fn plan_frame(d: &LinesData, th: f64) -> (f64, f64, f64, f64) {
    (d.lo[2].min(0.0) - th, d.hi[2] + th, d.lo[0].min(0.0) - th, d.hi[0].max(d.lbp) + th)
}

/// The lines plan at 1:1: profile at the top left, half-breadth plan below it, body plan on the
/// right. `th` is the text height.
pub fn plan(data: &LinesData, th: f64) -> lines::Plan {
    plan_with(data, th, false, &|v| num(v))
}

/// The lines plan, as `plan`. With `body_below`, the body plan is under the half-breadth plan, at
/// its aft end, and not on the right of the profile: the plan is then narrower and higher.
/// `label` writes the height of a waterline or the offset of a buttock (mm) in the labels.
pub fn plan_with(data: &LinesData, th: f64, body_below: bool, label: &dyn Fn(f64) -> String) -> lines::Plan {
    let LinesData { n_st, lbp, xs, wls, bts, dwl, sections, wl_curves, dwl_curves, bt_curves, profile, half_b, deck, diagonals, .. } = data;
    let (n_st, lbp, half_b, dwl) = (*n_st, *lbp, *half_b, *dwl);
    let gap = 6.0 * th;
    let (z0, z1, x0, x1) = plan_frame(data, th);
    // The developed diagonals go above the centreline of the half-breadth plan (the other side).
    let reach = diagonals.iter().fold(0.0f64, |m, d| m.max(d.reach()));
    let up_room = if reach > 0.0 { reach + 2.0 * th } else { 0.0 };
    let y_base = z0 - gap - up_room;               // the centreline of the half-breadth plan
    // The centreline of the body plan, and how far its heights move down from the profile's.
    let (bx, bz) = if body_below {
        let below = y_base - half_b - 3.6 * th - gap;   // under the station labels of the half-breadth plan
        (x0 + half_b + th, below - (z1 + 2.4 * th))
    } else {
        (x1 + gap + half_b + 2.0 * th, 0.0)
    };
    let mut d = lines::Plan::default();
    let xz = |q: &V3| [q[0], q[2]];
    let xy = |q: &V3| [q[0], y_base - q[1]];
    // Profile.
    d.line("GRID", [x0, 0.0], [x1, 0.0]);
    for (i, &x) in xs.iter().enumerate() {
        d.line("GRID", [x, z0], [x, z1]);
        d.line("GRID", [x, y_base + th], [x, y_base - half_b - th]);
        let label = if i == 0 { "AP".to_string() } else if i == n_st - 1 { "FP".to_string() } else { i.to_string() };
        d.text("TEXT", [x - 0.4 * th, z0 - 1.6 * th], th, &label);
        d.text("TEXT", [x - 0.4 * th, y_base - half_b - 2.6 * th], th, &label);
    }
    for &z in wls {
        d.line("GRID", [x0, z], [x1, z]);
        d.text("TEXT", [x0 - 6.0 * th, z - 0.4 * th], th, &format!("WL {}", label(z)));
        d.line("GRID", [bx - half_b - th, z + bz], [bx + half_b + th, z + bz]);
    }
    if let Some(z) = dwl {
        d.line("DWL", [x0, z], [x1, z]);
        d.text("TEXT", [x1 + th, z - 0.4 * th], th, "DWL");
        d.line("DWL", [bx - half_b - th, z + bz], [bx + half_b + th, z + bz]);
    }
    for c in profile {
        d.poly("PROFILE", &c.iter().map(xz).collect::<Vec<_>>());
    }
    for curves in bt_curves {
        for c in curves {
            d.poly("BUTTOCKS", &c.iter().map(xz).collect::<Vec<_>>());
        }
    }
    d.text("TEXT", [x0, z1 + th], 1.4 * th, "PROFILE");
    // Half-breadth plan (port side, drawn below the centreline).
    d.line("GRID", [x0, y_base], [x1, y_base]);
    for &y in bts {
        d.line("GRID", [x0, y_base - y], [x1, y_base - y]);
        d.text("TEXT", [x0 - 6.0 * th, y_base - y - 0.4 * th], th, &format!("B {}", label(y)));
        for s in [-1.0, 1.0] {
            d.line("GRID", [bx + s * y, z0 + bz], [bx + s * y, z1 + bz]);
        }
    }
    for curves in wl_curves {
        for c in curves {
            d.poly("WATERLINES", &c.iter().map(xy).collect::<Vec<_>>());
        }
    }
    for c in dwl_curves.iter().flatten() {
        d.poly("DWL", &c.iter().map(xy).collect::<Vec<_>>());
    }
    let deck_pts: Vec<[f64; 2]> = deck.iter().map(|q| [q[0], y_base - q[1]]).collect();
    d.poly("DECK", &deck_pts);
    // Its name goes under it, between two station names near the middle.
    if n_st >= 2 && !deck.is_empty() {
        let k = (n_st - 1) / 2;
        let xm = (xs[k] + xs[k + 1]) / 2.0;
        let q = deck.iter().min_by(|a, b| (a[0] - xm).abs().total_cmp(&(b[0] - xm).abs())).unwrap();
        d.text("TEXT", [xm - 3.0 * th, y_base - q[1] - 2.6 * th], th, "Deck edge");
    }
    for (k, dg) in diagonals.iter().enumerate() {
        let name = format!("D{}", k + 1);
        d.poly("DIAGONALS", &dg.pts.iter().map(|q| [q[0], y_base + q[1]]).collect::<Vec<_>>());
        if let Some(q) = dg.pts.iter().max_by(|a, b| a[1].total_cmp(&b[1])) {
            d.text("TEXT", [q[0], y_base + q[1] + 0.4 * th], th, &name);
        }
    }
    d.text("TEXT", [x0, y_base + up_room + 2.0 * th], 1.4 * th, "HALF-BREADTH PLAN");
    // Body plan: the forward stations on the right, the aft stations on the left.
    d.line("GRID", [bx, z0 + bz], [bx, z1 + bz]);
    d.line("GRID", [bx - half_b - th, bz], [bx + half_b + th, bz]);
    let mid = lbp / 2.0;
    for (i, s) in sections.iter().enumerate() {
        let sides: &[f64] = if (xs[i] - mid).abs() < 1e-6 { &[-1.0, 1.0] } else if xs[i] > mid { &[1.0] } else { &[-1.0] };
        let half = lines::clip(s, 1, 1.0);
        for &side in sides {
            for c in &half {
                d.poly("STATIONS", &c.iter().map(|q| [bx + side * q[1], q[2] + bz]).collect::<Vec<_>>());
            }
        }
    }
    // The diagonals in the body plan: straight lines from the centreline, on both sides.
    for (k, dg) in diagonals.iter().enumerate() {
        let r = dg.reach() + th;
        let (c, s) = (dg.angle.to_radians().cos(), dg.angle.to_radians().sin());
        for side in [-1.0, 1.0] {
            d.line("DIAGONALS", [bx, dg.z + bz], [bx + side * r * c, dg.z - r * s + bz]);
        }
        d.text("TEXT", [bx + r * c + 0.4 * th, dg.z - r * s + bz - 0.4 * th], th, &format!("D{}", k + 1));
    }
    d.text("TEXT", [bx - half_b, z1 + bz + th], 1.4 * th, "BODY PLAN");
    d
}

/// `export-lines`: the lines plan as DXF (EX-01, EX-02), one DXF for each station at 1:1
/// (EX-03) and the table of offsets as CSV (EX-04). Returns what it wrote and the offsets.
pub fn lines_plan(p: &Value, hull: &Hull) -> Result<Value, PluginError> {
    let name = stem(p, "lines")?;
    let write_files = p["write_files"].as_bool().unwrap_or(true);
    let chord = p["chord_mm"].as_f64().unwrap_or(0.25);
    let data = lines_data(p, hull, chord)?;
    let LinesData { xs, wls, bts, dwl, levels, sections, wl_curves, bt_curves, half_b, half_breadths, heights, keel, sheer, .. } = &data;
    let (half_b, dwl) = (*half_b, *dwl);
    let parts_chord = data.chord;
    let th = ((data.hi[2] - data.lo[2]) / 30.0).max(1.0);
    let (z0, z1, _, _) = plan_frame(&data, th);
    let cell = |v: &Option<f64>| v.map(|x| format!("{x:.1}")).unwrap_or_default();
    let mut csv = format!("Shipshape table of offsets,mm,chord tolerance {:.3} mm\n\nHalf-breadths\nStation,x", parts_chord);
    for &z in levels {
        csv.push_str(&format!(",WL {}{}", num(z), if Some(z) == dwl { " (DWL)" } else { "" }));
    }
    csv.push('\n');
    for (i, row) in half_breadths.iter().enumerate() {
        csv.push_str(&format!("{i},{:.1}", xs[i]));
        for v in row {
            csv.push_str(&format!(",{}", cell(v)));
        }
        csv.push('\n');
    }
    csv.push_str("\nHeights above the baseline\nStation,x,Keel");
    for &y in bts {
        csv.push_str(&format!(",Butt {}", num(y)));
    }
    csv.push_str(",Sheer\n");
    for (i, row) in heights.iter().enumerate() {
        csv.push_str(&format!("{i},{:.1},{}", xs[i], cell(&keel[i])));
        for v in row {
            csv.push_str(&format!(",{}", cell(v)));
        }
        csv.push_str(&format!(",{}\n", cell(&sheer[i])));
    }

    let (plan, plan_entities) = plan(&data, th).dxf(&LAYERS);

    // One DXF for each station, at 1:1: x is the half-breadth (port +), y is the height.
    let mut files = vec![format!("{name}.dxf"), format!("{name}-offsets.csv")];
    let mut station_files: Vec<(String, String)> = Vec::new();
    for (i, s) in sections.iter().enumerate() {
        if s.is_empty() {
            continue;
        }
        let mut f = Dxf::new(&LAYERS);
        for c in s {
            f.poly("STATIONS", &c.iter().map(|q| [q[1], q[2]]).collect::<Vec<_>>());
        }
        f.line("GRID", [0.0, z0], [0.0, z1]);
        f.line("GRID", [-half_b - th, 0.0], [half_b + th, 0.0]);
        for &z in wls {
            f.line("GRID", [-half_b - th, z], [half_b + th, z]);
        }
        for &y in bts {
            for sgn in [-1.0, 1.0] {
                f.line("GRID", [sgn * y, z0], [sgn * y, z1]);
            }
        }
        if let Some(z) = dwl {
            f.line("DWL", [-half_b - th, z], [half_b + th, z]);
        }
        f.text("TEXT", [-half_b, z1 + th], th, &format!("Station {i}, x = {} mm from AP, scale 1:1, mm", num(xs[i])));
        let path = format!("{name}-stations/st{i:02}.dxf");
        files.push(path.clone());
        station_files.push((path, f.finish()));
    }
    if write_files {
        crate::control::progress(0.95, "files");
        write(&format!("{name}.dxf"), plan.as_bytes())?;
        write(&format!("{name}-offsets.csv"), csv.as_bytes())?;
        for (path, text) in &station_files {
            write(path, text.as_bytes())?;
        }
    }
    let m = 1e-3;
    let scale = |rows: &Vec<Vec<Option<f64>>>| -> Value {
        json!(rows.iter().map(|r| r.iter().map(|v| v.map(|x| x * m)).collect::<Vec<_>>()).collect::<Vec<_>>())
    };
    Ok(json!({
        "files": files, "written": write_files,
        "chord_mm": parts_chord, "chord_asked_mm": chord, "triangles": data.triangles, "plan_entities": plan_entities,
        "offsets": {
            "stations": xs.iter().map(|x| x * m).collect::<Vec<_>>(),
            "waterlines": levels.iter().map(|z| z * m).collect::<Vec<_>>(),
            "buttocks": bts.iter().map(|y| y * m).collect::<Vec<_>>(),
            "dwl": dwl.map(|z| z * m),
            "half_breadths": scale(half_breadths), "heights": scale(heights),
            "keel": keel.iter().map(|v| v.map(|x| x * m)).collect::<Vec<_>>(),
            "sheer": sheer.iter().map(|v| v.map(|x| x * m)).collect::<Vec<_>>(),
        },
        "curves": {"stations": sections.iter().filter(|s| !s.is_empty()).count(), "waterlines": wl_curves.iter().filter(|c| !c.is_empty()).count(),
                   "buttocks": bt_curves.iter().filter(|c| !c.is_empty()).count(),
                   "deck_edge_points": data.deck.len(), "diagonals": data.diagonals.len()},
        "diagonals": data.diagonals.iter().map(|d| json!({"height": d.z * m, "angle_deg": d.angle, "reach": d.reach() * m})).collect::<Vec<_>>(),
    }))
}

/// The result as text for the note.
pub fn lines_text(title: &str, out: &Value) -> String {
    let c = &out["curves"];
    let mut t = format!("{title}\n{} stations, {} waterlines, {} buttocks; chord {:.3} mm", c["stations"], c["waterlines"], c["buttocks"],
                        host::num(&out["chord_mm"]));
    if host::num(&out["chord_mm"]) > host::num(&out["chord_asked_mm"]) * 1.001 {
        t.push_str(&format!(" (asked {} mm)", out["chord_asked_mm"]));
    }
    let files = out["files"].as_array().cloned().unwrap_or_default();
    let st = files.iter().filter(|f| f.as_str().is_some_and(|s| s.contains("-stations/"))).count();
    t.push_str(if out["written"] == true { "\nFiles in the plugin's export folder:\n" } else { "\nFiles (not written):\n" });
    for f in files.iter().filter(|f| !f.as_str().is_some_and(|s| s.contains("-stations/"))) {
        t.push_str(&format!("  {}\n", f.as_str().unwrap_or("")));
    }
    if st > 0 {
        t.push_str(&format!("  {st} station files at 1:1 in the -stations folder\n"));
    }
    t.trim_end().to_string()
}
