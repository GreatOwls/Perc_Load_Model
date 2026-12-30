"""The 60 Hz | 50 Hz switch: every frequency setting keeps its percentage of nominal, the models work on a 50 Hz base,
the user's own values are only scaled when they say so, and no .dyr is written that a 60 Hz DLL would misread."""

import importlib
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from app import settings
from editor.model_ui import UI_SPECS
from export.pfd_diagram import split
from export.pfd_models import DSL_MODELS, dsl_model
from export.pfd_variables import description_page, vardef_lines
from export.report import build_html_report
from load_models.base import HZ_CONS, nominal_hz, scale_hz, set_nominal_hz
from load_models.perc1_dll.dyr import build_perc1_dyr_block
from load_models.perc2_dll.dyr import build_perc2_dll_dyr_block
from load_models.perc2_standard.dyr import parse_perc2_standard_records
from presets.ridethrough import RIDE_THROUGH_PRESETS, at_system_frequency
from preview.model import Event, simulate

DLL_MODELS = ("perc1_dll", "perc2_dll")


@pytest.fixture(autouse=True)
def back_to_60_hz():
    yield
    set_nominal_hz(60)
    settings.set_value(settings.SYSTEM_HZ, 60)


@pytest.fixture
def new_window():
    QApplication.instance() or QApplication([])
    return lambda page="post-commissioning": importlib.import_module("ui.main_window").MainWindow(page)


@pytest.fixture
def window(new_window):
    return new_window()


@pytest.fixture
def answers(window, monkeypatch):
    """Answers the scale-or-keep question with `answers.reply`, and records what it asked."""
    class Answers(list):
        reply = True

    asked = Answers()
    monkeypatch.setattr(window, "_ask_scale", lambda text, hz: (asked.append((text, hz)), asked.reply)[1])
    return asked


@pytest.fixture
def saved(monkeypatch, tmp_path):
    """(the file Save .dyr writes, the messages it shows)."""
    path, messages = tmp_path / "out.dyr", []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(path), "")))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda _parent, _title, text: messages.append(text)))
    return path, messages


def switch(window, hz):
    window.shell.frequency_switch.changed.emit(str(hz))


def use_model(ctrl, model_id):
    ctrl.model_combo.setCurrentIndex(ctrl.model_combo.findData(model_id))


@pytest.mark.parametrize("model_id", list(UI_SPECS))
@pytest.mark.parametrize("hz", [56.5, 63.0])
def test_a_50_hz_system_behaves_like_the_60_hz_one_at_the_same_percentage(model_id, hz):
    cons = UI_SPECS[model_id].preset_params(RIDE_THROUGH_PRESETS["pjm_lcl"], "it")
    droop = {"DROOPA": 5.0, "DBA": 0.036} if model_id in DLL_MODELS else {"Kdroop": 4.0, "dbfl": -0.0006, "dbfh": 0.0006}
    cons.update(droop)
    at_60 = simulate(model_id, cons, Event("frequency", 400.0, frequency_hz=hz))
    set_nominal_hz(50)
    at_50 = simulate(model_id, scale_hz(cons, 5 / 6), Event("frequency", 400.0, frequency_hz=hz * 5 / 6))
    assert at_50["trips"] == at_60["trips"]
    assert at_50["trips"] == (model_id != "perc1_standard")  # which has no frequency trip
    assert at_50["markers"] == pytest.approx(at_60["markers"], abs=0.02)
    for curve, factor in (("p_points", 1.0), ("f_points", 5 / 6)):
        assert len(at_60[curve]) == len(at_50[curve]) > 5
        for (t_60, y_60), (t_50, y_50) in zip(at_60[curve], at_50[curve], strict=True):
            assert (t_50, y_50) == (pytest.approx(t_60, abs=0.02), pytest.approx(y_60 * factor, abs=2e-3))
    assert at_50["f_points"][0][1] == 50.0 and any(abs(p - 1.0) > 0.01 for _t, p in at_50["p_points"])  # the droop acts


def test_the_presets_keep_their_percentages():
    assert at_system_frequency(RIDE_THROUGH_PRESETS["pjm_lcl"]) is RIDE_THROUGH_PRESETS["pjm_lcl"]
    set_nominal_hz(50)
    pjm = at_system_frequency(RIDE_THROUGH_PRESETS["pjm_lcl"])
    assert (pjm.it_bundle["FUFTP1"], pjm.vfd_bundle["FOFTP1"], pjm.it_bundle["FUFTP2"]) == (49.0, 51.0, 99.0)
    table = pjm.frequency_ride_through
    assert (table.continuous_low_hz, table.underfrequency[0].limit_hz, table.overfrequency[0].limit_hz) == (49.0, 47.5, 51.5)
    assert UI_SPECS["perc2_dll"].preset_params(pjm, "it")["FREQ50"] == 1


@pytest.mark.parametrize("model_id", list(DSL_MODELS))
def test_the_powerfactory_model_is_written_for_the_system_frequency(model_id):
    assert dsl_model(model_id) == DSL_MODELS[model_id]
    set_nominal_hz(50)
    model = dsl_model(model_id)
    general, blocks = split(model)
    written = "\n".join([*general, *(line for b in blocks for line in (b.symbol, *b.lines)), *vardef_lines(model_id, model),
                         *description_page(model_id, model)])
    assert "60" not in written.replace("0.60", "") and "50 Hz" in written
    assert model.equations.replace("50", "60") == DSL_MODELS[model_id].equations


def test_presets_and_defaults_follow_the_switch_without_a_question(window, answers):
    it = window.controller("it")
    for model_id in UI_SPECS:
        use_model(it, model_id)
        before = it.collect_params()
        switch(window, 50)
        assert it.collect_params() == pytest.approx({**scale_hz(before, 5 / 6), **({"FREQ50": 1} if "FREQ50" in before else {})})
        assert it.tracker.edited_count() == 0
        event = it.current_event()
        assert (event.duration_s, event.frequency_hz) == (pytest.approx(5 / 50), 48.5)
        switch(window, 60)
        assert it.collect_params() == before
    assert answers == []


@pytest.mark.parametrize(("reply", "typed", "after"), [(True, 47.5, 57.0), (False, 57.0, 57.0)])
def test_typed_values_are_scaled_or_kept_as_the_user_says(window, answers, reply, typed, after):
    it = window.controller("it")
    it.fields["FUFTP1"].setValue(57.0)
    it.fields["VDPA"].setValue(0.66)
    answers.reply = reply
    switch(window, 50)
    [(text, hz)] = answers
    assert "FUFTP1 57 Hz" in text and "FOFTP1" not in text and "VFD" not in text and hz == 50
    params = it.collect_params()
    assert (params["FUFTP1"], params["FOFTP1"], params["VDPA"]) == (typed, 51.6667, 0.66)
    assert it.tracker.edited_cons() == {"FUFTP1", "VDPA"}
    it.reset()
    assert it.collect_params()["FUFTP1"] == 48.3333
    it.fields["FUFTP1"].setValue(typed)
    switch(window, 60)
    assert it.collect_params()["FUFTP1"] == after


def test_cancel_changes_nothing(window, answers):
    it = window.controller("it")
    it.fields["FUFTP1"].setValue(57.0)
    answers.reply = None
    switch(window, 50)
    assert nominal_hz() == 60 and it.collect_params()["FOFTP1"] == 62.0
    assert [b.isChecked() for b in window.shell.frequency_switch.group.buttons()] == [True, False]


@pytest.mark.parametrize(("reply", "trip"), [(True, 48.3333), (False, 58.0), (None, None)])
def test_an_import_at_50_hz_asks(window, answers, monkeypatch, tmp_path, reply, trip):
    path = tmp_path / "vendor.dyr"
    cons = UI_SPECS["perc2_dll"].default_params()
    path.write_text(build_perc2_dll_dyr_block(1, "1", cons))
    monkeypatch.setattr(window, "_choose_dyr_file", lambda: str(path))
    switch(window, 50)
    answers.reply = reply
    it = window.controller("it")
    it.import_dyr()
    assert len(answers) == 1 and "FUFTP1 58 Hz" in answers[0][0]
    if reply is None:
        assert it.imported is None
        return
    params = it.collect_params()
    assert (params["FUFTP1"], params["FREQ50"]) == (trip, 1)
    assert any("outside the usual range" in w for w in it.imported.warnings) == (reply is False)


def test_an_imported_file_follows_the_switch_only_when_told(window, answers, monkeypatch, tmp_path):
    path = tmp_path / "vendor.dyr"
    cons = {**RIDE_THROUGH_PRESETS["standard_itic"].it_bundle}
    path.write_text(build_perc1_dyr_block(1, "1", cons))
    monkeypatch.setattr(window, "_choose_dyr_file", lambda: str(path))
    it = window.controller("it")
    it.import_dyr()
    assert answers == []  # at 60 Hz the file is used as it is
    switch(window, 50)
    assert it.collect_params()["FUFTP1"] == 48.3333 and it.tracker.edited_count() == 0
    answers.reply = False
    switch(window, 60)
    assert it.collect_params()["FUFTP1"] == 48.3333 and len(answers) == 2


@pytest.mark.parametrize("model_id", DLL_MODELS)
def test_no_dyr_of_a_dll_model_at_50_hz(new_window, saved, model_id):
    window = new_window("screening")
    path, messages = saved
    use_model(window.controller("screening"), model_id)
    switch(window, 50)
    window._save_screening_output()
    window._save_post_output()  # both of its blocks are DLL models too
    assert not path.exists() and len(messages) == 2
    assert all("not written" in m and "60 Hz" in m for m in messages) and "The IT / UPS block uses PERC1 DLL" in messages[1]
    assert "No .dyr record" in window.screening_output.toPlainText()
    report = build_html_report(window._state_from_screening_report_form())
    assert "cannot be saved as a .dyr" in report and "at 50 Hz" in report and "<td>50 Hz</td>" in report
    switch(window, 60)
    window._save_screening_output()
    assert path.exists() and len(messages) == 2


def test_one_dll_block_refuses_the_whole_file_and_perc2_standard_is_warned_about(window, saved):
    path, messages = saved
    switch(window, 50)
    window.pc_vfd_pct.setValue(20.0)
    use_model(window.controller("it"), "perc2_standard")
    window._save_post_output()
    assert not path.exists() and "The cooling VFD block" in messages[0] and "IT / UPS" not in messages[0]
    use_model(window.controller("vfd"), "perc1_standard")
    window._save_post_output()
    assert "The file was written" in messages[1] and "not tested" in messages[1]
    text = Path(path).read_text(encoding="utf-8")
    assert "/ System frequency: 50 Hz" in text and "/ WARNING: PERC2 standard" in text
    assert parse_perc2_standard_records(text)[0]["cons"]["FLC1"] == pytest.approx(48.3333)


def test_a_user_defined_model_is_written_as_it_is_with_a_warning(window, saved, tmp_path):
    path, messages = saved
    source = tmp_path / "own.dyr"
    source.write_text(build_perc1_dyr_block(1, "1", RIDE_THROUGH_PRESETS["standard_itic"].it_bundle))
    window.pc_vfd_pct.setValue(0.0)
    it = window.controller("it")
    use_model(it, "user_defined")
    assert it.load_user_dyr(str(source))
    switch(window, 50)
    window._save_post_output()
    assert path.exists() and "user-defined" in messages[0] and "did not check" in messages[0]


def test_the_choice_is_remembered(new_window, window):
    switch(window, 50)
    set_nominal_hz(60)
    again = new_window()
    assert nominal_hz() == 50 and again.shell.frequency_switch.group.buttons()[1].isChecked()
    assert again.controller("vfd").collect_params()["FUFTP1"] == 48.3333


def test_every_frequency_setting_of_the_editor_is_known():
    in_hz = {n for spec in UI_SPECS.values() for n, text in spec.field_labels.items() if "Hz" in text and n != "FREQ50"}
    assert in_hz == set(HZ_CONS) - {"DBA"}  # DBA has no field
