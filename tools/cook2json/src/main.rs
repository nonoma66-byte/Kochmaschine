use cooklang::model::{Content, Item};
use cooklang::quantity::{Quantity, Value};
use serde::Serialize;
use serde_json::{Map, Value as JsonValue};
use std::env;
use std::fs;
use std::io::{self, Read};
use std::process;

#[derive(Serialize)]
struct OutIngredient {
    name: String,
    quantity: JsonValue,
    units: String,
    note: Option<String>,
    fixed: bool,
}

#[derive(Serialize)]
struct OutCookware {
    name: String,
    quantity: JsonValue,
    note: Option<String>,
}

#[derive(Serialize)]
struct OutTimer {
    name: Option<String>,
    quantity: JsonValue,
    units: String,
}

#[derive(Serialize)]
struct OutSection {
    name: Option<String>,
    steps: Vec<Vec<JsonValue>>,
}

#[derive(Serialize)]
struct OutRecipe {
    metadata: Map<String, JsonValue>,
    ingredients: Vec<OutIngredient>,
    cookware: Vec<OutCookware>,
    timers: Vec<OutTimer>,
    steps: Vec<Vec<JsonValue>>,
    sections: Vec<OutSection>,
}

fn quantity_to_json(q: &Option<Quantity>) -> (JsonValue, String, bool) {
    let Some(qty) = q else {
        return (JsonValue::Null, String::new(), false);
    };
    let unit = qty.unit().unwrap_or_default().to_string();
    let fixed = !qty.scalable();
    let val = match qty.value() {
        Value::Number(n) => {
            let f = n.value();
            serde_json::Number::from_f64(f)
                .map(JsonValue::Number)
                .unwrap_or_else(|| JsonValue::String(n.to_string()))
        }
        Value::Range { start, end } => JsonValue::String(format!("{}-{}", start, end)),
        Value::Text(t) => JsonValue::String(t.clone()),
    };
    (val, unit, fixed)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 || args[1] == "-h" || args[1] == "--help" {
        eprintln!("Usage: cook2json <PATH | ->");
        process::exit(if args.len() < 2 { 2 } else { 0 });
    }
    if args[1] == "-V" || args[1] == "--version" {
        println!("cook2json {}", env!("CARGO_PKG_VERSION"));
        return;
    }

    let source = if args[1] == "-" {
        let mut buf = String::new();
        if let Err(e) = io::stdin().read_to_string(&mut buf) {
            eprintln!("Fehler beim Lesen von stdin: {e}");
            process::exit(1);
        }
        buf
    } else {
        match fs::read_to_string(&args[1]) {
            Ok(s) => s,
            Err(e) => {
                eprintln!("Fehler beim Lesen von '{}': {e}", args[1]);
                process::exit(1);
            }
        }
    };

    let parsed = cooklang::parse(&source);
    let Some(recipe) = parsed.output() else {
        eprintln!("Fehler beim Parsen der Cooklang-Datei.");
        process::exit(1);
    };

    // Metadaten über serde_json-Serialisierung sauber als flache JSON-Map übernehmen
    let metadata: Map<String, JsonValue> = serde_json::to_value(&recipe.metadata.map)
        .ok()
        .and_then(|v| v.as_object().cloned())
        .unwrap_or_default();

    let ingredients: Vec<OutIngredient> = recipe
        .ingredients
        .iter()
        .map(|ing| {
            let (quantity, units, fixed) = quantity_to_json(&ing.quantity);
            OutIngredient {
                name: ing.display_name().to_string(),
                quantity,
                units,
                note: ing.note.clone(),
                fixed,
            }
        })
        .collect();

    let cookware: Vec<OutCookware> = recipe
        .cookware
        .iter()
        .map(|cw| {
            let (quantity, _u, _f) = quantity_to_json(&cw.quantity);
            OutCookware {
                name: cw.display_name().to_string(),
                quantity,
                note: cw.note.clone(),
            }
        })
        .collect();

    let timers: Vec<OutTimer> = recipe
        .timers
        .iter()
        .map(|tm| {
            let (quantity, units, _f) = quantity_to_json(&tm.quantity);
            OutTimer {
                name: tm.name.clone(),
                quantity,
                units,
            }
        })
        .collect();

    let mut all_steps: Vec<Vec<JsonValue>> = Vec::new();
    let mut out_sections: Vec<OutSection> = Vec::new();

    for sec in &recipe.sections {
        let mut sec_steps: Vec<Vec<JsonValue>> = Vec::new();
        for content in &sec.content {
            match content {
                Content::Step(step) => {
                    let mut tokens: Vec<JsonValue> = Vec::new();
                    for item in &step.items {
                        match item {
                            Item::Text { value } => {
                                tokens.push(serde_json::json!({
                                    "type": "text",
                                    "value": value,
                                }));
                            }
                            Item::Ingredient { index } => {
                                if let Some(ing) = ingredients.get(*index) {
                                    tokens.push(serde_json::json!({
                                        "type": "ingredient",
                                        "name": ing.name,
                                        "quantity": ing.quantity,
                                        "units": ing.units,
                                        "note": ing.note,
                                        "fixed": ing.fixed,
                                    }));
                                }
                            }
                            Item::Cookware { index } => {
                                if let Some(cw) = cookware.get(*index) {
                                    tokens.push(serde_json::json!({
                                        "type": "cookware",
                                        "name": cw.name,
                                        "quantity": cw.quantity,
                                    }));
                                }
                            }
                            Item::Timer { index } => {
                                if let Some(tm) = timers.get(*index) {
                                    tokens.push(serde_json::json!({
                                        "type": "timer",
                                        "name": tm.name,
                                        "quantity": tm.quantity,
                                        "units": tm.units,
                                    }));
                                }
                            }
                            Item::InlineQuantity { index } => {
                                if let Some(iq) = recipe.inline_quantities.get(*index) {
                                    let (q, u, _f) = quantity_to_json(&Some(iq.clone()));
                                    let txt = if u.is_empty() {
                                        format!("{q}")
                                    } else {
                                        format!("{q} {u}")
                                    };
                                    tokens.push(serde_json::json!({
                                        "type": "text",
                                        "value": txt,
                                    }));
                                }
                            }
                        }
                    }
                    all_steps.push(tokens.clone());
                    sec_steps.push(tokens);
                }
                Content::Text(txt) => {
                    let tokens = vec![serde_json::json!({ "type": "note", "value": txt })];
                    all_steps.push(tokens.clone());
                    sec_steps.push(tokens);
                }
            }
        }
        out_sections.push(OutSection {
            name: sec.name.clone(),
            steps: sec_steps,
        });
    }

    let out = OutRecipe {
        metadata,
        ingredients,
        cookware,
        timers,
        steps: all_steps,
        sections: out_sections,
    };

    match serde_json::to_string_pretty(&out) {
        Ok(json) => println!("{json}"),
        Err(e) => {
            eprintln!("Fehler bei JSON-Serialisierung: {e}");
            process::exit(1);
        }
    }
}
