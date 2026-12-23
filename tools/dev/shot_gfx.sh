#!/bin/bash
# Screenshots the ten views of shot_gfx.lua into <outdir>. Runs in its own folder
# build/_run/shot (assets junction, throwaway settings), so the player's
# settings.ini and saves are untouched. Meant for the NVIDIA GPU: gui.py captures
# of the AMD one have come out blank at times. gui.py finds the window by its title, so this run
# gets its own (FORGE_TITLE, default "Forge shots").
# usage (Git Bash): tools/dev/shot_gfx.sh <outdir>   env: FORGE_EXE, FORGE_GFX...
#   FORGE_SHOT_LUA     other views than shot_gfx.lua ("T> SHOT <n>_<name>" lines, then "T> DONE")
#   FORGE_SHOT_ASSETS  another assets folder (to try art that is not in the repo)
cd "$(dirname "$0")/../.." || exit 1
ROOT="$PWD"
OUT="$(realpath -m "${1:?usage: shot_gfx.sh <outdir>}")"
EXE="$(realpath "${FORGE_EXE:-build/release/bin/forge_sandbox.exe}")"
D="$ROOT/build/_run/shot"
ASSETS="$(realpath "${FORGE_SHOT_ASSETS:-assets}")"
export FORGE_TITLE="${FORGE_TITLE:-Forge shots}"
export FORGE_TEXCACHE="${FORGE_TEXCACHE:-$(cygpath -am "$ROOT/build/_texcache")}" # as gate.sh
mkdir -p "$D/build" "$OUT"
rm -rf "$D/build/_saves" "$OUT"/*.png
link() { MSYS2_ARG_CONV_EXCL='*' cmd.exe /c "$@" >/dev/null 2>&1; }
[ -e "$D/assets" ] && link rmdir "$(cygpath -w "$D/assets")" # a junction left by a killed run
link mklink /J "$(cygpath -w "$D/assets")" "$(cygpath -w "$ASSETS")"
printf 'volume=0\nfullscreen=0\n' >"$D/settings.ini"
cp "${FORGE_SHOT_LUA:-tools/dev/shot_gfx.lua}" "$D/build/_cmd.lua"
(cd "$D" && FORGE_DEV=1 FORGE_AUTOPLAY=1 exec "$EXE" >run.log 2>&1) &
PID=$!
finish() {
    if kill -0 $PID 2>/dev/null; then
        # (winpid is read now: right after launch it still names the shell)
        taskkill //PID "$(cat /proc/$PID/winpid 2>/dev/null)" >/dev/null 2>&1
        sleep 2
        kill -0 $PID 2>/dev/null && kill -9 $PID
    fi
    link rmdir "$(cygpath -w "$D/assets")" # the junction only
}
trap finish EXIT
seen=0
end=$((SECONDS + 150))
while [ $SECONDS -lt $end ] && kill -0 $PID 2>/dev/null; do
    total=$(grep -ac 'T> SHOT [0-9]' "$D/run.log")
    if [ "$total" -gt $seen ]; then
        name=$(grep -ao 'T> SHOT [0-9][^ ]*' "$D/run.log" | tail -1 | awk '{print $3}' | tr -d '\r')
        python tools/dev/gui.py cap "$OUT/$name.png" >/dev/null
        seen=$total
    fi
    grep -aq 'T> DONE' "$D/run.log" && break
    sleep 0.2
done
grep -aE 'T> SHOT ERROR|selected GPU' "$D/run.log" | head -5
echo "$(ls "$OUT"/*.png 2>/dev/null | wc -l) views in $OUT"
