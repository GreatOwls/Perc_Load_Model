# Getting started

PERC Studio accelerates data center modeling for transmission planning
engineers. It builds documented PSS/E dynamic load models for a large,
power-electronics-heavy load such as a data center, across several load models
(the PERC1 and PERC2 variants today). You choose a model, a ride-through
standard or tier, adjust the model if you have better data, and watch the
simulated response update as you go. The app then writes:

- a **`.dyr` file** with records in the exact CON layout of the vendor model;
  and
- an **HTML report** that records every assumption, the parameter values,
  the preset's citation and the response plots, for review or a study file.

The app does not include PSS/E or the model DLLs. You need PSS/E (and, for
the DLL variants, the DLL) to run the exported `.dyr` file in a study.

## Install and launch

Windows 10 or 11 (64-bit). No administrator rights and no internet
connection are needed.

- **Installer:** run `PERC-Studio-<version>-Setup.exe`. It installs
  for your user account only and adds a desktop shortcut and a Start-menu
  entry.
- **Portable ZIP:** extract `PERC-Studio-<version>-win64.zip`
  anywhere, then double-click **Create Desktop Shortcut.cmd** once. You can
  also run `PERC Studio.exe` from the extracted folder directly.

Launch the app from the **PERC Studio** desktop shortcut.

## The window

The tabs along the top of the window:

| Tab | Use it for |
|---|---|
| **Screening** | A quick, single-block estimate: name the load, give its bus and size, pick a ride-through preset, export. |
| **Post-Commissioning** | A full facility, with separate blocks for IT/UPS and cooling VFD load and every parameter editable. |
| **Documentation** | This library. **Preset docs** beside any preset opens that preset's page here. |

The **60 Hz | 50 Hz** switch at the top right sets the
[system frequency](#50-hz-systems). The pill beside it shows the app version. The footer carries the
engineering-tool notice.

## 50 Hz systems

Click **50 Hz** at the top right to work on a 50 Hz system. It applies to
Screening and Post-Commissioning together, and the app opens the same way next
time. Black-Box Validation always runs at 60 Hz.

- **Frequency settings keep their percentage of nominal.** Presets and defaults
  are scaled by 50/60: 58 Hz becomes 48.33 Hz and 62 Hz becomes 51.67 Hz. The
  frequency tables of the PJM and NERC PRC-029-1 presets are scaled the same way.
  These are not published 50 Hz values.
- **Your own values are your choice.** If you typed or imported frequency
  settings, the app asks whether to scale them or keep them. It asks again each
  time you import a `.dyr` at 50 Hz.
- **One cycle is 20 ms**, so a 5-cycle voltage event lasts 0.100 s. The frequency
  slider keeps its offset: 1.5 Hz below nominal is 48.5 Hz.
- The live chart, the report and the PowerFactory export use a 50 Hz base.

What **Save .dyr…** does at 50 Hz depends on the model:

| Model | Save .dyr at 50 Hz |
|---|---|
| PERC1 DLL, PERC2 DLL v2.3 | Not possible. The DLL always measures frequency against 60 Hz, so the settings would trip at the wrong frequency. One such block stops the whole Post-Commissioning file. |
| PERC2 standard | Written with the real 50 Hz-system values (such as `FLC1` 48.33) and a warning: this is not tested in a 50 Hz PSS/E case. |
| PERC1 standard | Written as usual. It has no settings in Hz. |
| User-defined | Your record is written as it is, with a warning that the app did not check or convert it. |

`FREQ50`, the PERC2 DLL's 50 Hz flag, follows the switch. The model does not use it.

## Screening

1. **Model** (the bar along the top). Choose the **PERC1 model version**
   (DLL for PSS/E 34/35, or the PSS/E 36.7 standard model), the **PSS/E
   record** format (Bus, Owner, Zone, Area or All) and a **Ride-through
   preset**. The badge beside the preset says where it comes from:
   **Internal** for the three generic tiers (Extended, Standard, Minimal,
   internal engineering judgments) and **Published standard** for the
   grid-operator standards (see [Preset library overview](presets/README.md)).
   Hover over the preset for its source and full citation; **Preset docs**
   opens its page.
2. **1 · Load.** Enter the facility name, load ID, bus number and name, and
   the active and reactive power of the load. Owner, Zone and Area records
   also ask for that number.
3. **2 · Parameters.** One row per group of parameters, each with a short
   summary of its values (for example `UV 0.70 pu · 0.02 s`). Click a row to
   open its fields. Edited rows are shaded and bold, and the count shows how
   many parameters differ from the preset ("2 edited"). **Reset to preset**
   is available once something is edited; **Revert this row** inside a row
   undoes just that row.
4. **Export.** **Save .dyr…** writes the model; **Save .pfd…** writes it for
   [PowerFactory](#exporting-to-powerfactory); **Save report…** writes a
   short PERC1 screening report (the load, the preset and its citation, the
   parameters, the response plots and the `.dyr` text). **View .dyr** shows
   the record text.

Choosing another preset, importing another file or changing the model
version while parameters are edited asks before discarding the edits.

### Inspecting an existing `.dyr`

**Import .dyr…** (at the right of the model bar, on every block) loads a PERC1 record from a
`.dyr` file so the live chart shows what the file's model does before you simulate it.

- The model version switches to the file's (PERC1 DLL or PERC1 standard), and every
  parameter appears in the editor. The preset field is replaced by the **Imported file**
  name, and the chart has no preset envelope to compare against.
- If the file holds several records, a list asks which one to load. CLOD records are
  listed but cannot be inspected.
- A value outside the editor's usual range is kept as written and flagged under the
  fields; it is not clamped.
- Edits are shown against the file's values. The exported record uses the
  file's parameters plus your edits. The record format and load ID come from the
  app's settings, not from the file.
- **Reset to file** returns to the file's values and keeps the file.
  **Use a preset instead** (or choosing a preset) replaces the imported record.

Screening results are labeled as placeholders in the report until they are
replaced with vendor or field-validated values.

## Post-Commissioning

The steps run along the top, each with its block's MW; the bar at the right
shows the load split.

1. **Site.** Facility, bus, total load and the percentage split across
   IT / UPS, cooling VFD, CLOD motors and other load. The split must total
   100%. Record format and each block's load ID are set here too.
2. **IT / UPS** and **VFD.** The strip under the steps sets **Model for this
   block**: each block can use its own PERC1 version, with its own preset or
   imported file (the same controls as on Screening). The panel on the left
   sets the **Operating mode** (UPS type or VFD front end, which sets the
   ZIP exponents) and the parameter rows:
   - **Voltage ride-through:** all four undervoltage and four overvoltage
     trip stages, and each direction's reconnect settings.
   - **Frequency ride-through:** the frequency deadband, trip delays and
     reconnect settings.
   - **Trip / reconnect fractions**, **ZIP exponent**, **Current limits**
     and **Other** (`DROOPA`, `TRA`).

   Hover over any parameter label to see its CON name. Under the charts,
   **Facility response to this event** shows how every block responds to
   the same event.
3. **Cooling motors.** Only if the facility has conventional, non-VFD cooling
   motors. **Motor facility type** and the lighting box fill in the **Motor
   composition** percentages, which you can then edit. The `.dyr` and the
   report include the motors when their share on **Site** is above 0%.
4. **Review & export.** A card per block (model, preset or file, edits, MW)
   and every exported value, with **Save .dyr…**, **Save .pfd…** (see
   [Exporting to PowerFactory](#exporting-to-powerfactory)) and
   **Save report…** (the full facility report: facility summary, load
   composition and every block).

## Exporting to PowerFactory

**Save .pfd…** writes a DIgSILENT PowerFactory project with the PERC blocks (all
four versions) and the cooling motors. It needs PowerFactory 2025 SP4 with a licence on the same computer:
the app starts it in the background, builds a temporary project, exports it
and deletes it again. Close PowerFactory 2025 SP4 first if it is open.

The project holds a voltage source, a bus and, for each PERC block, a load
with its MW and Mvar and a composite model (`ElmComp`) that controls it. The
composite model has a voltage measurement (`StaVmea`) at the bus and a power
measurement (`StaPqmea`) at the load.

The PERC model reads the measured MW and Mvar once, when the simulation is
initialised, as the size of the load before the event (`MWinit` and `Mvarinit`).
To change the size, change the MW and Mvar of the load in PowerFactory and
initialise again. Keep the measurement on the load's own connection: at a point
that also feeds other loads, the size would be wrong.

The cooling motors become up to three elements: large motors, small motors and one
static load for the rest. Their size is the facility's MW times the **Motors**
share, split by the **Motor composition** percentages.

1. In PowerFactory, import the `.pfd` file and activate the project.
2. To try the model, add a parameter event on `Source` to an RMS simulation:
   variable `u0` (pu) for a voltage step, `F0Hz` for a frequency step.
3. To use it in your own network, take the template (below).

### The template

`PERC Studio load`, in the project's **Library > Templates**, holds everything
the load needs and nothing from the test network: the bus, the loads with their
composite models, the cooling motors, a diagram, and a **Library** folder with
all types, the frame and the DSL models.

1. In the Data Manager, copy the template to **Library > Templates** of your
   own project.
2. Open your grid's diagram with freeze mode off, choose **General templates**
   in the drawing tools, select the template and click in the diagram to place it.
3. Connect the bus to your network and set its rated voltage (138 kV) to yours.
   If there are cooling motors, set the rated voltage of their types too. Their
   rated frequency is the system frequency you chose in the app.

Placing it adds the loads you exported, at their exported MW and Mvar.

### The block diagrams

Each DSL model is a block diagram drawn like the usual PERC1 and PERC2 block
diagrams, with transfer functions, sums, products, limiters and the deadband as
symbols. Trips, cease, reconnect and ramp are at the top, the active and
reactive power paths below. The composite model frame has a diagram too.

| In the diagram | Meaning |
|---|---|
| Green box or green text | Set at the start: `MWinit` and `Mvarinit` from the measured `p` and `q` |
| Numbered blue circle | A state; the **States** list names them |
| Orange text | The limits of a limiter |
| **Fraction on** (grey) | The part of the load that is on: trips, reconnect and ramp |
| **Current limit logic** (yellow) | PERC2 standard: shares `Imax` between active and reactive current |
| **Network boundary** | From current to the MW and Mvar of the load |

To open one, right-click the DSL model `PERC` (inside the load's composite
model) or its type in **Library > Dynamic Models** and choose
**Diagrams > Show Diagram**. Double-click a block, then its type, to see its
equations. Opened from the DSL model, the diagram also shows the signals' values
once a simulation is initialised.

The diagram is the model: PowerFactory builds the equations from it. Lines with
a number, such as `u(1)` and `u(2)`, are branches of the same signal. The
symbols, colours and lists are on a drawing layer, **Symbols**, below the blocks:
they do not change if you edit a block. The model's own equations hold the
start values of its states.

In the standard models, the Mvar that `QPratio` does not cover are a fixed shunt
at the bus (`Qx`), where some published diagrams add a current (`Iqvextra`)
before the ceasing. The shunt therefore stays on when the load ceases.

### What each variable means

Every parameter, input, output, state and internal variable of the DSL models
has a unit and a short name, which PowerFactory shows in the model's dialog and
in variable lists and plots. The **Description** page of each DSL model
(`PERC1`, `PERC2 DLL`, `PERC1 standard`, `PERC2 standard`) lists them all with
a longer explanation.

All values of the PSS/E record are exported. Those the model stores but does not
use (channels B to D and frequency stages 2 to 4 of the DLL models, for example)
are named **Not used**: changing them has no effect.

### What to know

- The models are PERC Studio's own DSL versions of the measured
  [PERC behavior](model_overview.md), not the PSS/E models. They match the
  live chart; they have not been compared with PSS/E directly.
- User-defined blocks and the "Other" load are not exported; the app names the
  loads it left out.
- In the two standard models, `QPratio` sets how much of the Mvar the PERC block
  carries. It is 0 by default. The rest is a fixed shunt here (Mvar follows V²
  and stays on when the load ceases); how PSS/E treats it has not been measured.
- The standard models always act here. PSS/E switches them off for a load below
  5 MW, with an active-to-reactive ratio below 1.61, or on a bus at or below
  0.97 pu at the start.
- The reactive power, washouts and lead-lags of the standard models follow
  Siemens' data sheet; the live chart does not show them.
- The washouts and lead-lags of the two DLL models are off by default and have
  no field in the app, except `TAQ` and `TBQ` of PERC2 DLL. They come from an
  imported `.dyr`, or can be set in PowerFactory. Their washouts follow the published
  [PERC1 equations](https://arxiv.org/abs/2611.21144); the DLLs' own have not
  been measured.
- The cooling motors approximate PSS/E's CLOD. The motor inertias are CLOD's
  (1.0 s large, 0.6 s small), but the motor circuit is IEEE typical data,
  because CLOD's own is only in the PSS/E manual. Transformer exciting current
  counts as part of the remainder, and lighting does not go out in a deep sag.
- PERC frequency settings are on the base you chose in the app, 60 Hz or 50 Hz. Export
  with the frequency of your network: in a 50 Hz network, a file exported at 60 Hz
  acts at the same per-unit frequency (58 Hz acts at 48.33 Hz).
- Post-Commissioning has no Mvar field, so Mvar comes from a 0.99 power
  factor.
- With a simulation step longer than the filters (`TVM`, `TFRQ`, `TRA`, or `Tv`,
  `Tf`, `Tt`; about 0.02 s), trip times are only as exact as the step. Use 1 ms
  to compare with the live chart.

## Reading the live chart

Each PERC1 block (and the Screening block) has a live chart on the right that
updates as you change anything.

- Choose **Voltage event** or **Frequency event**.
- The sliders set the event: **duration** (in cycles for a voltage event,
  seconds for a frequency event) and **depth** (a positive depth is a sag, a
  negative depth a swell; for frequency, the offset from nominal).
- The verdict strip above the charts says **TRIPS** or **RIDES THROUGH**,
  when the block trips and reconnects, and the load tripped, the load
  reconnected and the ramp time.
- **Voltage at the load bus** (or frequency, for a frequency event) shows the
  event with the block's trip and reconnect thresholds. **Power output**
  shows the fraction of the block's power online, with a strip underneath
  marking when it is online, ceased (and what fraction ceased) and
  reconnecting.
- **Voltage vs. standard** places every trip stage and the event on the
  selected preset's ride-through envelope: the result ("Both stages OK"),
  and whether the event falls where the preset permits a trip. For a
  frequency event it uses the preset's frequency table, or says the preset
  has none.
- Zoom and pan with the chart toolbar. Changing a slider keeps your zoom.

**The live chart is a fast simulation of the model, not PSS/E.** It follows
the rules measured in PSS/E: the filtered-voltage trip timing, the reconnect
window, frequency droop and the current limits. Its event recovers to exactly
nominal, so a preset with `VRPA = 1.00` stays tripped there. Read
[Model behavior and limitations](model_behavior.md) for what each rule means
for a study.

## Before using a model in a study

- Confirm the preset's numbers against the entity's current primary
  document. Each preset page lists its exact source.
- Check the load bus voltage in your power-flow case. Some presets trip at a
  steady voltage at their continuous limit (see
  [Model behavior and limitations](model_behavior.md#check-the-operating-voltage-first)).
- Review `VRPA` for the grid-operator presets. With the shipped
  `VRPA = 1.00`, a block reconnects in PSS/E only if the voltage settles
  above 1.00 pu.
- Replace placeholder values with vendor or field-validated data where you
  have it.

## Feedback and support

Questions, bug reports and suggestions are welcome on the project's
[GitHub Issues](https://github.com/TimThacker/perc-studio/issues) page. Include the version shown on the **About** page and, for a
problem, the steps that led to it and the saved `.dyr` file or report.
