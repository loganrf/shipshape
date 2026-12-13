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
