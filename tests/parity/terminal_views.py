"""Deliver the same input through each editor's terminal attachment."""

import time


def grid(editor):
    return editor.screen.split("\n"), editor.cursor, editor.native_cursor


def capture(editor, steps, snapshot=grid):
    editor.send("q")
    editor.wait(lambda: "Take the guided tour" not in editor.screen)
    frames = []
    for step in steps:
        if isinstance(step, tuple):
            editor.resize(*step)
        else:
            editor.send(step, frame=False)
        # A key can produce zero or several frames, including plugin replies.
        stop = time.monotonic() + 0.15
        while time.monotonic() < stop:
            editor.pump()
        assert editor.proc.poll() is None, (step, editor.screen)
        frames.append(snapshot(editor))
    return frames


def difference(old, new):
    if old == new:
        return None
    for i, (a, b) in enumerate(zip(old[0], new[0]), 1):
        if a != b:
            return f"row {i}\n  Red {a!r}\n  K1  {b!r}"
    if len(old[0]) != len(new[0]):
        return f"row counts differ, Red {len(old[0])}, K1 {len(new[0])}"
    return f"Red {old[1:]}, K1 {new[1:]}"
