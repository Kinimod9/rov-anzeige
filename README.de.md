<p align="right">
  <a href="README.md"><img src="./assets/lang-en.svg" alt="English" width="88" height="26"></a>&nbsp;<a href="README.de.md"><img src="./assets/lang-de-active.svg" alt="Deutsch" width="92" height="26"></a>
</p>

<div align="center">

<img src="./assets/banner.svg" alt="rov-anzeige — Topside-Anzeige für einen BlueROV2 neben Blue Robotics Cockpit" width="100%">

<p>
  <img src="./assets/badge-python.svg" alt="Python 3" width="88" height="26">&nbsp;&nbsp;<img src="./assets/badge-gtk.svg" alt="GTK 4.12+" width="96" height="26">&nbsp;&nbsp;<img src="./assets/badge-linux.svg" alt="Linux" width="70" height="26">&nbsp;&nbsp;<img src="./assets/badge-blueos.svg" alt="BlueOS · ArduSub" width="138" height="26">&nbsp;&nbsp;<a href="LICENSE"><img src="./assets/badge-license.svg" alt="MIT-Lizenz" width="107" height="26"></a>
</p>

<p>
  <sub><a href="#schnellstart">Schnellstart</a> · <a href="#das-anzeigefenster">Anzeigefenster</a> · <a href="#prüfung-vor-dem-armieren">Prüfung vor dem Armieren</a> · <a href="#tastatursteuerung">Tastatursteuerung</a> · <a href="#bluetooth-gamepad-übersetzer">Gamepad-Übersetzer</a> · <a href="#sicherheitshinweise">Sicherheitshinweise</a></sub>
</p>

</div>

**Der Fahrzeugzustand auf einen Blick, Armieren/Disarmieren mit Vorabprüfung, sauberes
Herunterfahren mit Hinweis zum Abziehen des Akkus – plus Tastatursteuerung und ein Übersetzer
für ein Bluetooth-Gamepad.**

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>⌨️ Tastatursteuerung</h3>
      Steuert den ROV <b>ganz ohne Gamepad</b>: <kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> zum Fahren,
      <kbd>Q</kbd>/<kbd>E</kbd> zum Gieren, <kbd>R</kbd>/<kbd>F</kbd> hoch und runter, <kbd>Leertaste</kbd> als
      Not-Halt, drei Geschwindigkeitsstufen sowie Greifer, Lichter und Kameraneigung auf einzelnen Tasten. Cockpit
      sieht ein ganz normales Xbox-Gamepad.<br><br>
      <a href="#tastatursteuerung">→ Tastatursteuerung</a>
    </td>
    <td width="33%" valign="top">
      <h3>🔌 Herunterfahren mit Akku-Erinnerung</h3>
      Ein Klick fährt den Raspberry Pi sauber herunter. Das Fenster <b>wartet, bis der Pi wirklich
      aus ist</b> (Ping plus 10 s für die SD-Karte), fordert dann in Rot zum Abziehen des Akkus auf – und
      wechselt auf Grün, sobald die Sonare verstummt sind, damit nichts den Akku weiter entlädt.<br><br>
      <a href="#das-anzeigefenster">→ Herunterfahren</a>
    </td>
    <td width="33%" valign="top">
      <h3>🎮 Bluetooth-Gamepad-Steuerung</h3>
      Macht ein <b>günstiges Bluetooth-Gamepad</b> in Cockpit nutzbar: Der Übersetzer bildet dessen Tasten auf ein
      virtuelles Xbox-Gamepad ab, hält das Armieren vom Pad fern und setzt <b>innerhalb weniger
      Sekunden alles auf Neutral</b>, wenn die Funkverbindung abreißt.<br><br>
      <a href="#bluetooth-gamepad-übersetzer">→ Gamepad-Übersetzer</a>
    </td>
  </tr>
</table>

Alle drei werden über Schaltflächen im Anzeigefenster gestartet – und niemals zwei Eingaben gleichzeitig.

*Das Anzeigefenster spricht **Deutsch**, wenn die Systemsprache Deutsch ist, andernfalls Englisch
(`--lang de` / `--lang en` zur gezielten Auswahl). Die übrigen Programme geben ebenfalls Deutsch
aus.*

> [!WARNING]
> **Diese Programme armieren, disarmieren und fahren ein echtes Fahrzeug herunter und können es
> bewegen.** Sie wurden für einen bestimmten ROV geschrieben (siehe [Getestet mit](#getestet-mit)).
> Lies die [Sicherheitshinweise](#sicherheitshinweise), bevor du sie verwendest.

## Inhalt

- [Was ist enthalten](#was-ist-enthalten)
- [Zusammenspiel](#zusammenspiel)
- [Schnellstart](#schnellstart)
- [Das Anzeigefenster](#das-anzeigefenster)
- [Prüfung vor dem Armieren](#prüfung-vor-dem-armieren)
- [Tastatursteuerung](#tastatursteuerung)
- [Bluetooth-Gamepad-Übersetzer](#bluetooth-gamepad-übersetzer)
- [Sicherheitshinweise](#sicherheitshinweise)
- [Fehlerbehebung](#fehlerbehebung)
- [Getestet mit](#getestet-mit)
- [Dateien](#dateien)
- [Über das Projekt](#über-das-projekt)

## Was ist enthalten

| Bestandteil | Aufgabe |
|---|---|
| **Anzeigefenster** `rov_anzeige_fenster.py` | Sechs große Kacheln (Zustand, Akku, Leck, Tiefe/Modus, Steuerung, Pi-Temperatur), eine Armieren/Disarm-Schaltfläche mit Vorabprüfung, Herunterfahren/Neustart des Fahrzeugs mit Akku-Erinnerung, Schaltflächen zum Starten des Gamepad-Übersetzers oder der Tastatursteuerung, Details und Netzwerkstatus sowie die letzte Meldung vom Fahrzeug. |
| **Prüfung vor dem Armieren** `vor_dem_armieren` | Rein lesende Prüfung vor dem Armieren: Kommen Fahrbefehle in der richtigen Rate an, steht die vertikale Achse in Ruhestellung (z = 500, nicht 0), ist die Joystick-Belegung stimmig? Die Armieren-Schaltfläche armiert erst, wenn diese Prüfung bestanden wurde. |
| **Tastatursteuerung** `tastatur_pad.py` | Steuert den ROV über ein virtuelles Xbox-360-Gamepad (`uinput`) per Tastatur; Cockpit sieht ein ganz normales Gamepad. |
| **Gamepad-Übersetzer** `controller_bruecke.py` | Macht ein günstiges Bluetooth-Gamepad (meldet sich als `1949:0402`) in Cockpit nutzbar, indem es auf dasselbe virtuelle Xbox-360-Gamepad übersetzt wird – mit Neutralstellung bei Funkverlust. |

## Zusammenspiel

```mermaid
flowchart LR
    G["Bluetooth-Gamepad"] --> B["controller_bruecke.py"]
    K["Tastatur"] --> T["tastatur_pad.py"]
    B -->|uinput| P["virtuelles Xbox-360-Pad"]
    T -->|uinput| P
    P -->|SDL| C["Blue Robotics Cockpit"]
    C -->|"MAVLink MANUAL_CONTROL"| A["ArduSub auf dem ROV"]
    W["rov_anzeige_fenster.py<br/>Anzeigefenster"] -->|"liest (HTTP GET)"| M["BlueOS / mavlink2rest"]
    W -->|"per Klick: Arm/Disarm, Herunterfahren"| M
    M --- A
```

- Das Anzeigefenster liest das Fahrzeug etwa einmal pro Sekunde über BlueOS (`mavlink2rest`,
  Systeminformationen) aus und pingt den Raspberry Pi sowie die beiden Sonare. Es **schreibt**
  nur auf Klick: Arm-/Disarm-Befehle (`MAV_CMD_COMPONENT_ARM_DISARM`; einmal zum Armieren, bis zu
  dreimal zum Disarmieren) oder eine Anfrage zum Herunterfahren/Neustarten an BlueOS.
- Tastatursteuerung und Gamepad-Übersetzer erzeugen **dasselbe** virtuelle Pad; eine gemeinsame
  Sperrdatei stellt sicher, dass immer nur eines von beiden läuft.

## Schnellstart

**Voraussetzungen:** Linux, Python 3, GTK **4.12 oder neuer** für Python (`python3-gi`,
`gir1.2-gtk-4.0`), pyserial (`python3-serial`, wird von `rov_anzeige.py` importiert), `sg` (unter
Ubuntu aus `util-linux-extra`, normalerweise installiert), BlueOS mit ArduSub auf dem Fahrzeug
unter `192.168.2.2` (BlueOS-Standard), Blue Robotics Cockpit auf demselben Rechner.

1. **Pakete installieren** (Debian/Ubuntu):

   ```sh
   sudo apt install python3-gi gir1.2-gtk-4.0 python3-serial
   ```

2. **Anzeigefenster starten:**

   ```sh
   python3 rov_anzeige_fenster.py
   ```

   Die Sprache des Fensters richtet sich nach der Systemsprache (Deutsch, wenn `LANG` mit `de`
   beginnt, sonst Englisch); `python3 rov_anzeige_fenster.py --lang de` oder `--lang en`
   überschreibt dies.

   `python3 rov_anzeige_fenster.py --text` liest das Fahrzeug (zweimal im Abstand von etwa einer
   Sekunde) aus und gibt die Kacheln und Seiten stattdessen im Terminal aus.

   **Lies vor dem ersten Klick auf Armieren unbedingt [Prüfung vor dem Armieren](#prüfung-vor-dem-armieren):**
   Im Auslieferungszustand erwartet die Prüfung die Greifer-Belegung des Autors und verweigert auf
   anderen Setups das Armieren.

3. **Für Tastatursteuerung oder Gamepad-Übersetzer** (optional): Zugriff auf `/dev/uinput`
   erlauben, dich zur Gruppe `input` hinzufügen und danach **einmal neu starten**:

   ```sh
   sudo cp 99-uinput.rules /etc/udev/rules.d/
   sudo usermod -aG input "$USER"
   ```

   *Hinweis:* Mitglieder der Gruppe `input` können alle Eingabegeräte einschließlich der Tastatur
   mitlesen und virtuelle Tastaturen sowie Mäuse anlegen. Richte dies nur auf einem Rechner ein,
   den du für den ROV verwendest.

4. **Für den Gamepad-Übersetzer** (optional): Starte Cockpit mit
   `SDL_GAMECONTROLLER_IGNORE_DEVICES=0x1949/0x0402`, damit Cockpit nicht zusätzlich das rohe
   Gamepad liest, und installiere die Bluetooth-Regel aus [`bluetooth/`](bluetooth/) (siehe
   [unten](#bluetooth-gamepad-übersetzer)).

Die Schaltflächen im Anzeigefenster starten `start_controller.sh` und `start_keyboard.sh` aus
demselben Ordner.

## Das Anzeigefenster

<p align="center">
  <img src="./assets/screenshot.png" alt="Das Anzeigefenster: sechs Kacheln, Armieren-Schaltfläche, Werkzeug-Schaltflächen, Details und Netzwerkstatus" width="720">
  <br><sub>Screenshot mit einem simulierten Fahrzeug (Prüfstandsdaten), englische Fenstertexte.</sub>
</p>

Von oben nach unten (auf einem deutschen System zeigt das Fenster die deutschen Originaltexte; auf
englischen Systemen die entsprechenden englischen Bezeichnungen):

| Bereich | Inhalt |
|---|---|
| Banner (nur bei Bedarf) | rot **KEINE DATEN – WERTE VERALTET** (seit 4 s keine neuen Daten); rot **JETZT AKKU ABZIEHEN**; orange während des Herunterfahrens oder Neustarts; grün **Sonare still** (Akku ist höchstwahrscheinlich getrennt) |
| Uhrzeitleiste | blau, oder rot **ARMIERT** |
| Sechs Kacheln | **ZUSTAND** · **AKKU** (grün ab 15,2 V, gelb ab 14,4 V, darunter rot; 4S-Akku) · **LECK** · **TIEFE / MODUS** Tiefe und Flugmodus · **STEUERUNG** · **PI-TEMPERATUR** Temperatur des Raspberry Pi (gelb ab 70 °C, rot ab 80 °C) |
| Armieren-Schaltfläche | **ARMIEREN** oder rot **DISARM**, mit einer Statuszeile daneben |
| Werkzeug-Schaltflächen | **ROV herunterfahren …** · **Gamepad starten / Gamepad stoppen** (der Gamepad-Übersetzer) · **Tastatursteuerung starten** |
| Details / Netzwerk | Drücke und Temperaturen innen und im Wasser, Lage, Kurs, Steigrate, ArduSub-Laufzeit · Antwortzeit, Sonare, Pi-Auslastung, Heartbeat – immer je fünf Zeilen (`--` ohne Verbindung), sodass das Layout nie springt |
| Letzte Zeile | **Letzte ROV-Meldung** – die letzte `STATUSTEXT`-Meldung vom Fahrzeug mit Eingangszeit |

**STEUERUNG** zeigt an, ob Fahrbefehle wirklich am Fahrzeug ankommen: Sie misst, wie viele
`MANUAL_CONTROL`-Nachrichten von Cockpit pro Sekunde eintreffen.

| Kacheltext | Bedeutung |
|---|---|
| **kommt an (25/s)** grün | Befehle kommen an, etwa 25 pro Sekunde |
| **KEINE BEFEHLE** orange | keine Befehle – Gamepad aus, oder Cockpit hat die Joystick-Weiterleitung abgeschaltet (Stick bewegen oder das Gamepad-Symbol in Cockpit anklicken), oder Cockpit läuft nicht bzw. hat seit dem Start des ROV noch keinen einzigen Befehl gesendet (wird nach 3 s angezeigt; vor dem 2026-12-18 blieb die Kachel in diesem Fall auf „…“) |
| **z = 0 – NICHT ARMIEREN** rot | disarmiert und die vertikale Achse meldet 0 = **voller Schub nach unten**. Nicht armieren; Joystick-Belegung in Cockpit prüfen. |

**Armieren-Schaltfläche.** Die Beschriftung kommt immer aus dem vom Fahrzeug gelesenen Zustand,
niemals vom letzten Klick.

- Disarmiert: **ARMIEREN**. Ein Klick führt zuerst die [Prüfung vor dem Armieren](#prüfung-vor-dem-armieren)
  aus. Nur wenn sie besteht, fragt ein kleines Fenster „Jetzt armieren?“ und listet eventuelle
  Warnungen der Prüfung auf. Die Schaltflächen **Nein** und **Ja, armieren** werden erst nach 1 s
  anklickbar, damit ein wiederholter Klick nicht durchschlagen kann. Bei **Ja, armieren** prüft das
  Fenster noch einmal: `MANUAL_CONTROL` muss weiterhin ankommen (frisch, mindestens 2 pro Sekunde),
  z muss in Ruhestellung sein (500 ± 10) und x, y, r, t nahe 0 (± 20) – eine in diesem Moment
  gedrückte Taste oder ein ausgelenkter Stick verhindert das Armieren. Erst dann wird genau ein
  Arm-Befehl gesendet – **ohne** Force, sodass ArduSub seine eigenen Pre-Arm-Prüfungen durchführt.
  Lehnt ArduSub ab, erscheint der Grund neben der Schaltfläche. Eine bestandene Prüfung ist 30 s
  gültig. Ohne frische Daten ist die Schaltfläche deaktiviert.
- Armiert: rot **DISARM**. Ein Klick, kein Dialog. Meldet das Fahrzeug nicht innerhalb von 1,5 s
  „disarmiert“, wird der Befehl erneut gesendet; der dritte Versuch nutzt Force. DISARM bleibt auch
  bei veralteten Daten anklickbar.

**Herunterfahren.** **ROV herunterfahren …** ist nur anklickbar, wenn das Fahrzeug frische Daten
liefert und nicht armiert ist. Ein kleines Fenster bietet **Abbrechen**, **Neustart** und
**Herunterfahren** an und zeigt die Akkuspannung. Danach:

1. orange „fährt herunter“, bis der Raspberry Pi nicht mehr auf **Ping** antwortet (dreimal in
   Folge; bis zu 90 s). Ein stummes `mavlink2rest` allein zählt nicht – BlueOS beendet seine
   Dienste, bevor der Pi tatsächlich aus ist;
2. orange „noch 10 s warten“, damit der Pi Schreibvorgänge auf die SD-Karte abschließen kann;
3. rot **JETZT AKKU ABZIEHEN** – der Pi ist aus, aber Sonare, Lichter und Elektronik ziehen
   weiterhin Strom aus dem Akku. Das Fenster pingt die beiden Sonare weiter;
4. grün **Sonare still**, sobald die Sonare seit 20 s nicht mehr antworten – der Akku ist
   höchstwahrscheinlich abgezogen (oder das Tether ist getrennt – bitte nachsehen).

Hat der Pi während der gesamten Sitzung nie auf Ping geantwortet (Ping blockiert?), behauptet das
Fenster nicht, er sei aus, sondern bittet stattdessen, auf die LEDs am Pi zu achten. Ein Neustart
wartet, bis der Pi wirklich weg war und wieder antwortet (bis zu 150 s).

Dieselbe rote Erinnerung erscheint auch ohne ausgelöstes Herunterfahren, sobald der Pi nicht mehr
erreichbar ist, die Sonare aber noch antworten und das Fenster das Fahrzeug zuvor schon gesehen hat
(„PI NICHT ERREICHBAR – AKKU IST ABER NOCH DRAN“). Direkt nach dem Einschalten, wenn die Sonare
vor dem Pi bereit sind, erscheint nur ein oranges „Startet der ROV gerade?“.

**Werkzeug-Schaltflächen.** Sie starten die Programme dieses Repositorys in einer eigenen Sitzung
(sie laufen weiter, wenn das Fenster geschlossen wird). Gamepad-Übersetzer und Tastatursteuerung
werden niemals gleichzeitig angeboten: Während eines läuft, ist die Schaltfläche des anderen
deaktiviert. Keines von beiden lässt sich **starten**, solange das Fahrzeug armiert ist (ein neu
verbundenes Pad könnte z = 0 senden); Stoppen funktioniert weiterhin. Nach einem Klick sind beide
Schaltflächen 3 s lang gesperrt, und der Klick prüft erneut, was läuft, damit ein Doppelklick den
Übersetzer nicht erst startet und sofort wieder stoppt. Während die Vorabprüfung, die
Armier-Rückfrage oder der Arm-Befehl läuft, sind alle Werkzeug-Schaltflächen deaktiviert.

**Alle Schaltflächen sind reine Maus-Schaltflächen – auch in den beiden Rückfragefenstern.** Sie
können keinen Tastaturfokus erhalten, sodass Leertaste, Enter oder Pfeiltasten – etwa beim Fahren
mit der Tastatursteuerung – niemals versehentlich eine Schaltfläche auslösen können. Das Schließen
eines Rückfragefensters zählt als **Nein** / **Abbrechen**.

Die Kachel- und Seitenlogik stammt aus `rov_anzeige.py`, das ursprünglich für ein kleines
Nextion-Touchdisplay an einer Arduino-Brücke geschrieben wurde und hier unverändert weiterverwendet
wird.

Verwendete Adressen (BlueOS-Standard des Autor-Setups): Fahrzeug `192.168.2.2` und Sonare
`192.168.2.92` / `192.168.2.93` in `rov_anzeige.py` (`BASIS`, `SONARE`); die Fahrzeugadresse noch
einmal in `vor_dem_armieren` (`BASIS_URL_STANDARD` – die Prüfung meldet nur für diese Adresse „ok“,
und nur dann armiert das Fenster); Cockpits `MANUAL_CONTROL` als System 255, Komponente 240 in
`rov_anzeige_fenster.py` (`MC_URL`). Ändere bei Bedarf alle Stellen gemeinsam.

## Prüfung vor dem Armieren

`vor_dem_armieren` liest das Fahrzeug über `mavlink2rest` (nur HTTP GET) aus und schlägt zum
Beispiel fehl, wenn:

- das Fahrzeug nicht **disarmiert** oder nicht im Modus **MANUAL** ist,
- `MANUAL_CONTROL` von Cockpit nicht mit der erwarteten Rate eintrifft (gemessen am
  Nachrichtenzähler über mindestens 2 s, nicht an Zeitstempeln),
- die Achsen in Ruhestellung nicht x = 0, y = 0, z = 500, r = 0 sind (eine leere
  Joystick-Belegung in Cockpit kann z = 0 senden, was vollem Schub nach unten entspricht),
- `RC_CHANNELS` auf dem Fahrzeug das Gas nicht in Ruhestellung zeigt,
- in Cockpits Joystick-Belegung die Achsen x/y/z/r oder die Arm-/Disarm-Tasten fehlen oder eine
  Achse auf Roll (`axis-t`) liegt,
- die Greifertasten 4/5 (LB/RB, normale **und** Shift-Ebene) nicht wie erwartet belegt sind.

> [!IMPORTANT]
> **Die Greiferprüfung ist spezifisch für den ROV des Autors.** Dort begrenzt ein ArduSub-Lua-Skript
> (nicht Teil dieses Repositorys) den Greifer, und LB/RB sind auf **Script 1 / Script 2** belegt
> (`GREIFER_ERLAUBT = ('skript',)`). Mit der üblichen Belegung „Actuator 3 min/max momentary“
> schlägt die Prüfung immer fehl und die Armieren-Schaltfläche armiert nie. Ohne ein solches Skript
> setze `GREIFER_ERLAUBT = ('aktuator',)` in `vor_dem_armieren` (das abschließende Komma
> beibehalten).

Einzeln starten mit `python3 vor_dem_armieren` (oder `./vor_dem_armieren`); `--json` gibt das
Ergebnis als JSON aus, `--host` prüft eine andere Adresse. Bei Erfolg schreibt das Programm eine
kleine Markierungsdatei in `$XDG_RUNTIME_DIR`, anhand derer andere Werkzeuge erkennen können, dass
die Prüfung in den letzten 120 s bestanden wurde. Das Anzeigefenster ruft sie automatisch auf. Die
Ausgabe ist Deutsch: **BESTANDEN** / **VERSAGT**.

## Tastatursteuerung

`tastatur_pad.py` erzeugt über den Linux-Kernel (`uinput`) ein **virtuelles Xbox-360-Gamepad** und
steuert dessen Sticks, Trigger und Tasten per Tastatur. Gestartet wird sie mit `./start_keyboard.sh`
(oder über die Schaltfläche im Anzeigefenster); zum Fahren muss ihr Fenster angeklickt werden, da
sie nur steuert, solange sie den Tastaturfokus hat. `python3 tastatur_pad.py --info` prüft die
Einrichtung.

**Fahren** – nur solange gedrückt gehalten

| Tasten | Aktion | Gamepad-Eingang |
|---|---|---|
| <kbd>W</kbd> / <kbd>S</kbd> | vorwärts / rückwärts | linker Stick, Y-Achse |
| <kbd>A</kbd> / <kbd>D</kbd> | seitwärts links / rechts | linker Stick, X-Achse |
| <kbd>Q</kbd> / <kbd>E</kbd> | gieren links / rechts | rechter Stick, X-Achse |
| <kbd>R</kbd> / <kbd>F</kbd> | hoch / runter | rechter Stick, Y-Achse |

> [!WARNING]
> In der Tastatursteuerung **armiert <kbd>Enter</kbd> das Fahrzeug direkt** (und
> <kbd>Backspace</kbd> disarmiert) über Cockpits Belegung – **ohne** Vorabprüfung und ohne
> Rückfrage. Wenn jedes Armieren über die Prüfung laufen soll, armiere stattdessen über die
> Schaltfläche im Anzeigefenster.

**Anhalten und Geschwindigkeit:** <kbd>Leertaste</kbd> = Not-Halt (alle Achsen sofort auf Null);
<kbd>F1</kbd> / <kbd>F2</kbd> / <kbd>F3</kbd> = Geschwindigkeitsstufe 30 / 60 / 100 % (startet
immer bei 30 %). Tasten fahren die Achsen in 1,5 s hoch und in 0,3 s wieder herunter.

**Fahrzeug, Greifer, Lichter und Kamera** – die Gamepad-Tasten sind so nummeriert, wie Cockpit zählt

| Tasten | Aktion auf dem ROV des Autors | Gamepad-Eingang (Cockpit-Taste) |
|---|---|---|
| <kbd>Enter</kbd> | Armieren | Start (9) |
| <kbd>Backspace</kbd> | Disarmieren | Back (8) |
| <kbd>1</kbd> / <kbd>2</kbd> / <kbd>3</kbd> | Modus MANUAL / DEPTH HOLD / STABILIZE | B (1) / X (2) / Y (3) |
| <kbd>O</kbd> / <kbd>Z</kbd> | Greifer öffnen / schließen, nur solange gedrückt | RB (5) / LB (4) |
| <kbd>←</kbd> / <kbd>→</kbd> | Lichter dunkler / heller | Steuerkreuz links / rechts (14 / 15) |
| <kbd>↑</kbd> / <kbd>↓</kbd> | ArduSub-Gain hoch / runter | Steuerkreuz hoch / runter (12 / 13) |
| <kbd>Bild ↑</kbd> / <kbd>Bild ↓</kbd>, Nummernblock <kbd>8</kbd> / <kbd>2</kbd> | Kamera hoch / runter neigen, nur solange gedrückt | RT (7) / LT (6) |
| <kbd>Pos1</kbd>, Nummernblock <kbd>5</kbd> | Kamera zentrieren | Klick linker Stick (10) |

> [!IMPORTANT]
> Was eine Gamepad-Taste am Fahrzeug auslöst, wird durch die Joystick-Belegung in Cockpit zusammen
> mit ArduSubs Tastenparametern (`BTNn_FUNCTION`) bestimmt. Die Spalte „Aktion“ zeigt die Belegung
> des Autor-ROVs. **Bei einer anderen Belegung bewirkt dieselbe Taste etwas anderes.** Prüfe deine
> Belegung auf der Joystick-Seite von Cockpit und schließe diese Seite vor dem Fahren wieder.

Bewusst nicht bereitgestellt: die Shift-Ebene (Taste 0) und „Input Hold“ (Klick rechter Stick,
Taste 11). Mit der Shift-Ebene verstellt das Steuerkreuz die Pitch-/Roll-Trimmung, die ArduSub nach
dem Loslassen beibehält; Input Hold hält Fahrbefehle im Fahrzeug aktiv.

Das Fahrfenster zeigt die Geschwindigkeitsstufe, ob es den Fokus hat (**AKTIV** = aktiv,
**PAUSE** = kein Fokus, alle Achsen stoppen), je einen Balken pro Achse, den Greiferzustand mit
Laufzeit sowie die Tastenübersicht. Auch die Konsolenausgabe ist Deutsch.

## Bluetooth-Gamepad-Übersetzer

Das hier verwendete Gamepad ist ein STK-7040RG; es meldet sich als „Amazon Fire Game Controller“
(`1949:0402`), belegt seine Tasten aber anders als das Original, weshalb Cockpit es nicht direkt
als Gamepad nutzen kann: Die Trigger landen auf Arm/Disarm und das Steuerkreuz kommt gar nicht an.
Der Übersetzer findet es **anhand seines Gerätenamens** (`NAME_PAD = "STK-7040RG"` in
`controller_bruecke.py`); für ein anderes Gamepad muss dieser Name angepasst und die Tastencodes
geprüft werden. `controller_bruecke.py` liest das Gamepad exklusiv aus und leitet alles an dasselbe
virtuelle Xbox-360-Pad weiter wie die Tastatursteuerung:

| Gamepad | Weitergeleitet als |
|---|---|
| Sticks, Trigger | Sticks, Trigger |
| Steuerkreuz hoch / runter, links / rechts | ArduSub-Gain hoch / runter, Lichter dunkler / heller |
| LB / RB | Greifer schließen / öffnen, nur solange gedrückt |
| B / X / Y | MANUAL / DEPTH HOLD / STABILIZE |
| Klick linker Stick | Kamera zentrieren |
| Home | Xbox-Guide-Taste (in Cockpit: untere Leiste ein/aus) |

**Bewusst nicht weitergeleitet:** Back und Start (Start wäre Armieren – das Armieren bleibt bei der
Maus), A (Shift in Cockpit: Shift + Steuerkreuz verstellt die Trimmung, die ArduSub beibehält) und
der Klick auf den rechten Stick (Input Hold).

**Funkverlust.** Verschwindet das Gamepad, setzt der Übersetzer alles auf Neutral. Damit ein stiller
Bluetooth-Abbruch schnell auffällt, setzt die optionale Regel in [`bluetooth/`](bluetooth/) bei
jeder Verbindung des Gamepads das Link-Supervision-Timeout auf 2 s (`hcitool lst … 3200`); der
Übersetzer prüft den Wert nach dem Verbinden und warnt, wenn er nicht bei 2 s liegt. Dafür wird
`hcitool` benötigt (BlueZ; bei manchen Distributionen nur in einem „deprecated tools“-Paket).
Installation:

```sh
sudo cp bluetooth/99-rov-controller-lsto.rules /etc/udev/rules.d/
sudo cp bluetooth/rov-bt-lsto@.service /etc/systemd/system/
sudo udevadm control --reload && sudo systemctl daemon-reload
```

Ein Bluetooth-Hänger, *ohne* dass das Gerät verschwindet, wird nicht erkannt: Halte die
Disarm-Schaltfläche immer in Reichweite. Gestartet und gestoppt wird der Übersetzer über
`./start_controller.sh` (Umschalter) oder über die Schaltfläche im Anzeigefenster; sein Protokoll
landet in `controller_bruecke.log` im selben Ordner.

## Sicherheitshinweise

> [!CAUTION]
> **Immer nur eine Eingabe gleichzeitig.** Tastatursteuerung und Gamepad-Übersetzer teilen sich eine
> Sperrdatei (`$XDG_RUNTIME_DIR/rov_xbox_pad.lock`), sodass immer nur eines von beiden das virtuelle
> Pad anlegen kann. Ein zweites, echtes Gamepad wird von dieser Sperre nicht erfasst: Bei zwei Pads
> übernimmt Cockpit jeweils die Werte dessen, das sich zuletzt gemeldet hat.

- **Vor dem Armieren prüfen, was am Fahrzeug ankommt** – das erledigt die Vorabprüfung; die Kachel
  STEUERUNG zeigt es laufend an. z = 0 in Ruhestellung ist voller Schub nach unten. Nach jedem
  Cockpit-Update erneut prüfen: Cockpit synchronisiert die Joystick-Belegung mit dem Fahrzeug und
  kann sie verändern.
- **An Land nur MANUAL verwenden.** DEPTH HOLD und STABILIZE jagen einem Sollwert hinterher, den
  sie an der Luft nie erreichen, sodass die Thruster ohne jede Eingabe hochdrehen.
- **Nicht im Wasser herunterfahren oder neu starten**, und nach jedem Herunterfahren den Akku
  abziehen: Ohne den Pi entladen Sonare und Elektronik ihn weiter.
- **Disarmieren:** über die rote DISARM-Schaltfläche im Anzeigefenster oder in Cockpit. Beide
  funktionieren per Maus; halte eine davon stets in Reichweite.
- **Greifer (Newton Subsea Gripper R1): gedrückt halten, nicht tippen.** Wiederholtes kurzes
  Antippen fährt den Motor jedes Mal mit vollem Blockierstrom gegen den Endanschlag.

## Fehlerbehebung

| Problem | Was zu prüfen ist |
|---|---|
| STEUERUNG zeigt **KEINE BEFEHLE** | Läuft der Gamepad-Übersetzer oder die Tastatursteuerung? Nachdem das Pad entfernt und neu angelegt wurde, hat Cockpit die Joystick-Weiterleitung möglicherweise abgeschaltet: Stick bewegen oder das Gamepad-Symbol in Cockpit anklicken. Cockpits Joystick-Einstellungsseite schließen. |
| ARMIEREN meldet „Prüfung vor dem Armieren NICHT bestanden: …“ | Die Vorabprüfung ist fehlgeschlagen; der Grund folgt nach dem Doppelpunkt. `python3 vor_dem_armieren` liefert den vollständigen Bericht. |
| „nicht armiert: …“ direkt nach **Ja, armieren** | Die zweite Prüfung im Moment des Klicks ist fehlgeschlagen: keine frischen Befehle, z nicht bei 500 oder ein Stick bzw. eine Taste gedrückt (x, y, r oder t nicht bei 0). Alles loslassen, in STEUERUNG auf **kommt an** warten und erneut starten. |
| „ArduSub hat NICHT armiert (…)“ | ArduSub hat abgelehnt; der Grund in Klammern stammt direkt von ArduSub (zum Beispiel eine PreArm-Meldung). |
| Herunterfahren-Schaltfläche deaktiviert | Sie ist deaktiviert, solange das Fahrzeug armiert ist oder keine frischen Daten ankommen („Herunterfahren (erst DISARM)“ / „(ROV nicht da)“). |
| Tastatursteuerung: `--info` sagt „Zugriff auf /dev/uinput: NEIN“ | Ist die udev-Regel installiert, bist du in der Gruppe `input`, hast du neu gestartet? |
| „Tastatursteuerung NICHT gestartet“ | Ein anderes Programm hält das virtuelle Pad bereits belegt – immer nur eines verwenden. |

## Getestet mit

- BlueROV2 (Standard, Vektor-Rahmen), Navigator, ArduSub 4.5.7 (mit einem zusätzlichen lokalen
  Patch ohne Bezug zu diesen Programmen), BlueOS 1.4.7, Cockpit 1.19.0, Ubuntu 26.04, Python 3.14,
  GTK 4.22.
- **Tastatursteuerung:** Landtest am 2026-11-19, ROV disarmiert, Werte fahrzeugseitig ausgelesen
  (alle Fahrtasten, Kamera, Lichter, 25 Nachrichten pro Sekunde).
- **Gamepad-Übersetzer:** am 2026-11-27 installiert und mit dem ROV (disarmiert) getestet: Sticks,
  Modi, Greifertaste, Trigger, Steuerkreuz; Batterien entnommen → Gerät nach 3,8 s weg, Ausgabe
  neutral; Link-Supervision nach jeder Verbindung 2 s.
- **Prüfung vor dem Armieren:** seit November 2026 vor dem Armieren am ROV des Autors im Einsatz.
- **Anzeigefenster:** Die Seitenlogik läuft seit November 2026 am Fahrzeug. Die
  Armieren-Schaltfläche, das Herunterfahren im Fenster, die Kacheln und die Werkzeug-Schaltflächen
  kamen im Dezember 2026 hinzu und wurden zunächst **nur mit einem simulierten Fahrzeug** getestet
  (echtes GTK-Fenster, Attrappen für BlueOS, Arm-/Shutdown-Befehle und Sonare; Schaltflächen über
  die Barrierefreiheits-Schnittstelle geklickt): Armieren nur nach bestandener Prüfung und „Ja“,
  ein Befehl pro Klick, Disarm-Wiederholungen, Herunterfahren bis „Sonare still“, Neustart,
  Kacheln, Banner, reine Maus-Schaltflächen. Seit 2026-12-11 außerdem: kein Armieren bei z = 0,
  ausgelenkter Achse oder fehlenden Befehlen im Moment von „Ja“; das echte Rückfragefenster (1 s
  Sperre, nicht per Tastatur erreichbar); „BlueOS weg, aber Pi antwortet noch auf Ping“ fordert
  niemals zum Abziehen des Akkus auf, und die Akku-Erinnerung kommt frühestens 10 s nachdem der Pi
  nicht mehr antwortet. Derselbe Prüfstand startet das Fenster auch auf Englisch und schlägt bei
  jedem verbleibenden deutschen Wort auf dem Bildschirm fehl. Der Code wurde zudem zweimal auf
  Logikfehler durchgesehen. Diese Tests sind nicht Teil dieses Repositorys, weil sie aufgezeichnete
  Daten vom Fahrzeug des Autors verwenden.
- **Anzeigefenster am echten Fahrzeug (2026-12-18):** Das Fenster las den echten ROV (disarmiert,
  Cockpit nicht gestartet) auf einem Off-Screen-Display aus; Kacheln, Details, Netzwerk und die
  letzte ROV-Meldung zeigten plausible Werte (Akku 16,1 V, Pi 42 °C, kein Leck, beide Sonare da,
  Antwortzeit etwa 20 ms). Die Armieren-, Herunterfahren- und Werkzeug-Schaltflächen wurden in
  diesem Lauf nicht benutzt. Dabei zeigte sich ein Anzeigefehler, der noch am selben Tag behoben
  wurde: Ohne `MANUAL_CONTROL` von Cockpit blieb die Kachel STEUERUNG auf „…“ statt **KEINE
  BEFEHLE** (Armieren wurde in diesem Fall bereits verweigert). Der Prüfstand bildet diesen Fall
  nun so nach, wie das Fahrzeug tatsächlich antwortet.
- **Schaltflächen am echten Fahrzeug (2026-12-18, an Land):** Die Schaltflächen wurden im echten
  Fenster angeklickt, während ein separater rein lesender Logger das Fahrzeug alle 2 s überwachte.
  ARMIEREN ohne Steuerungseingang von Cockpit: Vorabprüfung lehnte ab, nichts wurde gesendet.
  „Gamepad starten“: `MANUAL_CONTROL` kam mit 25 pro Sekunde an, alle Achsen neutral (z = 500).
  ARMIEREN: Prüfung bestanden, Rückfrage, „Ja“, ein Arm-Befehl (ohne Force); etwa 1 s später
  meldete das Fahrzeug armiert. DISARM: sofort disarmiert. „Gamepad stoppen“. Herunterfahren:
  Befehl angenommen, 20 s später antwortete der Pi nicht mehr auf Ping, 10 s danach kam die
  Akku-Erinnerung, und beim Abziehen des Akkus verstummten die Sonare. Am echten Fahrzeug noch
  nicht erprobt: die Schaltfläche für die Tastatursteuerung und der Neustart.

## Dateien

| Datei | Zweck |
|---|---|
| [`rov_anzeige_fenster.py`](rov_anzeige_fenster.py) | Anzeigefenster (GTK 4) |
| [`rov_anzeige.py`](rov_anzeige.py) | liest das Fahrzeug aus, baut die Seiten (ursprünglich für ein Nextion-Display) |
| [`uebersetzung.py`](uebersetzung.py) | englische Texte des Anzeigefensters (`python3 uebersetzung.py` startet den Selbsttest) |
| [`vor_dem_armieren`](vor_dem_armieren) | Prüfung vor dem Armieren (rein lesend) |
| [`tastatur_pad.py`](tastatur_pad.py), [`start_keyboard.sh`](start_keyboard.sh) | Tastatursteuerung und ihr Starter |
| [`controller_bruecke.py`](controller_bruecke.py), [`start_controller.sh`](start_controller.sh) | Gamepad-Übersetzer und sein Ein-/Aus-Starter |
| [`99-uinput.rules`](99-uinput.rules) | udev-Regel für `/dev/uinput` |
| [`bluetooth/`](bluetooth/) | optionale udev-Regel + systemd-Unit für die 2-s-Bluetooth-Link-Supervision |
| [`assets/`](assets/) | Banner, Badges und Sprachschalter dieser README |

Bezeichner sind Deutsch, Kommentare und Docstrings sind Englisch. Das Anzeigefenster arbeitet intern
mit seinen deutschen Texten und zeigt sie auf Englisch über `uebersetzung.py` an; die Logik
vergleicht niemals angezeigte (übersetzte) Beschriftungen.

## Über das Projekt

Entwickelt von [Kinimod9](https://github.com/Kinimod9) mit Unterstützung von **Claude** (Anthropic)
und auf einem echten Fahrzeug im Einsatz (siehe [Getestet mit](#getestet-mit)). Dieses Repository
hieß bis Dezember 2026 `rov-steuerung`. Keine Verbindung zu Blue Robotics, Microsoft, Amazon oder
dem ArduPilot-Projekt; Produktnamen dienen ausschließlich zur Beschreibung der Kompatibilität.

## Lizenz

MIT – siehe [LICENSE](LICENSE).
