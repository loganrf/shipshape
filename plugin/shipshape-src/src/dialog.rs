//! The units of the entry dialogs (docs/dialogs.md).
//!
//! A number in m, t or m² in a dialog follows a unit choice of the same dialog: `length_unit`
//! (m, ft), `mass_unit` (t, kg, LT) or `area_unit` (m², ft²). `plugin/dialogs.py` writes these
//! fields into plugin.json, and the table `dialog_units.json` of the fields that follow each choice.
//!
//! - `update_fields` is the dialog hook: it gives each unit choice the units of the entry
//!   Drawing units as its default. In Drawing units itself, it gives the units that the design has.
//! - `normalize` changes the numbers of a run back to m, t and m² before the entry uses them.
//!   When a unit choice is not in the parameters, the numbers are already in m, t and m².

use serde_json::{Map, Value, json};

use crate::units::{FT, LONG_TON, Units};
use crate::{PluginError, invalid};

const TABLE: &str = include_str!("dialog_units.json");

fn table() -> Value {
    serde_json::from_str(TABLE).expect("dialog_units.json is JSON")
}

/// The factor from `unit` to the base unit of the choice `field`.
fn factor(field: &str, unit: &str) -> Option<f64> {
    match (field, unit) {
        ("length_unit", "m") | ("mass_unit", "t") | ("area_unit", "m²") => Some(1.0),
        ("length_unit", "ft") => Some(FT),
        ("mass_unit", "kg") => Some(1e-3),
        ("mass_unit", "LT") => Some(LONG_TON),
        ("area_unit", "ft²") => Some(FT * FT),
        _ => None,
    }
}

/// The unit choices for the units of the drawings.
fn choices(u: Units) -> [(&'static str, &'static str); 3] {
    [("length_unit", u.length), ("mass_unit", u.mass), ("area_unit", if u.length == "ft" { "ft²" } else { "m²" })]
}

/// The units of the entry Drawing units. The hook has a small budget, so it does not parse the
/// whole plugin document (a baseline can make it large): it finds `"drawing_units"` in the text.
fn drawing_units() -> Units {
    let Ok(reply) = crate::commands::run("storage.get", "{}") else { return Units::default() };
    let Some(at) = reply.find("\"drawing_units\"") else { return Units::default() };
    let rest = reply[at + "\"drawing_units\"".len()..].trim_start().strip_prefix(':').unwrap_or("").trim_start();
    let Some(close) = rest.starts_with('{').then(|| rest.find('}')).flatten() else { return Units::default() };
    serde_json::from_str::<Value>(&rest[..=close]).ok()
        .and_then(|v| Units::from_json(&v).ok())
        .unwrap_or_default()
}

/// The dialog hook: the default of each unit choice of `entry`, and a hint under each list.
pub fn update_fields(entry: &str, values: &str) -> Result<String, PluginError> {
    if entry == "drawing-units" {
        // The dialog opens with the units that the design has now.
        let u = drawing_units();
        return Ok(json!({"length": {"default": u.length}, "mass": {"default": u.mass},
                         "small_length": {"default": u.small}}).to_string());
    }
    let t = table();
    let Some(fields) = t[entry].as_object() else { return Ok("{}".into()) };
    let values: Value = serde_json::from_str(values).unwrap_or(Value::Null);
    let units = drawing_units();
    let mut out = Map::new();
    let numbers = fields["numbers"].as_object().cloned().unwrap_or_default();
    let lists: Vec<&str> = fields["lists"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    for (choice, unit) in choices(units) {
        if numbers.contains_key(choice) || (choice == "length_unit" && !lists.is_empty()) {
            out.insert(choice.into(), json!({"default": unit}));
        }
    }
    let length = values["length_unit"].as_str().filter(|u| factor("length_unit", u).is_some()).unwrap_or(units.length);
    for k in lists {
        out.insert(k.into(), json!({"hint": format!("Distances in {length}, with spaces between")}));
    }
    Ok(Value::Object(out).to_string())
}

/// Each number of a text list, multiplied by `k`. Words (`none`, `auto`) stay.
fn scale_list(text: &str, k: f64) -> String {
    text.split(|c: char| c.is_whitespace() || c == ',')
        .filter(|w| !w.is_empty())
        .map(|w| match w.parse::<f64>() {
            Ok(v) => format!("{}", v * k),
            Err(_) => w.to_string(),
        })
        .collect::<Vec<_>>()
        .join(" ")
}

/// The numbers of the run `p` of `entry` in m, t and m².
pub fn normalize(entry: &str, p: &mut Value) -> Result<(), PluginError> {
    let t = table();
    let Some(fields) = t[entry].as_object() else { return Ok(()) };
    let unit_of = |p: &Value, choice: &str| -> Result<f64, PluginError> {
        match p[choice].as_str() {
            None | Some("") => Ok(1.0),
            Some(u) => factor(choice, u).ok_or_else(|| invalid(choice, format!("no unit `{u}`"))),
        }
    };
    for (choice, keys) in fields["numbers"].as_object().into_iter().flatten() {
        let k = unit_of(p, choice)?;
        if k == 1.0 {
            continue;
        }
        for key in keys.as_array().into_iter().flatten().filter_map(Value::as_str) {
            if let Some(v) = p[key].as_f64() {
                p[key] = json!(v * k);
            }
        }
    }
    let k = unit_of(p, "length_unit")?;
    if k != 1.0 {
        for key in fields["lists"].as_array().into_iter().flatten().filter_map(Value::as_str) {
            if let Some(s) = p[key].as_str() {
                p[key] = json!(scale_list(s, k));
            }
        }
    }
    Ok(())
}
