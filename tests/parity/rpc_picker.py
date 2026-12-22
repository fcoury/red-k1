"""Compare RPC picker replies, rendered choices and the receiving plugin's event stream."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpc_status import ALPHA, ZULU
from rpc_ui import check

ESC, DOWN, UP, ENTER, F1 = "\x1b", "\x1b[B", "\x1b[A", "\r", "\x1bOP"
OPEN = "red/PickerOpen"
ALPHA_ITEM = {"id": "alpha", "label": "Alpha"}
BETA = {"id": "beta", "label": "Beta", "detail": "second", "data": {"profile": "release"}}
ITEMS = [ALPHA_ITEM, BETA, {"id": "other", "label": "Other item", "data": [None, True, "👋"]}]
CHOICES = {"id": "targets", "title": "Choose a target", "items": ITEMS}


def picker(items=ITEMS, owner=ALPHA, **opts):
    return owner, OPEN, {**CHOICES, "items": items, **opts}


def raw(fields):
    return ALPHA, OPEN, fields


def choices(n):
    return [{"id": str(i), "label": f"Entry {i:04d}"} for i in range(n)]


CASES = {
    "enter": [picker(), ENTER],
    "filter": [picker(), "bet", ENTER],
    "detail": [picker(), "second", ENTER, ESC],
    "down": [picker(), DOWN, DOWN, ENTER],
    "empty": [picker([]), ENTER, ESC],
    "no-match": [picker(), "miss", ENTER, ESC],
    "cancel": [picker(), "a", ESC],
    "control-c": [picker(), DOWN, "\x03"],
    "no-title": [raw({"id": "test", "items": ITEMS}), "a", ENTER],
    "null-title": [picker(title=None), DOWN, ENTER],
    "blank-title": [picker(title=""), ENTER],
    "duplicates": [picker([BETA, BETA | {"label": "Repeated", "detail": None, "data": False}]), DOWN, ENTER],
    "whitespace": [picker([{"id": "", "label": ""}, {"id": " ", "label": "word"}]), DOWN, ENTER],
    "unicode": [
        picker([{"id": "🚀", "label": "δé雪", "detail": "λ", "data": [1, "👋", {"x": False}]}]),
        "雪",
        ENTER,
    ],
    "resize": [picker(choices(52)), DOWN, [43, 13], "3", DOWN, [102, 32], UP, ENTER],
    "help": [picker(), F1, ESC, "bet", ENTER],
    "mouse-accept": [picker(), "\x1b[<0;45;6M\x1b[<0;45;6m" * 2],
    "wheel": [picker(choices(30)), "\x1b[<65;45;6M", "\x1b[<65;3;6M", ENTER],
    "mouse": [picker(), "\x1b[<0;45;8M\x1b[<0;45;8m", ESC],
    "refresh": [picker(), "Al", ENTER, picker(), "Bet", ENTER],
    "same-id": [picker(), DOWN, ENTER, picker(owner=ZULU), ESC, picker(), ENTER],
    "replace": [raw({"$batch": [CHOICES, CHOICES | {"id": "next", "title": "New", "items": [BETA]}]}), ENTER],
    "reject-replace": [raw({"$batch": [CHOICES, CHOICES | {"items": [None]}]}), DOWN, ENTER, ESC],
    "disconnect": [picker(title="to disconnect", owner=ZULU), "disconnect", picker(), DOWN, ENTER],
    "limit": [picker(choices(4096)), "4095", ENTER],
    "over": [picker(choices(4097)), ESC],
    "long-id": [picker(id="🌊" * 32), DOWN, ENTER],
    "empty-id": [picker(id="  "), ESC],
    "wrong-id": [picker(id="🌊" * 32 + "x"), ESC],
    "unknown-option": [picker(options={}), ESC],
    "bad-item": [picker([ALPHA_ITEM, {}]), ESC],
    "bad-label": [picker([ALPHA_ITEM | {"label": 2}]), ESC],
    "bad-type": [picker([None]), ESC],
    "bad-detail": [picker([BETA | {"detail": 12}]), ESC],
    "unknown-item": [picker([BETA | {"icon": "x"}]), ESC],
    "missing-items": [raw({"id": "item"}), ESC],
    "missing-id": [raw({"items": ITEMS}), ESC],
    "invalid-title": [picker(title=2), ESC],
    "null-args": [raw(None), ESC],
    "empty-list": [picker(items=None), ESC],
    "tuple": [picker([["id", "Label", "Narrative", [None, True, "ok"]]]), ENTER, ESC],
    "tuple-no-data": [picker([["short", "Simple"]]), ENTER, ESC],
    "tuple-short": [picker([["x"]]), ESC],
    "tuple-long": [picker([["x", "Ok", None, 3, 4]]), ESC],
    "tuple-bad": [picker([["id", 2]]), ESC],
    "replace-same": [raw({"$batch": [CHOICES, CHOICES | {"items": [BETA]}]}), ENTER],
    "invalid-id-valid-prefix": [picker(id="👋" * 32 + "x", items=[{}]), ESC],
    "no-title-help": [raw({"id": "go", "items": ITEMS}), F1, ESC, ESC],
    "help-cancel": [picker(), F1, "/cancel", ENTER, ENTER, ESC],
    "help-select": [picker(), DOWN, F1, "/select", ENTER, ENTER, ESC],
    "prompt-recall": [picker(), "bet", ENTER, picker(), "\x08", ENTER],
    "nav-controls": [picker(), "\x0e", "\x10", "\x0b", "\t", "\x1b[Z", ENTER],
    "edge": [picker(), UP, UP, DOWN, DOWN, DOWN, ENTER],
    "page": [picker(choices(46)), "\x1b[6~", "\x1b[5~", DOWN, ENTER],
    "meta": [picker(), "\x16", "\x13", "be", ENTER, ESC],
    "filter-unavailable": [picker(), "not-in-list", "\r", ESC],
    "focus-reset": [picker(), F1, ESC, "\x03"],
    "split-data": [
        picker(
            [
                {
                    "id": "t",
                    "label": "child",
                    "detail": None,
                    "data": {"tree": True, "description": "desc", "search_path": "test"},
                }
            ]
        ),
        "c",
        ENTER,
    ],
}


if __name__ == "__main__":
    check(__doc__, "picker", CASES)
