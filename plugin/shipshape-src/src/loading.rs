//! Weights, tanks and loading conditions (spec WT-01 to WT-06), as `shipshape.loading`.
//!
//! The data is the plugin's main document in the design (storage@0.1). It has the same JSON as
//! a Python loading file: `items`, `tanks`, `conditions`, `downflooding` and `weather`. Units:
//! t, m, m³, t/m³; positions in the ship frame.
//!
//! A tank is a closed body, or the hull's inside cut by a box of ship planes. A fill is a
//! percentage of the tank's volume, or `{"volume": m³}`. The fill plane is level, with the ship
//! upright. The free-surface moment is the content density times the second moment of the fill
//! plane about its own longitudinal axis. A full or empty tank has none.
//!
//! The loading core is in marinekit (`marinekit_host::loading`, Shipshape 0.8.0). This module keeps
//! the Shipshape key `iso12217` of a loading file and the note texts.

use serde_json::Value;

use crate::host::num;

pub use marinekit_host::loading::*;

/// Merges a loading file into the document (`marinekit_host::loading::merge_with`), with the
/// ISO 12217 inputs (`iso12217`) checked and kept.
pub fn merge(doc: &mut Value, add: &Value) -> Result<(), String> {
    merge_with(doc, add, |doc, add| {
        if let Some(v) = add.get("iso12217") {
            crate::iso::Inputs::from_json(v)?;
            doc["iso12217"] = v.clone();
        }
        Ok(())
    })
}

/// The document as text, for the note: one line for each item, tank and condition.
pub fn summary(doc: &Value) -> String {
    let mut s = String::from("Shipshape: loading data\n");
    let list = |k: &str| doc[k].as_array().cloned().unwrap_or_default();
    s.push_str(&format!("Items ({}):\n", list("items").len()));
    for i in list("items") {
        let n = i["name"].as_str().unwrap_or_default();
        let g = i["group"].as_str().unwrap_or("lightship");
        let g = if is_battery(&i) {
            let e = i["energy_kwh"].as_f64().map(|e| format!(", {e} kWh")).unwrap_or_default();
            format!("{g}, battery{}{e}", i["chemistry"].as_str().map(|c| format!(" {c}")).unwrap_or_default())
        } else { g.to_string() };
        match i["body"].as_str() {
            Some(b) => s.push_str(&format!("  {n} ({g}): body {b}{}\n",
                i["mass"].as_f64().map(|m| format!(", mass {m} t")).unwrap_or_default())),
            None => s.push_str(&format!("  {n} ({g}): {} t at {}, {}, {} m\n", num(&i["mass"]), num(&i["lcg"]), num(&i["tcg"]), num(&i["vcg"]))),
        }
    }
    s.push_str(&format!("Tanks ({}):\n", list("tanks").len()));
    for t in list("tanks") {
        let n = t["name"].as_str().unwrap_or_default();
        let rho = t["density"].as_f64().unwrap_or(1.0);
        match t["body"].as_str() {
            Some(b) => s.push_str(&format!("  {n}: body {b}, {rho} t/m³\n")),
            None => s.push_str(&format!("  {n}: hull inside box {}, {rho} t/m³\n", t["box"])),
        }
    }
    s.push_str(&format!("Conditions ({}):\n", list("conditions").len()));
    for c in list("conditions") {
        let n = c["name"].as_str().unwrap_or_default();
        let items: Vec<&str> = c["items"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
        let fills: Vec<String> = c["fills"].as_object().into_iter().flatten().map(|(k, v)| match v {
            Value::Object(o) => format!("{k} {} m³", num(&o["volume"])),
            _ => format!("{k} {}%", num(v)),
        }).collect();
        s.push_str(&format!("  {n}: {} item(s); fills: {}\n", items.len(), if fills.is_empty() { "none".into() } else { fills.join(", ") }));
    }
    if !list("compartments").is_empty() {
        s.push_str(&format!("Compartments ({}):\n", list("compartments").len()));
        for c in list("compartments") {
            let n = c["name"].as_str().unwrap_or_default();
            let mu = c["permeability"].as_f64().unwrap_or(crate::damage::PERMEABILITY);
            let bat = if c["battery"] == true { ", battery space" } else { "" };
            match c["body"].as_str() {
                Some(b) => s.push_str(&format!("  {n}: body {b}, μ {mu}{bat}\n")),
                None => s.push_str(&format!("  {n}: hull inside box {}, μ {mu}{bat}\n", c["box"])),
            }
        }
    }
    if !list("damage_cases").is_empty() {
        s.push_str(&format!("Damage cases ({}):\n", list("damage_cases").len()));
        for c in list("damage_cases") {
            let names: Vec<&str> = c["compartments"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
            s.push_str(&format!("  {}: {}\n", c["name"].as_str().unwrap_or_default(), names.join(", ")));
        }
    }
    let w = &doc["weather"];
    if w.as_object().is_some_and(|o| !o.is_empty()) {
        let parts: Vec<String> = w["windage"].as_array().into_iter().flatten()
            .map(|e| format!("{} {} m² at {} m", e["name"].as_str().unwrap_or("?"), num(&e["area"]), num(&e["z"]))).collect();
        s.push_str(&format!("Weather criterion: windage {}; hull profile {}; deck edge {}; bilge keels {} m²{}{}\n",
            if parts.is_empty() { "none".into() } else { parts.join(", ") },
            if w["hull_windage"] == false { "no" } else { "yes" }, if w["deck_edge"] == false { "no" } else { "yes" },
            num(&w["bilge_keel_area"]), if w["sharp_bilge"] == true { "; sharp bilges" } else { "" },
            w["roll_period"].as_f64().map(|t| format!("; T {t} s")).unwrap_or_default()));
    }
    let df = downflooding(doc);
    if !df.is_empty() {
        let pts: Vec<String> = df.iter().map(|(k, p)| format!("{k} ({}, {}, {})", p[0], p[1], p[2])).collect();
        s.push_str(&format!("Downflooding points: {}\n", pts.join("; ")));
    }
    s.trim_end().to_string()
}

/// A condition result as text, for the report note.
pub fn condition_text(r: &Value) -> String {
    let mut s = format!("{}: Δ {:.2} t, LCG {:.3} m, TCG {:.3} m, KG {:.3} m, FSM {:.2} t·m, KG fluid {:.3} m\n",
                        r["name"].as_str().unwrap_or_default(), num(&r["displacement"]), num(&r["lcg"]), num(&r["tcg"]),
                        num(&r["kg"]), num(&r["fsm"]), num(&r["kg_fluid"]));
    for l in r["lines"].as_array().into_iter().flatten() {
        let pct = l["percent"].as_f64().map(|p| format!(" ({p:.0} %)")).unwrap_or_default();
        let pct = if l["battery"] == true { format!("{pct} (battery)") } else { pct };
        s.push_str(&format!("  {}{pct}: {:.2} t at {:.3}, {:.3}, {:.3} m{}\n", l["name"].as_str().unwrap_or_default(),
                            num(&l["mass"]), num(&l["lcg"]), num(&l["tcg"]), num(&l["vcg"]),
                            if num(&l["fsm"]) > 0.0 { format!(", FSM {:.2} t·m", num(&l["fsm"])) } else { String::new() }));
    }
    for n in r["notes"].as_array().into_iter().flatten().filter_map(Value::as_str) {
        s.push_str(&format!("  Note: {n}\n"));
    }
    s
}
