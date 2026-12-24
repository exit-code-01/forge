#!/bin/bash
# usage: tools/dev/rundev.sh <seconds> [cap.png]
# Dev-mode run (FORGE_DEV file console + FORGE_AUTOPLAY), log to build/_dev.log.
# The engine reads build/_cmd.lua (file-drop console); build/_start.lua is copied
# there first if present. Run under Git Bash. Env overrides:
#   FORGE_EXE  path to exe (default build/debug/bin/forge_sandbox.exe)
# Stops only the copy it started itself: another one may be somebody playing.
cd "$(dirname "$0")/../.." || exit 1
EXE="${FORGE_EXE:-build/debug/bin/forge_sandbox.exe}"
rm -f build/_cmd.lua
[ -f build/_start.lua ] && cp build/_start.lua build/_cmd.lua
FORGE_DEV=1 FORGE_AUTOPLAY=1 "$EXE" > build/_dev.log 2>&1 &
PID=$!
sleep ${1:-8}
[ -n "$2" ] && python tools/dev/gui.py cap "$2"
W="$(cat /proc/$PID/winpid 2>/dev/null)" && taskkill //F //PID "$W" >/dev/null 2>&1
grep -v TRACE build/_dev.log | grep -i -E "error|warn|fatal|vuid|script " | head -20
