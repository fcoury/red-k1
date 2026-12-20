// Appended only to a disposable export of the pinned Red library. Its
// private command registry supplies both the built-ins and reference scores.
#[cfg(test)]
mod k1_palette_probe {
    use super::*;
    use serde_json::Value;
    use std::path::Path;

    #[test]
    fn export_catalog() {
        let dir = std::env::var("RED_K1_EXPORT").unwrap();
        let dir = Path::new(&dir);
        let config: crate::config::Config =
            toml::from_str(include_str!("../default_config.toml")).unwrap();
        let keys = &config.keys;
        let builtins = entries_for_model(keys, &[], EditingModel::Helix);
        // Labels belong to actions, independent of where they are bound.
        // Include parameterized actions used by the shipped keymap.
        fn add_labels(value: &Value, labels: &mut std::collections::BTreeMap<String, String>) {
            if let Ok(action) = serde_json::from_value::<Action>(value.clone()) {
                labels.insert(
                    serde_json::to_string(&action).unwrap(),
                    action_label(&action),
                );
                return;
            }
            match value {
                Value::Object(items) => {
                    for child in items.values() {
                        add_labels(child, labels);
                    }
                }
                Value::Array(items) => {
                    for child in items {
                        add_labels(child, labels);
                    }
                }
                _ => {}
            }
        }
        let mut labels = std::collections::BTreeMap::new();
        let schema: Value =
            serde_json::from_slice(&std::fs::read(dir.join("actions.json")).unwrap()).unwrap();
        for (name, shape) in schema["actions"].as_object().unwrap() {
            if shape == "unit" {
                add_labels(&json!(name), &mut labels);
            }
        }
        add_labels(&json!(keys), &mut labels);
        let mut commands = Vec::new();
        for entry in &builtins {
            commands.push(json!({
                "id": entry.id, "title": entry.title, "category": entry.category,
                "description": entry.description, "colon": entry.colon,
                "aliases": entry.aliases, "action": entry.action,
                "icon": command_area_icon_kind(&entry.category),
            }));
        }
        let bundled: Value =
            serde_json::from_slice(&std::fs::read(dir.join("plugins.json")).unwrap()).unwrap();
        let mut plugins = Vec::new();
        for (owner, plugin) in bundled.as_object().unwrap() {
            for spec in plugin["commands"].as_array().unwrap() {
                plugins.push(RegisteredPluginCommand {
                    name: spec["name"].as_str().unwrap().to_string(),
                    plugin: owner.to_string(),
                    metadata: crate::plugin::CommandMetadata {
                        title: spec["title"].as_str().map(str::to_owned),
                        category: spec["category"].as_str().map(str::to_owned),
                        description: spec["description"].as_str().map(str::to_owned),
                        aliases: serde_json::from_value(spec["aliases"].clone()).unwrap(),
                        visible: spec["visible"].as_bool().unwrap_or(true),
                        ..Default::default()
                    },
                })
            }
        }
        let catalog = entries(keys, &plugins);
        let items = picker_items(&catalog);
        let mut rows = Vec::new();
        for (entry, item) in catalog.iter().zip(&items) {
            rows.push(json!({
                "id": entry.id, "label": item.label, "category": entry.category,
                "shortcuts": entry.shortcuts, "primary": primary_shortcut(&entry.shortcuts),
                "description": entry.description, "colon": entry.colon,
                "aliases": entry.aliases,
            }));
        }
        let mut matches = serde_json::Map::new();
        for needle in [
            "git",
            "gi",
            "GT",
            "config",
            "find file",
            "plst",
            ":q",
            ":w",
            "buffer",
            "Buffers",
            "bn",
            "Ctrl-p",
            "Alt-x",
            "Space ?",
            "Space G",
            "toggle line wrap",
            "settings",
            "lsp",
            "fmt",
            "theme",
            "themebrowser",
            "save",
            "inline",
            "syntax",
            "db",
            "first launch",
            "rnu",
            "file new",
            "editor file",
            "Space",
            "Ctrl-Shift-p",
            "markdown",
            "Agent",
            "Git hunk",
            "Learn Red",
            "diagnostic",
            "shortcut",
            "uNdo",
            ":commands",
            "ZZZZ",
        ] {
            let mut hits = serde_json::Map::new();
            for item in &items {
                if let Some(score) = filter_score(item, needle) {
                    hits.insert(item.id.clone(), json!(score));
                }
            }
            matches.insert(needle.into(), Value::Object(hits));
        }
        let shortcuts = shortcut_entries(keys, &plugins, None)
            .iter()
            .map(|entry| {
                json!({
                    "group": entry.group, "key": entry.key, "label": entry.label,
                    "description": entry.description,
                })
            })
            .collect::<Vec<_>>();
        let fixture = json!({"rows":rows,"scores":matches,"shortcuts":shortcuts});
        for (name, data) in [
            ("commands.json", json!(commands)),
            ("action-labels.json", json!(labels)),
            ("palette.json", fixture),
        ] {
            std::fs::write(dir.join(name), serde_json::to_vec(&data).unwrap()).unwrap();
        }
    }
}
