<p align="right">
  <a href="README.md"><img src="./assets/lang-en-active.svg" alt="English" width="88" height="26"></a>&nbsp;<a href="README.de.md"><img src="./assets/lang-de.svg" alt="Deutsch" width="92" height="26"></a>
</p>

<div align="center">

<img src="./assets/banner.svg" alt="rov-anzeige — Topside panel for a BlueROV2 next to Blue Robotics Cockpit" width="100%">

<p>
  <img src="./assets/badge-python.svg" alt="Python 3" width="88" height="26">&nbsp;&nbsp;<img src="./assets/badge-gtk.svg" alt="GTK 4.12+" width="96" height="26">&nbsp;&nbsp;<img src="./assets/badge-linux.svg" alt="Linux" width="70" height="26">&nbsp;&nbsp;<img src="./assets/badge-blueos.svg" alt="BlueOS · ArduSub" width="138" height="26">&nbsp;&nbsp;<a href="LICENSE"><img src="./assets/badge-license.svg" alt="MIT License" width="107" height="26"></a>
</p>

<p>
  <sub><a href="#quick-start">Quick Start</a> · <a href="#the-display-window">Display Window</a> · <a href="#pre-arm-check">Pre-arm Check</a> · <a href="#keyboard-control">Keyboard Control</a> · <a href="#bluetooth-gamepad-translator">Gamepad Translator</a> · <a href="#safety-notes">Safety Notes</a></sub>
</p>

</div>

**The vehicle state at a glance, arm/disarm with a pre-arm check, a clean shutdown that tells you
when to unplug the battery – plus keyboard driving and a translator for a Bluetooth gamepad.**

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>⌨️ Keyboard control</h3>
      Drive the ROV <b>without any gamepad</b>: <kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> to move,
      <kbd>Q</kbd>/<kbd>E</kbd> to yaw, <kbd>R</kbd>/<kbd>F</kbd> up and down, <kbd>Space</kbd> as
      emergency stop, three speed levels, gripper, lights and camera tilt on single keys. Cockpit
      sees an ordinary Xbox gamepad.<br><br>
      <a href="#keyboard-control">→ Keyboard control</a>
    </td>
    <td width="33%" valign="top">
      <h3>🔌 Shutdown with battery reminder</h3>
      One click shuts the Raspberry Pi down cleanly. The window <b>watches until the Pi is really
      off</b> (ping, plus 10 s for the SD card), then tells you in red to unplug the battery – and
      turns green once the sonars have gone silent, so nothing keeps draining the battery.<br><br>
      <a href="#the-display-window">→ Shutdown</a>
    </td>
    <td width="33%" valign="top">
      <h3>🎮 Bluetooth gamepad control</h3>
      Makes a <b>cheap Bluetooth gamepad</b> work in Cockpit: the translator maps its buttons to a
      virtual Xbox gamepad, keeps arming off the pad and sets <b>everything to neutral within a few
      seconds</b> when the radio link is lost.<br><br>
      <a href="#bluetooth-gamepad-translator">→ Gamepad translator</a>
    </td>
  </tr>
</table>

All three are started from buttons in the display window – and never two inputs at the same time.

*"Anzeige" is German for "display". The display window speaks **English**, or German when the
system language is German (`--lang en` / `--lang de` to choose). The other programs still print
German; translations are given below.*

> [!WARNING]
> **These programs arm, disarm and shut down a real vehicle and can move it.** They were written
> for one particular ROV (see [Tested with](#tested-with)). Read the [safety notes](#safety-notes)
> before you use them.

## Contents

- [What is in here](#what-is-in-here)
- [How it fits together](#how-it-fits-together)
- [Quick start](#quick-start)
- [The display window](#the-display-window)
- [Pre-arm check](#pre-arm-check)
- [Keyboard control](#keyboard-control)
- [Bluetooth gamepad translator](#bluetooth-gamepad-translator)
- [Safety notes](#safety-notes)
- [Troubleshooting](#troubleshooting)
- [Tested with](#tested-with)
- [Files](#files)
- [About](#about)

## What is in here

| Part | What it does |
|---|---|
| **Display window** `rov_anzeige_fenster.py` | Six large tiles (state, battery, leak, depth/mode, control input, Pi temperature), one arm/disarm button with a pre-arm check, shutdown/reboot of the vehicle with a battery reminder, buttons to start the gamepad translator or the keyboard control, details and network status, the last message from the vehicle. |
| **Pre-arm check** `vor_dem_armieren` | Read-only check before arming: do driving commands arrive at the right rate, is the vertical axis at rest (z = 500, not 0), is the joystick mapping sane. The arm button only arms after this check passed. |
| **Keyboard control** `tastatur_pad.py` | Drives the ROV from the keyboard through a virtual Xbox 360 gamepad (`uinput`); Cockpit sees an ordinary gamepad. |
| **Gamepad translator** `controller_bruecke.py` | Makes a cheap Bluetooth gamepad (it reports as `1949:0402`) usable in Cockpit by translating it to the same virtual Xbox 360 gamepad, with neutral output on radio loss. |

## How it fits together

```mermaid
flowchart LR
    G["Bluetooth gamepad"] --> B["controller_bruecke.py"]
    K["Keyboard"] --> T["tastatur_pad.py"]
    B -->|uinput| P["virtual Xbox 360 pad"]
    T -->|uinput| P
    P -->|SDL| C["Blue Robotics Cockpit"]
    C -->|"MAVLink MANUAL_CONTROL"| A["ArduSub on the ROV"]
    W["rov_anzeige_fenster.py<br/>display window"] -->|"reads (HTTP GET)"| M["BlueOS / mavlink2rest"]
    W -->|"on click: arm/disarm, shutdown"| M
    M --- A
```

- The display window reads the vehicle through BlueOS (`mavlink2rest`, system information) about
  once per second and pings the Raspberry Pi and the two sonars. It only **writes** when you click: arm/disarm
  commands (`MAV_CMD_COMPONENT_ARM_DISARM`; one for arming, up to three for disarming) or one
  shutdown/reboot request to BlueOS.
- Keyboard control and gamepad translator create the **same** virtual pad; a shared lock makes
  sure only one of them runs.

## Quick start

**Requirements:** Linux, Python 3, GTK **4.12 or newer** for Python (`python3-gi`,
`gir1.2-gtk-4.0`), pyserial (`python3-serial`, imported by `rov_anzeige.py`), `sg` (on Ubuntu from
`util-linux-extra`, normally installed), BlueOS with ArduSub on the vehicle at `192.168.2.2` (the
BlueOS default), Blue Robotics Cockpit on the same computer.

1. **Install the packages** (Debian/Ubuntu):

   ```sh
   sudo apt install python3-gi gir1.2-gtk-4.0 python3-serial
   ```

2. **Start the display window:**

   ```sh
   python3 rov_anzeige_fenster.py
   ```

   The window language follows the system language (German if `LANG` starts with `de`, English
   otherwise); `python3 rov_anzeige_fenster.py --lang en` or `--lang de` overrides it.

   `python3 rov_anzeige_fenster.py --text` reads the vehicle (twice, about a second apart) and
   prints the tiles and pages in the terminal instead.

   **Before you use the arm button, read [Pre-arm check](#pre-arm-check):** out of the box the
   check expects the author's gripper mapping and will refuse to arm on other setups.

3. **For keyboard control or the gamepad translator** (optional): allow access to
   `/dev/uinput` and add yourself to the group `input`, then **reboot once**:

   ```sh
   sudo cp 99-uinput.rules /etc/udev/rules.d/
   sudo usermod -aG input "$USER"
   ```

   *Note:* members of the group `input` can read all input devices, including the keyboard,
   and can create virtual keyboards and mice. Only do this on a computer that you use for the ROV.

4. **For the gamepad translator** (optional): start Cockpit with
   `SDL_GAMECONTROLLER_IGNORE_DEVICES=0x1949/0x0402` so that Cockpit does not also read the raw
   gamepad, and install the Bluetooth rule from [`bluetooth/`](bluetooth/) (see
   [below](#bluetooth-gamepad-translator)).

The buttons in the display window start `start_controller.sh` and `start_keyboard.sh` from the
same folder.

## The display window

<p align="center">
  <img src="./assets/screenshot.png" alt="The display window: six tiles, arm button, tool buttons, details and network status" width="720">
  <br><sub>Screenshot with a simulated vehicle (test bench data), English window texts.</sub>
</p>

From top to bottom (English texts; on a German system the window shows the German original,
given in brackets where it differs a lot):

| Area | Content |
|---|---|
| Banner (only when needed) | red **NO DATA - VALUES OUTDATED** (no new data for 4 s); red **UNPLUG THE BATTERY NOW** (JETZT AKKU ABZIEHEN); orange while shutting down or rebooting; green **Sonars silent** (battery is most likely off) |
| Clock bar | blue, or red **ARMED** (ARMIERT) |
| Six tiles | **STATE** · **BATTERY** (green from 15.2 V, yellow from 14.4 V, red below; 4S battery) · **LEAK** · **DEPTH / MODE** depth and flight mode · **CONTROL INPUT** (STEUERUNG) · **PI TEMPERATURE** Raspberry Pi temperature (yellow from 70 °C, red from 80 °C) |
| Arm button | **ARM** (ARMIEREN) or red **DISARM**, with a status line next to it |
| Tool buttons | **Shut down ROV …** · **Start gamepad / Stop gamepad** (the gamepad translator) · **Start keyboard control** |
| Details / Network | pressures and temperatures inside and in the water, attitude, heading, climb rate, ArduSub uptime · response time, sonars, Pi load, heartbeat – always five rows each (`--` without a connection), so the layout never jumps |
| Last line | **Last ROV message** – the last STATUSTEXT from the vehicle with the time it arrived |

**CONTROL INPUT** tells you whether driving commands really reach the vehicle:
it measures how many `MANUAL_CONTROL` messages from Cockpit arrive per second.

| Tile text | Meaning |
|---|---|
| **arriving (25/s)** green | commands arrive, about 25 per second |
| **NO COMMANDS** orange | no commands – gamepad off, or Cockpit has switched its joystick forwarding off (move a stick or click the gamepad icon in Cockpit), or Cockpit is not running / has not sent a single command since the ROV started (shown after 3 s; before 2026-12-18 the tile stayed at "…" in this case) |
| **z = 0 – DO NOT ARM** red | disarmed and the vertical axis reads 0 = **full thrust down**. Do not arm; check the joystick mapping in Cockpit. |

**Arm button.** The label always comes from the state read from the vehicle, never from the
last click.

- Disarmed: **ARM**. A click first runs the [pre-arm check](#pre-arm-check). Only if it
  passes, a small window asks "Arm now?" and lists any warnings of the check (the warnings
  come from the pre-arm check and are still German). Its buttons **No** and **Yes, arm** only
  become clickable after 1 s, so a repeated
  click cannot fall through. On **Yes, arm** the window checks once more: `MANUAL_CONTROL`
  must still arrive (fresh, at least 2 per second), z must be at rest (500 ± 10) and x, y, r, t
  near 0 (± 20) – a held key or stick at that moment refuses arming. Only then it sends one arm
  command – **without** force, so ArduSub runs its own pre-arm checks. If ArduSub refuses, its
  reason is shown next to the button. A passed check is valid for 30 s. Without fresh data the
  button is disabled.
- Armed: red **DISARM**. One click, no dialog. If the vehicle does not report "disarmed" within
  1.5 s, the command is sent again; the third attempt uses force. DISARM stays clickable even
  when the data is old.

**Shutdown.** **Shut down ROV …** is only clickable when the vehicle reports fresh data
and is not armed. A small window offers **Cancel**, **Reboot** and **Shut down** and shows the battery voltage. Then:

1. orange "shutting down" until the Raspberry Pi no longer answers **ping**
   (three times in a row; up to 90 s). A silent `mavlink2rest` alone does not count – BlueOS
   stops its services before the Pi is actually off;
2. orange "wait another 10 s" so the Pi can finish writing to its SD card;
3. red **UNPLUG THE BATTERY NOW** – the Pi is off, but sonars, lights and electronics still draw
   current from the battery. The window keeps pinging the two sonars;
4. green **Sonars silent** once the sonars have been silent for 20 s – the battery is most likely
   unplugged (or the tether is disconnected – have a look).

If the Pi never answered a ping during the session (ping blocked?), the window does not claim
it is off; it asks you to look at the Pi's LEDs instead. A reboot waits until the Pi was really
gone and answers again (up to 150 s).

The same red reminder appears without a shutdown whenever the Pi cannot be reached but the
sonars still answer and the window has seen the vehicle before ("PI NOT REACHABLE – BUT THE
BATTERY IS STILL CONNECTED"). Right after power-on, when the sonars are up before the Pi, it only
shows an orange "is the ROV starting up?".

**Tool buttons.** They start the programs of this repository in their own session (they keep
running when the window is closed). Gamepad translator and keyboard control are never offered at
the same time: while one runs, the button of the other is disabled. Neither can be **started**
while the vehicle is armed (a newly connected pad could send z = 0); stopping still works.
After a click both buttons are locked for 3 s, and the click re-checks what is running, so a
double click cannot start and stop the translator. While the pre-arm check, the arm question or
the arm command is in progress, all tool buttons are disabled.

**All buttons are mouse-only – also in the two question windows.** They cannot take the keyboard
focus, so the space bar, Enter or the arrow keys – for example while driving with the keyboard
control – can never press a button. Closing a question window counts as **No** / **Cancel**.

The tile and page logic comes from `rov_anzeige.py`, which was first written for a small
Nextion touch display on an Arduino bridge and is reused unchanged here.

Addresses used (BlueOS defaults of the author's setup): vehicle `192.168.2.2` and sonars
`192.168.2.92` / `192.168.2.93` in `rov_anzeige.py` (`BASIS`, `SONARE`); the vehicle address
again in `vor_dem_armieren` (`BASIS_URL_STANDARD` – the check only reports "ok" for this
address, and only then does the window arm); Cockpit's MANUAL_CONTROL as system 255, component
240 in `rov_anzeige_fenster.py` (`MC_URL`). Change all of them together.

## Pre-arm check

`vor_dem_armieren` ("before arming") reads the vehicle through `mavlink2rest` (HTTP GET only)
and fails if, for example:

- the vehicle is not **disarmed** or not in mode **MANUAL**,
- `MANUAL_CONTROL` from Cockpit does not arrive at the expected rate (measured from the message
  counter over at least 2 s, not from timestamps),
- the axes at rest are not x = 0, y = 0, z = 500, r = 0 (an empty joystick mapping in Cockpit
  can send z = 0, which is full thrust down),
- `RC_CHANNELS` on the vehicle does not show the throttle at rest,
- Cockpit's joystick mapping lacks the axes x/y/z/r or the arm/disarm buttons, or puts an axis on
  roll (`axis-t`),
- the gripper buttons 4/5 (LB/RB, regular **and** shift layer) are not mapped as expected.

> [!IMPORTANT]
> **The gripper check is specific to the author's ROV.** There, an ArduSub Lua script (not part of
> this repository) limits the gripper, and LB/RB are mapped to **Script 1 / Script 2**
> (`GREIFER_ERLAUBT = ('skript',)`). With the usual mapping "Actuator 3 min/max momentary" the
> check always fails and the arm button never arms. Without such a script, set
> `GREIFER_ERLAUBT = ('aktuator',)` in `vor_dem_armieren` (keep the trailing comma).

Run it on its own with `python3 vor_dem_armieren` (or `./vor_dem_armieren`); `--json` prints the
result as JSON, `--host` checks another address. On success it writes a small marker file to
`$XDG_RUNTIME_DIR` that other tools can use to see that the check passed in the last 120 s. The
display window runs it for you. Output is German: **BESTANDEN** = passed, **VERSAGT** = failed.

## Keyboard control

`tastatur_pad.py` creates a **virtual Xbox 360 gamepad** through the Linux kernel (`uinput`)
and moves its sticks, triggers and buttons from the keyboard. Start it with `./start_keyboard.sh`
(or the button in the display window) and click into its window: it only drives while it has the
keyboard focus. `python3 tastatur_pad.py --info` checks the setup.

**Driving** – only while held

| Keys | Action | Gamepad input |
|---|---|---|
| <kbd>W</kbd> / <kbd>S</kbd> | forward / backward | left stick, Y axis |
| <kbd>A</kbd> / <kbd>D</kbd> | sideways left / right | left stick, X axis |
| <kbd>Q</kbd> / <kbd>E</kbd> | yaw left / right | right stick, X axis |
| <kbd>R</kbd> / <kbd>F</kbd> | up / down | right stick, Y axis |

> [!WARNING]
> In the keyboard control **<kbd>Enter</kbd> arms the vehicle directly** (and
> <kbd>Backspace</kbd> disarms) through Cockpit's mapping – **without** the pre-arm check and
> without a confirmation. If you want every arming to go through the check, arm with the button
> in the display window instead.

**Stopping and speed:** <kbd>Space</kbd> = emergency stop (all axes to zero at once);
<kbd>F1</kbd> / <kbd>F2</kbd> / <kbd>F3</kbd> = speed level 30 / 60 / 100 % (it always starts
at 30 %). Keys ramp the axes up in 1.5 s and back down in 0.3 s.

**Vehicle, gripper, lights and camera** – the gamepad button is numbered as Cockpit counts it

| Keys | Action on the author's ROV | Gamepad input (Cockpit button) |
|---|---|---|
| <kbd>Enter</kbd> | Arm | Start (9) |
| <kbd>Backspace</kbd> | Disarm | Back (8) |
| <kbd>1</kbd> / <kbd>2</kbd> / <kbd>3</kbd> | mode MANUAL / DEPTH HOLD / STABILIZE | B (1) / X (2) / Y (3) |
| <kbd>O</kbd> / <kbd>Z</kbd> | gripper open / close, only while held | RB (5) / LB (4) |
| <kbd>←</kbd> / <kbd>→</kbd> | lights dimmer / brighter | d-pad left / right (14 / 15) |
| <kbd>↑</kbd> / <kbd>↓</kbd> | ArduSub gain up / down | d-pad up / down (12 / 13) |
| <kbd>Page Up</kbd> / <kbd>Page Down</kbd>, keypad <kbd>8</kbd> / <kbd>2</kbd> | tilt the camera up / down, only while held | RT (7) / LT (6) |
| <kbd>Home</kbd> ("Pos1"), keypad <kbd>5</kbd> | camera to the centre | left stick press (10) |

> [!IMPORTANT]
> What a gamepad button does on the vehicle is defined by the joystick mapping in Cockpit
> together with ArduSub's button parameters (`BTNn_FUNCTION`). The "Action" column is the
> mapping of the author's ROV. **With a different mapping the same key does something else.**
> Check your mapping on Cockpit's joystick page, and close that page again before driving.

Deliberately not provided: the shift layer (button 0) and "input hold" (right stick press,
button 11). With the shift layer the d-pad changes the pitch/roll trim, and ArduSub keeps that
trim after the key is released; input hold keeps driving commands active in the vehicle.

The driving window shows the speed level, whether it has the focus (**AKTIV** = active,
**PAUSE** = no focus, all axes stop), one bar per axis, the gripper state with its run time and
the key table. Console output is German as well.

## Bluetooth gamepad translator

The gamepad used here is an STK-7040RG; it reports as "Amazon Fire Game Controller"
(`1949:0402`) but maps its buttons differently from the original, so Cockpit cannot open it as a
gamepad: the triggers end up on arm/disarm and the d-pad does not arrive at all. The translator
finds it **by its device name** (`NAME_PAD = "STK-7040RG"` in `controller_bruecke.py`); for
another gamepad change that name and check the button codes. `controller_bruecke.py` ("controller
bridge") reads the gamepad exclusively and forwards everything to the same virtual Xbox 360 pad
as the keyboard control:

| Gamepad | Forwarded as |
|---|---|
| sticks, triggers | sticks, triggers |
| d-pad up / down, left / right | ArduSub gain up / down, lights dimmer / brighter |
| LB / RB | gripper close / open, only while held |
| B / X / Y | MANUAL / DEPTH HOLD / STABILIZE |
| left stick press | camera centre |
| Home | Xbox guide button (in Cockpit: lower bar on/off) |

**Not forwarded on purpose:** Back and Start (Start would be arm – arming stays with the mouse),
A (shift in Cockpit: shift + d-pad changes the trim, which ArduSub keeps) and the right stick
press (input hold).

**Radio loss.** When the gamepad disappears, the translator sets everything to neutral. To make
a silent Bluetooth loss show up quickly, the optional rule in [`bluetooth/`](bluetooth/) sets
the link supervision timeout to 2 s each time the gamepad connects (`hcitool lst … 3200`); the
translator checks the value after connecting and warns if it is not 2 s. This needs `hcitool`
(BlueZ; on some distributions only in a "deprecated tools" package). Install:

```sh
sudo cp bluetooth/99-rov-controller-lsto.rules /etc/udev/rules.d/
sudo cp bluetooth/rov-bt-lsto@.service /etc/systemd/system/
sudo udevadm control --reload && sudo systemctl daemon-reload
```

A Bluetooth stall *without* the device disappearing is not detected: keep the Disarm button in
reach. Start and stop the translator with `./start_controller.sh` (a toggle) or the button in
the display window; its log goes to `controller_bruecke.log` in the same folder.

## Safety notes

> [!CAUTION]
> **One input at a time.** Keyboard control and gamepad translator share a lock
> (`$XDG_RUNTIME_DIR/rov_xbox_pad.lock`), so only one of them can create the virtual pad. A
> second, real gamepad is not covered by this lock: with two pads Cockpit takes the values of
> whichever reported last.

- **Before arming, check what reaches the vehicle** – the pre-arm check does this; the CONTROL INPUT
  tile shows it continuously. z = 0 at rest is full thrust down. Check again after every Cockpit
  update: Cockpit syncs the joystick mapping with the vehicle and can change it.
- **On land use only MANUAL.** DEPTH HOLD and STABILIZE chase a set point that they never reach
  in air, and the thrusters spin up without any input.
- **Do not shut down or reboot in the water**, and unplug the battery after every shutdown:
  without the Pi, sonars and electronics keep draining it.
- **Disarm:** the red DISARM button in the display window or in Cockpit. Both work with the
  mouse; keep one of them in reach.
- **Gripper (Newton Subsea Gripper R1): hold, don't tap.** Repeated short presses drive the motor
  into the end stop with full stall current every time.

## Troubleshooting

| Problem | What to check |
|---|---|
| CONTROL INPUT shows **NO COMMANDS** | Is the gamepad translator or the keyboard control running? After the pad was removed and created again, Cockpit may have switched joystick forwarding off: move a stick or click the gamepad icon in Cockpit. Close Cockpit's joystick settings page. |
| ARM says "Pre-arm check NOT passed: …" | The pre-arm check failed; the reason follows the colon (in German, from the check). Run `python3 vor_dem_armieren` for the full report. |
| "not armed: …" right after **Yes, arm** | The second check at the moment of the click failed: no fresh commands, z not at 500, or a stick/key held (x, y, r or t not at 0). Let go of everything, wait for **arriving** in CONTROL INPUT and start again. |
| "ArduSub hat NICHT armiert (…)" | ArduSub refused; the reason in brackets is ArduSub's own (for example a PreArm message). |
| Shutdown button disabled | It is disabled while the vehicle is armed or no fresh data arrives ("Shutdown (DISARM first)" / "(ROV not present)"). |
| Keyboard control: `--info` says "Zugriff auf /dev/uinput: NEIN" | Is the udev rule installed, are you in the group `input`, did you reboot? |
| "Tastatursteuerung NICHT gestartet" | Another program already holds the virtual pad – use only one of them. |

## Tested with

- BlueROV2 (standard, vectored frame), Navigator, ArduSub 4.5.7 (with an additional local patch,
  unrelated to these programs), BlueOS 1.4.7, Cockpit 1.19.0, Ubuntu 26.04, Python 3.14,
  GTK 4.22.
- **Keyboard control:** land test on 2026-11-19, ROV disarmed, values read on the vehicle side
  (all driving keys, camera, lights, 25 messages per second).
- **Gamepad translator:** installed and tested with the ROV (disarmed) on 2026-11-27: sticks,
  modes, gripper button, triggers, d-pad; batteries pulled → device gone after 3.8 s, output
  neutral; link supervision 2 s after every connect.
- **Pre-arm check:** used before arming on the author's ROV since November 2026.
- **Display window:** the page logic has been shown on the vehicle since November 2026. The arm
  button, the shutdown inside the window, the tiles and the tool buttons were added in December
  2026 and were first tested **only with a simulated vehicle** (real GTK window, stand-ins
  for BlueOS, the arm/shutdown commands and the sonars; buttons clicked through the accessibility
  interface): arming only after a passed check and "Yes", one command per click, disarm retries,
  shutdown until "Sonars silent", reboot, tiles, banners, mouse-only buttons. Since 2026-12-11
  also: no arming when z = 0, a held axis or missing commands at the moment of "Yes"; the real
  question window (1 s lock, not reachable by keyboard); "BlueOS gone but Pi still answers
  ping" never asks to unplug the battery, and the battery reminder comes at least 10 s after the
  Pi stopped answering. The same test bench also runs the window in English and fails on any
  German word left on screen. The code was also reviewed twice for logic errors. These tests are not
  included in this repository because they use recorded data from the author's vehicle.
- **Display window with the real vehicle (2026-12-18):** the window read the real ROV (disarmed,
  Cockpit not running) on an off-screen display; tiles, details, network and the last ROV
  message showed plausible values (battery 16.1 V, Pi 42 °C, no leak, both sonars present,
  response time about 20 ms). The arm, shutdown and tool buttons were not used in this run.
  It showed one display bug, fixed the same day: without any `MANUAL_CONTROL` from Cockpit the
  CONTROL INPUT tile stayed at "…" instead of **NO COMMANDS** (arming was already refused in
  that case). The test bench now models this case as the vehicle really answers.
- **Buttons with the real vehicle (2026-12-18, on land):** the buttons were clicked in the real
  window while a separate read-only logger watched the vehicle every 2 s. ARM without any
  control input from Cockpit: the pre-arm check refused and nothing was sent. "Start
  controller": `MANUAL_CONTROL` arrived at 25 per second with all axes neutral (z = 500). ARM:
  check passed, question, "Yes", one arm command (no force); the vehicle reported armed about 1 s
  later. DISARM: disarmed at once. "Stop controller". Shutdown: command accepted, the Pi stopped
  answering ping 20 s later, the battery reminder came 10 s after that, and the sonars went
  silent when the battery was unplugged. Not yet tried on the real vehicle: the keyboard-control
  button and reboot.

## Files

| File | Purpose |
|---|---|
| [`rov_anzeige_fenster.py`](rov_anzeige_fenster.py) | display window (GTK 4) |
| [`rov_anzeige.py`](rov_anzeige.py) | reads the vehicle, builds the pages (originally for a Nextion display) |
| [`uebersetzung.py`](uebersetzung.py) | English texts of the display window (`python3 uebersetzung.py` runs its self-test) |
| [`vor_dem_armieren`](vor_dem_armieren) | pre-arm check (read-only) |
| [`tastatur_pad.py`](tastatur_pad.py), [`start_keyboard.sh`](start_keyboard.sh) | keyboard control and its starter |
| [`controller_bruecke.py`](controller_bruecke.py), [`start_controller.sh`](start_controller.sh) | gamepad translator and its on/off starter |
| [`99-uinput.rules`](99-uinput.rules) | udev rule for `/dev/uinput` |
| [`bluetooth/`](bluetooth/) | optional udev rule + systemd unit for the 2 s Bluetooth link supervision |
| [`assets/`](assets/) | banner and badges of this README |

Identifiers are German, comments and docstrings are English. The display window works with its
German texts internally and shows them through `uebersetzung.py` in English; the logic never
compares displayed (translated) labels.

## About

Built by [Kinimod9](https://github.com/Kinimod9) with the help of **Claude** (Anthropic) and used on a real
vehicle (see [Tested with](#tested-with)). This repository was called `rov-steuerung`
("ROV control") until December 2026. Not affiliated with Blue Robotics, Microsoft, Amazon or the
ArduPilot project; product names are only used to describe compatibility.

## License

MIT – see [LICENSE](LICENSE).
