//! Run this as an example in a disposable copy of Red.
use red::headless::{connect_session, InputEvent, KeyCode, KeyKind};

fn key(code: KeyCode) -> InputEvent {
    InputEvent::Key {
        code,
        modifiers: vec![],
        key_kind: KeyKind::Press,
    }
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> anyhow::Result<()> {
    let root = std::path::PathBuf::from(std::env::args_os().nth(1).unwrap());
    let mut c = connect_session(&root, "test", None, (80, 24)).await?;
    assert_eq!(c.initial_render.lines.len(), 24);
    c.input(key(KeyCode::Character('i'))).await?;
    c.input(InputEvent::Paste {
        text: "こんにちは ".into(),
    })
    .await?;
    c.input(key(KeyCode::Escape)).await?;
    c.resize(70, 21).await?;
    c.heartbeat().await?;
    c.detach().await?;
    let mut c = connect_session(&root, "test", None, (80, 24)).await?;
    assert!(c
        .initial_render
        .lines
        .iter()
        .any(|line| line.text.contains("こんにちは abc")));
    c.stop().await?;
    println!("Rust Red v5 client verified input, paste, resize, heartbeat, reconnect and stop");
    Ok(())
}
