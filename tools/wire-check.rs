//! Run this as an example in a disposable copy of Red.
use crossterm::event::{KeyModifiers, MouseButton, MouseEvent, MouseEventKind};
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
    if std::env::args_os()
        .nth(2)
        .is_some_and(|arg| arg == "--mouse")
    {
        let mut c = connect_session(&root, "mouse", None, (80, 24)).await?;
        let source = c
            .initial_render
            .lines
            .iter()
            .find(|line| line.text.contains("abc"))
            .expect("the first source line is visible");
        let row = source.row;
        let header = std::env::args_os()
            .nth(3)
            .is_some_and(|arg| arg == "--header");
        assert_eq!(row, usize::from(header));
        for (column, modifiers) in [(4, KeyModifiers::empty()), (6, KeyModifiers::ALT)] {
            for kind in [
                MouseEventKind::Down(MouseButton::Left),
                MouseEventKind::Up(MouseButton::Left),
            ] {
                c.input(InputEvent::Mouse {
                    event: MouseEvent {
                        kind,
                        column,
                        row: row.try_into()?,
                        modifiers,
                    },
                })
                .await?;
            }
        }
        for ch in ['i', 'Z'] {
            c.input(key(KeyCode::Character(ch))).await?;
        }
        c.input(key(KeyCode::Escape)).await?;
        c.detach().await?;
        let mut c = connect_session(&root, "mouse", None, (80, 24)).await?;
        let rows = &c.initial_render.lines;
        assert!(rows.iter().any(|line| line.text.contains("ZabZc")));
        assert!(rows.iter().any(|line| line.text.contains("NOR 2/2")));
        c.stop().await?;
        println!("Rust Red v5 client verified Alt-click on row {row} and a two-caret edit after reconnect");
        return Ok(());
    }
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
