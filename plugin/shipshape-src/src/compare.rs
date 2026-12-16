//! Baseline and compare (phase 6, step A3; spec AS-08, AS-09), as `shipshape.compare`.
//!
//! A baseline keeps the inputs of a design (the loading data, the criteria, the heel angles) and
//! the result of each loading condition. The plugin keeps each baseline as a file of its own in
//! the design (`baselines/<name>.json`, storage@0.1). The JSON is the same as the Python
//! `Baseline.as_dict`, so a baseline can go from one front end to the other.
//!
//! The compare runs the conditions of the baseline again on the hull of the assembly. In each
//! condition, a weight group of the assembly replaces the baseline items of that group. A group
//! with no sub-assembly is "not modelled": its baseline value stays. The flag limits are user
//! settings; the defaults have no reference.
//!
//! The code is in marinekit (`marinekit_host::compare`, Shipshape 0.8.0). This module keeps the
//! name of the Shipshape compare drawing.

use serde_json::Value;

use crate::PluginError;

pub use marinekit_host::compare::*;

/// The drawing of `baseline-compare` (step A5).
pub const DRAWING: &str = "Shipshape compare";

/// The compare drawing (`marinekit_host::compare::drawing`), named `DRAWING`.
pub fn drawing(c: &Value) -> Result<Value, PluginError> {
    marinekit_host::compare::drawing(DRAWING, c)
}
