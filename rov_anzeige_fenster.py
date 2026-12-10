#!/usr/bin/env python3
"""ROV display in a window - version 3 (04.12.2026, written with Claude). First version 19.11.2026 (user request: "I
broke the screen. Can you make a small window on the laptop that shows the same information as the
display").

LAYOUT (top to bottom)
- Banner (only when needed): red "KEINE DATEN - BILD ALT" (no data for 4 s); red/orange/green battery banner (see below).
- Bar with the only clock ("ROV-Anzeige HH:MM:SS", red "ARMIERT HH:MM:SS").
- SIX LARGE TILES (3 x 2; version 3, user request 04.12. "improve the window in general"): STATE, BATTERY,
  LEAK, DEPTH/MODE, PI TEMPERATURE - text and colour 1:1 from the overview page of rov_anzeige.py (same
  thresholds: battery green from 15.2 V, yellow from 14.4 V, otherwise red; Pi yellow from 70, red from 80 degrees) - and
  CONTROL: do control commands (MANUAL_CONTROL from Cockpit) reach the ROV? "kommt an (25/s)" green; "KEINE BEFEHLE"
  orange (controller off or Cockpit forwarding off, see 04.12.); disarmed with z = 0 red "z = 0 - NICHT ARMIEREN"
  (z = 0 means full throttle downwards, incident 22.10.).
- Arm button with status line (see below).
- Buttons: shut down ROV / controller / keyboard control.
- Below: DETAILS and NETWORK (texts/colours UNCHANGED from rov_anzeige.py 4.1, ROV.lies() and ZEICHNER), but WITHOUT
  what is already shown above (version 3.1, user request "Aren't there now tiles that show the same thing"):
  no overview column any more, no "--" lines, mode, KEINE VERBINDUNG, LECK, "SONARE AN = AKKU DRAN", heartbeat
  fresh (ueberfluessig()).
- Bottom: last message from the ROV (STATUSTEXT) with time of day, e.g. "Greifersperre v5 laeuft" or a PreArm reason.

SHUTDOWN IN THE WINDOW (version 3, user request 04.12. "implement the shutdown ... more")
- Button "ROV herunterfahren ..." is only clickable while the ROV reports fresh data and is NOT armed.
- Confirmation dialog with battery voltage: Cancel (default) / Reboot / Shut down. Checked once more before sending:
  fresh and not armed? Then ONE POST to BlueOS /commander/v1.0/shutdown (aus_befehl).
- Shut down: "faehrt herunter ..." until the Pi stops answering (at most 90 s). If the sonars answered before,
  red "JETZT AKKU ABZIEHEN" is shown afterwards until the sonars have been silent for 10 s, then green "Sonare still -
  Akku sehr wahrscheinlich ab" (sonars stay on the battery without the Pi; a battery was once deep-discharged that way).
- Reboot: waits until the ROV answers again (at most 150 s), reports "wieder da".
- Battery banner also without shutdown: Pi unreachable but sonars answer -> red "Pi weg, Akku noch dran"
  (if the ROV was already connected in this session) or orange "startet das ROV gerade?" (never connected yet).
- (On the author's laptop a separate shutdown script for a desktop icon also exists; it is not part of this repository.)

ARM BUTTON (04.12.2026, user request: "just one button that shows armed when the ROV is disarmed and vice versa")
- ROV disarmed: "ARMIEREN". Click -> pre-arm check vor_dem_armieren from this folder (GET only). Only if it reports
  PASSED: confirmation "Jetzt armieren?" (No is default). Only on "Yes": ONE arm command WITHOUT force.
  The pre-arm check is valid for at most 60 s. If ArduSub refuses, the reason is shown below the button.
- ROV armed: red "DISARM". One click, no confirmation, resend after 1.5 s, third attempt with force.
- Label only from the state read from the vehicle; without fresh data ARMIEREN is blocked, DISARM stays clickable.

TOOL BUTTONS
- "Controller starten/beenden" -> start_controller.sh (toggle), "Tastatursteuerung starten" ->
  start_keyboard.sh (both from this folder), each in its own session.
- Never controller and keyboard at the same time: if one is running (python3 process in /proc), the other's button is
  disabled. After each click a 3 s lockout (no accidental on/off).

SAFETY
- All buttons mouse ONLY (not focusable): on 04.12. key presses (space/Enter) during a test run triggered
  the focused button "Controller starten" - this would be dangerous while driving with the keyboard control.
- Reads: GET mavlink2rest 1x/s (vehicle, plus MANUAL_CONTROL from Cockpit and the last STATUSTEXT), Pi temperature
  and Pi load every 5 s, ping to the sonars every 5 s.
- Writes ONLY on a user click and only in TWO places: arm_befehl (MAV_CMD_COMPONENT_ARM_DISARM) and
  aus_befehl (BlueOS shutdown/reboot). starte_programm only starts the two starter scripts.
- Cockpit remains the main alarm. "KEIN LECK GEMELDET" only means: no leak message seen.

Start: python3 rov_anzeige_fenster.py (or a desktop icon for it). Closing the window = exit. A second start brings
the open window to the front. Always visible: right-click on the title bar -> "Always on Top".
       python3 -I rov_anzeige_fenster.py [--text]
       --text = read once and print the three pages as text (without window)
"""
import json, os, re, signal, subprocess, sys, threading, time, traceback, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))       # python3 -I omits the script directory
import rov_anzeige as ra

APP_ID = "local.rov.Anzeige"      # = StartupWMClass for a desktop icon
TAKT_S = 1.0                      # like lauf() in rov_anzeige.py: data once per second
ALT_NACH_S = 4.0                  # like the Uno watchdog: 4 s without new data -> "KEINE DATEN - BILD ALT"
ZEILEN = 7
NUR_AM_DISPLAY = {"Antippen = naechste Seite": "--"}                 # does not apply in the window
FARBEN = (ra.SCHWARZ, ra.WEISS, ra.GRUEN, ra.ROT, ra.GELB, ra.ORANGE, ra.GRAU, ra.BLAU)

ARM_URL = ra.BASIS + "/mavlink2rest/v1/mavlink"                         # POST (arm_befehl only)
AUS_URL = ra.BASIS + "/commander/v1.0/shutdown"                         # POST (aus_befehl only)
ACK_URL = ra.FAHRZEUG + "/components/1/messages/COMMAND_ACK"            # GET
TEXT_URL = ra.FAHRZEUG + "/components/1/messages/STATUSTEXT"            # GET
MC_URL = ra.BASIS + "/mavlink2rest/v1/mavlink/vehicles/255/components/240/messages/MANUAL_CONTROL"   # GET (Cockpit)
HIER = os.path.dirname(os.path.abspath(__file__))                     # repository folder
VORPRUEFUNG = [os.path.join(HIER, "vor_dem_armieren")]
VORPRUEFUNG_FRIST_S = 45          # maximum run time of the pre-arm check
VORPRUEFUNG_GILT_S = 60           # maximum time between a passed pre-arm check and "Yes"
ARM_WARTE_S = 4.0                 # wait this long for "armed", then read the reason
DISARM_WARTE_S = 1.5
FORCE = 21196.0
AUS_WARTE_S = 90                  # shutdown: wait this long for the Pi to go away
NEUSTART_WARTE_S = 150            # reboot: wait this long for it to come back
AKKU_STILL_S = 10                 # the sonars must be silent this long ("battery off")
FERTIG_ZEIGEN_S = 20              # the green "battery off" banner stays this long
AKKU_BANNER_MAX_S = 1800          # the red "JETZT AKKU ABZIEHEN" ends at the latest after this (like the script)
MIN_RATE = 2.0                    # MANUAL_CONTROL per second, below this "KEINE BEFEHLE"
TEST_ANTWORT = None               # test bench only: arm confirmation 1 = "Yes", 0 = "No" instead of dialog
TEST_ANTWORT_AUS = None           # test bench only: 0 cancel, 1 reboot, 2 shut down instead of dialog

PROGRAMME = {"controller": os.path.join(HIER, "start_controller.sh"),
             "tastatur": os.path.join(HIER, "start_keyboard.sh")}
ERKENNUNG = {"controller": (b"controller_bruecke.py",), "tastatur": (b"tastatur_pad_neu.py", b"tastatur_pad.py")}
KLICK_SPERRE_S = 3.0
_gestartet = []                   # Popen objects of the launchers - reaped later (no zombies)


# ---------------- Write points (only on click) ----------------
def arm_befehl(armieren, force=False):
    """Write point 1: one MAV_CMD_COMPONENT_ARM_DISARM via mavlink2rest. Returns the HTTP status."""
    nachricht = {"type": "COMMAND_LONG", "target_system": 1, "target_component": 1,
                 "command": {"type": "MAV_CMD_COMPONENT_ARM_DISARM"}, "confirmation": 0,
                 "param1": 1.0 if armieren else 0.0, "param2": FORCE if force else 0.0,
                 "param3": 0.0, "param4": 0.0, "param5": 0.0, "param6": 0.0, "param7": 0.0}
    body = json.dumps({"header": {"system_id": 255, "component_id": 191, "sequence": 0}, "message": nachricht})
    anfrage = urllib.request.Request(ARM_URL, data=body.encode(), headers={"Content-Type": "application/json"},
                                     method="POST")
    with urllib.request.urlopen(anfrage, timeout=3) as r:
        r.read(20_000)
        return r.status


def aus_befehl(typ):
    """Write point 2: BlueOS shuts the Pi down ("poweroff") or reboots it ("reboot")."""
    if typ not in ("poweroff", "reboot"):
        raise ValueError(typ)
    url = AUS_URL + "?" + urllib.parse.urlencode({"shutdown_type": typ, "i_know_what_i_am_doing": "true"})
    anfrage = urllib.request.Request(url, data=b"", method="POST")
    with urllib.request.urlopen(anfrage, timeout=10) as r:       # HTTP errors (>= 400) raise an exception
        r.read(20_000)
        return r.status


def starte_programm(name):
    """Starts a starter script in its own session (keeps running when the window closes)."""
    _gestartet.append(subprocess.Popen([PROGRAMME[name]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True))


# ---------------- Helpers (read only) ----------------
def einsammeln():
    _gestartet[:] = [p for p in _gestartet if p.poll() is None]


def laeuft(name):
    """Is a python3 process running this script? (reads /proc; the own process does not count)"""
    eigen = os.getpid()
    with os.scandir("/proc") as eintraege:
        for e in eintraege:
            if not e.name.isdigit() or int(e.name) == eigen:
                continue
            try:
                with open(f"/proc/{e.name}/cmdline", "rb") as f:
                    teile = f.read(8192).split(b"\0")
            except OSError:
                continue
            if teile and os.path.basename(teile[0]).startswith(b"python3") and any(
                    t.endswith(m) for t in teile[1:] for m in ERKENNUNG[name]):
                return True
    return False


def vorpruefung():
    """Pre-arm check (read only). Result (passed, text)."""
    try:
        r = subprocess.run(VORPRUEFUNG, capture_output=True, text=True, timeout=VORPRUEFUNG_FRIST_S)
    except subprocess.TimeoutExpired:
        return False, "Vorprüfung hängt (Zeitgrenze) – nicht armiert"
    except OSError as e:
        return False, f"Vorprüfung nicht startbar ({e}) – nicht armiert"
    aus = (r.stdout or "")[-20000:]
    if r.returncode == 0 and "BESTANDEN. Marke:" in aus:
        return True, "Vorprüfung bestanden"
    gruende = [z.split("]", 1)[1].strip() for z in aus.splitlines() if "[FEHL]" in z or "[ABBR]" in z]
    if not gruende:
        gruende = [z.strip() for z in aus.splitlines()
                   if "ABBRUCH" in z or "VERSAGT" in z or "BESTANDEN, aber" in z]
    grund = "; ".join(" ".join(g.split()) for g in gruende)[:300] or f"Rückgabe {r.returncode}"
    return False, "Vorprüfung NICHT bestanden: " + grund


def text_aus(nachricht):
    t = nachricht.get("text", "")
    return ("".join(t) if isinstance(t, list) else str(t)).replace("\x00", "").strip()


def arm_grund():
    """After a refused arm attempt: read COMMAND_ACK and the last message (GET only)."""
    teile = []
    try:
        m = ra.hole(ACK_URL)["message"]
        teile.append("Antwort " + str(m.get("result", {}).get("type", "?")).replace("MAV_RESULT_", ""))
    except Exception:
        pass
    try:
        txt = text_aus(ra.hole(TEXT_URL)["message"])
        if txt:
            teile.append("letzte Meldung: " + txt)
    except Exception:
        pass
    return ", ".join(teile) or "kein Grund lesbar"


def zusatz_lesen():
    """Control commands from Cockpit and the last ROV message (GET only). Missing items are None."""
    z = {"steuerung": None, "meldung": None}
    try:
        d = ra.hole(MC_URL)
        z["steuerung"] = (int(d["status"]["time"]["counter"]), int(d["message"]["z"]), time.monotonic())
    except Exception:
        pass
    try:
        d = ra.hole(TEXT_URL)
        z["meldung"] = (d["status"]["time"]["counter"], text_aus(d["message"]))
    except Exception:
        pass
    return z


def css_farbe(rgb565):
    """Nextion colour (RGB565) as CSS hex without '#'."""
    r, g, b = (rgb565 >> 11) & 31, (rgb565 >> 5) & 63, rgb565 & 31
    return f"{r * 255 // 31:02x}{g * 255 // 63:02x}{b * 255 // 31:02x}"


def schoen(text):
    """The Nextion cannot show umlauts or the degree sign - the window can."""
    text = NUR_AM_DISPLAY.get(text, text)
    text = text.replace("Uebersicht", "Übersicht").replace("laeuft", "läuft")
    return re.sub(r"(\d) C\b", r"\1 °C", text)


class Zeilen:
    """Collects the lines of one page - same interface as Display.zeile() in rov_anzeige.py."""

    def __init__(self):
        self.z = [("--", ra.WEISS, ra.GRAU)] * ZEILEN

    def zeile(self, nr, text, schrift, hinten):
        self.z[nr] = (schoen(text), schrift, hinten)

    def neu(self):
        pass


def seiten_berechnen(w, rov):
    """All three pages as rov_anzeige.py would send them to the display, but with the clock only once.
    Result (kopf, seiten): kopf = (text, schrift, hinten) for the top bar, seiten = [[(text, schrift, hinten)] * 7] * 3
    with line 0 = only the page name."""
    seiten = []
    for zeichner in ra.ZEICHNER:
        z = Zeilen()
        zeichner(z, w, rov)
        seiten.append(z.z)
    hinten = seiten[0][0][2]                                   # kopf() in rov_anzeige.py: ROT = ARMED, otherwise BLAU
    uhr = re.search(r"\d\d:\d\d:\d\d", seiten[0][0][0])
    uhr = uhr.group(0) if uhr else time.strftime("%H:%M:%S")
    kopf = (f"ARMIERT  {uhr}" if hinten == ra.ROT else f"ROV-Anzeige  {uhr}", ra.WEISS, hinten)
    for nr, s in enumerate(seiten):
        s[0] = (schoen(ra.SEITEN[nr]), ra.WEISS, hinten)
    return kopf, seiten


KACHELN = ("ZUSTAND", "AKKU", "LECK", "TIEFE / MODUS", "STEUERUNG", "PI-TEMPERATUR")
DETAIL_SEITEN = (1, 2)            # details and network; the overview is fully covered by the large tiles


def kacheln_berechnen(seiten, verbunden, steuerung):
    """The large tiles: [(titel, text, schrift, hinten)] in the order of KACHELN. ZUSTAND/AKKU/LECK/TIEFE/
    PI come 1:1 from the overview page (same thresholds and colours as the display), STEUERUNG from the
    MANUAL_CONTROL rate."""
    grau = (ra.WEISS, ra.GRAU)
    s = seiten[0]
    if not verbunden:
        leck = s[3] if s[3][0].startswith("LECK") else ("--",) + grau
        return [("ZUSTAND", "KEINE VERBINDUNG", ra.WEISS, ra.ROT), ("AKKU", "--") + grau, ("LECK",) + leck,
                ("TIEFE / MODUS", "--") + grau, ("STEUERUNG", "--") + grau, ("PI-TEMPERATUR", "--") + grau]
    akku = (s[3][0].replace("Akku ", ""),) + s[3][1:]
    tiefe = (s[6][0].replace("Tiefe ", "").replace("  ", " · "),) + s[6][1:]
    pi = (s[4][0].replace("Pi-Temperatur ", ""),) + s[4][1:]
    return [("ZUSTAND",) + s[2], ("AKKU",) + akku, ("LECK",) + s[5], ("TIEFE / MODUS",) + tiefe,
            ("STEUERUNG",) + steuerung, ("PI-TEMPERATUR",) + pi]


def ueberfluessig(text):
    """Lines of the details/network pages that are already shown in the large tiles or in the banner (or are empty)."""
    return (text in ("--", "KEINE VERBINDUNG", "SONARE AN = AKKU DRAN", "Heartbeat frisch")
            or text.startswith("Modus ") or text.startswith("LECK"))


def detail_zeilen(seite):
    """The visible lines of a detail page (without header line, without duplicates)."""
    z = [zeile for zeile in seite[1:] if not ueberfluessig(zeile[0])]
    return z or [("(keine Daten)", ra.WEISS, ra.GRAU)]


def steuerung_bewerten(rate, z, armiert):
    """(text, schrift, hinten) for the STEUERUNG tile."""
    if rate is None:
        return "…", ra.WEISS, ra.GRAU
    if rate < MIN_RATE:
        return "KEINE BEFEHLE", ra.SCHWARZ, ra.ORANGE
    if not armiert and z == 0:
        return "z = 0 – NICHT ARMIEREN", ra.WEISS, ra.ROT
    return f"kommt an ({rate:.0f}/s)", ra.SCHWARZ, ra.GRUEN


class Leser(threading.Thread):
    """Reads in the background (one request may wait up to 1.5 s - the window must not freeze meanwhile)."""

    def __init__(self, abgeben):
        super().__init__(daemon=True, name="rov-leser")
        self.abgeben, self.halt = abgeben, threading.Event()

    def run(self):
        from gi.repository import GLib
        rov = ra.ROV()
        while not self.halt.is_set():
            t0 = time.monotonic()
            try:
                w = rov.lies()
                zustand = None if w is None else {"armiert": bool(w["armiert"]), "frisch": bool(w["frisch"]),
                                                  "volt": w.get("volt")}
                extra = {"sonar": rov.sonar_an(), "sonar_bekannt": any(v is not None for v in rov.sonar.values()),
                         "steuerung": None, "meldung": None}
                if w is not None:
                    extra.update(zusatz_lesen())
                GLib.idle_add(self.abgeben, seiten_berechnen(w, rov) + (zustand, extra))
            except Exception:
                ra.melde("FEHLER beim Lesen - weiter in 1 s\n" + traceback.format_exc(limit=4))
            self.halt.wait(max(0.1, TAKT_S - (time.monotonic() - t0)))


def gui(argv):
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, Gio, GLib, Gtk

    css = ("window.rov-anzeige { background-color: #000000; }\n"
           "flowboxchild { padding: 0; }\n"
           "label.zeile { font-weight: bold; font-size: 15px; padding: 4px 6px; }\n"
           "label.kachel-titel { color: #b0b0b0; font-size: 11px; font-weight: bold; padding: 2px 6px 0 6px; }\n"
           "label.kachel { font-weight: bold; font-size: 21px; padding: 10px 8px; }\n"
           "label.banner { font-weight: bold; font-size: 22px; padding: 12px; }\n"
           "label.banner-rot { background-color: #ff0000; color: #ffffff; }\n"
           "label.banner-orange { background-color: #ff8000; color: #000000; }\n"
           "label.banner-gruen { background-color: #00a000; color: #ffffff; }\n"
           "label.meldung { color: #c0c0c0; font-size: 13px; padding: 2px 6px; }\n"
           "button.arm { font-weight: bold; font-size: 20px; padding: 10px 28px; background-image: none; }\n"
           "button.armieren { background-color: #2a2a2a; color: #ffffff; border: 2px solid #00c000; }\n"
           "button.disarm { background-color: #ff0000; color: #ffffff; border: 2px solid #ffffff; }\n"
           "button.arm:disabled { background-color: #333333; color: #888888; border: 2px solid #555555; }\n"
           "button.werkzeug { font-weight: bold; font-size: 14px; padding: 6px 14px; background-image: none;"
           " background-color: #1c2a3a; color: #ffffff; border: 1px solid #5080b0; }\n"
           "button.werkzeug:disabled { background-color: #222222; color: #777777; border: 1px solid #444444; }\n"
           "label.armstatus { color: #ffffff; font-size: 14px; padding: 2px 6px; }\n"
           "label.armstatus.gut { color: #00ff00; }\nlabel.armstatus.schlecht { color: #ff5050; }\n"
           "label.armstatus.warte { color: #ffff00; }\n"
           + "".join(f"label.fg-{h} {{ color: #{h}; }}\nlabel.bg-{h} {{ background-color: #{h}; }}\n"
                     for h in sorted({css_farbe(f) for f in FARBEN})))

    class Fenster(Gtk.ApplicationWindow):
        def __init__(self, app):
            super().__init__(application=app, title="ROV-Anzeige")
            self.add_css_class("rov-anzeige")
            self.letzte = time.monotonic()
            self.zustand, self.zuletzt_armiert, self.extra = None, False, {}
            self.beschaeftigt, self.vorpruefung_zeit = None, None
            self.war_verbunden = False                         # ROV already reached once in this session?
            self.mc_vorher, self.mc_rate, self.mc_z = None, None, None
            self.meldung_zaehler, self.meldung_text = None, ""
            self.aus = None                                    # shutdown/reboot: dict with "phase"
            aussen = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            for rand in ("top", "bottom", "start", "end"):
                getattr(aussen, f"set_margin_{rand}")(6)
            self.warnung = self.etikett("KEINE DATEN - BILD ALT", ra.WEISS, ra.ROT)
            self.warnung.set_visible(False)
            aussen.append(self.warnung)
            self.banner = Gtk.Label(label="", wrap=True, justify=Gtk.Justification.CENTER)
            self.banner.set_css_classes(["banner", "banner-rot"])
            self.banner.set_visible(False)
            aussen.append(self.banner)
            self.kopf = self.etikett("ROV-Anzeige  --:--:--", ra.WEISS, ra.BLAU)   # the only clock
            aussen.append(self.kopf)
            kachelgitter = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
            self.kacheln = []
            for i, titel in enumerate(KACHELN):                # 3 columns x 2 rows
                spalte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                t = Gtk.Label(label=titel, xalign=0)
                t.set_css_classes(["kachel-titel"])
                wert = Gtk.Label(label="--", xalign=0.5, wrap=True, justify=Gtk.Justification.CENTER)
                wert.set_css_classes(self.klassen(ra.WEISS, ra.GRAU, "kachel"))
                spalte.append(t)
                spalte.append(wert)
                kachelgitter.attach(spalte, i % 3, i // 3, 1, 1)
                self.kacheln.append(wert)
            aussen.append(kachelgitter)
            armreihe = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            self.armknopf = Gtk.Button(label="ARMIEREN")
            self.armknopf.set_css_classes(["arm", "armieren"])
            self.armknopf.set_sensitive(False)
            self.armknopf.set_tooltip_text("Armieren: erst Vorprüfung, dann Nachfrage. Armiert: DISARM (ein Klick).")
            self.armknopf.connect("clicked", self.arm_klick)
            self.armknopf.set_focusable(False)                 # mouse ONLY: space/Enter (e.g. while driving with
            self.armknopf.set_focus_on_click(False)            # the keyboard control) must not trigger any button
            self.armstatus = Gtk.Label(label="warte auf Daten vom ROV", xalign=0, wrap=True, hexpand=True)
            self.armstatus.set_css_classes(["armstatus"])
            armreihe.append(self.armknopf)
            armreihe.append(self.armstatus)
            aussen.append(armreihe)
            werkzeuge = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.werkzeug, self.klick_sperre = {}, {}
            for name, text, tipp in (
                    ("herunterfahren", "ROV herunterfahren …",
                     "Herunterfahren oder Neustart (mit Nachfrage). Danach zeigt das Fenster, wann der Akku ab ist."),
                    ("controller", "Controller starten", "Übersetzer für den Bluetooth-Controller an/aus"),
                    ("tastatur", "Tastatursteuerung starten", "Tastatursteuerung starten (nie zugleich mit Controller)")):
                k = Gtk.Button(label=text)
                k.set_css_classes(["werkzeug"])
                k.set_tooltip_text(tipp)
                k.connect("clicked", self.werkzeug_klick, name)
                k.set_focusable(False)                         # mouse ONLY (see arm button)
                k.set_focus_on_click(False)
                werkzeuge.append(k)
                self.werkzeug[name] = k
                self.klick_sperre[name] = 0.0
            aussen.append(werkzeuge)
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, valign=Gtk.Align.START,
                               max_children_per_line=2, min_children_per_line=1, column_spacing=8, row_spacing=8)
            self.etiketten = []
            for nr in DETAIL_SEITEN:
                spalte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                titel = Gtk.Label(label=schoen(ra.SEITEN[nr]).upper(), xalign=0)
                titel.set_css_classes(["kachel-titel"])
                spalte.append(titel)
                reihe = [self.etikett("--", ra.WEISS, ra.GRAU) for _ in range(ZEILEN - 1)]
                for e in reihe:
                    spalte.append(e)
                flow.append(spalte)
                spalte.get_parent().set_focusable(False)
                self.etiketten.append((nr, reihe))
            aussen.append(flow)
            self.meldung = Gtk.Label(label="Letzte ROV-Meldung: --", xalign=0, wrap=True)
            self.meldung.set_css_classes(["meldung"])
            aussen.append(self.meldung)
            self.set_child(aussen)
            self.werkzeuge_zeigen()
            GLib.timeout_add(500, self.wache)
            GLib.timeout_add(1000, self.werkzeuge_takt)

        @staticmethod
        def klassen(schrift, hinten, art="zeile"):
            return [art, "fg-" + css_farbe(schrift), "bg-" + css_farbe(hinten)]

        def etikett(self, text, schrift, hinten):
            e = Gtk.Label(label=text, xalign=0.5, width_chars=26)
            e.set_css_classes(self.klassen(schrift, hinten))
            return e

        def setze(self, e, text, schrift, hinten, art="zeile"):
            if e.get_label() != text:
                e.set_label(text)
            k = self.klassen(schrift, hinten, art)
            if set(e.get_css_classes()) != set(k):
                e.set_css_classes(k)

        def zeigen(self, daten):
            """In the GTK main thread (idle_add): enter new data. Returns False = run only once."""
            try:
                self.letzte = time.monotonic()
                kopf, seiten = daten[0], daten[1]
                self.zustand = daten[2] if len(daten) > 2 else None
                self.extra = daten[3] if len(daten) > 3 else {}
                if self.zustand is not None and self.zustand["frisch"]:
                    self.zuletzt_armiert = self.zustand["armiert"]
                    self.war_verbunden = True
                if self.warnung.get_visible():
                    self.warnung.set_visible(False)
                self.steuerung_rechnen()
                self.knopf_zeigen()
                self.setze(self.kopf, *kopf)
                armiert = bool(self.zustand and self.zustand["armiert"])
                kacheln = kacheln_berechnen(seiten, self.zustand is not None,
                                            steuerung_bewerten(self.mc_rate, self.mc_z, armiert))
                for e, (_, text, schrift, hinten) in zip(self.kacheln, kacheln):
                    self.setze(e, schoen(text), schrift, hinten, "kachel")
                for nr, reihe in self.etiketten:                # details/network only, without duplicates
                    zeilen = detail_zeilen(seiten[nr])
                    for i, e in enumerate(reihe):
                        if i < len(zeilen):
                            self.setze(e, *zeilen[i])
                        if e.get_visible() != (i < len(zeilen)):
                            e.set_visible(i < len(zeilen))
                self.meldung_zeigen()
                self.aus_takt()
                self.banner_zeigen()
            except Exception:
                ra.melde("FEHLER beim Zeichnen\n" + traceback.format_exc(limit=4))
            return False

        def wache(self):
            """Every 0.5 s: if no more data arrives, warn in red. Always True (otherwise the timer is removed)."""
            try:
                alt = time.monotonic() - self.letzte > ALT_NACH_S
                if alt != self.warnung.get_visible():
                    self.warnung.set_visible(alt)
                    if alt:
                        ra.melde("WARNUNG: seit 4 s keine neuen Daten - Bild alt")
                    self.knopf_zeigen()
            except Exception:
                ra.melde("FEHLER im Waechter\n" + traceback.format_exc(limit=4))
            return True

        # ---------------- Control and message ----------------
        def steuerung_rechnen(self):
            s = self.extra.get("steuerung") if self.zustand is not None else None
            if s is None:
                self.mc_vorher, self.mc_rate, self.mc_z = None, None, None
                return
            zaehler, z, t = s
            if self.mc_vorher is not None and t - self.mc_vorher[2] >= 0.5:
                dz = zaehler - self.mc_vorher[0]
                self.mc_rate = max(0.0, dz / (t - self.mc_vorher[2]))
                self.mc_vorher = s
            elif self.mc_vorher is None:
                self.mc_vorher = s
            self.mc_z = z

        def meldung_zeigen(self):
            m = self.extra.get("meldung")
            if m is None:
                return
            zaehler, text = m
            if self.meldung_zaehler is None:
                self.meldung_text = f"Letzte ROV-Meldung (älter): {text or '--'}"
            elif zaehler != self.meldung_zaehler and text:
                self.meldung_text = f"Letzte ROV-Meldung ({time.strftime('%H:%M:%S')}): {text}"
            self.meldung_zaehler = zaehler
            if self.meldung.get_label() != self.meldung_text:
                self.meldung.set_label(self.meldung_text)

        # ---------------- Banner (battery) ----------------
        def zeige_banner(self, text, farbe):
            if text is None:
                if self.banner.get_visible():
                    self.banner.set_visible(False)
                return
            if self.banner.get_label() != text:
                self.banner.set_label(text)
            k = ["banner", "banner-" + farbe]
            if set(self.banner.get_css_classes()) != set(k):
                self.banner.set_css_classes(k)
            if not self.banner.get_visible():
                self.banner.set_visible(True)

        def banner_zeigen(self):
            a = self.aus
            if a is not None and a["phase"] == "akku":
                if a["sonar_vorher"]:
                    self.zeige_banner("JETZT AKKU ABZIEHEN\nDer Pi ist aus – Sonare und Elektronik hängen weiter am "
                                      "Akku. Das Fenster merkt, wenn er ab ist.", "rot")
                else:
                    self.zeige_banner("JETZT AKKU ABZIEHEN\n(Die Sonare antworteten vorher nicht – bitte selbst "
                                      "nachsehen.)", "rot")
                return
            if a is not None and a["phase"] == "fertig":
                self.zeige_banner("✓ Sonare still – der Akku ist sehr wahrscheinlich ab. Bitte kurz nachsehen.",
                                  "gruen")
                return
            if a is not None and a["phase"] in ("runter", "neustart_weg", "neustart_zurueck", "senden"):
                self.zeige_banner(a["banner"], "orange")
                return
            if self.zustand is None and self.extra.get("sonar"):
                if self.war_verbunden:
                    self.zeige_banner("PI NICHT ERREICHBAR – ABER DER AKKU HÄNGT NOCH DRAN\nDie Sonare antworten. "
                                      "Soll das ROV aus sein: Akku jetzt abziehen.", "rot")
                else:
                    self.zeige_banner("Sonare an, Pi noch nicht erreichbar – startet das ROV gerade? (1–2 min)",
                                      "orange")
                return
            self.zeige_banner(None, "")

        # ---------------- Shutdown / reboot ----------------
        def aus_takt(self):
            """Every second (from zeigen()): advance the phases of the shutdown."""
            a = self.aus
            if a is None:
                return
            jetzt, weg = time.monotonic(), self.zustand is None
            if a["phase"] == "runter":
                if weg:
                    a["weg_zaehler"] += 1
                else:
                    a["weg_zaehler"] = 0
                if a["weg_zaehler"] >= 2:
                    ra.melde("Herunterfahren: Pi antwortet nicht mehr")
                    a.update(phase="akku", seit=jetzt, still_seit=None)
                    self.status("ROV ist heruntergefahren – jetzt den Akku abziehen", "warte")
                elif jetzt - a["seit"] > AUS_WARTE_S:
                    self.status("Befehl angenommen, aber das ROV antwortet nach 90 s noch – nicht hart abschalten, "
                                "LEDs am Pi ansehen", "schlecht")
                    self.aus = None
            elif a["phase"] == "akku":
                if not a["sonar_vorher"]:
                    if jetzt - a["seit"] > 120:
                        self.aus = None
                    return
                if not weg:                                    # ROV is back after all (e.g. switched on again)
                    self.aus = None
                    return
                if self.extra.get("sonar"):
                    a["still_seit"] = None
                elif self.extra.get("sonar_bekannt"):
                    a["still_seit"] = a["still_seit"] or jetzt
                    if jetzt - a["still_seit"] >= AKKU_STILL_S:
                        ra.melde("Herunterfahren: Sonare still - Akku ab")
                        a.update(phase="fertig", seit=jetzt)
                        self.status("Sonare still – Akku sehr wahrscheinlich ab ✓", "gut")
                if a["phase"] == "akku" and jetzt - a["seit"] > AKKU_BANNER_MAX_S:
                    self.status("Der Akku hängt seit 30 min noch dran! Bitte jetzt abziehen.", "schlecht")
                    self.aus = None
            elif a["phase"] == "fertig":
                if jetzt - a["seit"] > FERTIG_ZEIGEN_S:
                    self.aus = None
            elif a["phase"] == "neustart_weg":
                if weg:
                    a.update(phase="neustart_zurueck", seit=jetzt,
                             banner="ROV startet neu – warte, bis es wieder antwortet …")
                elif jetzt - a["seit"] > AUS_WARTE_S:
                    self.status("Neustart angenommen, aber das ROV ging nicht weg – nachsehen", "schlecht")
                    self.aus = None
            elif a["phase"] == "neustart_zurueck":
                if not weg and self.zustand["frisch"]:
                    self.status("Das ROV ist wieder da ✓ (Dienste brauchen evtl. noch ein paar Sekunden)", "gut")
                    self.aus = None
                elif jetzt - a["seit"] > NEUSTART_WARTE_S:
                    self.status("ROV meldet sich nach dem Neustart noch nicht – LEDs am Pi prüfen", "schlecht")
                    self.aus = None
            self.werkzeuge_zeigen()

        def herunterfahren_fragen(self):
            if self.aus is not None or not self.frisch() or self.zustand["armiert"]:
                return
            v = self.zustand.get("volt")
            akku = "--" if v is None else ra.zahl(v, 2)
            ra.melde("Herunterfahren: Nachfrage")
            if TEST_ANTWORT_AUS is not None:
                GLib.timeout_add(300, lambda: self.aus_antwort(TEST_ANTWORT_AUS))
                return
            dialog = Gtk.AlertDialog(message="Was soll das ROV tun?",
                                     detail=f"Es läuft und ist nicht armiert. Akku: {akku} V.\n\n"
                                            "Herunterfahren – danach den Akku abziehen (das Fenster zeigt, wann).\n"
                                            "Neustart – es kommt von allein wieder.\n\nBeides nicht im Wasser.",
                                     buttons=["Abbrechen", "Neustart", "Herunterfahren"], cancel_button=0,
                                     default_button=0, modal=True)

            def fertig(d, ergebnis):
                try:
                    wahl = d.choose_finish(ergebnis)
                except GLib.Error:
                    wahl = 0
                self.aus_antwort(wahl)
            dialog.choose(self, None, fertig)

        def aus_antwort(self, wahl):
            if wahl not in (1, 2):
                ra.melde("Herunterfahren: abgebrochen")
                return False
            if self.aus is not None or not self.frisch() or self.zustand["armiert"]:
                self.status("nicht ausgeführt: ROV ist armiert oder meldet sich nicht frisch", "schlecht")
                return False
            typ = "poweroff" if wahl == 2 else "reboot"
            self.aus = {"phase": "senden", "typ": typ, "seit": time.monotonic(), "weg_zaehler": 0,
                        "sonar_vorher": bool(self.extra.get("sonar")), "banner": "Befehl wird gesendet …"}
            self.status("Befehl wird gesendet …", "warte")
            self.werkzeuge_zeigen()
            self.banner_zeigen()

            def senden():
                try:
                    aus_befehl(typ)
                    GLib.idle_add(self.aus_gesendet, True, "")
                except Exception as e:
                    GLib.idle_add(self.aus_gesendet, False, str(e))
            threading.Thread(target=senden, daemon=True, name="herunterfahren").start()
            return False

        def aus_gesendet(self, ok, fehler):
            a = self.aus
            if a is None:
                return False
            if not ok:
                ra.melde("Herunterfahren: Befehl fehlgeschlagen: " + fehler)
                self.status("Das hat nicht geklappt: %s – ROV bitte nicht hart abschalten" % fehler[:120], "schlecht")
                self.aus = None
            elif a["typ"] == "poweroff":
                ra.melde("Herunterfahren: Befehl angenommen (poweroff)")
                a.update(phase="runter", seit=time.monotonic(),
                         banner="Das ROV fährt herunter – bitte warten (bis 90 s) …")
                self.status("ROV fährt herunter …", "warte")
            else:
                ra.melde("Herunterfahren: Befehl angenommen (reboot)")
                a.update(phase="neustart_weg", seit=time.monotonic(),
                         banner="Das ROV startet neu – bitte warten …")
                self.status("ROV startet neu …", "warte")
            self.werkzeuge_zeigen()
            self.banner_zeigen()
            return False

        # ---------------- Tool buttons ----------------
        def werkzeuge_takt(self):
            """Every second: reap launchers, label the buttons according to /proc. Always True."""
            try:
                einsammeln()
                self.werkzeuge_zeigen()
            except Exception:
                ra.melde("FEHLER bei den Werkzeug-Knoepfen\n" + traceback.format_exc(limit=4))
            return True

        def werkzeuge_zeigen(self):
            jetzt = time.monotonic()
            ctl, tas = laeuft("controller"), laeuft("tastatur")
            armiert = self.zustand["armiert"] if self.frisch() else self.zuletzt_armiert
            if self.aus is not None:
                aus_text, aus_aktiv = "Herunterfahren läuft …", False
            elif armiert:
                aus_text, aus_aktiv = "Herunterfahren (erst DISARM)", False
            elif not self.frisch():
                aus_text, aus_aktiv = "Herunterfahren (ROV nicht da)", False
            else:
                aus_text, aus_aktiv = "ROV herunterfahren …", True
            soll = {
                "herunterfahren": (aus_text, aus_aktiv),
                "controller": ("Controller beenden" if ctl else
                               ("Controller (Tastatur läuft)" if tas else "Controller starten"), ctl or not tas),
                "tastatur": ("Tastatursteuerung läuft" if tas else
                             ("Tastatur (Controller läuft)" if ctl else "Tastatursteuerung starten"),
                             not tas and not ctl),
            }
            for name, (text, aktiv) in soll.items():
                k = self.werkzeug[name]
                aktiv = aktiv and jetzt >= self.klick_sperre[name]
                if k.get_label() != text:
                    k.set_label(text)
                if k.get_sensitive() != aktiv:
                    k.set_sensitive(aktiv)

        def werkzeug_klick(self, _knopf, name):
            jetzt = time.monotonic()
            if jetzt < self.klick_sperre[name]:
                return
            self.klick_sperre[name] = jetzt + KLICK_SPERRE_S
            if name == "herunterfahren":
                self.herunterfahren_fragen()
                self.werkzeuge_zeigen()
                return
            ra.melde("Werkzeug-Knopf: %s -> %s" % (name, PROGRAMME[name]))
            try:
                starte_programm(name)
            except Exception as e:
                ra.melde("Werkzeug-Knopf: %s nicht startbar: %s" % (name, e))
                self.status("%s nicht startbar: %s" % (name, e), "schlecht")
            self.werkzeuge_zeigen()

        # ---------------- Arm button ----------------
        def frisch(self):
            z = self.zustand
            return z is not None and z["frisch"] and not self.warnung.get_visible()

        def knopf_zeigen(self):
            """Label and colour ONLY from the state read from the vehicle (not from the last click)."""
            armiert = self.zustand["armiert"] if self.frisch() else self.zuletzt_armiert
            if armiert:
                text, klassen, aktiv = "DISARM", ["arm", "disarm"], True        # disarm always works
            else:
                text = {"pruefe": "PRÜFE …", "sende": "ARMIERE …", "frage": "ARMIEREN?"}.get(self.beschaeftigt,
                                                                                           "ARMIEREN")
                klassen = ["arm", "armieren"]
                aktiv = self.frisch() and self.beschaeftigt is None and self.aus is None
                if not self.frisch() and self.beschaeftigt is None and self.aus is None and \
                        self.armstatus.get_label() in ("", "warte auf Daten vom ROV", "DISARMIERT"):
                    self.status("keine frischen Daten vom ROV – Armieren gesperrt", "warte")
                elif self.frisch() and self.armstatus.get_label() in (
                        "warte auf Daten vom ROV", "keine frischen Daten vom ROV – Armieren gesperrt"):
                    self.status("")
            if self.armknopf.get_label() != text:
                self.armknopf.set_label(text)
            if set(self.armknopf.get_css_classes()) != set(klassen):
                self.armknopf.set_css_classes(klassen)
            if self.armknopf.get_sensitive() != aktiv:
                self.armknopf.set_sensitive(aktiv)

        def status(self, text, art=""):
            self.armstatus.set_label(text)
            self.armstatus.set_css_classes(["armstatus"] + ([art] if art else []))
            return False

        def arm_klick(self, _knopf):
            if self.armknopf.get_label() == "DISARM":
                ra.melde("Arm-Knopf: DISARM geklickt")
                self.status("DISARM gesendet …", "warte")
                threading.Thread(target=self.disarm_lauf, daemon=True, name="disarm").start()
                return
            if self.beschaeftigt is not None or not self.frisch() or self.aus is not None:
                return
            ra.melde("Arm-Knopf: ARMIEREN geklickt - Vorpruefung")
            self.beschaeftigt = "pruefe"
            self.status("Vorprüfung läuft (einige Sekunden) – Controller nicht anfassen …", "warte")
            self.knopf_zeigen()
            threading.Thread(target=lambda: GLib.idle_add(self.vorpruefung_fertig, *vorpruefung()),
                             daemon=True, name="vorpruefung").start()

        def vorpruefung_fertig(self, ok, text):
            ra.melde("Arm-Knopf: " + text)
            if not ok:
                self.beschaeftigt = None
                self.status(text, "schlecht")
                self.knopf_zeigen()
                return False
            self.vorpruefung_zeit = time.monotonic()
            self.beschaeftigt = "frage"
            self.status("Vorprüfung bestanden – bitte bestätigen", "gut")
            self.knopf_zeigen()
            if TEST_ANTWORT is not None:
                GLib.timeout_add(300, lambda: self.antwort(TEST_ANTWORT))
                return False
            dialog = Gtk.AlertDialog(message="Jetzt armieren?",
                                     detail="Vorprüfung bestanden. Danach reagieren die Motoren auf den Controller.",
                                     buttons=["Nein", "Ja, armieren"], cancel_button=0, default_button=0, modal=True)

            def fertig(d, ergebnis):
                try:
                    wahl = d.choose_finish(ergebnis)
                except GLib.Error:
                    wahl = 0
                self.antwort(wahl)
            dialog.choose(self, None, fertig)
            return False

        def antwort(self, wahl):
            self.beschaeftigt = None
            if wahl != 1:
                ra.melde("Arm-Knopf: Nachfrage mit Nein beantwortet")
                self.status("nicht armiert (Nein)")
                self.knopf_zeigen()
                return False
            zu_alt = self.vorpruefung_zeit is None or time.monotonic() - self.vorpruefung_zeit > VORPRUEFUNG_GILT_S
            if not self.frisch() or self.zustand["armiert"] or zu_alt or self.aus is not None:
                self.status("nicht armiert: Zustand geändert oder Vorprüfung älter als 60 s – bitte neu", "schlecht")
                self.knopf_zeigen()
                return False
            self.beschaeftigt = "sende"
            self.status("Arm-Befehl gesendet – warte auf ArduSub …", "warte")
            self.knopf_zeigen()
            threading.Thread(target=self.arm_lauf, daemon=True, name="armieren").start()
            return False

        def arm_lauf(self):
            try:
                arm_befehl(True)
                ra.melde("Arm-Knopf: ARM-Befehl gesendet (ohne Force)")
            except Exception as e:
                GLib.idle_add(self.arm_ende, "Senden fehlgeschlagen: %s – nicht armiert" % e, "schlecht")
                return
            ende = time.monotonic() + ARM_WARTE_S
            while time.monotonic() < ende:
                z = self.zustand
                if z is not None and z["armiert"]:
                    GLib.idle_add(self.arm_ende, "ARMIERT – zum Stoppen DISARM drücken", "gut")
                    return
                time.sleep(0.2)
            GLib.idle_add(self.arm_ende, "ArduSub hat NICHT armiert (" + arm_grund() + ")", "schlecht")

        def arm_ende(self, text, art):
            ra.melde("Arm-Knopf: " + text)
            self.beschaeftigt = None
            self.status(text, art)
            self.knopf_zeigen()
            return False

        def disarm_lauf(self):
            for versuch in range(3):
                try:
                    arm_befehl(False, force=(versuch == 2))
                except Exception as e:
                    ra.melde("Arm-Knopf: DISARM senden fehlgeschlagen: %s" % e)
                ende = time.monotonic() + DISARM_WARTE_S
                while time.monotonic() < ende:
                    z = self.zustand
                    if z is not None and z["frisch"] and not z["armiert"]:
                        GLib.idle_add(self.arm_ende, "DISARMIERT", "gut")
                        return
                    time.sleep(0.1)
            GLib.idle_add(self.arm_ende, "DISARM NICHT BESTÄTIGT – sofort in Cockpit disarmen!", "schlecht")

    class App(Gtk.Application):
        def __init__(self):
            super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
            self.fenster, self.leser = None, None

        def do_startup(self):
            Gtk.Application.do_startup(self)
            p = Gtk.CssProvider()
            p.load_from_string(css)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), p,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        def do_activate(self):
            if self.fenster is None:                                   # second start: only bring to front
                Gtk.Window.set_default_icon_name("video-display")
                self.fenster = Fenster(self)
                self.leser = Leser(self.fenster.zeigen)
                self.leser.start()
            self.fenster.present()

        def do_shutdown(self):
            if self.leser is not None:
                self.leser.halt.set()
            Gtk.Application.do_shutdown(self)

    app = App()

    def beenden(*_):
        app.quit()
        return GLib.SOURCE_REMOVE
    try:                                                               # GLib >= 2.80: GLibUnix, otherwise old API
        gi.require_version("GLibUnix", "2.0")
        from gi.repository import GLibUnix
        signal_add = GLibUnix.signal_add
    except (ValueError, ImportError, AttributeError):
        signal_add = GLib.unix_signal_add
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal_add(GLib.PRIORITY_DEFAULT, s, beenden)
    ra.melde("ROV-Anzeige im Fenster startet (Fassung 3; schreibt nur ARM/DISARM und Herunterfahren auf Knopfdruck).")
    rc = app.run(argv[:1])
    ra.melde("ROV-Anzeige (Fenster) beendet")
    return rc


def text(argv):
    """Without window: read twice (ping results only arrive in the second round) and print the pages."""
    rov = ra.ROV()
    rov.lies()
    time.sleep(1.2)
    w = rov.lies()
    kopf, seiten = seiten_berechnen(w, rov)
    print(f"Kopf: {kopf[0]}  schrift #{css_farbe(kopf[1])} hinten #{css_farbe(kopf[2])}")
    for titel, t, schrift, hinten in kacheln_berechnen(seiten, w is not None, ("(nur im Fenster)", ra.WEISS, ra.GRAU)):
        print(f"  [{titel}] {schoen(t)}  hinten #{css_farbe(hinten)}")
    for nr, zeilen in enumerate(seiten):
        print(f"--- Seite {nr + 1}: {ra.SEITEN[nr]}")
        for t, schrift, hinten in zeilen:
            print(f"  {t:<28} schrift #{css_farbe(schrift)} hinten #{css_farbe(hinten)}")
    return 0


if __name__ == "__main__":
    sys.exit(text(sys.argv) if "--text" in sys.argv else gui(sys.argv))
