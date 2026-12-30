"""The PowerFactory .pfd export: PERC and cooling motor blocks, in a small project PowerFactory itself writes.

A .pfd is PowerFactory's own closed format, so this drives an installed PowerFactory in the background: it builds a
temporary project (source, bus, and per PERC block a load, a voltage and a power measurement and its DSL model from
`pfd_models.py`, as a block diagram), exports it, and deletes it. The cooling motors (PSS/E CLOD) become two
PowerFactory motors and a static load. The project's library also gets all of it but the source as a template, for use
in other projects.
"""

from __future__ import annotations

import math
import multiprocessing
import os
import re
import sys
from concurrent.futures import Future, ProcessPoolExecutor, ThreadPoolExecutor

from app.build_info import __version__
from export.dyr import block_model_id, get_clod_params, get_it_params, get_vfd_params
from export.pfd_diagram import LABEL, PAGES, RIGHT, ROUND, Block, layout, split
from export.pfd_models import DSL_INPUTS, DSL_MODELS, DSL_OUTPUTS, dsl_model
from export.pfd_symbols import HEADING, drawing
from export.pfd_variables import description_page, vardef_lines
from load_models.base import nominal_hz, set_nominal_hz
from load_models.clod.cons import check_clod_shares

# shortcut: one PowerFactory version in its default folder, the only one tested; add a chooser when another is needed
POWERFACTORY_PYTHON = r"C:\Program Files\DIgSILENT\PowerFactory 2025 SP4\Python\3.13"

# CLOD's motors: (its share CON, name, load as a fraction of the motor MVA, H in s on the motor MVA, circuit in pu).
# H is CLOD's own fixed value. Its circuit data is only in the PSS/E Program Application Guide (Vol. II, ch. 21), so
# this is the IEEE typical data for large and small industrial motors instead.
CLOD_MOTORS = (
    ("PC_LM", "large motors", 0.8, 1.0, {"rstr": 0.013, "xstr": 0.067, "xm": 3.8, "rrtrA": 0.009, "xrtrA": 0.17}),
    ("PC_SM", "small motors", 0.6, 0.6, {"rstr": 0.031, "xstr": 0.10, "xm": 3.2, "rrtrA": 0.018, "xrtrA": 0.18}),
)
BUS_KV = 138.0

# PowerFactory does not let a script create the diagram of a template, so ours starts as an emptied copy of this one.
LIBRARY_TEMPLATE = r"\Lib\Templ\TemplLod\DIgSILENT General Load Simple.IntTemplate"
# The text formats of PowerFactory's own block diagrams.
TEXT_FORMATS = r"\Sys\Standard.IntPrj\Settings.SetFold\Formats.SetFoldform\Grf\{}.IntFormsel"
TEMPLATE_DESCRIPTION = """\
Written by PERC Studio {version}. It holds everything the load needs: the bus, the loads with
their composite models, any cooling motors, and in its Library folder every type, the frame and
the DSL models.

To use it, place it in a grid and connect its bus to your network. Set the bus's rated voltage
({kv:g} kV) to yours, and that of the motor types if there are any. The motor types are for {hz:g} Hz.

Each DSL model lists all its parameters and variables on its Description page.
"""


def pfd_blocks(session_state):
    """(blocks, left_out): the PERC and cooling motor blocks to write, and the names of the loads it cannot. Raises
    ValueError for parameter values that make a block meaningless, like the .dyr writers."""
    total_mw = session_state["total_mw"]
    # Only Screening asks for Mvar; Post-Commissioning has the facility's power factor.
    power_factor = session_state["power_factor"]
    total_mvar = session_state.get("reactive_mvar", total_mw * (1 / power_factor**2 - 1) ** 0.5)
    blocks, left_out = [], []
    it_title = "Load" if session_state.get("report_kind") == "screening" else "IT / UPS"
    candidates = [("it", it_title, session_state["pct_it"], get_it_params)]
    if session_state["include_vfd_block"]:
        candidates.append(("vfd", "Cooling VFD", session_state["pct_cooling_vfd"], get_vfd_params))
    for block, title, pct, get_params in candidates:
        if total_mw * pct <= 0:
            continue
        model_id = block_model_id(session_state, block)
        if model_id not in DSL_MODELS:
            left_out.append(title)
            continue
        model, cons = DSL_MODELS[model_id], get_params(session_state)
        if bad := [f"{i.con}: {i.message}" for i in model.validate(cons) if i.level == "error"]:
            raise ValueError(f"{title}: {'; '.join(bad)}")
        params = model.prepare(cons)
        blocks.append({
            "name": f"{model.name} {session_state[f'load_id_{block}']}",
            "model_id": model_id,
            "mw": total_mw * pct / 100.0,
            "mvar": total_mvar * pct / 100.0,
            "params": {name: float(params[name]) for name in (*model.params, *model.unused)},
        })
    if (pct := session_state["pct_cooling_motor"]) * total_mw > 0:
        clod = get_clod_params(session_state)
        check_clod_shares(clod)
        blocks.append({
            "name": f"CLOD {session_state['load_id_motor']}",
            "mw": total_mw * pct / 100.0,
            "mvar": total_mvar * pct / 100.0,
            "clod": clod,
        })
    if session_state["pct_other"] > 0:
        left_out.append("Other load")
    return blocks, left_out


def start_pfd_export(path, project_name, blocks) -> Future:
    """Write the .pfd in the background. The future's exception says what went wrong."""
    thread = ThreadPoolExecutor(1)
    future = thread.submit(_run_worker, nominal_hz(), str(path), project_name, blocks)
    thread.shutdown(wait=False)
    return future


def _run_worker(*args):
    # A process of its own, because PowerFactory can be started only once per process. Leaving the block waits for it
    # to exit: until then PowerFactory still holds its database, and another export would fail.
    with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
        pool.submit(_export, *args).result()


def _export(hz, path, project_name, blocks):
    set_nominal_hz(hz)  # this process starts at 60 Hz
    if not os.path.isdir(POWERFACTORY_PYTHON):
        raise RuntimeError(f"PowerFactory 2025 SP4 was not found ({POWERFACTORY_PYTHON}).")
    sys.path.append(POWERFACTORY_PYTHON)
    import powerfactory

    try:
        app = powerfactory.GetApplicationExt()
    except powerfactory.ExitError as error:
        if error.code == 4002:  # another instance holds the local database
            raise RuntimeError("PowerFactory 2025 SP4 is already open. Close it and try again.") from None
        raise RuntimeError(f"PowerFactory 2025 SP4 did not start: {error} (code {error.code}).") from None
    project = app.CreateProject(re.sub(r"[^\w -]", "_", project_name)[:40], "Grid")
    if project is None:
        raise RuntimeError("PowerFactory could not create the temporary project.")
    try:
        build_project(app, project, blocks)
        write_project(project, path)
    finally:
        project.Deactivate()
        _delete(project)


def _delete(obj):
    obj.Delete()
    recycled = obj.GetParent()  # deleting only moves it into an entry of its own in PowerFactory's recycle bin
    if recycled is not None and recycled.GetClassName() == "IntRecycle" and recycled.GetContents() == [obj]:
        recycled.Delete()


def _create(parent, class_name, name, **attributes):
    obj = parent.CreateObject(class_name, name)
    obj = obj[0] if isinstance(obj, list) else obj
    if obj is None:
        raise RuntimeError(f"PowerFactory could not create {name} ({class_name}).")
    for attribute, value in attributes.items():
        obj.SetAttribute(attribute, value)
    return obj


def clod_static_load(clod):
    """(share of the block in %, TypLod voltage dependence) of what is not a motor in a CLOD load.

    Constant power as it is; lighting P ~ V, Q ~ V^4.5; the remainder P ~ V, Q ~ V^2.
    shortcut: transformer exciting current counts as remainder and lighting does not go out below 0.65 pu, split them
    off when a study depends on either."""
    share = max(100.0 - clod["PC_LM"] - clod["PC_SM"], 0.0)
    if share < 1e-6:
        return 0.0, {}
    power, lighting = clod["PC_CP"] / share, clod["PC_DL"] / share
    return share, {"aP": power, "kpu0": 0.0, "bP": 1.0 - power, "kpu1": 1.0, "kpu": 2.0,
                   "aQ": power, "kqu0": 0.0, "bQ": lighting, "kqu1": 4.5, "kqu": 2.0}


def _build_clod(app, grid, bus, block):
    """The cooling motors: a PowerFactory motor per CLOD motor class, and one static load for the rest."""
    name, types = block["name"], app.GetProjectFolder("equip")
    static_share, dependence = clod_static_load(block["clod"])
    for con, title, loading, inertia, circuit in CLOD_MOTORS:
        share = block["clod"][con] / 100.0
        if share <= 0:
            continue
        mva = block["mw"] * share / loading
        motor_type = _create(types, "TypAsmo", f"{name} {title}", ugn=BUS_KV, frequ=nominal_hz(), nppol=2, i_mode=1, **circuit)
        # PowerFactory works out the rated power factor, efficiency and speed from the circuit, and takes the size as
        # mechanical power. Its acceleration time is on that power and torque; H is on the motor MVA.
        per_mva = motor_type.cosn * motor_type.effic / 100.0
        motor_type.pgn = mva * 1000.0 * per_mva
        motor_type.tag = 2.0 * inertia * (motor_type.anend / (30.0 * nominal_hz())) / per_mva
        if abs(motor_type.sgn / 1000.0 / mva - 1.0) > 1e-3:
            raise RuntimeError(f"PowerFactory sized {name} {title} at {motor_type.sgn / 1000.0:g} MVA, not {mva:g} MVA.")
        # bustp PQ: PowerFactory adds the capacitor that makes the motor draw the Mvar asked for, as CLOD does.
        _create(grid, "ElmAsm", f"{name} {title}", typ_id=motor_type, i_mot=1, bustp="PQ", mdmex=2.0,
                pgini=block["mw"] * share, qgini=block["mvar"] * share, bus1=_create(bus, "StaCubic", f"{name} {title}"))
    if static_share > 0:
        # Below 0.7 pu the load falls off with V^2, so constant power cannot stop a deep fault from solving.
        load_type = _create(types, "TypLod", f"{name} other", lodst=0, i_nln=1, udmin=0.7, udmax=10.0, **dependence)
        _create(grid, "ElmLod", f"{name} other", typ_id=load_type, mode_inp="PQ", plini=block["mw"] * static_share / 100.0,
                qlini=block["mvar"] * static_share / 100.0, bus1=_create(bus, "StaCubic", f"{name} other"))


def _build_template(app, grid):
    """A template in the project's library with a copy of everything in `grid` and of all it refers to."""
    original = app.GetGlobalLibrary().SearchObject(LIBRARY_TEMPLATE)
    template = original and app.GetProjectFolder("templ").AddCopy(original, "PERC Studio load")
    if not template:
        raise RuntimeError(f"PowerFactory's library has no template {LIBRARY_TEMPLATE} to start from.")
    for old in template.GetContents():
        if old.GetClassName() != "IntGrfnet":
            _delete(old)
    for old in template.GetContents("*.IntGrf", 1):
        _delete(old)
    for attribute, value in {
        "shortDesc": "PERC load models from PERC Studio", "pathHelp": "", "docuRMSbal": 1, "docuRMSunbal": 0, "docuEMT": 0,
        "desc": TEMPLATE_DESCRIPTION.format(version=__version__, kv=BUS_KV, hz=nominal_hz()).splitlines(),
        "typemetadata_version": [__version__], "typemetadata_changeLog": [],
    }.items():
        template.SetAttribute(attribute, value)
    # Copied in one call, the copies refer to each other instead of to the grid.
    if template.AddCopy(grid.GetContents()) is None or template.PackExternalReferences(1):
        raise RuntimeError("PowerFactory could not fill the template.")
    return template


def _draw(app, grid, template):
    """Draw the grid's diagram, which is empty in a new project, and the template's from it."""
    diagrams, case = app.GetProjectFolder("dia"), app.GetActiveStudyCase()
    [diagram], case_contents = diagrams.GetContents("*.IntGrfnet"), case.GetContents()
    layout = app.GetFromStudyCase("ComSgllayout")
    layout.pGrids = grid
    if layout.Execute():
        raise RuntimeError("PowerFactory could not draw the diagram.")
    [drawn] = [d for d in diagrams.GetContents("*.IntGrfnet") if d != diagram]
    symbols = drawn.GetContents("*.IntGrf")
    diagram.AddCopy(symbols)
    [graphic] = template.GetContents("*.IntGrfnet")
    graphic.AddCopy([symbol for symbol in symbols if symbol.pDataObj.GetClassName() != "ElmVac"])
    for symbol in graphic.GetContents("*.IntGrf"):
        element = symbol.pDataObj
        [symbol.pDataObj] = template.GetContents(f"{element.loc_name}.{element.GetClassName()}")
    for leftover in (drawn, *(c for c in case.GetContents() if c not in case_contents)):
        _delete(leftover)


def _build_dsl_type(app, folder, model_id):
    """The DSL model type as a block diagram: a DSL macro per block, and the signals between them."""
    model = dsl_model(model_id)
    general, blocks = split(model)
    in_blocks = {name for block in blocks for name in (*block.params, *block.outputs, *block.internals)}
    dsl_type = _create(
        folder, "BlkDef", model.name, sTitle="load model, from PERC Studio",
        sInput=[",".join(DSL_INPUTS)], sOutput=[",".join(DSL_OUTPUTS)],
        sAddParam=[",".join(n for n in (*model.params, *model.unused) if n not in in_blocks)],
        sAddInter=[",".join(n for n in model.internals if n not in in_blocks)],
        sAddEquat=vardef_lines(model_id, model) + general, desc=description_page(model_id, model))
    macros, references = _create(dsl_type, "IntFolder", "Used Macros"), {}
    for order, block in enumerate(blocks):
        if block.round:
            sides = block.sides[:len(block.inputs)]
            references[block.name] = (
                _create(dsl_type, "BlkSum", block.name, **{f"iInput{side}": 0 if side in sides else 2 for side in range(4)})
                if block.symbol.startswith("Σ") else _create(dsl_type, "BlkMul", block.name))
            continue
        texts = {"sParams": [",".join(block.params)], "sStates": [",".join(block.states)],
                 "sIntern": [",".join(block.internals)]}
        macro = _create(macros, "BlkDef", block.name, isMacro=1, sInput=[",".join(block.inputs)],
                        sOutput=[",".join(block.outputs)], sAddEquat=block.lines, **texts)
        references[block.name] = _create(dsl_type, "BlkRef", block.name, typ_id=macro, order=order, **texts)
    plan = layout(blocks, HEADING)
    _connect(app, dsl_type, blocks, references, plan, drawing(model_id, model, blocks, plan))
    if dsl_type.Check() == 1:
        raise RuntimeError(f"PowerFactory rejected the {model.name} model equations.")
    return dsl_type


def _build_frame(app, folder):
    """The composite model frame: the measurements feed the DSL model, which controls the load."""
    frame = _create(folder, "BlkDef", "PERC Frame", sTitle="voltage and power measurement, DSL model and load",
                    level=0)  # as in PowerFactory's own frames: at a higher level its check looks for equations
    blocks = [Block("Voltage", 1, 1, outputs=list(DSL_INPUTS[:2])),
              Block("Power", 1, 2, outputs=list(DSL_INPUTS[2:])),
              Block("PERC", 2, 1, inputs=list(DSL_INPUTS), outputs=list(DSL_OUTPUTS)),
              Block("Load", 3, 1, inputs=list(DSL_OUTPUTS))]
    more = {"Voltage": {"filtmod": "StaVmea*"}, "Power": {"filtmod": "StaPqmea*"}, "PERC": {"filtmod": "ElmDsl*"},
            "Load": {"filtmod": "ElmLod*", "isLocal": 0, "isMain": 1}}
    slots = {b.name: _create(frame, "BlkSlot", b.name, order=i, sInput=[",".join(b.inputs)], sOutput=[",".join(b.outputs)],
                             **more[b.name]) for i, b in enumerate(blocks)}
    _connect(app, frame, blocks, slots, layout(blocks))
    return frame


def _connect(app, owner, blocks, elements, plan, annotations=()):
    """Make the signals between `owner`'s blocks (or, without annotations, its slots), and draw its diagram."""
    elements, by_name = {None: owner, **elements}, {b.name: b for b in blocks}
    shape, text_format = ("QBlock", "block") if annotations else ("QSlot", "blockslot")
    formats = {name: app.GetGlobalLibrary().SearchObject(TEXT_FORMATS.format(name))
               for name in (text_format, "Label", "dfblk", "lmax_")}
    graphic = _create(owner, "IntGrfnet", owner.loc_name, sSymFile="BlkSyms.dig", iType=1, pDataFolder=owner)
    _create(_create(graphic, "IntFolder", "Settings"), "SetGrfpage", "Format", aDrwFrm=plan.page, iDrwFrm=1)
    if annotations:
        _create(_create(graphic, "IntFolder", "Layers"), "IntGrflayer", "Symbols", layerType=2, layerId=100, iVis=1,
                annotationElementsStr=[part for element in annotations for part in ("$G", element, "/E")])

    def end_of(name, pin, side):
        """The element a signal starts or ends at, with PowerFactory's numbers for its side and pin."""
        if name and by_name[name].round:
            return elements[name], 0, by_name[name].sides[pin] if side == 1 else RIGHT
        return elements[name], side if name else 3 - side, pin

    def symbol(name, kind, x, y, element=None, wide=1.0, high=1.0, **more):
        return _create(graphic, "IntGrf", name, sSymNam=kind, pDataObj=element, rCenterX=x, rCenterY=y, rSizeX=wide,
                       rSizeY=high, iCol=1, iVis=1, iCollapsed=1, iIndLS=1, **{"iLevel": 1, **more})

    def text(parent, name, text_format, chars, **more):
        _create(parent, "SetVitxt", name, format=formats[text_format], chars=chars, **{
            "iLines": 1, "ifont": 2, "iCol": 1, "iLinSt": 1, "iArrowVis": 1, "iBoxRefPt": -1, "iHorAlignPar": 1,
            "iVerAlignPar": 1, "iOrient": 1, "zlvl": 1, **more})

    middle_x, middle_y = (size / 2 for size in PAGES[plan.page])
    # PowerFactory stretches the border to the page, 0.15 mm inside it.
    wide, high, border = (middle_x - 0.15) / 140, (middle_y - 0.15) / 100, []
    for signal, lines in plan.lines.items():
        for i, ((start, pin_from), (end, pin_to), points) in enumerate(lines):
            (origin, side_from, nr_from), (goal, side_to, nr_to) = end_of(start, pin_from, 2), end_of(end, pin_to, 1)
            element = _create(owner, "BlkSig", f"{signal}({i})" if i else signal, pnodfrom=origin, iconfrom=side_from,
                              inodfrom=nr_from, pnodto=goal, iconto=side_to, inodto=nr_to)
            if start is None and i == 0:
                border.append(f"CONPOINT,2,{pin_from},3,-140.000,{(points[0][1] - middle_y) / high:.3f}")
            if end is None:
                border.append(f"CONPOINT,1,{pin_to},9,140.000,{(points[-1][1] - middle_y) / high:.3f}")
            # The signal's name goes before the last corner or the end, where no other line crosses it.
            turn = -2 if points[-1][0] == points[-2][0] else -1
            at = (points[turn][0] - LABEL * (0.7 if end else 1), points[turn][1])
            line = symbol(element.loc_name, "Connector", *at, element, iLevel=10, iRot=90, iOrtho=1)
            for name, nr, way in (("GCO_1", -1, [at, *points[turn - 1::-1]]), ("GCO_2", 1, [at, *points[turn:]])):
                _create(line, "IntGrfcon", name, iDatConNr=nr, iLinSt=1, points=[list(point) for point in way])
            text(line, "lnam_Connector", "Label", 12, do_rot=3, glvl=2, center_x=-2.0, iKeepPos=1, rotate=math.pi / 2)
    for i, (x, y) in enumerate(plan.dots):
        symbol(f"Branch {i + 1}", "__CROSSPOINT__", x, y, iLevel=10)
    whole = symbol("Border", "ThisBlock", middle_x, middle_y, owner, wide, high, sAttr=border, iOrtho=1)
    if not annotations:  # they have a title of their own
        text(whole, "dfblkThisBlock", "dfblk", 40, ifont=5, do_rot=1, glvl=2, center_x=5.0, center_y=-10.0, iBoxRefPt=5,
             iParRefPt=4, iOrient=5, iVerAlignPar=2)
    for block in blocks:
        x, y, width, height = plan.boxes[block.name]
        if block.round:
            circle = symbol(block.name, "SumPoint", x, y, elements[block.name], ROUND / 5, ROUND / 5, iOrtho=1)
            for side in range(1, 5):  # their numbers would stand on the Σ
                text(circle, f"num{side}SumPoint", "lmax_", 1, ifont=1, glvl=1)
            continue
        high = height / 20
        pins = [f"CONPOINT,{end.format(i)},{(pin - y) / high:.3f}"
                for end, ys in zip(("2,{},3,-10.000", "1,{},9,10.000"), plan.pins[block.name], strict=True)
                for i, (_x, pin) in enumerate(ys)]
        box = symbol(block.name, shape, x, y, elements[block.name], width / 20, high, sAttr=pins, iOrtho=1)
        # The format for upper limits, which no block has, hides the name where a symbol says it all.
        text(box, f"block{shape}", "lmax_" if block.symbol else text_format, 24, iLines=3, do_rot=1, glvl=4)


def build_project(app, project, blocks):
    """Fill the empty, active `project` with a source, a bus, the loads of every block and a template of them."""
    grid = project.GetContents("Grid.ElmNet", 1)[0]
    grid.frnom = nominal_hz()
    models = app.GetProjectFolder("blk")
    load_type = _create(app.GetProjectFolder("equip"), "TypLod", "PERC controlled load",
                        # All dynamic, with no voltage dependence of its own (the default is 2) and as wide a voltage
                        # range as it takes: P and Q are then exactly what the DSL model asks for.
                        lodst=0, kpu=0.0, kqu=0.0, udmin=0.01, udmax=10.0)

    types = {}
    for model_id in dict.fromkeys(block["model_id"] for block in blocks if "clod" not in block):
        types[model_id] = _build_dsl_type(app, models, model_id)

    frame = _build_frame(app, models)
    bus = _create(grid, "ElmTerm", "Bus", uknom=BUS_KV)
    for block in blocks:
        name = block["name"]
        if "clod" in block:
            _build_clod(app, grid, bus, block)
            continue
        load = _create(grid, "ElmLod", name, typ_id=load_type, mode_inp="PQ", plini=block["mw"], qlini=block["mvar"],
                       bus1=_create(bus, "StaCubic", name))
        plant = _create(grid, "ElmComp", f"{name} model", typ_id=frame)
        voltage = _create(plant, "StaVmea", "Voltage", pbusbar=bus)
        power = _create(plant, "StaPqmea", "Power", pcubic=load.bus1, i_mode=0, i_orient=0)  # MW and Mvar into the load
        dsl = _create(plant, "ElmDsl", "PERC", typ_id=types[block["model_id"]], **block["params"])
        for param, value in block["params"].items():
            stored = dsl.GetAttribute(param)
            if abs(stored - value) > 1e-6 * max(1.0, abs(value)):  # PowerFactory stores single precision
                raise RuntimeError(f"PowerFactory stored {param} = {stored} instead of {value}.")
        by_slot = {"Voltage": voltage, "Power": power, "PERC": dsl, "Load": load}
        plant.pelm = [by_slot[slot.loc_name] for slot in plant.pblk]

    template = _build_template(app, grid)  # before the source, which belongs to this test network only
    _create(grid, "ElmVac", "Source", Unom=BUS_KV, usetp=1.0, bus1=_create(bus, "StaCubic", "Source"),
            leadUinput=1)  # parameter events on u0 (pu) and F0Hz then step the voltage and frequency
    _draw(app, grid, template)


def write_project(project, path):
    project.Deactivate()  # PowerFactory only exports an inactive project
    # Next to the project, not in it: the command holds this computer's path, which must not end up in the file.
    command = _create(project.GetParent(), "ComPfdexport", "PERC Studio export")
    try:
        command.g_objects = [project]
        command.g_file = path
        if command.Execute() or not os.path.isfile(path):
            raise RuntimeError(f"PowerFactory could not write {path}.")
    finally:
        _delete(command)
