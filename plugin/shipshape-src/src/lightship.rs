//! An early estimate of the lightship weight and its centre of gravity (KG): a port of
//! `shipshape.lightship`.
//!
//! The structure comes from the hull itself: the area and the centre of each part of the
//! plating are read from the B-rep, and `mass = area x thickness x density`. Machinery, outfit
//! and all other weights are weight items of the group `lightship` in the loading data.

use serde_json::{Value, json};

use crate::draw::{self, Art, Rect, table};
use crate::frame::{V3, dot, scale};
use crate::host::{self, num};
use crate::hydro::{self, Hull, ON_PLANE};
use crate::{PluginError, invalid, stab};

/// The names of the estimate's weight items start with this. A new estimate replaces them.
pub const PREFIX: &str = "Estimate: ";
/// The loading condition that the estimate makes.
pub const CONDITION: &str = "Lightship (estimate)";
/// The name of the drawing.
pub const DRAWING: &str = "Shipshape lightship";

/// A flat face is deck (or transom) when its normal is within about 30° of up (or aft).
const FACING: f64 = 0.87;
/// The transom is at the aft end: within this fraction of the hull length from it.
const AFT_END: f64 = 0.1;

/// The plating and the allowances of the estimate. Thicknesses in mm; positions in m.
pub struct Scantlings {
    pub density: f64,
    pub shell: f64,
    pub deck: f64,
    pub transom: f64,
    pub bulkhead: f64,
    pub bulkheads: Vec<f64>,
    pub inner_deck: f64,
    pub inner_decks: Vec<f64>,
    pub house_bodies: Vec<String>,
    pub house: f64,
    pub framing: f64,
    pub margin: f64,
}

/// Numbers in a text field, with spaces or `;` between.
fn numbers(p: &Value, field: &str) -> Result<Vec<f64>, PluginError> {
    let mut out = Vec::new();
    for word in p[field].as_str().unwrap_or("").split(|c: char| c.is_whitespace() || c == ';').filter(|s| !s.is_empty()) {
        out.push(word.replace(',', ".").parse::<f64>().map_err(|_| invalid(field, format!("`{word}` is not a number")))?);
    }
    Ok(out)
}

impl Scantlings {
    /// From the form: thicknesses in mm, allowances in percent.
    pub fn read(p: &Value) -> Result<Scantlings, PluginError> {
        let positive = |field: &str, default: f64| -> Result<f64, PluginError> {
            let v = p[field].as_f64().unwrap_or(default);
            if v > 0.0 { Ok(v) } else { Err(invalid(field, "give a value above 0")) }
        };
        // 0 or blank: the same as the shell (transom) or the deck (inner decks).
        let or = |field: &str, other: f64| p[field].as_f64().filter(|v| *v > 0.0).unwrap_or(other);
        let shell = positive("shell_mm", 7.0)?;
        let deck = positive("deck_mm", 6.0)?;
        let framing = p["framing_percent"].as_f64().unwrap_or(40.0);
        if !(0.0..=300.0).contains(&framing) {
            return Err(invalid("framing_percent", "give 0 % to 300 % of the plating mass"));
        }
        let margin = p["margin_percent"].as_f64().unwrap_or(5.0);
        if !(0.0..=100.0).contains(&margin) {
            return Err(invalid("margin_percent", "give 0 % to 100 % of the structure mass"));
        }
        Ok(Scantlings {
            density: positive("material_density_t_m3", 7.85)?,
            shell, deck,
            transom: or("transom_mm", shell),
            bulkhead: positive("bulkhead_mm", 5.0)?,
            bulkheads: numbers(p, "bulkheads")?,
            inner_deck: or("inner_deck_mm", deck),
            inner_decks: numbers(p, "inner_decks")?,
            house_bodies: p["house"].as_array().into_iter().flatten()
                .filter_map(|b| b["name"].as_str().map(str::to_string)).collect(),
            house: positive("house_mm", 4.0)?,
            framing: framing / 100.0,
            margin: margin / 100.0,
        })
    }
}

/// Area and first moment (mm², ship frame mm) of one kind of plating.
struct Plating {
    name: &'static str,
    thickness: f64,
    area: f64,
    moment: V3,
}

impl Plating {
    fn new(name: &'static str, thickness: f64) -> Plating {
        Plating { name, thickness, area: 0.0, moment: [0.0; 3] }
    }

    fn add(&mut self, area: f64, c: V3) {
        self.area += area;
        for k in 0..3 {
            self.moment[k] += area * c[k];
        }
    }

    fn group(&self, density: f64) -> Option<Value> {
        if self.area <= 0.0 {
            return None;
        }
        let c = scale(self.moment, 1e-3 / self.area);
        let area = self.area * 1e-6;
        Some(json!({"name": self.name, "mass": area * self.thickness / 1000.0 * density,
                    "lcg": c[0], "tcg": c[1], "vcg": c[2], "area": area, "thickness": self.thickness}))
    }
}

/// The sum of the masses and their common centre.
fn centre(lines: &[Value]) -> (f64, V3) {
    let mass: f64 = lines.iter().map(|l| num(&l["mass"])).sum();
    if !(mass > 0.0) {
        return (0.0, [0.0; 3]);
    }
    let m = |k: &str| lines.iter().map(|l| num(&l["mass"]) * num(&l[k])).sum::<f64>() / mass;
    (mass, [m("lcg"), m("tcg"), m("vcg")])
}

/// The structure estimate: `groups`, `plating`, `mass`, `lcg`, `tcg`, `vcg` (the keys of
/// `lightship.Estimate`). Leaves the design as it found it.
pub fn estimate(hull: &Hull, sc: &Scantlings, mut progress: impl FnMut(f64)) -> Result<Value, PluginError> {
    let fr = hull.frame;
    let whole = host::measure(&hull.bodies)?;
    let span = |k: usize| whole.iter().map(|b| fr.extent(b.lo, b.hi, k))
        .fold((f64::INFINITY, f64::NEG_INFINITY), |a, e| (a.0.min(e.0), a.1.max(e.1)));
    let ((x0, x1), (z0, z1)) = (span(0), span(2));

    let mut shell = Plating::new("shell plating", sc.shell);
    let mut deck = Plating::new("deck plating", sc.deck);
    let mut transom = Plating::new("transom plating", sc.transom);
    for b in &whole {
        for f in host::faces(&b.name)? {
            let c = fr.to_ship(f.centroid);
            match f.normal {
                Some(n) if dot(n, fr.up) > FACING => deck.add(f.area, c),
                Some(n) if dot(n, fr.fwd) < -FACING && c[0] - x0 < AFT_END * (x1 - x0) => transom.add(f.area, c),
                _ => shell.add(f.area, c),
            }
        }
    }
    progress(0.1);

    let mut bulkheads = Plating::new("bulkheads", sc.bulkhead);
    let mut inner = Plating::new("inner decks", sc.inner_deck);
    for (list, field, label, (lo, hi)) in [(&sc.bulkheads, "bulkheads", "bulkhead", (x0, x1)),
                                           (&sc.inner_decks, "inner_decks", "inner deck", (z0, z1))] {
        for v in list {
            if !(lo + ON_PLANE < v * 1e3 && v * 1e3 < hi - ON_PLANE) {
                return Err(invalid(field, format!("the {label} at {v:.3} m is not inside the hull ({:.3} m to {:.3} m)",
                                                  lo / 1e3, hi / 1e3)));
            }
        }
    }
    let cuts = sc.bulkheads.len() + sc.inner_decks.len();
    if cuts > 0 {
        let cp = host::checkpoint()?;
        let mut done = 0;
        // A bulkhead: the faces of the cut at x that look forward (one side of the cut).
        for x in sc.bulkheads.iter().map(|x| x * 1e3) {
            for b in &whole {
                let e = fr.extent(b.lo, b.hi, 0);
                if !(e.0 + ON_PLANE < x && x < e.1 - ON_PLANE) {
                    continue;
                }
                for piece in host::split(&b.name, fr.to_model([x, 0.0, 0.0]), fr.fwd)? {
                    for f in host::faces(&piece)? {
                        let c = fr.to_ship(f.centroid);
                        if f.normal.is_some_and(|n| dot(n, fr.fwd) > 1.0 - 1e-9) && (c[0] - x).abs() <= ON_PLANE {
                            bulkheads.add(f.area, c);
                        }
                    }
                }
            }
            host::restore(&cp, true)?;
            done += 1;
            progress(0.1 + 0.5 * done as f64 / cuts as f64);
        }
        // An inner deck: the hull is first cut at the middle of its length, because the kernel
        // refuses some waterplane cuts on a whole hull (docs/hull-100ft.md).
        if !sc.inner_decks.is_empty() {
            let xm = (x0 + x1) / 2.0;
            let mut names = Vec::new();
            for b in &whole {
                let e = fr.extent(b.lo, b.hi, 0);
                if e.0 + ON_PLANE < xm && xm < e.1 - ON_PLANE {
                    names.extend(host::split(&b.name, fr.to_model([xm, 0.0, 0.0]), fr.fwd)?);
                } else {
                    names.push(b.name.clone());
                }
            }
            let parts = host::measure(&names)?;
            let cp_parts = host::checkpoint()?;
            for z in sc.inner_decks.iter().map(|z| z * 1e3) {
                for b in &parts {
                    let e = fr.extent(b.lo, b.hi, 2);
                    if !(e.0 + ON_PLANE < z && z < e.1 - ON_PLANE) {
                        continue;
                    }
                    for piece in host::split(&b.name, fr.to_model([0.0, 0.0, z]), fr.up)? {
                        for f in host::faces(&piece)? {
                            let c = fr.to_ship(f.centroid);
                            if f.normal.is_some_and(|n| dot(n, fr.up) > 1.0 - 1e-9) && (c[2] - z).abs() <= ON_PLANE {
                                inner.add(f.area, c);
                            }
                        }
                    }
                }
                host::restore(&cp_parts, true)?;
                done += 1;
                progress(0.1 + 0.5 * done as f64 / cuts as f64);
            }
            call_forget(&cp_parts)?;
        }
        host::restore(&cp, false)?;
    }

    let mut house = Plating::new("deckhouse plating", sc.house);
    for body in &sc.house_bodies {
        for f in host::faces(body)? {
            // The bottom of the deckhouse is the deck.
            if f.normal.is_some_and(|n| dot(n, fr.up) < -FACING) {
                continue;
            }
            house.add(f.area, fr.to_ship(f.centroid));
        }
    }

    let mut groups: Vec<Value> = [&shell, &deck, &transom, &bulkheads, &inner, &house].iter()
        .filter_map(|p| p.group(sc.density)).collect();
    let (plating, pc) = centre(&groups);
    if sc.framing > 0.0 {
        groups.push(json!({"name": format!("framing ({} % of the plating)", sc.framing * 100.0), "mass": plating * sc.framing,
                           "lcg": pc[0], "tcg": pc[1], "vcg": pc[2], "area": null, "thickness": null}));
    }
    let (structure, c) = centre(&groups);
    if sc.margin > 0.0 {
        groups.push(json!({"name": format!("margin ({} % of the structure)", sc.margin * 100.0), "mass": structure * sc.margin,
                           "lcg": c[0], "tcg": c[1], "vcg": c[2], "area": null, "thickness": null}));
    }
    Ok(json!({"groups": groups, "plating": plating, "mass": structure * (1.0 + sc.margin),
              "lcg": c[0], "tcg": c[1], "vcg": c[2], "notes": []}))
}

/// Drops a checkpoint without a change to the design.
fn call_forget(cp: &Value) -> Result<(), PluginError> {
    host::call("edit.restore_checkpoint", json!({"checkpoint": cp, "forget": true}))?;
    Ok(())
}

/// Puts the estimate in the loading data as weight items, in place of the items of an
/// earlier estimate. The structure is on board in each loading condition, so each condition
/// gets the items of the estimate. Also makes the condition `CONDITION` with all the
/// lightship items.
pub fn with_estimate(doc: &mut Value, est: &Value) {
    let old = |n: &Value| n.as_str().unwrap_or_default().starts_with(PREFIX);
    let mut items: Vec<Value> = doc["items"].as_array().into_iter().flatten().filter(|i| !old(&i["name"])).cloned().collect();
    let mut new = Vec::new();
    for g in est["groups"].as_array().into_iter().flatten() {
        let r = |k: &str| (num(&g[k]) * 1e6).round() / 1e6;
        let name = json!(format!("{PREFIX}{}", g["name"].as_str().unwrap_or_default()));
        items.push(json!({"name": name, "group": "lightship", "mass": r("mass"), "lcg": r("lcg"), "tcg": r("tcg"), "vcg": r("vcg")}));
        new.push(name);
    }
    let mut conds = Vec::new();
    for c in doc["conditions"].as_array().into_iter().flatten().filter(|c| c["name"] != CONDITION) {
        let mut c = c.clone();
        let mut on_board: Vec<Value> = c["items"].as_array().into_iter().flatten().filter(|n| !old(n)).cloned().collect();
        on_board.extend(new.iter().cloned());
        c["items"] = json!(on_board);
        conds.push(c);
    }
    let names: Vec<Value> = items.iter().filter(|i| i["group"].as_str().unwrap_or("lightship") == "lightship")
        .map(|i| i["name"].clone()).collect();
    conds.push(json!({"name": CONDITION, "items": names, "fills": {}}));
    doc["items"] = json!(items);
    doc["conditions"] = json!(conds);
}

/// The lightship: the structure estimate and the lightship items of the loading data (not
/// the items of an earlier estimate). The keys of `lightship.Lightship`.
pub fn lightship(doc: &Value, hull: &Hull, est: &Value, kg_margin: f64, dwl_mm: Option<f64>, afloat: bool,
                 mut progress: impl FnMut(f64)) -> Result<Value, PluginError> {
    let mut lines: Vec<Value> = est["groups"].as_array().cloned().unwrap_or_default();
    let mut other = 0.0;
    for it in doc["items"].as_array().into_iter().flatten() {
        let name = it["name"].as_str().unwrap_or_default();
        if it["group"].as_str().unwrap_or("lightship") != "lightship" || name.starts_with(PREFIX) {
            continue;
        }
        let (mass, c) = match it["body"].as_str() {
            Some(body) => {
                let (mass_g, com, _) = host::inertia(&[body.to_string()])?.remove(0);
                (it["mass"].as_f64().unwrap_or(mass_g * 1e-6), scale(hull.frame.to_ship(com), 1e-3))
            }
            None => (num(&it["mass"]), [num(&it["lcg"]), num(&it["tcg"]), num(&it["vcg"])]),
        };
        lines.push(json!({"name": name, "mass": mass, "lcg": c[0], "tcg": c[1], "vcg": c[2], "area": null, "thickness": null}));
        other += mass;
    }
    let (mass, c) = centre(&lines);
    if !(mass > 0.0) {
        return Err(invalid("hull", "the lightship has no mass"));
    }
    let kg = c[2] + kg_margin;
    let mut out = json!({"lines": lines, "structure": est["mass"], "other": other, "mass": mass,
                         "lcg": c[0], "tcg": c[1], "vcg": c[2], "kg": kg, "floating": null, "dwl": null});
    if afloat {
        let fl = stab::equilibrium(hull, mass, [c[0], c[1], kg], None, true)?;
        out["floating"] = json!({"draft": fl["draft"], "draft_ap": fl["draft_ap"], "draft_fp": fl["draft_fp"],
                                 "trim": fl["trim"], "heel": fl["heel"], "gmt": fl["gmt"]});
    }
    progress(0.9);
    if let Some(t) = dwl_mm.filter(|t| *t > 0.0) {
        let sums = hydro::upright(hull, &[t], |_| {})?;
        let row = hydro::row(&sums[0], hull.density, hull.lpp);
        out["dwl"] = json!({"draft": t / 1e3, "displacement": row["displacement"], "kmt": row["kmt"], "lcb": row["lcb"],
                            "deadweight": num(&row["displacement"]) - mass});
    }
    Ok(out)
}

fn opt(v: &Value, width: usize, dp: usize) -> String {
    match v.as_f64() {
        // No "-0.000" in the tables.
        Some(x) => format!("{:>width$.dp$}", if x.abs() < 0.5 * 10f64.powi(-(dp as i32)) { 0.0 } else { x }),
        None => " ".repeat(width),
    }
}

/// The estimate as text for the note.
pub fn text(title: &str, sc: &Scantlings, ls: &Value, saved: bool) -> String {
    let mut t = format!("{title} (plating {} t/m³)\n", sc.density);
    t.push_str("Part                                   Area (m²)  t (mm)  Mass (t)  LCG (m)  TCG (m)  VCG (m)\n");
    let line = |name: &str, g: &Value| format!("{name:<38} {} {} {} {} {} {}\n", opt(&g["area"], 9, 2), opt(&g["thickness"], 7, 1),
                                               opt(&g["mass"], 9, 3), opt(&g["lcg"], 8, 3), opt(&g["tcg"], 8, 3), opt(&g["vcg"], 8, 3));
    for g in ls["lines"].as_array().into_iter().flatten() {
        let name: String = g["name"].as_str().unwrap_or_default().chars().take(38).collect();
        t.push_str(&line(&name, g));
    }
    t.push_str(&line("Lightship", ls));
    t.push_str(&format!("Structure {:.3} t, other lightship items {:.3} t. KG {:.3} m (VCG and the KG margin).\n",
                        num(&ls["structure"]), num(&ls["other"]), num(&ls["kg"])));
    let fl = &ls["floating"];
    if fl.is_object() {
        t.push_str(&format!("Lightship afloat: T {:.3} m, T AP {:.3} m, T FP {:.3} m, trim {:.3} m, heel {}°, GMt {} m\n",
                            num(&fl["draft"]), num(&fl["draft_ap"]), num(&fl["draft_fp"]), num(&fl["trim"]), opt(&fl["heel"], 0, 2),
                            opt(&fl["gmt"], 0, 3)));
    }
    let d = &ls["dwl"];
    if d.is_object() {
        t.push_str(&format!("At the DWL draft {:.3} m: Δ {:.2} t, deadweight {:.2} t, KMt {:.3} m\n",
                            num(&d["draft"]), num(&d["displacement"]), num(&d["deadweight"]), num(&d["kmt"])));
    }
    if saved {
        t.push_str(&format!("The loading data has the weight items \"{PREFIX}...\" in each loading condition, and the condition \"{CONDITION}\".\n"));
    }
    t.push_str("An estimate for early design. The thicknesses and the allowances are inputs: check them.");
    t
}

/// The drawing: the table of the estimate.
pub fn drawing(sc: &Scantlings, ls: &Value, hull: &str) -> Result<Value, PluginError> {
    let mut rows: Vec<Value> = ls["lines"].as_array().cloned().unwrap_or_default();
    let mut total = ls.clone();
    total["name"] = json!("Lightship");
    rows.push(total);
    let names: Vec<String> = rows.iter().map(|r| r["name"].as_str().unwrap_or_default().to_string()).collect();
    let blank = |key: &str, dp: usize| -> Vec<String> { rows.iter().map(|r| opt(&r[key], 0, dp)).collect() };
    let col = |rows: &[Value], key: &str, dp: usize| -> Vec<String> { rows.iter().map(|r| opt(&r[key], 0, dp)).collect() };
    let mut art = Art::default();
    // The table is at the top; the notes go under it, at the left of the title block.
    let used = table(&mut art, Rect { x: 18.0, y: 85.0, w: 390.0, h: 180.0 }, "Lightship estimate", &[
        ("Part".into(), names), ("Area (m²)".into(), blank("area", 2)), ("t (mm)".into(), blank("thickness", 1)),
        ("Mass (t)".into(), col(&rows, "mass", 3)), ("LCG (m)".into(), col(&rows, "lcg", 3)),
        ("TCG (m)".into(), col(&rows, "tcg", 3)), ("VCG (m)".into(), col(&rows, "vcg", 3)),
    ]);
    let mut y = 265.0 - used - 8.0;
    let mut say = |art: &mut Art, s: String| {
        art.text([18.0, y], &s, draw::CAP, "left");
        y -= 6.0;
    };
    say(&mut art, format!("KG {:.3} m (VCG and the KG margin). Structure {:.3} t, other lightship items {:.3} t.",
                          num(&ls["kg"]), num(&ls["structure"]), num(&ls["other"])));
    let fl = &ls["floating"];
    if fl.is_object() {
        say(&mut art, format!("Lightship afloat: T {:.3} m, T AP {:.3} m, T FP {:.3} m, trim {:.3} m, GMt {} m.",
                              num(&fl["draft"]), num(&fl["draft_ap"]), num(&fl["draft_fp"]), num(&fl["trim"]), opt(&fl["gmt"], 0, 3)));
    }
    let d = &ls["dwl"];
    if d.is_object() {
        say(&mut art, format!("At the DWL draft {:.3} m: displacement {:.2} t, deadweight {:.2} t, KMt {:.3} m.",
                              num(&d["draft"]), num(&d["displacement"]), num(&d["deadweight"]), num(&d["kmt"])));
    }
    let title = format!("Lightship estimate: {hull}. Plating {} t/m³. An estimate for early design: check the thicknesses and the allowances.",
                        sc.density);
    draw::publish(DRAWING, &title, art)
}
