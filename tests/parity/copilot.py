"""Compare isolated completion consent, transmitted text and acceptance over v5."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

FIXTURE = Path(__file__).resolve().parents[1] / "copilot_fixture.py"


def run(exe, reference, tmp):
    log = tmp / ("reference" if reference else "port")

    def calls(method):
        if not log.exists():
            return []
        return [
            message["params"] for line in log.read_text().split("\n")[:-1]
            if (message := json.loads(line)).get("method") == method
        ]

    # The executable is always a local test process, even on a machine with a
    # real provider installed. The workspace contains only the fixture note.
    flags = [
        "disable_ai=false", "copilot.debounce_ms=50",
        f"copilot.command={json.dumps(sys.executable)}",
        f"copilot.args={json.dumps([str(FIXTURE), str(log)])}",
    ]
    with first_launch(exe, reference, options=flags) as (ed, cfg):
        ed.send("q")
        ed.send(":Copilot status\r")
        ed.sees("Copilot: Disabled")
        assert not log.exists()
        ed.send(":Copilot enable\r")
        ed.sees("Copilot enabled")
        ed.wait(lambda: bool(calls("initialized")))
        assert not calls("textDocument/didOpen")
        config = cfg / "config.toml"
        enabled = config.read_bytes()
        ed.send("i🌿abc")
        ed.wait(lambda: bool(calls("textDocument/didShowCompletion")))
        ed.send("\x0c")
        ed.wait(lambda: bool(calls("workspace/executeCommand")))
        ed.sees("🌿abcsuggesteduntouched")
        ed.send("\x1b")
        ed.sees("NORMAL")
        ed.send(":Copilot disable\r")
        ed.sees("Copilot disabled")
        disabled = config.read_bytes()
        opened = calls("textDocument/didOpen")[0]["textDocument"]
        query = calls("textDocument/inlineCompletion")[0]
        prefs = json.loads((cfg / "preferences.json").read_text())
        return {
            "enabled": enabled, "disabled": disabled,
            "seen": prefs["copilot_setup_hint_seen"],
            "typed": opened["text"],
            "position": query["position"],
            "context": query["context"],
            "formatting": query["formattingOptions"],
            "settings": calls("workspace/didChangeConfiguration")[0],
            "shown": calls("textDocument/didShowCompletion")[0],
            "accepted": calls("workspace/executeCommand")[0],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="rk-copilot-") as work:
        old = run(args.red.resolve(), True, Path(work))
        new = run(BINARY, False, Path(work))
    differences = {key: (old[key], new[key]) for key in old if old[key] != new[key]}
    assert not differences, differences
    print("Both v5 sessions matched on consent changes, telemetry, UTF-16 position, shown item and explicit acceptance.")
