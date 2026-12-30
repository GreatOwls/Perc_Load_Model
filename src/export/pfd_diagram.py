"""The block diagrams of the .pfd export, worked out without PowerFactory; `pfd.py` makes its objects of them.

`split` cuts a DSL model's equations into its blocks, from which PowerFactory builds the model again. `layout` finds the
places of the blocks and signal lines on the page.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from itertools import pairwise

from export.pfd_models import DSL_INPUTS, DSL_OUTPUTS, DslModel

START_VALUES = "Initial values"
# In mm: the width of a block, the distance between its signals (PowerFactory's grid, so lines stay straight) and to its
# top and bottom, the distance between lines beside it, room for a signal's name, and the free edge of the page.
BOX, PIN, RIM, TRACK, LABEL, EDGE = 40.0, 5.0, 7.5, 4.0, 14.0, 10.0
PAGES = {"A4": (297.0, 210.0), "A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0)}


@dataclass
class Block:
    name: str
    column: int
    row: int
    lines: list[str] = field(default_factory=list)
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    params: list[str] = field(default_factory=list)
    states: list[str] = field(default_factory=list)
    internals: list[str] = field(default_factory=list)


def split(model: DslModel) -> tuple[list[str], list[Block]]:
    """(the lines that belong to the whole model, its blocks with their signals)."""
    general, blocks, target = [], {}, None
    for line in model.equations.splitlines():
        if line.startswith("# "):
            name, _, place = line[2:].partition(" | ")
            block = blocks.setdefault(name, Block(name, *map(int, place.split())))
            target = block.lines
        elif line.startswith("inc(") or target is None:
            target = general
            target.append(line)
        else:
            if target is general and not line.startswith("&"):
                target = block.lines if blocks else general
            target.append(line)
    blocks = list(blocks.values())
    code = {b.name: "\n".join(line for line in b.lines if not line.startswith("!")) for b in blocks}
    used = {b.name: list(dict.fromkeys(re.findall(r"[A-Za-z_]\w*", code[b.name]))) for b in blocks}
    made = {b.name: re.findall(r"^(\w+)\.? *=", code[b.name], re.MULTILINE) for b in blocks}
    all_made = {name for names in made.values() for name in names}
    # Only the inc() lines set these, so they keep their first value.
    constants = [n for n in model.internals if n not in all_made and any(n in names for names in used.values())]
    if constants:
        row = max(b.row for b in blocks) + 1
        start = Block(START_VALUES, 2, row, ["! From the load flow: the model's own Equations page sets them (inc)."])
        blocks.append(start)
        used[start.name], made[start.name] = [], constants
    source = {name: b for b in blocks for name in made[b.name] if name not in model.states}
    for b in blocks:
        signals = [n for n in used[b.name] if n in DSL_INPUTS or (n in source and source[n] is not b)]
        b.inputs = sorted(signals, key=lambda n: (0, 0) if n in DSL_INPUTS else (source[n].row, source[n].column))
        elsewhere = {n for other in blocks if other is not b for n in used[other.name]}
        b.outputs = [n for n in dict.fromkeys(made[b.name]) if n in source and (n in elsewhere or n in DSL_OUTPUTS)]
        b.params = [n for n in used[b.name] if n in model.params]
        b.states = [n for n in used[b.name] if n in model.states]
        b.internals = [n for n in dict.fromkeys(made[b.name]) if n in source and n not in b.outputs]
    return general, blocks


@dataclass
class Layout:
    """In mm from the lower left corner of the page."""

    page: str
    boxes: dict[str, tuple[float, float, float]]  # block: (centre x, centre y, height)
    pins: dict[str, tuple[list[float], list[float]]]  # block: (y of each input, y of each output)
    # signal: a line to each place it goes to, as ((block, pin), (block, pin), points). Block None is the border of
    # the page, where the model's inputs and outputs are.
    lines: dict[str, list[tuple[tuple, tuple, list[tuple[float, float]]]]]
    dots: list[tuple[float, float]]  # where the lines of one signal part


def layout(blocks: list[Block]) -> Layout:
    """Blocks stand in columns and rows. A line leaves a block on the right, runs up or down on a track of its own in the
    gap between two columns and enters a block on the left; to a block further on it takes a lane between two rows."""
    rows, last = sorted({b.row for b in blocks}), max(b.column for b in blocks)
    source, sinks = {}, {}
    for b in blocks:
        source.update({signal: (b, i) for i, signal in enumerate(b.outputs)})
    for b in blocks:
        for i, signal in enumerate(b.inputs):
            sinks.setdefault(signal, []).append((b, i))

    # How far each input and output is below the line its row stands on. What comes from the left neighbour runs straight.
    below = {}
    for b in blocks:
        straight = [i for i, signal in enumerate(b.inputs) if signal in source and source[signal][0].row == b.row
                    and source[signal][0].column == b.column - 1]
        level = (straight[0] if straight else (len(b.inputs) - 1) // 2, (len(b.outputs) - 1) // 2)
        below[b.name] = [[(i - at) * PIN for i in range(len(names))]
                         for at, names in zip(level, (b.inputs, b.outputs), strict=True)]
    extent = {name: (min(ins + outs) - RIM, max(ins + outs) + RIM) for name, (ins, outs) in below.items()}

    def start_column(signal):
        return source[signal][0].column if signal in source else 0

    # A lane for every signal with a sink that is not in the next column, in the gap above or below its own row.
    lanes = {i: [] for i in range(len(rows) + 1)}
    for signal, ends in sinks.items():
        far = [b for b, _pin in ends if b.column != start_column(signal) + 1]
        if far:
            own = rows.index((source[signal][0] if signal in source else ends[0][0]).row)
            lanes[own + (sum(rows.index(b.row) - own for b in far) > 0)].append(signal)
    y, row_y, lane_y = 0.0, {}, {}
    for i in range(len(rows) + 1):
        for signal in lanes[i]:
            y += PIN
            lane_y[signal] = y
        y += PIN
        if i < len(rows):
            in_row = [extent[b.name] for b in blocks if b.row == rows[i]]
            row_y[rows[i]] = math.ceil((y - min(top for top, _bottom in in_row)) / PIN) * PIN
            y = math.ceil((row_y[rows[i]] + max(bottom for _top, bottom in in_row)) / PIN) * PIN
    end_y = {(signal, b.name): row_y[b.row] + below[b.name][0][i] for signal, ends in sinks.items() for b, i in ends}
    start_y = {signal: row_y[b.row] + below[b.name][1][i] for signal, (b, i) in source.items()}
    entering = [signal for signal in DSL_INPUTS if signal in sinks and signal not in source]
    for signal in entering:
        start_y[signal] = next(end_y[signal, b.name] for b, _pin in sinks[signal] if b.column == 1)

    # The signals that need a track in each gap, in an order that keeps lines of different signals apart.
    tracks = {column: [] for column in range(last + 1)}
    for signal, ends in sinks.items():
        here = start_column(signal)
        gaps = {b.column - 1 for b, _pin in ends}
        if gaps != {here} or any(end_y[signal, b.name] != start_y[signal] for b, _pin in ends):
            for gap in gaps | {here}:
                tracks[gap].append(signal)
    for gap, signals in tracks.items():
        left = {start_y[s]: s for s in signals if start_column(s) == gap}
        right = {end_y[s, b.name]: s for s in signals for b, _pin in sinks[s] if b.column == gap + 1}
        before = {s: {left[y] for y in left if right.get(y) == s and left[y] != s} for s in signals}
        ordered = []
        while waiting := [s for s in signals if s not in ordered]:
            free = [s for s in waiting if before[s] <= set(ordered)]
            if not free:
                raise ValueError(f"The lines {waiting} between columns {gap} and {gap + 1} cannot be kept apart.")
            ordered.append(free[0])
        tracks[gap] = ordered

    x, column_x, track_x = EDGE, {}, {}  # column_x: the left side of the column
    for gap in range(last + 1):
        x += PIN
        for signal in tracks[gap]:
            track_x[signal, gap] = x
            x += TRACK
        x += LABEL
        if gap < last:
            column_x[gap + 1] = x
            x += BOX
    page, (width, depth) = next((p, size) for p, size in PAGES.items() if x + EDGE <= size[0] and y + 2 * EDGE <= size[1])
    right, top = (width - x - EDGE) / 2, round((depth + y) / 2 / PIN) * PIN  # puts the drawing in the middle of the page

    def on_page(points):
        placed = [(px + right, top - py) for px, py in points]
        return [p for i, p in enumerate(placed) if i == 0 or p != placed[i - 1]]

    lines = {}
    for signal, ends in sinks.items():
        here, y0 = start_column(signal), start_y[signal]
        origin = (source[signal][0].name, source[signal][1]) if signal in source else (None, DSL_INPUTS.index(signal))
        x0 = column_x[here] + BOX if here else -right
        for b, i in ends:
            y1, gap = end_y[signal, b.name], b.column - 1
            points = [(x0, y0)]
            if (signal, here) in track_x:
                points.append((track_x[signal, here], y0))
                if gap != here:
                    points += [(track_x[signal, here], lane_y[signal]), (track_x[signal, gap], lane_y[signal])]
                points.append((track_x[signal, gap], y1))
            points.append((column_x[b.column], y1))
            lines.setdefault(signal, []).append((origin, (b.name, i), on_page(points)))
    for i, signal in enumerate(DSL_OUTPUTS):
        if signal not in sinks:
            b, pin = source[signal]
            ends = [(column_x[b.column] + BOX, start_y[signal]), (width - right, start_y[signal])]
            lines[signal] = [((b.name, pin), (None, i), on_page(ends))]
    boxes, pins = {}, {}
    for b in blocks:
        (high, low), base = extent[b.name], top - row_y[b.row]
        boxes[b.name] = (column_x[b.column] + BOX / 2 + right, base - (high + low) / 2, low - high)
        pins[b.name] = tuple([base - offset for offset in offsets] for offsets in below[b.name])
    return Layout(page, boxes, pins, lines, [dot for parts in lines.values() for dot in _dots(parts)])


def _dots(parts):
    """The corners of a signal's lines from which it goes on in three or four directions."""
    pieces = [(p, q) for _start, _end, points in parts for p, q in pairwise(points)]
    dots = []
    for x, y in dict.fromkeys(p for piece in pieces for p in piece):
        ways = set()
        for (x0, y0), (x1, y1) in pieces:
            if y0 == y == y1:
                ways |= {way for way, there in (("left", min(x0, x1) < x), ("right", max(x0, x1) > x))
                         if there and min(x0, x1) <= x <= max(x0, x1)}
            elif x0 == x == x1:
                ways |= {way for way, there in (("down", min(y0, y1) < y), ("up", max(y0, y1) > y))
                         if there and min(y0, y1) <= y <= max(y0, y1)}
        if len(ways) > 2:
            dots.append((x, y))
    return dots
