"""The PERC models as PowerFactory DSL text, for the .pfd export (`pfd.py`).

Each restates the rules its simulator in load_models/ implements: the same timers, windows, ramps, limits and lags.
What the simulators leave out follows the documents: the reactive path, and the standard models' washouts and
lead-lags. DSL parameters keep their PSS/E names and values; `prepare` only applies what PSS/E silently changes.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from load_models.common import DT, flag_on
from load_models.perc1_standard.cons import CON_NAMES as PERC1_STANDARD_CONS
from load_models.perc1_standard.cons import validate_cons as validate_perc1_standard
from load_models.perc2_dll.cons import effective_lfm
from load_models.perc2_dll.cons import validate_cons as validate_perc2_dll
from load_models.perc2_standard.cons import CON_NAMES as PERC2_STANDARD_CONS
from load_models.perc2_standard.cons import effective_ldfact
from load_models.perc2_standard.cons import validate_cons as validate_perc2_standard

DSL_INPUTS = ("u", "fe")
DSL_OUTPUTS = ("Pext", "Qext")


@dataclass(frozen=True)
class DslModel:
    name: str  # also the start of each block's name in PowerFactory
    params: tuple[str, ...]
    states: tuple[str, ...]
    internals: tuple[str, ...]
    equations: str
    prepare: Callable[[dict], dict] = dict
    validate: Callable[[dict], list] = lambda cons: []


# --- the two DLL models -------------------------------------------------------------------------------------------

# The CONs the DSL model uses. The rest of the 173 are bypassed or unused, as in the app's own chart.
_DLL_PARAMS = (
    "LFM", "IPMINA", "IPMAXA", "IQMINA", "IQMAXA", "NPA", "NQA", "DROOPA", "DBA", "TVM", "TFRQ", "TRA",
    "CMTDELAY", "CMTDELAYC", "FCEASE", "FRECON",
    "VDPA", "DMA", "VDPA1", "DMA1", "VDPA2", "DMA2", "VDPA3", "DMA3",
    "VDUA", "TDUA", "VDUA1", "TDUA1", "VDUA2", "TDUA2", "VDUA3", "TDUA3",
    "VRPA", "TDRA", "RAMPA", "VRUPA", "TRUPA", "RAMPUA",
    "FUFTP1", "TUFTP1", "FUFRN1", "TUFRN1", "RUFRN1", "FOFTP1", "TOFTP1", "FOFRN1", "TOFRN1", "ROFRN1",
)
_DLL_STATES = ("xv", "xf", "xip", "xiq", "xr")
_DLL_INTERNALS = (
    "P0", "Q0", "pref", "qref", "vf", "df", "droop", "off", "soff", "arm", "tuv", "tov", "tuf", "tof", "suv", "sov",
    "suf", "sof", "vin", "fin", "ruv", "rov", "ruf", "rof", "rec", "srec", "recl", "luv", "lov", "luf", "lof", "ever",
    "tramp", "stramp", "rampu", "rampo", "fracon", "ipt", "iqt",
)
# PowerFactory reads at most 80 characters a line; "&" in column 1 continues the line above.
_DLL_STAGES = """\
! Frequency CONs are in Hz on a 60 Hz base: fe = 1 pu is always 60 Hz here, so
! in a 50 Hz network 58 Hz acts at 48.33 Hz.
inc(P0) = Pext
inc(Q0) = Qext
inc(xv) = u
inc(xf) = fe*60
inc(pref) = min(1, IPMAXA*u/LFM)/pow(u,NPA)
inc(qref) = Q0/P0/pow(u,NQA)
inc(xip) = min(max(LFM/u, IPMINA), IPMAXA)
inc(xiq) = min(max(Q0/P0*LFM/u, IQMINA), IQMAXA)
inc(xr) = 0
inc(off) = 0
inc(soff) = 0
inc(rec) = 0
! Measurement
xv. = (u-xv)/max(TVM,0.001)
xf. = (fe*60-xf)/max(TFRQ,0.001)
vf = max(xv,0.001)
! Trip: every stage has its own timer, running only while no stage has tripped
arm = lastvalue(soff)<0.5 .and. FCEASE>0
tuv = picdro_const(arm .and. xv<VDPA, DMA+CMTDELAY, 0)
& .or. picdro_const(arm .and. xv<VDPA1, DMA1+CMTDELAY, 0)
& .or. picdro_const(arm .and. xv<VDPA2, DMA2+CMTDELAY, 0)
& .or. picdro_const(arm .and. xv<VDPA3, DMA3+CMTDELAY, 0)
tov = picdro_const(arm .and. xv>VDUA, TDUA+CMTDELAY, 0)
& .or. picdro_const(arm .and. xv>VDUA1, TDUA1+CMTDELAY, 0)
& .or. picdro_const(arm .and. xv>VDUA2, TDUA2+CMTDELAY, 0)
& .or. picdro_const(arm .and. xv>VDUA3, TDUA3+CMTDELAY, 0)
tuf = picdro_const(arm .and. xf<FUFTP1, TUFTP1+CMTDELAY, 0)
tof = picdro_const(arm .and. xf>FOFTP1, TOFTP1+CMTDELAY, 0)
! Off since a trip of this kind
recl = lastvalue(rec)
suv = flipflop(tuv, recl)
sov = flipflop(tov, recl)
suf = flipflop(tuf, recl)
sof = flipflop(tof, recl)
soff = suv .or. sov .or. suf .or. sof
! Reconnect: the timer runs only inside the window of the kind that tripped
vin = xv>VRPA .and. xv<VRUPA
fin = xf>FUFRN1 .and. xf<FOFRN1
ruv = picdro_const(suv .and. vin, TDRA+CMTDELAYC, 0)
rov = picdro_const(sov .and. vin, TRUPA+CMTDELAYC, 0)
ruf = picdro_const(suf .and. fin, TUFRN1+CMTDELAYC, 0)
rof = picdro_const(sof .and. fin, TOFRN1+CMTDELAYC, 0)
srec = soff .and. ruv>=suv .and. rov>=sov .and. ruf>=suf .and. rof>=sof
! The ramp time belongs to the last kind of trip
luv = flipflop(tuv, tuv<0.5 .and. tov+tuf+tof>0.5)
lov = flipflop(tov, tov<0.5 .and. tuv+tuf+tof>0.5)
luf = flipflop(tuf, tuf<0.5 .and. tuv+tov+tof>0.5)
lof = flipflop(tof, tof<0.5 .and. tuv+tov+tuf>0.5)
stramp = select(luv, rampu, select(lov, rampo, select(luf, RUFRN1, ROFRN1)))
"""
_PERC1_DLL_LOGIC = """\
off = soff
rec = srec
rampu = RAMPA
rampo = RAMPUA
tramp = stramp
"""
_PERC2_DLL_LOGIC = """\
! Momentary cessation acts at once and has its own window, delay and ramps. The
! stage timers keep running, and a stage that trips takes the cessation over.
mcarm = MCFLAG>0.5 .and. FCEASE>0 .and. lastvalue(off)<0.5
smu = flipflop(mcarm .and. xv<VLBLK, recl)
smo = flipflop(mcarm .and. xv>VUBLK, recl)
off = soff .or. smu .or. smo
mcin = soff<0.5 .and. xv>VLRCMC .and. xv<VURCMC
rmu = picdro_const(smu .and. mcin, TBLK+TDELY, 0)
rmo = picdro_const(smo .and. mcin, TBLK+TDELY, 0)
rec = select(soff, srec, rmu .or. rmo)
lmu = flipflop(rmu .and. soff<0.5, srec .or. rmo)
lmo = flipflop(rmo .and. soff<0.5, srec .or. rmu)
rampu = RAMPA*LFM
rampo = RAMPUA*LFM
tramp = select(lmu, RAMPAMC, select(lmo, RAMPUAMC, stramp))
"""
_DLL_POWER = """\
ever = flipflop(off, 0)
xr. = select(ever .and. off<0.5 .and. xr<1, 1/max(tramp,0.001), 0)
reset(xr, off, 0)
fracon = select(off, 1-FCEASE,
& select(ever, 1-FCEASE+FCEASE*FRECON*min(xr,1), 1))
! Current orders and power
df = xf-60
droop = DROOPA/60*select(df>DBA, df-DBA, select(df<-DBA, df+DBA, 0))
ipt = fracon*lim(pref*pow(vf,NPA)*(1+droop)*LFM/vf, IPMINA, IPMAXA)
iqt = fracon*lim(qref*pow(vf,NQA)*LFM/vf, IQMINA, IQMAXA)
xip. = (ipt-xip)/max(TRA,0.001)
xiq. = (iqt-xiq)/max(TRA,0.001)
Pext = P0*u*xip/LFM
Qext = P0*u*xiq/LFM
"""


def _prepare_perc2_dll(cons):
    delays = {n: max(float(cons[n]), 0.0) for n in ("TDRA", "TRUPA", "TUFRN1", "TOFRN1", "CMTDELAY", "CMTDELAYC",
                                                    "TBLK", "TDELY")}
    return {**cons, **delays, "LFM": effective_lfm(cons), "MCFLAG": flag_on(cons, "MCFLAG")}


# --- the two standard models --------------------------------------------------------------------------------------

_STANDARD_STATES = ("xv", "xf", "xwp", "xlp", "xwq", "xlq", "xip", "xiq", "xr")
_STANDARD_INTERNALS = (
    "P0", "Q0", "V0", "Qx", "vf", "off", "rec", "recl", "ever", "hold", "rampt", "fracon", "dfe", "droop", "ap", "aq",
    "yp", "yq", "ipo", "iqo", "iplo", "iphi", "iqlo", "iqhi",
)
_STANDARD_START = """\
! Frequency settings are on a 60 Hz base: fe = 1 pu is always 60 Hz here, so in
! a 50 Hz network 58 Hz acts at 48.33 Hz.
inc(P0) = Pext
inc(Q0) = Qext
inc(V0) = u
inc(xv) = u
inc(xf) = 0
inc(xwp) = u
inc(xwq) = u
inc(xlp) = Ldfact
inc(xlq) = QPratio*Ldfact
inc(xr) = 0
inc(off) = 0
inc(rec) = 0
! The part of the load's Mvar that QPratio does not cover is a fixed shunt
inc(Qx) = Q0-P0*u*xiq/Ldfact
xv. = (u-xv)/max(Tv,0.001)
vf = max(xv,0.001)
recl = lastvalue(rec)
"""
_PERC1_STANDARD_LOGIC = """\
inc(xip) = min(max(Ldfact/u, Ipmin), Ipmax)
inc(xiq) = min(max(QPratio*Ldfact/u, Iqmin), Iqmax)
xf. = (fe-1-xf)/max(Tf,0.001)
! Cease: below Vcease for Tcease, then Tdelay runs out whatever the voltage does
offl = lastvalue(off)
tc = picdro_const(offl<0.5 .and. fcease>0 .and. xv<Vcease, Tcease, 0)
hold = flipflop(tc .and. offl<0.5, offl)
off = flipflop(picdro_const(hold, Tdelay, 0), recl)
! Reconnect: Trecon starts above Vrecon and restarts after a dip below Vcease
win = flipflop(off .and. xv>max(Vrecon,Vcease), xv<Vcease .or. off<0.5)
rec = picdro_const(off .and. win, Trecon, 0)
rampt = Tramp
iplo = Ipmin
iphi = Ipmax
iqlo = Iqmin
iqhi = Iqmax
"""
_PERC2_STANDARD_LOGIC = """\
inc(lev) = 0
inc(p1) = 0
inc(p2l) = 0
inc(p2h) = 0
inc(p3) = 0
inc(d1) = 0
inc(d2l) = 0
inc(d2h) = 0
inc(d3) = 0
inc(q2h) = 0
inc(xip) = min(max(Ldfact/u, max(Ipmin,-Imax)), min(Ipmax,Imax))
inc(xiq) = min(max(QPratio*Ldfact/u,
& max(Iqmin,-sqrt(max(Imax*Imax-xip*xip,0)))),
& min(Iqmax,sqrt(max(Imax*Imax-xip*xip,0))))
! The frequency measurement holds at nominal while the voltage is below 0.7 pu
xf. = (select(u<0.7, 0, fe-1)-xf)/max(Tf,0.001)
fhz = 60*(1+xf)
! Cease level: 1 momentary, 2 long, 3 frequency. While ceased only the checks of
! a higher level run, and every check restarts with the reconnect ramp.
lvl = lastvalue(lev)
a1 = recl<0.5 .and. lvl<0.5 .and. fcease>0
a2 = recl<0.5 .and. lvl<1.5 .and. fcease>0
a3 = recl<0.5 .and. lvl<2.5 .and. fcease>0
al = a2 .and. VLLflag>0.5
ah = a2 .and. VLHflag>0.5
t1 = picdro_const(a1 .and. VLMflag>0.5 .and. xv<VLcease, Tcease, 0)
& .or. picdro_const(a1 .and. VHMflag>0.5 .and. xv>VHcease, Tcease, 0)
! PSS/E 36.7.1 times point 3 of both long tables with the time of point 1
t2l = picdro_const(al .and. xv<VLC1, TVLC1, 0)
& .or. picdro_const(al .and. xv<VLC2, TVLC2, 0)
& .or. picdro_const(al .and. xv<VLC3, TVLC1, 0)
& .or. picdro_const(al .and. xv<VLC4, TVLC4, 0)
t2h = picdro_const(ah .and. xv>VHC1, TVHC1, 0)
& .or. picdro_const(ah .and. xv>VHC2, TVHC2, 0)
& .or. picdro_const(ah .and. xv>VHC3, TVHC1, 0)
& .or. picdro_const(ah .and. xv>VHC4, TVHC4, 0)
t3 = picdro_const(a3 .and. FLflag>0.5 .and. fhz<FLC1, TFLC1, 0)
& .or. picdro_const(a3 .and. FHflag>0.5 .and. fhz>FHC1, TFHC1, 0)
! A completed check waits out Tdelay; a higher level takes its place
b3 = t3<0.5 .and. lastvalue(p3)<0.5
b2l = b3 .and. lastvalue(p2h)<0.5
b2h = b3 .and. t2l<0.5 .and. lastvalue(p2l)<0.5
b1 = b2l .and. b2h .and. t2h<0.5
p3 = flipflop(t3, lastvalue(d3))
p2l = flipflop(t2l .and. b2l, t3 .or. lastvalue(d2l))
p2h = flipflop(t2h .and. b2h, t3 .or. lastvalue(d2h))
p1 = flipflop(t1 .and. b1, t2l .or. t2h .or. t3 .or. lastvalue(d1))
d3 = picdro_const(p3, Tdelay, 0)
d2l = picdro_const(p2l, Tdelay, 0)
d2h = picdro_const(p2h, Tdelay, 0)
d1 = picdro_const(p1, Tdelay, 0)
q3 = flipflop(d3, 0)
q2l = flipflop(d2l .and. lastvalue(q2h)<0.5, recl)
q2h = flipflop(d2h .and. q2l<0.5, recl)
q1 = flipflop(d1, recl)
lev = select(q3, 3, select(q2l .or. q2h, 2, select(q1, 1, 0)))
off = lev>0.5
hold = 0
! Reconnect: each level has its own delay and ramp; frequency never reconnects
vlr = max(VLrecon,VLcease)
vhr = min(VHrecon,VHcease)
win = xv>vlr .and. xv<vhr
r1 = picdro_const(win .and. q1 .and. lev<1.5, Trecon, 0)
r2l = picdro_const(win .and. q2l .and. lev<2.5, TLreconL, 0)
r2h = picdro_const(win .and. q2h .and. lev<2.5, TLreconH, 0)
rec = r1 .or. r2l .or. r2h
k1 = flipflop(r1, r2l .or. r2h)
k2l = flipflop(r2l, r1 .or. r2h)
rampt = Ldfact*select(k1, Tramp, select(k2l, TLrampL, TLrampH))
! Active current has priority within Imax
iplo = max(Ipmin,-Imax)
iphi = min(Ipmax,Imax)
iqr = sqrt(max(Imax*Imax-ipo*ipo,0))
iqlo = max(Iqmin,-iqr)
iqhi = min(Iqmax,iqr)
"""
_STANDARD_POWER = """\
! Fraction on
ever = flipflop(off, 0)
xr. = select(ever .and. off<0.5 .and. hold<0.5 .and. xr<1,
& 1/max(rampt,0.001), 0)
reset(xr, off, 0)
fracon = select(off, 1-fcease,
& select(ever, 1-fcease+fcease*frecon*min(xr,1), 1))
! Orders: droop and washout, lead-lag, voltage exponent, limits, converter lag
dfe = select(xf<dbfl, xf-dbfl, select(xf>dbfh, xf-dbfh, 0))
droop = Kdroop*dfe
ap = Ldfact+droop+select(Tvp>0, Kvp*(u-xwp)/max(Tvp,0.001), 0)
aq = QPratio*Ldfact+select(Tvq>0, Kvq*(u-xwq)/max(Tvq,0.001), 0)
xwp. = (u-xwp)/max(Tvp,0.001)
xwq. = (u-xwq)/max(Tvq,0.001)
xlp. = (ap-xlp)/max(Tbp,0.001)
xlq. = (aq-xlq)/max(Tbq,0.001)
yp = select(Tbp>0, xlp+Tap/max(Tbp,0.001)*(ap-xlp), ap)
yq = select(Tbq>0, xlq+Taq/max(Tbq,0.001)*(aq-xlq), aq)
ipo = lim(yp*pow(vf/V0,nP)/vf, iplo, iphi)
iqo = lim(yq*pow(vf/V0,nQ)/vf, iqlo, iqhi)
xip. = (fracon*ipo-xip)/Tt
xiq. = (fracon*iqo-xiq)/Tt
Pext = P0*u*xip/Ldfact
Qext = P0*u*xiq/Ldfact+Qx*sqr(u/V0)
"""


def _prepare_standard(cons):
    """The values PSS/E changes without being asked: negative times, frecon and Imax, fcease outside 0-1, short Tt."""
    times = {n: max(float(v), 0.0) for n, v in cons.items() if n.startswith("T")}
    return {**cons, **times, "Tt": max(float(cons["Tt"]), 2 * DT), "Ldfact": effective_ldfact(cons),
            "fcease": min(max(float(cons["fcease"]), 0.0), 1.0), "frecon": max(float(cons["frecon"]), 0.0)}


def _prepare_perc2_standard(cons):
    flags = {n: flag_on(cons, n) for n in cons if n.endswith("flag")}
    return {**_prepare_standard(cons), **flags, "Imax": abs(float(cons["Imax"]))}


DSL_MODELS = {
    "perc1_dll": DslModel(
        "PERC1", _DLL_PARAMS, _DLL_STATES, _DLL_INTERNALS,
        "! PERC1 (DLL variant) load, generated by PERC Studio.\n" + _DLL_STAGES + _PERC1_DLL_LOGIC + _DLL_POWER),
    "perc2_dll": DslModel(
        "PERC2 DLL",
        (*_DLL_PARAMS, "MCFLAG", "VLBLK", "VUBLK", "TBLK", "TDELY", "VLRCMC", "VURCMC", "RAMPAMC", "RAMPUAMC"),
        _DLL_STATES, (*_DLL_INTERNALS, "mcarm", "smu", "smo", "mcin", "rmu", "rmo", "lmu", "lmo"),
        "! PERC2 DLL v2.3 load, generated by PERC Studio.\n" + _DLL_STAGES + _PERC2_DLL_LOGIC + _DLL_POWER,
        _prepare_perc2_dll, validate_perc2_dll),
    "perc1_standard": DslModel(
        "PERC1 standard", PERC1_STANDARD_CONS, _STANDARD_STATES, (*_STANDARD_INTERNALS, "offl", "tc", "win"),
        "! PERC1 standard (PSS/E PERCxx1U) load, generated by PERC Studio.\n"
        + _STANDARD_START + _PERC1_STANDARD_LOGIC + _STANDARD_POWER,
        _prepare_standard, validate_perc1_standard),
    "perc2_standard": DslModel(
        "PERC2 standard", tuple(n for n in PERC2_STANDARD_CONS if n not in ("TVLC3", "TVHC3")), _STANDARD_STATES,
        (*_STANDARD_INTERNALS, "fhz", "lvl", "lev", "a1", "a2", "a3", "al", "ah", "t1", "t2l", "t2h", "t3", "b1", "b2l",
         "b2h", "b3", "p1", "p2l", "p2h", "p3", "d1", "d2l", "d2h", "d3", "q1", "q2l", "q2h", "q3", "vlr", "vhr", "win",
         "r1", "r2l", "r2h", "k1", "k2l", "iqr"),
        "! PERC2 standard (PSS/E PERCxx2U) load, generated by PERC Studio.\n"
        + _STANDARD_START + _PERC2_STANDARD_LOGIC + _STANDARD_POWER,
        _prepare_perc2_standard, validate_perc2_standard),
}
