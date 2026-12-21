//! The Shipshape plugin for SolidCraft (spec phase 3).
//!
//! The solvers are ports of the Python prototype in `src/shipshape`. They call the same
//! SolidCraft commands. Lengths in the model are mm; results are SI (m, m², m³, m⁴, t, t/cm,
//! t·m/cm), with the same keys as the Python results.
//!
//! Entries:
//! - `hydro-table`: the upright hydrostatic table (HS-01 to HS-03, HS-07).
//! - `stab-gz`: the equilibrium, the GZ curve with free trim, downflooding angles and the IS Code
//!   2.2 criteria, and the 2.3 weather criterion with `is2008-general`, for one loading (HS-05,
//!   ST-01, ST-03, ST-04).
//! - `kn-table`: KN cross curves (ST-02).
//! - `loading-item` (kind weight, tank, condition, windage or compartment; before v0.9.0 five
//!   entries), `loading-data`, `weather-inputs`: the loading data kept in the design (WT-01 to
//!   WT-06); `loading-report`: the weight and centre of each condition.
//! - `export-cfd`: the hull as STL with a sidecar JSON and an OpenFOAM case stub (EX-07 to EX-09).
//! - `hull-setup`: the principal dimensions as parameters, the station, waterline and buttock
//!   planes and the construction boxes (HF-01 to HF-07, HF-11, HF-12); `hull-loft`: the hull through
//!   the section sketches (HF-09, HF-10).
//! - `lines-drawing`, `arrangement-drawing`, `tank-table`: the drawing sheets of phase 4 (EX-01, EX-04,
//!   EX-05, WT-05).
//! - `propulsion`: propeller (B-series), delivered and brake power, fuel use and range (RP-05 to RP-08).
//! - `resistance`: calm-water resistance and effective power at a range of speeds, Holtrop-Mennen
//!   (1982) with the inputs measured on the B-rep, at a draft or a loading condition (RP-01 to RP-04).
//! - `assembly` (actions role and weights; before v0.9.0 `assembly-role` and `assembly-weights`):
//!   the roles of the components of an assembly, and the
//!   lightship weight groups and the hull from them, with an envelope made from plates (phase 6,
//!   AS-01 to AS-06, AS-11). An empty hull selection in any entry takes the envelope and
//!   appendage bodies of the assembly.
//! - `baseline` (actions save, import, export, remove, list and compare; the compare was the entry
//!   `baseline-compare` before v0.9.0): keep the inputs and results of a design as a baseline, and
//!   compare an assembly with it (phase 6, AS-08, AS-09).
//! - `export-lines`: the lines plan and station sections as DXF, and the table of offsets (EX-01 to EX-04).
//! - `bonjean`: Bonjean curves (section areas below each draft at each station) and their sheet (HS-04).
//! - `export-tables`: the tables of the last run of each analysis entry as CSV and JSON (EX-10).
//! - `loading-item` (kind compartment): the compartments and the damage cases in the loading data (DS-01, DS-02);
//!   `damage-stability`: the damaged equilibrium, GZ curve and the damage criteria of one damage
//!   case at a loading condition (DS-03 to DS-05), or (analysis `floodable`) the margin line and
//!   the floodable length curve (DS-06). SolidCraft allows 32 entries, so the damage cases and the
//!   floodable length have no entries of their own.

pub use marinekit_host::{craft, exports};
// The shared host layer (marinekit layer 2): these modules keep their `crate::` paths.
pub use marinekit_host::{assembly, draw, fonts, frame, host, invalid, mesh, pdf, units};
// Moved to marinekit in Shipshape 0.8.0 (step 1). `extents`, `tables`, `dialog` and `note` stay
// as Shipshape modules that keep the Shipshape names and texts.
pub use marinekit_host::{cfd, files};
// Moved to marinekit in step 2 (the floating core). `hydro`, `criteria`, `damage` and `loading`
// stay as Shipshape modules for the hydrostatic table notes, the IS Code and 46 CFR sets and the
// note texts.
pub use marinekit_host::stab;

pub mod bonjean;
pub mod booklet;
pub mod compare;
pub mod criteria;
pub mod damage;
pub mod dialog;
pub mod extents;
pub mod export;
pub mod hull;
pub mod hydro;
pub mod iso;
pub mod lines;
pub mod note;
pub mod loading;
pub mod plots;
pub mod propulsion;
pub mod resistance;
pub mod lightship;
pub mod planing;
pub mod sheets;
pub mod tables;
pub mod weather;

use craft::host::limits;
use craft::plugin::types::PluginError;
use craft::plugin::control;
use exports::craft::plugin::entry::Guest;
use serde_json::{Value, json};

use frame::{Frame, V3};

struct Plugin;

impl Guest for Plugin {
    fn execute(entry: String, params: String) -> Result<String, PluginError> {
        host::reset_calls();
        let start = limits::get();
        let mut p: Value = serde_json::from_str(&params).map_err(|e| invalid("params", e))?;
        dialog::normalize(&entry, &mut p)?;
        let p = p;
        let mut result = match entry.as_str() {
            "hydro-table" => hydro_table(&p)?,
            "stab-gz" => stab_gz(&p)?,
            "kn-table" => kn_table(&p)?,
            "resistance" => resistance_entry(&p)?,
            "propulsion" => propulsion_entry(&p)?,
            "planing" => planing_entry(&p)?,
            "cfd" => match p["step"].as_str().unwrap_or("case") {
                "case" => cfd_case_entry(&p)?,
                "import" => cfd_import_entry(&p)?,
                _ => return Err(invalid("step", "use case or import")),
            },
            // v0.9.0: one entry for the items of the loading data (before: weight-item, tank,
            // condition, windage-item and compartment; docs/entries-0.9.md).
            "loading-item" => match p["kind"].as_str().unwrap_or("weight") {
                "weight" => weight_item(&p)?,
                "tank" => tank(&p)?,
                "condition" => condition(&p)?,
                "windage" => windage_item(&p)?,
                "compartment" => compartment(&p)?,
                _ => return Err(invalid("kind", "use weight, tank, condition, windage or compartment")),
            },
            "damage-stability" => match p["analysis"].as_str().unwrap_or("damage") {
                "damage" => damage_stability(&p)?,
                "floodable" => floodable_length(&p)?,
                _ => return Err(invalid("analysis", "use damage or floodable")),
            },
            "iso-12217" => iso_12217(&p)?,
            "loading-data" => loading_data(&p)?,
            "weather-inputs" => weather_inputs(&p)?,
            "drawing-units" => drawing_units(&p)?,
            "loading-report" => loading_report(&p)?,
            "export-cfd" => export_cfd(&p)?,
            "export-lines" => export_lines(&p)?,
            "export-tables" => export_tables(&p)?,
            "bonjean" => bonjean_entry(&p)?,
            "lines-drawing" => lines_drawing(&p)?,
            "arrangement-drawing" => arrangement_drawing(&p)?,
            "tank-table" => tank_table(&p)?,
            "lightship-estimate" => lightship_estimate(&p)?,
            // v0.9.0: before, assembly-role and assembly-weights.
            "assembly" => match p["action"].as_str().unwrap_or("weights") {
                "weights" => assembly_weights(&p)?,
                "role" => assembly_role(&p)?,
                _ => return Err(invalid("action", "use weights or role")),
            },
            // v0.9.0: the action compare was the entry baseline-compare.
            "baseline" => match p["action"].as_str() {
                Some("compare") => baseline_compare(&p)?,
                _ => baseline(&p)?,
            },
            "hull-setup" => hull::setup(&p, |f| control::progress(f as f32, "hull setup"))?,
            "hull-loft" => hull::loft(&p, |f| control::progress(f as f32, "hull loft"))?,
            _ => return Err(invalid("entry", format!("no entry `{entry}`"))),
        };
        // The tables keep the names of the former entries (`export-tables` and its files stay
        // the same): the CFD results are those of `cfd-import` (v0.5.0), the assembly weights
        // and the compare those of `assembly-weights` and `baseline-compare` (v0.9.0).
        let key = match (entry.as_str(), p["step"].as_str(), p["action"].as_str()) {
            ("cfd", Some("import"), _) => "cfd-import",
            ("cfd", _, _) => "cfd-case",
            ("assembly", _, Some("role")) => "assembly-role",
            ("assembly", _, _) => "assembly-weights",
            ("baseline", _, Some("compare")) => "baseline-compare",
            (e, _, _) => e,
        };
        tables::keep(key, &p, &result)?;
        dialog::remember(&entry, &p, &result)?;
        let end = limits::get();
        result["budget"] = json!({
            "host_calls": host::calls(),
            "guest_ms_used": start.deadline_ms.saturating_sub(end.deadline_ms),
            "fuel_used": start.fuel_left.saturating_sub(end.fuel_left),
        });
        Ok(result.to_string())
    }
}

/// `hydro-table`: the upright hydrostatic table, and a note with it on the design.
fn hydro_table(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let z = hydro::z_range(&hull.frame, &whole);
    let zb = (hull.ext.lo[2], hull.ext.hi[2]);
    let drafts = drafts(p, zb)?;
    let sums = hydro::upright(&hull, &drafts, |f| control::progress(f as f32, "hydrostatics"))?;
    let mut rows: Vec<Value> = sums.iter().map(|s| hydro::row(s, hull.density, hull.lpp)).collect();
    if p["draft_basis"].as_str() == Some("percent") {
        // The percent of the hull height at each draft, for the reply.
        for r in rows.iter_mut() {
            let t = r["draft"].as_f64().unwrap_or(0.0) * 1e3;
            r["draft_pct"] = json!((hull.ext.pct(2, t) * 1e6).round() / 1e6);
        }
    }
    let notes = hydro::table_notes(&rows, z);
    if p["note"].as_bool().unwrap_or(true) {
        let mut text = note::hydro_text(&rows, hull.density);
        if p["draft_basis"].as_str() == Some("percent") {
            let pcts: Vec<String> = rows.iter().map(|r| format!("{}", r["draft_pct"].as_f64().unwrap_or(0.0))).collect();
            text.push_str(&format!("\nDrafts in % of the analysis height ({:.3} m to {:.3} m above the baseline): {}",
                                   zb.0 * 1e-3, zb.1 * 1e-3, pcts.join(", ")));
        }
        for n in &notes {
            text.push_str(&format!("\nNote: {n}"));
        }
        show_note(note::HYDRO, &text, &whole)?;
    }
    let mut out = json!({"rows": rows, "frame": hull.frame.to_json(), "density": hull.density, "notes": notes});
    out["drawing"] = json!(plots::hydro(p, &out, &hull, &whole)?);
    Ok(out)
}

/// The analysis extents of `drawing-units` (`extents`: keep, model or given): saves where AP,
/// the centreplane and the baseline are (the model's extents, or a given point), and the length
/// and height of the analysis box, in the design. Each entry with `origin_from: design` (the
/// default) then uses them. Draws the box as construction lines (src/extents.rs).
fn analysis_extents(p: &Value) -> Result<Value, PluginError> {
    let mode = match p["extents"].as_str().unwrap_or("keep") {
        "keep" => return Ok(Value::Null),
        "model" => "model",
        "given" => "given",
        other => return Err(invalid("extents", format!("use keep, model or given, not `{other}`"))),
    };
    let length = p["length_mm"].as_f64().unwrap_or(0.0);
    let height = p["height_mm"].as_f64().unwrap_or(0.0);
    if length < 0.0 || height < 0.0 {
        return Err(invalid(if length < 0.0 { "length_mm" } else { "height_mm" }, "give 0 (from the hull) or a positive length"));
    }
    let mut q = p.clone();
    q["origin_from"] = json!(mode);
    // A given origin needs no hull when there is no box to show (a design with no hull yet).
    let show = p["show_box"].as_bool().unwrap_or(true);
    if mode == "given" && !show && hull_bodies(p).is_err() {
        let origin = [p["origin_x_mm"].as_f64().unwrap_or(0.0), p["origin_y_mm"].as_f64().unwrap_or(0.0),
                      p["origin_z_mm"].as_f64().unwrap_or(0.0)];
        let mut doc = loading::load()?;
        doc["extents"] = json!({"mode": mode, "length_mm": length, "height_mm": height, "origin": origin});
        loading::save(&doc)?;
        extents::remove_box()?;
        return Ok(json!({"mode": mode, "origin": origin, "box": null, "sketches": []}));
    }
    let (hull, whole) = hull_input(&q)?;
    let fr = hull.frame;
    let b = extents::box_of(&fr, &whole, length, height);
    if !(b.size(0) > 0.0 && b.size(2) > 0.0) {
        return Err(invalid("origin_x_mm", format!(
            "the box from AP to FP and from the baseline to the top is empty ({:.1} mm by {:.1} mm): \
             put AP aft of the bow and the baseline below the top", b.size(0), b.size(2))));
    }
    let mut doc = loading::load()?;
    doc["extents"] = json!({"mode": mode, "length_mm": length, "height_mm": height});
    if mode == "given" {
        doc["extents"]["origin"] = json!(fr.origin);
    }
    loading::save(&doc)?;
    let sketches = if show {
        extents::draw_box(&fr, &b)?
    } else {
        extents::remove_box()?;
        Vec::new()
    };
    let m = |v: f64| format!("{:.3}", v * 1e-3);
    let text = format!(
        "Shipshape: analysis extents ({})\nAP at model ({}, {}, {}) m\nLength AP to FP {} m, height above the baseline {} m, half-breadth {} m\n\
         Analyses with Origin \"From Analysis extents\" use these. Percent inputs are percents of this box.",
        if mode == "given" { "given" } else { "the model's extents" },
        m(fr.origin[0]), m(fr.origin[1]), m(fr.origin[2]), m(b.size(0)), m(b.size(2)), m(b.size(1)));
    show_note("Shipshape: analysis extents", &text, &whole)?;
    Ok(json!({"mode": mode, "frame": fr.to_json(), "box": b.to_json(), "length": b.size(0) * 1e-3,
              "height": b.size(2) * 1e-3, "half_breadth": b.size(1) * 1e-3, "sketches": sketches}))
}

/// `stab-gz`: the equilibrium, the GZ curve, the downflooding angles and the criteria for one
/// loading, as `stability.condition_stability` (without the weather criterion).
fn stab_gz(p: &Value) -> Result<Value, PluginError> {
    stab_run(p, None)
}

/// `stab-gz` with the loading data `given` in place of the design's (for the compare).
fn stab_run(p: &Value, given: Option<&Value>) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let x_ref = p["x_ref_mm"].as_f64();
    // A loading condition from the design's loading data, else the numbers of the form.
    let cond_name = p["condition"].as_str().map(str::trim).filter(|s| !s.is_empty());
    let user = criteria::user_set(p, export_text)?;
    let criteria = if user.is_some() { "user" } else { p["criteria"].as_str().unwrap_or("is2008-2.2") };
    if !matches!(criteria, "is2008-2.2" | "is2008-general" | "none" | "user") {
        return Err(PluginError::Unsupported(format!("the criteria set `{criteria}`: use is2008-2.2, is2008-general, none or file")));
    }
    let general = criteria == "is2008-general";
    let doc = match given {
        Some(d) => Some(d.clone()),
        None if general || cond_name.is_some() || p["downflooding_from_data"].as_bool().unwrap_or(true) => Some(loading::load()?),
        None => None,
    };
    let cond = match cond_name {
        Some(n) => Some(loading::evaluate(doc.as_ref().unwrap(), &hull, n)?),
        None => None,
    };
    let (disp, kg, fsm, tcg, lcg_given) = match &cond {
        Some(c) => (host::num(&c["displacement"]), host::num(&c["kg"]), host::num(&c["fsm"]), host::num(&c["tcg"]),
                    Some(host::num(&c["lcg"]))),
        None => (
            p["displacement_t"].as_f64().filter(|d| *d > 0.0)
                .ok_or_else(|| invalid("displacement_t", "give the displacement in t, or a loading condition"))?,
            p["kg_m"].as_f64().ok_or_else(|| invalid("kg_m", "give KG in m, or a loading condition"))?,
            p["fsm_tm"].as_f64().unwrap_or(0.0),
            p["tcg_m"].as_f64().unwrap_or(0.0),
            p["lcg_m"].as_f64(),
        ),
    };
    let kg_fluid = kg + fsm / disp;
    let heels = heels(p)?;
    let needs = match &user {
        Some(set) => criteria::json_needs_heel(set),
        None if general => criteria::NEEDS_HEEL_WEATHER,
        None => criteria::NEEDS_HEEL,
    };
    if criteria != "none" && *heels.last().unwrap() < needs {
        return Err(invalid("heel_max_deg", format!("the criteria need the GZ curve to {needs}°")));
    }
    let mut points = flooding_points(p)?;
    if let Some(d) = &doc {
        for (k, v) in loading::downflooding(d) {
            if !points.iter().any(|(n, _)| *n == k) {
                points.push((k, v));
            }
        }
    }
    let lcg = match lcg_given {
        Some(v) => v,
        None => stab::upright_lcb(&hull, disp, x_ref)?,
    };
    let g = [lcg, tcg, kg_fluid];
    let flood_names: Vec<String> = points.iter().map(|(k, _)| k.clone()).collect();
    // The weather criterion also needs the deck edge points, on both sides. With TCG = 0 a heel
    // to port is the mirror of a heel to starboard, so mirrored points ("name~") give both.
    let wcfg = doc.as_ref().map(|d| d["weather"].clone()).unwrap_or(Value::Null);
    let symmetric = tcg.abs() < 1e-9;
    let mut deck = Vec::new();
    if general && wcfg["deck_edge"].as_bool().unwrap_or(true) {
        control::progress(0.0, "deck edge");
        deck = weather::deck_edge(&hull)?;
    }
    let mut all_points = points.clone();
    all_points.extend(deck.iter().cloned());
    if general && symmetric {
        let mirrored: Vec<(String, V3)> = all_points.iter().map(|(k, v)| (format!("{k}~"), [v[0], -v[1], v[2]])).collect();
        all_points.extend(mirrored);
    }
    control::progress(0.05, "equilibrium");
    let fl = stab::equilibrium(&hull, disp, g, x_ref, true)?;
    let free_trim = p["free_trim"].as_bool().unwrap_or(true);
    let curve = stab::gz_curve(&hull, disp, g, &heels, &all_points, x_ref, free_trim,
                               |f| control::progress((0.1 + if general { 0.5 } else { 0.9 } * f) as f32, "GZ curve"))?;
    let first_of = |c: &stab::GzCurve, names: &[String]| c.flooding.iter()
        .filter(|(k, _)| names.contains(k)).filter_map(|(_, a)| *a).reduce(f64::min);
    let flood_angle = first_of(&curve, &flood_names);
    let gz: Vec<f64> = curve.points.iter().map(|q| q.gz).collect();
    let gm0 = fl["gmt"].as_f64().unwrap_or(f64::NAN);
    let weather_results = if general {
        // As stability._weather_both_sides.
        let fr = hull.frame;
        let whole_b = host::measure(&hull.bodies)?;
        let ext = |k: usize| whole_b.iter().map(|b| fr.extent(b.lo, b.hi, k))
            .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
        let ((_, x1), (y0, y1)) = (ext(0), ext(1));
        let l = hull.lpp.unwrap_or(x1) * 1e-3;
        let (ap, fp) = (host::num(&fl["draft_ap"]), host::num(&fl["draft_fp"]));
        let d = (ap + fp) / 2.0;
        let wl = move |x: f64| ap + (fp - ap) * x / l;
        let mut parts: Vec<(f64, f64)> = Vec::new();
        for w in wcfg["windage"].as_array().into_iter().flatten() {
            parts.push((host::num(&w["area"]), host::num(&w["z"])));
        }
        let mut under_z = d / 2.0;
        if wcfg["windage_from_assembly"].as_bool().unwrap_or(false) {
            // AS-10: the side silhouette of the hull and of the assembly's bodies.
            control::progress(0.6, "windage");
            let asm = assembly::read(&hull.frame, &Default::default())?;
            let mut bodies = hull.bodies.clone();
            for b in asm.windage_bodies() {
                if !bodies.contains(&b) {
                    bodies.push(b);
                }
            }
            let (au, zu, _, zd) = weather::silhouette(&bodies, &hull.frame, &wl)?;
            parts.push((au, zu));
            under_z = zd;
        } else if wcfg["hull_windage"].as_bool().unwrap_or(true) {
            control::progress(0.6, "windage");
            let (au, zu, _, zd) = weather::windage(&hull, &wl)?;
            parts.push((au, zu));
            under_z = zd;
        }
        let area: f64 = parts.iter().map(|p| p.0).sum();
        let za = if area > 0.0 { parts.iter().map(|p| p.0 * p.1).sum::<f64>() / area } else { f64::NAN };
        if !(area > 0.0) {
            return Err(invalid("criteria", "the weather criterion needs a windage area: give windage items or use the hull's"));
        }
        let rows = hydro::upright(&hull, &[d * 1e3], |_| {})?;
        let row = hydro::row(&rows[0], hull.density, hull.lpp);
        let (heels_all, gz_all, port_curve) = if symmetric {
            let mut hs: Vec<f64> = heels.iter().map(|h| -h).chain(heels.iter().copied()).collect();
            hs.sort_by(f64::total_cmp);
            hs.dedup();
            let gzs = hs.iter().map(|&h| {
                let q = curve.points.iter().find(|q| q.heel == h.abs()).unwrap();
                if h >= 0.0 { q.gz } else { -q.gz }
            }).collect::<Vec<_>>();
            (hs, gzs, None)
        } else {
            control::progress(0.7, "GZ curve to port");
            let port_heels: Vec<f64> = heels.iter().map(|h| -h).collect();
            let pc = stab::gz_curve(&hull, disp, g, &port_heels, &all_points, x_ref, free_trim,
                                    |f| control::progress((0.7 + 0.3 * f) as f32, "GZ curve to port"))?;
            let mut merged: Vec<(f64, f64)> = pc.points.iter().map(|q| (q.heel, q.gz)).collect();
            for q in &curve.points {
                merged.retain(|m| m.0 != q.heel);
                merged.push((q.heel, q.gz));
            }
            merged.sort_by(|a, b| a.0.total_cmp(&b.0));
            (merged.iter().map(|m| m.0).collect(), merged.iter().map(|m| m.1).collect(), Some(pc))
        };
        let sp = criteria::Spline::new(&heels_all, &gz_all).map_err(|e| invalid("heel_max_deg", e))?;
        let sides = weather::Sides { spline: &sp, lo: heels_all[0], hi: *heels_all.last().unwrap() };
        let deck_names = |pre: &str, tilde: bool| -> Vec<String> {
            deck.iter().filter(|(k, _)| k.starts_with(pre)).map(|(k, _)| if tilde { format!("{k}~") } else { k.clone() }).collect()
        };
        let mut out = Vec::new();
        for (sign, side) in [(1.0, "starboard"), (-1.0, "port")] {
            let (f_names, d_names, src): (Vec<String>, Vec<String>, &stab::GzCurve) = if side == "starboard" {
                (flood_names.clone(), deck_names("deck_s", false), &curve)
            } else if symmetric {
                (flood_names.iter().map(|k| format!("{k}~")).collect(), deck_names("deck_p", true), &curve)
            } else {
                (flood_names.clone(), deck_names("deck_p", false), port_curve.as_ref().unwrap())
            };
            let phi_f = first_of(src, &f_names).map(f64::abs);
            let deck_angle = first_of(src, &d_names).map(f64::abs);
            let w = weather::Inputs {
                displacement: disp, windage_area: area, windage_z: za, underwater_z: under_z,
                breadth: (y1 - y0) * 1e-3, draft: d, lwl: host::num(&row["lwl"]), cb: host::num(&row["cb"]),
                kg: kg_fluid, gm: gm0,
                bilge_keel_area: wcfg["bilge_keel_area"].as_f64().unwrap_or(0.0),
                sharp_bilge: wcfg["sharp_bilge"].as_bool().unwrap_or(false),
                roll_period: wcfg["roll_period"].as_f64(),
                deck_edge_angle: deck_angle,
            };
            out.push(sides.side(sign, &w, phi_f).map_err(|e| invalid("criteria", e))?);
        }
        Some(out)
    } else {
        None
    };
    // A largest GZ of this value or less is not positive: 1e-4 of the breadth, at least 1 µm.
    let fr = hull.frame;
    let ext = |k: usize| whole.iter().map(|b| fr.extent(b.lo, b.hi, k))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let gz_tol = (1e-4 * (ext(1).1 - ext(1).0) * 1e-3).max(1e-6);
    let assessment = if criteria == "none" {
        Value::Null
    } else if let Some(set) = &user {
        criteria::assess_user(set, &heels, &gz, gm0, flood_angle, disp, kg_fluid, gz_tol).map_err(|e| invalid("criteria_file", e))?
    } else {
        criteria::assess(&heels, &gz, gm0, flood_angle, disp, kg_fluid, weather_results.as_deref(), gz_tol)
            .map_err(|e| invalid("heel_max_deg", e))?
    };
    let warnings = stab_warnings(&hull, &whole, kg, criteria, &assessment, *heels.last().unwrap(), gz_tol);
    let flooding: serde_json::Map<String, Value> = curve.flooding.iter().map(|(k, a)| (k.clone(), json!(a))).collect();
    let mut out = json!({
        "equilibrium": fl,
        "curve": {"displacement": disp, "lcg": lcg, "tcg": tcg, "kg": kg_fluid,
                  "points": curve.points.iter().map(|q| q.json.clone()).collect::<Vec<_>>(),
                  "evaluations": curve.evaluations, "flooding": flooding, "flooding_angle": flood_angle,
                  "x_ref": curve.x_ref * 1e-3},
        "assessment": assessment,
        "condition": cond,
        "frame": hull.frame.to_json(), "density": hull.density,
        "warnings": warnings,
    });
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::STAB, &note::stab_text(&out), &whole)?;
    }
    out["drawing"] = json!(plots::stab(p, &out, &hull.bodies.join(", "))?);
    Ok(out)
}

/// The warnings of a `stab-gz` result (docs/phase2.md, "Report warnings"): inputs that look like
/// defaults, a baseline that is not at the keel, a small craft for the IS Code, and checks
/// whose largest GZ is at the last heel or is not positive.
fn stab_warnings(hull: &hydro::Hull, whole: &[host::Body], kg: f64, criteria: &str, a: &Value, end: f64, gz_tol: f64) -> Vec<String> {
    // The most important first: the drawing shows the first three. The first sentence of each
    // is the short form on the drawing.
    let mut out = Vec::new();
    let checks = a["checks"].as_array().cloned().unwrap_or_default();
    if checks.iter().any(|c| c["flag"] == "undefined") {
        out.push(format!("GZ is not positive at any heel, so the angle of maximum GZ is not defined and its check fails. \
                          The largest GZ is {gz_tol:.1e} m or less."));
    }
    let edge: Vec<&str> = checks.iter().filter(|c| c["flag"] == "edge").filter_map(|c| c["id"].as_str()).collect();
    if !edge.is_empty() {
        out.push(format!("The largest GZ is at the last heel ({end:.1}°), so the values of {} are lower limits. \
                          Set a larger last heel (to 180°) to find the true maximum.", edge.join(" and ")));
    }
    if kg.abs() < 1e-12 {
        out.push("KG is 0 (G is on the baseline): check that this is the real KG and not a default value.".to_string());
    }
    let fr = hull.frame;
    let ext = |k: usize| whole.iter().map(|b| fr.extent(b.lo, b.hi, k))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let ((x0, x1), (z0, z1)) = (ext(0), ext(2));
    if z0.is_finite() && z0.abs() > (0.01 * (z1 - z0)).max(0.5) {
        // The model point of the lowest point of the hull, on the line through the origin.
        let keel = fr.to_model([0.0, 0.0, z0]);
        let k = (0..3).find(|&k| fr.up[k] != 0.0).unwrap_or(2);
        out.push(format!(
            "The baseline (z = 0) is {:.3} m {} the lowest point of the hull: set Origin to The model's extents (or Given \
             here with origin {} {:.1} mm) to measure KG, VCB and the drafts from the keel. Until then, they are from the baseline.",
            z0.abs() * 1e-3, if z0 > 0.0 { "below" } else { "above" }, ["x", "y", "z"][k], keel[k]));
    }
    if matches!(criteria, "is2008-2.2" | "is2008-general") {
        let l = hull.lpp.unwrap_or(x1 - x0) * 1e-3;
        if l < 24.0 {
            out.push(format!("The IMO IS Code is for ships of 24 m in length and over, and this hull is {l:.2} m long: \
                              use the results as a reference only. The limits do not scale to a small craft."));
        }
    }
    out
}

/// `kn-table`: KN cross curves, as `stability.kn_table`. For each displacement, G is on the
/// baseline at the upright LCB, so KN = GZ for KG = 0.
fn kn_table(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let first = p["first_t"].as_f64().filter(|d| *d > 0.0).ok_or_else(|| invalid("first_t", "give the first displacement in t"))?;
    let last = p["last_t"].as_f64().unwrap_or(first);
    let n = p["count"].as_u64().unwrap_or(1).clamp(1, 50) as usize;
    let disps: Vec<f64> = (0..n).map(|i| if n == 1 { first } else { first + (last - first) * i as f64 / (n - 1) as f64 }).collect();
    let heels = heels(p)?;
    let x_ref = p["x_ref_mm"].as_f64();
    let (mut kn, mut lcgs) = (Vec::new(), Vec::new());
    for (i, &d) in disps.iter().enumerate() {
        let lcb = stab::upright_lcb(&hull, d, x_ref)?;
        let c = stab::gz_curve(&hull, d, [lcb, 0.0, 0.0], &heels, &[], x_ref, true,
                               |f| control::progress(((i as f64 + f) / n as f64) as f32, "KN"))?;
        kn.push(c.points.iter().map(|q| q.gz).collect::<Vec<_>>());
        lcgs.push(lcb);
    }
    let mut out = json!({"displacements": disps, "heels": heels, "kn": kn, "lcg": lcgs,
                     "frame": hull.frame.to_json(), "density": hull.density});
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::KN, &note::kn_text(&out), &whole)?;
    }
    out["drawing"] = json!(plots::kn(p, &out, &hull.bodies.join(", "))?);
    Ok(out)
}

/// `resistance`: the resistance and the effective power at speeds in equal steps (RP-01 to RP-04),
/// as `shipshape resistance`. With a loading condition, the hull is measured upright at the mean
/// draft of the condition's floating position, and TF and TA are its drafts at FP and AP.
fn resistance_entry(p: &Value) -> Result<Value, PluginError> {
    let r = resistance_run(p)?;
    let mut out = r.out;
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::RESISTANCE, &resistance::text(note::RESISTANCE, out["method"].as_str().unwrap_or_default(), &out["measured"], &r.rows, &out["condition"], units::load()?), &r.whole)?;
    }
    out["drawing"] = json!(plots::resistance(p, &out, &r.hull.bodies.join(", "))?);
    Ok(out)
}

/// `planing`: planing hull resistance, Savitsky (1964), as `shipshape planing`. The weight and
/// G come from a loading condition or the form; the chine beam and the deadrise are measured at
/// the section at the LCG unless the form gives them.
fn planing_entry(p: &Value) -> Result<Value, PluginError> {
    let pos = |k: &str| p[k].as_f64().filter(|v| *v > 0.0);
    let first = p["speed_first_kn"].as_f64().unwrap_or(10.0);
    let last = p["speed_last_kn"].as_f64().unwrap_or(40.0);
    let n = p["speed_count"].as_u64().unwrap_or(7).clamp(1, 100) as usize;
    if !(first > 0.0 && last >= first && last <= 100.0) {
        return Err(invalid("speed_last_kn", "give speeds from 0 to 100 kn, the last not below the first"));
    }
    let speeds: Vec<f64> = (0..n).map(|i| if n == 1 { first } else { first + (last - first) * i as f64 / (n - 1) as f64 }).collect();
    let simple = p["simple"].as_bool().unwrap_or(false);
    let has_hull = p["hull"].as_array().is_some_and(|a| !a.is_empty());
    let cond_name = p["condition"].as_str().map(str::trim).filter(|s| !s.is_empty());
    let (mut disp, mut lcg, mut vcg) = (pos("displacement_t"), p["lcg_m"].as_f64(), pos("vcg_m"));
    let mut whole = Vec::new();
    let mut measured = Value::Null;
    let mut rho = p["density"].as_f64().unwrap_or(1.025) * 1000.0;
    let mut condition = Value::Null;
    let mut hull_names = String::new();
    let (mut beam, mut beta, mut x_t) = (pos("beam_mm").map(|v| v * 1e-3), p["deadrise_deg"].as_f64().filter(|v| *v > 0.0), 0.0);
    if has_hull {
        let (hull, w) = hull_input(p)?;
        rho = hull.density * 1000.0;
        if let Some(name) = cond_name {
            control::progress(0.1, "loading condition");
            let c = loading::evaluate(&loading::load()?, &hull, name)?;
            disp = Some(host::num(&c["displacement"]));
            lcg = Some(host::num(&c["lcg"]));
            if vcg.is_none() {
                vcg = Some(host::num(&c["kg"]));
            }
            condition = json!(name);
        }
        let l = lcg.ok_or_else(|| invalid("lcg_m", "give the LCG, or a loading condition"))?;
        control::progress(0.4, "measure the hull");
        let m = planing::measure(&hull, l)?;
        beam = beam.or(m["beam"].as_f64());
        beta = beta.or(m["deadrise"].as_f64());
        x_t = host::num(&m["x_transom"]);
        measured = m;
        whole = w;
        hull_names = hull.bodies.join(", ");
    } else if cond_name.is_some() {
        return Err(invalid("hull", "pick the hull for a loading condition"));
    }
    let disp = disp.ok_or_else(|| invalid("displacement_t", "give the displacement, or a loading condition"))?;
    let lcg = lcg.ok_or_else(|| invalid("lcg_m", "give the LCG, or a loading condition"))?;
    let (Some(beam), Some(beta)) = (beam, beta) else {
        return Err(invalid("beam_mm", "give the chine beam and the deadrise, or pick the hull to measure them"));
    };
    let inp = planing::Planing { displacement: disp, beam, deadrise: beta, lcg: lcg - x_t, vcg: if simple { None } else { vcg },
                                 f: p["f_m"].as_f64().unwrap_or(0.0), epsilon: p["epsilon_deg"].as_f64().unwrap_or(0.0),
                                 rho, nu: 1.1883e-6, dcf: p["dcf"].as_f64().unwrap_or(0.0004),
                                 // The dynamic porpoising check: the given radius of gyration in
                                 // pitch, or 0.25 of the hull length.
                                 r_g: pos("r_g_m").or(measured["length"].as_f64().map(|l| 0.25 * l)) };
    if inp.lcg <= 0.0 || !(0.0..60.0).contains(&inp.deadrise) {
        return Err(invalid("lcg_m", "the LCG must be forward of the transom, and the deadrise from 0 to 60 degrees"));
    }
    let marks = resistance::speed_marks(p);
    let rows = planing::savitsky(&inp, &resistance::with_marks(&speeds, &marks));
    let marked = resistance::marked_points(&rows, &marks, &["rt", "pe", "rt_bf", "pe_bf"], &mut Vec::new());
    let mut out = json!({"method": "Savitsky (1964), planing hull", "condition": condition, "inputs": inp.to_json(),
                         "measured": measured, "marked": marked, "rows": rows});
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::PLANING, &planing::text(note::PLANING, &out, units::load()?), &whole)?;
    }
    out["drawing"] = json!(plots::planing(p, &out, if hull_names.is_empty() { "planing hull" } else { &hull_names })?);
    Ok(out)
}

/// What `resistance_run` gives: the reply of `resistance` and what `propulsion` needs.
struct ResistanceRun {
    hull: hydro::Hull,
    whole: Vec<host::Body>,
    used: resistance::Particulars,
    rows: Vec<Value>,
    /// The condition's tank lines (name, mass in t), when there is a condition.
    lines: Vec<Value>,
    out: Value,
}

fn resistance_run(p: &Value) -> Result<ResistanceRun, PluginError> {
    // An empty hull selection: the assembly's envelope is the hull, and its appendage bodies
    // give SAPP (unless the form gives appendages or SAPP).
    let mut asm_appendages = Vec::new();
    let (hull, whole) = if p["hull"].as_array().is_none_or(|a| a.is_empty()) {
        let plain = Frame::new([0.0; 3], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]).map_err(|e| invalid("up", e))?;
        let asm = assembly::read(&plain, &Default::default())?;
        let env = asm.with_role("envelope");
        if env.is_empty() {
            return Err(invalid("hull", "pick the hull body, or give a component the role envelope"));
        }
        asm_appendages = asm.with_role("appendage");
        let mut q = p.clone();
        q["hull"] = json!(env.iter().map(|b| json!({"type": "body", "name": b})).collect::<Vec<_>>());
        hull_input(&q)?
    } else {
        hull_input(p)?
    };
    let stern = p["stern"].as_str().unwrap_or("normal");
    let cstern = resistance::cstern(stern).ok_or_else(|| invalid("stern", "use pram, v, normal or u"))?;
    let first = p["speed_first_kn"].as_f64().unwrap_or(2.0);
    let last = p["speed_last_kn"].as_f64().unwrap_or(12.0);
    let n = p["speed_count"].as_u64().unwrap_or(11).clamp(1, 100) as usize;
    if !(first >= 0.0 && last >= first && last <= 60.0) {
        return Err(invalid("speed_last_kn", "give speeds from 0 to 60 kn, the last not below the first"));
    }
    let speeds: Vec<f64> = (0..n).map(|i| if n == 1 { first } else { first + (last - first) * i as f64 / (n - 1) as f64 }).collect();
    let k2 = p["k2"].as_f64().unwrap_or(1.5);
    let sapp = p["sapp_m2"].as_f64().filter(|v| *v >= 0.0);
    let mut appendages: Vec<String> = p["appendages"].as_array().into_iter().flatten()
        .filter_map(|b| b["name"].as_str().map(str::to_string)).collect();
    if appendages.is_empty() && sapp.is_none() {
        appendages = asm_appendages;
    }
    let cond_name = p["condition"].as_str().map(str::trim).filter(|s| !s.is_empty());
    control::progress(0.0, "floating position");
    let mut lines = Vec::new();
    let mut cond_g: Option<(f64, f64, f64)> = None;
    let (t, afloat) = match cond_name {
        Some(name) => {
            // Battery sizing (EL3) gives a copy of the loading data with the sized battery in `_loading`.
            let doc = if p["_loading"].is_object() { p["_loading"].clone() } else { loading::load()? };
            let c = loading::evaluate(&doc, &hull, name)?;
            lines = c["lines"].as_array().cloned().unwrap_or_default();
            cond_g = Some((host::num(&c["displacement"]), host::num(&c["lcg"]), host::num(&c["kg"])));
            let g = [host::num(&c["lcg"]), host::num(&c["tcg"]), host::num(&c["kg_fluid"])];
            let fl = stab::equilibrium(&hull, host::num(&c["displacement"]), g, None, false)?;
            let (ap, fp) = (host::num(&fl["draft_ap"]), host::num(&fl["draft_fp"]));
            let a = json!({"condition": name, "displacement": fl["displacement"], "draft_ap": ap, "draft_fp": fp,
                           "trim": fl["trim"], "heel": fl["heel"], "mean": (ap + fp) / 2.0});
            ((ap + fp) / 2.0 * 1000.0, a)
        }
        None => (p["draft_mm"].as_f64().filter(|d| *d > 0.0)
                     .ok_or_else(|| invalid("draft_mm", "give the draft, or a loading condition"))?, Value::Null),
    };
    control::progress(0.3, "measure the hull");
    let mut m = resistance::measure(&hull, t, cstern, &appendages, k2, sapp)?;
    if !afloat.is_null() {
        m.particulars.tf = host::num(&afloat["draft_fp"]);
        m.particulars.ta = host::num(&afloat["draft_ap"]);
        let heel = host::num(&afloat["heel"]);
        if heel.abs() > 0.5 {
            m.notes.push(format!("the condition heels {heel:.2}°: the resistance is for the upright hull"));
        }
    }
    let mut used = m.particulars.clone();
    if p["ie_formula"].as_bool().unwrap_or(false) {
        used.ie = None;
    }
    if p["s_formula"].as_bool().unwrap_or(false) {
        used.s = None;
    }
    let marks = resistance::speed_marks(p);
    let mut speeds = resistance::with_marks(&speeds, &marks);
    if p["hull_speed"].as_bool().unwrap_or(false) {
        let (kept, note) = resistance::up_to_hull_speed(&speeds, used.l);
        speeds = kept;
        m.notes.extend(note);
    }
    let method = p["method"].as_str().unwrap_or("holtrop");
    let mut planing_in = Value::Null;
    let rows = if method == "savitsky" {
        // EL3 (as Python `_planing_inputs`): the condition's displacement, LCG and KG, or the hull at
        // the draft (LCG = LCB); the beam and deadrise measured at the LCG unless given.
        let q = &m.particulars;
        let (disp, lcg, kg) = match cond_g {
            Some((d, l, k)) => (d, l, Some(k)),
            None => (q.volume * q.hulls as f64 * q.rho / 1000.0, (m.x_ap + m.x_fp) / 2.0 + q.lcb / 100.0 * q.l, None),
        };
        let pm = planing::measure(&hull, lcg)?;
        for n in pm["notes"].as_array().into_iter().flatten().filter_map(|n| n.as_str()) {
            if !m.notes.iter().any(|x| x == n) {
                m.notes.push(n.to_string());
            }
        }
        let simple = p["simple"].as_bool().unwrap_or(false);
        let inp = planing::Planing {
            displacement: disp, beam: p["beam_mm"].as_f64().filter(|v| *v > 0.0).map(|v| v * 1e-3).unwrap_or(host::num(&pm["beam"])),
            deadrise: p["deadrise_deg"].as_f64().filter(|v| *v > 0.0).unwrap_or(host::num(&pm["deadrise"])),
            lcg: lcg - host::num(&pm["x_transom"]), vcg: if simple { None } else { p["vcg_m"].as_f64().filter(|v| *v > 0.0).or(kg) },
            f: p["f_m"].as_f64().unwrap_or(0.0), epsilon: p["epsilon_deg"].as_f64().unwrap_or(0.0),
            rho: q.rho, nu: 1.1883e-6, dcf: 0.0004, r_g: None,
        };
        planing_in = inp.to_json();
        let (rows, extra) = propulsion::planing_rows(&planing::savitsky(&inp, &speeds));
        m.notes.extend(extra);
        if rows.is_empty() {
            return Err(invalid("speed_last_kn", "Savitsky gives no result at any speed: give faster speeds"));
        }
        rows
    } else {
        resistance::resistance(&used, &speeds, method)?
    };
    let marked = resistance::marked_points(&rows, &marks, &["rt", "pe"], &mut m.notes);
    let measured = m.to_json();
    let out = json!({"method": if method == "savitsky" { "Savitsky (1964), planing hull".to_string() } else { resistance::method_name(method).unwrap_or_default().to_string() },
                     "planing": planing_in, "draft": t * 1e-3, "condition": afloat,
                     "measured": measured, "used": used.to_json(), "hull_speed_kn": resistance::hull_speed(used.l),
                     "marked": marked, "rows": rows, "frame": hull.frame.to_json()});
    Ok(ResistanceRun { hull, whole, used, rows, lines, out })
}

/// Speeds (kn) from a text such as "8, 9, 10".
fn speed_list(p: &Value, key: &str) -> Result<Vec<f64>, PluginError> {
    let text = p[key].as_str().unwrap_or("");
    let v: Result<Vec<f64>, _> = text.split([',', ' ', ';']).filter(|t| !t.trim().is_empty()).map(|t| t.trim().parse::<f64>()).collect();
    match v {
        Ok(v) if !v.is_empty() && v.iter().all(|x| *x > 0.0 && *x <= 60.0) => Ok(v),
        _ => Err(invalid(key, "give the speeds in kn, more than 0, such as 8, 9, 10")),
    }
}

/// `cfd-case`: an OpenFOAM resistance case of the hull at the draft or the condition (CF-01 to
/// CF-09, CF-11), in the plugin's export folder, as `shipshape cfd-case`.
fn cfd_case_entry(p: &Value) -> Result<Value, PluginError> {
    let speeds = speed_list(p, "speeds")?;
    let name = export::stem(p, "hull-openfoam")?;
    let chord = p["chord_mm"].as_f64().unwrap_or(1.0);
    if !(0.001..=1000.0).contains(&chord) {
        return Err(invalid("chord_mm", "give a chord tolerance from 0.001 mm to 1000 mm"));
    }
    let mut q = p.clone();
    q["method"] = json!("holtrop");
    q["speed_count"] = json!(1);
    let r = resistance_run(&q)?;
    control::progress(0.6, "mesh");
    let (model, used_chord) = export::hull_mesh(&r.hull, false, chord)?;
    let mut f = model.to_ship(&r.hull.frame, 1e-3);
    if f.signed_volume() < 0.0 {
        f.flip();
    }
    let lpp = f.bounds().1[0];
    let c = &r.out["condition"];
    let (ta, tf) = if c.is_null() { (r.used.t(), r.used.t()) } else { (host::num(&c["draft_ap"]), host::num(&c["draft_fp"])) };
    let wl = |x: f64| [x, 0.0, ta + (tf - ta) * x / lpp];
    let m = &r.out["measured"];
    let (xa, xf) = (cfd::to_case(wl(host::num(&m["x_ap"])), ta, tf, lpp)[0], cfd::to_case(wl(host::num(&m["x_fp"])), ta, tf, lpp)[0]);
    let case = mesh::Mesh { p: f.p.iter().map(|q| cfd::to_case(*q, ta, tf, lpp)).collect(), t: f.t.clone() };
    let u = &r.used;
    let setup = cfd::Setup {
        name: name.clone(), l: u.l, b: u.b, t: u.t(), s: u.s.unwrap_or(0.0), x_ap: xa, x_fp: xf, speeds, rho: u.rho, nu: u.nu,
        half: !p["full_width"].as_bool().unwrap_or(false), cells: p["cells_per_length"].as_f64().unwrap_or(16.0),
        hull_level: p["hull_level"].as_u64().unwrap_or(4) as u32, layers: p["layers"].as_u64().unwrap_or(3) as u32,
        iterations: p["iterations"].as_u64().unwrap_or(2000) as u32, processors: p["processors"].as_u64().unwrap_or(1) as u32,
        mesh_study: p["mesh_study"].as_bool().unwrap_or(false), design_speed: p["design_speed_kn"].as_f64().filter(|v| *v > 0.0),
        cofr: None,
    };
    setup.check().map_err(|(k, m)| invalid(k, m))?;
    let files = cfd::case_files(&setup, &case.stl("hull"));
    let write_files = p["write_files"].as_bool().unwrap_or(true);
    control::progress(0.8, "files");
    let mut names = Vec::new();
    for (path, data) in &files {
        let path = format!("{name}/{path}");
        if write_files {
            export::write(&path, data)?;
        }
        names.push(path);
    }
    let plan = cfd::plan(&setup);
    let out = json!({"case": name, "files": names, "written": write_files, "setup": setup.to_json(), "meshes": plan.meshes,
                         "runs": plan.runs, "chord_mm": used_chord, "condition": c, "triangles": case.t.len()});
    if p["note"].as_bool().unwrap_or(true) {
        let mut t = format!("{}\nCase folder {name} in the plugin's export folder{}.\n", note::CFD_CASE,
                            if write_files { "" } else { " (not written)" });
        t.push_str(&format!("LWL {:.3} m, T {:.3} m, trim {:.3} m, S {:.2} m². {}.\n", setup.l, setup.t, ta - tf, setup.s,
                            if setup.half { "Port half" } else { "Full width" }));
        for m in &plan.meshes {
            t.push_str(&format!("{}: h0 = LWL/{:.1}, {} background cells\n", m["dir"].as_str().unwrap_or(""),
                                host::num(&m["cells_per_length"]), m["domain"]["cells"]));
        }
        for r in &plan.runs {
            t.push_str(&format!("{}: {:.2} kn, Fn {:.3}\n", r["dir"].as_str().unwrap_or(""), host::num(&r["speed_kn"]), host::num(&r["Fn"])));
        }
        t.push_str("Run ./Allrun in the case folder with openfoam.org 13, then the entry cfd with step import.");
        show_note(note::CFD_CASE, &t, &r.whole)?;
    }
    Ok(out)
}

/// `cfd-import`: RT and CT of each run of a case from `cfd-case` (CF-10), the mesh study (CF-11),
/// and, with a hull, Holtrop at the same speeds; as `shipshape cfd-import`.
fn cfd_import_entry(p: &Value) -> Result<Value, PluginError> {
    let name = export::stem(p, "hull-openfoam")?;
    let read = |rel: &str| craft::plugin::files::read_file(export::GRANT, &format!("{name}/{rel}"));
    let bytes = read("shipshape-cfd.json")
        .map_err(|_| invalid("name", format!("no case {name}/shipshape-cfd.json in the export folder: run the cfd entry with step case first")))?;
    let desc: Value = serde_json::from_slice(&bytes).map_err(|e| invalid("name", e))?;
    if desc["format"] != cfd::FORMAT {
        return Err(invalid("name", "not a Shipshape OpenFOAM case"));
    }
    let setup = &desc["setup"];
    let mut res = Vec::new();
    let mut notes: Vec<String> = Vec::new();
    for r in desc["runs"].as_array().into_iter().flatten() {
        let dir = r["dir"].as_str().unwrap_or("");
        // forces.dat: cfd-case writes it empty, and the run's Allrun fills it. (A plugin cannot
        // look for a file: a read of a missing file stops the run.)
        let rows = cfd::read_forces(&String::from_utf8_lossy(&read(&format!("{dir}/forces.dat"))?));
        if rows.is_empty() {
            notes.push(format!("{dir}: no forces yet"));
            continue;
        }
        let x = cfd::result(setup, r, &rows);
        notes.extend(x["notes"].as_array().into_iter().flatten().filter_map(|n| n.as_str().map(str::to_string)));
        res.push(x);
    }
    let design = setup["design_speed"].as_f64().unwrap_or_else(|| {
        let mut s: Vec<f64> = setup["speeds"].as_array().into_iter().flatten().filter_map(Value::as_f64).collect();
        s.sort_by(|a, b| a.total_cmp(b));
        s.get(s.len().saturating_sub(1) / 2).copied().unwrap_or(0.0)
    });
    let study = cfd::mesh_study(&res, design);
    // Holtrop at the CFD speeds, when the form gives the hull.
    let mut holtrop = Value::Null;
    let mut whole = Vec::new();
    let mut hull_names = String::new();
    if p["hull"].as_array().is_some_and(|a| !a.is_empty()) {
        let mut speeds: Vec<f64> = res.iter().filter(|r| r["mesh"] == "mesh").filter_map(|r| r["speed_kn"].as_f64()).collect();
        speeds.sort_by(|a, b| a.total_cmp(b));
        if !speeds.is_empty() {
            let mut q = p.clone();
            q["method"] = json!("holtrop");
            q["speed_count"] = json!(1);
            let r = resistance_run(&q)?;
            holtrop = json!(resistance::resistance(&r.used, &speeds, "holtrop")?);
            whole = r.whole;
            hull_names = r.hull.bodies.join(", ");
        }
    }
    let mut out = json!({"case": name, "setup": setup, "runs": res, "mesh_study": study, "holtrop": holtrop, "notes": notes});
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::CFD_IMPORT, &cfd_text(&out), &whole)?;
    }
    out["drawing"] = json!(plots::cfd(p, &out, if hull_names.is_empty() { &name } else { &hull_names })?);
    Ok(out)
}

fn cfd_text(out: &Value) -> String {
    let mut t = format!("{} ({})\nV (kn)  Fn     RT (kN)  CT×1000  CF×1000  spread %  mesh\n", note::CFD_IMPORT, out["case"].as_str().unwrap_or(""));
    for r in out["runs"].as_array().into_iter().flatten() {
        t.push_str(&format!("{:6.2}  {:.3}  {:7.3}  {:7.3}  {:7.3}  {:8.1}  {}\n", host::num(&r["speed_kn"]), host::num(&r["Fn"]),
                            host::num(&r["RT"]), host::num(&r["CT"]) * 1e3, host::num(&r["CF_ittc"]) * 1e3, host::num(&r["spread"]),
                            r["mesh"].as_str().unwrap_or("")));
    }
    for h in out["holtrop"].as_array().into_iter().flatten() {
        t.push_str(&format!("Holtrop {:.2} kn: RT {:.3} kN\n", host::num(&h["speed"]), host::num(&h["rt"])));
    }
    let s = &out["mesh_study"];
    if !s.is_null() {
        t.push_str(&format!("Mesh study at {:.2} kn: R = {}, {}", host::num(&s["speed_kn"]),
                            s["R"].as_f64().map(|v| format!("{v:.3}")).unwrap_or("-".into()), s["kind"].as_str().unwrap_or("")));
        if let Some(e) = s["error_fine_pct"].as_f64() {
            t.push_str(&format!("; error of the fine mesh {e:.2} %"));
        }
        t.push('\n');
    }
    let notes: Vec<&str> = out["notes"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    if !notes.is_empty() {
        t.push_str(&format!("Notes: {}\n", notes.join("; ")));
    }
    t.push_str("Results are not from approved software. Check them before design use.");
    t
}


/// `propulsion`: the resistance (as `resistance`), then the propellers, the delivered and brake
/// power, and the fuel use and range (RP-05 to RP-08), as `shipshape propulsion`.
fn propulsion_entry(p: &Value) -> Result<Value, PluginError> {
    if p["target_range_nm"].as_f64().is_some_and(|v| v > 0.0) {
        return sized_entry(p);
    }
    let with_items = battery_from_items(p)?;
    let p = with_items.as_ref().unwrap_or(p);
    if p["drive"].as_str() == Some("thruster") {
        return thruster_entry(p);
    }
    let prop = propeller_of(p)?;
    let opt = |k: &str| p[k].as_f64().filter(|v| *v > 0.0);
    let r = resistance_run(p)?;
    control::progress(0.8, "propellers");
    propulsion_after(p, prop, r, opt)
}

/// EL4: with a battery, no battery energy, a specific energy and a condition, the energy is the
/// mass of the battery items (weight group battery) of the condition × the specific energy, as
/// `shipshape propulsion`. Returns the form with `battery_kwh` and `battery_note` set.
fn battery_from_items(p: &Value) -> Result<Option<Value>, PluginError> {
    let se = p["specific_energy"].as_f64().filter(|v| *v > 0.0);
    let cond = p["condition"].as_str().map(str::trim).filter(|s| !s.is_empty());
    let (Some(se), Some(cond)) = (se, cond) else { return Ok(None) };
    if p["power_source"].as_str() != Some("battery") || p["battery_kwh"].as_f64().is_some_and(|v| v > 0.0) {
        return Ok(None);
    }
    let doc = loading::load()?;
    let items = loading::battery_items(&doc, Some(cond));
    if items.is_empty() {
        return Ok(None);
    }
    let mut mass = 0.0;
    for i in &items {
        mass += i["mass"].as_f64().ok_or_else(|| invalid("battery_kwh", format!(
            "battery item {} has a body and no mass: give its mass, or give the battery energy", i["name"])))?;
    }
    let mut q = p.clone();
    q["battery_kwh"] = json!(mass * se);
    q["battery_note"] = json!(format!("battery energy from the battery items: {} t × {} Wh/kg = {} kWh",
                                      sig4(mass), sig4(se), sig4(mass * se)));
    Ok(Some(q))
}

/// A number with 4 significant digits at most and no trailing zeros (Python `{:.4g}` below 1e4).
fn sig4(x: f64) -> String {
    if x == 0.0 || !x.is_finite() {
        return format!("{x}");
    }
    let d = (3 - x.abs().log10().floor() as i32).max(0) as usize;
    let t = format!("{x:.d$}");
    if t.contains('.') { t.trim_end_matches('0').trim_end_matches('.').to_string() } else { t }
}

/// The propeller of the `propulsion` form.
fn propeller_of(p: &Value) -> Result<propulsion::Propeller, PluginError> {
    let d = p["diameter_mm"].as_f64().filter(|v| *v > 0.0).ok_or_else(|| invalid("diameter_mm", "give the propeller diameter"))? * 1e-3;
    let opt = |k: &str| p[k].as_f64().filter(|v| *v > 0.0);
    let prop = propulsion::Propeller {
        d, z: p["blades"].as_u64().unwrap_or(4) as u32, count: if p["screws"].as_str() == Some("twin") { 2 } else { 1 },
        hub: opt("hub_mm").map(|v| v * 1e-3), ear: opt("ear"), pd: opt("pitch_ratio"), rpm: opt("rpm"),
        keller_k: p["keller_k"].as_f64().filter(|v| *v >= 0.0), eta_s: p["eta_s"].as_f64().unwrap_or(0.99),
        eta_g: p["eta_g"].as_f64().unwrap_or(1.0), scale: p["scale"].as_bool().unwrap_or(true),
    };
    if !(prop.eta_s > 0.0 && prop.eta_s <= 1.0 && prop.eta_g > 0.0 && prop.eta_g <= 1.0) {
        return Err(invalid("eta_g", "efficiencies are above 0 and not above 1"));
    }
    Ok(prop)
}

/// The fixed w and t of the form (wake_w, wake_t), 0 and 0 with Savitsky, or None (Holtrop).
fn wake_of(p: &Value) -> Option<(f64, f64)> {
    let savitsky = p["method"].as_str() == Some("savitsky");
    match (p["wake_w"].as_f64(), p["wake_t"].as_f64()) {
        (None, None) if !savitsky => None,
        (w, t) => Some((w.unwrap_or(0.0), t.unwrap_or(0.0))),
    }
}

fn propulsion_after(p: &Value, prop: propulsion::Propeller, r: ResistanceRun, opt: impl Fn(&str) -> Option<f64>) -> Result<Value, PluginError> {
    let tanks: Vec<String> = p["fuel_tanks"].as_str().unwrap_or("").split(',').map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty()).collect();
    let mut fuel_mass: f64 = r.lines.iter().filter(|l| l["group"].as_str() == Some("tank")).filter(|l| {
        let n = l["name"].as_str().unwrap_or("");
        if tanks.is_empty() { loading::is_fuel_tank(n) } else { tanks.iter().any(|t| t == n) }
    }).map(|l| host::num(&l["mass"])).sum();
    if let Some(m) = p["fuel_t"].as_f64().filter(|v| *v > 0.0) {
        fuel_mass = m;
    }
    let battery = propulsion::battery_inputs(p)?;
    if battery.is_some() {
        fuel_mass = 0.0;
    }
    let fuel = (fuel_mass > 0.0).then(|| propulsion::Fuel {
        mass: fuel_mass, sfc: p["sfc"].as_f64().unwrap_or(210.0), reserve: p["reserve_pct"].as_f64().unwrap_or(10.0),
        aux_kw: p["aux_kw"].as_f64().unwrap_or(0.0), margin: p["margin_pct"].as_f64().unwrap_or(15.0),
    });
    let max_power = match &p["max_power_kw"] {
        Value::Null => None,
        v => Some(v.as_f64().ok_or_else(|| invalid("max_power_kw", "give a number of kW"))?),
    };
    let wake = wake_of(p);
    let mut res = propulsion::propulsion(&r.used, &r.rows, &prop, opt("design_speed_kn"), fuel.as_ref(), max_power, wake)?;
    let thrust = res["points"].as_array().map(|a| a.iter().map(|q| host::num(&q["thrust"])).fold(0.0, f64::max)).unwrap_or(0.0)
        * 1e3 * prop.count as f64;
    let (check, extra) = drive_checks(p, &r, thrust, prop.hub_height(), prop.d)?;
    if let Some(a) = res["notes"].as_array_mut() {
        a.extend(extra.into_iter().map(Value::from));
    }
    let energy = match &battery {
        Some((b, d)) => Some(propulsion::add_battery(&mut res, b, d, prop.eta_g)?),
        None => None,
    };
    let mut out = json!({"power_source": if battery.is_some() { "battery" } else { "fuel" }, "method": format!("{}; Wageningen B-series (Oosterveld and van Oossanen 1975); Keller",
                         if wake.is_some() { "given w, t, etaR 1" } else { "Holtrop and Mennen (1982) w, t, etaR" }),
        "planing": r.out["planing"],
        "resistance_method": p["method"].as_str().unwrap_or("holtrop"),
        "draft": r.out["draft"], "condition": r.out["condition"], "used": r.out["used"], "hull_speed_kn": r.out["hull_speed_kn"],
        "marked": resistance::marked_points(res["points"].as_array().map(|a| a.as_slice()).unwrap_or(&[]), &resistance::speed_marks(p),
                                            &["pe", "pd_kw", "pb_kw", "rpm", "fuel_kg_h", "range_nm"], &mut Vec::new()),
        "fuel": fuel.as_ref().map(|f| f.to_json()), "propeller": prop.to_json(), "drive_check": check, "result": res,
        "resistance": r.rows, "measured": r.out["measured"], "frame": r.out["frame"]});
    if let Some(e) = &energy {
        let mut ej = e.to_json();
        ej["marked"] = json!(resistance::marked_points(ej["points"].as_array().map(|a| a.as_slice()).unwrap_or(&[]),
            &resistance::speed_marks(p), &["p_draw_kw", "current_a", "range_nm", "energy_per_nm"], &mut Vec::new()));
        out["battery"] = ej["battery"].clone();
        out["drive"] = ej["drive"].clone();
        out["best_range"] = ej["best_range"].clone();
        out["energy"] = ej;
    }
    if let Some(n) = p["battery_note"].as_str() {
        out["battery_note"] = json!(n);
    }
    if p["note"].as_bool().unwrap_or(true) {
        let mut text = propulsion::text(note::PROPULSION, &out["result"], &out["condition"], &out["fuel"], units::load()?);
        if !out["energy"].is_null() {
            text.push('\n');
            text.push_str(&propulsion::battery_text(&out["energy"], units::load()?));
        }
        if let Some(n) = p["battery_note"].as_str() {
            text.push_str(&format!("\nNote: {n}"));
        }
        show_note(note::PROPULSION, &text, &r.whole)?;
    }
    out["drawing"] = json!(plots::propulsion(p, &out, &r.hull.bodies.join(", "))?);
    Ok(out)
}

/// `propulsion` with a target range (EL3b, as `shipshape propulsion --target-range`): the battery
/// for the range at the target speed. With a loading condition, the battery goes into a copy of the
/// loading data as "Battery (sized)" and the run repeats until the mass changes by less than 1 %
/// (at most 5 repeats). Then the normal run with that battery.
fn sized_entry(p: &Value) -> Result<Value, PluginError> {
    const SIZED: &str = "Battery (sized)";
    let target = p["target_speed_kn"].as_f64().filter(|v| *v > 0.0)
        .ok_or_else(|| invalid("target_speed_kn", "give the speed of the target range"))?;
    let range = host::num(&p["target_range_nm"]);
    let mut q = p.clone();
    q["power_source"] = json!("battery");
    if !q["battery_kwh"].as_f64().is_some_and(|v| v > 0.0) {
        q["battery_kwh"] = json!(1.0); // a template: sizing sets the energy
    }
    let (battery, drive) = propulsion::battery_inputs(&q)?.expect("battery");
    let cond = p["condition"].as_str().map(str::trim).filter(|s| !s.is_empty()).map(str::to_string);
    let centre = (p["battery_lcg_m"].as_f64(), p["battery_tcg_m"].as_f64().unwrap_or(0.0), p["battery_vcg_m"].as_f64());
    if cond.is_some() && (centre.0.is_none() || centre.2.is_none()) {
        return Err(invalid("battery_lcg_m", "give the battery LCG and VCG to put the sized battery in the condition"));
    }
    let base = if cond.is_some() { Some(loading::load()?) } else { None };
    let (se, ed) = (p["specific_energy"].as_f64().filter(|v| *v > 0.0), p["energy_density"].as_f64().filter(|v| *v > 0.0));
    let (mut notes, mut repeats, mut mass): (Vec<String>, Vec<Value>, Option<f64>) = (Vec::new(), Vec::new(), None);
    let mut sizing = None;
    for i in 0..6 {
        let mut s = q.clone();
        s["cruise_speed_kn"] = json!(target);
        s["top_speed_kn"] = Value::Null;
        s["hull_speed"] = json!(false);
        control::progress(0.1 * i as f32, "battery sizing");
        let r = resistance_run(&s)?;
        let draft = if r.out["condition"].is_object() { r.out["condition"]["mean"].clone() } else { r.out["draft"].clone() };
        let at = |rows: &[Value]| rows.iter().find(|x| (host::num(&x["speed"]) - target).abs() < 1e-9).cloned();
        let (pkw, electrical) = if s["drive"].as_str() == Some("thruster") {
            let th = propulsion::thruster_inputs(&s, |name| {
                craft::plugin::files::read_file(export::GRANT, name).map(|b| String::from_utf8_lossy(&b).into_owned())
                    .map_err(|_| invalid("thruster_file", format!("no file {name} in the export folder")))
            })?;
            let (pts, _) = propulsion::thruster_run(&r.rows, &th, s["thruster_w"].as_f64().unwrap_or(0.0),
                                                    s["thruster_t"].as_f64().unwrap_or(0.0), s["margin_pct"].as_f64().unwrap_or(15.0))?;
            let pb = at(&pts).and_then(|x| x["pb_kw"].as_f64())
                .ok_or_else(|| invalid("target_speed_kn", format!("the thrusters cannot give the thrust at the target speed {target} kn")))?;
            (pb, true)
        } else {
            let prop = propeller_of(&s)?;
            let res = propulsion::propulsion(&r.used, &r.rows, &prop, s["design_speed_kn"].as_f64().filter(|v| *v > 0.0), None, None, wake_of(&s))?;
            let pts = res["points"].as_array().cloned().unwrap_or_default();
            (at(&pts).map(|x| host::num(&x["pb_kw"])).ok_or_else(|| invalid("target_speed_kn", "no result at the target speed"))?, false)
        };
        let d = if electrical {
            marinekit_core::energy::Drive { motor_rated: None, hotel: drive.hotel, margin: 0.0, electrical: true, ..Default::default() }
        } else {
            drive.clone()
        };
        let z = marinekit_core::energy::size_battery(target, pkw, range, &battery, &d, se, ed)
            .map_err(|e| invalid(match e.field { "target_range" => "target_range_nm", f => f }, e.reason))?;
        let new = z.mass_kg / 1000.0;
        repeats.push(json!({"repeat": i, "energy_kwh": z.energy_kwh, "mass_t": new, "pb_kw": pkw, "draft": draft}));
        let done = match (&cond, mass) {
            (None, _) => {
                notes.push("with a draft the displacement does not change: give a loading condition (and the battery \
                            position) to add the battery mass and repeat".to_string());
                true
            }
            (Some(_), Some(m)) if (new - m).abs() <= 0.01 * m => true,
            _ if i == 5 => {
                notes.push("the battery mass did not settle within 1 % in 5 repeats".to_string());
                true
            }
            _ => false,
        };
        sizing = Some(z);
        if done {
            break;
        }
        mass = Some(new);
        let mut doc = base.clone().expect("loading");
        let mut items: Vec<Value> = doc["items"].as_array().cloned().unwrap_or_default().into_iter()
            .filter(|x| x["name"].as_str() != Some(SIZED)).collect();
        items.push(json!({"name": SIZED, "group": "lightship", "weight_group": "battery", "mass": new,
                          "lcg": centre.0, "tcg": centre.1, "vcg": centre.2}));
        doc["items"] = json!(items);
        let name = cond.clone().unwrap_or_default();
        for c in doc["conditions"].as_array_mut().into_iter().flatten() {
            if c["name"].as_str() == Some(name.as_str()) {
                let mut names: Vec<Value> = c["items"].as_array().cloned().unwrap_or_default().into_iter()
                    .filter(|x| x.as_str() != Some(SIZED)).collect();
                names.push(json!(SIZED));
                c["items"] = json!(names);
            }
        }
        q["_loading"] = doc;
    }
    let z = sizing.expect("sizing");
    notes.extend(z.notes.iter().cloned());
    q["battery_kwh"] = json!(z.energy_kwh);
    q["target_range_nm"] = Value::Null;
    let mut out = propulsion_entry(&q)?;
    out["sizing"] = json!({"sizing": z.to_json(), "repeats": repeats, "battery_item": if cond.is_some() { json!(SIZED) } else { Value::Null },
                           "notes": notes});
    Ok(out)
}

/// `propulsion` with `drive` "thruster": thrusters from a data sheet (EL2), as `shipshape propulsion --thruster`.
/// `propulsion::drive_checks` for a propulsion run (as Python `cli._drive_checks`): KB and BMl at
/// the mean draft, G at the VCG of the form or at the waterline.
fn drive_checks(p: &Value, r: &ResistanceRun, thrust_n: f64, z_shaft: f64, d: f64) -> Result<(Value, Vec<String>), PluginError> {
    let u = &r.used;
    if z_shaft >= u.ta {
        return Err(invalid("thruster_z_mm", format!("the shaft centre ({z_shaft:.3} m) is above the waterline at AP ({:.3} m)", u.ta)));
    }
    let savitsky = p["method"].as_str() == Some("savitsky");
    let wp = if savitsky { None } else {
        let rows = hydro::upright(&r.hull, &[u.t() * 1e3], |_| {})?;
        let row = hydro::row(&rows[0], r.hull.density, r.hull.lpp);
        Some((host::num(&row["kb"]), host::num(&row["bml"])))
    };
    Ok(propulsion::drive_checks(thrust_n, z_shaft, d, u.ta, u.t(), u.volume * u.hulls as f64 * u.rho / 1000.0, wp,
                                p["vcg_m"].as_f64().filter(|v| *v > 0.0), !savitsky))
}

/// The text of a file in the export folder (thruster tables, criteria sets).
fn export_text(name: &str) -> Result<String, PluginError> {
    craft::plugin::files::read_file(export::GRANT, name)
        .map(|b| String::from_utf8_lossy(&b).into_owned())
        .map_err(|_| invalid("criteria_file", format!("no file {name} in the export folder")))
}

fn thruster_entry(p: &Value) -> Result<Value, PluginError> {
    if p["power_source"].as_str() != Some("battery") && p["fuel_t"].as_f64().is_some_and(|v| v > 0.0) {
        return Err(invalid("power_source", "thrusters are electrical: choose the power source Battery, not fuel"));
    }
    let th = propulsion::thruster_inputs(p, |name| {
        craft::plugin::files::read_file(export::GRANT, name)
            .map(|b| String::from_utf8_lossy(&b).into_owned())
            .map_err(|_| invalid("thruster_file", format!("no file {name} in the export folder")))
    })?;
    let (w, t) = (p["thruster_w"].as_f64().unwrap_or(0.0), p["thruster_t"].as_f64().unwrap_or(0.0));
    let margin = p["margin_pct"].as_f64().unwrap_or(15.0);
    let (z, d) = (p["thruster_z_mm"].as_f64(), p["thruster_d_mm"].as_f64().filter(|v| *v > 0.0));
    if z.is_some() != d.is_some() {
        return Err(invalid(if z.is_some() { "thruster_d_mm" } else { "thruster_z_mm" },
                           "give the shaft centre and the propeller diameter together (the checks of the thrust and the ventilation)"));
    }
    let r = resistance_run(p)?;
    control::progress(0.8, "thrusters");
    let (points, mut notes) = propulsion::thruster_run(&r.rows, &th, w, t, margin)?;
    let mut check = Value::Null;
    if let (Some(z), Some(d)) = (z, d) {
        let thrust = th.thrust.iter().copied().fold(0.0, f64::max) * th.count as f64;
        let (c, extra) = drive_checks(p, &r, thrust, z * 1e-3, d * 1e-3)?;
        check = c;
        notes.extend(extra);
    }
    let mut res = json!({"points": points, "notes": notes});
    let battery = propulsion::battery_inputs(p)?;
    let energy = match &battery {
        Some((b, d)) => {
            // The data sheet power is electrical and the margin is already on the thrust.
            let d = marinekit_core::energy::Drive { motor_rated: None, hotel: d.hotel, margin: 0.0, electrical: true, ..Default::default() };
            Some(propulsion::add_battery(&mut res, b, &d, 1.0)?)
        }
        None => None,
    };
    let marks = resistance::speed_marks(p);
    let mut out = json!({"power_source": if battery.is_some() { json!("battery") } else { Value::Null }, "drive": "thruster",
        "thruster": th.to_json(), "wake": {"w": w, "t": t}, "margin_pct": margin, "drive_check": check,
        "method": "thruster bollard data, thrust falls linearly to the pitch speed",
        "resistance_method": p["method"].as_str().unwrap_or("holtrop"),
        "draft": r.out["draft"], "condition": r.out["condition"], "used": r.out["used"], "hull_speed_kn": r.out["hull_speed_kn"],
        "marked": resistance::marked_points(res["points"].as_array().map(|a| a.as_slice()).unwrap_or(&[]), &marks,
                                            &["pe", "thrust", "power_w", "pb_kw", "rpm"], &mut Vec::new()),
        "points": res["points"], "notes": res["notes"],
        "resistance": r.rows, "measured": r.out["measured"], "frame": r.out["frame"]});
    if let Some(e) = &energy {
        let mut ej = e.to_json();
        ej["marked"] = json!(resistance::marked_points(ej["points"].as_array().map(|a| a.as_slice()).unwrap_or(&[]),
            &marks, &["p_draw_kw", "current_a", "range_nm", "energy_per_nm"], &mut Vec::new()));
        out["battery"] = ej["battery"].clone();
        out["battery_drive"] = ej["drive"].clone();
        out["best_range"] = ej["best_range"].clone();
        out["energy"] = ej;
    }
    if let Some(n) = p["battery_note"].as_str() {
        out["battery_note"] = json!(n);
    }
    if p["note"].as_bool().unwrap_or(true) {
        let mut text = propulsion::thruster_text(&out, units::load()?);
        if !out["energy"].is_null() {
            text.push('\n');
            text.push_str(&propulsion::battery_text(&out["energy"], units::load()?));
        }
        if let Some(n) = p["battery_note"].as_str() {
            text.push_str(&format!("\nNote: {n}"));
        }
        show_note(note::PROPULSION, &text, &r.whole)?;
    }
    out["drawing"] = json!(plots::propulsion(p, &out, &r.hull.bodies.join(", "))?);
    Ok(out)
}

// -- loading data (WT-01 to WT-06) ---------------------------------------------------------

/// The name field of an edit entry.
fn name_field(p: &Value) -> Result<String, PluginError> {
    p["name"].as_str().map(str::trim).filter(|s| !s.is_empty()).map(str::to_string)
        .ok_or_else(|| invalid("name", "give a name"))
}

/// The one body of an optional selection field.
fn one_body(p: &Value, field: &str) -> Result<Option<String>, PluginError> {
    let names: Vec<String> = p[field].as_array().into_iter().flatten()
        .filter_map(|b| b["name"].as_str().map(str::to_string)).collect();
    if names.len() > 1 {
        return Err(invalid(field, "pick one body"));
    }
    Ok(names.into_iter().next())
}

/// Checks and saves the loading data, and shows it in a note.
fn save_loading(p: &Value, mut doc: Value, what: String) -> Result<Value, PluginError> {
    doc["format"] = json!(1);
    loading::check(&doc).map_err(|e| invalid("name", e))?;
    loading::save(&doc)?;
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::LOADING, &loading::summary(&doc), &all_bodies()?)?;
    }
    Ok(json!({"done": what, "loading": doc}))
}

/// `loading-item`, kind weight: adds, changes or removes a weight item (WT-01, WT-02).
fn weight_item(p: &Value) -> Result<Value, PluginError> {
    let name = name_field(p)?;
    let mut doc = loading::load()?;
    if p["remove"].as_bool().unwrap_or(false) {
        if !loading::remove(&mut doc, "items", &name) {
            return Err(invalid("name", format!("there is no item {name:?}")));
        }
        return save_loading(p, doc, format!("removed item {name}"));
    }
    let group = p["group"].as_str().unwrap_or("lightship");
    let mut item = json!({"name": name, "group": group});
    // EL4: a weight group; a battery item also keeps its chemistry and its energy for the booklet.
    let battery = p["battery"].as_bool().unwrap_or(false);
    let group_text = if battery { Some(loading::BATTERY) } else { p["weight_group"].as_str().map(str::trim) };
    if let Some(g) = group_text.filter(|s| !s.is_empty()) {
        item["weight_group"] = json!(g);
        if g.eq_ignore_ascii_case(loading::BATTERY) {
            if let Some(c) = p["chemistry"].as_str().filter(|s| !s.is_empty()) {
                item["chemistry"] = json!(c);
            }
            if let Some(e) = p["energy_kwh"].as_f64().filter(|e| *e > 0.0) {
                item["energy_kwh"] = json!(e);
            }
        }
    }
    let body = one_body(p, "body")?;
    if let Some(b) = &body {
        item["body"] = json!(b);
    }
    for (k, f) in [("mass", "mass_t"), ("lcg", "lcg_m"), ("tcg", "tcg_m"), ("vcg", "vcg_m")] {
        if let Some(v) = p[f].as_f64() {
            if body.is_none() || k == "mass" {
                item[k] = json!(v);
            }
        }
    }
    if body.is_none() && ["mass", "lcg", "tcg", "vcg"].iter().any(|k| !item[*k].is_number()) {
        return Err(invalid("mass_t", "give mass, LCG, TCG and VCG, or pick a body"));
    }
    loading::upsert(&mut doc, "items", item);
    save_loading(p, doc, format!("item {name}"))
}

/// `loading-item`, kind tank: adds, changes or removes a tank (WT-03): a body, or the hull's inside in a box.
fn tank(p: &Value) -> Result<Value, PluginError> {
    let name = name_field(p)?;
    let mut doc = loading::load()?;
    if p["remove"].as_bool().unwrap_or(false) {
        if !loading::remove(&mut doc, "tanks", &name) {
            return Err(invalid("name", format!("there is no tank {name:?}")));
        }
        return save_loading(p, doc, format!("removed tank {name}"));
    }
    let density = p["density_t_m3"].as_f64().unwrap_or(1.0);
    if !(density > 0.0) {
        return Err(invalid("density_t_m3", "give a density more than 0"));
    }
    let mut t = json!({"name": name, "density": density});
    match one_body(p, "body")? {
        Some(b) => t["body"] = json!(b),
        None => {
            let mut bx = serde_json::Map::new();
            for k in ["x", "y", "z"] {
                let (lo, hi) = (p[format!("box_{k}_from_m")].as_f64(), p[format!("box_{k}_to_m")].as_f64());
                match (lo, hi) {
                    (Some(a), Some(b)) if b > a => { bx.insert(k.into(), json!([a, b])); }
                    (None, None) => {}
                    _ => return Err(invalid(&format!("box_{k}_to_m"), format!("give both {k} limits, the second larger"))),
                }
            }
            if bx.is_empty() {
                return Err(invalid("body", "pick the tank body, or give a box (from and to on x, y or z)"));
            }
            t["box"] = Value::Object(bx);
        }
    }
    loading::upsert(&mut doc, "tanks", t);
    save_loading(p, doc, format!("tank {name}"))
}

/// `loading-item`, kind compartment: adds, changes or removes a compartment that can flood (DS-01): a body, or the
/// hull's inside in a box, with a permeability.
fn compartment(p: &Value) -> Result<Value, PluginError> {
    let name = name_field(p)?;
    let mut doc = loading::load()?;
    if p["remove"].as_bool().unwrap_or(false) {
        if !loading::remove(&mut doc, "compartments", &name) {
            return Err(invalid("name", format!("there is no compartment {name:?}")));
        }
        set_cases(&mut doc, &name, &[]);
        return save_loading(p, doc, format!("removed compartment {name}"));
    }
    let mu = p["permeability"].as_f64().unwrap_or(damage::PERMEABILITY);
    if !(mu > 0.0 && mu <= 1.0) {
        return Err(invalid("permeability", "give a permeability more than 0 and not more than 1"));
    }
    let mut c = json!({"name": name, "permeability": mu});
    if p["battery"].as_bool().unwrap_or(false) {
        c["battery"] = json!(true);
    }
    match one_body(p, "body")? {
        Some(b) => c["body"] = json!(b),
        None => {
            let mut bx = serde_json::Map::new();
            for k in ["x", "y", "z"] {
                let (lo, hi) = (p[format!("box_{k}_from_m")].as_f64(), p[format!("box_{k}_to_m")].as_f64());
                match (lo, hi) {
                    (Some(a), Some(b)) if b > a => { bx.insert(k.into(), json!([a, b])); }
                    (None, None) => {}
                    _ => return Err(invalid(&format!("box_{k}_to_m"), format!("give both {k} limits, the second larger"))),
                }
            }
            if bx.is_empty() {
                return Err(invalid("body", "pick the compartment body, or give a box (from and to on x, y or z)"));
            }
            c["box"] = Value::Object(bx);
        }
    }
    loading::upsert(&mut doc, "compartments", c);
    let text = p["cases"].as_str().unwrap_or("").trim();
    if !text.is_empty() {
        let cases: Vec<String> = if text == "-" { Vec::new() } else {
            text.split(',').map(str::trim).filter(|s| !s.is_empty()).map(str::to_string).collect()
        };
        set_cases(&mut doc, &name, &cases);
    }
    save_loading(p, doc, format!("compartment {name}"))
}

/// Puts the compartment `name` in exactly the damage cases `cases` (DS-02): adds new cases, and
/// takes out a case that has no compartments left.
fn set_cases(doc: &mut Value, name: &str, cases: &[String]) {
    let list = doc["damage_cases"].as_array_mut().expect("a list");
    for dc in list.iter_mut() {
        let inside = cases.iter().any(|c| dc["name"] == c.as_str());
        let comps = dc["compartments"].as_array_mut().expect("a list");
        comps.retain(|v| v != name);
        if inside {
            comps.push(json!(name));
        }
    }
    for c in cases {
        if !list.iter().any(|dc| dc["name"] == c.as_str()) {
            list.push(json!({"name": c, "compartments": [name]}));
        }
    }
    list.retain(|dc| dc["compartments"].as_array().is_some_and(|a| !a.is_empty()));
}

/// `damage-stability`: one damage case at a loading condition, as `damage.damage_stability`.
fn damage_stability(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let x_ref = p["x_ref_mm"].as_f64();
    let doc = loading::load()?;
    let cond_name = p["condition"].as_str().map(str::trim).filter(|s| !s.is_empty())
        .ok_or_else(|| invalid("condition", "give a loading condition"))?;
    let case = p["case"].as_str().map(str::trim).filter(|s| !s.is_empty())
        .ok_or_else(|| invalid("case", "give a damage case"))?;
    // A damage case, or one compartment on its own.
    let comps = match damage::flooded(&doc, case) {
        Ok(c) => c,
        Err(e) => match doc["compartments"].as_array().into_iter().flatten().find(|c| c["name"] == case) {
            Some(c) => vec![c.clone()],
            None => return Err(invalid("case", format!("{e}, and no compartment of that name"))),
        },
    };
    let cond = loading::evaluate(&doc, &hull, cond_name)?;
    let (disp, lcg, tcg) = (host::num(&cond["displacement"]), host::num(&cond["lcg"]), host::num(&cond["tcg"]));
    let kg_fluid = host::num(&cond["kg"]) + host::num(&cond["fsm"]) / disp;
    let g = [lcg, tcg, kg_fluid];
    let mut points = flooding_points(p)?;
    for (k, v) in loading::downflooding(&doc) {
        if !points.iter().any(|(n, _)| *n == k) {
            points.push((k, v));
        }
    }
    control::progress(0.0, "damaged equilibrium");
    let fl = stab::equilibrium_flooded(&hull, disp, g, x_ref, true, &comps)?;
    let heel_e = host::num(&fl["heel"]);
    let sign = if heel_e < -1e-6 { -1.0 } else { 1.0 };
    let run: Vec<f64> = heels(p)?.iter().map(|h| sign * h).collect();
    control::progress(0.15, "deck edge");
    let deck = weather::deck_edge(&hull)?;
    let curve = stab::gz_curve_flooded(&hull, disp, g, &run, &points, x_ref, true, &comps,
                                       |f| control::progress((0.2 + 0.7 * f) as f32, "damaged GZ curve"))?;
    control::progress(0.9, "GM upright");
    let gm0 = damage::upright_gm(&hull, &comps, disp, g, x_ref)?;
    let xr = curve.x_ref * 1e-3;
    let openings: Vec<(String, f64)> = points.iter().map(|(k, v)| (k.clone(), damage::height(&fl, xr, *v))).collect();
    let deck_dry = deck.iter().all(|(_, v)| damage::height(&fl, xr, *v) > 0.0);
    let flood_names: Vec<String> = points.iter().map(|(k, _)| k.clone()).collect();
    let side = damage::side_curve(&curve, sign, heel_e.abs(), &flood_names).map_err(|e| invalid("heel_max_deg", e))?;
    let label = format!("{}, {case}", cond["name"].as_str().unwrap_or(cond_name));
    let assessment = damage::assess(&side, gm0, &openings, deck_dry, disp, kg_fluid, &label)
        .map_err(|e| invalid("heel_max_deg", e))?;
    let flooding: serde_json::Map<String, Value> = curve.flooding.iter().map(|(k, a)| (k.clone(), json!(a))).collect();
    let battery = damage::battery_spaces(&comps, &fl, xr);
    let out = json!({
        "case": case, "compartments": comps, "condition": cond, "floating": fl, "gm_upright": gm0,
        "battery": battery,
        "gz": curve.points.iter().map(|q| json!({"heel": q.json["heel"], "gz": q.json["gz"], "draft": q.json["draft"],
                                                  "trim": q.json["trim"]})).collect::<Vec<_>>(),
        "side": side.side, "phi_e": side.phi_e, "phi_v": side.phi_v, "phi_f": side.phi_f,
        "openings": openings.iter().map(|(k, v)| (k.clone(), json!(v))).collect::<serde_json::Map<String, Value>>(),
        "deck_dry": deck_dry, "flooding": flooding, "criteria": assessment,
        "frame": hull.frame.to_json(), "density": hull.density,
    });
    if p["note"].as_bool().unwrap_or(true) {
        let mut text = note::damage_text(&out);
        for b in out["battery"].as_array().into_iter().flatten() {
            text.push_str(&format!("\nNote: {}", b["note"].as_str().unwrap_or_default()));
        }
        show_note(note::DAMAGE, &text, &whole)?;
    }
    Ok(out)
}

/// `iso-12217`: ISO 12217-1 or -2 by calculation, as `iso12217.assess`. The inputs (JSON) are
/// kept in the design under "iso12217"; a blank field uses the kept inputs.
fn iso_12217(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let mut doc = loading::load()?;
    let text = p["data"].as_str().unwrap_or("").trim();
    if !text.is_empty() {
        let v: Value = serde_json::from_str(text).map_err(|e| invalid("data", format!("not JSON: {e}")))?;
        let v = if v["iso12217"].is_object() { v["iso12217"].clone() } else { v };
        iso::Inputs::from_json(&v).map_err(|e| invalid("data", e))?;
        doc["iso12217"] = v;
        loading::save(&doc)?;
    }
    if !doc["iso12217"].is_object() {
        return Err(invalid("data", "give the ISO 12217 inputs (JSON, see docs/iso12217.md)"));
    }
    let inp = iso::Inputs::from_json(&doc["iso12217"]).map_err(|e| invalid("data", e))?;
    let max = p["heel_max_deg"].as_f64().unwrap_or(if inp.part == 1 { 70.0 } else { 180.0 });
    let step = p["heel_step_deg"].as_f64().unwrap_or(5.0);
    if !(step > 0.0 && step <= max && max <= 180.0) {
        return Err(invalid("heel_step_deg", "give a step above 0° and a last heel to 180°"));
    }
    let heels = iso::heel_list(max, step, inp.part, inp.option);
    let mut out = iso::assess(&hull, &doc, &inp, &heels, p["x_ref_mm"].as_f64(),
                              |f, what| control::progress(f as f32, what))?;
    // EL4: a battery craft keeps its battery mass at arrival.
    let arrival = doc["iso12217"]["conditions"]["loaded_arrival"].as_str().map(str::to_string);
    if let Some(n) = arrival.and_then(|c| loading::arrival_note(&doc, &c, Some(true))) {
        if let Some(w) = out["warnings"].as_array_mut() {
            if !w.iter().any(|x| x == n.as_str()) {
                w.push(json!(n));
            }
        }
    }
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::ISO, &iso::note_text(note::ISO, &out), &whole)?;
    }
    Ok(out)
}

/// `floodable-length`: the margin line and the floodable length curve, as `damage.floodable_length`.
fn floodable_length(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let doc = loading::load()?;
    let (disp, lcg, kg) = match p["condition"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
        Some(n) => {
            let c = loading::evaluate(&doc, &hull, n)?;
            let d = host::num(&c["displacement"]);
            (d, host::num(&c["lcg"]), host::num(&c["kg"]) + host::num(&c["fsm"]) / d)
        }
        None => (
            p["displacement_t"].as_f64().filter(|d| *d > 0.0)
                .ok_or_else(|| invalid("displacement_t", "give the displacement in t, or a loading condition"))?,
            p["lcg_m"].as_f64().ok_or_else(|| invalid("lcg_m", "give LCG in m, or a loading condition"))?,
            p["kg_m"].as_f64().ok_or_else(|| invalid("kg_m", "give KG in m, or a loading condition"))?,
        ),
    };
    let mu = p["permeability"].as_f64().unwrap_or(damage::PERMEABILITY);
    if !(mu > 0.0 && mu <= 1.0) {
        return Err(invalid("permeability", "give a permeability more than 0 and not more than 1"));
    }
    let margin = p["margin_mm"].as_f64().unwrap_or(damage::MARGIN * 1e3) * 1e-3;
    control::progress(0.0, "margin line");
    let marg: Vec<V3> = weather::deck_edge(&hull)?.into_iter().filter(|(k, _)| k.starts_with("deck_p"))
        .map(|(_, v)| [v[0], v[1], v[2] - margin]).collect();
    let fr = hull.frame;
    let (x0, x1) = whole.iter().map(|b| fr.extent(b.lo, b.hi, 0))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let (x0, x1) = (x0 * 1e-3, x1 * 1e-3);
    let centres: Vec<f64> = match p["centres"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
        Some(t) => t.split(',').map(|v| v.trim().replace(' ', "").parse::<f64>())
            .collect::<Result<Vec<_>, _>>().map_err(|_| invalid("centres", "give the centres in m, separated by commas"))?,
        None => {
            let (a, b) = marg.iter().fold((f64::INFINITY, f64::NEG_INFINITY), |m, v| (m.0.min(v[0]), m.1.max(v[0])));
            (1..10).map(|i| a + (b - a) * i as f64 / 10.0).collect()
        }
    };
    let xr = (x0 + x1) / 2.0;
    let intact = stab::equilibrium(&hull, disp, [lcg, 0.0, kg], Some(xr * 1e3), false)?;
    let c0 = marg.iter().map(|v| damage::height(&intact, xr, *v)).fold(f64::INFINITY, f64::min);
    if !(c0 > 0.0) {
        return Err(invalid("margin_mm", format!("the margin line is under the intact waterline ({c0:.3} m)")));
    }
    let mut points = Vec::new();
    for (i, &xc) in centres.iter().enumerate() {
        control::progress((0.05 + 0.95 * i as f64 / centres.len() as f64) as f32, "floodable length");
        let (length, limited, tries) = damage::floodable_at(&hull, disp, lcg, kg, xc, mu, &marg, x0, x1, c0, 0.01)?;
        points.push(json!({"x": xc, "length": length, "limited": limited, "evaluations": tries}));
    }
    let out = json!({
        "permeability": mu, "displacement": disp, "lcg": lcg, "kg": kg,
        "margin": marg.iter().map(|v| json!(v)).collect::<Vec<_>>(), "margin_mm": margin * 1e3,
        "intact_clearance": c0, "points": points,
        "frame": hull.frame.to_json(), "density": hull.density,
    });
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::FLOODABLE, &note::floodable_text(&out), &whole)?;
    }
    Ok(out)
}

/// `loading-item`, kind condition: adds, changes or removes a loading condition (WT-06).
fn condition(p: &Value) -> Result<Value, PluginError> {
    let name = name_field(p)?;
    let mut doc = loading::load()?;
    if p["remove"].as_bool().unwrap_or(false) {
        if !loading::remove(&mut doc, "conditions", &name) {
            return Err(invalid("name", format!("there is no condition {name:?}")));
        }
        return save_loading(p, doc, format!("removed condition {name}"));
    }
    let text = p["items"].as_str().unwrap_or("all").trim();
    let items: Vec<Value> = if text.is_empty() || text.eq_ignore_ascii_case("all") {
        doc["items"].as_array().into_iter().flatten().map(|i| i["name"].clone()).collect()
    } else {
        text.split(',').map(str::trim).filter(|s| !s.is_empty()).map(|s| json!(s)).collect()
    };
    let fills = loading::parse_fills(p["fills"].as_str().unwrap_or("")).map_err(|e| invalid("fills", e))?;
    loading::upsert(&mut doc, "conditions", json!({"name": name, "items": items, "fills": fills}));
    save_loading(p, doc, format!("condition {name}"))
}

/// `weather-inputs`: the inputs of the weather criterion (IS Code 2.3) in the loading data, as
/// the `weather` entry of a Python loading file.
fn weather_inputs(p: &Value) -> Result<Value, PluginError> {
    let mut doc = loading::load()?;
    // The windage items stay as they are: the entry `loading-item` (kind windage) edits them.
    let windage = doc["weather"]["windage"].as_array().cloned().unwrap_or_default();
    let mut w = json!({
        "windage": windage,
        "hull_windage": p["hull_windage"].as_bool().unwrap_or(true),
        "windage_from_assembly": p["windage_from_assembly"].as_bool().unwrap_or(false),
        "deck_edge": p["deck_edge"].as_bool().unwrap_or(true),
        "bilge_keel_area": p["bilge_keel_area_m2"].as_f64().unwrap_or(0.0),
        "sharp_bilge": p["sharp_bilge"].as_bool().unwrap_or(false),
    });
    if let Some(t) = p["roll_period_s"].as_f64().filter(|t| *t > 0.0) {
        w["roll_period"] = json!(t);
    }
    doc["weather"] = w;
    save_loading(p, doc, "weather criterion inputs".into())
}

/// `drawing-units`: the units of the drawing reports (lengths, masses and small lengths), kept
/// in the design. The drawings that a later run makes use them.
fn drawing_units(p: &Value) -> Result<Value, PluginError> {
    let u = units::Units::from_json(p)?;
    let mut doc = loading::load()?;
    doc["drawing_units"] = u.to_json();
    let remember = p["remember_inputs"].as_bool().unwrap_or(true);
    doc["remember_inputs"] = json!(remember);
    doc["format"] = json!(1);
    loading::save(&doc)?;
    // The design units of SolidCraft: the model, its dialogs and the mm fields of the Shipshape dialogs.
    let design = match p["design_units"].as_str().unwrap_or("lengths") {
        "lengths" => Some(u.length),
        "keep" => None,
        d @ ("mm" | "cm" | "m" | "in" | "ft") => Some(d),
        d => return Err(invalid("design_units", format!("no design unit `{d}`: use lengths, mm, cm, m, in, ft or keep"))),
    };
    let design_units = match design {
        Some(d) => host::call("document.units", json!({"units": d}))?["units"].clone(),
        None => Value::Null,
    };
    let extents = analysis_extents(p)?;
    let q = units::Q::Immersion;
    Ok(json!({"done": "drawing units", "extents": extents, "drawing_units": u.to_json(), "design_units": design_units, "remember_inputs": remember,
              "examples": {"length": u.name(units::Q::Len), "mass": u.name(units::Q::Mass), "small_length": u.name(units::Q::Small),
                           "area": u.name(units::Q::Area), "volume": u.name(units::Q::Volume), "immersion": u.name(q),
                           "mct": u.name(units::Q::Mct), "moment": u.name(units::Q::Moment)}}))
}

/// `loading-item`, kind windage: adds, changes or removes one windage item of the weather criterion: a
/// lateral area above the water that is not the hull (a deckhouse, a mast, a sail, deck cargo).
fn windage_item(p: &Value) -> Result<Value, PluginError> {
    let name = name_field(p)?;
    let mut doc = loading::load()?;
    if !doc["weather"].is_object() {
        doc["weather"] = json!({});
    }
    let mut list = doc["weather"]["windage"].as_array().cloned().unwrap_or_default();
    let before = list.len();
    list.retain(|e| e["name"] != name.as_str());
    let what = if p["remove"].as_bool().unwrap_or(false) {
        if list.len() == before {
            return Err(invalid("name", format!("there is no windage item {name:?}")));
        }
        format!("removed windage item {name}")
    } else {
        let area = p["area_m2"].as_f64().filter(|a| *a > 0.0)
            .ok_or_else(|| invalid("area_m2", "give the lateral area in m² (more than 0)"))?;
        let z = p["z_m"].as_f64().ok_or_else(|| invalid("z_m", "give the height of the centre of the area above the baseline, in m"))?;
        list.push(json!({"name": name, "area": area, "z": z}));
        format!("windage item {name}")
    };
    doc["weather"]["windage"] = json!(list);
    save_loading(p, doc, what)
}

/// `loading-data`: shows the loading data, or merges in (or replaces it with) a loading file's
/// JSON, and adds downflooding points.
fn loading_data(p: &Value) -> Result<Value, PluginError> {
    let mut doc = loading::load()?;
    let text = p["data"].as_str().unwrap_or("").trim();
    let mode = p["mode"].as_str().unwrap_or("merge");
    let mut what = "shown".to_string();
    if !text.is_empty() {
        let add: Value = serde_json::from_str(text).map_err(|e| invalid("data", format!("not JSON: {e}")))?;
        if mode == "replace" {
            // The hull setup data, the drawing units and the analysis extents are not loading
            // data: they stay.
            let (hull, units, remember) = (doc["hull"].take(), doc["drawing_units"].take(), doc["remember_inputs"].take());
            let extents = doc["extents"].take();
            doc = json!({"items": [], "tanks": [], "conditions": [], "compartments": [], "damage_cases": [],
                         "downflooding": {}, "weather": {}});
            if !hull.is_null() {
                doc["hull"] = hull;
            }
            if !units.is_null() {
                doc["drawing_units"] = units;
            }
            if !remember.is_null() {
                doc["remember_inputs"] = remember;
            }
            if !extents.is_null() {
                doc["extents"] = extents;
            }
        }
        loading::merge(&mut doc, &add).map_err(|e| invalid("data", e))?;
        what = format!("{mode}d");
    }
    for (k, v) in flooding_points(p)? {
        doc["downflooding"][k] = json!(v);
        what = "changed".into();
    }
    if what == "shown" {
        if p["note"].as_bool().unwrap_or(true) {
            show_note(note::LOADING, &loading::summary(&doc), &all_bodies()?)?;
        }
        return Ok(json!({"done": what, "loading": doc}));
    }
    save_loading(p, doc, what)
}

/// `loading-report`: the displacement and centre of gravity of each condition (or one).
fn loading_report(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let doc = loading::load()?;
    let want = p["condition"].as_str().map(str::trim).filter(|s| !s.is_empty());
    let names: Vec<String> = match want {
        Some(n) => vec![n.to_string()],
        None => doc["conditions"].as_array().into_iter().flatten().filter_map(|c| c["name"].as_str().map(str::to_string)).collect(),
    };
    if names.is_empty() {
        return Err(invalid("condition", "the design has no loading conditions: add one with Loading condition"));
    }
    let mut out = Vec::new();
    for (i, n) in names.iter().enumerate() {
        out.push(loading::evaluate(&doc, &hull, n)?);
        control::progress(((i + 1) as f64 / names.len() as f64) as f32, "conditions");
    }
    let mut res = json!({"conditions": out, "frame": hull.frame.to_json()});
    if p["note"].as_bool().unwrap_or(true) {
        let text: String = out.iter().map(loading::condition_text).collect();
        show_note(note::REPORT, &format!("{}\n{}", note::REPORT, text.trim_end()), &whole)?;
    }
    res["drawing"] = json!(plots::loading(p, &res, &hull.bodies.join(", "))?);
    if p["booklet"].as_bool().unwrap_or(false) {
        res["booklet"] = booklet::make(p, &hull)?;
    }
    Ok(res)
}

/// `export-cfd`: the hull as STL, a sidecar JSON and an OpenFOAM case stub, in the plugin's
/// export folder.
fn export_cfd(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let out = export::cfd(p, &hull)?;
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::CFD, &export::cfd_text(note::CFD, &out), &whole)?;
    }
    Ok(out)
}

/// `export-lines`: the lines plan DXF, the station DXF files and the offsets CSV, in the
/// plugin's export folder.
fn export_lines(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let out = export::lines_plan(p, &hull)?;
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::LINES, &export::lines_text(note::LINES, &out), &whole)?;
    }
    Ok(out)
}

/// `export-tables`: the kept tables of the analyses as CSV and JSON files (EX-10).
fn export_tables(p: &Value) -> Result<Value, PluginError> {
    let out = tables::export_tables(p)?;
    if p["note"].as_bool().unwrap_or(true) {
        show_note(tables::NOTE, &tables::tables_text(tables::NOTE, &out), &[])?;
    }
    Ok(out)
}

/// `bonjean`: Bonjean curves and their sheet (HS-04).
fn bonjean_entry(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let out = bonjean::run(p, &hull)?;
    if p["note"].as_bool().unwrap_or(true) {
        show_note(bonjean::NOTE, &bonjean::text(&out), &whole)?;
    }
    Ok(out)
}

/// `lines-drawing`: the lines plan and the table of offsets on drawing sheets.
fn lines_drawing(p: &Value) -> Result<Value, PluginError> {
    let (hull, _) = hull_input(p)?;
    sheets::lines_sheet(p, &hull)
}

/// `arrangement-drawing`: profile, plan and sections of all bodies, with the names of the
/// tanks and the weight items.
fn arrangement_drawing(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    sheets::arrangement(p, &hull, &whole, &all_bodies()?)
}

/// `tank-table`: the calibration table of one tank or of all tanks (WT-05), in a note and on
/// a drawing.
fn tank_table(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let doc = loading::load()?;
    let want = p["tank"].as_str().map(str::trim).filter(|s| !s.is_empty());
    let tanks: Vec<&Value> = doc["tanks"].as_array().into_iter().flatten()
        .filter(|t| want.is_none_or(|w| t["name"] == w)).collect();
    if tanks.is_empty() {
        return Err(invalid("tank", match want {
            Some(w) => format!("the loading data has no tank `{w}`"),
            None => "the loading data has no tanks: add one with the Tank entry".to_string(),
        }));
    }
    let steps = p["steps"].as_u64().unwrap_or(10);
    if !(1..=50).contains(&steps) {
        return Err(invalid("steps", "give 1 to 50 steps"));
    }
    let mut tables = Vec::new();
    for (i, t) in tanks.iter().enumerate() {
        let rows = loading::calibration(&hull, t, steps as usize)?;
        tables.push(json!({"name": t["name"], "density": t["density"].as_f64().unwrap_or(1.0),
                           "capacity": rows[0]["capacity"], "rows": rows}));
        control::progress((i + 1) as f32 / tanks.len() as f32, "tank tables");
    }
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::TANKS, &sheets::tank_text(note::TANKS, &tables), &whole)?;
    }
    let drawing = if plots::on(p, "draw_table") { Some(sheets::tank_tables(&tables, &hull.bodies.join(", "))?) } else { None };
    Ok(json!({"tanks": tables, "steps": steps, "drawing": drawing}))
}

/// `lightship-estimate`: the structure from the hull's plating, the lightship with the
/// lightship items of the loading data, its floating position and the deadweight to the DWL.
fn lightship_estimate(p: &Value) -> Result<Value, PluginError> {
    let (hull, whole) = hull_input(p)?;
    let sc = lightship::Scantlings::read(p)?;
    let mut doc = loading::load()?;
    let est = lightship::estimate(&hull, &sc, |f| control::progress(0.5 * f as f32, "structure"))?;
    let kg_margin = p["kg_margin_mm"].as_f64().unwrap_or(0.0) / 1000.0;
    let ls = lightship::lightship(&doc, &hull, &est, kg_margin, p["dwl_mm"].as_f64(), p["afloat"].as_bool().unwrap_or(true),
                                  |f| control::progress(0.5 + 0.5 * f as f32, "lightship"))?;
    let save = p["save_items"].as_bool().unwrap_or(true);
    if save {
        lightship::with_estimate(&mut doc, &est);
        doc["format"] = json!(1);
        loading::check(&doc).map_err(|e| invalid("save_items", e))?;
        loading::save(&doc)?;
    }
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::LIGHTSHIP, &lightship::text(note::LIGHTSHIP, &sc, &ls, save), &whole)?;
    }
    let drawing = if plots::on(p, "draw_table") { Some(lightship::drawing(&sc, &ls, &hull.bodies.join(", "))?) } else { None };
    Ok(json!({"structure": est, "lightship": ls, "saved": save, "drawing": drawing, "frame": hull.frame.to_json()}))
}

/// `assembly`, action role: sets the role of a component (AS-02), and the mass and centre of a mass item.
fn assembly_role(p: &Value) -> Result<Value, PluginError> {
    let component = p["component"].as_str().map(str::trim).filter(|s| !s.is_empty())
        .ok_or_else(|| invalid("component", "give the name of a component"))?;
    let role = p["role"].as_str().unwrap_or("");
    let mass = p["mass_kg"].as_f64();
    if mass.is_some_and(|m| !(m >= 0.0)) {
        return Err(invalid("mass_kg", "give a mass of 0 or more"));
    }
    assembly::set_role(component, role, mass, p["cg_mm"].as_str())
}

/// `assembly`, action weights: the lightship weight groups of an assembly, the hull from the roles (or
/// an envelope made from plates), and the floating position of the lightship.
fn assembly_weights(p: &Value) -> Result<Value, PluginError> {
    use std::collections::BTreeMap;
    let from: Vec<String> = p["envelope_from"].as_str().unwrap_or("").split(';').map(str::trim)
        .filter(|s| !s.is_empty()).map(str::to_string).collect();
    let keep = p["keep_envelope"].as_bool().unwrap_or(false);
    let cp = host::checkpoint()?;
    let plain = Frame::new([0.0; 3], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]).map_err(|e| invalid("up", e))?;
    control::progress(0.05, "components");
    let pre = assembly::read(&plain, &BTreeMap::new())?;
    let mut body_roles = BTreeMap::new();
    let mut envelope = None;
    let ext;
    let frame = if from.is_empty() {
        let hull = pre.hull_bodies();
        if hull.is_empty() {
            return Err(invalid("envelope_from", "no body has the role envelope or appendage: give the components of the plates"));
        }
        { let (f, e) = frame_box(p, &host::measure(&hull)?)?; ext = e; f }
    } else {
        let plates: Vec<String> = pre.bodies.iter()
            .filter(|b| from.contains(&b.group) || from.contains(&pre.parts[&b.component].name))
            .map(|b| b.name.clone()).collect();
        if plates.is_empty() {
            return Err(invalid("envelope_from", format!("no bodies in {}", from.join(", "))));
        }
        let (frame, e) = frame_box(p, &host::measure(&plates)?)?;
        ext = e;
        control::progress(0.15, "envelope");
        let cap = p["cap_mm"].as_f64().filter(|c| *c > 0.0);
        let env = assembly::make_envelope(&plates, &frame, cap, "Envelope")?;
        body_roles.insert(env["body"].as_str().unwrap_or("Envelope").to_string(), "envelope".to_string());
        for b in pre.bodies.iter().filter(|b| b.roles.iter().any(|r| r == "envelope")) {
            let rest: Vec<String> = b.roles.iter().filter(|r| *r != "envelope").cloned().collect();
            body_roles.insert(b.name.clone(), if rest.is_empty() { "ignore".into() } else { rest.join(",") });
        }
        envelope = Some(env);
        frame
    };
    control::progress(0.3, "weights");
    let asm = assembly::read(&frame, &body_roles)?;
    let out = asm.to_json();
    let hull = hydro::Hull { bodies: asm.hull_bodies(), frame, density: p["density"].as_f64().unwrap_or(1.025),
                             midship_x: None, lpp: None, ext };
    let total = asm.total();
    let floating = if p["afloat"].as_bool().unwrap_or(true) && host::num(&total["mass"]) > 0.0 && !hull.bodies.is_empty() {
        control::progress(0.4, "afloat");
        let g = [host::num(&total["lcg"]), host::num(&total["tcg"]), host::num(&total["vcg"])];
        Some(stab::equilibrium(&hull, host::num(&total["mass"]), g, None, true)?)
    } else {
        None
    };
    let mut out = out;
    if let Some(gm) = floating.as_ref().and_then(|f| f["gmt"].as_f64()).filter(|g| *g > 0.0) {
        let k = out["inertia"]["kxx"].as_f64().unwrap_or(f64::NAN);
        out["inertia"]["roll_period"] = json!(2.0 * std::f64::consts::PI * k / (9.81 * gm).sqrt());
    }
    let whole = host::measure(&hull.bodies)?;
    if !keep {
        host::restore(&cp, false)?;
    }
    let save = p["save_items"].as_bool().unwrap_or(false);
    if save {
        let mut doc = loading::load()?;
        assembly::with_assembly(&mut doc, &asm.groups());
        doc["format"] = json!(1);
        loading::check(&doc).map_err(|e| invalid("save_items", e))?;
        loading::save(&doc)?;
    }
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::ASSEMBLY, &assembly::text(note::ASSEMBLY, &out, floating.as_ref(), envelope.as_ref(), save), &whole)?;
    }
    let drawing = if plots::on(p, "draw_table") {
        Some(assembly::drawing(&out, floating.as_ref(), envelope.as_ref(), &hull.bodies.join(", "))?)
    } else {
        None
    };
    Ok(json!({"assembly": out, "floating": floating, "envelope": envelope, "hull": hull.bodies,
              "kept_envelope": keep && envelope.is_some(), "saved": save, "frame": hull.frame.to_json(), "drawing": drawing}))
}

/// The frame and selection fields that a run of `stab-gz` takes from another entry.
fn stab_params(p: &Value, hull: &[String], condition: &str, criteria: &Value, heels: &[f64]) -> Value {
    let mut q = json!({"hull": hull.iter().map(|b| json!({"type": "body", "name": b})).collect::<Vec<_>>(),
                       "condition": condition, "criteria": criteria, "heels": heels, "note": false});
    for k in ["forward", "up", "origin_from", "origin_x_mm", "origin_y_mm", "origin_z_mm", "density", "x_ref_mm"] {
        if !p[k].is_null() {
            q[k] = p[k].clone();
        }
    }
    q
}

/// `baseline`: save the design as a baseline (AS-08), import one (JSON text), export one to
/// the export folder, remove one, or list them.
fn baseline(p: &Value) -> Result<Value, PluginError> {
    let action = p["action"].as_str().unwrap_or("save");
    let name = match action {
        "list" => String::new(),
        _ => compare::check_name(p["name"].as_str().unwrap_or(""))?,
    };
    let base = match action {
        "save" => {
            // A user set goes into the baseline itself, as in Python.
            let criteria = match criteria::user_set(p, export_text)? {
                Some(set) => set,
                None => {
                    let c = p["criteria"].as_str().unwrap_or("is2008-2.2");
                    if !matches!(c, "is2008-2.2" | "is2008-general") {
                        return Err(invalid("criteria", "use is2008-2.2, is2008-general or file"));
                    }
                    json!(c)
                }
            };
            let (hull, _) = hull_input(p)?;
            let doc = loading::load()?;
            let names = compare::condition_names(&doc, p["conditions"].as_str().unwrap_or(""))?;
            let hs = heels(p)?;
            let mut conds = Vec::new();
            for (i, n) in names.iter().enumerate() {
                control::progress((i as f64 / names.len() as f64) as f32, &format!("condition {n}"));
                let out = stab_run(&stab_params(p, &hull.bodies, n, &criteria, &hs), Some(&doc))?;
                conds.push(compare::record(n, &out));
            }
            let mut data = doc.clone();
            for k in ["hull", "drawing_units", "remember_inputs", "format"] {
                if let Some(o) = data.as_object_mut() {
                    o.remove(k);
                }
            }
            let b = json!({"name": name, "date": compare::today(), "hull": compare::hull_signature(&hull)?,
                           "criteria": criteria, "heels": hs, "loading": data,
                           "groups": compare::groups(&doc, &hull, &names)?, "conditions": conds, "format": compare::FORMAT});
            compare::put(&b)?;
            Some(b)
        }
        "import" => {
            let text = p["data"].as_str().unwrap_or("").trim();
            let mut b: Value = serde_json::from_str(text).map_err(|e| invalid("data", format!("not JSON: {e}")))?;
            compare::check(&b)?;
            b["name"] = json!(name);
            compare::put(&b)?;
            Some(b)
        }
        "export" => {
            let b = compare::get(&name)?;
            let file = export::stem(&json!({"name": p["file"]}), &format!("baseline-{}", name.replace(|c: char| !c.is_ascii_alphanumeric() && c != '-', "_")))
                .map_err(|_| invalid("file", "use at most 64 letters, digits, - and _ for the file name"))?;
            export::write(&format!("{file}.json"), serde_json::to_string_pretty(&b).unwrap_or_default().as_bytes())?;
            return Ok(json!({"done": "exported", "file": format!("{file}.json"), "baseline": b}));
        }
        "remove" => {
            let done = compare::remove(&name)?;
            return Ok(json!({"done": if done { "removed" } else { "none" }, "baselines": compare::names()?}));
        }
        "list" => None,
        _ => return Err(invalid("action", "use save, import, export, remove or list")),
    };
    let all = compare::names()?;
    if p["note"].as_bool().unwrap_or(true) {
        let text = match &base {
            Some(b) => compare::baseline_text(note::BASELINE, b, &all),
            None => format!("{}s in the design: {}", note::BASELINE, if all.is_empty() { "none".into() } else { all.join(", ") }),
        };
        show_note(note::BASELINE, &text, &all_bodies()?)?;
    }
    Ok(json!({"done": action, "baseline": base, "baselines": all}))
}

/// `baseline`, action compare: compare the assembly with a baseline (AS-09).
fn baseline_compare(p: &Value) -> Result<Value, PluginError> {
    use std::collections::BTreeMap;
    let base = compare::get(p["baseline"].as_str().unwrap_or(""))?;
    let limits = (
        p["mass_pct"].as_f64().unwrap_or(compare::LIMITS.0),
        p["draft_mm"].as_f64().map(|d| d * 1e-3).unwrap_or(compare::LIMITS.1),
        p["gmt_pct"].as_f64().unwrap_or(compare::LIMITS.2),
    );
    if !(limits.0 >= 0.0 && limits.1 >= 0.0 && limits.2 >= 0.0) {
        return Err(invalid("mass_pct", "give limits of 0 or more"));
    }
    let from: Vec<String> = p["envelope_from"].as_str().unwrap_or("").split(';').map(str::trim)
        .filter(|s| !s.is_empty()).map(str::to_string).collect();
    let cp = host::checkpoint()?;
    let plain = Frame::new([0.0; 3], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]).map_err(|e| invalid("up", e))?;
    control::progress(0.02, "components");
    let pre = assembly::read(&plain, &BTreeMap::new())?;
    let mut body_roles = BTreeMap::new();
    let ext;
    let frame = if from.is_empty() {
        let hull = pre.hull_bodies();
        if hull.is_empty() {
            return Err(invalid("envelope_from", "no body has the role envelope or appendage: give the components of the plates"));
        }
        { let (f, e) = frame_box(p, &host::measure(&hull)?)?; ext = e; f }
    } else {
        let plates: Vec<String> = pre.bodies.iter()
            .filter(|b| from.contains(&b.group) || from.contains(&pre.parts[&b.component].name))
            .map(|b| b.name.clone()).collect();
        if plates.is_empty() {
            return Err(invalid("envelope_from", format!("no bodies in {}", from.join(", "))));
        }
        let (frame, e) = frame_box(p, &host::measure(&plates)?)?;
        ext = e;
        control::progress(0.05, "envelope");
        let env = assembly::make_envelope(&plates, &frame, p["cap_mm"].as_f64().filter(|c| *c > 0.0), "Envelope")?;
        body_roles.insert(env["body"].as_str().unwrap_or("Envelope").to_string(), "envelope".to_string());
        for b in pre.bodies.iter().filter(|b| b.roles.iter().any(|r| r == "envelope")) {
            let rest: Vec<String> = b.roles.iter().filter(|r| *r != "envelope").cloned().collect();
            body_roles.insert(b.name.clone(), if rest.is_empty() { "ignore".into() } else { rest.join(",") });
        }
        frame
    };
    let asm = assembly::read(&frame, &body_roles)?;
    let groups = asm.groups();
    let hull = hydro::Hull { bodies: asm.hull_bodies(), frame, density: p["density"].as_f64().unwrap_or(1.025),
                             midship_x: None, lpp: None, ext };
    let (data, _, missing) = compare::assembly_loading(&base, &groups);
    let hs: Vec<f64> = base["heels"].as_array().into_iter().flatten().filter_map(Value::as_f64).collect();
    let criteria = if base["criteria"].is_null() { json!("is2008-2.2") } else { base["criteria"].clone() };
    let names: Vec<String> = base["conditions"].as_array().into_iter().flatten()
        .filter_map(|c| c["name"].as_str().map(str::to_string)).collect();
    let mut now = Vec::new();
    for (i, n) in names.iter().enumerate() {
        control::progress((0.1 + 0.9 * i as f64 / names.len().max(1) as f64) as f32, &format!("condition {n}"));
        let out = stab_run(&stab_params(p, &hull.bodies, n, &criteria, &hs), Some(&data))?;
        now.push(compare::record(n, &out));
    }
    let sig = compare::hull_signature(&hull)?;
    let whole = host::measure(&hull.bodies)?;
    host::restore(&cp, false)?;
    let c = compare::compare(&base, &groups, &now, &sig, limits, &missing);
    let mut files = Vec::new();
    if p["write_report"].as_bool().unwrap_or(false) {
        let stem = format!("compare-{}", base["name"].as_str().unwrap_or("baseline")
                           .replace(|c: char| !c.is_ascii_alphanumeric() && c != '-', "_"));
        export::write(&format!("{stem}.md"), compare::report(&c).as_bytes())?;
        export::write(&format!("{stem}.json"), serde_json::to_string_pretty(&c).unwrap_or_default().as_bytes())?;
        files = vec![format!("{stem}.md"), format!("{stem}.json")];
    }
    if p["note"].as_bool().unwrap_or(true) {
        show_note(note::COMPARE, &compare::note_text(note::COMPARE, &c), &whole)?;
    }
    let drawing = if plots::on(p, "draw_table") { Some(compare::drawing(&c)?) } else { None };
    Ok(json!({"compare": c, "conditions": now, "hull": hull.bodies, "files": files, "frame": hull.frame.to_json(),
              "drawing": drawing}))
}

/// All the bodies of the design, for the place of a note.
fn all_bodies() -> Result<Vec<host::Body>, PluginError> {
    let r = host::call("inspect.measure", json!({}))?;
    Ok(r["bodies"].as_array().into_iter().flatten().map(|b| host::Body {
        name: b["name"].as_str().unwrap_or_default().to_string(),
        volume: host::num(&b["volume_mm3"]), area: host::num(&b["area_mm2"]),
        center: host::v3(&b["center_of_mass"]), lo: host::v3(&b["bbox"]["min"]), hi: host::v3(&b["bbox"]["max"]),
    }).collect())
}

// -- inputs ---------------------------------------------------------------------------------

/// The hull (bodies, frame, density, midship, Lpp) and its bodies as measured.
fn hull_input(p: &Value) -> Result<(hydro::Hull, Vec<host::Body>), PluginError> {
    let bodies = hull_bodies(p)?;
    let whole = host::measure(&bodies)?;
    let (frame, ext) = frame_box(p, &whole)?;
    let density = p["density"].as_f64().unwrap_or(1.025);
    if !(0.5..=2.0).contains(&density) {
        return Err(invalid("density", "give a density from 0.5 to 2.0 t/m³"));
    }
    let hull = hydro::Hull {
        bodies,
        frame,
        density,
        midship_x: p["midship_mm"].as_f64(),
        lpp: p["lpp_mm"].as_f64().filter(|l| *l > 0.0),
        ext,
    };
    Ok((hull, whole))
}

/// Puts a note at the top of the hull's box.
fn show_note(title: &str, text: &str, whole: &[host::Body]) -> Result<(), PluginError> {
    if whole.is_empty() {
        return note::show(title, text, [0.0; 3], [0.0; 3]);
    }
    let lo = whole.iter().fold([f64::INFINITY; 3], |a, b| [a[0].min(b.lo[0]), a[1].min(b.lo[1]), a[2].min(b.lo[2])]);
    let hi = whole.iter().fold([f64::NEG_INFINITY; 3], |a, b| [a[0].max(b.hi[0]), a[1].max(b.hi[1]), a[2].max(b.hi[2])]);
    note::show(title, text, lo, hi)
}

/// Heels (degrees) from 0 to `heel_max_deg` in steps of `heel_step_deg`.
fn heels(p: &Value) -> Result<Vec<f64>, PluginError> {
    // A list (from a baseline) as it is.
    if let Some(list) = p["heels"].as_array() {
        let hs: Vec<f64> = list.iter().filter_map(Value::as_f64).collect();
        if hs.len() < 2 || hs.len() != list.len() || hs.windows(2).any(|w| w[1] <= w[0]) {
            return Err(invalid("heels", "give two or more heels, in increasing order"));
        }
        return Ok(hs);
    }
    let max = p["heel_max_deg"].as_f64().unwrap_or(80.0);
    let step = p["heel_step_deg"].as_f64().unwrap_or(5.0);
    if !(step > 0.0 && step <= max && max <= 180.0) {
        return Err(invalid("heel_step_deg", "give a step above 0° and a last heel to 180°"));
    }
    let n = (max / step + 1e-9).floor() as usize;
    let mut out: Vec<f64> = (0..=n).map(|i| i as f64 * step).collect();
    if max - out[n] > 1e-9 {
        out.push(max);
    }
    Ok(out)
}

/// Downflooding points in the ship frame (m), as text: `name x y z`, separated by `;`. A point
/// without a name gets one ("point 1"). An array of `{"name", "x_m", "y_m", "z_m"}` also works.
fn flooding_points(p: &Value) -> Result<Vec<(String, V3)>, PluginError> {
    let mut out = Vec::new();
    if let Some(list) = p["flooding"].as_array() {
        for (i, q) in list.iter().enumerate() {
            let c = |k: &str| q[k].as_f64().ok_or_else(|| invalid("flooding", format!("point {} needs {k}", i + 1)));
            let name = q["name"].as_str().filter(|s| !s.is_empty()).map(str::to_string).unwrap_or(format!("point {}", i + 1));
            out.push((name, [c("x_m")?, c("y_m")?, c("z_m")?]));
        }
        return Ok(out);
    }
    for (i, item) in p["flooding"].as_str().unwrap_or("").split(';').map(str::trim).filter(|s| !s.is_empty()).enumerate() {
        let words: Vec<&str> = item.split_whitespace().collect();
        let nums: Vec<f64> = words.iter().rev().take(3).rev().filter_map(|w| w.replace(',', ".").parse().ok()).collect();
        if words.len() < 3 || nums.len() != 3 {
            return Err(invalid("flooding", format!("give each point as: name x y z (m); `{item}` is not like that")));
        }
        let name = words[..words.len() - 3].join(" ");
        let name = if name.is_empty() { format!("point {}", i + 1) } else { name };
        out.push((name, [nums[0], nums[1], nums[2]]));
    }
    Ok(out)
}

/// The hull from a body selection field: `[{"type": "body", "name": "Hull"}, ...]`.
fn hull_bodies(p: &Value) -> Result<Vec<String>, PluginError> {
    let out: Vec<String> = p["hull"].as_array().into_iter().flatten()
        .filter_map(|b| b["name"].as_str().map(str::to_string)).collect();
    if out.is_empty() {
        // An assembly: the bodies with the role envelope or appendage (AS-03).
        let plain = Frame::new([0.0; 3], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]).map_err(|e| invalid("up", e))?;
        let asm = assembly::read(&plain, &Default::default())?;
        let hull = asm.hull_bodies();
        if hull.is_empty() {
            return Err(invalid("hull", "pick the hull body, or give a component the role envelope"));
        }
        return Ok(hull);
    }
    Ok(out)
}

/// The ship frame from `forward`, `up` and `origin_from` (src/extents.rs), and the analysis box. `forward: "auto"` takes the longer
/// horizontal side of the hull's bounding box, + end forward.
fn frame_box(p: &Value, whole: &[host::Body]) -> Result<(Frame, extents::Box3), PluginError> {
    let up = frame::axis(p["up"].as_str().unwrap_or("+Z")).ok_or_else(|| invalid("up", "use +X, -X, +Y, -Y, +Z or -Z"))?;
    let fwd_name = p["forward"].as_str().unwrap_or("auto");
    let fwd = if fwd_name == "auto" {
        let size = |k: usize| whole.iter().map(|b| b.hi[k]).fold(f64::NEG_INFINITY, f64::max)
            - whole.iter().map(|b| b.lo[k]).fold(f64::INFINITY, f64::min);
        let k_up = (0..3).find(|&k| up[k] != 0.0).unwrap_or(2);
        let (a, b) = match k_up { 0 => (1, 2), 1 => (0, 2), _ => (0, 1) };
        let k = if size(a) >= size(b) { a } else { b };
        let mut v = [0.0; 3];
        v[k] = 1.0;
        v
    } else {
        frame::axis(fwd_name).ok_or_else(|| invalid("forward", "use auto, +X, -X, +Y, -Y, +Z or -Z"))?
    };
    extents::resolve(p, fwd, up, whole)
}

/// `count` drafts (mm above the baseline) in equal steps. With `draft_basis` "length" (the
/// default) they go from `first_mm` to `last_mm`. With "percent" they go from `first_pct` to
/// `last_pct` of the height `z` of the analysis box (mm above the baseline; src/extents.rs):
/// with the model's extents, 0 % is the lowest point of the hull bodies (the keel) and 100 % is
/// their highest point.
fn drafts(p: &Value, z: (f64, f64)) -> Result<Vec<f64>, PluginError> {
    let n = p["count"].as_u64().unwrap_or(1).clamp(1, 200) as usize;
    let steps = |first: f64, last: f64| -> Vec<f64> {
        (0..n).map(|i| if n == 1 { first } else { first + (last - first) * i as f64 / (n - 1) as f64 }).collect()
    };
    match p["draft_basis"].as_str().unwrap_or("length") {
        "length" => {
            let first = p["first_mm"].as_f64().ok_or_else(|| invalid("first_mm", "give the first draft"))?;
            let last = p["last_mm"].as_f64().unwrap_or(first);
            Ok(steps(first, last))
        }
        "percent" => {
            let first = p["first_pct"].as_f64().ok_or_else(|| invalid("first_pct", "give the first draft in %"))?;
            let last = p["last_pct"].as_f64().unwrap_or(first);
            for (field, v) in [("first_pct", first), ("last_pct", last)] {
                if !(0.0 < v && v < 100.0) {
                    return Err(invalid(field, format!(
                        "give a percent more than 0 and less than 100, not {v}: at 0 % (the keel) and 100 % (the top) \
                         the hull has no waterplane")));
                }
            }
            Ok(steps(first, last).into_iter().map(|pct| pct_draft(pct, z)).collect())
        }
        other => Err(invalid("draft_basis", format!("use length or percent, not `{other}`"))),
    }
}

/// The draft (mm above the baseline) at `pct` % of the hull height `z` (mm above the baseline).
pub fn pct_draft(pct: f64, z: (f64, f64)) -> f64 {
    z.0 + pct / 100.0 * (z.1 - z.0)
}


impl exports::craft::plugin::dialog_provider::Guest for Plugin {
    fn update_fields(entry: String, values: String) -> Result<String, PluginError> {
        dialog::update_fields(&entry, &values)
    }
}

marinekit_host::export!(Plugin with_types_in marinekit_host);
