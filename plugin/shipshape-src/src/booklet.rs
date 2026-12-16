//! The stability booklet (spec SB-01, step B1): one PDF with a cover sheet (particulars, a
//! summary of the conditions, the instructions to the master), the hydrostatic table, the KN
//! table, the tank tables, the loading conditions, one sheet for each condition (GZ curve and
//! criteria) and, when asked, the damage cases. Each sheet is the drawing of its own entry, made
//! on a sheet of one booklet drawing (`draw::book_begin`); the drawing is then written as a PDF
//! to the plugin's export folder.

use serde_json::{Value, json};

use crate::draw::{self, Art, CAP, CAP_SMALL, Rect, table};
use crate::host::{self, call, num};
use crate::hydro::Hull;
use crate::units::{self, Q};
use crate::{PluginError, control, export, invalid, loading, pdf, plots};

/// The name of the booklet drawing.
pub const BOOKLET: &str = "Shipshape stability booklet";

const MASTER: [&str; 8] = [
    "Instructions to the master",
    "1. Load the ship only as one of the conditions in this booklet, or calculate the new condition before you sail.",
    "2. Before you sail, make sure that the condition agrees with the criteria. Keep the KG below the value of the condition.",
    "3. Keep the number of slack tanks to a minimum. The free surface correction of each condition is in its KG.",
    "4. Close all the openings that can let water in before you sail, and keep them closed at sea.",
    "5. Do not put deck cargo, ice or water on deck that is not in the condition.",
    "6. In bad weather, decrease speed or change course to decrease the motions of the ship.",
    "This booklet supports design work. It is not approved by an administration and it is not from approved software.",
];

/// The parameters of an entry, from the booklet's: the hull and the frame, with `extra`.
fn sub(p: &Value, extra: Value) -> Value {
    let mut q = json!({});
    for k in ["hull", "density", "forward", "up", "origin_from", "origin_x_mm", "origin_y_mm", "origin_z_mm", "x_ref_mm", "lpp_mm",
              "midship_mm"] {
        if !p[k].is_null() {
            q[k] = p[k].clone();
        }
    }
    q["note"] = json!(false);
    for (k, v) in extra.as_object().into_iter().flatten() {
        q[k] = v.clone();
    }
    q
}

/// Makes the booklet and writes the PDF. `p` holds the fields of `loading-report`.
pub fn make(p: &Value, hull: &Hull) -> Result<Value, PluginError> {
    let doc = loading::load()?;
    let names: Vec<String> = doc["conditions"].as_array().into_iter().flatten()
        .filter_map(|c| c["name"].as_str().map(String::from)).collect();
    if names.is_empty() {
        return Err(invalid("booklet", "the booklet needs loading conditions: add one with Loading condition"));
    }
    let criteria = p["criteria"].as_str().unwrap_or("is2008-2.2");
    let stem = export::stem(p, "stability-booklet")?;
    let label = hull.bodies.join(", ");
    let result = (|| -> Result<Value, PluginError> {
        // The stability of each condition first: the drafts and displacements set the ranges of
        // the hydrostatic and KN tables.
        let mut stab = Vec::new();
        for (i, n) in names.iter().enumerate() {
            control::progress(0.6 * i as f32 / names.len() as f32, &format!("stability: {n}"));
            stab.push(crate::stab_run(&sub(p, json!({"condition": n, "criteria": criteria})), None)?);
        }
        let drafts: Vec<f64> = stab.iter().map(|s| num(&s["equilibrium"]["draft"])).collect();
        let disps: Vec<f64> = stab.iter().map(|s| num(&s["curve"]["displacement"])).collect();
        let lo = |v: &[f64]| v.iter().copied().fold(f64::INFINITY, f64::min);
        let hi = |v: &[f64]| v.iter().copied().fold(f64::NEG_INFINITY, f64::max);

        let (dr, cover) = draw::book_begin(BOOKLET)?;
        let mut parts = vec!["Cover and particulars".to_string()];
        control::progress(0.6, "hydrostatics");
        let (t0, t1) = (0.6 * lo(&drafts), 1.15 * hi(&drafts));
        let hydro = crate::hydro_table(&sub(p, json!({"first_mm": t0 * 1e3, "last_mm": t1 * 1e3, "count": 12,
                                                     "draw_curves": true, "draw_table": true})))?;
        parts.push("Hydrostatic table".into());
        control::progress(0.7, "KN table");
        crate::kn_table(&sub(p, json!({"first_t": 0.8 * lo(&disps), "last_t": 1.1 * hi(&disps), "count": 5,
                                       "heel_max_deg": 80, "heel_step_deg": 10, "draw_kn": true, "draw_table": true})))?;
        parts.push("KN table".into());
        if doc["tanks"].as_array().is_some_and(|t| !t.is_empty()) {
            control::progress(0.75, "tank tables");
            crate::tank_table(&sub(p, json!({"steps": 10, "draw_table": true})))?;
            parts.push("Tank tables".into());
        }
        let conds: Vec<Value> = names.iter().map(|n| loading::evaluate(&doc, hull, n)).collect::<Result<_, _>>()?;
        plots::loading(&json!({"draw_table": true}), &json!({"conditions": conds}), &label)?;
        parts.push("Loading conditions".into());
        for (n, s) in names.iter().zip(&stab) {
            plots::stab(&json!({"draw_gz": true, "draw_gz_table": true, "draw_criteria": true}), s,
                        &format!("{label}, condition {n}"))?;
            parts.push(format!("Condition {n}"));
        }
        let mut damage = Vec::new();
        if p["booklet_damage"].as_bool().unwrap_or(false) {
            let cases: Vec<String> = doc["damage_cases"].as_array().into_iter().flatten()
                .filter_map(|c| c["name"].as_str().map(String::from)).collect();
            // The deepest condition: the one with the largest displacement.
            let k = (0..disps.len()).max_by(|a, b| disps[*a].total_cmp(&disps[*b])).unwrap();
            for (i, c) in cases.iter().enumerate() {
                control::progress(0.8 + 0.15 * i as f32 / cases.len().max(1) as f32, &format!("damage: {c}"));
                damage.push(crate::damage_stability(&sub(p, json!({"condition": names[k], "case": c,
                                                                  "heel_max_deg": 40, "heel_step_deg": 5})))?);
            }
            if !damage.is_empty() {
                damage_sheet(&damage, &label)?;
                parts.push("Damage cases".into());
            }
        }
        // EL4: the battery items, with their mass and centre, for the cover sheet.
        let mut battery = Vec::new();
        for it in loading::battery_items(&doc, None) {
            let (m, c) = loading::item_mass(hull, &it)?;
            battery.push(json!({"name": it["name"], "mass": m, "lcg": c[0], "vcg": c[2],
                                "chemistry": it["chemistry"], "energy_kwh": it["energy_kwh"]}));
        }
        let standards = p["standards"].as_str().map(str::trim).unwrap_or("");
        cover_sheet(&cover, hull, &label, &names, &stab, &damage, &parts, &hydro, &battery, standards)?;
        let summary: Vec<Value> = names.iter().zip(&stab).map(|(n, s)| json!({
            "condition": n, "displacement": s["curve"]["displacement"], "draft": s["equilibrium"]["draft"],
            "trim": s["equilibrium"]["trim"], "kg_fluid": s["curve"]["kg"], "gmt": s["equilibrium"]["gmt"],
            "passed": s["assessment"]["passed"]})).collect();
        let damage_summary: Vec<Value> = damage.iter().map(|d| json!({
            "case": d["case"], "condition": d["condition"]["name"], "draft": d["floating"]["draft"],
            "heel": d["floating"]["heel"], "passed": d["criteria"]["passed"]})).collect();
        let mut res = json!({"drawing": dr, "parts": parts, "conditions": summary, "damage": damage_summary});
        if !battery.is_empty() {
            res["battery"] = json!(battery);
        }
        if !standards.is_empty() {
            res["standards"] = json!(standards);
        }
        Ok(res)
    })();
    let (sheets, texts) = draw::book_end();
    let mut out = result?;
    // The PDF: each sheet as SVG text with its texts taken off (a sheet's text outlines can be
    // more than the 1 MiB of a command result), then as a page with the texts as PDF text.
    let mut pages = Vec::new();
    let mut glyphs = pdf::Glyphs::default();
    for (i, sh) in sheets.iter().enumerate() {
        control::progress(0.95 + 0.05 * i as f32 / sheets.len() as f32, "PDF");
        let mine: Vec<&draw::BookText> = texts.iter().filter(|t| t.sheet == *sh).collect();
        for t in &mine {
            call("drawing.symbol.placed.delete", json!({"placement": t.placement}))?;
        }
        let r = call("drawing.export", json!({"sheet": sh, "format": "svg"}));
        for t in &mine {
            call("drawing.symbol.place", json!({"symbol": t.symbol, "anchor": {"sheet": sh}, "at": [0.0, 0.0]}))?;
        }
        let r = r?;
        let svg = r["svg"].as_str().ok_or_else(|| PluginError::Trap("drawing.export gave no SVG".into()))?;
        let pieces: Vec<Value> = mine.iter().flat_map(|t| t.pieces.iter().cloned()).collect();
        pages.push(pdf::page(svg, &mut glyphs, &pieces).map_err(|e| PluginError::Trap(format!("sheet {}: {e}", i + 1)))?);
    }
    let bytes = pdf::document(&pages, &glyphs, &format!("Stability booklet: {label}"));
    let path = format!("{stem}.pdf");
    let write = p["write_files"].as_bool().unwrap_or(true);
    if write {
        export::write(&path, &bytes)?;
    }
    out["file"] = json!(path);
    out["written"] = json!(write);
    out["pages"] = json!(pages.len());
    out["bytes"] = json!(bytes.len());
    out["sheets"] = json!(sheets);
    Ok(out)
}

/// The first sheet: the particulars, a summary of each condition and of each damage case, the
/// contents and the instructions to the master.
#[allow(clippy::too_many_arguments)]
fn cover_sheet(sheet: &Value, hull: &Hull, label: &str, names: &[String], stab: &[Value], damage: &[Value],
               parts: &[String], hydro: &Value, battery: &[Value], standards: &str) -> Result<(), PluginError> {
    let u = units::load()?;
    let whole = host::measure(&hull.bodies)?;
    let fr = hull.frame;
    let ext = |k: usize| whole.iter().map(|b| fr.extent(b.lo, b.hi, k))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let size = |k: usize| { let (a, b) = ext(k); (b - a) * 1e-3 };
    let mut art = Art::default();
    art.text([18.0, 270.0], &format!("Stability booklet: {label}"), 7.0, "left");
    let l = |v: f64| u.with(v, Q::Len, 2);
    let mut y = 258.0;
    for line in [
        format!("Length overall {}, breadth {}, depth (keel to the highest point) {}.", l(size(0)), l(size(1)), l(size(2))),
        format!("Density of the water {}. Lengths in the ship frame: x forward from the aft end, z up from the baseline.",
                u.with(hull.density, Q::Density, 3)),
        format!("Hydrostatics: {} drafts. Criteria: {}.", hydro["rows"].as_array().map_or(0, Vec::len),
                stab.first().and_then(|s| s["assessment"]["set_name"].as_str()).unwrap_or("none")),
    ].into_iter().chain((!standards.is_empty()).then(|| format!("Battery installation standards (as given; not checked): {standards}."))) {
        art.text([18.0, y], &line, CAP, "left");
        y -= 5.0;
    }
    let cell = |v: &Value, q: Q, dp| u.cell(v, q, dp);
    let verdict = |a: &Value| match a["passed"].as_bool() { Some(true) => "PASS", Some(false) => "FAIL", None => "-" }.to_string();
    let used = table(&mut art, Rect { x: 18.0, y: 140.0, w: 250.0, h: 100.0 }, "Loading conditions", &[
        ("Condition".into(), names.to_vec()),
        (u.head("Δ", Q::Mass), stab.iter().map(|s| cell(&s["curve"]["displacement"], Q::Mass, 2)).collect()),
        (u.head("T", Q::Len), stab.iter().map(|s| cell(&s["equilibrium"]["draft"], Q::Len, 3)).collect()),
        (u.head("Trim", Q::Len), stab.iter().map(|s| cell(&s["equilibrium"]["trim"], Q::Len, 3)).collect()),
        (u.head("KG fluid", Q::Len), stab.iter().map(|s| cell(&s["curve"]["kg"], Q::Len, 3)).collect()),
        (u.head("GMt", Q::Len), stab.iter().map(|s| cell(&s["equilibrium"]["gmt"], Q::Len, 3)).collect()),
        ("Criteria".into(), stab.iter().map(|s| verdict(&s["assessment"])).collect()),
    ]);
    let mut top = 140.0 - used.max(0.0) - 6.0;
    if !damage.is_empty() {
        let used = table(&mut art, Rect { x: 18.0, y: 14.0, w: 250.0, h: top - 14.0 }, "Damage cases", &[
            ("Case".into(), damage.iter().map(|d| d["case"].as_str().unwrap_or_default().to_string()).collect()),
            ("Condition".into(), damage.iter().map(|d| d["condition"]["name"].as_str().unwrap_or_default().to_string()).collect()),
            (u.head("T", Q::Len), damage.iter().map(|d| cell(&d["floating"]["draft"], Q::Len, 3)).collect()),
            ("Heel (°)".into(), damage.iter().map(|d| draw::cell(&d["floating"]["heel"], 2)).collect()),
            ("Criteria".into(), damage.iter().map(|d| verdict(&d["criteria"])).collect()),
        ]);
        top -= used + 6.0;
    }
    if !battery.is_empty() && top > 30.0 {
        let txt = |k: &str| battery.iter().map(|b| b[k].as_str().unwrap_or("-").to_string()).collect::<Vec<_>>();
        let used = table(&mut art, Rect { x: 18.0, y: 14.0, w: 250.0, h: top - 14.0 }, "Battery items", &[
            ("Item".into(), txt("name")),
            (u.head("Mass", Q::Mass), battery.iter().map(|b| cell(&b["mass"], Q::Mass, 3)).collect()),
            (u.head("LCG", Q::Len), battery.iter().map(|b| cell(&b["lcg"], Q::Len, 3)).collect()),
            (u.head("VCG", Q::Len), battery.iter().map(|b| cell(&b["vcg"], Q::Len, 3)).collect()),
            ("Chemistry".into(), txt("chemistry")),
            ("Energy (kWh)".into(), battery.iter().map(|b| if b["energy_kwh"].is_number() { draw::cell(&b["energy_kwh"], 1) } else { "-".into() }).collect()),
        ]);
        top -= used + 6.0;
    }
    let _ = top;
    let mut y = 240.0;
    art.text([280.0, y], "Contents", CAP, "left");
    for (i, s) in parts.iter().enumerate() {
        y -= 4.5;
        art.text([280.0, y], &format!("Sheet {}: {s}", i + 1), CAP_SMALL, "left");
    }
    y -= 9.0;
    for (i, line) in MASTER.iter().enumerate() {
        let lines = wrap(line, 62);
        for (j, l) in lines.iter().enumerate() {
            art.text([if i == 0 || j == 0 { 280.0 } else { 284.0 }, y], l, if i == 0 { CAP } else { CAP_SMALL }, "left");
            y -= 4.0;
        }
        y -= 1.0;
    }
    draw::place(BOOKLET, sheet, art)?;
    Ok(())
}

/// The damage cases: for each case the equilibrium and the checks.
fn damage_sheet(damage: &[Value], label: &str) -> Result<(), PluginError> {
    let u = units::load()?;
    let mut art = Art::default();
    let n = damage.len();
    let slots = draw::panels(n.min(3));
    for (i, d) in damage.iter().take(3).enumerate() {
        let r = slots[i];
        let a = &d["criteria"];
        let checks = a["checks"].as_array().cloned().unwrap_or_default();
        let txt = |k: &str| checks.iter().map(|x| x[k].as_str().unwrap_or_default().to_string()).collect::<Vec<_>>();
        let res = checks.iter().map(|x| if x["passed"].as_bool() == Some(true) { "pass".into() } else { "FAIL".into() }).collect();
        let fl = &d["floating"];
        table(&mut art, r, &format!("{}: T {}, heel {:.2}°, {} {}", d["case"].as_str().unwrap_or_default(),
                                    u.with(num(&fl["draft"]), Q::Len, 3), num(&fl["heel"]),
                                    a["set_name"].as_str().unwrap_or_default(),
                                    if a["passed"].as_bool() == Some(true) { "PASS" } else { "FAIL" }), &[
            ("Item".into(), txt("id")), ("Criterion".into(), txt("text")), ("Value".into(), draw::col(&checks, "value", 3)),
            ("Limit".into(), draw::col(&checks, "limit", 3)), ("Unit".into(), txt("unit")), ("Result".into(), res),
        ]);
    }
    let mut title = format!("Damaged stability: {label}. Lost buoyancy. Condition {}.",
                            damage[0]["condition"]["name"].as_str().unwrap_or_default());
    if n > 3 {
        title.push_str(&format!(" The first 3 of {n} cases; the cover sheet lists all."));
    }
    draw::publish("Shipshape damage cases", &title, art)?;
    Ok(())
}

/// Words in lines of `width` characters at most.
fn wrap(text: &str, width: usize) -> Vec<String> {
    let mut out = vec![String::new()];
    for w in text.split_whitespace() {
        let last = out.last_mut().unwrap();
        if !last.is_empty() && last.chars().count() + 1 + w.chars().count() > width {
            out.push(w.to_string());
        } else {
            if !last.is_empty() {
                last.push(' ');
            }
            last.push_str(w);
        }
    }
    out
}
