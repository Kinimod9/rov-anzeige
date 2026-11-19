#!/bin/bash
# Starts the keyboard control with the rights of the group "input"
# (needed for /dev/uinput), from the folder this script is in.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
exec sg input -c 'exec python3 tastatur_pad.py'
