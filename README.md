# rov-steuerung

**Drive a BlueROV2 with the keyboard in Blue Robotics Cockpit – no gamepad needed, nothing
to change in Cockpit.**

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Platform: Linux](https://img.shields.io/badge/platform-Linux-lightgrey.svg)
![Python 3](https://img.shields.io/badge/python-3-blue.svg)
![GTK 4](https://img.shields.io/badge/GTK-4-4a86cf.svg)

`tastatur_pad.py` creates a **virtual Xbox 360 gamepad** through the Linux kernel
(`uinput`) and moves its sticks, triggers and buttons from the keyboard. Cockpit sees an
ordinary gamepad and uses its normal joystick mapping.

> [!WARNING]
> **This program moves a real vehicle.** It was written for one particular ROV and has
> only been tested there. Read the [safety notes](#safety-notes) before you use it.

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [Quick start](#quick-start)
- [Key bindings](#key-bindings)
- [The driving window](#the-driving-window)
- [Safety notes](#safety-notes)
- [Troubleshooting](#troubleshooting)
- [Tested with](#tested-with)
- [Roadmap](#roadmap)
- [About](#about)

## Features

- 🎮 **Everything for driving:** four driving axes, arm/disarm, driving modes, gripper,
  lights, ArduSub gain, camera tilt and camera centre.
- 🐢 **Smooth and limited:** keys ramp the axes up (1.5 s to full deflection) and back down
  quickly (0.3 s); three speed levels (30 / 60 / 100 %), always starting at 30 %.
- 🛑 **Stops reliably:** emergency stop on the space bar, dead man's switch when the window
  loses the focus, neutral before the pad is removed – also after an unexpected error.
- 🔒 **One pad at a time:** a shared lock prevents a second virtual pad from this project.
- 🧩 **No changes to Cockpit**, no Python packages beyond GTK; `uinput` is driven with the
  standard library only.

## How it works

```mermaid
flowchart LR
    K["Keyboard"] --> T["tastatur_pad.py<br/>driving window"]
    T -->|uinput| P["virtual Xbox 360 pad<br/>045e:028e"]
    P -->|SDL| C["Blue Robotics Cockpit"]
    C -->|"MAVLink<br/>MANUAL_CONTROL"| A["ArduSub<br/>on the ROV"]
```

- In the AppImage, Cockpit reads gamepads through SDL, and SDL reads `/dev/input/event*`
  directly from the kernel. The keyboard window may therefore have the focus while Cockpit
  stays visible next to it and still receives the axes. (Checked in the code of
  Cockpit 1.18.4; driving also works with Cockpit 1.19.0.)
- The virtual pad reports itself as `045e:028e` ("Microsoft X-Box 360 pad"), so SDL opens it
  as a game controller with the standard Xbox 360 layout.
- Cockpit's joystick calibration (dead zone) also applies to the virtual pad. On the
  author's setup the dead zone is switched off, so the speed levels arrive at the vehicle
  exactly as 300 / 600 / 1000.

## Quick start

**Requirements:** Linux with `uinput`, Python 3, GTK 4 for Python (`python3-gi`,
`gir1.2-gtk-4.0`), `sg` (on Ubuntu from the package `util-linux-extra`, normally
installed), Blue Robotics Cockpit and ArduSub (see [Tested with](#tested-with)).

1. **Install the packages** (Debian/Ubuntu):

   ```sh
   sudo apt install python3-gi gir1.2-gtk-4.0
   ```

2. **Allow access to `/dev/uinput`:** install the udev rule from this repository and add
   yourself to the group `input`, then **reboot once**, so that the rule is applied and the
   new group membership is active.

   ```sh
   sudo cp 99-uinput.rules /etc/udev/rules.d/
   sudo usermod -aG input "$USER"
   ```

   *Note:* members of the group `input` can read all input devices, including the
   keyboard, and through `/dev/uinput` they can create virtual keyboards and mice. Only do
   this on a computer that you use for the ROV.

3. **Check the setup:**

   ```sh
   python3 tastatur_pad.py --info
   ```

4. **Start it:** `./start_keyboard.sh` (or `sg input -c 'python3 tastatur_pad.py'`).
   Start it **before** you expect anything from Cockpit – Cockpit picks up the new pad by
   itself, there is no need to restart Cockpit. Click into the driving window: it must have
   the keyboard focus.

More options: `python3 tastatur_pad.py --test` creates the device, shows its nodes and
removes it again (with Cockpit running, wait a few seconds before you start the keyboard
control afterwards). `--test --sweep` additionally sweeps one axis slowly and
**moves the ROV if it is armed**. The start script itself takes no options.

## Key bindings

The keys follow the active keyboard layout; the program was made on a German QWERTZ
keyboard.

**Driving** – only while held

| Keys | Action | Gamepad input |
|---|---|---|
| <kbd>W</kbd> / <kbd>S</kbd> | forward / backward | left stick, Y axis |
| <kbd>A</kbd> / <kbd>D</kbd> | sideways left / right | left stick, X axis |
| <kbd>Q</kbd> / <kbd>E</kbd> | yaw left / right | right stick, X axis |
| <kbd>R</kbd> / <kbd>F</kbd> | up / down | right stick, Y axis |

**Stopping and speed**

| Keys | Action |
|---|---|
| <kbd>Space</kbd> | **emergency stop:** all axes to zero at once, also releases held keys |
| <kbd>F1</kbd> / <kbd>F2</kbd> / <kbd>F3</kbd> | speed level 30 / 60 / 100 % (it always starts at 30 %) |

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
> mapping of the author's ROV. **With a different mapping the same key does something
> else** – for example, <kbd>Enter</kbd> might not be Arm. Check your mapping on
> Cockpit's joystick page before you use the program, and close that page again before
> driving.

Deliberately not provided: the shift layer (button 0) and "input hold" (right stick press,
button 11). With the shift layer, the d-pad changes the pitch/roll trim, and ArduSub keeps
that trim after the key is released; input hold keeps driving commands active in the
vehicle.

## The driving window

The window shows the speed level, whether it has the keyboard focus (**AKTIV** = active,
**PAUSE** = no focus, all axes stop), one bar per driving axis, the gripper state with its
run time, and the full key table. The texts in the window and the console output
(`--info`, `--test`, error messages) are in German – for example "Leertaste = NOT-AUS" means
"space bar = emergency stop".

## Safety notes

> [!CAUTION]
> **Keyboard OR gamepad, never both.** With two pads, Cockpit takes the values of whichever
> reported last, and the driving commands jump between them. The program does not start if
> another program of this project already holds the virtual pad (lock file
> `$XDG_RUNTIME_DIR/rov_xbox_pad.lock`). A real gamepad is not covered by this lock.

- **Before arming, check what reaches the vehicle:** MANUAL_CONTROL must arrive about
  25 times per second, and at rest it must read x = 0, y = 0, z = 500, r = 0. If the
  joystick mapping in Cockpit is empty, z can arrive as 0 at rest, which is full thrust
  downwards. Read MANUAL_CONTROL on the vehicle side (for example through BlueOS's
  MAVLink tools), not on Cockpit's joystick page, which shows raw values. Take the rate
  from the difference of the message counter over at least 2 seconds, not from timestamps.
  Check again after every Cockpit update or downgrade: Cockpit syncs the joystick mapping
  with the vehicle and can change it.
- **On land use only MANUAL** (<kbd>1</kbd>). DEPTH HOLD and STABILIZE chase a set point
  that they never reach in air, and the vertical thrusters spin up without any key being
  pressed. <kbd>2</kbd> and <kbd>3</kbd> sit right above <kbd>Q</kbd> <kbd>W</kbd>
  <kbd>E</kbd>.
- **The arrow keys up/down change ArduSub's own gain**, in addition to F1–F3. After each
  start of ArduSub it is back at `JS_GAIN_DEFAULT`. Check it before driving.
- **Gripper (Newton Subsea Gripper R1): hold, don't tap.** Repeated short presses drive the
  motor into the end stop with full stall current every time. The window shows the run
  time and warns after 3 s.
- **Stopping:** <kbd>Space</kbd> sets all axes to zero. Closing the window,
  <kbd>Ctrl</kbd>+<kbd>C</kbd> or `kill` set everything to neutral before the pad is
  removed. After an unexpected error the program also sets the pad to neutral and removes
  it, because ArduSub's pilot failsafe does not trigger as long as Cockpit keeps sending
  the last values. Once the pad is gone, Cockpit stops sending MANUAL_CONTROL, and
  ArduSub's pilot failsafe acts after `FS_PILOT_TIMEOUT` (on the author's ROV: disarm
  after 3 s).
- Keep the Disarm button in Cockpit within reach.

## Troubleshooting

| Problem | What to check |
|---|---|
| The program cannot open `/dev/uinput` (`--info` says "Zugriff auf /dev/uinput: NEIN") | Is the udev rule installed, are you in the group `input`, and did you reboot after the setup? Then run `python3 tastatur_pad.py --info` again. |
| A window says "Tastatursteuerung NICHT gestartet" | Another program already holds the virtual pad – usually a second window of the keyboard control or the Bluetooth translator. Use only one of them. |
| Keys do nothing, the window shows **PAUSE** | The driving window has lost the keyboard focus. Click into it. |
| The pad works, but nothing reaches the vehicle | Close Cockpit's joystick settings page (while it is open, Cockpit forwards no joystick input; seen with Cockpit 1.18.4). Do not remove the pad and create it again within 3 seconds: Cockpit then mistakes its own messages for those of a second ground station, switches the joystick forwarding off and shows a warning. |
| A key does something unexpected | Check the joystick mapping in Cockpit and the `BTNn_FUNCTION` parameters of your vehicle (see [Key bindings](#key-bindings)). |

## Tested with

- BlueROV2 (standard, vectored frame) with ArduSub 4.5.7 (on the author's ROV with an
  additional local patch, unrelated to joystick input, since 2026-11-10).
- Cockpit 1.18.4 (axes measured end to end on 2026-10-20/21) and Cockpit 1.19.0 (driving
  keys checked on 2026-11-10) – both with the previous version of the program, which has
  the same driving loop.
- This version (new display, camera keys, changed key handling): land test on 2026-11-19
  with Cockpit 1.19.0, ROV disarmed, values read on the vehicle side. All eight driving keys
  arrived with the right axis, direction and size (±300 at 30 %, z = 650 / 350) and went
  back to rest on release; camera tilt up/down (also checked in the camera image) and
  centre, lights dimmer/brighter, MANUAL_CONTROL at 25 messages per second.
- The key handling was also tested without a real window or device, with stand-ins for GTK
  and the pad (these tests are not included in this repository).
- Ubuntu 26.04, Python 3.14, GTK 4.22.

## Roadmap

- A translator for a Bluetooth gamepad, with a watchdog against silent Bluetooth stalls,
  will follow in this repository once it has been installed and tested on the vehicle.

## Files

| File | Purpose |
|---|---|
| [`tastatur_pad.py`](tastatur_pad.py) | the program (identifiers and window texts are German, comments are English) |
| [`start_keyboard.sh`](start_keyboard.sh) | starts it with the rights of the group `input` |
| [`99-uinput.rules`](99-uinput.rules) | udev rule for `/dev/uinput` |

## About

Written with the help of an AI assistant (Claude by Anthropic) and tested by the author on
a real vehicle (see [Tested with](#tested-with)). Not affiliated with Blue Robotics,
Microsoft or the ArduPilot project; product names are only used to describe compatibility.

## License

MIT – see [LICENSE](LICENSE).
