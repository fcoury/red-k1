"""Opt-in terminal formatting checks with real Taplo and clangd installations."""

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal_test import Editor


def format_document(language, command, args, text, expected):
    exe = shutil.which(command)
    if not exe:
        raise RuntimeError(f"Cannot find language server {command}")
    with tempfile.TemporaryDirectory(prefix="rk-lsp-") as work:
        root = Path(work).resolve()
        config = root / "config/red-k1/config.toml"
        config.parent.mkdir(parents=True)
        config.write_text(
            '[formatting]\nprovider="lsp"\non_save=false\n'
            f"[lsp.servers.{language}]\ncommand={json.dumps(exe)}\n"
            f"args={json.dumps(args)}\n"
        )
        file = root / f"demo.{language}"
        file.write_text(text)
        e = Editor(root, ["-c", "k1_lsp_commands=true", file.name])
        try:
            e.wait(lambda: "language server ready" in e.screen, timeout=12)
            e.send(":format\r")
            e.wait(lambda: "language server edits" in e.screen, timeout=12)
            e.sees(expected.rstrip())
            if file.read_text() != text:
                raise AssertionError(
                    "Formatting should leave the on-disk document alone until :w"
                )
            e.send("u")
            e.sees(text.rstrip())
            e.send("\x12")
            e.sees(expected.rstrip())
            e.quit(":wq\r")
            if file.read_bytes() != expected.encode():
                raise AssertionError(f"Unexpected saved bytes: {file.read_bytes()!r}")
        finally:
            e.close()
        print(f"{language} format, undo, redo and write passed with {exe}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--taplo", default="taplo")
    parser.add_argument("--clangd", default="clangd")
    args = parser.parse_args()
    format_document("toml", args.taplo, ["lsp", "stdio"], "x=3\n", "x = 3\n")
    format_document(
        "c",
        args.clangd,
        ["--background-index=false", "--clang-tidy=false"],
        "int main(){return 0;}\n",
        "int main() { return 0; }\n",
    )
