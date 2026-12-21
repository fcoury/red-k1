"""Deliver the same input through each editor's terminal attachment."""

import re
import time


def grid(editor):
    return editor.screen.split("\n"), editor.cursor, editor.native_cursor


# Compare the painted cells, including the selected row and bold matches.
# The session client serializes true-color foreground and background per run.
MENU_ROW = re.compile(r"╭[^╮]*╮|│[^│]*│|╰[^╯]*╯")
STYLE = re.compile(rb"\x1b\[0;((?:[134];)*)38;2;(\d+;\d+;\d+);48;2;(\d+;\d+;\d+)m([^\x1b]+)")


def styled_cells(ed):
    cells = []
    for row in range(1, ed.rows + 1):
        x = 0
        for flags, fg, bg, run in STYLE.findall(ed.ansi_rows[row]):
            for ch in run.decode():
                cells.append((row, x, ch, flags, fg, bg))
                x += 1
        assert x, (row, ed.ansi_rows[row])
    return cells


def saved_grid(ed, source):
    root = source.parent
    # Normalize only the generated session directory in the save message.
    rows, cursor, native = grid(ed)
    cells = styled_cells(ed)
    if root.name in rows[-1]:
        assert rows[-1].startswith(f'✓ "{source}"'), rows[-1]
        rows[-1] = rows[-1].replace(root.name, "#" * len(root.name))
        cells = [
            (y, x, rows[-1][x], *style) if y == ed.rows and x < len(rows[-1]) else (y, x, ch, *style)
            for y, x, ch, *style in cells
        ]
    return rows, cursor, native, cells


def menu_grid(ed, pattern=MENU_ROW):
    colors = []
    for row, text in enumerate(ed.screen.split("\n"), 1):
        border = pattern.search(text)
        if not border:
            continue
        cells = []
        for flags, fg, bg, run in STYLE.findall(ed.ansi_rows[row]):
            cells.extend([(flags, fg, bg)] * len(run.decode()))
        assert len(cells) >= border.end(), (text, cells)
        colors.extend((row, col, cells[col]) for col in range(*border.span()))
    return (*grid(ed), colors)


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
    if old[1:3] != new[1:3]:
        return f"cursors differ, Red {old[1:3]}, K1 {new[1:3]}"
    for a, b in zip(old[3], new[3]):
        if a != b:
            return f"styles differ, Red {a!r}, K1 {b!r}"
    return f"styled cell counts differ, Red {len(old[3])}, K1 {len(new[3])}"


SGR = re.compile(r"\x1b\[([0-9;]*)m")


def tmux_rows(raw):
    """Decode tmux capture-pane -ep into text and attributes by code point."""
    state = {}
    for line in raw.splitlines():
        cells = []
        previous = 0
        for match in SGR.finditer(line):
            cells.extend([tuple(sorted(state.items()))] * (match.start() - previous))
            previous = match.end()
            values = [int(p or 0) for p in match[1].split(";")]
            while values:
                code = values.pop(0)
                if code == 0:
                    state.clear()
                elif code in (38, 48):
                    assert values[:1] == [2]
                    state[code] = tuple(values[1:4])
                    del values[:4]
                elif code in (39, 49):
                    state.pop(code - 1, None)
                elif code == 22:
                    state.pop(1, None)
                elif code in (23, 24, 27):
                    state.pop(code - 20, None)
                else:
                    state[code] = True
        cells.extend([tuple(sorted(state.items()))] * (len(line) - previous))
        yield SGR.sub("", line), cells
