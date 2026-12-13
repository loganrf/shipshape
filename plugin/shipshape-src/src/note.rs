//! Results on the design: a note above the hull. The app does not show the reply of an entry
//! (docs/plugin-spike.md rule 10). A new run replaces the note of the same kind.

use serde_json::{Value, json};

use crate::PluginError;
use crate::frame::V3;
use crate::host::{call, num};

/// The first words of the hydrostatics note.
pub const HYDRO: &str = "Shipshape: upright hydrostatics";

/// The table as text: one line for each draft.
pub fn hydro_text(rows: &[Value], density: f64) -> String {
    let mut out = format!("{HYDRO} (density {density} t/m³)\n");
    out.push_str("T (m)    Δ (t)     KB (m)  BMt (m)  BMl (m)   LCB (m)  LCF (m)  TPC (t/cm)  MCT (t·m/cm)\n");
    for r in rows {
        out.push_str(&format!(
            "{:6.3}  {:8.2}  {:6.3}  {:7.3}  {:8.2}  {:7.3}  {:7.3}  {:9.3}  {:11.3}\n",
            num(&r["draft"]), num(&r["displacement"]), num(&r["kb"]), num(&r["bmt"]), num(&r["bml"]),
            num(&r["lcb"]), num(&r["lcf"]), num(&r["tpc"]), num(&r["mct"])));
    }
    out.trim_end().to_string()
}

/// Puts the text in a note at the top of the box `lo`..`hi`, in place of an earlier note that
/// starts with `title`.
pub fn show(title: &str, text: &str, lo: V3, hi: V3) -> Result<(), PluginError> {
    let notes = call("note.list", json!({}))?;
    let old = notes["notes"].as_array().into_iter().flatten()
        .find(|n| n["text"].as_str().is_some_and(|t| t.starts_with(title)))
        .map(|n| n["id"].clone());
    match old {
        Some(id) => call("note.update", json!({"note": id, "text": text, "hidden": false}))?,
        None => call("note.add", json!({"anchor": [(lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0, hi[2]], "text": text}))?,
    };
    Ok(())
}
