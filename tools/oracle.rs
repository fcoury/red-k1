//! Test-only reference driver. Copy into examples/ of an isolated Red checkout.
//! The shipped K1 editor does not link or run Rust Red.
#![allow(dead_code)]
#[path = "../tests/common/editor_harness.rs"]
mod harness;
#[path = "../tests/common/mock_lsp.rs"]
mod mock_lsp;

use crossterm::event::{Event, KeyCode, KeyEvent, KeyModifiers};
use red::{buffer::Buffer, config::Config};
use serde_json::{Value, json};

fn event(raw: &str) -> Event {
    let mut modifiers = KeyModifiers::NONE;
    let code = match raw {
        "<Esc>" => KeyCode::Esc,
        "<Enter>" => KeyCode::Enter,
        "<Tab>" => KeyCode::Tab,
        "<BS>" => KeyCode::Backspace,
        "<Left>" => KeyCode::Left,
        "<Right>" => KeyCode::Right,
        "<Up>" => KeyCode::Up,
        "<Down>" => KeyCode::Down,
        "<Delete>" => KeyCode::Delete,
        "<C-Up>" | "<C-Down>" | "<S-Up>" | "<S-Down>" | "<S-Left>" | "<S-Right>" => {
            modifiers = if raw.starts_with("<C-") {
                KeyModifiers::CONTROL
            } else {
                KeyModifiers::SHIFT
            };
            match &raw[3..raw.len() - 1] {
                "Up" => KeyCode::Up,
                "Down" => KeyCode::Down,
                "Left" => KeyCode::Left,
                "Right" => KeyCode::Right,
                _ => unreachable!(),
            }
        }
        _ if raw.starts_with("<C-") => {
            modifiers = KeyModifiers::CONTROL;
            KeyCode::Char(raw.chars().nth(3).unwrap())
        }
        _ => {
            assert_eq!(raw.chars().count(), 1);
            KeyCode::Char(raw.chars().next().unwrap())
        }
    };
    Event::Key(KeyEvent::new(code, modifiers))
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> anyhow::Result<()> {
    let mut args = std::env::args().skip(1);
    let input = args.next().expect("input case file");
    let output = args.next().expect("output case file");
    let observe = match args.next().as_deref() {
        None => false,
        Some("--observe") => true,
        Some(value) => anyhow::bail!("unknown argument {value}"),
    };
    anyhow::ensure!(args.next().is_none(), "unexpected extra argument");
    let mut cases: Vec<Value> = serde_json::from_slice(&std::fs::read(input)?)?;
    for case in &mut cases {
        let mut config: Config = toml::from_str(include_str!("../default_config.toml"))?;
        // Keep the trace deterministic. Process tests exercise the disabled integrations.
        config.clipboard.enabled = false;
        config.lsp.enabled = false;
        config.plugins.clear();
        config.disable_ai = true;
        config.formatting.on_save = false;
        let text = case["initial"].as_str().unwrap().to_owned();
        let file = case["file"].as_str().unwrap_or("example.txt");
        let b = Buffer::new(Some(file.into()), text);
        let mut h = harness::EditorHarness::with_config(b, config);
        if observe {
            // Draw the initial viewport just as an attached client would.
            // A failed first motion can otherwise snapshot the pre-layout gutter.
            h.render_row(0)?;
        }
        let mut states = Vec::new();
        let mut observed = Vec::new();
        for step in case["keys"].as_array().unwrap() {
            h.execute_event(event(step.as_str().unwrap())).await?;
            let (x, y) = h.cursor_position();
            if observe {
                // Capture Red's own recovery model. Flushes to the filesystem
                // would change the state of a pending insert.
                let session = h.editor.test_session_snapshot();
                observed.push(json!({
                    "session": session,
                    "prompt": h.commandline_text(),
                    "pending": h.is_waiting_for_key_sequence(),
                    "caret": h.render_cursor_position(),
                    "view": [h.viewport_top(), h.viewport_left(), h.skipcol()],
                }));
            }
            states.push(json!({
                "text": h.buffer_contents(),
                "mode": format!("{:?}", h.mode()),
                "x": x, "y": y, "dirty": h.is_dirty(),
                "selection": h.editor.test_selection(),
                "windows": h.editor.test_window_count()
            }));
        }
        case["states"] = json!(states);
        if observe {
            case["observed"] = json!(observed);
        }
    }
    std::fs::write(output, serde_json::to_vec(&cases)?)?;
    Ok(())
}
