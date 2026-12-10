#!/bin/bash
# Toggle for the Bluetooth gamepad translator (controller_bruecke.py).
# First call: start it. If it is already running: stop it (it sets everything
# to neutral first). Messages are shown as desktop notifications.
# Needs the group "input" (for /dev/uinput and the gamepad), see 99-uinput.rules.
HIER="$(dirname "$(readlink -f "$0")")"
LOG="$HIER/controller_bruecke.log"
pid() { ps -eo pid,comm,args | awk '$2=="python3" && /controller_bruecke\.py/ {print $1; exit}'; }
melde() { command -v notify-send >/dev/null && notify-send "$@"; echo "$*"; }

P=$(pid)
if [ -n "$P" ]; then
  kill -TERM "$P"
  for i in 1 2 3 4 5 6 7 8 9 10; do sleep 0.3; ps -p "$P" >/dev/null || break; done
  if ps -p "$P" >/dev/null; then
    melde -u critical "ROV-Controller" "Uebersetzer (PID $P) reagiert nicht. Nicht armen."
  else
    melde "ROV-Controller" "Uebersetzer beendet. Der Controller tut jetzt nichts mehr."
  fi
  exit 0
fi

cd "$HIER" || exit 1
setsid nohup sg input -c 'exec python3 -u controller_bruecke.py' >>"$LOG" 2>&1 </dev/null &
sleep 2
if [ -n "$(pid)" ]; then
  melde "ROV-Controller" "Uebersetzer laeuft. Controller einschalten. Beenden: Starter noch einmal anklicken."
else
  melde -u critical "ROV-Controller NICHT gestartet" "$(tail -1 "$LOG")"
fi
