#!/usr/bin/env python3
"""ROV display on the Nextion NX3224T028 (2.8 inch, 320x240), using the Arduino Uno as a bridge.
Version 4 (2026-11-13, written with Claude): findings of independent reviews incorporated.
In this repository it serves as the library behind rov_anzeige_fenster.py (the Arduino sketch is not included).
Three pages (Overview, Details, Network), advances automatically every 10 s; tapping also advances.

SAFETY
- Only READS the ROV: GET requests to mavlink2rest and BlueOS (Pi temperature, Pi load), ping to the sonars.
  NEVER sends anything to the ROV.
- Nothing is stored permanently on the display (no bauds=, dims=, wepo). The timers of the old display
  program are only paused (until the next power-up), its buttons are disabled (tsw 255,0).
  Every 5 s this is repeated and the whole screen is resent (recovers from lost commands and display restarts).
- The Uno itself shows "KEINE DATEN - BILD ALT" (no data - stale image) if nothing arrives from the laptop
  for 4 s (crash, suspend).
- ARMED is shown on every page (red header line). On a leak the display jumps to the overview and stays there.
- Stale data: ARMED and leak are shown orange with '?', not green. A leak reported before a connection loss
  stays visible.
- "KEIN LECK GEMELDET" (no leak reported) only means: no leak message seen (mavlink2rest keeps only the
  latest status message). The primary alarm remains Cockpit.

Start (Nextion display on the Uno; the window version is rov_anzeige_fenster.py):
       sg dialout -c "python3 -I rov_anzeige.py"
       --einmal = draw one frame, then exit (for testing; the Uno marks it as stale after 4 s)
"""
import json, os, signal, subprocess, sys, termios, time, traceback, urllib.request
import serial

PORTS = ("/dev/ttyUSB0", "/dev/ttyUSB1")             # ttyUSB1: after unplugging while the port is still open
BASIS = "http://192.168.2.2"
FAHRZEUG = BASIS + "/mavlink2rest/v1/mavlink/vehicles/1"
PI_TEMP = BASIS + "/system-information/system/temperature"
PI_CPU = BASIS + "/system-information/system/cpu"
SONARE = (("links", "192.168.2.92"), ("rechts", "192.168.2.93"))
ENDE = b"\xff\xff\xff"
WAECHTER_AUS = b"\x00"                               # Uno: clean exit, no "KEINE DATEN" warning
# Colours in Nextion RGB565 format
SCHWARZ, WEISS, GRUEN, ROT, GELB, ORANGE, GRAU, BLAU = 0, 65535, 2016, 63488, 65504, 64512, 33808, 10
MODI = {0: "STABILIZE", 1: "ACRO", 2: "DEPTH HOLD", 3: "AUTO", 4: "GUIDED", 7: "CIRCLE", 9: "SURFACE",
        16: "POSHOLD", 19: "MANUAL", 20: "MOTOR DETECT", 21: "SURFTRAK"}
SEITEN = ("Uebersicht", "Details", "Netz")
ZEILE_H, ZEILE_ABSTAND = 32, 34          # 7 lines x 34 px = 238 px
LECK_HALTEN_S = 45                       # ArduSub repeats every ~20 s; 45 s bridges one missed repetition
LECK_UNSICHER_S = 25                     # at startup the last message was "Leak": show "LECK?" for this long
LECK_MERKEN_S = 600                      # without connection: keep reporting a leak from the last 10 min
WECHSEL_S = 10                           # switch to the next page automatically (user request 2026-11-13)
OFFLINE_PAUSE_S = 5                      # ROV off: only query every 5 s (each request waits up to 1.5 s)
PRUEF_S = 5                              # every 5 s: check page, repeat takeover, resend everything
ALTE_ZEITGEBER = ("tm0", "tm1", "tm2", "tm3", "tm4")
UEBERNAHME = (("bkcmd=0", "sleep=0") + tuple(f"{t}.en=0" for t in ALTE_ZEITGEBER)
              + ("thsp=0", "tsw 255,0", "sendxy=1"))


class DisplayFehlt(Exception):
    pass


def melde(text):
    print(time.strftime("%T"), text, flush=True)


def hole(url, frist=1.5):
    with urllib.request.urlopen(url, timeout=frist) as r:       # GET only
        return json.loads(r.read(500_000))


def zahl(x, stellen):
    s = f"{x:.{stellen}f}"
    if s.startswith("-") and float(s) == 0:
        s = s[1:]                                                       # no "-0,0"
    return s.replace(".", ",")


class Display:
    """Talks to the Nextion via the Uno bridge (9600 baud). Display responses end with FF FF FF."""

    def __init__(self, port=None):
        port = port or next((p for p in PORTS if os.path.exists(p)), PORTS[0])
        try:
            self.s = serial.Serial(port, 9600, timeout=0.1, exclusive=True)   # opening resets the Uno
        except serial.SerialException as e:
            if "lock" in str(e).lower():
                raise SystemExit("Die ROV-Anzeige laeuft schon (anderes Fenster).") from e
            raise
        try:
            self._start()
        except BaseException:
            self.s.close()
            raise

    def _start(self):
        meldung, ende = b"", time.monotonic() + 5
        while time.monotonic() < ende and b"\n" not in meldung:
            meldung += self.s.read(64)
        text = meldung.decode("latin-1", "replace").strip()
        if not text.startswith("BRUECKE NEXTION") or text.endswith(" 0"):
            raise DisplayFehlt(f"Display antwortet nicht (Uno meldet: {text or 'nichts'})")
        self.puffer, self.beruehrt, self.gedrueckt, self.antwort_seite = b"", 0, False, None
        self.alt, self.seite_nr, self.stumm = {}, None, 0
        self.warte_auf_ruhe()
        self.uebernehmen()

    # --- Input and output ---
    def _einlesen(self):
        n = self.s.in_waiting
        if n:
            self.puffer += self.s.read(n)
        while ENDE in self.puffer:
            r, self.puffer = self.puffer.split(ENDE, 1)
            # parse from the end: a garbled remainder in front of a message then cannot hide it
            if len(r) >= 6 and r[-6] in (0x67, 0x68) and r[-5] <= 1 and r[-3] <= 1 and r[-1] in (0, 1):
                if r[-1] == 1:
                    self.beruehrt += 1
                    self.gedrueckt = True
                else:
                    if not self.gedrueckt:
                        self.beruehrt += 1                              # press event lost: count the release
                    self.gedrueckt = False
            elif len(r) >= 2 and r[-2] == 0x66:
                self.antwort_seite = r[-1]
        if len(self.puffer) > 2000:
            self.puffer = b""

    def befehl(self, text):
        self.s.write(text.encode("latin-1", "replace") + ENDE)
        self.s.flush()
        time.sleep((len(text) + 3) * 0.00105 + 0.005)                  # no faster than 9600 baud
        self._einlesen()

    def seite(self):
        self.antwort_seite = None
        self.befehl("sendme")
        ende = time.monotonic() + 0.6
        while self.antwort_seite is None and time.monotonic() < ende:
            time.sleep(0.02)
            self._einlesen()
        return self.antwort_seite

    def beruehrungen(self):
        self._einlesen()
        n, self.beruehrt = self.beruehrt, 0
        return n

    # --- Screen drawing ---
    def warte_auf_ruhe(self, frist=15):
        """The old display program switches pages by itself after startup - wait until the page stays the same for 2 s."""
        ende, letzte, gleich = time.monotonic() + frist, None, 0
        while time.monotonic() < ende and gleich < 4:
            p = self.seite()
            gleich = gleich + 1 if (p is not None and p == letzte) else 0
            letzte = p
            time.sleep(0.5)

    def uebernehmen(self, voll=True):
        """Silence the old program (only until the display restarts). voll=False: no clearing, just resend
        everything - lauf() does this every 5 s, recovering from lost commands and unnoticed display restarts."""
        for b in UEBERNAHME:
            self.befehl(b)
        if voll:
            self.seite_nr = self.seite()
            self.befehl(f"fill 0,0,320,240,{SCHWARZ}")
            melde(f"Display uebernommen (Seite {self.seite_nr} des alten Programms)")
        self.alt = {}

    def neu(self):
        self.alt = {}                                                   # each line overwrites its whole field

    def zeile(self, nr, text, schrift, hinten):
        if self.alt.get(nr) == (text, schrift, hinten):
            return                                                      # redraw only what changed
        self.alt[nr] = (text, schrift, hinten)
        t = text.replace('"', "'")
        self.befehl(f'xstr 0,{nr * ZEILE_ABSTAND},320,{ZEILE_H},0,{schrift},{hinten},1,1,1,"{t}"')

    def einzelbild(self):
        self.zeile(0, "EINZELBILD - NICHT AKTUELL", WEISS, GRAU)

    def schluss(self):
        try:
            self.befehl(f"fill 0,0,320,240,{SCHWARZ}")
            self.alt = {}
            self.zeile(3, "ANZEIGE BEENDET", WEISS, GRAU)
            self.s.write(WAECHTER_AUS)
            self.s.flush()
        finally:
            self.s.close()


class ROV:
    """Reads the ROV. Freshness only via counter differences (the Pi clock is unreliable)."""

    def __init__(self):
        self.hb_zaehler, self.hb_still = None, 0
        self.st_zaehler = None
        self.leck_bis = self.leck_unsicher_bis = -1e9
        self.leck_zuletzt = None                                        # (monotonic, "HH:MM") of the last leak message
        self.pi_temp, self.pi_last, self.pi_zeit = None, None, -1e9
        self.sonar = {ip: None for _, ip in SONARE}
        self.ping_laeuft, self.ping_zeit = {}, -1e9
        self.offline_bis = -1e9
        self.war_weg = False                                            # connection was interrupted

    def _pinge(self):
        """Ping the sonars every 5 s without waiting (result is collected in the next round)."""
        for ip, p in list(self.ping_laeuft.items()):
            if p.poll() is not None:
                self.sonar[ip] = p.returncode == 0
                del self.ping_laeuft[ip]
        jetzt = time.monotonic()
        if not self.ping_laeuft and jetzt - self.ping_zeit >= 5:
            self.ping_zeit = jetzt
            for _, ip in SONARE:
                try:
                    self.ping_laeuft[ip] = subprocess.Popen(["ping", "-c", "1", "-W", "1", ip],
                                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except OSError:
                    self.sonar[ip] = None

    def sonar_an(self):
        return any(self.sonar.values())

    def leck_kuerzlich(self):
        return self.leck_zuletzt is not None and time.monotonic() - self.leck_zuletzt[0] < LECK_MERKEN_S

    def lies(self):
        self._pinge()
        t0 = time.monotonic()
        if t0 < self.offline_bis:
            return None                                                 # ROV off: don't wait 1.5 s every second
        try:
            m = hole(FAHRZEUG)["components"]["1"]["messages"]
        except Exception:
            self.offline_bis = time.monotonic() + OFFLINE_PAUSE_S       # counter values are kept
            self.war_weg = True
            return None
        jetzt = time.monotonic()
        antwort_ms = (jetzt - t0) * 1000
        if self.war_weg:
            self.war_weg = False
            if self.leck_kuerzlich():                                   # leak before the dropout: after reconnecting, not
                self.leck_bis = max(self.leck_bis, jetzt + LECK_HALTEN_S)   # green right away, wait for ArduSub
        hb = m.get("HEARTBEAT", {})
        z = hb.get("status", {}).get("time", {}).get("counter")
        self.hb_still = self.hb_still + 1 if (z is not None and z == self.hb_zaehler) else 0
        self.hb_zaehler = z
        st = m.get("STATUSTEXT", {})
        sz = st.get("status", {}).get("time", {}).get("counter")
        text = st.get("message", {}).get("text", "")
        text = ("".join(text) if isinstance(text, list) else str(text)).replace("\x00", "")
        if self.st_zaehler is None:
            if "Leak" in text:                                          # first query: old or ongoing message?
                self.leck_unsicher_bis = jetzt + LECK_UNSICHER_S
        elif sz != self.st_zaehler and "Leak" in text:
            self.leck_bis = jetzt + LECK_HALTEN_S
            self.leck_zuletzt = (jetzt, time.strftime("%H:%M"))
            self.leck_unsicher_bis = -1e9
        self.st_zaehler = sz
        if jetzt - self.pi_zeit >= 5:
            self.pi_zeit = jetzt
            try:
                self.pi_temp = float(hole(PI_TEMP)[0]["temperature"])
            except Exception:
                self.pi_temp = None
            try:
                cpus = hole(PI_CPU)
                self.pi_last = sum(float(c["usage"]) for c in cpus) / len(cpus)
            except Exception:
                self.pi_last = None
        msg = lambda name: m.get(name, {}).get("message", {})
        innen, wasser, lage = msg("SCALED_PRESSURE"), msg("SCALED_PRESSURE2"), msg("ATTITUDE")
        return {
            "frisch": z is not None and self.hb_still < 3,
            "armiert": bool(msg("HEARTBEAT").get("base_mode", {}).get("bits", 0) & 128),
            "modus": MODI.get(msg("HEARTBEAT").get("custom_mode"), "?"),
            "volt": msg("SYS_STATUS").get("voltage_battery", 0) / 1000,
            # Depth from AHRS2 (barometer, same as Cockpit). VFR_HUD.alt stays frozen on ArduSub without GPS.
            "tiefe": 0.0 - msg("AHRS2").get("altitude", 0.0),
            "kurs": msg("VFR_HUD").get("heading"),
            "steigen": msg("VFR_HUD").get("climb"),
            "leck": jetzt < self.leck_bis,
            "leck_unsicher": jetzt < self.leck_unsicher_bis,
            "pi": self.pi_temp,
            "pi_last": self.pi_last,
            "innen_hpa": innen.get("press_abs"), "innen_c": (innen["temperature"] / 100) if "temperature" in innen else None,
            "wasser_hpa": wasser.get("press_abs"), "wasser_c": (wasser["temperature"] / 100) if "temperature" in wasser else None,
            "rollen": lage.get("roll"), "nicken": lage.get("pitch"),
            "laufzeit_s": (msg("SYSTEM_TIME").get("time_boot_ms") or 0) / 1000 or None,
            "antwort_ms": antwort_ms,
        }


# --- Pages (texts at most ~26 characters, otherwise font 0 cuts them off) ---
def kopf(d, nr, w):
    uhr = time.strftime('%H:%M:%S')
    if w is not None and w["armiert"]:
        d.zeile(0, f"ARMIERT  {uhr}  {nr + 1}/3", WEISS, ROT)          # visible on EVERY page
    else:
        d.zeile(0, f"{SEITEN[nr]}  {uhr}  {nr + 1}/3", WEISS, BLAU)


def leer(d, ab):
    for nr in range(ab, 7):
        d.zeile(nr, "--", WEISS, GRAU)


def ohne_verbindung(d, rov):
    d.zeile(1, "KEINE VERBINDUNG", WEISS, ROT)
    if rov.sonar_an():
        d.zeile(2, "SONARE AN = AKKU DRAN", SCHWARZ, ORANGE)
    else:
        d.zeile(2, "--", WEISS, GRAU)
    if rov.leck_kuerzlich():
        d.zeile(3, f"LECK GEMELDET {rov.leck_zuletzt[1]}", WEISS, ROT)
        leer(d, 4)
    else:
        leer(d, 3)


def wert(x, stellen, einheit=""):
    return "--" if x is None else zahl(x, stellen) + einheit


def seite_uebersicht(d, w, rov):
    kopf(d, 0, w)
    if w is None:
        return ohne_verbindung(d, rov)
    f = w["frisch"]
    d.zeile(1, "VERBUNDEN" if f else "DATEN ALT", SCHWARZ, GRUEN if f else ORANGE)
    if w["armiert"]:
        d.zeile(2, "ARMIERT" if f else "ARMIERT (Daten alt)", WEISS, ROT)
    elif f:
        d.zeile(2, "NICHT ARMIERT", SCHWARZ, GRUEN)
    else:
        d.zeile(2, "ARMIERT ? (Daten alt)", SCHWARZ, ORANGE)
    v = w["volt"]
    if not f:
        d.zeile(3, f"Akku {zahl(v, 2)} V (alt)", WEISS, GRAU)
    else:
        d.zeile(3, f"Akku {zahl(v, 2)} V", SCHWARZ if v >= 14.4 else WEISS,
                GRUEN if v >= 15.2 else GELB if v >= 14.4 else ROT)
    t = w["pi"]
    if t is None:
        d.zeile(4, "Pi-Temperatur --", WEISS, GRAU)
    elif not f:
        d.zeile(4, f"Pi-Temperatur {t:.0f} C (alt)", WEISS, GRAU)
    else:
        d.zeile(4, f"Pi-Temperatur {t:.0f} C", WEISS if t >= 80 else SCHWARZ,
                ROT if t >= 80 else GELB if t >= 70 else GRUEN)
    if w["leck"]:
        d.zeile(5, "LECK!", WEISS, ROT)
    elif not f and rov.leck_kuerzlich():                                # leak, then data froze
        d.zeile(5, f"LECK GEMELDET {rov.leck_zuletzt[1]}", WEISS, ROT)
    elif w["leck_unsicher"]:
        d.zeile(5, "LECK? (alte Meldung)", SCHWARZ, ORANGE)
    elif f:
        d.zeile(5, "KEIN LECK GEMELDET", SCHWARZ, GRUEN)
    else:
        d.zeile(5, "LECK ? (Daten alt)", SCHWARZ, ORANGE)
    d.zeile(6, f"Tiefe {zahl(w['tiefe'], 1)} m  {w['modus']}", WEISS, GRAU)


def seite_details(d, w, rov):
    kopf(d, 1, w)
    if w is None:
        return ohne_verbindung(d, rov)
    d.zeile(1, f"Innen {wert(w['innen_hpa'], 0)} hPa {wert(w['innen_c'], 1)} C", WEISS, GRAU)
    d.zeile(2, f"Wasser {wert(w['wasser_hpa'], 0)} hPa {wert(w['wasser_c'], 1)} C", WEISS, GRAU)
    grad = lambda r: None if r is None else r * 57.29578
    d.zeile(3, f"Lage R {wert(grad(w['rollen']), 1)} N {wert(grad(w['nicken']), 1)}", WEISS, GRAU)
    kurs = "--" if w["kurs"] is None else str(w["kurs"])
    d.zeile(4, f"Kurs {kurs}  Steig {wert(w['steigen'], 2)}", WEISS, GRAU)
    s = w["laufzeit_s"]
    d.zeile(5, "ArduSub laeuft --" if s is None else f"ArduSub laeuft {int(s // 3600)} h {int(s % 3600 // 60)} min",
            WEISS, GRAU)
    d.zeile(6, f"Modus {w['modus']}", WEISS, GRAU)


def seite_netz(d, w, rov):
    kopf(d, 2, w)
    d.zeile(1, "KEINE VERBINDUNG" if w is None else f"Antwortzeit {w['antwort_ms']:.0f} ms",
            WEISS if w is None else SCHWARZ, ROT if w is None else GRUEN)
    for i, (name, ip) in enumerate(SONARE):
        da = rov.sonar[ip]
        d.zeile(2 + i, f"Sonar {name}: " + ("--" if da is None else "da" if da else "weg"),
                SCHWARZ if da else WEISS, GRAU if da is None else GRUEN if da else ROT)
    last = None if w is None else w["pi_last"]
    d.zeile(4, f"Pi-Last {wert(last, 0)} %", WEISS, GRAU)
    d.zeile(5, "--" if w is None else ("Heartbeat frisch" if w["frisch"] else "Heartbeat ALT"),
            WEISS if w is None or not w["frisch"] else SCHWARZ, GRAU if w is None else GRUEN if w["frisch"] else ORANGE)
    d.zeile(6, "Antippen = naechste Seite", WEISS, GRAU)


ZEICHNER = (seite_uebersicht, seite_details, seite_netz)


def lauf(d, rov, einmal=False):
    """Poll data once per second and taps 10 times per second, switch to the next page every WECHSEL_S seconds,
    check the display and resend everything every PRUEF_S seconds."""
    jetzt = time.monotonic()
    seite, seit_wechsel, letzte_pruefung, letzte_daten, w = 0, jetzt, jetzt, None, None
    while True:
        jetzt = time.monotonic()
        if jetzt - letzte_pruefung >= PRUEF_S:
            letzte_pruefung = jetzt
            p = d.seite()
            if p is None:
                d.stumm += 1
                if d.stumm == 2:
                    melde("WARNUNG: Display antwortet nicht - Bild kann veraltet sein (Kabel A0/A1?)")
                d.uebernehmen(voll=False)
            elif p != d.seite_nr:
                d.stumm = 0
                d.uebernehmen()                                         # old program has switched pages
            else:
                d.stumm = 0
                d.uebernehmen(voll=False)
        neu = letzte_daten is None or jetzt - letzte_daten >= 1.0
        if neu:
            w, letzte_daten = rov.lies(), jetzt
        n = d.beruehrungen()
        leck = w["leck"] if (w is not None and w["frisch"]) else rov.leck_kuerzlich()
        if leck and seite != 0:                                         # on a leak jump to the overview at once ...
            seite, neu = 0, True
            d.neu()
        if leck:
            seit_wechsel = time.monotonic()                             # ... and stay there as long as it leaks
        elif n or time.monotonic() - seit_wechsel >= WECHSEL_S:
            seite, seit_wechsel, neu = (seite + max(n, 1)) % len(ZEICHNER), time.monotonic(), True
            d.neu()
            if n:
                melde(f"Antippen -> Seite {SEITEN[seite]}")
        if neu or not d.alt:
            ZEICHNER[seite](d, w, rov)
        if einmal:
            d.einzelbild()
            return
        time.sleep(0.1)


def main():
    def ende(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, ende)
    signal.signal(signal.SIGHUP, ende)                            # window closed
    einmal = "--einmal" in sys.argv
    rov = ROV()
    melde("ROV-Anzeige startet (liest das ROV nur, schickt nichts hin). Fenster schliessen = beenden.")
    while True:
        d = None
        try:
            d = Display()
            lauf(d, rov, einmal)
            d.s.close()
            return
        except (KeyboardInterrupt, SystemExit) as e:
            if isinstance(e, SystemExit) and isinstance(e.code, str):
                melde(e.code)                                     # e.g. "laeuft schon" (already running)
            if d is not None and d.s.is_open:
                try:
                    d.schluss()
                except Exception:
                    pass
            melde("ROV-Anzeige beendet")
            return
        except (DisplayFehlt, serial.SerialException, OSError, termios.error) as e:
            melde(f"Uno/Display nicht bereit ({e}) - neuer Versuch in 5 s")
        except Exception:
            # no schluss(): "ANZEIGE BEENDET" would be wrong, the next attempt follows right away;
            # if it does not come, the Uno itself shows "KEINE DATEN - BILD ALT" after 4 s
            melde("UNERWARTETER FEHLER - neuer Versuch in 5 s\n" + traceback.format_exc(limit=4))
        if d is not None and d.s.is_open:
            try:
                d.s.close()
            except Exception:
                pass
        if einmal:
            return
        time.sleep(5)


if __name__ == "__main__":
    main()
