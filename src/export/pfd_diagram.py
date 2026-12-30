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

# In mm: the width of a block, the distance between its signals (PowerFactory's grid, so lines stay straight) and to its
# top and bottom, the distance between lines beside it, room for a signal's name, and the free edge of the page. ROUND is
# the diameter of a sum or product.
BOX, PIN, RIM, TRACK, LABEL, EDGE, ROUND = 35.0, 5.0, 7.5, 3.0, 12.0, 8.0, 10.0
# The numbers PowerFactory gives to the sides of a sum or product.
LEFT, BOTTOM, RIGHT, TOP = range(4)
# No larger page: PowerFactory loses the points of a line that lie beyond 1000 mm.
PAGES = {"A4": (297.0, 210.0), "A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0)}
ICONS = {"limiter": 26.0, "deadband": 26.0, "switch": BOX}  # their widths


@dataclass
class Block:
    name: str
    column: int
    row: int
    symbol: str = ""  # what `pfd_symbols.py` draws in it; without one it shows its name
    colour: str = ""
    lines: list[str] = field(default_factory=list)
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    params: list[str] = field(default_factory=list)
    states: list[str] = field(default_factory=list)
    internals: list[str] = field(default_factory=list)

    @property
    def round(self) -> bool:
        """A sum or product: PowerFactory's own element, with one equation."""
        return self.symbol[:1] in ("Σ", "×", "π")

    @property
    def sides(self) -> list[int]:
        """Where the inputs of a sum or product enter it, in the order of its equation."""
        return [LEFT, BOTTOM] if self.symbol.endswith("below") else [LEFT, TOP, BOTTOM]

    @property
    def width(self) -> float:
        if self.round:
            return ROUND
        if not self.symbol:
            return BOX
        text = max(20.0, 6 + 2.2 * max(map(len, self.symbol.split(" / "))))
        return ICONS.get(self.symbol.split()[0], min(BOX, text))


def split(model: DslModel) -> tuple[list[str], list[Block]]:
    """(the lines that belong to the whole model, its blocks with their signals)."""
    general, blocks, target = [], {}, None
    for line in model.equations.splitlines():
        if line.startswith("# "):
            name, *more = (part.strip() for part in line[2:].split("|"))
            if more:
                blocks[name] = Block(name, *map(int, more[0].split()), *more[1:])
            block = blocks[name]
            target = block.lines
        elif target is None or (line.startswith("inc(") and line.split(" = ")[1] not in DSL_INPUTS):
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
    source = {name: b for b in blocks for name in made[b.name] if name not in model.states}
    for b in blocks:
        signals = [n for n in used[b.name] if n in DSL_INPUTS or (n in source and source[n] is not b)]
        b.inputs = signals if b.round else sorted(
            signals, key=lambda n: (0, 0) if n in DSL_INPUTS else (source[n].row, source[n].column))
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
    top: float  # of the blocks and lines; the heading is above it
    boxes: dict[str, tuple[float, float, float, float]]  # block: (centre x, centre y, width, height)
    pins: dict[str, tuple[list[tuple], list[tuple]]]  # block: (place of each input, place of each output)
    # signal: a line to each place it goes to, as ((block, pin), (block, pin), points). Block None is the border of
    # the page, where the model's inputs and outputs are.
    lines: dict[str, list[tuple[tuple, tuple, list[tuple[float, float]]]]]
    dots: list[tuple[float, float]]  # where the lines of one signal part


def layout(blocks: list[Block], heading: float = 0.0) -> Layout:
    """Blocks stand in columns and rows, with `heading` mm free above them. A line leaves a block on the right, runs up or
    down on a track of its own in the gap between two columns and enters a block on the left; to a block further on it
    takes a lane between two rows. Sums and products also have inputs at their top and bottom."""
    rows, last = sorted({b.row for b in blocks}), max(b.column for b in blocks)
    source = {signal: (b, i) for b in blocks for i, signal in enumerate(b.outputs)}
    sinks = {}
    for b in blocks:
        for i, signal in enumerate(b.inputs):
            sinks.setdefault(signal, []).append((b, i))

    # The model's inputs come in at the border, in the row of a block that uses them: one in the first column if there is.
    entering = {signal: min(ends, key=lambda end: end[0].column > 1) for signal, ends in sinks.items() if signal not in source}

    def start_column(signal):
        return source[signal][0].column if signal in source else 0

    def start_row(signal):
        return (source if signal in source else entering)[signal][0].row

    def free(signal, row, column):
        """Whether the signal starts in this row with nothing between it and the column."""
        return (signal in source or signal in entering) and start_row(signal) == row and start_column(signal) < column and not [
            b for b in blocks if b.row == row and start_column(signal) < b.column < column]

    # How far each input and output is below the line its row stands on. What comes from the left neighbour runs straight.
    below = {}
    for b in blocks:
        straight = [i for i, signal in enumerate(b.inputs) if free(signal, b.row, b.column)]
        level = (straight[0] if straight else (len(b.inputs) - 1) // 2, (len(b.outputs) - 1) // 2)
        below[b.name] = [[(i - at) * PIN for i in range(len(names))]
                         for at, names in zip(level, (b.inputs, b.outputs), strict=True)]
        if b.round:
            below[b.name] = [[{LEFT: 0.0, TOP: -ROUND / 2, BOTTOM: ROUND / 2}[side] for side in b.sides[:len(b.inputs)]], [0.0]]
    extent = {b.name: (-ROUND / 2, ROUND / 2) if b.round else (
        min(map(min, filter(None, below[b.name]))) - RIM, max(map(max, filter(None, below[b.name]))) + RIM) for b in blocks}

    # The way of each line: "track" (to the next column), "straight" (along its row), "corner" (along its row to the
    # middle of a sum in the row above or below), or the number of the gap between rows in which it has a lane.
    way = {}
    for signal, ends in sinks.items():
        lanes_of = [(b, i) for b, i in ends if not b.round or b.sides[i] == LEFT]
        far = [b for b, i in lanes_of if b.column != start_column(signal) + 1 and not free(signal, b.row, b.column)]
        own = rows.index(start_row(signal))
        lane = own + (sum(rows.index(b.row) - own for b in far) > 0)
        for b, i in ends:
            if (b, i) in lanes_of:
                way[signal, b.name] = lane if b in far else "straight" if b.column > start_column(signal) + 1 else "track"
                continue
            at, step = rows.index(b.row), -1 if b.sides[i] == TOP else 1
            beside = rows[at + step] if 0 <= at + step < len(rows) else None
            corner = start_column(signal) < b.column and free(signal, beside, b.column + 1)
            way[signal, b.name] = "corner" if corner else at + (step > 0)
    lanes = {i: {} for i in range(len(rows) + 1)}
    for signal, ends in sinks.items():
        for b, i in ends:
            if isinstance(gap := way[signal, b.name], int):
                # A lane to the bottom of a sum lies above the others, one to the top below them: they do not touch.
                side = b.sides[i] if b.round else LEFT
                lanes[gap].setdefault(signal, []).append({BOTTOM: -1, TOP: 1}.get(side, 0))
    y, row_y, lane_y = 0.0, {}, {}
    for i in range(len(rows) + 1):
        for signal in sorted(lanes[i], key=lambda signal: sum(lanes[i][signal])):
            y += PIN
            lane_y[signal, i] = y
        y += PIN
        if i < len(rows):
            in_row = [extent[b.name] for b in blocks if b.row == rows[i]]
            row_y[rows[i]] = math.ceil((y - min(top for top, _bottom in in_row)) / PIN) * PIN
            y = math.ceil((row_y[rows[i]] + max(bottom for _top, bottom in in_row)) / PIN) * PIN
    end_y = {(signal, b.name): row_y[b.row] + below[b.name][0][i] for signal, ends in sinks.items() for b, i in ends}
    start_y = {signal: row_y[b.row] + below[b.name][1][i] for signal, (b, i) in source.items()}
    start_y |= {signal: end_y[signal, b.name] for signal, (b, _pin) in entering.items()}

    # The signals that need a track in each gap, in an order that keeps lines of different signals apart.
    tracks = {column: [] for column in range(last + 1)}
    for signal, ends in sinks.items():
        here, gaps = start_column(signal), set()
        for b, i in ends:
            route = way[signal, b.name]
            if isinstance(route, int):
                gaps |= {here} if b.round and b.sides[i] != LEFT else {here, b.column - 1}
            elif route == "track" and end_y[signal, b.name] != start_y[signal]:
                gaps.add(here)
        for gap in gaps:
            tracks[gap].append(signal)
    for gap, signals in tracks.items():
        left = {start_y[s]: s for s in signals if start_column(s) == gap}
        right = {end_y[s, b.name]: s for s in signals for b, i in sinks[s]
                 if b.column == gap + 1 and not (b.round and b.sides[i] != LEFT)}
        before = {s: {left[y] for y in left if right.get(y) == s and left[y] != s} for s in signals}
        ordered = []
        while waiting := [s for s in signals if s not in ordered]:
            ready = [s for s in waiting if before[s] <= set(ordered)]
            if not ready:
                raise ValueError(f"The lines {waiting} between columns {gap} and {gap + 1} cannot be kept apart.")
            ordered.append(ready[0])
        tracks[gap] = ordered

    x, middle, track_x = EDGE, {}, {}  # middle: the centre of the column
    for gap in range(last + 1):
        x += PIN
        for signal in tracks[gap]:
            track_x[signal, gap] = x
            x += TRACK
        x += LABEL
        if gap < last:
            wide = max(b.width for b in blocks if b.column == gap + 1)
            middle[gap + 1] = x + wide / 2
            x += wide
    page, (width, depth) = next((p, size) for p, size in PAGES.items()
                                if x + EDGE <= size[0] and y + heading + 2 * EDGE <= size[1])
    # This puts the drawing in the middle of the page.
    right, top = (width - x - EDGE) / 2, round((depth + y - heading) / 2 / PIN) * PIN

    def on_page(points):
        placed = [(px + right, top - py) for px, py in points]
        return [p for i, p in enumerate(placed) if i == 0 or p != placed[i - 1]]

    lines = {}
    for signal, ends in sinks.items():
        here, y0 = start_column(signal), start_y[signal]
        origin = (source[signal][0].name, source[signal][1]) if signal in source else (None, DSL_INPUTS.index(signal))
        x0 = middle[here] + source[signal][0].width / 2 if here else -right
        for b, i in ends:
            y1, gap, route = end_y[signal, b.name], b.column - 1, way[signal, b.name]
            x1 = middle[b.column] - (b.width / 2 if not b.round or b.sides[i] == LEFT else 0)
            points = [(x0, y0)]
            if route == "corner":
                points.append((x1, y0))
            elif isinstance(route, int):
                lane = lane_y[signal, route]
                points += [(track_x[signal, here], y0), (track_x[signal, here], lane)]
                points += [(x1, lane)] if b.round and b.sides[i] != LEFT else [
                    (track_x[signal, gap], lane), (track_x[signal, gap], y1)]
            elif y0 != y1:
                points += [(track_x[signal, here], y0), (track_x[signal, here], y1)]
            points.append((x1, y1))
            lines.setdefault(signal, []).append((origin, (b.name, i), on_page(points)))
    for i, signal in enumerate(DSL_OUTPUTS):
        if signal not in sinks:
            b, pin = source[signal]
            ends = [(middle[b.column] + b.width / 2, start_y[signal]), (width - right, start_y[signal])]
            lines[signal] = [((b.name, pin), (None, i), on_page(ends))]
    boxes, pins = {}, {}
    for b in blocks:
        (high, low), base, x = extent[b.name], top - row_y[b.row], middle[b.column] + right
        boxes[b.name] = (x, base - (high + low) / 2, b.width, low - high)
        pins[b.name] = tuple([(x + way * (0 if offset and b.round else b.width / 2), base - offset) for offset in offsets]
                             for way, offsets in zip((-1, 1), below[b.name], strict=True))
    return Layout(page, top, boxes, pins, lines, [dot for parts in lines.values() for dot in _dots(parts)])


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
