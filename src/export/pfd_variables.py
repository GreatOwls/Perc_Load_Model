"""What every variable of the DSL models in `pfd_models.py` is, for the .pfd export.

PowerFactory shows the unit and name beside a variable (from `vardef` lines in the equations), and the longer text on
the model's Description page. The standard models' parameters reuse the texts the app shows for them.
"""

from __future__ import annotations

import textwrap

from export.pfd_models import DSL_INPUTS, DSL_OUTPUTS, DslModel
from load_models.base import nominal_hz
from load_models.perc1_standard.cons import CON_SPECS as PERC1_STANDARD_SPECS
from load_models.perc2_standard.cons import CON_SPECS as PERC2_STANDARD_SPECS

# name: (unit, name, more), as PowerFactory needs them: a unit has at most 10 characters, a name fits one 80 character
# line, and neither has a quotation mark.
Variables = dict[str, tuple[str, str, str]]

_SHARED: Variables = {
    "u": ("pu", "Voltage at the load bus",
          "From the voltage measurement (StaVmea) in the composite model, in pu of the bus's rated voltage."),
    "fe": ("pu", "Frequency at the load bus",
           "From the voltage measurement (StaVmea), in pu of the network's nominal frequency. 1 pu counts as 60 Hz."),
    "p": ("MW", "Measured active power of the load, used only at the start",
          "From the power measurement (StaPqmea) at the load. Sets P0; the model ignores it after the start."),
    "q": ("Mvar", "Measured reactive power, used only at the start",
          "From the power measurement (StaPqmea) at the load. Sets Q0; the model ignores it after the start."),
    "Pext": ("MW", "Active power the load draws", "Drives the load element (ElmLod)."),
    "Qext": ("Mvar", "Reactive power the load draws", "Drives the load element (ElmLod)."),
    "P0": ("MW", "Active power before the event", "The measured p at the start, then constant."),
    "Q0": ("Mvar", "Reactive power before the event", "The measured q at the start, then constant."),
    "xv": ("pu", "Measured voltage: u after the voltage filter", "Every voltage check of the model uses it."),
    "xip": ("pu", "Active current the load draws",
            "On the block's MVA base, after the converter lag. Active power is voltage times this."),
    "xiq": ("pu", "Reactive current the load draws",
            "On the block's MVA base, after the converter lag. Reactive power is voltage times this."),
    "xr": ("pu", "Reconnect ramp: 0 at its start, 1 when finished",
           "Reset to 0 whenever the load is off; rises in a straight line over the ramp time once it reconnects."),
    "vm": ("pu", "Measured voltage, as the voltage checks see it", "The state xv, passed on to other blocks."),
    "wp": ("pu", "Change of active power from the voltage washout", "On the MVA base."),
    "wq": ("pu", "Change of reactive power from the voltage washout", "On the MVA base."),
    "pini": ("pu", "Active power before the event", "On the MVA base."),
    "qini": ("pu", "Reactive power before the event", "On the MVA base."),
    "pv": ("pu", "Active power order at the measured voltage", "On the MVA base, with the voltage exponent."),
    "qv": ("pu", "Reactive power order at the measured voltage", "On the MVA base, with the voltage exponent."),
    "ipmw": ("MW", "Active current the load draws, in MW at 1 pu voltage", ""),
    "iqmv": ("Mvar", "Reactive current the load draws, in Mvar at 1 pu", ""),
    "ipt": ("pu", "Active current order", "On the MVA base, after the limits and fracon, before the converter lag."),
    "iqt": ("pu", "Reactive current order", "On the MVA base, after the limits and fracon, before the converter lag."),
    "ip": ("pu", "Active current the load draws", "The state xip, passed on to the block that works out the power."),
    "iq": ("pu", "Reactive current the load draws", "The state xiq, passed on to the block that works out the power."),
    "vf": ("pu", "Measured voltage, at least 0.001 pu", "xv, kept above zero because the current orders divide by it."),
    "off": ("0/1", "1 while the load is ceased", "Set by a trip or cease, cleared by rec."),
    "rec": ("0/1", "1 at the moment the load reconnects", "Ends off and starts the ramp xr."),
    "recl": ("0/1", "rec of the previous time step", "Clears the stored trips without an algebraic loop."),
    "ever": ("0/1", "1 once the load has ceased at least once", "Stays 1 until the end of the simulation."),
    "fracon": ("pu", "Fraction of the load that is on",
               "1 before any trip; 1 minus the ceased fraction while off; then it ramps up by the part that reconnects."),
}

_DLL: Variables = {
    **_SHARED,
    "LFM": ("pu", "Load factor: sets the MVA base, MW / LFM", "The current limits are in pu on this base. Keep it above 0."),
    "IPMINA": ("pu", "Active current, lower limit", "On the MVA base MW / LFM."),
    "IPMAXA": ("pu", "Active current, upper limit",
               "On the MVA base MW / LFM. Below LFM the load cannot draw its full power at 1 pu voltage."),
    "IQMINA": ("pu", "Reactive current, lower limit", "On the MVA base MW / LFM."),
    "IQMAXA": ("pu", "Reactive current, upper limit", "On the MVA base MW / LFM."),
    "NPA": ("-", "Voltage exponent of active power (0 = P, 1 = I, 2 = Z)",
            "Power follows voltage to this exponent: 0 constant power, 1 constant current, 2 constant impedance."),
    "NQA": ("-", "Voltage exponent of reactive power (0 = P, 1 = I, 2 = Z)", "As NPA, for reactive power."),
    "DROOPA": ("pu/pu", "Frequency droop gain",
               "Change of active power (pu of the load) per pu of frequency beyond the deadband DBA. 0 turns it off."),
    "DBA": ("Hz", "Frequency droop deadband", "No droop while the frequency is within DBA of 60 Hz."),
    "TVM": ("s", "Voltage filter time constant", "Between u and xv. Below 0.001 s the model uses 0.001 s."),
    "TFRQ": ("s", "Frequency filter time constant", "Between fe and xf. Below 0.001 s the model uses 0.001 s."),
    "TRA": ("s", "Converter current lag", "Between the current orders and the current. At least 0.001 s is used."),
    "KWASHA": ("pu*s", "P-path washout gain",
               "Washout sK/(1+sT) on the unfiltered bus voltage, added to the active power order. 0 turns it off."),
    "TWASHA": ("s", "P-path washout time constant", "0 turns the washout off."),
    "KWASHQ": ("pu*s", "Q-path washout gain",
               "Washout sK/(1+sT) on the unfiltered bus voltage, added to the reactive power order. 0 turns it off."),
    "TWASHQ": ("s", "Q-path washout time constant", "0 turns the washout off."),
    "TA": ("s", "P-path lead time constant", "Lead-lag (1+sTA)/(1+sTB). Equal values cancel out."),
    "TB": ("s", "P-path lag time constant", "0 turns the lead-lag off here; in PSS/E, TA must then be 0 too."),
    "CMTDELAY": ("s", "Communication delay added to every trip delay", "0 for none."),
    "CMTDELAYC": ("s", "Communication delay added to every reconnect delay", "0 for none."),
    "FCEASE": ("pu", "Fraction of the load that trips", "0 to 1. 0 turns every trip off."),
    "FRECON": ("pu", "Fraction of the tripped load that reconnects",
               "After the ramp the load is 1 - FCEASE + FCEASE x FRECON of what it was."),
    "VRPA": ("pu", "Reconnect window, lower voltage",
             "Voltage must be between VRPA and VRUPA for the reconnect delay of an under- or overvoltage trip to run."),
    "VRUPA": ("pu", "Reconnect window, upper voltage", "See VRPA."),
    "TDRA": ("s", "Reconnect delay after an undervoltage trip",
             "Time inside the voltage window before the ramp; leaving the window restarts it."),
    "TRUPA": ("s", "Reconnect delay after an overvoltage trip",
              "Time inside the voltage window before the ramp; leaving the window restarts it."),
    "RAMPA": ("s", "Reconnect ramp time after an undervoltage trip",
              "The load comes back in a straight line over this time (PERC2 DLL: over this time x LFM). 0 is at once."),
    "RAMPUA": ("s", "Reconnect ramp time after an overvoltage trip", "As RAMPA."),
    "FUFRN1": ("Hz", "Reconnect window, lower frequency",
               "Frequency must be between FUFRN1 and FOFRN1 for the reconnect delay of a frequency trip to run."),
    "FOFRN1": ("Hz", "Reconnect window, upper frequency", "See FUFRN1."),
    "FUFTP1": ("Hz", "Underfrequency trip: frequency", "The load trips after xf stays below this for TUFTP1."),
    "TUFTP1": ("s", "Underfrequency trip: delay", "Restarts when the frequency recovers."),
    "TUFRN1": ("s", "Reconnect delay after an underfrequency trip", "Time inside the frequency window before the ramp."),
    "RUFRN1": ("s", "Reconnect ramp time after an underfrequency trip",
               "The load comes back in a straight line over this time. 0 is at once."),
    "FOFTP1": ("Hz", "Overfrequency trip: frequency", "The load trips after xf stays above this for TOFTP1."),
    "TOFTP1": ("s", "Overfrequency trip: delay", "Restarts when the frequency recovers."),
    "TOFRN1": ("s", "Reconnect delay after an overfrequency trip", "Time inside the frequency window before the ramp."),
    "ROFRN1": ("s", "Reconnect ramp time after an overfrequency trip",
               "The load comes back in a straight line over this time. 0 is at once."),
    "xf": ("Hz", "Measured frequency: fe x 60 Hz after the frequency filter", "Every frequency check and the droop use it."),
    "pref": ("pu", "Active power order at 1 pu voltage",
             "In pu of P0. Set at the start so that the load draws P0, unless IPMAXA limits it."),
    "qref": ("pu", "Reactive power order at 1 pu voltage", "In pu of P0. Set at the start so that the load draws Q0."),
    "xwp": ("pu", "Washout filter of the active power path", "u behind the time constant TWASHA."),
    "xlp": ("pu", "Lead-lag filter of the active power path", "On the MVA base, behind the time constant TB."),
    "xwq": ("pu", "Washout filter of the reactive power path", "u behind the time constant TWASHQ."),
    "ap": ("pu", "Active power order before the lead-lag", "On the MVA base: pini plus droop plus washout."),
    "aq": ("pu", "Reactive power order before the lead-lag", "On the MVA base: qref x LFM plus washout."),
    "yp": ("pu", "Active power order after the lead-lag", "On the MVA base."),
    "yq": ("pu", "Reactive power order after the lead-lag", "On the MVA base. Only PERC2 has this lead-lag."),
    "pini": ("pu", "Active power before the event, taken to 1 pu voltage", "On the MVA base: pref x LFM."),
    "qini": ("pu", "Reactive power before the event, taken to 1 pu", "On the MVA base: qref x LFM."),
    "df": ("Hz", "Frequency deviation from 60 Hz", ""),
    "dfe": ("Hz", "Frequency deviation beyond the droop deadband", ""),
    "dp": ("pu", "Change of active power from frequency droop, MVA base", "droop x pini."),
    "droop": ("pu", "Change of active power from frequency droop", "In pu of the load."),
    "arm": ("0/1", "1 while the trip timers may run", "No trip stage has tripped yet and FCEASE is above 0."),
    "tuv": ("0/1", "Undervoltage trip: 1 when any stage has timed out", ""),
    "tov": ("0/1", "Overvoltage trip: 1 when any stage has timed out", ""),
    "tuf": ("0/1", "Underfrequency trip: 1 when it has timed out", ""),
    "tof": ("0/1", "Overfrequency trip: 1 when it has timed out", ""),
    "suv": ("0/1", "1 from an undervoltage trip until the load reconnects", ""),
    "sov": ("0/1", "1 from an overvoltage trip until the load reconnects", ""),
    "suf": ("0/1", "1 from an underfrequency trip until the load reconnects", ""),
    "sof": ("0/1", "1 from an overfrequency trip until the load reconnects", ""),
    "soff": ("0/1", "1 while any trip stage holds the load off", "One of suv, sov, suf or sof is 1."),
    "vin": ("0/1", "1 while the voltage is inside the reconnect window", "VRPA < xv < VRUPA."),
    "fin": ("0/1", "1 while the frequency is inside the reconnect window", "FUFRN1 < xf < FOFRN1."),
    "ruv": ("0/1", "1 when the reconnect delay of an undervoltage trip is over", ""),
    "rov": ("0/1", "1 when the reconnect delay of an overvoltage trip is over", ""),
    "ruf": ("0/1", "1 when the reconnect delay of an underfrequency trip is over", ""),
    "rof": ("0/1", "1 when the reconnect delay of an overfrequency trip is over", ""),
    "srec": ("0/1", "1 when every kind of trip that happened may reconnect", "After more than one kind, all delays count."),
    "luv": ("0/1", "1 if the latest trip was undervoltage", "Chooses the ramp time."),
    "lov": ("0/1", "1 if the latest trip was overvoltage", "Chooses the ramp time."),
    "luf": ("0/1", "1 if the latest trip was underfrequency",
            "Chooses the ramp time. If luv, lov and luf are all 0, the latest trip was overfrequency."),
    "rampu": ("s", "Ramp time used after an undervoltage trip", "RAMPA; PERC2 DLL multiplies it by LFM."),
    "rampo": ("s", "Ramp time used after an overvoltage trip", "RAMPUA; PERC2 DLL multiplies it by LFM."),
    "stramp": ("s", "Ramp time of the latest kind of trip", ""),
    "tramp": ("s", "Ramp time in use", "stramp, or the momentary cessation ramp in PERC2 DLL. At least 0.001 s is used."),
    "fm": ("Hz", "Measured frequency, as the frequency checks see it", "The state xf, passed on to other blocks."),
    "ipo": ("pu", "Active current order before the limits", "On the MVA base."),
    "iqo": ("pu", "Reactive current order before the limits", "On the MVA base."),
    "ipl": ("pu", "Active current order after the limits", "On the MVA base, before fracon and the converter lag."),
    "iql": ("pu", "Reactive current order after the limits", "On the MVA base, before fracon and the converter lag."),
    # PERC2 DLL only (PERC1 has the four from VLBLK to TDELY, but does not use them)
    "TAQ": ("s", "Q-path lead time constant", "Lead-lag (1+sTAQ)/(1+sTBQ). Equal values cancel out."),
    "TBQ": ("s", "Q-path lag time constant", "0 turns the lead-lag off here; in PSS/E, TAQ must then be 0 too."),
    "xlq": ("pu", "Lead-lag filter of the reactive power path", "On the MVA base, behind the time constant TBQ."),
    "MCFLAG": ("0/1", "Momentary cessation: 1 = on, 0 = off", "PSS/E's ICON(M+1)."),
    "VLBLK": ("pu", "Momentary cessation: ceases below this voltage", "Without a delay."),
    "VUBLK": ("pu", "Momentary cessation: ceases above this voltage", "Without a delay."),
    "TBLK": ("s", "Momentary cessation: reconnect delay", "Added to TDELY; runs inside the window VLRCMC to VURCMC."),
    "TDELY": ("s", "Momentary cessation: extra reconnect delay", "Added to TBLK."),
    "VLRCMC": ("pu", "Momentary cessation: reconnect window, lower voltage",
               "Voltage must be between VLRCMC and VURCMC for the reconnect delay to run."),
    "VURCMC": ("pu", "Momentary cessation: reconnect window, upper voltage", "See VLRCMC."),
    "RAMPAMC": ("s", "Momentary cessation: ramp time after low voltage",
                "The load comes back in a straight line over this time. 0 is at once."),
    "RAMPUAMC": ("s", "Momentary cessation: ramp time after high voltage",
                 "The load comes back in a straight line over this time. 0 is at once."),
    "mcarm": ("0/1", "1 while momentary cessation may start", "MCFLAG is on, FCEASE is above 0 and the load is on."),
    "smu": ("0/1", "1 while ceased by low voltage (momentary cessation)", ""),
    "smo": ("0/1", "1 while ceased by high voltage (momentary cessation)", ""),
    "mcin": ("0/1", "1 while the cessation reconnect delay may run",
             "Voltage is inside VLRCMC to VURCMC and no trip stage holds the load off."),
    "rmu": ("0/1", "1 when the delay after a low-voltage cessation is over", ""),
    "rmo": ("0/1", "1 when the delay after a high-voltage cessation is over", ""),
    "lmu": ("0/1", "1 if the latest reconnect followed a low-voltage cessation", "Chooses the ramp RAMPAMC."),
    "lmo": ("0/1", "1 if the latest reconnect followed a high-voltage cessation", "Chooses the ramp RAMPUAMC."),
}
for _i, _n in enumerate(("", "1", "2", "3"), 1):
    _DLL |= {
        f"VDPA{_n}": ("pu", f"Undervoltage trip stage {_i}: voltage", f"Trips after xv stays below this for DMA{_n}."),
        f"DMA{_n}": ("s", f"Undervoltage trip stage {_i}: delay", "Restarts when the voltage recovers."),
        f"VDUA{_n}": ("pu", f"Overvoltage trip stage {_i}: voltage", f"Trips after xv stays above this for TDUA{_n}."),
        f"TDUA{_n}": ("s", f"Overvoltage trip stage {_i}: delay", "Restarts when the voltage recovers."),
    }

# The values PSS/E stores but the DLLs do not use.
_DLL |= {
    "FREQ50": ("0/1", "50 Hz system", "PSS/E's ICON(M)."),
    "FRA": ("-", "Fraction of the load in channel A", "The model's document requires 1."),
    "VNOMA": ("pu", "Nominal voltage of channel A", "The model's document requires 1."),
}
for _c in "ABCD":
    _DLL |= {f"ZETA{_c}": ("-", f"Channel {_c}: damping ratio", ""), f"WNA{_c}": ("-", f"Channel {_c}: natural frequency", "")}
for _c in "BCD":
    _DLL |= {f"{_n[:-1]}{_c}": (_DLL[_n][0], f"Channel {_c}: as {_n} of channel A", "") for _n in (
        "VDPA", "DMA", "TDRA", "VRPA", "RAMPA", "DROOPA", "KWASHA", "TWASHA", "FRA", "NPA", "VNOMA", "IPMAXA", "IPMINA",
        "IQMAXA", "IQMINA", "TRA", "NQA", "DBA", "VDUA", "TDUA", "VRUPA", "TRUPA", "RAMPUA")}
    _DLL |= {f"{_n}{_c}": ("s", f"Channel {_c}: as {_n} of channel A", "") for _n in ("TA", "TB")}
for _i in "234":
    _DLL |= {f"{_n[:-1]}{_i}": (_DLL[_n][0], f"Frequency stage {_i}: as {_n} of stage 1", "") for _n in (
        "FUFTP1", "TUFTP1", "FUFRN1", "TUFRN1", "RUFRN1", "FOFTP1", "TOFTP1", "FOFRN1", "TOFRN1", "ROFRN1")}

_STANDARD: Variables = {
    **_SHARED,
    "xf": ("pu", "Measured frequency deviation, after the frequency filter", "0 is nominal frequency, 0.01 is 0.6 Hz."),
    "xwp": ("pu", "Washout filter of the active power path", "u behind the time constant Tvp."),
    "xlp": ("pu", "Lead-lag filter of the active power path", "On the MVA base, behind the time constant Tbp."),
    "xwq": ("pu", "Washout filter of the reactive power path", "u behind the time constant Tvq."),
    "xlq": ("pu", "Lead-lag filter of the reactive power path", "On the MVA base, behind the time constant Tbq."),
    "V0": ("pu", "Voltage before the event", "Taken from the load flow at the start and then constant."),
    "Qx": ("Mvar", "Reactive power of the fixed shunt at the initial voltage",
           "The part of Q0 that QPratio does not cover. It follows voltage squared and stays on when the load ceases."),
    "hold": ("0/1", "1 while a cease waits out Tdelay", "Pauses the ramp. Always 0 in PERC2 standard."),
    "rampt": ("s", "Ramp time in use", "At least 0.001 s is used."),
    "dw": ("pu", "Frequency deviation before the filter", "PERC2 standard holds it at 0 while the voltage is below 0.7 pu."),
    "qpe": ("Mvar", "Reactive power of the electronics", "Without the fixed shunt."),
    "qsh": ("Mvar", "Reactive power of the fixed shunt", "Qx times voltage squared."),
    "fm": ("pu", "Measured frequency deviation, as the droop sees it", "The state xf, passed on to other blocks."),
    "ipi": ("pu", "Active current order before the limits", "On the MVA base."),
    "iqi": ("pu", "Reactive current order before the limits", "On the MVA base."),
    "dfe": ("pu", "Frequency deviation beyond the droop deadband", ""),
    "droop": ("pu", "Change of active power from frequency droop", "On the MVA base."),
    "ap": ("pu", "Active power order before the lead-lag", "On the MVA base: Ldfact plus droop plus washout."),
    "aq": ("pu", "Reactive power order before the lead-lag", "On the MVA base: QPratio x Ldfact plus washout."),
    "yp": ("pu", "Active power order after the lead-lag", "On the MVA base."),
    "yq": ("pu", "Reactive power order after the lead-lag", "On the MVA base."),
    "ipo": ("pu", "Active current order after the limits", "On the MVA base, before fracon and the converter lag."),
    "iqo": ("pu", "Reactive current order after the limits", "On the MVA base, before fracon and the converter lag."),
    "iplo": ("pu", "Active current, lower limit in use", ""),
    "iphi": ("pu", "Active current, upper limit in use", ""),
    "iqlo": ("pu", "Reactive current, lower limit in use", ""),
    "iqhi": ("pu", "Reactive current, upper limit in use", ""),
}


# Where the app's own text says too little here, or describes PSS/E and this model differs.
_STANDARD_NOTES = {
    "QPratio": "The Mvar the PERC block carries, per MW. The rest of the load's Mvar is a fixed shunt, see Qx.",
    "dbfh": "A deviation (0.005 pu = 0.3 Hz), >= 0.",
    "Kvq": "Washout sK/(1+sT) on the unfiltered bus voltage, added to the initial reactive power. 0 disables.",
    "Taq": "Lead-lag (1+sTaq)/(1+sTbq).",
    "Tbq": "0 bypasses the whole lead-lag (Taq is then ignored).",
    "nQ": "Q = Q0 * (V/V0)^nQ in steady state: 0 constant Mvar, 1 current, 2 impedance.",
    "Iqmin": "On the MVA base. In PERC2 standard, Imax can narrow it further.",
    "Tt": "Lag between the current order and the current. The model divides by it: keep it above 0.",
    "TLreconH": "Time inside the reconnect window before the ramp starts.",
    "TFLC1": "Restarts when the frequency recovers.",
    "TFHC1": "Restarts when the frequency recovers.",
    **{f"TVHC{i}": "Restarts when the voltage recovers." + (" Also times point 3." if i == 1 else "") for i in (1, 2, 4)},
}


def _standard_params(specs) -> Variables:
    units = {"": "-", "flag": "0/1", "pu P / pu f": "pu/pu"}
    return {n: (units.get(s.unit, s.unit), s.label, _STANDARD_NOTES.get(n, s.note)) for n, s in specs.items()}


VARIABLES: dict[str, Variables] = {
    "perc1_dll": _DLL,
    "perc2_dll": _DLL,
    "perc1_standard": {
        **_STANDARD, **_standard_params(PERC1_STANDARD_SPECS),
        "offl": ("0/1", "off of the previous time step", ""),
        "tc": ("0/1", "1 when the voltage has been below Vcease for Tcease", ""),
        "win": ("0/1", "1 while the reconnect delay runs",
                "Set above Vrecon while the load is off; cleared by a new dip below Vcease."),
    },
    "perc2_standard": {
        **_STANDARD, **_standard_params(PERC2_STANDARD_SPECS),
        "fhz": ("Hz", "Measured frequency", "60 Hz x (1 + fm)."),
        "lev": ("-", "Cease level: 0 on, 1 momentary, 2 long, 3 frequency", "The highest level that is active."),
        "lvl": ("-", "lev of the previous time step", ""),
        "a1": ("0/1", "1 while the momentary voltage checks run", "Off while the load is ceased."),
        "a2": ("0/1", "1 while the long voltage checks run", "Off while the cease level is 2 or 3."),
        "a3": ("0/1", "1 while the frequency checks run", "Off while the cease level is 3."),
        "al": ("0/1", "1 while the long low-voltage table is checked", "a2 and VLLflag."),
        "ah": ("0/1", "1 while the long high-voltage table is checked", "a2 and VLHflag."),
        "t1": ("0/1", "1 when a momentary voltage check has timed out", ""),
        "t2l": ("0/1", "1 when a long low-voltage point has timed out", ""),
        "t2h": ("0/1", "1 when a long high-voltage point has timed out", ""),
        "t3": ("0/1", "1 when a frequency check has timed out", ""),
        "b1": ("0/1", "1 if no higher level blocks a momentary cease", ""),
        "b2l": ("0/1", "1 if nothing blocks a long low-voltage cease", ""),
        "b2h": ("0/1", "1 if nothing blocks a long high-voltage cease", "Low voltage has priority over high voltage."),
        "b3": ("0/1", "1 if no frequency cease is waiting or timed out", ""),
        "p1": ("0/1", "1 while a momentary cease waits out Tdelay", "A long or frequency cease takes its place."),
        "p2l": ("0/1", "1 while a long low-voltage cease waits out Tdelay", "A frequency cease takes its place."),
        "p2h": ("0/1", "1 while a long high-voltage cease waits out Tdelay", "A frequency cease takes its place."),
        "p3": ("0/1", "1 while a frequency cease waits out Tdelay", ""),
        "d1": ("0/1", "1 when Tdelay of a momentary cease is over", ""),
        "d2l": ("0/1", "1 when Tdelay of a long low-voltage cease is over", ""),
        "d2h": ("0/1", "1 when Tdelay of a long high-voltage cease is over", ""),
        "d3": ("0/1", "1 when Tdelay of a frequency cease is over", ""),
        "q1": ("0/1", "1 from a momentary cease until the load reconnects", ""),
        "q2l": ("0/1", "1 from a long low-voltage cease until the load reconnects", ""),
        "q2h": ("0/1", "1 from a long high-voltage cease until the load reconnects", ""),
        "q3": ("0/1", "1 from a frequency cease on", "The load does not come back from it."),
        "vlr": ("pu", "Reconnect window in use, lower voltage", "The higher of VLrecon and VLcease."),
        "vhr": ("pu", "Reconnect window in use, upper voltage", "The lower of VHrecon and VHcease."),
        "win": ("0/1", "1 while the voltage is inside the reconnect window", "vlr < xv < vhr."),
        "r1": ("0/1", "1 when the reconnect delay of a momentary cease is over", ""),
        "r2l": ("0/1", "1 when the reconnect delay of a long low-voltage cease is over", ""),
        "r2h": ("0/1", "1 when the reconnect delay of a long high-voltage cease is over", ""),
        "k1": ("0/1", "1 if the latest reconnect followed a momentary cease", "Chooses the ramp Tramp."),
        "k2l": ("0/1", "1 if the latest reconnect followed a long low-voltage cease", "Chooses the ramp TLrampL."),
        "iqr": ("pu", "Reactive current that Imax leaves beside the active current", ""),
    },
}


def variable(model_id: str, name: str) -> tuple[str, ...]:
    """(unit, name, more) of a variable, for the app's system frequency."""
    return tuple(text.replace("60 Hz", f"{nominal_hz():g} Hz") for text in VARIABLES[model_id][name])


def _title(model_id: str, model: DslModel, name: str) -> str:
    return ("Not used - " if name in model.unused else "") + variable(model_id, name)[1]


def vardef_lines(model_id: str, model: DslModel) -> list[str]:
    """The DSL lines that give every variable of the model its unit and name."""
    lines = []
    for name in (*model.params, *model.unused, *DSL_INPUTS, *DSL_OUTPUTS, *model.states, *model.internals):
        lines += [f"vardef({name}) = '{VARIABLES[model_id][name][0]}';", f"&'{_title(model_id, model, name)}'"]  # a line has room for 80 characters
    return lines


def description_page(model_id: str, model: DslModel) -> list[str]:
    """The model's Description page: every variable with its unit, name and explanation."""
    lines = [f"{model.name} load model, generated by PERC Studio: PERC Studio's own version, not the PSS/E model.", ""]
    if model.prepare is not dict:
        lines += textwrap.wrap(
            "Values that PSS/E silently changes (such as negative times) were already changed when this file was "
            "written. A value you type in PowerFactory is used as you type it. Notes on what PSS/E does describe "
            "PSS/E, not PowerFactory.", 100) + [""]
    for heading, names in (("PARAMETERS", model.params), ("INPUTS", DSL_INPUTS), ("OUTPUTS", DSL_OUTPUTS),
                           ("STATE VARIABLES", model.states), ("INTERNAL VARIABLES", model.internals),
                           ("PARAMETERS WITHOUT EFFECT (PSS/E stores them, the model does not use them)", model.unused)):
        if names:
            lines.append(heading)
        for name in names:
            unit, _name, more = variable(model_id, name)
            lines.append(f"{name} [{unit}]: {_title(model_id, model, name)}")
            lines += textwrap.wrap(more, 100, initial_indent="    ", subsequent_indent="    ")
        lines.append("")
    return lines
