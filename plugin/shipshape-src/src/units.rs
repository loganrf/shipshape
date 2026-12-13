//! The units of the drawing reports. The entry `drawing-units` keeps them in the plugin's
//! document in the design (`drawing_units`), and each drawing reads them.
//!
//! The calculations stay in SI (m, t, mm). Only the numbers and the unit names on the sheets
//! change. The notes on the design stay in SI.

use serde_json::{Value, json};

use crate::draw::cell;
use crate::{PluginError, invalid, loading};

/// m in a foot, and t in a long ton (2240 lb).
pub const FT: f64 = 0.3048;
pub const LONG_TON: f64 = 1.016_046_908_8;

/// A quantity on a sheet.
#[derive(Clone, Copy, PartialEq)]
pub enum Q {
    /// Lengths, heights and centres (base: m).
    Len,
    /// Offsets, plate thicknesses and waterline names (base: mm).
    Small,
    /// Mass and displacement (base: t).
    Mass,
    Area,
    Volume,
    /// Mass times length: FSM (base: t·m).
    Moment,
    /// Mass per volume (base: t/m³).
    Density,
    /// Mass for each unit of immersion: TPC in t/cm, or TPI in mass/in with feet.
    Immersion,
    /// Moment to change trim: t·m/cm, or mass·ft/in with feet.
    Mct,
}

#[derive(Clone, Copy)]
pub struct Units {
    pub length: &'static str,
    pub mass: &'static str,
    pub small: &'static str,
}

impl Default for Units {
    fn default() -> Self {
        Units { length: "m", mass: "t", small: "mm" }
    }
}

const LENGTHS: [&str; 2] = ["m", "ft"];
const MASSES: [&str; 3] = ["t", "kg", "LT"];
const SMALLS: [&str; 5] = ["mm", "cm", "m", "in", "ft"];

fn pick(v: &Value, key: &str, all: &[&'static str], default: &'static str) -> Result<&'static str, PluginError> {
    match v[key].as_str() {
        None | Some("") => Ok(default),
        Some(s) => all.iter().copied().find(|a| a.eq_ignore_ascii_case(s))
            .ok_or_else(|| invalid(key, format!("use one of {}", all.join(", ")))),
    }
}

impl Units {
    /// Units from a JSON object with `length`, `mass` and `small_length`. A missing key gives SI.
    pub fn from_json(v: &Value) -> Result<Units, PluginError> {
        Ok(Units {
            length: pick(v, "length", &LENGTHS, "m")?,
            mass: pick(v, "mass", &MASSES, "t")?,
            small: pick(v, "small_length", &SMALLS, "mm")?,
        })
    }

    pub fn to_json(self) -> Value {
        json!({"length": self.length, "mass": self.mass, "small_length": self.small})
    }

    fn imperial(self) -> bool {
        self.length == "ft"
    }

    /// Length units in a m, mass units in a t, small units in a mm.
    fn kl(self) -> f64 {
        if self.imperial() { 1.0 / FT } else { 1.0 }
    }
    fn km(self) -> f64 {
        match self.mass { "kg" => 1000.0, "LT" => 1.0 / LONG_TON, _ => 1.0 }
    }
    fn ks(self) -> f64 {
        match self.small { "cm" => 0.1, "m" => 1e-3, "in" => 1.0 / 25.4, "ft" => 1e-3 / FT, _ => 1.0 }
    }

    /// The factor from the base unit of `q` to the unit on the sheet.
    pub fn k(self, q: Q) -> f64 {
        let (l, m) = (self.kl(), self.km());
        match q {
            Q::Len => l,
            Q::Small => self.ks(),
            Q::Mass => m,
            Q::Area => l * l,
            Q::Volume => l * l * l,
            Q::Moment => m * l,
            Q::Density => m / (l * l * l),
            // A cm is 1/2.54 in: the mass for 1 in is 2.54 times the mass for 1 cm.
            Q::Immersion => if self.imperial() { m * 2.54 } else { m },
            Q::Mct => if self.imperial() { m * l * 2.54 } else { m },
        }
    }

    /// The name of the unit of `q` on the sheet.
    pub fn name(self, q: Q) -> String {
        let (l, m) = (self.length, self.mass);
        match q {
            Q::Len => l.into(),
            Q::Small => self.small.into(),
            Q::Mass => m.into(),
            Q::Area => format!("{l}²"),
            Q::Volume => format!("{l}³"),
            Q::Moment => format!("{m}·{l}"),
            Q::Density => format!("{m}/{l}³"),
            Q::Immersion => if self.imperial() { format!("{m}/in") } else { format!("{m}/cm") },
            Q::Mct => if self.imperial() { format!("{m}·ft/in") } else { format!("{m}·m/cm") },
        }
    }

    /// The decimal places for `q`, from the places `dp` in the base unit.
    pub fn dp(self, q: Q, dp: usize) -> usize {
        match q {
            Q::Small => match self.small { "mm" => dp, "cm" => dp + 1, "in" => dp + 2, _ => dp + 3 },
            Q::Mass | Q::Moment | Q::Immersion | Q::Mct | Q::Density if self.mass == "kg" => dp.saturating_sub(3),
            // A density in mass/ft³ is about 35 times smaller than in mass/m³.
            Q::Density if self.imperial() => dp + 1,
            _ => dp,
        }
    }

    /// A column head with its unit: "LCB (m)".
    pub fn head(self, label: &str, q: Q) -> String {
        format!("{label} ({})", self.name(q))
    }

    /// A value of base unit in the unit of the sheet, as a number.
    pub fn num(self, v: f64, q: Q) -> f64 {
        v * self.k(q)
    }

    /// A value of base unit as text, without the unit name.
    pub fn val(self, v: f64, q: Q, dp: usize) -> String {
        cell(&json!(v * self.k(q)), self.dp(q, dp))
    }

    /// A value of base unit as text, with the unit name: "1.200 m".
    pub fn with(self, v: f64, q: Q, dp: usize) -> String {
        format!("{} {}", self.val(v, q, dp), self.name(q))
    }

    /// A JSON value of base unit as text (a dash when it is not a number).
    pub fn cell(self, v: &Value, q: Q, dp: usize) -> String {
        match v.as_f64() {
            Some(x) => self.val(x, q, dp),
            None => cell(v, dp),
        }
    }

    /// A column of a table: the key of each row, in the unit of the sheet.
    pub fn col(self, rows: &[Value], key: &str, q: Q, dp: usize) -> Vec<String> {
        rows.iter().map(|r| self.cell(&r[key], q, dp)).collect()
    }
}

/// The units in the design (SI if there are none).
pub fn load() -> Result<Units, PluginError> {
    Units::from_json(&loading::load()?["drawing_units"])
}
