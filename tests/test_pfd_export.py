"""The PowerFactory export, without PowerFactory: which blocks it takes, the DSL text's hard limits, and the button."""

import importlib
import re
from concurrent.futures import Future
from itertools import pairwise

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from export.pfd import clod_static_load, pfd_blocks
from export.pfd_diagram import PAGES, split
from export.pfd_diagram import layout as lay_out
from export.pfd_models import DSL_INPUTS, DSL_MODELS, DSL_OUTPUTS
from export.pfd_symbols import HEADING, drawing
from export.pfd_variables import VARIABLES, vardef_lines
from load_models import get_load_model

STATE = {
    "total_mw": 100.0, "power_factor": 0.8, "pct_it": 70.0, "pct_cooling_vfd": 20.0, "pct_cooling_motor": 0.0,
    "pct_other": 0.0, "include_vfd_block": True, "load_id_it": "1", "load_id_vfd": "2",
    "it_adv_VDPA": 0.65, "load_id_motor": "3", "motor_advanced": True, "motor_has_lighting": False,
    "motor_facility_type": "Mixed - moderate mix of large & small motors",
}


def test_blocks_carry_their_share_and_edited_parameters():
    blocks, left_out = pfd_blocks(STATE)
    assert [b["name"] for b in blocks] == ["PERC1 1", "PERC1 2"]
    assert [b["mw"] for b in blocks] == pytest.approx([70.0, 20.0])
    assert [b["mvar"] for b in blocks] == pytest.approx([52.5, 15.0])  # 0.8 power factor: 75 Mvar at 100 MW
    assert blocks[0]["params"]["VDPA"] == 0.65 and blocks[1]["params"]["VDPA"] == 0.70
    assert left_out == []


def test_entered_mvar_wins_over_the_power_factor():
    blocks, _ = pfd_blocks({**STATE, "reactive_mvar": 10.0, "pct_it": 100.0, "include_vfd_block": False})
    assert [b["mvar"] for b in blocks] == [10.0]


def test_loads_it_cannot_write_are_named():
    blocks, left_out = pfd_blocks({**STATE, "vfd_model_id": "user_defined", "pct_other": 5.0})
    assert [b["name"] for b in blocks] == ["PERC1 1"]
    assert left_out == ["Cooling VFD", "Other load"]


def test_cooling_motors_follow_their_share_and_mix():
    blocks, left_out = pfd_blocks({**STATE, "pct_cooling_motor": 10.0, "clod_adv_lm": 40.0})
    motors = blocks[-1]
    assert (motors["name"], motors["mw"], motors["mvar"]) == ("CLOD 3", pytest.approx(10.0), pytest.approx(7.5))
    assert motors["clod"] == {"PC_LM": 40.0, "PC_SM": 35.0, "PC_TX": 5.0, "PC_DL": 5.0, "PC_CP": 10.0}
    assert left_out == []


def test_what_is_not_a_motor_becomes_one_static_load():
    share, load = clod_static_load({"PC_LM": 35.0, "PC_SM": 35.0, "PC_TX": 5.0, "PC_DL": 6.0, "PC_CP": 12.0})
    assert share == 30.0
    assert (load["aP"], load["bP"]) == pytest.approx((0.4, 0.6))  # constant power; lighting and remainder ~ V
    assert (load["aQ"], load["bQ"], load["kqu1"]) == pytest.approx((0.4, 0.2, 4.5))  # the remaining 0.4 is ~ V^2
    assert clod_static_load({"PC_LM": 60.0, "PC_SM": 40.0, "PC_TX": 0.0, "PC_DL": 0.0, "PC_CP": 0.0}) == (0.0, {})
    with pytest.raises(ValueError, match="add up to 115 %"):
        pfd_blocks({**STATE, "pct_cooling_motor": 10.0, "clod_adv_lm": 60.0})


@pytest.mark.parametrize(("model_id", "name"), [("perc2_dll", "PERC2 DLL 1"), ("perc1_standard", "PERC1 standard 1"),
                                                ("perc2_standard", "PERC2 standard 1")])
def test_every_perc_version_is_exported(model_id, name):
    blocks, left_out = pfd_blocks({**STATE, "it_model_id": model_id, "include_vfd_block": False})
    assert [(b["name"], b["model_id"]) for b in blocks] == [(name, model_id)] and left_out == []
    assert set(blocks[0]["params"]) == set(get_load_model(model_id).con_names)  # every PSS/E value


def test_values_psse_changes_silently_are_changed_here_too():
    standard = {**STATE, "it_model_id": "perc2_standard", "it_adv_Tt": 0.0, "it_adv_Trecon": -1.0, "it_adv_Imax": -1.5,
                "it_adv_VHMflag": 2}
    params = pfd_blocks(standard)[0][0]["params"]
    assert (params["Tt"], params["Trecon"], params["Imax"], params["VHMflag"]) == (pytest.approx(2 / 240), 0.0, 1.5, 0.0)
    dll = pfd_blocks({**STATE, "it_model_id": "perc2_dll", "it_adv_LFM": 0.0, "it_adv_MCFLAG": 1})[0][0]["params"]
    assert (dll["LFM"], dll["MCFLAG"]) == (0.8, 1.0)


def test_meaningless_values_are_refused_by_name():
    with pytest.raises(ValueError, match="IT / UPS: Ipmax: Ipmax < Ipmin"):
        pfd_blocks({**STATE, "it_model_id": "perc1_standard", "it_adv_Ipmin": 2.0})


@pytest.mark.parametrize("model_id", list(DSL_MODELS))
def test_dsl_text_is_complete(model_id):
    model = DSL_MODELS[model_id]
    assert max(map(len, model.equations.splitlines())) <= 80  # PowerFactory cuts longer lines
    assert sorted((*model.params, *model.unused)) == sorted(get_load_model(model_id).con_names)
    code = "\n".join(line for line in model.equations.splitlines() if not line.startswith(("!", "#")))
    functions = {"inc", "min", "max", "pow", "lim", "select", "lastvalue", "picdro_const", "flipflop", "reset", "and", "or",
                 "sqrt", "sqr"}
    declared = {*model.params, *model.states, *model.internals, *DSL_INPUTS, *DSL_OUTPUTS}
    assert set(re.findall(r"[A-Za-z_]\w*", code)) - functions == declared
    assert len({name.lower() for name in (*declared, *model.unused)}) == len(declared) + len(model.unused)


@pytest.mark.parametrize("model_id", list(DSL_MODELS))
def test_the_diagram_holds_the_whole_model(model_id):
    model = DSL_MODELS[model_id]
    general, blocks = split(model)
    drawn = [line for block in blocks for line in block.lines]
    written = [line for line in model.equations.splitlines() if not line.startswith("# ")]
    assert sorted(line for line in (*general, *drawn) if not line.startswith("!")) == sorted(
        line for line in written if not line.startswith("!"))
    # The measured p and q only set the size of the load at the start: used later, the model would feed on itself.
    assert [line for line in drawn if line.startswith("inc(")] == ["inc(P0) = p", "inc(Q0) = q"]
    code = "\n".join(line for line in model.equations.splitlines() if not line.startswith(("!", "#")))
    assert re.findall(r"^.*\b[pq]\b.*$", code, re.MULTILINE) == ["inc(P0) = p", "inc(Q0) = q"]
    outputs = [name for block in blocks for name in block.outputs]
    assert len(set(outputs)) == len(outputs) and set(DSL_OUTPUTS) <= set(outputs)
    for block in blocks:
        assert set(block.inputs) <= {*outputs, *DSL_INPUTS} and not set(block.inputs) & set(block.outputs), block.name
        assert block.inputs or block.outputs
        if block.round:  # PowerFactory's own sum or product has no equations: the drawn signals are all it knows
            [equation] = block.lines
            operator = "+" if block.symbol.startswith("Σ") else "*"
            assert equation == f"{block.outputs[0]} = {operator.join(block.inputs)}"
            assert 2 <= len(block.inputs) <= len(block.sides) and not block.params
    assert sorted(name for block in blocks for name in block.states) == sorted(model.states)  # a state has one home


@pytest.mark.parametrize("model_id", list(DSL_MODELS))
def test_the_diagram_is_readable(model_id):
    _general, blocks = split(DSL_MODELS[model_id])
    plan = lay_out(blocks)
    pieces = [(signal, *sorted(piece)) for signal, lines in plan.lines.items() for _start, _end, points in lines
              for piece in pairwise(points)]
    assert all(x0 == x1 or y0 == y1 for _signal, (x0, y0), (x1, y1) in pieces)
    for signal, (x0, y0), (x1, y1) in pieces:
        for name, (x, y, width, height) in plan.boxes.items():  # no line runs through a block
            width -= 1e-6
            assert (x1 <= x - width / 2 or x0 >= x + width / 2 or y1 <= y - height / 2 or y0 >= y + height / 2), (signal, name)
        for other, (a0, b0), (a1, b1) in pieces:  # lines of two signals may cross but not lie on each other
            if other != signal:
                assert not (y0 == y1 == b0 == b1 and x0 < a1 and a0 < x1), (signal, other)
                assert not (x0 == x1 == a0 == a1 and y0 < b1 and b0 < y1), (signal, other)
    for signal, lines in plan.lines.items():
        for (start, pin_from), (end, pin_to), points in lines:
            assert start is None or points[0] == pytest.approx(plan.pins[start][1][pin_from]), signal
            assert end is None or points[-1] == pytest.approx(plan.pins[end][0][pin_to]), signal


@pytest.mark.parametrize("model_id", list(DSL_MODELS))
def test_the_symbols_are_drawn(model_id):
    model = DSL_MODELS[model_id]
    _general, blocks = split(model)
    plan = lay_out(blocks, HEADING)
    elements = drawing(model_id, model, blocks, plan)
    wide, high = PAGES[plan.page]
    for element in elements:
        assert element.count("(") == element.count(")") and element.count("{") == element.count("}"), element
        assert element.count('"') in (0, 4), element
        if not element.startswith("Text"):
            points = re.findall(r"\{(-?[\d.]+), (-?[\d.]+)\}", element)
            assert points and all(0 <= float(x) <= wide and 0 <= float(y) <= high for x, y in points), element
    texts = set(re.findall(r'textString = "([^"]*)"', "\n".join(elements)))
    assert {"Σ", "×", "π", "MBase", *map(str, range(1, len(model.states) + 1))} <= texts
    known = {*model.params, *model.states, *model.internals}
    for block in blocks:  # a symbol names only what its block uses
        names = set(re.findall(r"s?([A-Za-z]\w+)", block.symbol)) & known
        assert names <= set(re.findall(r"\w+", " ".join(block.lines))), block.name


@pytest.mark.parametrize("model_id", list(DSL_MODELS))
def test_every_dsl_variable_is_described(model_id):
    model = DSL_MODELS[model_id]
    lines = vardef_lines(model_id, model)
    assert max(map(len, lines)) <= 80 and all(line.count("'") == 2 for line in lines)
    described = {line[len("vardef("):line.index(")")] for line in lines[::2]}
    assert described == {*model.params, *model.unused, *model.states, *model.internals, *DSL_INPUTS, *DSL_OUTPUTS}
    for name in described:
        unit, title, more = VARIABLES[model_id][name]
        assert title and 1 <= len(unit) <= 10, name  # PowerFactory rejects any other length of unit
        assert more or name not in model.params, name


@pytest.mark.parametrize("error", [None, RuntimeError("no licence")])
def test_save_pfd_button_reports_a_failure(monkeypatch, tmp_path, error):
    QApplication.instance() or QApplication([])
    main_window = importlib.import_module("ui.main_window")
    window = main_window.MainWindow("screening")
    calls, warnings = [], []

    def start(*args):
        calls.append(args)
        future = Future()
        future.set_exception(error) if error else future.set_result(None)
        return future

    monkeypatch.setattr(main_window, "start_pfd_export", start)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp_path / "m.pfd"), "")))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda _parent, _title, text: warnings.append(text)))
    window._save_screening_pfd()
    [(path, _name, [block])] = calls
    assert path.endswith("m.pfd") and block["mw"] == window.screening_mw.value()
    assert warnings == (["The .pfd file was not written. no licence"] if error else [])
