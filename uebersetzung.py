#!/usr/bin/env python3
"""English display texts for the ROV display window (11.12.2026, Claude).

The program (rov_anzeige_fenster.py, rov_anzeige.py) works with German texts internally. This module only
returns the English version of a text as it becomes VISIBLE in the window (i.e. AFTER schoen(): with umlauts
and degree signs). The window calls it through T() when the language is English (system language or --lang en).

    englisch(text) -> str | None
        1. empty text or text without letters ("--", "…", "12:34:56") -> returned unchanged
        2. FEST: exact texts
        3. MUSTER: texts with numbers or inserted parts (fullmatch, in order)
        Match -> English text; numbers with a decimal comma become a decimal point (15,80 V -> 15.80 V).
        No match -> None (the caller then shows the German text and logs it once).

Inserted parts that the window builds itself (reasons from steuerung_ruhig(), arm_grund(), sonar left/right,
controller/tastatur) are translated too. Parts from outside (reasons and hints from vor_dem_armieren,
Python error texts, ROV messages, flight modes) stay unchanged.

Terms as in the README (pre-arm check, battery, sonars, control input, unplug the battery, shut down, reboot,
Pi load, response time). Safety texts: literal rather than elegant.
"DISARM" stays "DISARM" (checked by selbsttest()). The window does NOT decide by the displayed text but by
the remembered German text (beschrifte()/text_von() in rov_anzeige_fenster.py).

Standard library only. Self-test:  python3 -I -B uebersetzung.py   ->  "SELBSTTEST OK (n)", exit 0
"""
import os
import re
import sys


# ---------------------------------------------------------------- fixed texts ----------------------------------
FEST: dict[str, str] = {
    # window title, banner "no data"
    "ROV-Anzeige": "ROV Display",
    "KEINE DATEN - BILD ALT": "NO DATA - VALUES OUTDATED",
    # titles of the tiles (KACHELN) and of the cards / pages (SEITEN after schoen(), cards in capitals)
    "ZUSTAND": "STATE",
    "AKKU": "BATTERY",
    "LECK": "LEAK",
    "TIEFE / MODUS": "DEPTH / MODE",
    "STEUERUNG": "CONTROL INPUT",
    "PI-TEMPERATUR": "PI TEMPERATURE",
    "Übersicht": "Overview",
    "Details": "Details",
    "Netz": "Network",
    "ÜBERSICHT": "OVERVIEW",
    "DETAILS": "DETAILS",
    "NETZ": "NETWORK",
    # tile STATE
    "KEINE VERBINDUNG": "NO CONNECTION",
    "ARMIERT": "ARMED",
    "ARMIERT (Daten alt)": "ARMED (data old)",
    "NICHT ARMIERT": "DISARMED",
    "ARMIERT ? (Daten alt)": "ARMED ? (data old)",
    # tile LEAK
    "LECK!": "LEAK!",
    "LECK? (alte Meldung)": "LEAK? (old message)",
    "KEIN LECK GEMELDET": "NO LEAK REPORTED",
    "LECK ? (Daten alt)": "LEAK ? (data old)",
    # tile CONTROL INPUT (steuerung_bewerten)
    "KEINE BEFEHLE": "NO COMMANDS",
    "z = 0 – NICHT ARMIEREN": "z = 0 – DO NOT ARM",
    # cards DETAILS / NETWORK: DETAIL_PLATZHALTER and fixed lines
    "Innen -- hPa -- °C": "Inside -- hPa -- °C",
    "Wasser -- hPa -- °C": "Water -- hPa -- °C",
    "Lage R -- N --": "Attitude R -- P --",
    "Kurs --  Steig --": "Heading --  Climb --",
    "ArduSub läuft --": "ArduSub uptime --",
    "Antwortzeit --": "Response time --",
    "Heartbeat frisch": "Heartbeat fresh",
    "Heartbeat ALT": "Heartbeat OLD",
    "Heartbeat --": "Heartbeat --",
    # arm button (DISARM stays DISARM!)
    "ARMIEREN": "ARM",
    "ARMIEREN?": "ARM?",
    "PRÜFE …": "CHECKING …",
    "ARMIERE …": "ARMING …",
    "DISARM": "DISARM",
    # tool buttons (werkzeuge_zeigen)
    "ROV herunterfahren …": "Shut down ROV …",
    "Herunterfahren läuft …": "Shutdown in progress …",
    "Herunterfahren (Armieren läuft)": "Shutdown (arming in progress)",
    "Herunterfahren (erst DISARM)": "Shutdown (DISARM first)",
    "Herunterfahren (ROV nicht da)": "Shutdown (ROV not present)",
    "Controller starten": "Start gamepad",
    "Controller beenden": "Stop gamepad",
    "Controller (Tastatur läuft)": "Gamepad (keyboard running)",
    "Controller (erst DISARM)": "Gamepad (DISARM first)",
    "Tastatursteuerung starten": "Start keyboard control",
    "Tastatursteuerung läuft": "Keyboard control running",
    "Tastatur (Controller läuft)": "Keyboard (gamepad running)",
    "Tastatur (erst DISARM)": "Keyboard (DISARM first)",
    # Tooltips
    "Armieren: erst Vorprüfung, dann Nachfrage. Armiert: DISARM (ein Klick).":
        "Arming: pre-arm check first, then confirmation. Armed: DISARM (one click).",
    "Herunterfahren oder Neustart (mit Nachfrage). Danach zeigt das Fenster, wann der Akku ab ist.":
        "Shutdown or reboot (with confirmation). Afterwards the window shows when the battery is unplugged.",
    "Übersetzer für den Bluetooth-Controller an/aus": "Translator for the Bluetooth gamepad on/off",
    "Tastatursteuerung starten (nie zugleich mit Controller)":
        "Start keyboard control (never together with the gamepad)",
    # banner (banner_zeigen, aus_takt, aus_antwort, aus_gesendet)
    "JETZT AKKU ABZIEHEN\nDer Pi ist aus – Sonare und Elektronik hängen weiter am Akku. Das Fenster merkt, "
    "wenn er ab ist.":
        "UNPLUG THE BATTERY NOW\nThe Pi is off – sonars and electronics are still connected to the battery. "
        "The window notices when it is unplugged.",
    "JETZT AKKU ABZIEHEN\n(Die Sonare antworteten vorher nicht – bitte selbst nachsehen.)":
        "UNPLUG THE BATTERY NOW\n(The sonars did not answer before – please check yourself.)",
    "✓ Sonare still – der Akku ist sehr wahrscheinlich ab (oder das Kabel ist getrennt). Bitte kurz nachsehen.":
        "✓ Sonars silent – the battery is most likely unplugged (or the cable is disconnected). "
        "Please check briefly.",
    "PI NICHT ERREICHBAR – ABER DER AKKU HÄNGT NOCH DRAN\nDie Sonare antworten. Soll das ROV aus sein: "
    "Akku jetzt abziehen.":
        "PI NOT REACHABLE – BUT THE BATTERY IS STILL CONNECTED\nThe sonars answer. If the ROV should be off: "
        "unplug the battery now.",
    "Sonare an, Pi noch nicht erreichbar – startet das ROV gerade? (1–2 min)":
        "Sonars on, Pi not reachable yet – is the ROV starting up? (1–2 min)",
    "Befehl wird gesendet …": "Sending command …",
    "Das ROV fährt herunter – bitte warten (bis 90 s) …": "The ROV is shutting down – please wait (up to 90 s) …",
    "ROV startet neu – warte, bis es wieder antwortet …": "ROV is rebooting – waiting until it answers again …",
    "Das ROV startet neu – bitte warten …": "The ROV is rebooting – please wait …",
    # status line next to the arm button: shutdown / reboot
    "Herunterfahren: keine Antwort auf den Befehl – ROV nicht hart abschalten, Zustand ansehen":
        "Shutdown: no answer to the command – do not cut the power to the ROV, check its state",
    "Herunterfahren: Ping zum Pi ging in dieser Sitzung nie – das Fenster kann nicht sehen, ob er aus ist. "
    "LEDs am Pi ansehen, erst dann Akku ab.":
        "Shutdown: ping to the Pi never worked in this session – the window cannot see whether it is off. "
        "Look at the LEDs on the Pi, only then unplug the battery.",
    "Befehl angenommen, aber der Pi antwortet nach 90 s noch – nicht hart abschalten, LEDs am Pi ansehen":
        "Command accepted, but the Pi still answers after 90 s – do not cut the power, look at the LEDs on the Pi",
    "ROV ist heruntergefahren – jetzt den Akku abziehen": "ROV has shut down – unplug the battery now",
    "Sonare still – Akku sehr wahrscheinlich ab ✓": "Sonars silent – battery most likely unplugged ✓",
    "Der Akku hängt seit 30 min noch dran! Bitte jetzt abziehen.":
        "The battery is still connected after 30 min! Please unplug it now.",
    "Neustart angenommen, aber das ROV ging nicht weg – nachsehen":
        "Reboot accepted, but the ROV did not go offline – check it",
    "Das ROV ist wieder da ✓ (Dienste brauchen evtl. noch ein paar Sekunden)":
        "The ROV is back ✓ (services may need a few more seconds)",
    "ROV meldet sich nach dem Neustart noch nicht – LEDs am Pi prüfen":
        "ROV not responding yet after the reboot – check the LEDs on the Pi",
    "nicht ausgeführt: ROV ist armiert, Armieren läuft oder es meldet sich nicht frisch":
        "not done: ROV is armed, arming in progress or it does not report fresh data",
    "ROV fährt herunter …": "ROV shutting down …",
    "ROV startet neu …": "ROV rebooting …",
    # status line: arm button
    "warte auf Daten vom ROV": "waiting for data from the ROV",
    "keine frischen Daten vom ROV – Armieren gesperrt": "no fresh data from the ROV – arming blocked",
    "ARMIERT – zum Stoppen DISARM drücken": "ARMED – press DISARM to stop",
    "DISARMIERT": "DISARMED",
    "DISARM gesendet …": "DISARM sent …",
    "DISARM NICHT BESTÄTIGT – sofort in Cockpit disarmen!": "DISARM NOT CONFIRMED – disarm in Cockpit immediately!",
    "Vorprüfung läuft (einige Sekunden) – Controller nicht anfassen …":
        "Pre-arm check running (a few seconds) – do not touch the gamepad …",
    "Vorprüfung hängt (Zeitgrenze) – nicht armiert": "Pre-arm check hangs (time limit) – not armed",
    "Vorprüfung bestanden": "Pre-arm check passed",
    "Vorprüfung bestanden – bitte bestätigen": "Pre-arm check passed – please confirm",
    "nicht armiert (Nein)": "not armed (No)",
    "Arm-Befehl gesendet – warte auf ArduSub …": "Arm command sent – waiting for ArduSub …",
    # inserted reasons that the window builds itself (steuerung_ruhig, arm_grund)
    "keine frischen Steuerbefehle von Cockpit": "no fresh control commands from Cockpit",
    "Steuerbefehle kommen nicht an (Rate zu klein)": "control commands do not arrive (rate too low)",
    "kein Grund lesbar": "no reason readable",
    # question window (title, text without hints, buttons)
    "Was soll das ROV tun?": "What should the ROV do?",
    "Abbrechen": "Cancel",
    "Neustart": "Reboot",
    "Herunterfahren": "Shut down",
    "Jetzt armieren?": "Arm now?",
    "Vorprüfung bestanden. Danach reagieren die Motoren auf den Controller.":
        "Pre-arm check passed. After arming, the motors respond to the gamepad.",
    "Nein": "No",
    "Ja, armieren": "Yes, arm",
    # message line (initial text)
    "Letzte ROV-Meldung: --": "Last ROV message: --",
}


# ---------------------------------------------------------------- patterns ---------------------------------------
def _muster(vorlage, *gruppen):
    """German template with {} for each group -> regex (fixed parts via re.escape, DOTALL)."""
    teile = vorlage.split("{}")
    if len(teile) != len(gruppen) + 1:
        raise ValueError(vorlage)
    rx = re.escape(teile[0])
    for gruppe, teil in zip(gruppen, teile[1:]):
        rx += gruppe + re.escape(teil)
    return re.compile(rx, re.S)


UHR = r"(\d\d:\d\d:\d\d)"
KOMMA = r"(-?\d+,\d+)"                     # zahl(x, stellen) with stellen >= 1
GANZ = r"(-?\d+)"                          # zahl(x, 0) or f"{x:.0f}"
WERT = r"(--|-?\d+(?:,\d+)?)"              # wert(): number or "--"
REST = r"(.*)"                             # inserted part (from outside or from the window)


def _zahl(s):
    """Plain number with decimal comma -> decimal point; everything else unchanged (parts from outside)."""
    if s and re.fullmatch(r"-?\d+,\d+", s):
        return s.replace(",", ".")
    return s


def _innen(teil):
    """Inserted part that the window builds itself: translate if possible, otherwise leave unchanged."""
    e = englisch(teil)
    return teil if e is None else e


def _sonar(m):
    seite = {"links": "left", "rechts": "right"}[m.group(1)]
    da = {"da": "present", "weg": "gone", "--": "--"}[m.group(2)]
    return f"Sonar {seite}: {da}"


def _nicht_startbar(m):
    wer = {"controller": "Gamepad", "tastatur": "Keyboard control"}[m.group(1)]
    return f"{wer} cannot be started: {m.group(2)}"


def _nicht_armiert(m):
    return "not armed: " + _innen(m.group(1)) + " – please check again"


def _ardusub_nicht(m):
    return "ArduSub did NOT arm (" + _innen(m.group(1)) + ")"


MUSTER: list[tuple[re.Pattern, object]] = [
    # header line (the only clock) - not through schoen()
    (_muster("ROV-Anzeige  {}", r"(\d\d:\d\d:\d\d|--:--:--)"), "ROV Display  \\1"),
    (_muster("ARMIERT  {}", UHR), "ARMED  \\1"),
    # tiles BATTERY / PI TEMPERATURE / DEPTH / MODE / LEAK / CONTROL INPUT
    (_muster("{} V", KOMMA), "\\1 V"),
    (_muster("{} V (alt)", KOMMA), "\\1 V (old)"),
    (_muster("{} °C", GANZ), "\\1 °C"),
    (_muster("{} °C (alt)", GANZ), "\\1 °C (old)"),
    (_muster("{} m · {}", KOMMA, r"(.+)"), "\\1 m · \\2"),                     # flight mode is already English (MODI)
    (_muster("LECK GEMELDET {}", r"(\d\d:\d\d)"), "LEAK REPORTED \\1"),
    (_muster("kommt an ({}/s)", r"(\d+)"), "arriving (\\1/s)"),
    # card DETAILS ("-- C" without degree sign if a value is missing: schoen() only adds ° after a digit)
    (_muster("Innen {} hPa {} {}", WERT, WERT, r"(°C|C)"), "Inside \\1 hPa \\2 \\3"),
    (_muster("Wasser {} hPa {} {}", WERT, WERT, r"(°C|C)"), "Water \\1 hPa \\2 \\3"),
    (_muster("Lage R {} N {}", WERT, WERT), "Attitude R \\1 P \\2"),
    (_muster("Kurs {}  Steig {}", r"(\S+)", WERT), "Heading \\1  Climb \\2"),
    (_muster("ArduSub läuft {} h {} min", r"(\d+)", r"(\d+)"), "ArduSub uptime \\1 h \\2 min"),
    # card NETWORK
    (_muster("Antwortzeit {} ms", r"(\d+)"), "Response time \\1 ms"),
    (_muster("Sonar {}: {}", r"(links|rechts)", r"(da|weg|--)"), _sonar),
    (_muster("Pi-Last {} %", r"(--|-?\d+)"), "Pi load \\1 %"),
    # banner during shutdown
    (_muster("Der Pi ist aus – noch {} s warten, dann den Akku abziehen …", r"(\d+)"),
     "The Pi is off – wait another \\1 s, then unplug the battery …"),
    # status line: shutdown / tools (Python error texts stay)
    (_muster("Das hat nicht geklappt: {} – ROV bitte nicht hart abschalten", REST),
     "That did not work: \\1 – please do not cut the power to the ROV"),
    (_muster("{} nicht startbar: {}", r"(controller|tastatur)", REST), _nicht_startbar),
    # status line: pre-arm check (reasons/hints from vor_dem_armieren stay; the window builds "Rueckgabe N")
    (_muster("Vorprüfung nicht startbar ({}) – nicht armiert", REST), "Pre-arm check cannot be started (\\1) – not armed"),
    (_muster("Vorprüfung fehlgeschlagen ({}) – nicht armiert", REST), "Pre-arm check failed (\\1) – not armed"),
    (_muster("Vorprüfung NICHT bestanden: Rückgabe {}", GANZ), "Pre-arm check NOT passed: return code \\1"),
    (_muster("Vorprüfung NICHT bestanden: {}", REST), "Pre-arm check NOT passed: \\1"),
    (_muster("Vorprüfung bestanden – Hinweise: {}", REST), "Pre-arm check passed – notes: \\1"),
    (_muster("Nachfrage-Fenster ging nicht auf ({}) – nicht armiert", REST),
     "Question window did not open (\\1) – not armed"),
    # status line: refused at "Yes" (reasons from steuerung_ruhig() are translated too)
    (_muster("nicht armiert: Zustand geändert oder Vorprüfung älter als {} s – bitte neu", r"(\d+)"),
     "not armed: state changed or pre-arm check older than \\1 s – please retry"),
    (_muster("nicht armiert: {} – bitte neu prüfen", REST), _nicht_armiert),
    (_muster("z = {} statt {} (z = 0 wäre Vollgas abwärts)", r"(\S+)", r"(\d+)"),
     "z = \\1 instead of \\2 (z = 0 would be full thrust down)"),
    (_muster("Steuerung nicht in Ruhe: {} (Stick/Taste losgelassen?)", REST),
     "Controls not at rest: \\1 (stick/key released?)"),
    # status line: result of the arm command (window builds arm_grund(); result and message come from the ROV)
    (_muster("Senden fehlgeschlagen ({}) – ROV meldet nicht armiert", REST),
     "Sending failed (\\1) – ROV reports not armed"),
    (_muster("ArduSub hat NICHT armiert ({})", REST), _ardusub_nicht),
    (_muster("Antwort {}, letzte Meldung: {}", r"(\S+)", REST), "response \\1, last message: \\2"),
    (_muster("Antwort {}", r"(\S+)"), "response \\1"),
    (_muster("letzte Meldung: {}", REST), "last message: \\1"),
    # question window with inserted parts
    (_muster("Es läuft und ist nicht armiert. Akku: {} V.\n\nHerunterfahren – danach den Akku abziehen (das "
             "Fenster zeigt, wann).\nNeustart – es kommt von allein wieder.\n\nBeides nicht im Wasser.",
             r"(--|-?\d+,\d+)"),
     "It is running and not armed. Battery: \\1 V.\n\nShut down – then unplug the battery (the window shows "
     "when).\nReboot – it comes back by itself.\n\nDo not do either of these in the water."),
    (_muster("Vorprüfung bestanden. Danach reagieren die Motoren auf den Controller.\n\nHinweise der Vorprüfung "
             "(bitte ansehen):\n{}", REST),
     "Pre-arm check passed. After arming, the motors respond to the gamepad.\n\nNotes from the pre-arm check "
     "(please read):\n\\1"),
    # message line (the ROV's text stays)
    (_muster("Letzte ROV-Meldung (älter): {}", REST), "Last ROV message (older): \\1"),
    (_muster("Letzte ROV-Meldung ({}): {}", UHR, REST), "Last ROV message (\\1): \\2"),
]

_VORLAGE = re.compile(r"\\(\d)")


def englisch(text: str) -> str | None:
    """English version of a visible window text, None without a match (see module header)."""
    if not text or not any(c.isalpha() for c in text):
        return text
    e = FEST.get(text)
    if e is not None:
        return e
    for muster, ersatz in MUSTER:
        m = muster.fullmatch(text)
        if m:
            if callable(ersatz):
                return ersatz(m)
            return _VORLAGE.sub(lambda g: _zahl(m.group(int(g.group(1))) or ""), ersatz)
    return None


# ---------------------------------------------------------------- self-test --------------------------------------
# example pairs: German texts as the window shows them (derived from rov_anzeige_fenster.py / rov_anzeige.py;
# numbers and inserted parts filled in as examples).
BEISPIELE = (
    # title, header, banner "no data"
    ("ROV-Anzeige", "ROV Display"),
    ("ROV-Anzeige  --:--:--", "ROV Display  --:--:--"),
    ("ROV-Anzeige  14:05:09", "ROV Display  14:05:09"),
    ("ARMIERT  14:05:09", "ARMED  14:05:09"),
    ("KEINE DATEN - BILD ALT", "NO DATA - VALUES OUTDATED"),
    # tile and card titles
    ("ZUSTAND", "STATE"), ("AKKU", "BATTERY"), ("LECK", "LEAK"), ("TIEFE / MODUS", "DEPTH / MODE"),
    ("STEUERUNG", "CONTROL INPUT"), ("PI-TEMPERATUR", "PI TEMPERATURE"), ("DETAILS", "DETAILS"),
    ("NETZ", "NETWORK"), ("Übersicht", "Overview"), ("Details", "Details"), ("Netz", "Network"),
    ("ÜBERSICHT", "OVERVIEW"),
    # tile values
    ("KEINE VERBINDUNG", "NO CONNECTION"), ("ARMIERT", "ARMED"), ("ARMIERT (Daten alt)", "ARMED (data old)"),
    ("NICHT ARMIERT", "DISARMED"), ("ARMIERT ? (Daten alt)", "ARMED ? (data old)"),
    ("15,80 V", "15.80 V"), ("14,12 V (alt)", "14.12 V (old)"),
    ("LECK!", "LEAK!"), ("LECK GEMELDET 13:47", "LEAK REPORTED 13:47"), ("LECK? (alte Meldung)", "LEAK? (old message)"),
    ("KEIN LECK GEMELDET", "NO LEAK REPORTED"), ("LECK ? (Daten alt)", "LEAK ? (data old)"),
    ("0,3 m · MANUAL", "0.3 m · MANUAL"), ("-1,2 m · DEPTH HOLD", "-1.2 m · DEPTH HOLD"),
    ("KEINE BEFEHLE", "NO COMMANDS"), ("z = 0 – NICHT ARMIEREN", "z = 0 – DO NOT ARM"),
    ("kommt an (25/s)", "arriving (25/s)"),
    ("55 °C", "55 °C"), ("81 °C (alt)", "81 °C (old)"),
    ("--", "--"), ("…", "…"),
    # card DETAILS
    ("Innen 1013 hPa 25,3 °C", "Inside 1013 hPa 25.3 °C"), ("Wasser 1021 hPa 17,9 °C", "Water 1021 hPa 17.9 °C"),
    ("Innen -- hPa -- C", "Inside -- hPa -- C"), ("Innen -- hPa -- °C", "Inside -- hPa -- °C"),
    ("Wasser -- hPa -- °C", "Water -- hPa -- °C"),
    ("Lage R 1,4 N -0,6", "Attitude R 1.4 P -0.6"), ("Lage R -- N --", "Attitude R -- P --"),
    ("Kurs 271  Steig -0,05", "Heading 271  Climb -0.05"), ("Kurs --  Steig --", "Heading --  Climb --"),
    ("ArduSub läuft 1 h 23 min", "ArduSub uptime 1 h 23 min"), ("ArduSub läuft --", "ArduSub uptime --"),
    # card NETWORK
    ("Antwortzeit 12 ms", "Response time 12 ms"), ("Antwortzeit --", "Response time --"),
    ("Sonar links: da", "Sonar left: present"), ("Sonar rechts: weg", "Sonar right: gone"),
    ("Sonar rechts: --", "Sonar right: --"),
    ("Pi-Last 23 %", "Pi load 23 %"), ("Pi-Last -- %", "Pi load -- %"),
    ("Heartbeat frisch", "Heartbeat fresh"), ("Heartbeat ALT", "Heartbeat OLD"), ("Heartbeat --", "Heartbeat --"),
    # arm button
    ("ARMIEREN", "ARM"), ("ARMIEREN?", "ARM?"), ("PRÜFE …", "CHECKING …"), ("ARMIERE …", "ARMING …"),
    ("DISARM", "DISARM"),
    # tool buttons
    ("ROV herunterfahren …", "Shut down ROV …"), ("Herunterfahren läuft …", "Shutdown in progress …"),
    ("Herunterfahren (Armieren läuft)", "Shutdown (arming in progress)"),
    ("Herunterfahren (erst DISARM)", "Shutdown (DISARM first)"),
    ("Herunterfahren (ROV nicht da)", "Shutdown (ROV not present)"),
    ("Controller starten", "Start gamepad"), ("Controller beenden", "Stop gamepad"),
    ("Controller (Tastatur läuft)", "Gamepad (keyboard running)"), ("Controller (erst DISARM)", "Gamepad (DISARM first)"),
    ("Tastatursteuerung starten", "Start keyboard control"), ("Tastatursteuerung läuft", "Keyboard control running"),
    ("Tastatur (Controller läuft)", "Keyboard (gamepad running)"), ("Tastatur (erst DISARM)", "Keyboard (DISARM first)"),
    # Tooltips
    ("Armieren: erst Vorprüfung, dann Nachfrage. Armiert: DISARM (ein Klick).",
     "Arming: pre-arm check first, then confirmation. Armed: DISARM (one click)."),
    ("Übersetzer für den Bluetooth-Controller an/aus", "Translator for the Bluetooth gamepad on/off"),
    ("Tastatursteuerung starten (nie zugleich mit Controller)",
     "Start keyboard control (never together with the gamepad)"),
    ("Herunterfahren oder Neustart (mit Nachfrage). Danach zeigt das Fenster, wann der Akku ab ist.",
     "Shutdown or reboot (with confirmation). Afterwards the window shows when the battery is unplugged."),
    # banner
    ("JETZT AKKU ABZIEHEN\nDer Pi ist aus – Sonare und Elektronik hängen weiter am Akku. Das Fenster merkt, wenn "
     "er ab ist.", "UNPLUG THE BATTERY NOW\nThe Pi is off – sonars and electronics are still connected to the "
     "battery. The window notices when it is unplugged."),
    ("JETZT AKKU ABZIEHEN\n(Die Sonare antworteten vorher nicht – bitte selbst nachsehen.)",
     "UNPLUG THE BATTERY NOW\n(The sonars did not answer before – please check yourself.)"),
    ("✓ Sonare still – der Akku ist sehr wahrscheinlich ab (oder das Kabel ist getrennt). Bitte kurz nachsehen.",
     "✓ Sonars silent – the battery is most likely unplugged (or the cable is disconnected). Please check briefly."),
    ("PI NICHT ERREICHBAR – ABER DER AKKU HÄNGT NOCH DRAN\nDie Sonare antworten. Soll das ROV aus sein: Akku jetzt "
     "abziehen.", "PI NOT REACHABLE – BUT THE BATTERY IS STILL CONNECTED\nThe sonars answer. If the ROV should be "
     "off: unplug the battery now."),
    ("Sonare an, Pi noch nicht erreichbar – startet das ROV gerade? (1–2 min)",
     "Sonars on, Pi not reachable yet – is the ROV starting up? (1–2 min)"),
    ("Befehl wird gesendet …", "Sending command …"),
    ("Der Pi ist aus – noch 10 s warten, dann den Akku abziehen …",
     "The Pi is off – wait another 10 s, then unplug the battery …"),
    ("Das ROV fährt herunter – bitte warten (bis 90 s) …", "The ROV is shutting down – please wait (up to 90 s) …"),
    ("ROV startet neu – warte, bis es wieder antwortet …", "ROV is rebooting – waiting until it answers again …"),
    ("Das ROV startet neu – bitte warten …", "The ROV is rebooting – please wait …"),
    # status line: shutdown / reboot / tools
    ("Herunterfahren: keine Antwort auf den Befehl – ROV nicht hart abschalten, Zustand ansehen",
     "Shutdown: no answer to the command – do not cut the power to the ROV, check its state"),
    ("Herunterfahren: Ping zum Pi ging in dieser Sitzung nie – das Fenster kann nicht sehen, ob er aus ist. LEDs am "
     "Pi ansehen, erst dann Akku ab.", "Shutdown: ping to the Pi never worked in this session – the window cannot "
     "see whether it is off. Look at the LEDs on the Pi, only then unplug the battery."),
    ("Befehl angenommen, aber der Pi antwortet nach 90 s noch – nicht hart abschalten, LEDs am Pi ansehen",
     "Command accepted, but the Pi still answers after 90 s – do not cut the power, look at the LEDs on the Pi"),
    ("ROV ist heruntergefahren – jetzt den Akku abziehen", "ROV has shut down – unplug the battery now"),
    ("Sonare still – Akku sehr wahrscheinlich ab ✓", "Sonars silent – battery most likely unplugged ✓"),
    ("Der Akku hängt seit 30 min noch dran! Bitte jetzt abziehen.",
     "The battery is still connected after 30 min! Please unplug it now."),
    ("Neustart angenommen, aber das ROV ging nicht weg – nachsehen",
     "Reboot accepted, but the ROV did not go offline – check it"),
    ("Das ROV ist wieder da ✓ (Dienste brauchen evtl. noch ein paar Sekunden)",
     "The ROV is back ✓ (services may need a few more seconds)"),
    ("ROV meldet sich nach dem Neustart noch nicht – LEDs am Pi prüfen",
     "ROV not responding yet after the reboot – check the LEDs on the Pi"),
    ("nicht ausgeführt: ROV ist armiert, Armieren läuft oder es meldet sich nicht frisch",
     "not done: ROV is armed, arming in progress or it does not report fresh data"),
    ("ROV fährt herunter …", "ROV shutting down …"), ("ROV startet neu …", "ROV rebooting …"),
    ("Das hat nicht geklappt: HTTP Error 500: Internal Server Error – ROV bitte nicht hart abschalten",
     "That did not work: HTTP Error 500: Internal Server Error – please do not cut the power to the ROV"),
    ("controller nicht startbar: [Errno 2] No such file or directory: '/home/x/controller_start.sh'",
     "Gamepad cannot be started: [Errno 2] No such file or directory: '/home/x/controller_start.sh'"),
    ("tastatur nicht startbar: [Errno 13] Permission denied",
     "Keyboard control cannot be started: [Errno 13] Permission denied"),
    ("", ""),
    # status line: arm button
    ("warte auf Daten vom ROV", "waiting for data from the ROV"),
    ("keine frischen Daten vom ROV – Armieren gesperrt", "no fresh data from the ROV – arming blocked"),
    ("ARMIERT – zum Stoppen DISARM drücken", "ARMED – press DISARM to stop"),
    ("DISARMIERT", "DISARMED"), ("DISARM gesendet …", "DISARM sent …"),
    ("DISARM NICHT BESTÄTIGT – sofort in Cockpit disarmen!", "DISARM NOT CONFIRMED – disarm in Cockpit immediately!"),
    ("Vorprüfung läuft (einige Sekunden) – Controller nicht anfassen …",
     "Pre-arm check running (a few seconds) – do not touch the gamepad …"),
    ("Vorprüfung hängt (Zeitgrenze) – nicht armiert", "Pre-arm check hangs (time limit) – not armed"),
    ("Vorprüfung nicht startbar ([Errno 2] No such file or directory) – nicht armiert",
     "Pre-arm check cannot be started ([Errno 2] No such file or directory) – not armed"),
    ("Vorprüfung fehlgeschlagen (list index out of range) – nicht armiert",
     "Pre-arm check failed (list index out of range) – not armed"),
    ("Vorprüfung NICHT bestanden: Rückgabe 2", "Pre-arm check NOT passed: return code 2"),
    ("Vorprüfung NICHT bestanden: MANUAL_CONTROL 255/240 120 -> 136, mindestens 8.0 Hz (< 10.0 Hz; 2,0 s)",
     "Pre-arm check NOT passed: MANUAL_CONTROL 255/240 120 -> 136, mindestens 8.0 Hz (< 10.0 Hz; 2,0 s)"),
    ("Vorprüfung bestanden", "Pre-arm check passed"),
    ("Vorprüfung bestanden – Hinweise: MANUAL_CONTROL 255/240 100 -> 136, mindestens 18.0 Hz",
     "Pre-arm check passed – notes: MANUAL_CONTROL 255/240 100 -> 136, mindestens 18.0 Hz"),
    ("Vorprüfung bestanden – bitte bestätigen", "Pre-arm check passed – please confirm"),
    ("Nachfrage-Fenster ging nicht auf (Gtk-Fehler) – nicht armiert", "Question window did not open (Gtk-Fehler) – not armed"),
    ("nicht armiert (Nein)", "not armed (No)"),
    ("nicht armiert: Zustand geändert oder Vorprüfung älter als 30 s – bitte neu",
     "not armed: state changed or pre-arm check older than 30 s – please retry"),
    ("nicht armiert: keine frischen Steuerbefehle von Cockpit – bitte neu prüfen",
     "not armed: no fresh control commands from Cockpit – please check again"),
    ("nicht armiert: Steuerbefehle kommen nicht an (Rate zu klein) – bitte neu prüfen",
     "not armed: control commands do not arrive (rate too low) – please check again"),
    ("nicht armiert: z = 0 statt 500 (z = 0 wäre Vollgas abwärts) – bitte neu prüfen",
     "not armed: z = 0 instead of 500 (z = 0 would be full thrust down) – please check again"),
    ("nicht armiert: z = None statt 500 (z = 0 wäre Vollgas abwärts) – bitte neu prüfen",
     "not armed: z = None instead of 500 (z = 0 would be full thrust down) – please check again"),
    ("nicht armiert: Steuerung nicht in Ruhe: x = 400, t = None (Stick/Taste losgelassen?) – bitte neu prüfen",
     "not armed: Controls not at rest: x = 400, t = None (stick/key released?) – please check again"),
    ("keine frischen Steuerbefehle von Cockpit", "no fresh control commands from Cockpit"),
    ("Steuerbefehle kommen nicht an (Rate zu klein)", "control commands do not arrive (rate too low)"),
    ("z = 512 statt 500 (z = 0 wäre Vollgas abwärts)", "z = 512 instead of 500 (z = 0 would be full thrust down)"),
    ("Steuerung nicht in Ruhe: r = -35 (Stick/Taste losgelassen?)",
     "Controls not at rest: r = -35 (stick/key released?)"),
    ("Antwort DENIED, letzte Meldung: PreArm: Throttle too high",
     "response DENIED, last message: PreArm: Throttle too high"),
    ("Antwort TEMPORARILY_REJECTED", "response TEMPORARILY_REJECTED"),
    ("letzte Meldung: PreArm: Leak Detected", "last message: PreArm: Leak Detected"),
    ("kein Grund lesbar", "no reason readable"),
    ("Arm-Befehl gesendet – warte auf ArduSub …", "Arm command sent – waiting for ArduSub …"),
    ("Senden fehlgeschlagen (timed out) – ROV meldet nicht armiert", "Sending failed (timed out) – ROV reports not armed"),
    ("ArduSub hat NICHT armiert (Antwort DENIED, letzte Meldung: PreArm: Throttle too high)",
     "ArduSub did NOT arm (response DENIED, last message: PreArm: Throttle too high)"),
    ("ArduSub hat NICHT armiert (Antwort FAILED)", "ArduSub did NOT arm (response FAILED)"),
    ("ArduSub hat NICHT armiert (letzte Meldung: PreArm: Leak Detected)",
     "ArduSub did NOT arm (last message: PreArm: Leak Detected)"),
    ("ArduSub hat NICHT armiert (kein Grund lesbar)", "ArduSub did NOT arm (no reason readable)"),
    # question window
    ("Was soll das ROV tun?", "What should the ROV do?"),
    ("Es läuft und ist nicht armiert. Akku: 15,62 V.\n\nHerunterfahren – danach den Akku abziehen (das Fenster "
     "zeigt, wann).\nNeustart – es kommt von allein wieder.\n\nBeides nicht im Wasser.",
     "It is running and not armed. Battery: 15.62 V.\n\nShut down – then unplug the battery (the window shows "
     "when).\nReboot – it comes back by itself.\n\nDo not do either of these in the water."),
    ("Abbrechen", "Cancel"), ("Neustart", "Reboot"), ("Herunterfahren", "Shut down"),
    ("Jetzt armieren?", "Arm now?"),
    ("Vorprüfung bestanden. Danach reagieren die Motoren auf den Controller.",
     "Pre-arm check passed. After arming, the motors respond to the gamepad."),
    ("Vorprüfung bestanden. Danach reagieren die Motoren auf den Controller.\n\nHinweise der Vorprüfung (bitte "
     "ansehen):\nMANUAL_CONTROL 255/240 100 -> 136, mindestens 18.0 Hz",
     "Pre-arm check passed. After arming, the motors respond to the gamepad.\n\nNotes from the pre-arm check "
     "(please read):\nMANUAL_CONTROL 255/240 100 -> 136, mindestens 18.0 Hz"),
    ("Nein", "No"), ("Ja, armieren", "Yes, arm"),
    # message line (the ROV's text stays, also with a comma)
    ("Letzte ROV-Meldung: --", "Last ROV message: --"),
    ("Letzte ROV-Meldung (älter): --", "Last ROV message (older): --"),
    ("Letzte ROV-Meldung (älter): Greifersperre v5 laeuft (LB zu, RB auf)",
     "Last ROV message (older): Greifersperre v5 laeuft (LB zu, RB auf)"),
    ("Letzte ROV-Meldung (14:02:33): PreArm: Leak Detected", "Last ROV message (14:02:33): PreArm: Leak Detected"),
    # without letters: unchanged
    ("12:34:56", "12:34:56"), ("1,5", "1,5"),
)
KNOEPFE = ("ARMIEREN", "ARMIEREN?", "PRÜFE …", "ARMIERE …", "DISARM", "ROV herunterfahren …",
           "Herunterfahren läuft …", "Herunterfahren (Armieren läuft)", "Herunterfahren (erst DISARM)",
           "Herunterfahren (ROV nicht da)", "Controller starten", "Controller beenden", "Controller (Tastatur läuft)",
           "Controller (erst DISARM)", "Tastatursteuerung starten", "Tastatursteuerung läuft",
           "Tastatur (Controller läuft)", "Tastatur (erst DISARM)", "Abbrechen", "Neustart", "Herunterfahren",
           "Nein", "Ja, armieren")
OHNE_TREFFER = ("Hallo", "ARMIERT  14:05", "Akku 15,80 V", "Sonar mitte: da", "Vorprüfung", "LECK GEMELDET")
_DE_NEIN = re.compile(r"\b(nicht|NICHT|kein\w*|KEIN\w*|nie|Nein)\b")
_EN_NEIN = re.compile(r"\b(not|NOT|no|NO|No|never|cannot)\b")


def _quelltext_texte(hier):
    """All string constants of both programs (ast: adjacent literals are already joined).
    None if the programs are missing."""
    import ast
    import warnings
    texte = set()
    for name in ("rov_anzeige_fenster.py", "rov_anzeige.py"):
        pfad = os.path.join(hier, name)
        if not os.path.exists(pfad):
            return None
        with open(pfad, encoding="utf-8") as f:
            quelle = f.read(2_000_000)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            baum = ast.parse(quelle)
        texte |= {k.value for k in ast.walk(baum) if isinstance(k, ast.Constant) and isinstance(k.value, str)}
    return texte


def _abgleich(hier):
    """Produce texts with the REAL drawing functions (seiten_berechnen, kacheln_berechnen, detail_zeilen,
    steuerung_bewerten, schoen) - no network, no window. Returns the visible texts."""
    import time
    sys.dont_write_bytecode = True
    if hier not in sys.path:
        sys.path.insert(0, hier)
    import rov_anzeige as ra
    import rov_anzeige_fenster as rf
    grund = {"frisch": True, "armiert": False, "modus": "MANUAL", "volt": 15.8, "tiefe": 0.34, "kurs": 123,
             "steigen": 0.05, "leck": False, "leck_unsicher": False, "pi": 55.2, "pi_last": 23.4,
             "innen_hpa": 1013.2, "innen_c": 25.31, "wasser_hpa": 1015.0, "wasser_c": 18.0, "rollen": 0.02,
             "nicken": -0.01, "laufzeit_s": 5000.0, "antwort_ms": 12.3}
    abwandlungen = ({}, {"frisch": False}, {"armiert": True}, {"armiert": True, "frisch": False},
                    {"leck": True}, {"leck_unsicher": True}, {"frisch": False, "leck_unsicher": True},
                    {"volt": 14.6, "pi": 72.0}, {"volt": 13.9, "pi": 85.0}, {"pi": None, "pi_last": None},
                    {"innen_hpa": None, "innen_c": None, "wasser_hpa": None, "wasser_c": None, "rollen": None,
                     "nicken": None, "kurs": None, "steigen": None, "laufzeit_s": None},
                    {"modus": "?", "tiefe": -0.01, "steigen": -0.004, "pi": -0.3},
                    {"modus": "DEPTH HOLD", "tiefe": 12.37})
    rov = ra.ROV()
    texte = []

    def sammeln(w, verbunden):
        kopf, seiten = rf.seiten_berechnen(w, rov)
        texte.append(kopf[0])
        for steuerung in (rf.steuerung_bewerten(None, None, False), rf.steuerung_bewerten(0.4, 500, False),
                          rf.steuerung_bewerten(25.2, 0, False), rf.steuerung_bewerten(24.6, 500, True)):
            for titel, t, _s, _h in rf.kacheln_berechnen(seiten, verbunden, steuerung):
                texte.extend((titel, rf.schoen(t)))
        for nr in rf.DETAIL_SEITEN:
            texte.extend(z[0] for z in rf.detail_zeilen(seiten[nr], nr, verbunden))

    for sonar in ({ip: True for _, ip in ra.SONARE}, {ip: False for _, ip in ra.SONARE},
                  {ip: None for _, ip in ra.SONARE}):
        rov.sonar = dict(sonar)
        for leck_zuletzt in (None, (time.monotonic(), "13:47")):
            rov.leck_zuletzt = leck_zuletzt
            sammeln(None, False)
            for a in abwandlungen:
                sammeln(dict(grund, **a), True)
    texte.extend(rf.schoen(ra.SEITEN[nr]).upper() for nr in rf.DETAIL_SEITEN)
    texte.extend(rf.DETAIL_PLATZHALTER)
    texte.extend(rf.KACHELN)
    return sorted(set(texte))


def selbsttest():
    fehler, n = [], 0

    def pruefe(ok, was):
        nonlocal n
        n += 1
        if not ok:
            fehler.append(was)

    benutzt = set()
    for de, en in BEISPIELE:                                             # 1. all example pairs
        pruefe(englisch(de) == en, f"Beispiel {de!r}: {englisch(de)!r} statt {en!r}")
        if de and any(c.isalpha() for c in de) and de not in FEST:
            treffer = [i for i, (m, _) in enumerate(MUSTER) if m.fullmatch(de)]
            benutzt.update(treffer[:1])
    for i, (m, _) in enumerate(MUSTER):                                  # 2. every pattern has an example
        pruefe(i in benutzt, f"Muster ohne Beispiel: {m.pattern[:60]}")
    for de in FEST:                                                      # 3. every FEST entry has an example
        pruefe(any(b == de for b, _ in BEISPIELE), f"FEST-Eintrag ohne Beispiel: {de!r}")
    for t in OHNE_TREFFER:                                               # 4. unknown -> None
        pruefe(englisch(t) is None, f"sollte None sein: {t!r} -> {englisch(t)!r}")
    alle_en = [(de, englisch(de)) for de, _ in BEISPIELE] + list(FEST.items())
    for de, en in alle_en:                                               # 5. safety: ARM/DISARM, negation
        en = en or ""                                                    # None is already reported in 1.
        pruefe((en == "DISARM") == (de == "DISARM"), f"DISARM nur aus DISARM: {de!r} -> {en!r}")
        pruefe(not (en or "").startswith("ARM") or "ARM" in de.replace("DISARM", ""),
               f"ARM... nur aus ARMIER...: {de!r} -> {en!r}")
        if _DE_NEIN.search(de):
            pruefe(bool(_EN_NEIN.search(en)) or "DISARMED" in en, f"Verneinung fehlt: {de!r} -> {en!r}")
        else:
            pruefe(not _EN_NEIN.search(en), f"Verneinung hinzugekommen: {de!r} -> {en!r}")
    for de, en in FEST.items():                                          # 6. no German characters in the English
        pruefe(not re.search(r"[äöüÄÖÜß]", en), f"Umlaut im Englischen: {en!r}")
    for de in KNOEPFE:                                                   # 7. button texts about the same length
        en = englisch(de)
        pruefe(en is not None and len(en) <= len(de) + 4, f"Knopftext zu lang: {de!r} -> {en!r}")
    hier = os.path.dirname(os.path.abspath(__file__))
    quelle = _quelltext_texte(hier)
    if quelle is not None:                                               # 8. FEST comes from the real code
        abgeleitet = set()
        for t in quelle:
            s = t.replace("Uebersicht", "Übersicht").replace("laeuft", "läuft")
            s = re.sub(r"(\d) C\b", r"\1 °C", s)
            abgeleitet |= {t, s, s.upper()}
        for de in FEST:
            pruefe(de in abgeleitet, f"FEST-Text nicht im Quelltext: {de!r}")
        for de in KNOEPFE:
            pruefe(de in abgeleitet, f"Knopftext nicht im Quelltext: {de!r}")
        for t in _abgleich(hier):                                        # 9. real drawing functions
            en = englisch(t)
            pruefe(en is not None, f"echter Text ohne Uebersetzung: {t!r}")
            pruefe(en is None or not re.search(r"\d,\d", en), f"Dezimalkomma geblieben: {t!r} -> {en!r}")
    if fehler:
        for f in fehler[:40]:
            print("FEHLER:", f)
        print(f"SELBSTTEST FEHLGESCHLAGEN ({len(fehler)} von {n})")
        return False
    print(f"SELBSTTEST OK ({n})")
    return True


if __name__ == "__main__":
    sys.exit(0 if selbsttest() else 1)
