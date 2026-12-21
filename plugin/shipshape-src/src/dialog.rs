//! The units of the entry dialogs (docs/dialogs.md).
//!
//! A number in m, t, m², kW or kWh in a dialog follows a unit choice of the same dialog: `length_unit`
//! (m, cm, ft), `mass_unit` (t, kg, LT), `area_unit` (m², cm², ft²), `power_unit` (kW, W) or
//! `energy_unit` (kWh, Wh; it follows the power unit). `plugin/dialogs.py` writes these
//! fields into plugin.json, and the table `dialog_units.json` of the fields that follow each choice.
//!
//! - `update_fields` is the dialog hook: it gives each unit choice the units of the entry
//!   Drawing units as its default, and the inputs of the last run (kept by `remember`) as the
//!   defaults of the other fields. In Drawing units itself, it gives the settings of the design.
//! - `normalize` changes the numbers of a run back to m, t, m² and kW before the entry uses them.
//!   When a unit choice is not in the parameters, the numbers are already in m, t, m² and kW.
//!
//! The code is in marinekit (`marinekit_host::dialog`, Shipshape 0.8.0). This module keeps the
//! Shipshape table and lists of entries.

use serde_json::Value;

use crate::PluginError;
use marinekit_host::dialog::Dialogs;

const DIALOGS: Dialogs = Dialogs {
    table: include_str!("dialog_units.json"),
    remember: &[
        "hull-setup", "hull-loft", "hydro-table", "stab-gz", "kn-table", "resistance", "propulsion", "planing",
        "cfd", "cfd-case", "cfd-import", "damage-stability", "iso-12217", "lightship-estimate", "loading-report", "export-cfd", "export-lines", "bonjean",
        "lines-drawing", "arrangement-drawing", "tank-table", "assembly", "baseline",
    ],
    edits: &["hull-setup", "hull-loft", "lines-drawing", "arrangement-drawing"],
    units_entry: "drawing-units",
};

/// Keeps the inputs `p` of a run of `entry` in the design, for the next dialog.
pub fn remember(entry: &str, p: &Value, reply: &Value) -> Result<(), PluginError> {
    marinekit_host::dialog::remember(&DIALOGS, entry, p, reply)
}

/// The entries that v0.9.0 merged into another entry: (new entry, former entry). A design
/// that has no kept inputs of the new entry gets those of the former entry as defaults.
pub const FORMER: [(&str, &str); 2] = [("assembly", "assembly-weights"), ("baseline", "baseline-compare")];

/// The dialog hook: unit defaults from Drawing units, and the inputs of the last run.
pub fn update_fields(entry: &str, values: &str) -> Result<String, PluginError> {
    let out = marinekit_host::dialog::update_fields(&DIALOGS, entry, values)?;
    let Some((_, former)) = FORMER.iter().find(|(e, _)| *e == entry) else { return Ok(out) };
    if kept(entry) || !kept(former) {
        return Ok(out);
    }
    // The inputs of the former entry, as defaults of the fields that the new entry has not set.
    let old: Value = serde_json::from_str(&marinekit_host::dialog::update_fields(&DIALOGS, former, values)?).unwrap_or_default();
    let mut new: Value = serde_json::from_str(&out).unwrap_or_default();
    if let (Some(n), Some(o)) = (new.as_object_mut(), old.as_object()) {
        for (k, v) in o {
            n.entry(k.clone()).or_insert_with(|| v.clone());
        }
    }
    Ok(new.to_string())
}

/// True when the design keeps the inputs of a run of `entry`.
fn kept(entry: &str) -> bool {
    marinekit_host::craft::plugin::storage::get_blob(None, &format!("inputs/{entry}.json"), 0, 1).is_ok_and(|b| !b.is_empty())
}

/// The numbers of the run `p` of `entry` in m, t, m² and kW.
pub fn normalize(entry: &str, p: &mut Value) -> Result<(), PluginError> {
    marinekit_host::dialog::normalize(&DIALOGS, entry, p)
}
