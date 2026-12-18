#!/usr/bin/env python3
"""ROV display in a window - version 3 (04.12.2026, written with Claude). First version 19.11.2026 (user request:
the physical display was broken, so show the same information in a small window on the laptop).
Layout 3.2 (11.12.2026, draft, presentation only): one 6-column grid, equal heights and spacing, muted
colours (CSS only), more compact (naturally approx. 700 x 385 px content instead of approx. 730 x 460). Texts and logic
unchanged.

LAYOUT (top to bottom)
- Banner (only when needed): red "KEINE DATEN - BILD ALT" (no data for 4 s); red/orange/green battery banner
  (see below).
- Bar with the only clock ("ROV-Anzeige HH:MM:SS", red "ARMIERT HH:MM:SS").
- SIX LARGE TILES (3 x 2; version 3, user request 04.12.: general improvement of the window): STATE, BATTERY,
  LEAK, DEPTH/MODE, PI TEMPERATURE - text and colour 1:1 from the overview page of rov_anzeige.py (same
  thresholds: battery green from 15.2 V, yellow from 14.4 V, otherwise red; Pi yellow from 70, red from 80 degrees) -
  and CONTROL: do control commands (MANUAL_CONTROL from Cockpit) reach the ROV? "kommt an (25/s)" green; "KEINE BEFEHLE"
  orange (controller off or Cockpit forwarding off, see 04.12.; since 18.12. also when Cockpit has not sent anything
  since the ROV started); disarmed with z = 0 red "z = 0 - NICHT ARMIEREN" (z = 0 means full throttle downwards,
  incident 22.10.).
- Arm button with status line (see below).
- Buttons: shut down ROV / controller / keyboard control.
- Below: DETAILS and NETWORK (texts/colours UNCHANGED from rov_anzeige.py 4.1, ROV.lies() and ZEICHNER), but WITHOUT
  what is already shown above (version 3.1, user request: no information that the tiles already show):
  no overview column any more, no mode, no KEINE VERBINDUNG. Since 11.12. both cards ALWAYS show exactly 5
  lines (missing values as "--"), so the picture does not jump on connect/disconnect (detail_zeilen()).
- Bottom: last message from the ROV (STATUSTEXT) with time of day, e.g. "Greifersperre v5 laeuft" or a PreArm reason.

SHUTDOWN IN THE WINDOW (version 3, user request 04.12.: fuller shutdown support in the window)
- Button "ROV herunterfahren ..." is only clickable while the ROV reports fresh data and is NOT armed.
- Confirmation dialog with battery voltage: Cancel (default) / Reboot / Shut down. Checked once more before sending:
  fresh and not armed? Then ONE POST to BlueOS /commander/v1.0/shutdown (aus_befehl).
- Shut down: "faehrt herunter ..." until the Pi stops answering PING (3 x in a row; mavlink2rest alone
  is not enough, BlueOS stops before the Pi; overall deadline 90 s from the command), then wait another 10 s (SD card).
  Then red "JETZT AKKU ABZIEHEN" (disconnect the battery now) until the sonars have been silent for 20 s, then green
  "Sonare still - Akku sehr wahrscheinlich ab" (sonars stay on the battery without the Pi; a battery was once
  deep-discharged that way). If the ping never answered in this session, the window does NOT say "Akku abziehen",
  but asks to look at the LEDs (changes 11.12.2026 after two logic reviews).
- Reboot: waits until the Pi was gone by ping and then answers again (at most 150 s), reports "wieder da".
- Battery banner also without shutdown: Pi unreachable but sonars answer -> red "Pi weg, Akku noch dran"
  (if the ROV was already connected in this session) or orange "startet das ROV gerade?" (never connected yet).
- (On the author's laptop a separate shutdown script for a desktop icon also exists; it is not part of this repository.)

ARM BUTTON (04.12.2026, user request: a single button that shows arm when the ROV is disarmed and vice versa)
- ROV disarmed: "ARMIEREN". Click -> pre-arm check vor_dem_armieren from this folder (GET only). Only if it reports
  PASSED: confirmation "Jetzt armieren?" (no default button). Only on "Yes": ONE arm command WITHOUT force.
  The pre-arm check is valid for at most 30 s. On "Yes" it is checked AGAIN: MANUAL_CONTROL fresh, rate ok, z = 500
  +-10, x/y/r/t = 0 +-20 (otherwise not armed). The confirmation is a separate window, buttons mouse only and
  clickable only after 1 s; [WARN] notes of the pre-arm check are shown in it. If ArduSub refuses, the reason is
  shown below the button.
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
# ---------------- Language (11.12.2026, user request: window also in English) ----------------
# The program ALWAYS works with the German texts (they are the internal keys, also for comparisons).
# Only when displaying, T() turns them into English if SPRACHE is "en" (table in uebersetzung.py).
# Choice: --lang de|en, otherwise the system language (LC_ALL, LC_MESSAGES, LANG: starts with "de" -> German,
# otherwise English).
SPRACHE = None
_ohne_uebersetzung = set()


def sprache_waehlen(argv=()):
    global SPRACHE
    argv = list(argv)
    if "--lang" in argv and argv.index("--lang") + 1 < len(argv):
        wahl = argv[argv.index("--lang") + 1].lower()
        if wahl not in ("de", "en"):
            raise SystemExit("--lang de oder --lang en")
        SPRACHE = wahl
    else:
        umgebung = next((os.environ.get(v) for v in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(v)), "")
        SPRACHE = "de" if umgebung.lower().startswith("de") else "en"
    return SPRACHE


def T(text):
    """Display text in the chosen language. Unknown texts stay German (reported once in the log)."""
    if SPRACHE is None:
        sprache_waehlen()
    if SPRACHE != "en" or not text:
        return text
    import uebersetzung
    e = uebersetzung.englisch(text)
    if e is None:
        if text not in _ohne_uebersetzung and len(_ohne_uebersetzung) < 500:
            _ohne_uebersetzung.add(text)
            ra.melde("OHNE UEBERSETZUNG: %r" % text[:200])
        return text
    return e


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
VORPRUEFUNG_GILT_S = 30           # max. time between a passed pre-arm check and "Yes" (review 11.12.: 60 -> 30)
ARM_WARTE_S = 4.0                 # wait this long for "armed", then read the reason
DISARM_WARTE_S = 1.5
FORCE = 21196.0                   # force value for DISARM (ArduSub 4.5.7; force ARM would be 2989 - never used here)
AUS_WARTE_S = 90                  # shutdown: wait this long for the Pi to go away
NEUSTART_WARTE_S = 150            # reboot: wait this long for it to come back
AKKU_STILL_S = 20                 # the sonars must be silent this long ("battery off"; ping every 5 s -> 4 rounds)
PI_TAKT_S = 2.0                   # ping to the Pi (not only mavlink2rest: BlueOS stops before the Pi)
PI_WEG_FEHLER = 3                 # this many pings in a row without answer = Pi gone (approx. 6 s)
PI_NACHWARTEN_S = 10              # then wait this long before "JETZT AKKU ABZIEHEN" (SD card)
SENDEN_FRIST_S = 45               # shutdown: answer to the command at the latest by then (urlopen 10 s per step)
NACHFRAGE_SPERRE_MS = 1000        # confirmation buttons clickable only after 1 s (no click-through)
Z_RUHE, Z_TOLERANZ = 500, 10      # on "Yes": z must be at rest (like TOL_Z in vor_dem_armieren)
ACHSEN_TOLERANZ = 20              # on "Yes": x, y, r, t around 0 (like TOL_XYR in vor_dem_armieren)
MC_FRISCH_S = 2.5                 # on "Yes": last MANUAL_CONTROL sample at most this old
FERTIG_ZEIGEN_S = 20              # the green "battery off" banner stays this long
AKKU_BANNER_MAX_S = 1800          # the red "JETZT AKKU ABZIEHEN" ends at the latest after this (like the script)
MIN_RATE = 2.0                    # MANUAL_CONTROL per second, below this "KEINE BEFEHLE"
MC_FEHLT_S = 3.0                  # ROV connected but NO MANUAL_CONTROL entry at all (Cockpit has not sent anything
                                  # since the ROV started; mavlink2rest then answers "None") for this long -> also
                                  # "KEINE BEFEHLE" (18.12.2026, seen on the real ROV: before, "…" stayed forever)
TEST_ANTWORT = None               # test bench only: arm confirmation 1 = "Yes", 0 = "No" instead of dialog
TEST_ANTWORT_AUS = None           # test bench only: 0 cancel, 1 reboot, 2 shut down instead of dialog

PROGRAMME = {"controller": os.path.join(HIER, "start_controller.sh"),
             "tastatur": os.path.join(HIER, "start_keyboard.sh")}
ERKENNUNG = {"controller": (b"controller_bruecke.py",), "tastatur": (b"tastatur_pad_neu.py", b"tastatur_pad.py")}
KLICK_SPERRE_S = 3.0
PI_HOST = urllib.parse.urlsplit(ra.BASIS).hostname     # 192.168.2.2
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
                    os.path.basename(t) in ERKENNUNG[name] for t in teile[1:]):     # exact file name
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
        hinweise = [" ".join(z.split("]", 1)[1].split()) for z in aus.splitlines() if "[WARN]" in z]
        return True, "Vorprüfung bestanden" + (" – Hinweise: " + "; ".join(hinweise)[:300] if hinweise else "")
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
        m = d["message"]
        achsen = {k: int(m[k]) for k in ("x", "y", "r")}
        achsen["t"] = int(m.get("t", 0))                         # extension field (roll), may be missing
        z["steuerung"] = (int(d["status"]["time"]["counter"]), int(m["z"]), time.monotonic(), achsen)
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


DETAIL_ZEILEN = 5                 # DETAILS and NETZ ALWAYS show exactly 5 lines (layout does not jump)
DETAIL_PLATZHALTER = ("Innen -- hPa -- °C", "Wasser -- hPa -- °C", "Lage R -- N --", "Kurs --  Steig --",
                      "ArduSub läuft --")


def detail_zeilen(seite, nr, verbunden):
    """Exactly DETAIL_ZEILEN lines for DETAILS (nr 1) or NETZ (nr 2), connected or not (user request 11.12.: left
    and right must not show 5/4 blocks one time and 1/3 the next). DETAILS: lines 1-5 of the page (mode is shown in
    the tile TIEFE / MODUS), without connection the same lines with "--". NETZ: response time, sonar left/right,
    Pi load, heartbeat; without connection "Antwortzeit --" (KEINE VERBINDUNG is shown in the tile ZUSTAND) and
    "Heartbeat --"."""
    grau = (ra.WEISS, ra.GRAU)
    if nr == 1:
        if verbunden:
            return list(seite[1:1 + DETAIL_ZEILEN])
        return [(t,) + grau for t in DETAIL_PLATZHALTER]
    z = list(seite[1:1 + DETAIL_ZEILEN])
    if not verbunden:
        z[0] = ("Antwortzeit --",) + grau
        z[4] = ("Heartbeat --",) + grau
    return z


def steuerung_bewerten(rate, z, armiert, fehlt_s=0.0):
    """(text, schrift, hinten) for the STEUERUNG tile. fehlt_s: how long the ROV has been connected without any
    MANUAL_CONTROL entry (0 = entry present or ROV not connected)."""
    if rate is None:
        if fehlt_s >= MC_FEHLT_S:
            return "KEINE BEFEHLE", ra.SCHWARZ, ra.ORANGE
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

    def pi_pingen(self):
        """Ping the Pi every PI_TAKT_S without waiting (like the sonars in rov_anzeige.py). Counts failures in
        a row. Via ra.subprocess so that the test bench can replace the ping."""
        p = self.pi_ping
        if p is not None and p.poll() is not None:
            if p.returncode == 0:
                self.pi_fehl, self.pi_je_ok = 0, True
            else:
                self.pi_fehl = min(self.pi_fehl + 1, 1000)
            self.pi_ping = p = None
        if p is None and time.monotonic() - self.pi_zeit >= PI_TAKT_S:
            self.pi_zeit = time.monotonic()
            try:
                self.pi_ping = ra.subprocess.Popen(["ping", "-c", "1", "-W", "1", PI_HOST],
                                                   stdout=ra.subprocess.DEVNULL, stderr=ra.subprocess.DEVNULL)
            except OSError:
                self.pi_ping = None

    def run(self):
        from gi.repository import GLib
        rov = ra.ROV()
        self.pi_ping, self.pi_zeit, self.pi_fehl, self.pi_je_ok = None, -1e9, 0, False
        while not self.halt.is_set():
            t0 = time.monotonic()
            try:
                self.pi_pingen()
                w = rov.lies()
                zustand = None if w is None else {"armiert": bool(w["armiert"]), "frisch": bool(w["frisch"]),
                                                  "volt": w.get("volt")}
                extra = {"sonar": rov.sonar_an(), "sonar_bekannt": any(v is not None for v in rov.sonar.values()),
                         "steuerung": None, "meldung": None, "pi_fehl": self.pi_fehl, "pi_je_ok": self.pi_je_ok}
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

    # Layout version 3.2 (11.12.2026, user request: uniform line spacing and sizes throughout,
    # more compact): one grid (6 columns, 6 px spacing, 8 px margin), three font sizes (11 / 13 / 18 px),
    # corner radius 6 px (areas) or 4 px (lines), heights: buttons and tile values 32 px, lines 20 px.
    # The display colours from rov_anzeige.py stay in the logic; they are muted ONLY here in the CSS. The meaning
    # stays: green good, yellow warning, orange old/uncertain, red danger/ARMED, grey neutral. Each background colour
    # brings its own readable text colour (the rule comes AFTER the fg rules and wins).
    hinten_neu = {css_farbe(ra.GRUEN): ("#3fb950", "#0b0f14"), css_farbe(ra.GELB): ("#f2cc60", "#0b0f14"),
                  css_farbe(ra.ORANGE): ("#f0883e", "#0b0f14"), css_farbe(ra.ROT): ("#da3633", "#ffffff"),
                  css_farbe(ra.GRAU): ("#2d333b", "#e6edf3"), css_farbe(ra.BLAU): ("#1c2b45", "#e6edf3"),
                  css_farbe(ra.SCHWARZ): ("#0f1216", "#e6edf3"), css_farbe(ra.WEISS): ("#e6edf3", "#0b0f14")}
    schrift_neu = {css_farbe(ra.GRUEN): "#3fb950", css_farbe(ra.GELB): "#f2cc60", css_farbe(ra.ORANGE): "#f0883e",
                   css_farbe(ra.ROT): "#ff7b72", css_farbe(ra.GRAU): "#8b949e", css_farbe(ra.BLAU): "#79a3e0",
                   css_farbe(ra.SCHWARZ): "#0b0f14", css_farbe(ra.WEISS): "#f0f3f6"}
    farben = sorted({css_farbe(f) for f in FARBEN})
    css = ("window.rov-anzeige { background-color: #0f1216; color: #e6edf3; }\n"
           "label.nachfrage-titel { font-size: 18px; font-weight: bold; }\n"
           # cards: tile, details, network - dark area with title and coloured content
           "box.karte { background-color: #171b21; border: 1px solid #262c34; border-radius: 6px; padding: 4px; }\n"
           "label.kachel-titel { color: #8b949e; font-size: 11px; font-weight: bold; padding: 0 4px;"
           " min-height: 14px; }\n"
           "label.kachel { font-weight: bold; font-size: 18px; padding: 0 8px; min-height: 30px;"
           " border-radius: 4px; }\n"
           "label.zeile { font-weight: bold; font-size: 13px; padding: 0 8px; min-height: 18px;"
           " border-radius: 4px; }\n"
           "#kopf { font-size: 13px; min-height: 20px; border-radius: 6px; }\n"
           "#warnung { font-size: 18px; min-height: 30px; border-radius: 6px; }\n"
           "label.banner { font-weight: bold; font-size: 18px; padding: 6px 12px; border-radius: 6px; }\n"
           "label.banner-rot { background-color: #da3633; color: #ffffff; }\n"
           "label.banner-orange { background-color: #f0883e; color: #0b0f14; }\n"
           "label.banner-gruen { background-color: #238636; color: #ffffff; }\n"
           "label.meldung { color: #8b949e; font-size: 13px; padding: 0 4px; }\n"
           "label.armstatus { color: #e6edf3; font-size: 13px; padding: 0 10px; min-height: 28px;"
           " background-color: #171b21; border: 1px solid #262c34; border-radius: 6px; }\n"
           "label.armstatus.gut { color: #3fb950; }\nlabel.armstatus.schlecht { color: #ff7b72; }\n"
           "label.armstatus.warte { color: #f2cc60; }\n"
           "button.arm, button.werkzeug { font-weight: bold; min-height: 26px; padding: 0 16px; border-radius: 6px;"
           " background-image: none; box-shadow: none; text-shadow: none; outline: none; }\n"
           "button.arm { font-size: 18px; }\n"
           "button.armieren { background-color: #21262d; color: #ffffff; border: 2px solid #3fb950; }\n"
           "button.armieren:hover { background-color: #2a3038; }\n"
           "button.disarm { background-color: #da3633; color: #ffffff; border: 2px solid #ffffff; }\n"
           "button.disarm:hover { background-color: #e5484d; }\n"
           "button.arm:disabled { background-color: #1a1e24; color: #6e7681; border: 2px solid #30363d; }\n"
           "button.werkzeug { font-size: 13px; background-color: #1c2533; color: #e6edf3;"
           " border: 2px solid #3d5a80; }\n"
           "button.werkzeug:hover { background-color: #243247; }\n"
           "button.werkzeug:disabled { background-color: #161b22; color: #6e7681; border: 2px solid #2a3038; }\n"
           + "".join(f"label.fg-{h} {{ color: {schrift_neu.get(h, '#' + h)}; }}\n" for h in farben)
           + "".join(f"label.bg-{h} {{ background-color: {hinten_neu.get(h, ('#' + h,))[0]};"
                     + (f" color: {hinten_neu[h][1]};" if h in hinten_neu else "") + " }\n" for h in farben))
    RASTER = 6                                          # spacing between all blocks (px)

    class Fenster(Gtk.ApplicationWindow):
        def __init__(self, app):
            super().__init__(application=app, title=T("ROV-Anzeige"))
            self.texte_de = {}                                 # widget -> German text (internal key)
            self.add_css_class("rov-anzeige")
            self.letzte = time.monotonic()
            self.zustand, self.zuletzt_armiert, self.extra = None, False, {}
            self.beschaeftigt, self.vorpruefung_zeit = None, None
            self.war_verbunden = False                         # ROV already reached once in this session?
            self.mc_vorher, self.mc_rate, self.mc_z, self.mc_achsen = None, None, None, None
            self.mc_fehlt_seit = None                          # ROV there but no MANUAL_CONTROL entry: since when
            self.arm_nr = 0                                    # number of the running arm attempt (discard old ones)
            self.meldung_zaehler, self.meldung_text = None, ""
            self.aus = None                                    # shutdown/reboot: dict with "phase"
            # One grid for everything (version 3.2): 6 equally wide columns. Tiles 2 columns each (3 x 2),
            # arm button 2 + status line 4, tool buttons 2 each, details and network 3 columns each.
            aussen = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=RASTER)
            for rand in ("top", "bottom", "start", "end"):
                getattr(aussen, f"set_margin_{rand}")(8)
            self.warnung = self.etikett("KEINE DATEN - BILD ALT", ra.WEISS, ra.ROT)
            self.warnung.set_name("warnung")                   # name instead of class: setze() replaces the classes
            self.warnung.set_visible(False)
            aussen.append(self.warnung)
            self.banner = Gtk.Label(label="", wrap=True, justify=Gtk.Justification.CENTER)
            self.banner.set_css_classes(["banner", "banner-rot"])
            self.banner.set_visible(False)
            aussen.append(self.banner)
            self.kopf = self.etikett("ROV-Anzeige  --:--:--", ra.WEISS, ra.BLAU)   # the only clock
            self.kopf.set_name("kopf")
            aussen.append(self.kopf)
            raster = Gtk.Grid(column_spacing=RASTER, row_spacing=RASTER, column_homogeneous=True)
            self.kacheln = []
            for i, titel in enumerate(KACHELN):                # 3 columns x 2 rows
                spalte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                spalte.add_css_class("karte")
                t = Gtk.Label(label="", xalign=0)
                self.beschrifte(t, titel)
                t.set_css_classes(["kachel-titel"])
                wert = Gtk.Label(label="--", xalign=0.5, wrap=True, justify=Gtk.Justification.CENTER, vexpand=True)
                wert.set_css_classes(self.klassen(ra.WEISS, ra.GRAU, "kachel"))
                spalte.append(t)
                spalte.append(wert)
                raster.attach(spalte, (i % 3) * 2, i // 3, 2, 1)
                self.kacheln.append(wert)
            self.armknopf = Gtk.Button(label="")
            self.beschrifte(self.armknopf, "ARMIEREN")
            self.armknopf.set_css_classes(["arm", "armieren"])
            self.armknopf.set_sensitive(False)
            self.armknopf.set_tooltip_text(T("Armieren: erst Vorprüfung, dann Nachfrage. Armiert: DISARM (ein Klick)."))
            self.armknopf.connect("clicked", self.arm_klick)
            self.armknopf.set_focusable(False)                 # mouse ONLY: space/Enter (e.g. while driving with
            self.armknopf.set_focus_on_click(False)            # the keyboard control) must not trigger any button
            self.armstatus = Gtk.Label(label="", xalign=0, wrap=True, hexpand=True)
            self.beschrifte(self.armstatus, "warte auf Daten vom ROV")
            self.armstatus.set_css_classes(["armstatus"])
            raster.attach(self.armknopf, 0, 2, 2, 1)
            raster.attach(self.armstatus, 2, 2, 4, 1)
            self.werkzeug, self.klick_sperre = {}, {}
            for j, (name, text, tipp) in enumerate((
                    ("herunterfahren", "ROV herunterfahren …",
                     "Herunterfahren oder Neustart (mit Nachfrage). Danach zeigt das Fenster, wann der Akku ab ist."),
                    ("controller", "Controller starten", "Übersetzer für den Bluetooth-Controller an/aus"),
                    ("tastatur", "Tastatursteuerung starten", "Tastatursteuerung starten (nie zugleich mit Controller)"))):
                k = Gtk.Button(label="")
                self.beschrifte(k, text)
                k.set_css_classes(["werkzeug"])
                k.set_tooltip_text(T(tipp))
                k.connect("clicked", self.werkzeug_klick, name)
                k.set_focusable(False)                         # mouse ONLY (see arm button)
                k.set_focus_on_click(False)
                beschriftung = k.get_child()                   # narrow window: wrap instead of cutting off
                if isinstance(beschriftung, Gtk.Label):
                    beschriftung.set_wrap(True)
                    beschriftung.set_justify(Gtk.Justification.CENTER)
                raster.attach(k, j * 2, 3, 2, 1)
                self.werkzeug[name] = k
                self.klick_sperre[name] = 0.0
            self.etiketten = []
            for j, nr in enumerate(DETAIL_SEITEN):             # details | network, cards of equal height
                spalte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                spalte.add_css_class("karte")
                titel = Gtk.Label(label="", xalign=0)
                self.beschrifte(titel, schoen(ra.SEITEN[nr]).upper())
                titel.set_css_classes(["kachel-titel"])
                spalte.append(titel)
                reihe = [self.etikett("--", ra.WEISS, ra.GRAU) for _ in range(ZEILEN - 1)]
                for e in reihe:
                    e.set_xalign(0)                            # list left-aligned
                    spalte.append(e)
                raster.attach(spalte, j * 3, 4, 3, 1)
                self.etiketten.append((nr, reihe))
            aussen.append(raster)
            self.meldung = Gtk.Label(label="", xalign=0, wrap=True)
            self.beschrifte(self.meldung, "Letzte ROV-Meldung: --")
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
            e = Gtk.Label(label="", xalign=0.5, width_chars=26)
            self.beschrifte(e, text)
            e.set_css_classes(self.klassen(schrift, hinten))
            return e

        def beschrifte(self, w, text_de):
            """The ONLY place that sets labels: remembers the German text (internal key) and shows T(text_de).
            Logic only compares text_von(), never get_label() - the language cannot switch anything."""
            self.texte_de[w] = text_de
            anzeige = T(text_de)
            if w.get_label() != anzeige:
                w.set_label(anzeige)

        def text_von(self, w):
            """The German text w was last labelled with (internal key)."""
            return self.texte_de.get(w, "")

        def setze(self, e, text, schrift, hinten, art="zeile"):
            self.beschrifte(e, text)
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
                fehlt_s = 0.0 if self.mc_fehlt_seit is None else time.monotonic() - self.mc_fehlt_seit
                kacheln = kacheln_berechnen(seiten, self.zustand is not None,
                                            steuerung_bewerten(self.mc_rate, self.mc_z, armiert, fehlt_s))
                for e, (_, text, schrift, hinten) in zip(self.kacheln, kacheln):
                    self.setze(e, schoen(text), schrift, hinten, "kachel")
                for nr, reihe in self.etiketten:                # details/network: always 5 lines
                    zeilen = detail_zeilen(seiten[nr], nr, self.zustand is not None)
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
                if self.aus is not None:                       # deadlines also when the reader hangs (review G4)
                    self.aus_takt()
                    self.banner_zeigen()
            except Exception:
                ra.melde("FEHLER im Waechter\n" + traceback.format_exc(limit=4))
            return True

        def pi_weg(self, streng=False):
            """Pi gone: mavlink2rest does not answer AND PI_WEG_FEHLER pings in a row without answer.
            If the ping never answered in this session (ping broken/blocked?), it is no proof:
            strict (shutdown -> "Akku abziehen") then never gone, otherwise (banner) only mavlink2rest as before."""
            if self.zustand is not None:
                return False
            if not self.extra.get("pi_je_ok"):
                return not streng
            return self.extra.get("pi_fehl", 0) >= PI_WEG_FEHLER

        def pi_antwortet(self):
            """The last ping to the Pi came back (and ping works in this session)."""
            return bool(self.extra.get("pi_je_ok")) and self.extra.get("pi_fehl", 0) == 0

        # ---------------- Control and message ----------------
        def steuerung_rechnen(self):
            s = self.extra.get("steuerung") if self.zustand is not None else None
            if s is None:
                self.mc_vorher, self.mc_rate, self.mc_z, self.mc_achsen = None, None, None, None
                if self.zustand is None:
                    self.mc_fehlt_seit = None
                elif self.mc_fehlt_seit is None:
                    self.mc_fehlt_seit = time.monotonic()
                return
            self.mc_fehlt_seit = None
            zaehler, z, t, self.mc_achsen = s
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
            self.beschrifte(self.meldung, self.meldung_text)

        # ---------------- Banner (battery) ----------------
        def zeige_banner(self, text, farbe):
            if text is None:
                if self.banner.get_visible():
                    self.banner.set_visible(False)
                return
            self.beschrifte(self.banner, text)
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
                self.zeige_banner("✓ Sonare still – der Akku ist sehr wahrscheinlich ab (oder das Kabel ist getrennt). "
                                  "Bitte kurz nachsehen.", "gruen")
                return
            if a is not None and a["phase"] in ("runter", "nachwarten", "neustart_weg", "neustart_zurueck", "senden"):
                self.zeige_banner(a["banner"], "orange")
                return
            if self.pi_weg() and self.extra.get("sonar"):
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
            """From zeigen() (1/s) and wache() (2/s): advance the phases of the shutdown. Purely time-based,
            so calling it several times is harmless. "Pi gone" = pi_weg() (ping), not just mavlink2rest gone."""
            a = self.aus
            if a is None:
                return
            jetzt, weg = time.monotonic(), self.pi_weg(streng=True)
            if a["phase"] == "senden":
                if jetzt - a["seit"] > SENDEN_FRIST_S:         # the answer to the POST never came (review G4)
                    self.status("Herunterfahren: keine Antwort auf den Befehl – ROV nicht hart abschalten, "
                                "Zustand ansehen", "schlecht")
                    self.aus = None
            elif a["phase"] in ("runter", "nachwarten") and not weg and jetzt - a["befehl_seit"] > AUS_WARTE_S:
                # overall deadline from the command - does NOT restart with a flapping ping (review 2, G1)
                if not self.extra.get("pi_je_ok"):
                    self.status("Herunterfahren: Ping zum Pi ging in dieser Sitzung nie – das Fenster kann nicht "
                                "sehen, ob er aus ist. LEDs am Pi ansehen, erst dann Akku ab.", "schlecht")
                else:
                    self.status("Befehl angenommen, aber der Pi antwortet nach 90 s noch – nicht hart abschalten, "
                                "LEDs am Pi ansehen", "schlecht")
                self.aus = None
            elif a["phase"] == "runter":
                if weg:
                    ra.melde("Herunterfahren: Pi antwortet nicht mehr (Ping) - noch %d s warten" % PI_NACHWARTEN_S)
                    a.update(phase="nachwarten", seit=jetzt,
                             banner="Der Pi ist aus – noch %d s warten, dann den Akku abziehen …" % PI_NACHWARTEN_S)
            elif a["phase"] == "nachwarten":
                if not weg:                                    # Pi answers again after all: back to "runter"
                    a.update(phase="runter", banner="Das ROV fährt herunter – bitte warten (bis 90 s) …")
                elif jetzt - a["seit"] >= PI_NACHWARTEN_S:
                    ra.melde("Herunterfahren: Pi aus - Akku abziehen")
                    a.update(phase="akku", seit=jetzt, still_seit=None)
                    self.status("ROV ist heruntergefahren – jetzt den Akku abziehen", "warte")
            elif a["phase"] == "akku":
                if self.zustand is not None or self.pi_antwortet():   # Pi back again (e.g. switched on again)
                    self.aus = None
                    self.status("")                            # old battery note gone (review G8)
                    return
                if not a["sonar_vorher"]:
                    if jetzt - a["seit"] > 120:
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
                if self.zustand is not None and self.zustand["frisch"] and self.pi_antwortet():
                    self.status("Das ROV ist wieder da ✓ (Dienste brauchen evtl. noch ein paar Sekunden)", "gut")
                    self.aus = None
                elif jetzt - a["seit"] > NEUSTART_WARTE_S:
                    self.status("ROV meldet sich nach dem Neustart noch nicht – LEDs am Pi prüfen", "schlecht")
                    self.aus = None
            self.werkzeuge_zeigen()

        def herunterfahren_fragen(self):
            if self.aus is not None or self.beschaeftigt is not None or not self.frisch() or self.zustand["armiert"]:
                return
            v = self.zustand.get("volt")
            akku = "--" if v is None else ra.zahl(v, 2)
            ra.melde("Herunterfahren: Nachfrage")
            if TEST_ANTWORT_AUS is not None:
                GLib.timeout_add(300, lambda: self.aus_antwort(TEST_ANTWORT_AUS))
                return
            self.nachfrage("Was soll das ROV tun?",
                           f"Es läuft und ist nicht armiert. Akku: {akku} V.\n\n"
                           "Herunterfahren – danach den Akku abziehen (das Fenster zeigt, wann).\n"
                           "Neustart – es kommt von allein wieder.\n\nBeides nicht im Wasser.",
                           ["Abbrechen", "Neustart", "Herunterfahren"], self.aus_antwort)

        def aus_antwort(self, wahl):
            if wahl not in (1, 2):
                ra.melde("Herunterfahren: abgebrochen")
                return False
            if (self.aus is not None or self.beschaeftigt is not None or not self.frisch()
                    or self.zustand["armiert"]):
                self.status("nicht ausgeführt: ROV ist armiert, Armieren läuft oder es meldet sich nicht frisch",
                            "schlecht")
                return False
            typ = "poweroff" if wahl == 2 else "reboot"
            sonar_vorher = bool(self.extra.get("sonar"))
            self.aus = {"phase": "senden", "typ": typ, "seit": time.monotonic(),
                        "sonar_vorher": sonar_vorher, "banner": "Befehl wird gesendet …"}
            self.status("Befehl wird gesendet …", "warte")
            self.werkzeuge_zeigen()
            self.banner_zeigen()

            def senden():
                try:
                    aus_befehl(typ)
                    GLib.idle_add(self.aus_gesendet, True, "", typ, sonar_vorher)
                except Exception as e:
                    GLib.idle_add(self.aus_gesendet, False, str(e), typ, sonar_vorher)
            threading.Thread(target=senden, daemon=True, name="herunterfahren").start()
            return False

        def aus_gesendet(self, ok, fehler, typ, sonar_vorher):
            a = self.aus
            if a is None:
                if not ok:
                    return False
                # answer came only after SENDEN_FRIST_S (review 2, G9): the Pi shuts down anyway -> resume the sequence
                ra.melde("Herunterfahren: Antwort kam spaet - Ablauf wieder aufgenommen")
                a = self.aus = {"typ": typ, "sonar_vorher": sonar_vorher}
            if not ok:
                ra.melde("Herunterfahren: Befehl fehlgeschlagen: " + fehler)
                self.status("Das hat nicht geklappt: %s – ROV bitte nicht hart abschalten" % fehler[:120], "schlecht")
                self.aus = None
            elif a["typ"] == "poweroff":
                ra.melde("Herunterfahren: Befehl angenommen (poweroff)")
                a.update(phase="runter", seit=time.monotonic(), befehl_seit=time.monotonic(),
                         banner="Das ROV fährt herunter – bitte warten (bis 90 s) …")
                self.status("ROV fährt herunter …", "warte")
            else:
                ra.melde("Herunterfahren: Befehl angenommen (reboot)")
                a.update(phase="neustart_weg", seit=time.monotonic(), befehl_seit=time.monotonic(),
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
            arm_laeuft = self.beschaeftigt is not None         # pre-arm check/confirmation/sending: all quiet (H1)
            if self.aus is not None:
                aus_text, aus_aktiv = "Herunterfahren läuft …", False
            elif arm_laeuft:
                aus_text, aus_aktiv = "Herunterfahren (Armieren läuft)", False
            elif armiert:
                aus_text, aus_aktiv = "Herunterfahren (erst DISARM)", False
            elif not self.frisch():
                aus_text, aus_aktiv = "Herunterfahren (ROV nicht da)", False
            else:
                aus_text, aus_aktiv = "ROV herunterfahren …", True
            # never start while ARMED (new pad registration -> z = 0 danger, review M4); stopping still works.
            sperre = arm_laeuft or armiert
            if ctl:
                ctl_text, ctl_aktiv = "Controller beenden", not arm_laeuft
            elif tas:
                ctl_text, ctl_aktiv = "Controller (Tastatur läuft)", False
            else:
                ctl_text, ctl_aktiv = ("Controller (erst DISARM)" if armiert else "Controller starten"), not sperre
            if tas:
                tas_text, tas_aktiv = "Tastatursteuerung läuft", False
            elif ctl:
                tas_text, tas_aktiv = "Tastatur (Controller läuft)", False
            else:
                tas_text, tas_aktiv = ("Tastatur (erst DISARM)" if armiert else "Tastatursteuerung starten"), not sperre
            soll = {"herunterfahren": (aus_text, aus_aktiv), "controller": (ctl_text, ctl_aktiv),
                    "tastatur": (tas_text, tas_aktiv)}
            for name, (text, aktiv) in soll.items():
                k = self.werkzeug[name]
                aktiv = aktiv and jetzt >= self.klick_sperre[name]
                self.beschrifte(k, text)
                if k.get_sensitive() != aktiv:
                    k.set_sensitive(aktiv)

        def werkzeug_klick(self, _knopf, name):
            jetzt = time.monotonic()
            if jetzt < self.klick_sperre[name]:
                return
            if name == "herunterfahren":
                self.klick_sperre[name] = jetzt + KLICK_SPERRE_S
                self.herunterfahren_fragen()
                self.werkzeuge_zeigen()
                return
            for n in ("controller", "tastatur"):               # shared lockout: never both in the start gap
                self.klick_sperre[n] = jetzt + KLICK_SPERRE_S
            # look again on click (label up to 1 s old; start_controller.sh is a toggle, review M4)
            ctl, tas = laeuft("controller"), laeuft("tastatur")
            armiert = self.zustand["armiert"] if self.frisch() else self.zuletzt_armiert
            erwartet = {"controller": "Controller beenden" if ctl else "Controller starten",
                        "tastatur": "Tastatursteuerung starten"}[name]
            laeuft_schon = ctl if name == "controller" else tas
            andere = tas if name == "controller" else ctl
            starten = not laeuft_schon
            if (self.text_von(self.werkzeug[name]) != erwartet or andere or self.beschaeftigt is not None
                    or (starten and armiert) or (name == "tastatur" and tas)):
                ra.melde("Werkzeug-Knopf: %s nicht ausgefuehrt (Zustand geaendert)" % name)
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
                if self.frisch() and self.text_von(self.armstatus) in (         # start with the ROV armed
                        "warte auf Daten vom ROV", "keine frischen Daten vom ROV – Armieren gesperrt"):
                    self.status("ARMIERT – zum Stoppen DISARM drücken", "gut")
            else:
                text = {"pruefe": "PRÜFE …", "sende": "ARMIERE …", "frage": "ARMIEREN?"}.get(self.beschaeftigt,
                                                                                           "ARMIEREN")
                klassen = ["arm", "armieren"]
                aktiv = self.frisch() and self.beschaeftigt is None and self.aus is None
                if not self.frisch() and self.beschaeftigt is None and self.aus is None and \
                        self.text_von(self.armstatus) in ("", "warte auf Daten vom ROV", "DISARMIERT"):
                    self.status("keine frischen Daten vom ROV – Armieren gesperrt", "warte")
                elif self.frisch() and self.text_von(self.armstatus) in (
                        "warte auf Daten vom ROV", "keine frischen Daten vom ROV – Armieren gesperrt"):
                    self.status("")
            self.beschrifte(self.armknopf, text)
            if set(self.armknopf.get_css_classes()) != set(klassen):
                self.armknopf.set_css_classes(klassen)
            if self.armknopf.get_sensitive() != aktiv:
                self.armknopf.set_sensitive(aktiv)

        def status(self, text, art=""):
            self.beschrifte(self.armstatus, text)
            self.armstatus.set_css_classes(["armstatus"] + ([art] if art else []))
            return False

        def arm_klick(self, _knopf):
            if self.text_von(self.armknopf) == "DISARM":       # internal key, not the display
                ra.melde("Arm-Knopf: DISARM geklickt")
                self.arm_nr += 1                               # a running pre-arm check/confirmation becomes invalid
                self.beschaeftigt, self.vorpruefung_zeit = None, None
                self.status("DISARM gesendet …", "warte")
                threading.Thread(target=self.disarm_lauf, daemon=True, name="disarm").start()
                return
            if self.beschaeftigt is not None or not self.frisch() or self.aus is not None:
                return
            ra.melde("Arm-Knopf: ARMIEREN geklickt - Vorpruefung")
            self.arm_nr += 1
            nr = self.arm_nr
            self.beschaeftigt, self.vorpruefung_zeit = "pruefe", None
            self.status("Vorprüfung läuft (einige Sekunden) – Controller nicht anfassen …", "warte")
            self.knopf_zeigen()
            self.werkzeuge_zeigen()

            def pruefen():                                     # every error ends as "not passed" (G5)
                try:
                    ergebnis = vorpruefung()
                except Exception as e:
                    ergebnis = (False, "Vorprüfung fehlgeschlagen (%s) – nicht armiert" % e)
                GLib.idle_add(self.vorpruefung_fertig, nr, *ergebnis)
            threading.Thread(target=pruefen, daemon=True, name="vorpruefung").start()

        def vorpruefung_fertig(self, nr, ok, text):
            if nr != self.arm_nr or self.beschaeftigt != "pruefe":
                ra.melde("Arm-Knopf: altes Vorpruefungs-Ergebnis verworfen")
                return False
            ra.melde("Arm-Knopf: " + text)
            if not ok:
                self.beschaeftigt = None
                self.status(text, "schlecht")
                self.knopf_zeigen()
                self.werkzeuge_zeigen()
                return False
            self.vorpruefung_zeit = time.monotonic()
            self.beschaeftigt = "frage"
            self.status("Vorprüfung bestanden – bitte bestätigen", "gut")
            self.knopf_zeigen()
            self.werkzeuge_zeigen()
            if TEST_ANTWORT is not None:
                GLib.timeout_add(300, lambda: self.antwort(TEST_ANTWORT, nr))
                return False
            hinweis = text.split(" – Hinweise: ", 1)[1] if " – Hinweise: " in text else ""
            try:
                self.nachfrage("Jetzt armieren?",
                               "Vorprüfung bestanden. Danach reagieren die Motoren auf den Controller."
                               + ("\n\nHinweise der Vorprüfung (bitte ansehen):\n" + hinweis if hinweis else ""),
                               ["Nein", "Ja, armieren"], lambda wahl: self.antwort(wahl, nr))
            except Exception as e:                             # nothing may get stuck in "frage"
                ra.melde("Arm-Knopf: Nachfrage nicht moeglich\n" + traceback.format_exc(limit=4))
                self.antwort(0, nr)
                self.status("Nachfrage-Fenster ging nicht auf (%s) – nicht armiert" % e, "schlecht")
            return False

        def nachfrage(self, titel, text, knoepfe, rueckruf):
            """Own small confirmation window: buttons mouse ONLY (not focusable), so that space/arrow keys
            of the keyboard control trigger nothing (review M3). Closing = button 0. rueckruf(wahl) exactly once."""
            w = Gtk.Window(title=T(titel), transient_for=self, modal=True, resizable=False)
            w.add_css_class("rov-anzeige")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            for rand in ("top", "bottom", "start", "end"):
                getattr(box, f"set_margin_{rand}")(14)
            kopf = Gtk.Label(label=T(titel), xalign=0)
            kopf.add_css_class("nachfrage-titel")
            box.append(kopf)
            box.append(Gtk.Label(label=T(text), xalign=0, wrap=True, max_width_chars=60))
            reihe = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
            erledigt = []

            def waehle(wahl, zu=True):
                if erledigt:
                    return
                erledigt.append(wahl)
                if zu:                                         # with the close cross GTK closes the window itself
                    w.destroy()
                rueckruf(wahl)

            alle = []
            for i, beschriftung in enumerate(knoepfe):
                k = Gtk.Button(label=T(beschriftung))
                k.set_css_classes(["werkzeug"])
                k.set_focusable(False)
                k.set_focus_on_click(False)
                k.set_sensitive(False)                         # only after 1 s: no click-through (review 2, G8)
                k.connect("clicked", lambda _k, i=i: waehle(i))
                reihe.append(k)
                alle.append(k)
            box.append(reihe)
            w.set_child(box)
            w.connect("close-request", lambda _w: (waehle(0, zu=False), False)[1])

            def freigeben():
                if not erledigt:
                    for k in alle:
                        k.set_sensitive(True)
                return False
            GLib.timeout_add(NACHFRAGE_SPERRE_MS, freigeben)
            w.present()

        def steuerung_ruhig(self):
            """On "Yes" once more (review H1): control commands arrive fresh and z is at rest (500).
            Returns None if everything is fine, otherwise the reason."""
            s = self.extra.get("steuerung") if self.zustand is not None else None
            if s is None or time.monotonic() - s[2] > MC_FRISCH_S:
                return "keine frischen Steuerbefehle von Cockpit"
            if self.mc_rate is None or self.mc_rate < MIN_RATE:
                return "Steuerbefehle kommen nicht an (Rate zu klein)"
            if self.mc_z is None or abs(self.mc_z - Z_RUHE) > Z_TOLERANZ:
                return f"z = {self.mc_z} statt {Z_RUHE} (z = 0 wäre Vollgas abwärts)"
            a = self.mc_achsen or {}                           # review 2, M1: all axes that drive the motors
            schief = [f"{k} = {a.get(k)}" for k in ("x", "y", "r", "t")
                      if a.get(k) is None or abs(a[k]) > ACHSEN_TOLERANZ]
            if schief:
                return "Steuerung nicht in Ruhe: " + ", ".join(schief) + " (Stick/Taste losgelassen?)"
            return None

        def antwort(self, wahl, nr):
            if nr != self.arm_nr or self.beschaeftigt != "frage":   # outdated confirmation (e.g. after DISARM)
                ra.melde("Arm-Knopf: veraltete Antwort verworfen")
                return False
            self.beschaeftigt = None
            if wahl != 1:
                ra.melde("Arm-Knopf: Nachfrage mit Nein beantwortet")
                self.status("nicht armiert (Nein)")
                self.knopf_zeigen()
                self.werkzeuge_zeigen()
                return False
            zu_alt = self.vorpruefung_zeit is None or time.monotonic() - self.vorpruefung_zeit > VORPRUEFUNG_GILT_S
            if not self.frisch() or self.zustand["armiert"] or zu_alt or self.aus is not None:
                self.status("nicht armiert: Zustand geändert oder Vorprüfung älter als %d s – bitte neu"
                            % VORPRUEFUNG_GILT_S, "schlecht")
                self.knopf_zeigen()
                self.werkzeuge_zeigen()
                return False
            grund = self.steuerung_ruhig()
            if grund is not None:
                ra.melde("Arm-Knopf: beim Ja abgelehnt: " + grund)
                self.status("nicht armiert: " + grund + " – bitte neu prüfen", "schlecht")
                self.knopf_zeigen()
                self.werkzeuge_zeigen()
                return False
            self.beschaeftigt = "sende"
            self.status("Arm-Befehl gesendet – warte auf ArduSub …", "warte")
            self.knopf_zeigen()
            threading.Thread(target=self.arm_lauf, args=(nr,), daemon=True, name="armieren").start()
            return False

        def arm_lauf(self, nr):
            fehler = None
            try:
                arm_befehl(True)
            except Exception as e:                             # may have arrived anyway (timeout) -> watch
                fehler = str(e)
            ra.melde("Arm-Knopf: ARM-Befehl gesendet (ohne Force)" if fehler is None else
                     "Arm-Knopf: Senden meldet Fehler: %s - beobachte trotzdem" % fehler)
            ende = time.monotonic() + ARM_WARTE_S
            while time.monotonic() < ende:
                z = self.zustand
                if z is not None and z["armiert"]:
                    GLib.idle_add(self.arm_ende, nr, "ARMIERT – zum Stoppen DISARM drücken", "gut")
                    return
                time.sleep(0.2)
            if fehler is not None:
                GLib.idle_add(self.arm_ende, nr, "Senden fehlgeschlagen (%s) – ROV meldet nicht armiert" % fehler[:120],
                              "schlecht")
                return
            GLib.idle_add(self.arm_ende, nr, "ArduSub hat NICHT armiert (" + arm_grund() + ")", "schlecht")

        def arm_ende(self, nr, text, art):
            ra.melde("Arm-Knopf: " + text)
            if nr != self.arm_nr:                              # DISARM clicked in the meantime: only report
                return False
            self.beschaeftigt = None
            self.status(text, art)
            self.knopf_zeigen()
            self.werkzeuge_zeigen()
            return False

        def disarm_ende(self, text, art):
            """End of the DISARM run: does NOT change beschaeftigt (that belongs to the arm attempt)."""
            ra.melde("Arm-Knopf: " + text)
            self.status(text, art)
            self.knopf_zeigen()
            self.werkzeuge_zeigen()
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
                        GLib.idle_add(self.disarm_ende, "DISARMIERT", "gut")
                        return
                    time.sleep(0.1)
            GLib.idle_add(self.disarm_ende, "DISARM NICHT BESTÄTIGT – sofort in Cockpit disarmen!", "schlecht")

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
    en = SPRACHE == "en"
    print(f"{'Header' if en else 'Kopf'}: {T(kopf[0])}  schrift #{css_farbe(kopf[1])} hinten #{css_farbe(kopf[2])}")
    for titel, t, schrift, hinten in kacheln_berechnen(seiten, w is not None, ("(nur im Fenster)", ra.WEISS, ra.GRAU)):
        print(f"  [{T(titel)}] {T(schoen(t))}  hinten #{css_farbe(hinten)}")
    for nr, zeilen in enumerate(seiten):
        print(f"--- {'Page' if en else 'Seite'} {nr + 1}: {T(schoen(ra.SEITEN[nr]))}")
        for t, schrift, hinten in zeilen:
            print(f"  {T(schoen(t)):<28} schrift #{css_farbe(schrift)} hinten #{css_farbe(hinten)}")
    return 0


if __name__ == "__main__":
    sprache_waehlen(sys.argv)
    sys.exit(text(sys.argv) if "--text" in sys.argv else gui(sys.argv))
