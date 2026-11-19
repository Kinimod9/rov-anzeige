# rov-steuerung – keyboard control for a BlueROV2 in Cockpit

Drive a BlueROV2 (ArduSub) with the keyboard in
[Blue Robotics Cockpit](https://github.com/bluerobotics/cockpit), without changing Cockpit.

`tastatur_pad.py` creates a **virtual Xbox 360 gamepad** through the Linux kernel
(`uinput`) and moves its sticks, triggers and buttons from the keyboard. Cockpit sees an
ordinary gamepad and uses its normal joystick mapping.

> **Warning: this program moves a real vehicle.** It was written for one particular ROV
> and has only been tested there. Read the [safety notes](#safety-notes) before you use it.

A translator for a Bluetooth gamepad (with a watchdog against silent Bluetooth stalls)
will follow later in this repository.

## How it works

- In the AppImage, Cockpit reads gamepads through SDL, and SDL reads `/dev/input/event*`
  directly from the kernel. The keyboard window may therefore have the focus while Cockpit
  stays visible next to it and still receives the axes. (Checked in the code of
  Cockpit 1.18.4; driving also works with Cockpit 1.19.0.)
- The virtual pad reports itself as `045e:028e` ("Microsoft X-Box 360 pad"), so SDL opens it
  as a game controller with the standard Xbox 360 layout.
- Holding a key moves the matching stick axis with a ramp (1.5 s to full deflection,
  0.3 s back to the centre). Three speed levels limit the maximum deflection.
- Cockpit's joystick calibration (dead zone) also applies to the virtual pad. On the
  author's setup the dead zone is switched off, so the speed levels arrive at the vehicle
  exactly as 300 / 600 / 1000.
- Only the Python standard library is used for `uinput`; the window uses GTK 4.

## Requirements

- Linux with `uinput`, Python 3 and GTK 4 for Python (`python3-gi`, `gir1.2-gtk-4.0`).
- `sg` (on Ubuntu from the package `util-linux-extra`, normally installed).
- Write access to `/dev/uinput` through the group `input` (see [Setup](#setup)).
- Blue Robotics Cockpit and ArduSub; see [Tested with](#tested-with).

## Setup

1. Install the packages (Debian/Ubuntu):

   ```sh
   sudo apt install python3-gi gir1.2-gtk-4.0
   ```

2. Install the udev rule from this repository and add yourself to the group `input`:

   ```sh
   sudo cp 99-uinput.rules /etc/udev/rules.d/
   sudo usermod -aG input "$USER"
   ```

   Then reboot once, so that the rule is applied to `/dev/uinput` and the new group
   membership is active.

   Note: members of the group `input` can read all input devices, including the keyboard,
   and through `/dev/uinput` they can create virtual keyboards and mice. Only do this on a
   computer that you use for the ROV.

3. Check the setup:

   ```sh
   python3 tastatur_pad.py --info
   ```

## Usage

- Start the keyboard control with `./start_keyboard.sh`
  (or `sg input -c 'python3 tastatur_pad.py'`). The start script takes no options; for the
  checks below call `python3 tastatur_pad.py` directly.
- Start it **before** you expect anything from Cockpit. Cockpit picks up the new pad by
  itself; there is no need to restart Cockpit.
- Do not remove the pad and create it again within 3 seconds while Cockpit is running.
  Otherwise Cockpit mistakes its own messages for those of a second ground station,
  switches the joystick forwarding off and shows a warning.
- Close Cockpit's joystick settings page before driving: while it is open, Cockpit
  forwards no joystick input (seen with Cockpit 1.18.4).
- The driving window must have the keyboard focus. When it loses the focus, all keys are
  released (dead man's switch). Keep Cockpit visible next to it.
- `python3 tastatur_pad.py --test` creates the device, shows its nodes and removes it again
  (with Cockpit running, wait a few seconds before you start the keyboard control
  afterwards). `--test --sweep` additionally sweeps one axis slowly and **moves the ROV if
  it is armed**.

The texts in the window and the console output (`--info`, `--test`, error messages) are in
German (for example "Leertaste = NOT-AUS" means "space bar = emergency stop").

## Keys

| Key | Action on the author's ROV | Gamepad input (Cockpit button) |
|---|---|---|
| W / S | forward / backward | left stick, Y axis |
| A / D | sideways left / right | left stick, X axis |
| Q / E | yaw left / right | right stick, X axis |
| R / F | up / down | right stick, Y axis |
| Space | **emergency stop**: all axes to zero at once, also releases held keys | – |
| F1 / F2 / F3 | speed level 30 / 60 / 100 % (it always starts at 30 %) | – |
| Enter | Arm | Start (9) |
| Backspace | Disarm | Back (8) |
| 1 / 2 / 3 | mode MANUAL / DEPTH HOLD / STABILIZE | B (1) / X (2) / Y (3) |
| O / Z | gripper open / close, only while held | RB (5) / LB (4) |
| Left / Right arrow | lights dimmer / brighter | d-pad left / right (14 / 15) |
| Up / Down arrow | ArduSub gain up / down | d-pad up / down (12 / 13) |
| Page Up / Page Down, keypad 8 / 2 | tilt the camera up / down, only while held | RT (7) / LT (6) |
| Home, keypad 5 | camera to the centre | left stick press (10) |

What a gamepad button does on the vehicle is defined by the joystick mapping in Cockpit
together with ArduSub's button parameters (`BTNn_FUNCTION`). The "Action" column is the
mapping of the author's ROV. **With a different mapping the same key does something
else** – for example, Enter might not be Arm. Check your mapping on Cockpit's joystick
page before you use the program (and close that page again before driving).

Deliberately not provided: the shift layer (button 0) and "input hold" (right stick press,
button 11). With the shift layer, the d-pad changes the pitch/roll trim, and ArduSub keeps
that trim after the key is released; input hold keeps driving commands active in the
vehicle.

## Safety notes

- **Keyboard OR gamepad, never both.** With two pads, Cockpit takes the values of whichever
  reported last, and the driving commands jump between them. The program does not start
  if another program of this project already holds the virtual pad (lock file
  `$XDG_RUNTIME_DIR/rov_xbox_pad.lock`). A real gamepad is not covered by this lock.
- **Before arming, check what reaches the vehicle:** MANUAL_CONTROL must arrive about
  25 times per second, and at rest it must read x = 0, y = 0, z = 500, r = 0. If the
  joystick mapping in Cockpit is empty, z can arrive as 0 at rest, which is full thrust
  downwards. Read MANUAL_CONTROL on the vehicle side (for example through BlueOS's
  MAVLink tools), not on Cockpit's joystick page, which shows raw values. Take the rate
  from the difference of the message counter over at least 2 seconds, not from timestamps.
  Check again after every Cockpit update or downgrade: Cockpit syncs the joystick mapping
  with the vehicle and can change it.
- **On land use only MANUAL (key 1).** DEPTH HOLD and STABILIZE chase a set point that
  they never reach in air, and the vertical thrusters spin up without any key being
  pressed. Keys 2 and 3 sit right above Q/W/E.
- **The arrow keys up/down change ArduSub's own gain**, in addition to F1–F3. After each
  start of ArduSub it is back at `JS_GAIN_DEFAULT`. Check it before driving.
- **Gripper (Newton Subsea Gripper R1): hold, don't tap.** Repeated short presses drive the
  motor into the end stop with full stall current every time. The window shows the run
  time and warns after 3 s.
- **Stopping:** Space sets all axes to zero. Closing the window, Ctrl-C or `kill` set
  everything to neutral before the pad is removed. After an unexpected error the program
  also sets the pad to neutral and removes it, because ArduSub's pilot failsafe does not
  trigger as long as Cockpit keeps sending the last values. Once the pad is gone, Cockpit
  stops sending MANUAL_CONTROL, and ArduSub's pilot failsafe acts after `FS_PILOT_TIMEOUT`
  (on the author's ROV: disarm after 3 s).
- Keep the Disarm button in Cockpit within reach.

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

## Files

- `tastatur_pad.py` – the program. Identifiers and window texts are German, the comments
  are English.
- `start_keyboard.sh` – starts it with the rights of the group `input`.
- `99-uinput.rules` – udev rule for `/dev/uinput`.

## About

Written with the help of an AI assistant (Claude by Anthropic) and tested by the author on
a real vehicle (see [Tested with](#tested-with)). Not affiliated
with Blue Robotics, Microsoft or the ArduPilot project; product names are only used to
describe compatibility.

## License

MIT, see [LICENSE](LICENSE).
