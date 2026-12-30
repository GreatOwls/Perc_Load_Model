"""The PERC models as PowerFactory DSL text, for the .pfd export (`pfd.py`).

Each restates the rules its simulator in load_models/ implements: the same timers, windows, ramps, limits and lags.
What the simulators leave out follows the documents: the reactive path, the washouts and the lead-lags. DSL parameters
keep their PSS/E names and values; `prepare` only applies what PSS/E silently changes. Every PSS/E value is exported:
the ones the model ignores are `unused`.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace

from load_models.base import nominal_hz
from load_models.common import DT, flag_on
from load_models.perc1_dll.cons import PERC1_CON_ORDER
from load_models.perc1_standard.cons import CON_NAMES as PERC1_STANDARD_CONS
from load_models.perc1_standard.cons import validate_cons as validate_perc1_standard
from load_models.perc2_dll.cons import CON_NAMES as PERC2_DLL_CONS
from load_models.perc2_dll.cons import effective_lfm
from load_models.perc2_dll.cons import validate_cons as validate_perc2_dll
from load_models.perc2_standard.cons import CON_NAMES as PERC2_STANDARD_CONS
from load_models.perc2_standard.cons import effective_ldfact
from load_models.perc2_standard.cons import validate_cons as validate_perc2_standard

DSL_INPUTS = ("u", "fe", "p", "q")  # the load's own p and q only set the size of the load at the start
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
    unused: tuple[str, ...] = ()  # PSS/E values without any effect: exported, but not in the equations


# In the order of PSS/E's block diagrams, which number them.
_STATES = ("xlp", "xlq", "xwp", "xwq", "xf", "xv", "xip", "xiq", "xr")

# --- the two DLL models -------------------------------------------------------------------------------------------

# The CONs the DSL model uses.
_DLL_PARAMS = (
    "LFM", "IPMINA", "IPMAXA", "IQMINA", "IQMAXA", "NPA", "NQA", "DROOPA", "DBA", "TVM", "TFRQ", "TRA",
    "KWASHA", "TWASHA", "KWASHQ", "TWASHQ", "TA", "TB",
    "CMTDELAY", "CMTDELAYC", "FCEASE", "FRECON",
    "VDPA", "DMA", "VDPA1", "DMA1", "VDPA2", "DMA2", "VDPA3", "DMA3",
    "VDUA", "TDUA", "VDUA1", "TDUA1", "VDUA2", "TDUA2", "VDUA3", "TDUA3",
    "VRPA", "TDRA", "RAMPA", "VRUPA", "TRUPA", "RAMPUA",
    "FUFTP1", "TUFTP1", "FUFRN1", "TUFRN1", "RUFRN1", "FOFTP1", "TOFTP1", "FOFRN1", "TOFRN1", "ROFRN1",
)
_DLL_INTERNALS = (
    "P0", "Q0", "pref", "qref", "vm", "vf", "fm", "df", "dfe", "droop", "dp", "pini", "qini", "off", "soff", "arm", "tuv", "tov", "tuf", "tof", "suv", "sov",
    "suf", "sof", "vin", "fin", "ruv", "rov", "ruf", "rof", "rec", "srec", "recl", "luv", "lov", "luf", "ever",
    "tramp", "stramp", "rampu", "rampo", "fracon", "wp", "wq", "ap", "aq", "yp", "pv", "qv", "ipo", "iqo", "ipl", "iql",
    "ipt", "iqt", "ip", "iq", "ipmw", "iqmv",
)
# "# name | column row | symbol | colour" starts a block of the model's diagram, "# name" goes on with it.
# `pfd_diagram.py` finds their places and connects what one block works out to where another uses it, `pfd_symbols.py`
# draws the symbols: "a / b" is a fraction. The inputs of a sum or product enter it at its left, top and bottom in the
# order of the equation ("below": left, bottom). A state needs a name of its own to be passed on (vm = xv).
# PowerFactory reads at most 80 characters a line; "&" in column 1 continues the line above.
_DLL_STAGES = """\
! Frequency CONs are in Hz on a 60 Hz base: fe = 1 pu always counts as 60 Hz,
! whatever the network's nominal frequency is.
inc(xv) = u
inc(xf) = fe*60
inc(pref) = min(1, IPMAXA*u/LFM)/pow(u,NPA)
inc(qref) = Q0/P0/pow(u,NQA)
inc(xip) = min(max(LFM/u, IPMINA), IPMAXA)
inc(xiq) = min(max(Q0/P0*LFM/u, IQMINA), IQMAXA)
inc(xwp) = u
inc(xwq) = u
inc(xlp) = pref*LFM
inc(xr) = 0
inc(off) = 0
inc(soff) = 0
inc(rec) = 0
# Voltage filter | 1 1 | 1 / 1+sTVM
xv. = (u-xv)/max(TVM,0.001)
vm = xv
vf = max(xv,0.001)
# Frequency filter | 1 3 | 60 / 1+sTFRQ
xf. = (fe*60-xf)/max(TFRQ,0.001)
fm = xf
# Low voltage trip | 2 1
! Every stage has its own timer, running only while no stage has tripped
tuv = picdro_const(arm .and. vm<VDPA, DMA+CMTDELAY, 0)
& .or. picdro_const(arm .and. vm<VDPA1, DMA1+CMTDELAY, 0)
& .or. picdro_const(arm .and. vm<VDPA2, DMA2+CMTDELAY, 0)
& .or. picdro_const(arm .and. vm<VDPA3, DMA3+CMTDELAY, 0)
# High voltage trip | 2 2
tov = picdro_const(arm .and. vm>VDUA, TDUA+CMTDELAY, 0)
& .or. picdro_const(arm .and. vm>VDUA1, TDUA1+CMTDELAY, 0)
& .or. picdro_const(arm .and. vm>VDUA2, TDUA2+CMTDELAY, 0)
& .or. picdro_const(arm .and. vm>VDUA3, TDUA3+CMTDELAY, 0)
# Low frequency trip | 2 3
tuf = picdro_const(arm .and. fm<FUFTP1, TUFTP1+CMTDELAY, 0)
# High frequency trip | 2 4
tof = picdro_const(arm .and. fm>FOFTP1, TOFTP1+CMTDELAY, 0)
# Trip memory | 3 2
! Off since a trip of this kind
arm = lastvalue(soff)<0.5 .and. FCEASE>0
recl = lastvalue(rec)
suv = flipflop(tuv, recl)
sov = flipflop(tov, recl)
suf = flipflop(tuf, recl)
sof = flipflop(tof, recl)
soff = suv .or. sov .or. suf .or. sof
# Reconnect timers | 4 2
! The timer runs only inside the window of the kind that tripped
vin = vm>VRPA .and. vm<VRUPA
fin = fm>FUFRN1 .and. fm<FOFRN1
ruv = picdro_const(suv .and. vin, TDRA+CMTDELAYC, 0)
rov = picdro_const(sov .and. vin, TRUPA+CMTDELAYC, 0)
ruf = picdro_const(suf .and. fin, TUFRN1+CMTDELAYC, 0)
rof = picdro_const(sof .and. fin, TOFRN1+CMTDELAYC, 0)
srec = soff .and. ruv>=suv .and. rov>=sov .and. ruf>=suf .and. rof>=sof
# Ramp time | 5 3
! It belongs to the last kind of trip
luv = flipflop(tuv, tuv<0.5 .and. tov+tuf+tof>0.5)
lov = flipflop(tov, tov<0.5 .and. tuv+tuf+tof>0.5)
luf = flipflop(tuf, tuf<0.5 .and. tuv+tov+tof>0.5)
stramp = select(luv, rampu, select(lov, rampo, select(luf, RUFRN1, ROFRN1)))
"""
_PERC1_DLL_LOGIC = """\
rampu = RAMPA
rampo = RAMPUA
tramp = stramp
# Trip memory
off = soff
# Reconnect timers
rec = srec
# Q voltage exponent | 7 9 | Vfilt^NQA
qv = aq*pow(vf,NQA)
"""
_PERC2_DLL_LOGIC = """\
rampu = RAMPA*LFM
rampo = RAMPUA*LFM
tramp = select(lmu, RAMPAMC, select(lmo, RAMPUAMC, stramp))
# Momentary cessation | 5 1
! It acts at once and has its own window, delay and ramps. The stage timers
! keep running, and a stage that trips takes the cessation over.
mcarm = MCFLAG>0.5 .and. FCEASE>0 .and. lastvalue(off)<0.5
smu = flipflop(mcarm .and. vm<VLBLK, recl)
smo = flipflop(mcarm .and. vm>VUBLK, recl)
off = soff .or. smu .or. smo
mcin = soff<0.5 .and. vm>VLRCMC .and. vm<VURCMC
rmu = picdro_const(smu .and. mcin, TBLK+TDELY, 0)
rmo = picdro_const(smo .and. mcin, TBLK+TDELY, 0)
rec = select(soff, srec, rmu .or. rmo)
lmu = flipflop(rmu .and. soff<0.5, srec .or. rmo)
lmo = flipflop(rmo .and. soff<0.5, srec .or. rmu)
# Q lead-lag | 6 9 | 1+sTAQ / 1+sTBQ
! Off when TBQ is 0
inc(xlq) = qref*LFM
xlq. = select(TBQ>0, (aq-xlq)/max(TBQ,0.001), 0)
yq = select(TBQ>0, xlq+TAQ/max(TBQ,0.001)*(aq-xlq), aq)
# Q voltage exponent | 7 9 | Vfilt^NQA
qv = yq*pow(vf,NQA)
"""
_DLL_POWER = """\
# Fraction on | 6 2 | | grey
ever = flipflop(off, 0)
xr. = select(ever .and. off<0.5 .and. xr<1, 1/max(tramp,0.001), 0)
reset(xr, off, 0)
fracon = select(off, 1-FCEASE,
& select(ever, 1-FCEASE+FCEASE*FRECON*min(xr,1), 1))
# Droop deadband | 2 5 | deadband -DBA, DBA
df = fm-60
dfe = select(df>DBA, df-DBA, select(df<-DBA, df+DBA, 0))
# Droop | 3 5 | DROOPA / 60
droop = DROOPA/60*dfe
# Droop in MW | 4 5 | × below
dp = droop*pini
# Initial MW | 3 6 | MWinit / MBase | green
inc(P0) = p
pini = pref*LFM
# P washout | 4 7 | sKWASHA / 1+sTWASHA
wp = select(TWASHA>0, KWASHA*(u-xwp)/max(TWASHA,0.001), 0)
xwp. = select(TWASHA>0, (u-xwp)/max(TWASHA,0.001), 0)
# Q washout | 4 8 | sKWASHQ / 1+sTWASHQ
wq = select(TWASHQ>0, KWASHQ*(u-xwq)/max(TWASHQ,0.001), 0)
xwq. = select(TWASHQ>0, (u-xwq)/max(TWASHQ,0.001), 0)
# Initial Mvar | 4 9 | Mvarinit / MBase | green
inc(Q0) = q
qini = qref*LFM
# P order | 5 6 | Σ
ap = pini+dp+wp
# Q order | 5 9 | Σ
aq = qini+wq
# P lead-lag | 6 6 | 1+sTA / 1+sTB
xlp. = select(TB>0, (ap-xlp)/max(TB,0.001), 0)
yp = select(TB>0, xlp+TA/max(TB,0.001)*(ap-xlp), ap)
# P voltage exponent | 7 6 | Vfilt^NPA
pv = yp*pow(vf,NPA)
# P current | 8 6 | 1 / Vfilt
ipo = pv/vf
# Q current | 8 9 | 1 / Vfilt
iqo = qv/vf
# P current limits | 9 6 | limiter IPMINA, IPMAXA
ipl = lim(ipo, IPMINA, IPMAXA)
# Q current limits | 9 9 | limiter IQMINA, IQMAXA
iql = lim(iqo, IQMINA, IQMAXA)
# P x fraction on | 10 6 | ×
ipt = ipl*fracon
# Q x fraction on | 10 9 | ×
iqt = iql*fracon
# P lag | 11 6 | 1 / 1+sTRA
xip. = (ipt-xip)/max(TRA,0.001)
ip = xip
# Q lag | 11 9 | 1 / 1+sTRA
xiq. = (iqt-xiq)/max(TRA,0.001)
iq = xiq
# P current in MW | 12 6 | MBase | green
ipmw = P0*ip/LFM
# Q current in Mvar | 12 9 | MBase | green
iqmv = P0*iq/LFM
# P in MW | 13 6 | π below
Pext = ipmw*u
# Q in Mvar | 13 9 | π
Qext = iqmv*u
"""


def _prepare_perc2_dll(cons):
    delays = {n: max(float(cons[n]), 0.0) for n in ("TDRA", "TRUPA", "TUFRN1", "TOFRN1", "CMTDELAY", "CMTDELAYC",
                                                    "TBLK", "TDELY")}
    return {**cons, **delays, "LFM": effective_lfm(cons), "MCFLAG": flag_on(cons, "MCFLAG")}


# --- the two standard models --------------------------------------------------------------------------------------

_STANDARD_INTERNALS = (
    "P0", "Q0", "V0", "Qx", "vm", "vf", "dw", "fm", "off", "rec", "recl", "ever", "hold", "rampt", "fracon", "dfe", "droop",
    "pini", "qini", "wp", "wq", "ap", "aq", "yp", "yq", "pv", "qv", "ipi", "iqi", "ipo", "iqo", "ipt", "iqt", "ip", "iq",
    "ipmw", "iqmv", "qpe", "qsh",
)
_STANDARD_START = """\
! Frequency settings are on a 60 Hz base: fe = 1 pu always counts as 60 Hz,
! whatever the network's nominal frequency is.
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
# Voltage filter | 1 1 | 1 / 1+sTv
xv. = (u-xv)/max(Tv,0.001)
vm = xv
vf = max(xv,0.001)
"""
_PERC1_STANDARD_LOGIC = """\
inc(xip) = min(max(Ldfact/u, Ipmin), Ipmax)
inc(xiq) = min(max(QPratio*Ldfact/u, Iqmin), Iqmax)
# Frequency deviation | 1 4 | Δω = fe − 1 | blue
dw = fe-1
# Cease | 2 1
! Below Vcease for Tcease, then Tdelay runs out whatever the voltage does
recl = lastvalue(rec)
offl = lastvalue(off)
tc = picdro_const(offl<0.5 .and. fcease>0 .and. vm<Vcease, Tcease, 0)
hold = flipflop(tc .and. offl<0.5, offl)
off = flipflop(picdro_const(hold, Tdelay, 0), recl)
# Reconnect | 3 1
! Trecon starts above Vrecon and restarts after a dip below Vcease
win = flipflop(off .and. vm>max(Vrecon,Vcease), vm<Vcease .or. off<0.5)
rec = picdro_const(off .and. win, Trecon, 0)
# Fraction on | 4 1 | | grey
rampt = Tramp
# P current limits | 9 5 | limiter Ipmin, Ipmax
ipo = lim(ipi, Ipmin, Ipmax)
# Q current limits | 9 8 | limiter Iqmin, Iqmax
iqo = lim(iqi, Iqmin, Iqmax)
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
# Frequency deviation | 1 4 | switch
! It holds at nominal while the voltage is below 0.7 pu
dw = select(u<0.7, 0, fe-1)
# Active checks | 1 2
! Cease level: 1 momentary, 2 long, 3 frequency. While ceased only the checks of
! a higher level run, and every check restarts with the reconnect ramp.
recl = lastvalue(rec)
lvl = lastvalue(lev)
a1 = recl<0.5 .and. lvl<0.5 .and. fcease>0
a2 = recl<0.5 .and. lvl<1.5 .and. fcease>0
a3 = recl<0.5 .and. lvl<2.5 .and. fcease>0
al = a2 .and. VLLflag>0.5
ah = a2 .and. VLHflag>0.5
# Momentary voltage | 2 0
t1 = picdro_const(a1 .and. VLMflag>0.5 .and. vm<VLcease, Tcease, 0)
& .or. picdro_const(a1 .and. VHMflag>0.5 .and. vm>VHcease, Tcease, 0)
# Long low voltage | 2 1
! PSS/E 36.7.1 times point 3 of both long tables with the time of point 1
t2l = picdro_const(al .and. vm<VLC1, TVLC1, 0)
& .or. picdro_const(al .and. vm<VLC2, TVLC2, 0)
& .or. picdro_const(al .and. vm<VLC3, TVLC1, 0)
& .or. picdro_const(al .and. vm<VLC4, TVLC4, 0)
# Long high voltage | 2 2
t2h = picdro_const(ah .and. vm>VHC1, TVHC1, 0)
& .or. picdro_const(ah .and. vm>VHC2, TVHC2, 0)
& .or. picdro_const(ah .and. vm>VHC3, TVHC1, 0)
& .or. picdro_const(ah .and. vm>VHC4, TVHC4, 0)
# Frequency | 3 3
fhz = 60*(1+fm)
t3 = picdro_const(a3 .and. FLflag>0.5 .and. fhz<FLC1, TFLC1, 0)
& .or. picdro_const(a3 .and. FHflag>0.5 .and. fhz>FHC1, TFHC1, 0)
# Cease delay | 4 1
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
# Cease level | 5 1
q3 = flipflop(d3, 0)
q2l = flipflop(d2l .and. lastvalue(q2h)<0.5, recl)
q2h = flipflop(d2h .and. q2l<0.5, recl)
q1 = flipflop(d1, recl)
lev = select(q3, 3, select(q2l .or. q2h, 2, select(q1, 1, 0)))
off = lev>0.5
# Reconnect | 6 1
! Each level has its own delay and ramp; frequency never reconnects
vlr = max(VLrecon,VLcease)
vhr = min(VHrecon,VHcease)
win = vm>vlr .and. vm<vhr
r1 = picdro_const(win .and. q1 .and. lev<1.5, Trecon, 0)
r2l = picdro_const(win .and. q2l .and. lev<2.5, TLreconL, 0)
r2h = picdro_const(win .and. q2h .and. lev<2.5, TLreconH, 0)
rec = r1 .or. r2l .or. r2h
k1 = flipflop(r1, r2l .or. r2h)
k2l = flipflop(r2l, r1 .or. r2h)
rampt = Ldfact*select(k1, Tramp, select(k2l, TLrampL, TLrampH))
# Fraction on | 7 1 | | grey
hold = 0
# Current limit logic | 8 6 | | yellow
iplo = max(Ipmin,-Imax)
iphi = min(Ipmax,Imax)
! Active current has priority within Imax
iqr = sqrt(max(Imax*Imax-ipo*ipo,0))
iqlo = max(Iqmin,-iqr)
iqhi = min(Iqmax,iqr)
# P current limits | 9 5 | limiter iplo, iphi
ipo = lim(ipi, iplo, iphi)
# Q current limits | 9 8 | limiter iqlo, iqhi
iqo = lim(iqi, iqlo, iqhi)
"""
_STANDARD_POWER = """\
# Fraction on
ever = flipflop(off, 0)
xr. = select(ever .and. off<0.5 .and. hold<0.5 .and. xr<1,
& 1/max(rampt,0.001), 0)
reset(xr, off, 0)
fracon = select(off, 1-fcease,
& select(ever, 1-fcease+fcease*frecon*min(xr,1), 1))
# Frequency filter | 2 4 | 1 / 1+sTf
xf. = (dw-xf)/max(Tf,0.001)
fm = xf
# Droop deadband | 3 4 | deadband dbfl, dbfh
dfe = select(fm<dbfl, fm-dbfl, select(fm>dbfh, fm-dbfh, 0))
# Droop | 4 4 | Kdroop
droop = Kdroop*dfe
# Initial MW | 4 5 | MWinit / MBase | green
inc(P0) = p
pini = Ldfact
# P washout | 4 6 | sKvp / 1+sTvp
wp = select(Tvp>0, Kvp*(u-xwp)/max(Tvp,0.001), 0)
xwp. = (u-xwp)/max(Tvp,0.001)
# Q washout | 4 7 | sKvq / 1+sTvq
wq = select(Tvq>0, Kvq*(u-xwq)/max(Tvq,0.001), 0)
xwq. = (u-xwq)/max(Tvq,0.001)
# Initial Mvar | 4 8 | Mvarinit / MBase | green
inc(Q0) = q
qini = QPratio*Ldfact
# P order | 5 5 | Σ
ap = pini+droop+wp
# Q order | 5 8 | Σ
aq = qini+wq
# P lead-lag | 6 5 | 1+sTap / 1+sTbp
xlp. = (ap-xlp)/max(Tbp,0.001)
yp = select(Tbp>0, xlp+Tap/max(Tbp,0.001)*(ap-xlp), ap)
# Q lead-lag | 6 8 | 1+sTaq / 1+sTbq
xlq. = (aq-xlq)/max(Tbq,0.001)
yq = select(Tbq>0, xlq+Taq/max(Tbq,0.001)*(aq-xlq), aq)
# P voltage exponent | 7 5 | (Vfilt / Vinit)^nP
pv = yp*pow(vf/V0,nP)
# Q voltage exponent | 7 8 | (Vfilt / Vinit)^nQ
qv = yq*pow(vf/V0,nQ)
# P current | 8 5 | 1 / Vfilt
ipi = pv/vf
# Q current | 8 8 | 1 / Vfilt
iqi = qv/vf
# P x fraction on | 10 5 | ×
ipt = ipo*fracon
# Q x fraction on | 10 8 | ×
iqt = iqo*fracon
# P lag | 11 5 | 1 / 1+sTt
xip. = (ipt-xip)/Tt
ip = xip
# Q lag | 11 8 | 1 / 1+sTt
xiq. = (iqt-xiq)/Tt
iq = xiq
# P current in MW | 12 5 | MBase | green
ipmw = P0*ip/Ldfact
# Q current in Mvar | 12 8 | MBase | green
iqmv = P0*iq/Ldfact
# P in MW | 13 5 | π below
Pext = ipmw*u
# Q of the electronics | 13 8 | π
qpe = iqmv*u
# Fixed shunt | 13 9 | Qx·(Vterm/Vinit)² | green
qsh = Qx*sqr(u/V0)
# Q in Mvar | 14 8 | Σ below
Qext = qpe+qsh
"""


def _prepare_standard(cons):
    """The values PSS/E changes without being asked: negative times, frecon and Imax, fcease outside 0-1, short Tt."""
    times = {n: max(float(v), 0.0) for n, v in cons.items() if n.startswith("T")}
    return {**cons, **times, "Tt": max(float(cons["Tt"]), 2 * DT), "Ldfact": effective_ldfact(cons),
            "fcease": min(max(float(cons["fcease"]), 0.0), 1.0), "frecon": max(float(cons["frecon"]), 0.0)}


def _prepare_perc2_standard(cons):
    flags = {n: flag_on(cons, n) for n in cons if n.endswith("flag")}
    return {**_prepare_standard(cons), **flags, "Imax": abs(float(cons["Imax"]))}


_PERC2_DLL_PARAMS = (*_DLL_PARAMS, "TAQ", "TBQ", "MCFLAG", "VLBLK", "VUBLK", "TBLK", "TDELY", "VLRCMC", "VURCMC",
                     "RAMPAMC", "RAMPUAMC")
_PERC2_STANDARD_UNUSED = ("TVLC3", "TVHC3")

DSL_MODELS = {
    "perc1_dll": DslModel(
        "PERC1", _DLL_PARAMS, tuple(n for n in _STATES if n != "xlq"), _DLL_INTERNALS,
        "! PERC1 (DLL variant) load, generated by PERC Studio.\n" + _DLL_STAGES + _PERC1_DLL_LOGIC + _DLL_POWER,
        unused=tuple(n for n in PERC1_CON_ORDER if n not in _DLL_PARAMS)),
    "perc2_dll": DslModel(
        "PERC2 DLL", _PERC2_DLL_PARAMS, _STATES,
        (*_DLL_INTERNALS, "yq", "mcarm", "smu", "smo", "mcin", "rmu", "rmo", "lmu", "lmo"),
        "! PERC2 DLL v2.3 load, generated by PERC Studio.\n" + _DLL_STAGES + _PERC2_DLL_LOGIC + _DLL_POWER,
        _prepare_perc2_dll, validate_perc2_dll, tuple(n for n in PERC2_DLL_CONS if n not in _PERC2_DLL_PARAMS)),
    "perc1_standard": DslModel(
        "PERC1 standard", PERC1_STANDARD_CONS, _STATES, (*_STANDARD_INTERNALS, "offl", "tc", "win"),
        "! PERC1 standard (PSS/E PERCxx1U) load, generated by PERC Studio.\n"
        + _STANDARD_START + _PERC1_STANDARD_LOGIC + _STANDARD_POWER,
        _prepare_standard, validate_perc1_standard),
    "perc2_standard": DslModel(
        "PERC2 standard", tuple(n for n in PERC2_STANDARD_CONS if n not in _PERC2_STANDARD_UNUSED), _STATES,
        (*_STANDARD_INTERNALS, "fhz", "lvl", "lev", "a1", "a2", "a3", "al", "ah", "t1", "t2l", "t2h", "t3", "b1", "b2l",
         "b2h", "b3", "p1", "p2l", "p2h", "p3", "d1", "d2l", "d2h", "d3", "q1", "q2l", "q2h", "q3", "vlr", "vhr", "win",
         "r1", "r2l", "r2h", "k1", "k2l", "iplo", "iphi", "iqlo", "iqhi", "iqr"),
        "! PERC2 standard (PSS/E PERCxx2U) load, generated by PERC Studio.\n"
        + _STANDARD_START + _PERC2_STANDARD_LOGIC + _STANDARD_POWER,
        _prepare_perc2_standard, validate_perc2_standard, _PERC2_STANDARD_UNUSED),
}


def dsl_model(model_id: str) -> DslModel:
    """The model for the app's system frequency. The equations above are written for 60 Hz, their only 60."""
    model = DSL_MODELS[model_id]
    return replace(model, equations=re.sub(r"\b60\b", f"{nominal_hz():g}", model.equations))
