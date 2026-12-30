"""What the blocks of the .pfd export's diagrams look like: fractions, icons and colours like those in PSS/E's and
PowerWorld's block diagrams of the models. `drawing` writes them as the elements of a PowerFactory annotation layer, which
lies below PowerFactory's own blocks and lines.
"""

from __future__ import annotations

import re

from export.pfd_diagram import BOTTOM, LABEL, LEFT, PAGES, ROUND, TOP, Block, Layout
from export.pfd_models import DSL_INPUTS, DslModel
from export.pfd_variables import variable
from load_models.base import nominal_hz

HEADING = 50.0  # mm above the blocks for the title, the states and the notes
# PowerFactory shows 255, 255, 255 as grey.
WHITE, BLACK, GREEN, PURPLE, ORANGE = "254, 254, 254", "0, 0, 0", "0, 140, 60", "112, 48, 160", "197, 90, 17"
FILLS = {"": WHITE, "green": "198, 217, 176", "blue": "189, 215, 238", "yellow": "255, 255, 0",
         "grey": "242, 242, 242", "black": BLACK, "boundary": "252, 228, 214"}
_INITIAL = ("Vinit = u, p and q = the measured MW and Mvar of the load, in the initial condition", "MWinit, Mvarinit = MW and Mvar the electronics draw in the initial condition")
_NOTES = {
    "dll": ("MBase = MWinit / LFM", *_INITIAL, "Vterm = u, Vfilt = vf (the output of state xv)",
            "pini, qini: also divided by Vinit^NPA and Vinit^NQA",
            "Frequency: 60 Hz at fe = 1 pu"),
    "standard": ("MBase = MWinit / Ldfact", *_INITIAL, "Mvarinit = QPratio · MWinit",
                 "Qx = the rest of the load flow's Mvar, a fixed shunt", "Vterm = u, Vfilt = vf (the output of state xv)"),
}


def _line(*points, colour=BLACK, thickness=0.3):
    way = ", ".join(f"{{{x:.2f}, {y:.2f}}}" for x, y in points)
    return f"Line(points = {{{way}}}, color = {{{colour}}}, thickness = {thickness})"


def _shape(kind, x, y, width, height, fill="", more=""):
    return (f"{kind}(lineColor = {{0, 0, 0}}, fillColor = {{{FILLS[fill]}}}, fillPattern = FillPattern.Solid, lineThickness = "
            f"0.3, extent = {{{{{x - width / 2:.2f}, {y - height / 2:.2f}}}, {{{x + width / 2:.2f}, {y + height / 2:.2f}}}}}{more})")


def _text(x, y, text, size=12, colour=None, align="Center", style="Italic"):
    """`y` is the middle of the text, `x` the point it is aligned to. Initial values are green."""
    colour = colour or (GREEN if "init" in text else BLACK)
    left, right = {"Left": (0, 100), "Center": (-50, 50), "Right": (-100, 0)}[align]
    return (f'Text(origin = {{{x:.2f}, {y:.2f}}}, textString = "{text}", extent = {{{{{left}, -3}}, {{{right}, 3}}}}, fontSize '
            f'= {size}, fontName = "Cambria", textStyle = {{TextStyle.{style}}}, textColor = {{{colour}}}, '
            f"horizontalAlignment = TextAlignment.{align})")


def _symbol(block: Block, x, y, width, height):
    """The drawing inside a block's outline."""
    symbol = block.symbol
    kind, _, names = symbol.partition(" ")
    if block.round:
        signs = {LEFT: (-ROUND / 2 - 2, 2.2), TOP: (-2.2, ROUND / 2 + 2), BOTTOM: (-2.2, -ROUND / 2 - 2)}
        plus = [signs[side] for side in block.sides[:len(block.inputs)]] if kind == "Σ" else []
        return [_text(x, y, kind, 16, style="Bold"), *(_text(x + dx, y + dy, "+", 10) for dx, dy in plus)]
    if kind in ("limiter", "deadband"):
        low, high = names.split(", ")
        if kind == "limiter":
            curve = [_line((x - 9, y - 3.5), (x - 4, y - 3.5), (x + 4, y + 3.5), (x + 9, y + 3.5), thickness=0.5)]
            return [*curve, _text(x + 3, y + 5.8, high, 9, ORANGE), _text(x - 3, y - 5.8, low, 9, ORANGE)]
        return [_line((x - 10, y + 1), (x + 10, y + 1), thickness=0.15), _line((x, y - 4), (x, y + 6), thickness=0.15),
                _line((x - 8, y - 4), (x - 3, y + 1), (x + 3, y + 1), (x + 8, y + 6), thickness=0.5),
                _text(x, y - 5.8, f"{low}, {high}", 9)]
    if kind == "switch":
        return [_text(x - 9.5, y + 4, "Δω = fe − 1", 9), _text(x - 9.5, y - 4, "0", 9),
                _line((x, y + 4), (x + 3, y + 4)), _line((x, y - 4), (x + 3, y - 4)),
                _line((x + 3, y + 4), (x + 10, y), (x + 15, y), thickness=0.5),
                *(_shape("Ellipse", x + dx, y + dy, 1.2, 1.2, "black") for dx, dy in ((3, 4), (3, -4), (10, 0))),
                _text(x + 9.5, y + 5.5, "Vterm ≥ 0.7", 8), _text(x + 9.5, y - 5.5, "Vterm < 0.7", 8)]
    if power := re.fullmatch(r"\((.+) / (.+)\)\^(\w+)", symbol):
        top, bottom, exponent = power.groups()
        return [*_fraction(x - 2.5, y, top, bottom, 13),
                *(_line(*((x - 2.5 + way * dx, y + dy) for dx, dy in ((7.5, 6), (8.7, 3), (9, 0), (8.7, -3), (7.5, -6))))
                  for way in (-1, 1)), _text(x + 7, y + 5.5, exponent, 10, align="Left")]
    if power := re.fullmatch(r"(\w+)\^(\w+)", symbol):
        return [_text(x + 1.5, y, power[1], 13, align="Right"), _text(x + 2, y + 2.5, power[2], 9, align="Left")]
    if " / " in symbol:
        return _fraction(x, y, *symbol.split(" / "), width - 5)
    return [_text(x, y, symbol, 13)]


def _fraction(x, y, top, bottom, width):
    return [_line((x - width / 2, y), (x + width / 2, y)), _text(x, y + 3.2, top), _text(x, y - 3.2, bottom)]


def drawing(model_id: str, model: DslModel, blocks: list[Block], plan: Layout) -> list[str]:
    """The elements of the annotation layer, the first one on top."""
    (wide, _high), elements = PAGES[plan.page], []
    boundary = [plan.boxes[b.name] for b in blocks if b.column >= min(b.column for b in blocks if b.symbol[:1] == "π")]
    left, right = min(x - w / 2 for x, _y, w, _h in boundary) - LABEL - 2, max(x + w / 2 for x, _y, w, _h in boundary) + 5
    low, high = min(y - h / 2 for _x, y, _w, h in boundary) - 8, max(y + h / 2 for _x, y, _w, h in boundary) + 14
    elements += [_shape("Rectangle", (left + right) / 2, (low + high) / 2, right - left, high - low, "boundary"),
                 _text((left + right) / 2, high - 3.5, "Network boundary", 11, style="Bold")]
    for block in blocks:
        x, y, width, height = plan.boxes[block.name]
        elements.append(_shape("Ellipse", x, y, width, height, more=", closure = EllipseClosure.None") if block.round
                        else _shape("Rectangle", x, y, width, height, block.colour))
        elements += _symbol(block, x, y, width, height) if block.symbol else []
        for i, state in enumerate(block.states):
            at = x + width / 2 - 3 - 5 * i, y - height / 2 - 2.4
            elements += [_shape("Ellipse", *at, 4.4, 4.4, "blue", ", closure = EllipseClosure.None"),
                         _text(*at, str(model.states.index(state) + 1), 9)]
    for signal, tag in zip(DSL_INPUTS, ("Vterm", "Frequency", "P at start", "Q at start"), strict=True):
        _x, y = plan.lines[signal][0][2][0]
        elements += [_shape("Rectangle", 13, y + 4.5, 20, 6, "green" if "start" in tag else "blue"), _text(13, y + 4.5, tag)]
    for signal, tag in (("Pext", "P MW"), ("Qext", "Q Mvar")):
        _x, y = plan.lines[signal][0][2][-1]
        elements.append(_text(wide - 12, y - 4, tag, 13, PURPLE, style="Bold"))

    top, middle = plan.top + HEADING, wide / 2
    elements += [_shape("Rectangle", middle, top - 12, 190, 20, "black"),
                 _text(middle, top - 8, f"Load Characteristic {model.name}", 20, WHITE, style="Bold"),
                 _text(middle, top - 16, "Power Electronic Load Model With Reconnecting and Ceasing", 14, WHITE)]
    states = [f"{i} − {name}: {variable(model_id, name)[1]}" for i, name in enumerate(model.states, 1)]
    notes = [note.replace("60 Hz", f"{nominal_hz():g} Hz") for note in _NOTES["standard" if model_id.endswith("standard") else "dll"]]
    for x, title, lines in ((10, "States", states), (wide - 125, "Initial values and names", notes)):
        height = 4 * len(lines) + 7
        elements += [_shape("Rectangle", x + 57.5, top - 2 - height / 2, 115, height),
                     _text(x + 2, top - 5, title, 10, align="Left", style="Bold"),
                     *(_text(x + 2, top - 9.5 - 4 * i, line, 9, BLACK, "Left") for i, line in enumerate(lines))]
    return elements[::-1]
