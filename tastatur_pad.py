#!/usr/bin/env python3
"""Virtual gamepad driven with the keyboard.

Creates a device through the kernel (uinput) that identifies itself as an
Xbox 360 pad. Cockpit sees an ordinary gamepad and applies its existing
button mapping unchanged -- nothing has to be changed in Cockpit. After a
Cockpit update, check the joystick mapping and what reaches the vehicle
again before arming (see the README).

WHY THIS WORKS
  In the AppImage, Cockpit reads gamepads through SDL in the main process,
  not through the browser (log: "SDL loaded successfully, using SDL for
  controllers"). SDL reads /dev/input/event* directly from the kernel, so the
  window focus does not matter: node-sdl creates no SDL window, so SDL does
  not drop any events. This driving window may have the keyboard focus while
  Cockpit stays visible next to it and still receives the axes.

MEASURED ON 2026-10-20 ON THE AUTHOR'S SETUP (Cockpit 1.18.4, SDL 2.32.8):
  The device is opened as a CONTROLLER; the axes arrive as
  leftStickX, leftStickY, rightStickX, rightStickY, leftTrigger, rightTrigger.
  Cockpit does not know 045e:028e -> model "Unknown" -> axes 1:1.
  Measured chain (sent -> MANUAL_CONTROL):
    W 100% -> axis_x +1000 | S 60% -> -600  | D 60%  -> axis_y +600
    A 30%  -> axis_y  -300 | E 30% -> +300  | Q 100% -> axis_r -1000
    R 60%  -> axis_z   800 | F 100% -> 0    | released -> 500 (hover)
  The driving keys were checked again with Cockpit 1.19.0 on 2026-11-10,
  with the previous version of this script (same driving loop). This version
  was land-tested with Cockpit 1.19.0 on 2026-11-19 (ROV disarmed): driving
  keys, camera tilt and centre, lights.

REQUIREMENTS
  Access to /dev/uinput, set up with the udev rule 99-uinput.rules (see the
  README) and membership in the group "input". Reboot once after the setup;
  if only the group is missing, this works without logging in again:
      sg input -c 'python3 tastatur_pad.py'

USAGE
  tastatur_pad.py             open the driving window
  tastatur_pad.py --info      only check the requirements
  tastatur_pad.py --test      create the device, show its nodes, remove it
  tastatur_pad.py --test --sweep   additionally sweep one axis slowly
                              WARNING: moves the ROV if it is armed.

The texts shown in the window are in German.
"""
import ctypes
import fcntl
import math
import os
import signal
import struct
import sys
import time

# ------------------------------------------------------------------ constants
EV_SYN, EV_KEY, EV_ABS = 0x00, 0x01, 0x03
SYN_REPORT = 0
ABS_X, ABS_Y, ABS_Z = 0x00, 0x01, 0x02
ABS_RX, ABS_RY, ABS_RZ = 0x03, 0x04, 0x05
ABS_HAT0X, ABS_HAT0Y = 0x10, 0x11

# Button order as in the real xpad driver. 0x132 and 0x135 are skipped,
# exactly as there -- otherwise the numbering assigned by joydev shifts, and
# SDL maps the wrong buttons.
# CAREFUL, the Linux names are misleading:
#   BTN_NORTH 0x133 is the X button -> button 2 in Cockpit
#   BTN_WEST  0x134 is the Y button -> button 3 in Cockpit
BTN_SOUTH, BTN_EAST, BTN_NORTH, BTN_WEST = 0x130, 0x131, 0x133, 0x134
BTN_TL, BTN_TR = 0x136, 0x137
BTN_SELECT, BTN_START, BTN_MODE = 0x13A, 0x13B, 0x13C
BTN_THUMBL, BTN_THUMBR = 0x13D, 0x13E
TASTEN = [BTN_SOUTH, BTN_EAST, BTN_NORTH, BTN_WEST, BTN_TL, BTN_TR,
          BTN_SELECT, BTN_START, BTN_MODE, BTN_THUMBL, BTN_THUMBR]

UI_BASE = ord('U')


def _iow(nr, size):
    return (1 << 30) | (size << 16) | (UI_BASE << 8) | nr


def _io(nr):
    return (UI_BASE << 8) | nr


class InputId(ctypes.Structure):
    _fields_ = [("bustype", ctypes.c_uint16), ("vendor", ctypes.c_uint16),
                ("product", ctypes.c_uint16), ("version", ctypes.c_uint16)]


class UinputSetup(ctypes.Structure):
    _fields_ = [("id", InputId), ("name", ctypes.c_char * 80),
                ("ff_effects_max", ctypes.c_uint32)]


class AbsInfo(ctypes.Structure):
    _fields_ = [("value", ctypes.c_int32), ("minimum", ctypes.c_int32),
                ("maximum", ctypes.c_int32), ("fuzz", ctypes.c_int32),
                ("flat", ctypes.c_int32), ("resolution", ctypes.c_int32)]


class UinputAbsSetup(ctypes.Structure):
    _fields_ = [("code", ctypes.c_uint16), ("absinfo", AbsInfo)]


UI_SET_EVBIT = _iow(100, 4)
UI_SET_KEYBIT = _iow(101, 4)
UI_SET_ABSBIT = _iow(103, 4)
UI_DEV_SETUP = _iow(3, ctypes.sizeof(UinputSetup))
UI_ABS_SETUP = _iow(4, ctypes.sizeof(UinputAbsSetup))
UI_DEV_CREATE = _io(1)
UI_DEV_DESTROY = _io(2)

# Axes of the real pad: stick -32768..32767, trigger 0..255, d-pad -1..1
ACHSEN = [
    (ABS_X, -32768, 32767, 128), (ABS_Y, -32768, 32767, 128),
    (ABS_Z, 0, 255, 0),
    (ABS_RX, -32768, 32767, 128), (ABS_RY, -32768, 32767, 128),
    (ABS_RZ, 0, 255, 0),
    (ABS_HAT0X, -1, 1, 0), (ABS_HAT0Y, -1, 1, 0),
]
NAME = b"Microsoft X-Box 360 pad"


class PadBelegt(RuntimeError):
    """Another program already holds the virtual Xbox pad."""


# Shared lock for ALL programs that create a virtual Xbox pad (keyboard
# control and controller_bruecke.py). Two pads at the same time are
# dangerous: Cockpit takes the values of the pad that reported last, the
# driving commands jump between both, and a held gripper button turns into
# on-off tapping. Found in a review on 2026-10-23.
# The kernel releases the flock when the process ends, even on kill -9.
SPERRDATEI = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "rov_xbox_pad.lock")


def _pad_sperre():
    f = open(SPERRDATEI, "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.seek(0)
        wer = f.read().strip() or "ein anderes Programm"
        f.close()
        raise PadBelegt(wer)
    f.seek(0)
    f.truncate()
    f.write("%s (PID %d)" % (os.path.basename(sys.argv[0]) or "python", os.getpid()))
    f.flush()
    return f


class VirtuellesPad:
    """A virtual Xbox 360 pad. Cleans up completely when it is closed."""

    def __init__(self):
        self.offen = False
        self._sperre = _pad_sperre()      # raises PadBelegt
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_ABS)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_SYN)
        for t in TASTEN:
            fcntl.ioctl(self.fd, UI_SET_KEYBIT, t)
        for code, lo, hi, flat in ACHSEN:
            fcntl.ioctl(self.fd, UI_SET_ABSBIT, code)
            a = UinputAbsSetup()
            a.code = code
            a.absinfo = AbsInfo(0, lo, hi, 0, flat, 0)
            fcntl.ioctl(self.fd, UI_ABS_SETUP, a)
        s = UinputSetup()
        # Bus, vendor and product must match so that SDL finds the device in
        # its database and opens it as a CONTROLLER -- then it reorders the
        # axes to leftStickX/Y, rightStickX/Y, which is what Cockpit expects.
        # The version does not matter: the bundled libSDL2 2.32.8 knows seven
        # versions of 045e:028e, and all seven mappings are identical.
        s.id = InputId(0x03, 0x045E, 0x028E, 0x0104)
        s.name = NAME
        s.ff_effects_max = 0
        fcntl.ioctl(self.fd, UI_DEV_SETUP, s)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        self.offen = True
        self.warte_auf_knoten()

    def warte_auf_knoten(self, frist=5.0):
        """Waits until the event node exists AND is readable.

        Cockpit does not run in the group "input"; it may only read the node
        through the ACL that logind sets with the uaccess rule. If SDL queries
        the device BEFORE the ACL is in place, it gets EACCES, skips the
        device and does not try again -- the pad then never shows up in
        Cockpit, without any error message. Hence the wait here.
        """
        ende = time.time() + frist
        while time.time() < ende:
            ev = [k for k in self.knoten() if "/event" in k]
            if ev and all(os.access(k, os.R_OK) for k in ev):
                time.sleep(0.05)
                return True
            time.sleep(0.05)
        return False

    def _ereignis(self, typ, code, wert):
        if not self.offen:
            return
        os.write(self.fd, struct.pack("@llHHi", 0, 0, typ, code, int(wert)))

    def setze(self, achsen=None, tasten=None):
        for code, wert in (achsen or {}).items():
            self._ereignis(EV_ABS, code, wert)
        for code, wert in (tasten or {}).items():
            self._ereignis(EV_KEY, code, 1 if wert else 0)
        self._ereignis(EV_SYN, SYN_REPORT, 0)

    def alles_neutral(self):
        """All axes to the centre, all buttons released. Runs at every exit
        and on every incident -- the ROV must not keep moving."""
        a = {}
        for code, lo, hi, _ in ACHSEN:
            a[code] = 0 if lo < 0 else lo
        self.setze(a, {t: 0 for t in TASTEN})

    def schliessen(self):
        if not getattr(self, "offen", False):
            return
        try:
            self.alles_neutral()
            time.sleep(0.1)      # the neutral state must go OUT before the device goes
            self.offen = False
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        except OSError:
            pass
        finally:
            self.offen = False
            try:
                os.close(self.fd)
            except OSError:
                pass
            sperre = getattr(self, "_sperre", None)
            if sperre:
                sperre.close()            # releases the flock
                self._sperre = None

    def knoten(self):
        """Which /dev/input nodes belong to us? (diagnostics only)"""
        treffer = []
        for d in sorted(os.listdir("/sys/class/input")):
            if not (d.startswith("event") or d.startswith("js")):
                continue
            try:
                with open("/sys/class/input/%s/device/name" % d) as f:
                    if f.read().strip() == NAME.decode():
                        treffer.append("/dev/input/" + d)
            except OSError:
                pass
        return treffer


# -------------------------------------------------------------- vehicle logic
VOLL = 32767

# Key -> (axis, direction). Driving works like with two sticks:
#   left stick  = sideways / forward-backward
#   right stick = yaw / up-down
BELEGUNG = {
    "w": (ABS_Y, -1), "s": (ABS_Y, +1),      # Y is inverted, as on the pad
    "a": (ABS_X, -1), "d": (ABS_X, +1),
    "q": (ABS_RX, -1), "e": (ABS_RX, +1),
    "r": (ABS_RY, -1), "f": (ABS_RY, +1),
}

# Keys that are passed through as gamepad buttons.
# The number in the comment is the button as Cockpit counts it.
KNOEPFE = {
    "Return": BTN_START,       # 9  -- Arm in the Cockpit mapping used here
    "BackSpace": BTN_SELECT,   # 8  -- Disarm
    # Modes. CAREFUL on land: "2" is DEPTH HOLD, "3" is STABILIZE. Both
    # controllers run the vertical thrusters up because they chase a set
    # point that they never reach in air -- WITHOUT any key being pressed.
    # On land only "1" (MANUAL) may be pressed. Unfortunately these keys sit
    # right above Q/W/E, so be careful.
    "1": BTN_EAST,             # 1  MANUAL
    "2": BTN_NORTH,            # 2  DEPTH HOLD
    "3": BTN_WEST,             # 3  STABILIZE
    # GRIPPER (Newton Subsea Gripper R1, on this ROV on SERVO11 = actuator 3).
    # The Newton firmware evaluates the pulse width like this:
    #     above 1530 us = OPEN   below 1470 us = CLOSE
    #     1470 to 1530 = stop
    # Cockpit: button 4 = "Actuator 3 min momentary" = 1100 = CLOSE
    #          button 5 = "Actuator 3 max momentary" = 1900 = OPEN
    # Confirmed on the device on 2026-10-21 (the first labelling had it the
    # wrong way round).
    # "momentary" means dead man's switch: the output returns to the centre
    # by itself on release, and the motor stops.
    "o": BTN_TR,               # 5  gripper OPEN  (1900)
    "z": BTN_TL,               # 4  gripper CLOSE (1100)
    # Camera to the centre (pressing the left stick = button 10 = "Mount
    # center", on the ROV BTN7 = mount_center; the same as with the Bluetooth
    # controller). All three keys are on the same button: holding two and
    # releasing one releases button 10. Harmless -- ArduSub applies "Mount
    # center" with every message while it is held, and it only moves the
    # camera.
    "Home": BTN_THUMBL,        # 10 camera centre (Home key, "Pos1" on German keyboards)
    "KP_5": BTN_THUMBL,        # 10 keypad 5 (NumLock on)
    "KP_Begin": BTN_THUMBL,    # 10 keypad 5 (NumLock off)
}
GREIFER = {BTN_TR: "OEFFNET", BTN_TL: "SCHLIESST"}

# Minimum pause between two gripper actions, in seconds.
# Deliberately set to 0 (= off) on 2026-10-22.
# To bring it back, enter e.g. 1.2 here and change nothing else.
#
# What it was for: the Newton detects the end stop by its current and then
# BRAKES the motor. Every return to neutral clears this lock again, though
# (in the device firmware the check "direction != NONE" is commented out).
# Repeated short tapping therefore drives the motor into the end stop with
# full stall current every time.
# So the rule still applies, the program just no longer enforces it:
#     HOLD YES, TAP NO.
# The run-time display in the window stays and warns after 3 seconds.
GREIFER_PAUSE = 0.0
# D-pad: lights (left/right) and gain (up/down).
# CAREFUL: arrow up/down changes ArduSub's OWN gain. After every start of
# ArduSub (not of this program) it is at 100 % (JS_GAIN_DEFAULT 1.0 on this
# vehicle, read on 2026-11-12); arrow down lowers it in 25 % steps down to 25 %. It acts in addition to the speed
# level F1/F2/F3 - check where it is before a test on land.
HAT = {"Left": (ABS_HAT0X, -1), "Right": (ABS_HAT0X, +1),
       "Up": (ABS_HAT0Y, -1), "Down": (ABS_HAT0Y, +1)}
# Tilt the camera, only while held. On the Xbox pad these are the triggers:
# LT = ABS_Z = Cockpit button 6 = "Mount tilt down" (on the ROV BTN0 = tilt_down),
# RT = ABS_RZ = Cockpit button 7 = "Mount tilt up" (on the ROV BTN15 = tilt_up).
# The translator for the Bluetooth controller passes LT/RT on in the same way.
# Both directions at once cancel out (as with the d-pad).
KAMERA = {"Page_Up": +1, "KP_8": +1, "KP_Up": +1,          # up
          "Page_Down": -1, "KP_2": -1, "KP_Down": -1}      # down
KAMERA_ACHSE = {+1: ABS_RZ, -1: ABS_Z}
TRIGGER_VOLL = 255

STUFEN = {"F1": 0.30, "F2": 0.60, "F3": 1.00}

# ---------------------------------------------------------------------------
# KEY TABLE SHOWN IN THE WINDOW
#
# A row is (keys, label, effect, note[, warn]).
# `keys` are the key names exactly as they appear above in BELEGUNG / KNOEPFE /
# HAT / KAMERA / STUFEN. That is why tabelle_pruefen() can check whether the
# table and the mapping have drifted apart -- "--info" then says so.
# If `keys` is None, the row is a sub-heading.
TABELLE = [
    (None, None, "Fahren", "gehalten = Fahrbefehl, 1,5 s bis Vollausschlag"),
    (["w", "s"], "W / S", "vorwärts / rückwärts", ""),
    (["a", "d"], "A / D", "seitwärts links / rechts", ""),
    (["q", "e"], "Q / E", "drehen links / rechts", ""),
    (["r", "f"], "R / F", "steigen / sinken", ""),

    (None, None, "Stoppen und Fahrstufe", ""),
    (["space"], "Leertaste", "NOT-AUS: alle Achsen sofort auf null",
     "löst auch gehaltene Tasten"),
    (["F1", "F2", "F3"], "F1 / F2 / F3", "Fahrstufe 30 / 60 / 100 %",
     "Start immer auf 30 %"),

    (None, None, "Fahrzeug", ""),
    (["Return"], "Enter", "Arm – Motoren werden scharf", "Gamepad-Knopf 9"),
    (["BackSpace"], "Rücktaste", "Disarm", "Gamepad-Knopf 8"),

    (None, None, "Greifer (Newton R1) – nur solange gehalten", ""),
    (["o"], "O", "Greifer öffnen", "1900 µs, Knopf 5"),
    (["z"], "Z", "Greifer schließen", "1100 µs, Knopf 4"),

    (None, None, "Licht und Verstärkung", "Cockpit-Standardbelegung"),
    (["Left", "Right"], "← / →", "Licht dunkler / heller", ""),
    (["Up", "Down"], "↑ / ↓", "ArduSub-Verstärkung hoch / runter",
     "Start 100 %, je 25 % – wirkt auf ALLE Achsen"),

    (None, None, "Kamera", "neigt nur, solange gehalten"),
    (["Page_Up", "Page_Down", "KP_8", "KP_Up", "KP_2", "KP_Down"],
     "Bild↑ / Bild↓", "Kamera nach oben / unten neigen",
     "auch Ziffernblock 8 / 2"),
    (["Home", "KP_5", "KP_Begin"], "Pos1", "Kamera in die Mitte",
     "auch Ziffernblock 5"),
]

MODI = [
    (None, None, "Fahrmodus", "umschalten geht auch disarmiert"),
    (["1"], "1", "MANUAL", "an Land der einzige erlaubte Modus"),
    (["2"], "2", "DEPTH HOLD", "NUR im Wasser", True),
    (["3"], "3", "STABILIZE", "NUR im Wasser", True),
]

MODUS_WARNUNG = (
    "An Land nur Modus 1. DEPTH HOLD und STABILIZE regeln auf einen Sollwert, "
    "den sie an Luft nie erreichen: die senkrechten Motoren laufen dann von "
    "selbst hoch, ohne dass eine Taste gedrückt wird. Die Tasten 2 und 3 "
    "liegen direkt über Q/W/E – leicht verwechselt."
)

STIL = """
.kappe   { font-family: monospace; font-weight: bold;
           padding: 1px 7px; border-radius: 4px;
           background-color: alpha(currentColor, 0.14); }
.gruppe  { font-weight: bold; }
.hinweis { opacity: 0.62; }
.warnung { font-weight: bold; }
.rahmen  { padding: 9px; border-radius: 6px;
           background-color: alpha(currentColor, 0.08); }
progressbar > trough { min-height: 16px; border-radius: 3px; }
progressbar > trough > progress { min-height: 16px; border-radius: 3px; }
progressbar.gruen > trough > progress { background-color: #26a269; }
progressbar.orange > trough > progress { background-color: #e66100; }
progressbar.rot > trough > progress { background-color: #c01c28; }
"""


def tabelle_pruefen():
    """Does the table shown in the window match the real key mapping?

    Returns (mapped_but_not_shown, shown_but_not_mapped, broken_rows,
    on_the_wrong_button) -- the last list holds key names and "Kamera" if the
    camera keys are wired the wrong way. A table that promises something
    wrong is worse than no table.
    """
    echt = set(BELEGUNG) | set(KNOEPFE) | set(HAT) | set(KAMERA) | set(STUFEN) | {"space"}
    gezeigt = set()
    for eintrag in TABELLE + MODI:
        if eintrag[0]:
            gezeigt.update(eintrag[0])
    # Rows with a wrong number of fields would only show up in tabelle_bauen()
    # -- AFTER the pad has been created, i.e. without a window.
    kaputt = [e[1] or e[2] for e in TABELLE + MODI if not 4 <= len(e) <= 5]
    # Key names alone are not enough: if O and Z were swapped, the names would
    # still match and the table would promise the wrong thing. So check the
    # assignment itself. BTN_* are large numbers -- compare with !=, "is not"
    # would be unreliable above the small-integer cache.
    soll = {"o": BTN_TR, "z": BTN_TL, "Return": BTN_START,
            "BackSpace": BTN_SELECT, "1": BTN_EAST, "2": BTN_NORTH, "3": BTN_WEST,
            "Home": BTN_THUMBL}
    verdreht = sorted(k for k, b in soll.items() if KNOEPFE.get(k) != b)
    # Camera: up must be on RT (ABS_RZ, button 7), down on LT (ABS_Z, button 6),
    # for all six keys (keypad with NumLock on and off).
    kamera_soll = {"Page_Up": +1, "KP_8": +1, "KP_Up": +1,
                   "Page_Down": -1, "KP_2": -1, "KP_Down": -1}
    if KAMERA != kamera_soll or KAMERA_ACHSE != {+1: ABS_RZ, -1: ABS_Z}:
        verdreht.append("Kamera")
    return sorted(echt - gezeigt), sorted(gezeigt - echt), kaputt, verdreht


def tabelle_bauen(Gtk):
    """Grid with the key mapping and the driving modes for the driving window."""
    aussen = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
    gitter = Gtk.Grid(column_spacing=16, row_spacing=4)
    r = 0
    for eintrag in TABELLE + MODI:
        tasten, aufschrift, wirkung, hinweis = eintrag[:4]
        warnen = len(eintrag) > 4 and eintrag[4]
        if tasten is None:                      # sub-heading
            if r:
                gitter.attach(Gtk.Label(label=""), 0, r, 3, 1)
                r += 1
            k = Gtk.Label(label=wirkung)
            k.set_xalign(0)
            k.add_css_class("gruppe")
            gitter.attach(k, 0, r, 2, 1)
            if hinweis:
                h = Gtk.Label(label=hinweis)
                h.set_xalign(0)
                h.add_css_class("hinweis")
                gitter.attach(h, 2, r, 1, 1)
            r += 1
            continue
        kappe = Gtk.Label(label=aufschrift)
        kappe.add_css_class("kappe")
        kappe.set_halign(Gtk.Align.START)
        gitter.attach(kappe, 0, r, 1, 1)
        w = Gtk.Label(label=wirkung)
        w.set_xalign(0)
        if warnen:
            w.add_css_class("warnung")
        gitter.attach(w, 1, r, 1, 1)
        if hinweis:
            h = Gtk.Label(label=hinweis)
            h.set_xalign(0)
            h.add_css_class("hinweis")
            gitter.attach(h, 2, r, 1, 1)
        r += 1
    aussen.append(gitter)
    warn = Gtk.Label(label=MODUS_WARNUNG)
    warn.set_xalign(0)
    warn.set_wrap(True)
    warn.set_max_width_chars(74)
    warn.add_css_class("rahmen")
    aussen.append(warn)
    return aussen

# ABOUT THE DEAD ZONE (as of 2026-10-21):
# Cockpit rescales every axis value:  (|v| - t) / (1 - t).  It was set to
# axis 0 (sideways) 0.18 | 1 (forward/backward) 0.06 | 2 (yaw) 0.08 |
# 3 (up/down) 0.06 -- calibrated for the real stick, which drifts at the centre.
#
# IMPORTANT, because it is easily misleading: the dead zone acts ONLY on the
# way to the vehicle. `calibratedState` only goes into the MAVLink callbacks
# (controller.ts:275). The getter `Joystick.state`, on the other hand, builds
# the axes from `gamepad.axes` (types/joystick.ts:69) -- i.e. RAW. So ALL
# displays in Cockpit, including the bars on the joystick page, show the
# uncalibrated value. The dead zone is therefore not visible in Cockpit at
# all, only measurable at the vehicle. Reading `state.axes` shows
# 0.600 -> 0.600 and suggests that the dead zone has no effect. It does.
#
# On the author's setup the dead zone was switched OFF in Cockpit's joystick
# calibration on 2026-10-21 (model "Unknown"; this program does not change
# it). Stored locally and written up to the ROV, it survives a Cockpit restart. Since then the speed levels
# arrive at the ROV exactly as 300 / 600 / 1000, rest 0/0/500/0 -- measured
# again.
# CAREFUL: the calibration belongs to the model "Unknown" and is shared with
# the REAL gamepad. Its centre drift now passes through unfiltered.
# To get it back for the stick but not for the keyboard: give the virtual
# pad an ID that Cockpit knows (e.g. 045e:0b12); it then gets its own
# calibration.

TAKT = 0.02          # 50 Hz
RAMPE_AUF = 1.5      # seconds from 0 to full deflection
RAMPE_AB = 0.3       # towards the centre always fast - stopping must act at once

# Deliberately the same for ALL axes. Axes with different speeds become
# unpredictable exactly when you need them most.


class Anzeige:
    """Driving display in the window: speed level and focus, four axis bars,
    gripper. DISPLAY ONLY, no control logic. An error here must never disturb
    driving: zeige() catches everything and reports it once on stderr."""

    ACHSEN = (ABS_Y, ABS_X, ABS_RX, ABS_RY)
    NAMEN = {ABS_Y: "vor / zurück", ABS_X: "seitwärts", ABS_RX: "drehen", ABS_RY: "auf / ab"}
    GREIFER_TEXT = {BTN_TR: "ÖFFNET", BTN_TL: "SCHLIESST"}

    def __init__(self, Gtk, GLib):
        self.GLib = GLib
        self.fehler_gemeldet = False
        # Derive the keys at the bar ends directly from BELEGUNG (left =
        # direction -1), so that display and effect never drift apart.
        self.enden = {a: ["", ""] for a in self.ACHSEN}
        for taste, (achse, richtung) in BELEGUNG.items():
            if achse in self.enden:
                self.enden[achse][0 if richtung < 0 else 1] = taste.upper()
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.status = Gtk.Label()
        self.status.set_xalign(0)
        self.status.set_wrap(True)
        self.box.append(self.status)
        gitter = Gtk.Grid(column_spacing=8, row_spacing=7)
        self.zeilen = {}
        for r, achse in enumerate(self.ACHSEN):
            name = Gtk.Label(label=self.NAMEN[achse])
            name.set_xalign(0)
            name.set_width_chars(13)
            name.add_css_class("gruppe")
            tl = Gtk.Label(label=self.enden[achse][0])
            tl.add_css_class("kappe")
            links = Gtk.ProgressBar()
            links.set_inverted(True)
            links.set_hexpand(True)
            links.set_valign(Gtk.Align.CENTER)
            mitte = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
            rechts = Gtk.ProgressBar()
            rechts.set_hexpand(True)
            rechts.set_valign(Gtk.Align.CENTER)
            tr = Gtk.Label(label=self.enden[achse][1])
            tr.add_css_class("kappe")
            wert = Gtk.Label(label="+0 %")
            wert.set_width_chars(6)
            wert.set_xalign(1)
            wert.add_css_class("monospace")
            for spalte, w in enumerate((name, tl, links, mitte, rechts, tr, wert)):
                gitter.attach(w, spalte, r, 1, 1)
            self.zeilen[achse] = {"links": links, "rechts": rechts, "wert": wert, "klasse": [None, None]}
        self.box.append(gitter)
        self.greifer = Gtk.Label()
        self.greifer.set_xalign(0)
        self.greifer.set_wrap(True)
        self.box.append(self.greifer)

    @staticmethod
    def farbe(betrag):
        return "gruen" if betrag < 0.45 else ("orange" if betrag < 0.85 else "rot")

    def _balken(self, pb, wert, idx, z):
        pb.set_fraction(max(0.0, min(1.0, wert)))
        k = self.farbe(wert) if wert > 0.001 else None
        if k != z["klasse"][idx]:
            if z["klasse"][idx]:
                pb.remove_css_class(z["klasse"][idx])
            if k:
                pb.add_css_class(k)
            z["klasse"][idx] = k

    def zeige(self, stufe, aktiv, gesperrt, ist, greifer_markup, panne=None):
        try:
            if panne is not None:
                self.status.set_markup(
                    "<span foreground='#c01c28' size='large'><b>ABGEBROCHEN:</b></span> %s\n"
                    "Das Pad ist abgemeldet, der ROV bekommt nichts mehr. "
                    "Fenster schließen und neu starten." % self.GLib.markup_escape_text(repr(panne)))
                self.greifer.set_markup("")
                return
            teile = []
            for taste, wert in sorted(STUFEN.items(), key=lambda kv: kv[1]):
                text = " %s %d %% " % (taste, round(wert * 100))
                if abs(stufe - wert) < 1e-6:
                    teile.append("<span background='#1c71d8' foreground='#ffffff'><b>%s</b></span>" % text)
                else:
                    teile.append("<span alpha='45%%'>%s</span>" % text)
            if aktiv:
                fokus = "<span background='#26a269' foreground='#ffffff'><b> AKTIV </b></span>"
            else:
                fokus = ("<span background='#e66100' foreground='#ffffff'><b> PAUSE </b></span>"
                         "  <b>Fenster hat keinen Fokus – alle Achsen stehen</b>")
            extra = ""
            if gesperrt:
                extra = "    <span alpha='70%%'>%d Taste(n) stillgelegt bis zum Loslassen</span>" % gesperrt
            self.status.set_markup("<b>Fahrstufe</b>  %s      %s%s\n<span alpha='60%%'>Leertaste = NOT-AUS</span>"
                                   % ("  ".join(teile), fokus, extra))
            for achse in self.ACHSEN:
                v = max(-1.0, min(1.0, ist.get(achse, 0.0)))
                z = self.zeilen[achse]
                self._balken(z["links"], -v if v < 0 else 0.0, 0, z)
                self._balken(z["rechts"], v if v > 0 else 0.0, 1, z)
                z["wert"].set_label("%+d %%" % round(v * 100))
            self.greifer.set_markup(greifer_markup)
        except Exception as fehler:
            if not self.fehler_gemeldet:
                self.fehler_gemeldet = True
                sys.stderr.write("Anzeigefehler (Fahren laeuft weiter): %r\n" % (fehler,))


def greifer_markup(gedrueckt, greifer_seit, greifer_ende, greifer_blockiert, greifer_grund, jetzt):
    """Gripper line as Pango markup - the same rules as the old text display
    (3 s warning, pause, rejected presses). A pure function, so that it can be
    tested without a window."""
    zeile = ("<b>Greifer</b>   <span alpha='60%'>steht   ·   O = auf, Z = zu   ·   "
             "halten ja, klopfen nein</span>")
    for keycode, eintrag in gedrueckt.items():
        if eintrag[0] == "knopf" and eintrag[1] in GREIFER:
            dauer = jetzt - greifer_seit.get(keycode, jetzt)
            farbe = "#c01c28" if dauer > 3.0 else "#e66100"
            zeile = ("<b>Greifer</b>   <span foreground='%s'><b>%s</b>  seit %.1f s</span>"
                     % (farbe, Anzeige.GREIFER_TEXT.get(eintrag[1], "?"), dauer))
            if dauer > 3.0:
                zeile += "   <span foreground='#c01c28'><b>LANGE GENUG – LOSLASSEN</b></span>"
    rest = greifer_ende + GREIFER_PAUSE - jetzt
    if GREIFER_PAUSE > 0 and rest > 0:
        zeile += "      [Pause %.1f s – nicht klopfen]" % rest
    elif jetzt - greifer_blockiert < 1.5:
        zeile += ("      <span foreground='#c01c28'>[abgewiesen: andere Greiferrichtung läuft noch]</span>"
                  if greifer_grund == "beide" else
                  "      <span foreground='#c01c28'>[abgewiesen: zu schnell hintereinander]</span>")
    return zeile


def test_lauf(sweep=False):
    pad = VirtuellesPad()
    try:
        print("Geraet angelegt. Knoten:")
        for k in pad.knoten():
            print("    %-20s lesbar: %s" % (k, os.access(k, os.R_OK)))
        if not pad.knoten():
            print("    KEINE -- udev hat nichts angelegt")
        if sweep:
            print("\nACHTUNG: faehrt die Seitwaertsachse 10 s lang auf +-30 %.")
            print("Wenn der ROV armiert ist, BEWEGT ER SICH. Strg-C bricht ab.")
            t0 = time.time()
            while time.time() - t0 < 10:
                pad.setze({ABS_X: int(0.30 * VOLL * math.sin((time.time() - t0) * 1.2))})
                time.sleep(0.02)
        print("\nRaeume auf.")
    finally:
        pad.schliessen()
    print("Geraet entfernt.")


def info():
    import grp
    print("/dev/uinput:", end=" ")
    try:
        st = os.stat("/dev/uinput")
        print("Modus %o, Gruppe %s" % (st.st_mode & 0o777, grp.getgrgid(st.st_gid).gr_name))
    except OSError as e:
        print("fehlt:", e)
    print("eigene Gruppen:", ", ".join(sorted(grp.getgrgid(g).gr_name for g in os.getgroups())))
    try:
        fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        os.close(fd)
        print("Zugriff auf /dev/uinput: JA")
    except PermissionError:
        print("Zugriff auf /dev/uinput: NEIN -> neu anmelden, oder")
        print("   sg input -c 'python3 %s'" % sys.argv[0])
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        print("GTK4: vorhanden")
    except Exception as e:
        print("GTK4 fehlt:", e)
    fehlt, zuviel, kaputt, verdreht = tabelle_pruefen()
    if fehlt or zuviel or kaputt or verdreht:
        print("Anzeigetabelle WEICHT AB von der Belegung:")
        if fehlt:
            print("   belegt, aber nicht angezeigt:", ", ".join(fehlt))
        if zuviel:
            print("   angezeigt, aber nicht belegt:", ", ".join(zuviel))
        if kaputt:
            print("   Tabellenzeile mit falscher Feldzahl:", ", ".join(map(str, kaputt)))
        if verdreht:
            print("   TASTE AUF FALSCHEM KNOPF:", ", ".join(verdreht))
            print("   (O muss auf BTN_TR = Knopf 5 = auf, Z auf BTN_TL = Knopf 4 = zu,")
            print("    Pos1 auf BTN_THUMBL = Knopf 10 = Kamera Mitte,")
            print("    Bild hoch / Ziffernblock 8 auf RT = Knopf 7, Bild runter / 2 auf LT = Knopf 6)")
    else:
        anzahl = len(set(BELEGUNG) | set(KNOEPFE) | set(HAT) | set(KAMERA) | set(STUFEN)) + 1
        print("Anzeigetabelle deckt sich mit der Belegung (%d Tasten)" % anzahl)


def fahrfenster():
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk, GLib, Gdk

    zustand = {"pad": None, "stufe": 0.30, "aktiv": True, "panne": None}
    # Start deliberately at the LOWEST level. Whoever forgets F1 would
    # otherwise drive with twice what they expect.
    # Key -> what it does. Keyed by the HARDWARE code, not by the name:
    # otherwise a button gets stuck if Shift is added between press and
    # release ("1" is then called "exclam").
    gedrueckt = {}
    # Keys that are disabled until they have really been released once.
    # Needed because key repeat keeps delivering new "pressed" events without
    # a "released" in between -- without this lock a held key re-registers
    # itself right after an emergency stop or a focus loss, and the ROV
    # drives on by itself.
    gesperrt = set()
    ist = {ABS_X: 0.0, ABS_Y: 0.0, ABS_RX: 0.0, ABS_RY: 0.0}
    # When was a gripper key pressed? The Newton gripper is a MOTOR, not a
    # positioning servo. At the end stop it keeps running and stalls.
    # ArduSub has neither a time nor a current limit for it, so we show the
    # run time, so that nobody pushes against the end stop for minutes.
    greifer_seit = {}
    greifer_ende = [0.0]      # when it was last released
    greifer_blockiert = [0.0] # when a key press was last rejected
    greifer_grund = [""]      # why: "beide" (both directions) or "pause"

    def was_tut(name):
        k = name.lower() if len(name) == 1 else name
        if k in BELEGUNG:
            return ("achse",) + BELEGUNG[k]
        if k in KNOEPFE:
            return ("knopf", KNOEPFE[k])
        if name in HAT:
            return ("hat",) + HAT[name]
        if name in KAMERA:
            return ("kamera", KAMERA[name])
        return None

    def hat_neu():
        """Rebuild the d-pad from all directions that are still held, so that
        releasing ONE direction does not also clear the opposite one."""
        w = {ABS_HAT0X: 0, ABS_HAT0Y: 0}
        for eintrag in gedrueckt.values():
            if eintrag[0] == "hat":
                w[eintrag[1]] += eintrag[2]
        if zustand["pad"]:
            zustand["pad"].setze({a: max(-1, min(1, v)) for a, v in w.items()})

    def kamera_neu():
        """Rebuild the triggers from all camera keys that are still held. Up
        and down at the same time cancel out; releasing one key lets the
        other one keep acting."""
        summe = sum(e[1] for e in gedrueckt.values() if e[0] == "kamera")
        richtung = max(-1, min(1, summe))
        if zustand["pad"]:
            zustand["pad"].setze({achse: TRIGGER_VOLL if r == richtung else 0
                                  for r, achse in KAMERA_ACHSE.items()})

    def alles_loslassen():
        """Release buttons, d-pad and triggers, and disable the held keys
        until they have really been released once."""
        gesperrt.update(gedrueckt.keys())
        knoepfe = {e[1]: 0 for e in gedrueckt.values() if e[0] == "knopf"}
        gedrueckt.clear()
        if greifer_seit:                 # gripper was running -> start the lock now
            greifer_ende[0] = time.time()
        greifer_seit.clear()
        if zustand["pad"]:
            zustand["pad"].setze({ABS_HAT0X: 0, ABS_HAT0Y: 0, ABS_Z: 0, ABS_RZ: 0}, knoepfe)

    def not_aus():
        for a in ist:
            ist[a] = 0.0
        alles_loslassen()
        if zustand["pad"]:
            zustand["pad"].alles_neutral()

    def panne(fehler):
        """Every unexpected error ends here: set the device to neutral and
        remove it. If it stayed, Cockpit would keep sending the last values
        written, without limit -- ArduSub's pilot failsafe does NOT kick in,
        because messages keep arriving."""
        zustand["panne"] = fehler
        try:
            if zustand["pad"]:
                zustand["pad"].schliessen()
        except Exception:
            pass
        sys.stderr.write("ABBRUCH, Geraet abgemeldet: %r\n" % (fehler,))
        try:
            zeige()
        except Exception:
            pass

    def tick():
        try:
            if zustand["panne"] or zustand["pad"] is None:
                return False
            soll = {k: 0.0 for k in ist}
            for eintrag in gedrueckt.values():
                if eintrag[0] == "achse":
                    soll[eintrag[1]] += eintrag[2]      # W+S gives exactly 0
            for achse in ist:
                z = max(-1.0, min(1.0, soll[achse]))
                z *= zustand["stufe"] if zustand["aktiv"] else 0.0
                if z * ist[achse] < 0:
                    z = 0.0          # opposite direction: brake to zero first
                rate = TAKT / (RAMPE_AB if abs(z) < abs(ist[achse]) else RAMPE_AUF)
                d = z - ist[achse]
                ist[achse] += max(-rate, min(rate, d)) if abs(d) > rate else d
            zustand["pad"].setze({a: int(round(v * VOLL)) for a, v in ist.items()})
            zeige()
            return True
        except Exception as fehler:
            panne(fehler)
            return False

    def zeige():
        # Display only (the class Anzeige catches its own errors, driving goes on).
        if zustand["panne"]:
            anz.zeige(zustand["stufe"], zustand["aktiv"], len(gesperrt), ist, "",
                      panne=zustand["panne"])
            return
        anz.zeige(zustand["stufe"], zustand["aktiv"], len(gesperrt), ist,
                  greifer_markup(gedrueckt, greifer_seit, greifer_ende[0], greifer_blockiert[0],
                                 greifer_grund[0], time.time()))

    def runter(_c, keyval, keycode, _state):
        try:
            name = Gdk.keyval_name(keyval)
            if name is None:
                return False
            if keycode in gesperrt or keycode in gedrueckt:
                return True                 # key repeat, or disabled
            if name == "space":
                not_aus()
                return True
            if name in STUFEN:
                zustand["stufe"] = STUFEN[name]
                return True
            eintrag = was_tut(name)
            if eintrag is None:
                return False                # let unknown keys through
            if eintrag[0] == "knopf" and eintrag[1] in GREIFER:
                if any(e[0] == "knopf" and e[1] in GREIFER
                       for e in gedrueckt.values()):
                    # Both gripper directions at once: reject AND disable.
                    # Without disabling it, the rejected key becomes active by
                    # itself as soon as the other one is released -- the
                    # gripper then starts moving because of a key that has
                    # been held for a long time and is no longer meant.
                    greifer_blockiert[0] = time.time()
                    greifer_grund[0] = "beide"
                    gesperrt.add(keycode)
                    return True
                rest = GREIFER_PAUSE - (time.time() - greifer_ende[0])
                if GREIFER_PAUSE > 0 and rest > 0:
                    greifer_blockiert[0] = time.time()
                    greifer_grund[0] = "pause"
                    gesperrt.add(keycode)   # disable until it is really released
                    return True             # rejected, send nothing
                greifer_seit[keycode] = time.time()
            gedrueckt[keycode] = eintrag
            if eintrag[0] == "knopf" and zustand["pad"]:
                zustand["pad"].setze(tasten={eintrag[1]: 1})
            elif eintrag[0] == "hat":
                hat_neu()
            elif eintrag[0] == "kamera":
                kamera_neu()
            return True
        except Exception as fehler:
            panne(fehler)
            return True

    def hoch(_c, _keyval, keycode, _state):
        try:
            gesperrt.discard(keycode)
            eintrag = gedrueckt.pop(keycode, None)
            if greifer_seit.pop(keycode, None) is not None:
                greifer_ende[0] = time.time()
            if eintrag is None:
                return False
            if eintrag[0] == "knopf" and zustand["pad"]:
                zustand["pad"].setze(tasten={eintrag[1]: 0})
            elif eintrag[0] == "hat":
                hat_neu()
            elif eintrag[0] == "kamera":
                kamera_neu()
            return True
        except Exception as fehler:
            panne(fehler)
            return True

    def fokus(fenster, _p):
        try:
            zustand["aktiv"] = fenster.is_active()
            if not zustand["aktiv"]:        # dead man's switch: focus lost -> release everything
                alles_loslassen()
        except Exception as fehler:
            panne(fehler)

    def beenden(*_):
        zustand["fenster"] = None
        if zustand.get("takt"):
            GLib.source_remove(zustand["takt"])
            zustand["takt"] = None
        if zustand["pad"]:
            zustand["pad"].schliessen()
            zustand["pad"] = None    # otherwise it points to a dead device
        return False

    anz = Anzeige(Gtk, GLib)
    app = Gtk.Application(application_id="org.rov.tastaturpad")

    def start(a):
        # Create the device only here, not before app.run(): Gtk.Application
        # is a single instance. A second start would otherwise briefly create a
        # second pad and remove it again at once -- and throw Cockpit off.
        # This way a second start only activates the window that is open.
        # Without the check below, start() ran a second time and tried to
        # attach the same display again -> "gtk_box_append: assertion failed",
        # and the window no longer reacted to keys.
        if zustand.get("fenster") is not None:
            zustand["fenster"].present()
            return
        if zustand["pad"] is None:
            try:
                zustand["pad"] = VirtuellesPad()
            except PadBelegt as belegt:
                # No second pad. Instead of failing silently, say why.
                w = Gtk.ApplicationWindow(application=a, title="ROV - Tastatursteuerung")
                t = Gtk.Label()
                t.set_markup(
                    "<span size='large'><b>Tastatursteuerung NICHT gestartet.</b></span>\n\n"
                    "Das virtuelle Xbox-Pad hält schon: %s\n\n"
                    "Meist läuft schon der Übersetzer für den Bluetooth-Controller\n"
                    "oder ein zweites Fenster der Tastatursteuerung. Zwei Pads gleichzeitig\n"
                    "lassen die Fahrbefehle springen und den Greifer klopfen.\n\n"
                    "<b>Nur EINE Steuerung benutzen:</b>\n"
                    "  • mit dem Bluetooth-Controller fahren, oder\n"
                    "  • den Übersetzer beenden: Symbol <i>ROV-Controller (Bluetooth)</i>\n"
                    "     noch einmal anklicken (er stellt vorher alles auf neutral),\n"
                    "     dann die Tastatursteuerung neu starten."
                    % GLib.markup_escape_text(str(belegt)))
                for r in ("top", "bottom", "start", "end"):
                    getattr(t, "set_margin_" + r)(24)
                w.set_child(t)
                w.present()
                return
        fenster = Gtk.ApplicationWindow(application=a, title="ROV - Tastatursteuerung")
        zustand["fenster"] = fenster
        fenster.set_default_size(760, 720)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(14)
        box.set_margin_end(14)
        # Look of the table. Purely cosmetic -- if the theme does not
        # understand the rules, it looks plainer; driving must not depend on
        # it. Hence everything in try.
        try:
            css = Gtk.CssProvider()
            if hasattr(css, "load_from_string"):
                css.load_from_string(STIL)
            else:
                css.load_from_data(STIL.encode())
            Gtk.StyleContext.add_provider_for_display(
                fenster.get_display(), css,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        except Exception:
            pass
        kopf = Gtk.Label()
        kopf.set_markup(
            "<b>Dieses Fenster muss den Fokus haben.</b>  Cockpit daneben "
            "sichtbar lassen – es bekommt die Achsen trotzdem.")
        kopf.set_xalign(0)
        kopf.set_wrap(True)
        box.append(kopf)
        box.append(Gtk.Separator())
        box.append(anz.box)
        box.append(Gtk.Separator())
        # The key table below it, scrollable. can_focus off: a scrolled area
        # with the focus would otherwise swallow the arrow keys and the space
        # bar -- and the space bar is the emergency stop.
        rollbar = Gtk.ScrolledWindow()
        rollbar.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        rollbar.set_vexpand(True)
        rollbar.set_can_focus(False)
        rollbar.set_child(tabelle_bauen(Gtk))
        box.append(rollbar)
        fenster.set_child(box)
        c = Gtk.EventControllerKey()
        # CAPTURE: the key controller must see the keys BEFORE the widgets in
        # the window. Otherwise a scrolled area or a button grabs the arrow
        # keys and the space bar, and the emergency stop is lost.
        c.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        c.connect("key-pressed", runter)
        c.connect("key-released", hoch)
        fenster.add_controller(c)
        fenster.connect("notify::is-active", fokus)
        fenster.connect("close-request", beenden)
        zustand["takt"] = GLib.timeout_add(int(TAKT * 1000), tick)
        # Ctrl-C and "kill" should clean up exactly like closing the window:
        # first all axes to zero, then remove the device.
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig,
                                 lambda: (beenden(), a.quit())[1])
        fenster.present()
        try:
            zeige()
        except Exception as fehler:
            panne(fehler)

    app.connect("activate", start)
    try:
        app.run([])
    finally:
        beenden()


if __name__ == "__main__":
    if "--info" in sys.argv:
        info()
    elif "--test" in sys.argv:
        test_lauf(sweep="--sweep" in sys.argv)
    else:
        try:
            fahrfenster()
        except PermissionError:
            print("Kein Zugriff auf /dev/uinput.")
            print("Entweder neu anmelden (Gruppe input), oder zum Testen:")
            print("   sg input -c 'python3 %s'" % sys.argv[0])
            sys.exit(1)
