//! EX-10: the tables of the analysis entries as CSV and JSON files.
//!
//! Each analysis entry keeps the tables of its last reply in the design (a plugin file
//! `tables/<entry>.json`, storage@0.1). The entry `export-tables` writes them as CSV and JSON
//! files in the folder that the user approved for the plugin (the grant `exports`).
//!
//! A table is an array of objects in the reply: its columns are the keys with a number, a text,
//! a true/false value or null. The values are the values of the reply: SI units (m, t, kN, kW,
//! degrees), as the reply gives them. The top-level numbers and texts of the reply are the
//! table `values` (key, value).
//!
//! The code is in marinekit (`marinekit_host::tables`, Shipshape 0.8.0). This module keeps the
//! Shipshape list of analysis entries.

use serde_json::Value;

use crate::PluginError;

pub use marinekit_host::tables::{Table, csv, find, tables_text};

/// The title of the note of `export-tables`.
pub const NOTE: &str = "Shipshape: table export";

/// The entries whose tables are kept: the analyses (not the edit, drawing and export entries).
pub const ANALYSES: [&str; 13] = [
    "hydro-table", "stab-gz", "kn-table", "resistance", "propulsion", "loading-report", "tank-table",
    "lightship-estimate", "assembly-weights", "baseline-compare", "bonjean", "cfd-import", "planing",
];

/// Keeps the tables of an analysis reply in the design (`marinekit_host::tables::keep`).
pub fn keep(entry: &str, p: &Value, reply: &Value) -> Result<(), PluginError> {
    marinekit_host::tables::keep(&ANALYSES, entry, p, reply)
}

/// `export-tables` (`marinekit_host::tables::export_tables`); the default file name stem is `shipshape`.
pub fn export_tables(p: &Value) -> Result<Value, PluginError> {
    marinekit_host::tables::export_tables(&ANALYSES, "shipshape", p)
}
