"""Exercise attributed RPC mutations and recovery through two real plugin connections."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpc_documents import ALPHA, ZULU, ESC, call, compare, create, result, show, snapshot, watch


def point(line, column):
    return {"line": line, "character": column}


def edit(start=0, end=3, text="ONE", original="one", line=0):
    patch = {"range": {"start": point(line, start), "end": point(line, end)}, "text": text}
    if original is not None:
        patch["expected_text"] = original
    return patch


def apply(step, edits=None, owner=ALPHA, **opts):
    params = {"document_id": result(step), "expected_revision": result(step, "revision"),
              "edits": [edit()] if edits is None else edits}
    return call("Apply", params | opts, owner)


def undo(step, transaction, owner=ALPHA, **opts):
    return call("Undo", dict(document_id=result(step), transaction_id=result(transaction, "transaction_id")) | opts, owner)


NEXT = ":e other.txt\r"
SAVE = ":w! checked.txt\r"
CASES = {
    "ordinary": [snapshot(), apply(0), snapshot(), undo(0, 1), snapshot(), SAVE],
    "implicit": [snapshot(), call("Apply", {"expected_revision": "0", "edits": [edit()]}),
                 snapshot(), call("Undo", {"transaction_id": result(1, "transaction_id")}), snapshot()],
    "anchored": ["2j", "$", snapshot(), apply(2), snapshot(), undo(2, 3), snapshot()],
    "multi": [snapshot(), watch(0), apply(0, [edit(0, 4, "last line", "last", 2), edit(),
                                            edit(4, 5, "⭐", "👋")], label="Example"),
              snapshot(), undo(0, 2), snapshot(), "\x12", snapshot(), SAVE],
    "unicode-edits": [snapshot(), apply(0, [edit(6, 8, "é", "é"), edit(4, 5, "💡", "👋")]),
                snapshot(), undo(0, 1), snapshot()],
    "after-cursor": ["w", snapshot(), apply(1, [edit(0, 0, "before ", "")]), snapshot(), undo(1, 2), snapshot()],
    "new-line": ["w", snapshot(), apply(1, [edit(0, 0, "zero\n", "")]), snapshot(), undo(1, 2), snapshot()],
    "end-cursor": ["$", snapshot(), apply(1, [edit(0, 12, "tail", None)]), snapshot(), undo(1, 2), snapshot()],
    "zero-changes": [snapshot(), apply(0, [edit(0, 0, "", "")]), snapshot(), call("Undo", {"transaction_id":"none"})],
    "same-site": [snapshot(), apply(0, [edit(0, 0, "first ", ""), edit(0, 0, "second ", "")]),
                  snapshot(), undo(0, 1), snapshot()],
    "undo-owner": [snapshot(), apply(0), undo(0, 1, ZULU), snapshot(), undo(0, 1), snapshot()],
    "stale": [snapshot(), "x", apply(0), snapshot(), "u", snapshot()],
    "rejected": [snapshot(), apply(0, []), apply(0, [edit(0, 3, "one")]),
                 apply(0, [edit(original="old")]), apply(0, [edit(3, 1, original=None)]),
                 apply(0, [edit(end=99)]), apply(0, [edit(line=99)]),
                 apply(0, [edit(), edit(1, 3, "ne", "ne")]), snapshot(), SAVE],
    "partial": [snapshot(), apply(0, [edit(), edit(0, 6, "changed", "stale", 1)]), snapshot()],
    "undo-stale": [snapshot(), apply(0), "A!" + ESC, undo(0, 1), snapshot(), "u",
                   undo(0, 1), snapshot()],
    "unknown-transaction": [snapshot(), call("Undo", {"transaction_id": "nope"}),
                            "x", call("Undo", {"transaction_id": "nope"}), snapshot()],
    "other-blocked": [snapshot(), NEXT, apply(0), snapshot(), snapshot(document_id=result(0))],
    "other-allowed": [snapshot(), NEXT, snapshot(), apply(0, allow_inactive=True), snapshot(),
                      snapshot(document_id=result(0)), undo(0, 3), undo(0, 3, allow_inactive=True),
                      snapshot(), snapshot(document_id=result(0))],
    "other-path": [snapshot(), NEXT, call("Apply", {"path": "demo.txt", "expected_revision": "0",
                   "edits": [edit()]}), snapshot(), snapshot(path="demo.txt"),
                   call("Undo", {"path": "demo.txt", "transaction_id": result(2, "transaction_id")}), snapshot()],
    "mismatch": [snapshot(), NEXT, apply(0, path="other.txt", allow_inactive=True),
                 apply(0, path="missing"), snapshot(), snapshot(path="demo.txt")],
    "multiple-documents": [snapshot(), apply(0), NEXT, snapshot(),
                           apply(3, [edit(0, 5, "OTHER", "other")]), snapshot(),
                           undo(0, 1, allow_inactive=True), undo(3, 4), snapshot(), snapshot(path="demo.txt")],
    "generated": [create(), snapshot(document_id=result(0)),
                  apply(1, [edit(0, 5, "changed", "first")], allow_inactive=True),
                  show(0), snapshot(), undo(1, 2), snapshot(), "u", snapshot()],
    "closed": [snapshot(), NEXT, snapshot(), ":bd!\r", apply(2, allow_inactive=True),
               call("Undo", {"transaction_id": "any", "document_id": result(2)}), snapshot()],
    "delayed-implicit": [snapshot(), call("Apply", {"expected_revision": "0", "edits": [edit()], "$during": [NEXT]}),
                         snapshot(), snapshot(path="demo.txt")],
    "delayed-closed": [snapshot(), apply(0, allow_inactive=True, **{"$during": [NEXT, ":b#\r", ":bd!\r"]}),
                       snapshot()],
    "delayed-id": [snapshot(), apply(0, **{"$during": [NEXT]}), snapshot(), snapshot(path="demo.txt")],
    "delayed-explicit": [snapshot(), apply(0, allow_inactive=True, **{"$during": [NEXT, "iUser"]}),
                         "!", ESC, snapshot(), "u", snapshot(), snapshot(path="demo.txt")],
    "delayed-stale": [snapshot(), apply(0, **{"$during": ["iUser"]}), "!", ESC, snapshot(), "u", snapshot()],
    "delayed-undo": [snapshot(), apply(0), undo(0, 1, **{"$during": ["iUser"]}), "!", ESC, snapshot(),
                     "u", snapshot(), undo(0, 1), snapshot()],
    "delayed-implicit-undo": [snapshot(), apply(0), call("Undo", {"transaction_id": result(1, "transaction_id"),
                              "$during": [NEXT]}), snapshot(), snapshot(path="demo.txt")],
    "undo-background": [snapshot(), apply(0), undo(0, 1, allow_inactive=True, **{"$during": [NEXT, "iUser"]}),
                        "!", ESC, snapshot(), "u", snapshot(), snapshot(path="demo.txt")],
    "tuple-edits": [snapshot(), apply(0, [[[[0, 0], [0, 3]], "tuple", "one"]]), snapshot()],
    "tuple-invalid": [call("Apply", {"expected_revision": "0", "edits": [p]}) for p in (
        [], [{}], [[[0, 0], [0, 3]], "ONE"], [edit()["range"], "ONE", "one", "ignored"],
        {"range": [[], []], "text": "x"}, {"range": [{"line": 0}, [0, 3]], "text": "x"},
        {"range": [0, 2, 3], "text": "x"},
    )],
    "bad-apply": [call("Apply", p) for p in (
        None, {}, {"edits": []}, {"expected_revision": "0"}, {"expected_revision": 0, "edits": []},
        {"expected_revision": "before", "edits": []}, {"expected_revision": "0", "edits": None},
        {"edits": [], "unknown": 0}, {"edits": [], "label": None}, {"allow_inactive": 1},
    )],
    "bad-undo": [call("Undo", p) for p in (
        None, {}, {"path": "other.txt"}, {"transaction_id": None}, {"owner": "alpha-status"},
        {"transaction_id": 2}, {"transaction_id": "", "document_id": []}, {"allow_inactive": None},
    )],
    "bad-edits": [call("Apply", {"expected_revision": "0", "edits": [p]}) for p in (
        None, 1, {}, {"text": "a"}, {"range": None}, {"range": {}}, {"range": {"start": []}},
        {"range": {"start": {"character": 2}}}, {"range": {"start": {"line": -1, "character": 2}}},
        {"range": edit()["range"]}, edit() | {"extra": True}, edit() | {"text": None},
        edit() | {"expected_text": 7},
    )],
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show, CASES)
