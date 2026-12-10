#!/usr/bin/env python3
"""Translator for the Bluetooth controller "STK-7040RG".

The controller identifies itself as an "Amazon Fire Game Controller" (1949:0402)
but maps its buttons differently from the original. Cockpit therefore cannot
open it as a gamepad and reads its RAW buttons: the triggers land on
arm/disarm, the D-pad (a "hat") does not arrive at all, LB/RB hit the
camera tilt instead of the gripper. Measured on 23.10.2026.

This program reads the controller directly and exclusively (EVIOCGRAB) and
forwards everything to a clean virtual Xbox 360 pad -- the same one the
keyboard control uses. EVIOCGRAB alone does NOT keep Cockpit away (Cockpit
still read the controller raw in parallel); for that, start Cockpit with
SDL_GAMECONTROLLER_IGNORE_DEVICES=0x1949/0x0402. Cockpit's usual
mapping then applies, without changing anything in Cockpit:

    D-pad up/down            -> gain up/down
    D-pad left/right         -> lights dimmer/brighter
    LB / RB                  -> gripper close / open (only while held)
    B / X / Y                -> MANUAL / DEPTH HOLD / STABILIZE
    press left stick         -> camera center
    Home                     -> bottom bar on/off

Back and Start are INTENTIONALLY unmapped: no code arrived from them during
the test, and Start would be "Arm". Arming/disarming stays with Cockpit.

Since 20.11.2026 the translator INTENTIONALLY does NOT forward A and R3
(user's decision, as with the keyboard control). In Cockpit A is Shift, and
Shift + D-pad changes the trim in ArduSub: it stays set, even after disarm,
and on the BlueROV2 Standard produces roll thrust. R3 is "Input hold"
(holds the thrust). Without A the controller also loses the other Shift
functions (POSHOLD, ACRO, actuator 1, relay 1, top bar); modes can still be
changed with the mouse in Cockpit. Pressing A or R3 still counts as a sign
of life for the watchdog.

STATUS 27.11.2026: The TIME watchdog below is OFF in operation (ZEIT_WAECHTER): the
controller only reports changes, so any timeout stopped while holding still (measured).
Silent radio dropouts are covered by the Bluetooth link supervision timeout of 2 s (udev rule
99-rov-controller-lsto + rov-bt-lsto@.service); the device then disappears and verloren()
sets everything neutral. The translator checks the value after every connect (lsto_schritt) and
warns urgently if it is not 2 s. The text below describes the time watchdog.

WATCHDOG AGAINST SILENT BLUETOOTH HANGS (draft 05.11.2026, extended 19.11.2026:
separate timeouts and trim; 20.11.2026: A and R3 blocked)
If the radio link hangs without the device disappearing, nothing more comes
from the controller. Kernel and pad keep the last value, Cockpit keeps
sending it, the ROV keeps moving -- FS_PILOT_INPUT does not trigger,
because messages keep arriving. The device only disappears after up
to ~20 s. Therefore:
  * If something on the pad is not neutral (stick, trigger, D-pad, button)
    and no sign of life comes from the controller for too long, the watchdog
    immediately sets everything neutral and reports it (log, notify-send).
    "Too long" means: WAECHTER_S as soon as something MOTOR-EFFECTIVE is
    applied at the pad -- a deflected stick (or Shift + D-pad = trim, which
    since 20.11. no longer reaches the pad, see below) --, otherwise TASTEN_S
    (gripper, camera, lights, gain, mode ...).
    Sign of life = every value (EV_ABS), every press/release (EV_KEY
    0/1) and every scancode (EV_MSC) from either of the two controller devices.
    Key repeat (EV_KEY 2, if the device has it) does NOT count:
    the kernel generates it itself, even when the controller fell silent long ago.
  * No jerk afterwards: an axis that was deflected when neutralized is only
    taken over again once the stick has passed through the center once
    (center reported or deflection to the opposite side); buttons only once
    the controller has reported all of them released. The same applies after
    "device gone" and on connect: whatever is already deflected or pressed
    then counts as stale. A centered stick is free immediately.
  * The kernel only reports CHANGES. A stick held perfectly still (almost
    certain at the end stop) or a held button delivers nothing, even if
    the controller keeps transmitting. If nothing else arrives either (e.g.
    jitter of the other stick), the watchdog triggers falsely. That is always
    a STOP, never a movement. Set WAECHTER_S based on a measurement.
  * GRIPPER (solved 19.11.2026 with TASTEN_S): If nothing motor-effective is
    applied, the long timeout TASTEN_S applies. The full gripper stroke (1.9 s)
    or long camera tilting (LT/RT) are therefore no longer cut off after
    1 s. If a stick is deflected at the same time, WAECHTER_S still applies
    to everything. If the watchdog does trigger, all buttons are blocked
    afterwards until all are released: on the gripper, do NOT press again
    (hold yes, tap no), but release and press again only after checking
    the state.
  * TRIM (reviewer finding 19.11.2026): Shift (A) + D-pad changes the
    pitch/roll trim in ArduSub 4.5.7 while held (joystick.cpp: +-10 per
    message without checking for "held", limit +-200 after ~0.8 s), and
    the trim STAYS set after release -- in MANUAL this means continuous
    roll thrust (pitch has no motor effect on the BlueROV2 Standard). Since
    20.11.2026 the translator no longer forwards A at all (see above), so
    Shift + D-pad no longer reaches the pad. The rule (WAECHTER_S and the
    "check trim" hint) remains as a second safeguard in case A is ever
    mapped again. The watchdog can NOT reset the trim.
  * The time of a sign of life is the read time of this program, not the
    timestamp in the event. If the program itself stalls (load, swap),
    this can cause one stop too many -- the safe direction.
  * If this program itself hangs, the watchdog does not help (it runs in
    the same loop). What ArduSub itself latches (trim, input hold,
    actuator 1, mode) is not reset by it; trim, input hold and
    actuator 1 no longer come through this translator at all since 20.11.
    If the ROV moves on its own: disarm in Cockpit (with the mouse). Disarm
    clears input hold, but NOT the trim; it goes to 0 when switching to a
    DIFFERENT mode (e.g. STABILIZE) and back to MANUAL
    (ArduSub 4.5.7 mode_manual.cpp:10; the same mode does nothing).

Needs tastatur_pad.py in the same folder.

Start:  ./start_controller.sh  (toggle)  or  sg input -c 'python3 controller_bruecke.py'
Stop:   Ctrl-C or kill -- both first set all axes to zero.
"""
import fcntl, os, re, select, signal, struct, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tastatur_pad as tp      # only the pad creation; does not open a window

NAME_PAD = "STK-7040RG"
NAME_TASTATUR = "STK-7040RG Consumer Control"

EV_SYN, EV_KEY, EV_ABS, EV_MSC = 0x00, 0x01, 0x03, 0x04
SYN_DROPPED = 3
EVIOCGRAB = (1 << 30) | (ord('E') << 8) | 0x90 | (4 << 16)


def EVIOCGABS(code):
    return (2 << 30) | (ord('E') << 8) | (0x40 + code) | (24 << 16)


EVIOCGKEY_96 = (2 << 30) | (ord('E') << 8) | 0x18 | (96 << 16)   # 768 key bits

# Controller sticks: 0..255, rest 128 (measured). Left stick ABS_X/Y,
# right stick ABS_Z (horizontal) and ABS_RZ (vertical). On the Xbox pad
# the right stick is on ABS_RX/RY. "Up" is the small value on both sides.
STICKS = {0x00: tp.ABS_X, 0x01: tp.ABS_Y, 0x02: tp.ABS_RX, 0x05: tp.ABS_RY}
# Triggers: 0..255, rest 0. 0x0a = left, 0x09 = right (SDL database).
TRIGGER = {0x0a: tp.ABS_Z, 0x09: tp.ABS_RZ}
HUT = {0x10: tp.ABS_HAT0X, 0x11: tp.ABS_HAT0Y}
TASTEN = {0x131: tp.BTN_EAST,
          0x133: tp.BTN_NORTH, 0x134: tp.BTN_WEST,     # X is NORTH, Y is WEST
          0x136: tp.BTN_TL, 0x137: tp.BTN_TR,
          0x13d: tp.BTN_THUMBL}
# Deliberately NOT forwarded: the digital trigger buttons 0x138/0x139 and,
# since 20.11.2026, A (0x130 -> BTN_SOUTH = Shift, with D-pad = trim) and
# R3 (0x13e -> BTN_THUMBR = input hold). See header.
TASTATUR = {0xac: tp.BTN_MODE}                         # KEY_HOMEPAGE

# Dead zone in raw steps around 128. The right stick jittered at rest between
# 127 and 128; without a dead zone this would arrive as vertical thrust.
RUHEZONE = 2


def stick(roh):
    """0..255 with center 128 -> -32768..32767 with center EXACTLY 0."""
    d = roh - 128
    if abs(d) <= RUHEZONE:
        return 0
    v = d / 127.0 * 32767 if d > 0 else d / 128.0 * 32768
    return max(-32768, min(32767, int(round(v))))


# ------------------------------------------------------------------ Watchdog
# Seconds without a sign of life from the controller after which everything
# goes neutral -- only if something on the pad is currently not neutral.
# MEASURED 27.11.2026 (see ZEIT_WAECHTER below): how long it stays silent with a
# deflection held still and with a held button, then set here.
WAECHTER_S = 1.0
# Timeout when nothing motor-effective is applied (no stick deflected, not
# Shift + D-pad), but a button, a trigger or the D-pad is pressed. Holding
# long has no different effect than holding briefly here: the gripper
# holds at the end stop (the Newton slows down there by itself; rule: hold
# yes, tap no), the camera stops at the end, gain, lights, mode and camera
# center act the same whether held 1 s or 10 s (input hold and actuator 1
# no longer arrive since 20.11.). Lower bound: full camera sweep 4.5 s
# (MNT1_RC_RATE 30 deg/s, MNT1_PITCH -90..+45, backup 19.11.2026),
# gripper stroke 1.9 s. Upper bound: ~20 s until the device disappears
# during a hang. Set 19.11.2026 (user's request "finish the watchdog").
# Never shorter than WAECHTER_S (the watchdog takes the larger one).
TASTEN_S = 10.0
# 27.11.2026: The TIME watchdog is OFF in operation. Measurement on the real controller
# (2026-11-19 and 2026-11-27): it
# only reports changes -- even raw (hidraw) --, a stick held still is silent
# for 8 s and more. Any timeout would therefore stop the ROV while holding still.
# Protection against silent radio dropouts now: the Bluetooth link supervision
# timeout is set to 2 s (/etc/udev/rules.d/99-rov-controller-lsto.rules ->
# rov-bt-lsto@.service), the device then disappears, and verloren() sets
# everything neutral (dropout test 27.11.: 3.5 s). WAECHTER_S and TASTEN_S remain
# for the tests and the dry run; ZEIT_WAECHTER = True switches it back on.
ZEIT_WAECHTER = False
AUS = float("inf")
# select() waits at most this long, as before, but never beyond the
# watchdog's timeout.
TAKT = 0.2
# Up to this raw value a trigger counts as released for the watchdog
# (the value goes to the pad unchanged). If a trigger rested at 1, it
# would otherwise look pressed and would never become free again after
# neutralization. Measured rest was 0 (23.10.) -- this is only a precaution.
TRIGGER_RUHEZONE = 2
NOTIFY_SEND = "notify-send"
MELDUNGEN_HOECHSTENS = 5       # concurrently running notify-send processes
MELDUNG_ABSTAND_S = 30.0       # at most one urgent on-screen message per 30 s

STICK_ACHSEN = frozenset(STICKS.values())
KREUZ_ACHSEN = frozenset(HUT.values())
SHIFT_TASTE = tp.BTN_SOUTH     # A = Cockpit button 0 = Shift (cockpit-modifier-key);
                               # not in TASTEN since 20.11. (second safeguard, see header)
TRIGGER_ACHSEN = frozenset(TRIGGER.values())

# Only for readable messages: axis -> (name for minus, name for plus).
# Signs as in tastatur_pad.BELEGUNG (W = ABS_Y -1, R = ABS_RY -1).
RICHTUNG = {tp.ABS_Y: ("vorwaerts", "rueckwaerts"),
            tp.ABS_X: ("links", "rechts"),
            tp.ABS_RX: ("drehen links", "drehen rechts"),
            tp.ABS_RY: ("steigen", "sinken"),
            tp.ABS_HAT0X: ("Kreuz links", "Kreuz rechts"),
            tp.ABS_HAT0Y: ("Kreuz hoch", "Kreuz runter")}
TRIGGER_NAME = {tp.ABS_Z: "LT", tp.ABS_RZ: "RT"}
TASTEN_NAME = {tp.BTN_SOUTH: "A", tp.BTN_EAST: "B", tp.BTN_NORTH: "X",
               tp.BTN_WEST: "Y", tp.BTN_TL: "LB", tp.BTN_TR: "RB",
               tp.BTN_THUMBL: "L3", tp.BTN_THUMBR: "R3", tp.BTN_MODE: "Home"}


def ist_neutral(achse, wert):
    """Rest value at the pad? Sticks and D-pad 0, triggers up to TRIGGER_RUHEZONE."""
    if achse in TRIGGER_ACHSEN:
        return wert <= TRIGGER_RUHEZONE
    return wert == 0


def seite(achse, wert):
    """-1/+1 = side of a deflection (sticks, D-pad). None for neutral
    and for triggers -- they have no opposite side, only "released"."""
    if achse in TRIGGER_ACHSEN or ist_neutral(achse, wert):
        return None
    return 1 if wert > 0 else -1


def motorwirksam(achsen, tasten):
    """Is something applied at the pad that moves thrusters for as long as it is applied?
    A deflected stick, or Shift (A) together with the D-pad
    (= pitch/roll trim in ArduSub: grows while held and stays set).
    `achsen`: the NON-neutral axes at the pad, `tasten`: pressed pad buttons."""
    if any(achse in STICK_ACHSEN for achse in achsen):
        return True
    return SHIFT_TASTE in tasten and any(achse in KREUZ_ACHSEN for achse in achsen)


def trim_hinweis(war):
    """Addition to the watchdog message if Shift + D-pad was applied at the time
    (second safeguard: since 20.11. A no longer reaches the pad)."""
    achsen, tasten = war
    if SHIFT_TASTE in tasten and any(a in KREUZ_ACHSEN for a in achsen):
        return (" ACHTUNG: Shift + Steuerkreuz verstellt den Trim im ROV, der bleibt "
                "stehen -- Trim pruefen. Disarm allein loescht ihn NICHT: in Cockpit "
                "disarmieren, in einen anderen Modus (z. B. STABILIZE) und wieder "
                "nach MANUAL wechseln.")
    return ""


def ist_lebenszeichen(typ, wert):
    """Does this event really come from the controller? Values, press/release
    and scancodes yes. Key repeat (EV_KEY with value 2, if the device has it)
    no -- the kernel generates it with its own timer as long as a key counts
    as pressed, even if the radio link hung long ago.
    SYN alone is not one either."""
    return typ in (EV_ABS, EV_MSC) or (typ == EV_KEY and wert in (0, 1))


class Waechter:
    """Dead man's switch against silent Bluetooth hangs -- pure logic, without devices
    and without its own clock: the caller passes the time `jetzt` (time.monotonic()).
    This way it can be tested with made-up event sequences.

    Keeps track of what the pad is currently outputting (`ausgabe`, `pad_tasten`)
    and what the controller reports as pressed (`gehalten`). After every
    forced neutral (trigger, device gone, connect) a previously deflected
    axis stays blocked until the stick has passed through the center once
    (center reported or deflection to the opposite side), and all buttons until the
    controller reports all of them released. Neutral input (center, release) always
    passes; only deflection and presses are held back. The watchdog
    never outputs a value the controller is not currently reporting --
    at worst it holds back too much, and that is a stop.

    Contract with the caller: after pruefe() != None and before verbunden() and
    weg(), the CALLER sets the pad neutral (pad.alles_neutral()); only what
    ereignisse() returns goes to the pad.
    """

    def __init__(self, frist=None, tasten_frist=None):
        self.frist = WAECHTER_S if frist is None else float(frist)
        # Timeout without a deflected stick; never shorter than the stick timeout.
        self.tasten_frist = max(self.frist, TASTEN_S if tasten_frist is None
                                else float(tasten_frist))
        self.letzte_stille = 0.0      # how long it was silent before the last trigger
        self.letztes = None           # time of the last sign of life
        self.ausgabe = {}             # axis -> value at the pad, only NON-neutral ones
        self.pad_tasten = set()       # pressed at the pad
        self.gehalten = set()         # pressed according to the controller
        # Axis -> side (-1/+1) of the old deflection, None = side unknown
        # (trigger, or stick whose value was useless on connect).
        # These axes must pass through the center once first.
        self.gesperrt = {}
        self.tasten_gesperrt = False  # buttons only again once all are released
        # Devices ("pad"/"tastatur") that had no credible state yet on
        # connect (stick raw 0 or read error) and have not sent a real
        # event since. As long as one is in here, its key bitfield is
        # useless -- the button block stays.
        self.ungewiss = set()
        self.ausloesungen = 0
        self._nach_ausloesung = False

    def aktiv(self):
        """Is the pad currently outputting anything other than neutral?"""
        return bool(self.ausgabe or self.pad_tasten)

    def jetzige_frist(self):
        """WAECHTER_S as soon as something motor-effective is applied at the pad (stick,
        or Shift + D-pad = trim), otherwise the longer TASTEN_S."""
        if motorwirksam(self.ausgabe, self.pad_tasten):
            return self.frist
        return self.tasten_frist

    def rest(self, jetzt):
        """Seconds until triggering; None as long as everything is neutral."""
        if not self.aktiv():
            return None
        if self.letztes is None:
            return 0.0
        r = self.letztes + self.jetzige_frist() - jetzt
        return r if r > 1e-6 else 0.0

    @staticmethod
    def _quelle(quelle, achsen=None, tasten=()):
        """If `quelle` is missing (older callers), infer it from the content:
        axes or pad buttons -> "pad", only Home -> "tastatur", otherwise None
        (then nothing is considered credible). main() always passes it."""
        if quelle is not None:
            return quelle
        tasten = set(tasten)
        if achsen or (tasten - set(TASTATUR.values())):
            return "pad"
        return "tastatur" if tasten else None

    def _tasten_frei_pruefen(self):
        """The button block is lifted ONLY when the controller no longer reports
        any button as pressed AND no device is uncertain any more."""
        if self.tasten_gesperrt and not self.gehalten and not self.ungewiss:
            self.tasten_gesperrt = False

    def ereignisse(self, jetzt, achsen, tasten, lebenszeichen=True, nachgelesen=False,
                   quelle=None):
        """One batch read from the controller (already converted). Returns
        (achsen, tasten) that may go to the pad. `quelle`: from which
        device ("pad"/"tastatur") -- as with verbunden() and weg().

        lebenszeichen=False: nothing in the batch came from the controller itself
        (only kernel key repeat, or everything after SYN_DROPPED) --
        then the timeout keeps running.
        nachgelesen=True: the values come from ist_zustand() after
        SYN_DROPPED. There a stick raw value of 0 stands for "center", although
        it can also be a real full deflection -- therefore such a batch does not
        unblock a blocked axis; only a real event may do that.
        """
        if lebenszeichen:
            self.letztes = jetzt
            q = self._quelle(quelle, achsen, tasten)
            if not nachgelesen and q is not None:
                # A real event: the kernel now knows the device's report,
                # its button state is valid (whatever is pressed, it reports
                # in the same batch). The block is decided only AFTER the
                # button loop below.
                self.ungewiss.discard(q)
        raus_achsen = {}
        for achse, wert in achsen.items():
            if achse in self.gesperrt:
                if nachgelesen:
                    continue
                alt, neu = self.gesperrt[achse], seite(achse, wert)
                if not ist_neutral(achse, wert) and (alt is None or neu == alt):
                    # Old deflection (or side unknown): hold back. With an
                    # unknown side, remember the current one -- if the opposite
                    # side comes next, the stick has passed through the center.
                    if alt is None:
                        self.gesperrt[achse] = neu
                    continue
                del self.gesperrt[achse]      # through the center: free again
            raus_achsen[achse] = wert
            if ist_neutral(achse, wert):
                self.ausgabe.pop(achse, None)
            else:
                self.ausgabe[achse] = wert
        for taste, wert in tasten.items():
            if wert:
                self.gehalten.add(taste)
            else:
                self.gehalten.discard(taste)
        raus_tasten = {}
        for taste, wert in tasten.items():
            if wert and self.tasten_gesperrt:
                # Let no press through -- not even a NEW one, as long as any
                # button is still held (otherwise e.g. X would arrive without
                # the held Shift = wrong mode).
                continue
            raus_tasten[taste] = wert        # release always passes
            if wert:
                self.pad_tasten.add(taste)
            else:
                self.pad_tasten.discard(taste)
        self._tasten_frei_pruefen()          # all released: from the next batch on
        return raus_achsen, raus_tasten

    def neutral_gesetzt(self):
        """The pad was just forcibly set neutral. Whatever was deflected
        stays blocked until it has passed through the center once; if a button
        was pressed or held, all buttons stay blocked until the controller
        reports all of them released."""
        for achse, wert in self.ausgabe.items():
            self.gesperrt[achse] = seite(achse, wert)
        self.ausgabe.clear()
        if self.pad_tasten or self.gehalten:
            self.tasten_gesperrt = True
        self.pad_tasten.clear()

    def verbunden(self, jetzt, tasten, achsen=None, unbekannt=(), quelle=None):
        """A device is there (again); the caller has just set the pad
        neutral. `tasten`: the complete button state of this device. `achsen`
        (only for the pad device): the re-read axis values, `unbekannt`: the
        axes whose value is useless (stick raw 0 = before the first report,
        or read error). `quelle`: "pad" or "tastatur". NOTHING of this goes
        to the pad -- it only decides what stays blocked: deflected and
        pressed inputs count as stale, unknown ones must go to the center once,
        centered ones are free immediately.
        If a stick is unknown, possibly no report has arrived yet -- then
        neither trigger and D-pad values (the kernel shows 0, i.e. "released")
        nor the key bitfield are usable. Therefore: do not lift any existing
        block, and buttons stay blocked until this device has sent a real
        event and the controller no longer reports any button as
        pressed (otherwise an LB or LT held through the reconnect would
        come through with the first report).
        verbunden() only TIGHTENS the button block, never lifts it: the
        block applies to both devices jointly, and the second device knows
        nothing about the first (reviewer finding 05.11.: the pad device blocked,
        the Consumer Control connected right after lifted the block again)."""
        self.neutral_gesetzt()
        self.letztes = jetzt
        glaubwuerdig = not unbekannt
        if achsen is not None:
            for achse, wert in achsen.items():
                if achse in unbekannt:
                    continue
                if ist_neutral(achse, wert):
                    if glaubwuerdig:
                        self.gesperrt.pop(achse, None)   # really at rest: free
                    # otherwise: 0 is only the kernel's initial value -- an old
                    # block (e.g. LT after a trigger) stays.
                else:
                    self.gesperrt[achse] = seite(achse, wert)
        for achse in unbekannt:
            self.gesperrt[achse] = None
        for taste, wert in tasten.items():
            if wert:
                self.gehalten.add(taste)
            else:
                self.gehalten.discard(taste)
        if unbekannt:
            self.ungewiss.add(self._quelle(quelle, achsen, tasten) or "pad")
        if self.gehalten or self.ungewiss:
            self.tasten_gesperrt = True

    def weg(self, tasten, quelle=None):
        """A device is gone; the caller has just set the pad neutral.
        `tasten` = the pad codes of this device: whatever it had reported as
        pressed no longer counts -- on reconnect it is read again.
        The button block is only lifted if the other device also reports
        nothing pressed and is not uncertain."""
        self.neutral_gesetzt()
        self.gehalten.difference_update(tasten)
        self.ungewiss.discard(self._quelle(quelle, None, tasten))
        self._tasten_frei_pruefen()

    def pruefe(self, jetzt):
        """Silent hang? Then return (achsen, tasten) that were active at the pad
        -- the caller sets the pad neutral IMMEDIATELY --, otherwise None."""
        r = self.rest(jetzt)
        if r is None or r > 0.0:
            return None
        war = (dict(self.ausgabe), set(self.pad_tasten))
        self.letzte_stille = 0.0 if self.letztes is None else jetzt - self.letztes
        self.neutral_gesetzt()
        self.ausloesungen += 1
        self._nach_ausloesung = True
        return war

    def frei_geworden(self):
        """True once, as soon as nothing is blocked any more after a trigger."""
        if self._nach_ausloesung and not (self.gesperrt or self.tasten_gesperrt):
            self._nach_ausloesung = False
            return True
        return False


_MELDUNGEN = []          # running notify-send processes, get reaped
_LETZTE_DRINGENDE = [None]   # monotonic time of the last urgent on-screen message


def melde(text, dringend=False, bildschirm=True, jetzt=None, immer=False):
    """To the log (stdout; via the launcher into controller_bruecke.log) and,
    if available, via notify-send at the top of the screen. notify-send
    runs as a separate process: the loop never waits for it.
    Urgent on-screen messages at most one per MELDUNG_ABSTAND_S: an
    urgent message stays visible in GNOME anyway, and a series (e.g.
    a resting stick just at the dead zone edge) would only cause clicking them away.
    EVERY message goes to the log. immer=True (trim warning) bypasses this
    interval: it says something new that stays set in the ROV. The limit for
    concurrently running notify-send applies even then. `jetzt` only for tests
    (otherwise monotonic)."""
    print("%s %s" % (time.strftime("%H:%M:%S"), text), flush=True)
    if not bildschirm:
        return
    if dringend:
        jetzt = time.monotonic() if jetzt is None else jetzt
        letzte = _LETZTE_DRINGENDE[0]
        if not immer and letzte is not None and jetzt - letzte < MELDUNG_ABSTAND_S:
            return               # log only; the last one is still on screen
        _LETZTE_DRINGENDE[0] = jetzt
    _MELDUNGEN[:] = [p for p in _MELDUNGEN if p.poll() is None]
    if len(_MELDUNGEN) >= MELDUNGEN_HOECHSTENS:
        return                   # if notify-send hangs, log only
    befehl = [NOTIFY_SEND] + (["-u", "critical"] if dringend else []) + \
        ["ROV-Controller", text]
    try:
        _MELDUNGEN.append(subprocess.Popen(
            befehl, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL))
    except OSError:
        pass                     # no notify-send: then log only


def beschreibe(war):
    """(achsen, tasten) from Waechter.pruefe() -> "vorwaerts 100 %, LB"."""
    achsen, tasten = war
    teile = []
    for achse in sorted(achsen):
        wert = achsen[achse]
        if achse in TRIGGER_ACHSEN:
            teile.append("%s %d %%" % (TRIGGER_NAME[achse], round(wert * 100.0 / 255)))
        elif achse in RICHTUNG:
            name = RICHTUNG[achse][0 if wert < 0 else 1]
            if achse in STICK_ACHSEN:
                teile.append("%s %d %%" % (name, round(abs(wert) * 100.0 / 32767)))
            else:
                teile.append(name)
        else:
            teile.append("Achse 0x%02x = %d" % (achse, wert))
    teile += [TASTEN_NAME.get(t, "Taste 0x%03x" % t) for t in sorted(tasten)]
    return ", ".join(teile) or "nichts"


def finde(name):
    """Event node for the device name; numbers change on reconnect."""
    for e in sorted(os.listdir("/sys/class/input")):
        if not e.startswith("event"):
            continue
        try:
            n = open("/sys/class/input/%s/device/name" % e).read().strip()
        except OSError:
            continue
        if n == name:
            return "/dev/input/" + e
    return None


def oeffne(pfad):
    fd = os.open(pfad, os.O_RDONLY | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, EVIOCGRAB, 1)  # Cockpit no longer gets anything from here
    except OSError:
        os.close(fd)                   # otherwise every attempt would leak an fd
        raise
    return fd


def ist_zustand(fd, art, unbekannt=None):
    """Read the ACTUAL state directly from the device.

    Needed on connect and after SYN_DROPPED: if the kernel's read buffer
    overflows, it discards events. If a stick's return to center was lost
    that way, the axis on the pad would stay at the old value -- and a
    resting stick never reports again. Cockpit would then send continuous thrust.
    Found by the review on 23.10.2026.

    `unbekannt` (only on connect, for the watchdog): receives the axes
    whose value is useless -- stick raw 0 or read error.
    """
    achsen, tasten = {}, {}
    if art == "pad":
        for code, ziel in list(STICKS.items()) + list(TRIGGER.items()) + list(HUT.items()):
            buf = bytearray(24)
            try:
                fcntl.ioctl(fd, EVIOCGABS(code), buf, True)
            except OSError:
                if unbekannt is not None:
                    unbekannt.add(ziel)
                continue
            wert = struct.unpack("6i", bytes(buf))[0]
            if code in STICKS:
                # Raw 0 is NOT credible here: right after the device is
                # created, the kernel value is 0 until the controller sends
                # its first report -- and 0 would mean full deflection
                # (rest is 128). Better to miss a real full deflection
                # than to send a false one: 0 is treated as center.
                # Found by the review on 23.10.2026.
                # (The watchdog treats such an axis as unknown.)
                if wert == 0 and unbekannt is not None:
                    unbekannt.add(ziel)
                achsen[ziel] = 0 if wert == 0 else stick(wert)
            elif code in TRIGGER:
                achsen[ziel] = max(0, min(255, wert))
            else:
                achsen[ziel] = max(-1, min(1, wert))
    bits = bytearray(96)
    try:
        fcntl.ioctl(fd, EVIOCGKEY_96, bits, True)
        for code, ziel in (TASTEN if art == "pad" else TASTATUR).items():
            tasten[ziel] = (bits[code // 8] >> (code % 8)) & 1
    except OSError:
        pass
    return achsen, tasten


def stapel_lesen(daten, art):
    """One read block of evdev events -> (achsen, tasten, verworfen,
    lebend). Conversion as before. verworfen: SYN_DROPPED arrived (the rest of
    the block does not count). lebend: a sign of life came before that."""
    achsen, tasten = {}, {}
    verworfen = lebend = False
    for i in range(0, len(daten) - 23, 24):
        _, _, typ, code, wert = struct.unpack("llHHi", daten[i:i + 24])
        if typ == EV_SYN and code == SYN_DROPPED:
            verworfen = True
            break
        if ist_lebenszeichen(typ, wert):
            lebend = True
        if art == "pad" and typ == EV_ABS:
            if code in STICKS:
                achsen[STICKS[code]] = stick(wert)
            elif code in TRIGGER:
                achsen[TRIGGER[code]] = max(0, min(255, wert))
            elif code in HUT:
                achsen[HUT[code]] = max(-1, min(1, wert))
        elif typ == EV_KEY and wert in (0, 1):
            ziel = (TASTEN if art == "pad" else TASTATUR).get(code)
            if ziel is not None:
                tasten[ziel] = wert
    return achsen, tasten, verworfen, lebend


def stapel_verarbeiten(daten, fd, art, waechter, pad, jetzt, nachlesen=ist_zustand):
    """Pass one read block through the watchdog to the pad."""
    achsen, tasten, verworfen, lebend = stapel_lesen(daten, art)
    if verworfen:
        # Events were lost: trust nothing from this batch,
        # but fetch the actual state from the device. (It does not count as a
        # sign of life -- cautious side: rather one stop too many.)
        achsen, tasten = nachlesen(fd, art)
        print("Puffer uebergelaufen -- Zustand neu gelesen", flush=True)
    # The watchdog holds back blocked input; the timeout only restarts on real
    # signs of life.
    achsen, tasten = waechter.ereignisse(jetzt, achsen, tasten,
                                         lebenszeichen=lebend, nachgelesen=verworfen,
                                         quelle=art)
    if achsen or tasten:
        pad.setze(achsen, tasten)


def select_frist(waechter, jetzt):
    """How long select() may wait at most: TAKT as before, but never
    beyond the watchdog's timeout. Otherwise checks would only happen in the
    0.2 s cycle (lesson "check time limits not only on the cycle")."""
    rest = waechter.rest(jetzt)
    return TAKT if rest is None else min(TAKT, rest)


def waechter_pruefen(waechter, pad, jetzt):
    """After every pass: silent hang? Then FIRST neutral, then report."""
    war = waechter.pruefe(jetzt)
    if war is not None:
        pad.alles_neutral()
        hinweis = trim_hinweis(war)
        melde("WAECHTER: %.1f s nichts vom Controller bei %s -- alles auf neutral. "
              "Weiter erst, wenn die Sticks einmal in der Mitte und alle Tasten "
              "los waren.%s" % (waechter.letzte_stille, beschreibe(war), hinweis),
              dringend=True, immer=bool(hinweis))
    elif waechter.frei_geworden():
        melde("Waechter: wieder frei (Sticks waren in der Mitte, Tasten los).",
              bildschirm=False)
    return war


# ------------------------------------------------- Bluetooth link supervision
# 27.11.2026: Since the time watchdog is off, silent radio dropouts are covered
# by the link supervision timeout of 2 s, set on every connect by
# /etc/udev/rules.d/99-rov-controller-lsto.rules ->
# rov-bt-lsto@.service. If that silently fails (update, rule removed ...), the
# default applies (measured 9.4 s, up to 20 s). Therefore the translator reads
# the value once LSTO_PRUEFEN_NACH_S after connecting ("hcitool lst", works
# without root) and warns URGENTLY if it is not LSTO_SOLL. In the background
# (Popen), so the loop never waits for hcitool.
LSTO_SOLL = 3200                 # slots of 0.625 ms = 2.0 s
LSTO_PRUEFEN_NACH_S = 4.0        # the udev service needs a moment after connecting
LSTO_HOECHSTENS_S = 5.0          # if hcitool hangs longer: abort, warn


def bt_adresse(event_pfad, sys_wurzel="/sys"):
    """Bluetooth address for /dev/input/eventN: HID_UNIQ in the uevent of a
    parent directory (device under /devices/virtual/misc/uhid/...). Otherwise None."""
    p = os.path.realpath(os.path.join(sys_wurzel, "class", "input",
                                      os.path.basename(event_pfad), "device"))
    for _ in range(6):
        try:
            with open(os.path.join(p, "uevent"), encoding="ascii", errors="replace") as f:
                for zeile in f.read(4096).splitlines():
                    if zeile.startswith("HID_UNIQ="):
                        return zeile[len("HID_UNIQ="):].strip() or None
        except OSError:
            pass
        p = os.path.dirname(p)
    return None


class LstoPruefung:
    """A running query "hcitool lst <address>". ergebnis(jetzt) returns None
    while it is running, otherwise the slots read or False (not readable)."""

    def __init__(self, adresse, jetzt, popen=subprocess.Popen):
        self.start, self.proc = jetzt, None
        if adresse:
            try:
                self.proc = popen(["hcitool", "lst", adresse], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except OSError:
                self.proc = None

    def ergebnis(self, jetzt):
        if self.proc is None:
            return False
        if self.proc.poll() is None:
            if jetzt - self.start < LSTO_HOECHSTENS_S:
                return None
            try:
                self.proc.kill()
            except OSError:
                pass
            return False
        try:
            text = self.proc.stdout.read(4096).decode("ascii", "replace")
        except (OSError, ValueError):
            return False
        m = re.search(r"Link supervision timeout: (\d+) slots", text)
        return int(m.group(1)) if m else False

    def abbrechen(self):
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.kill()
            except OSError:
                pass


def lsto_melden(slots):
    """Report the result of an LstoPruefung; only LSTO_SOLL is OK."""
    if slots == LSTO_SOLL:
        melde("Bluetooth-Ueberwachung: %d Slots = %.1f s -- in Ordnung." % (slots, slots * 0.000625),
              bildschirm=False)
        return True
    gelesen = "nicht lesbar" if slots is False else "%d Slots = %.1f s" % (slots, slots * 0.000625)
    melde("ACHTUNG: Bluetooth-Ueberwachung ist NICHT 2 s (%s). Bei einem Funkabriss bleibt der "
          "letzte Befehl bis zu ~20 s stehen. Controller NICHT zum Fahren benutzen (Regel "
          "99-rov-controller-lsto pruefen)." % gelesen, dringend=True, immer=True)
    return False


def lsto_schritt(z, jetzt, popen=subprocess.Popen, sys_wurzel="/sys"):
    """Per loop pass: start a due check or report a finished one.
    z = {"faellig": time or None, "pfad": /dev/input/eventN, "laeuft": LstoPruefung or None}."""
    if z["laeuft"] is None and z["faellig"] is not None and jetzt >= z["faellig"]:
        z["faellig"] = None
        z["laeuft"] = LstoPruefung(bt_adresse(z["pfad"], sys_wurzel), jetzt, popen)
    if z["laeuft"] is not None:
        e = z["laeuft"].ergebnis(jetzt)
        if e is not None:
            z["laeuft"] = None
            return lsto_melden(e)
    return None


def startzeile(waechter):
    """First log line; it identifies the new version after installation."""
    if waechter.frist == AUS:
        return ("Uebersetzer laeuft. Strg-C beendet. Zeit-Waechter aus (Funkabriss: "
                "Bluetooth-Ueberwachung 2 s). A und R3 gesperrt.")
    return ("Uebersetzer laeuft. Strg-C beendet. Waechter: %.1f s (Stick), %.1f s "
            "(nur Tasten). A und R3 gesperrt." % (waechter.frist, waechter.tasten_frist))


def main():
    sperre = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"),
                               "controller_bruecke.lock"), "w")
    try:
        fcntl.flock(sperre, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("Der Uebersetzer laeuft schon. Ein zweiter wird nicht gestartet.")
        return 1

    try:
        pad = tp.VirtuellesPad()
    except tp.PadBelegt as belegt:
        # The keyboard control (or a second translator) holds the pad.
        # Two pads would be dangerous -- see tastatur_pad.SPERRDATEI.
        print("Kein Pad: das virtuelle Xbox-Pad haelt schon %s. Ende." % belegt, flush=True)
        return 1
    pad.alles_neutral()
    # Time watchdog only if switched on (see ZEIT_WAECHTER); the blocks
    # after "controller gone" and on connect always apply.
    waechter = Waechter() if ZEIT_WAECHTER else Waechter(AUS, AUS)
    geraete = {}                       # fd -> "pad" | "tastatur"
    # Check of the Bluetooth link supervision per pad connection (lsto_schritt)
    lsto = {"faellig": None, "pfad": None, "laeuft": None}
    ende = [False]

    def schluss(*_):
        ende[0] = True
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, schluss)

    def verbinden():
        for name, art in ((NAME_PAD, "pad"), (NAME_TASTATUR, "tastatur")):
            if art in geraete.values():
                continue
            p = finde(name)
            if p:
                try:
                    fd = oeffne(p)
                    geraete[fd] = art
                    print("verbunden: %s (%s)" % (name, p), flush=True)
                    if art == "pad":
                        if lsto["laeuft"] is not None:
                            lsto["laeuft"].abbrechen()
                        lsto.update(faellig=time.monotonic() + LSTO_PRUEFEN_NACH_S,
                                    pfad=p, laeuft=None)
                    # On connect NOTHING from the device goes to the pad: all
                    # neutral. The kernel reports the axes as 0 before the first
                    # report, and for this controller that would be
                    # full deflection. Buttons already pressed do not pass
                    # either. The re-read state only serves the
                    # watchdog: whatever is already deflected or pressed
                    # counts as stale and stays blocked until it has been neutral
                    # once (stick raw 0 = unknown). No jerk after
                    # reconnecting; a centered stick is free immediately.
                    unbekannt = set()
                    achsen, tasten = ist_zustand(fd, art, unbekannt)
                    pad.alles_neutral()
                    waechter.verbunden(time.monotonic(), tasten,
                                       achsen if art == "pad" else None, unbekannt,
                                       quelle=art)
                except OSError as e:
                    print("kann %s nicht oeffnen: %s" % (p, e), flush=True)

    def verloren(fd):
        art = geraete.pop(fd)
        try:
            os.close(fd)
        except OSError:
            pass
        # Without a controller nothing may keep moving and nothing may stay
        # pressed -- even if only the "Consumer Control" part goes away
        # (in the original, Home = BTN_MODE then stayed pressed on the pad).
        pad.alles_neutral()
        waechter.weg((TASTEN if art == "pad" else TASTATUR).values(), quelle=art)
        if art == "pad":
            if lsto["laeuft"] is not None:
                lsto["laeuft"].abbrechen()
            lsto.update(faellig=None, laeuft=None)
            # The main protection since 27.11. -- hence also shown on screen.
            melde("Controller weg -- alles auf neutral", dringend=True)
        else:
            print("Controller-Teil Consumer Control weg -- alles auf neutral", flush=True)

    print(startzeile(waechter), flush=True)
    # Monotonic clock for everything time-related: time.time() jumps on time sync.
    # (If it jumped back, the original correspondingly stopped trying to
    # connect for that long.)
    letzter_versuch = None
    try:
        while not ende[0]:
            if len(geraete) < 2 and (letzter_versuch is None
                                     or time.monotonic() - letzter_versuch > 1.0):
                letzter_versuch = time.monotonic()
                verbinden()
            if not geraete:
                time.sleep(0.2)
                continue
            try:
                bereit, _, _ = select.select(list(geraete), [], [],
                                             select_frist(waechter, time.monotonic()))
            except (OSError, ValueError) as e:
                # Should never happen. The original then spun in a loop
                # without pause, and the pad held the last value. Now:
                # all neutral, devices closed, reconnect later.
                print("Fehler beim Warten auf den Controller (%s)" % e, flush=True)
                for fd in list(geraete):
                    verloren(fd)
                continue
            for fd in bereit:
                try:
                    daten = os.read(fd, 24 * 64)
                except BlockingIOError:
                    continue
                except OSError:
                    verloren(fd)        # ENODEV, EIO ...: all neutral immediately
                    continue
                if not daten:
                    verloren(fd)
                    continue
                stapel_verarbeiten(daten, fd, geraete.get(fd), waechter, pad,
                                   time.monotonic())
            # After EVERY pass, even if select() merely timed out.
            waechter_pruefen(waechter, pad, time.monotonic())
            lsto_schritt(lsto, time.monotonic())
    finally:
        # FIRST neutral and pad removed, THEN release the controller. The other
        # way round there would be a moment in which the controller is free but
        # the pad still holds the last value.
        pad.schliessen()               # sets everything neutral first
        for fd in list(geraete):
            try:
                os.close(fd)
            except OSError:
                pass
        print("Uebersetzer beendet, Pad abgemeldet. Waechter %d-mal ausgeloest."
              % waechter.ausloesungen, flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except PermissionError:
        print("Kein Zugriff auf /dev/uinput. Starten mit:")
        print("   sg input -c 'python3 %s'" % os.path.abspath(sys.argv[0]))
        sys.exit(1)
