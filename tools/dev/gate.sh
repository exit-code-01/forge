#!/bin/bash
# The verification gate: the four sequencers, run in parallel, each in its own
# run folder build/_run/<suite>/ (a junction to the real assets/, its own
# build/_cmd.lua, saves and log, a throwaway settings.ini), so the player's
# settings.ini and saves are never read or written.
#
# Usage (Git Bash): tools/dev/gate.sh [suite...]      suites: all surface spillway mesh ending deaths pack book nav quests
#                                                    combat wood opening ground play1 play3 out1 out3
#   FORGE_EXE        exe to test (default build/debug/bin/forge_sandbox.exe;
#                    validation messages only appear with a debug build)
#   FORGE_GATE_JOBS  instances at once (default 4; use 2 or 1 if timing checks flake)
#   Other FORGE_* variables (FORGE_GPU, FORGE_GFX, FORGE_VSYNC...) reach the game.
# Logs stay in build/_run/<suite>/run.log. Exit status is nonzero on any failure.
cd "$(dirname "$0")/../.." || exit 1
ROOT="$PWD"
EXE="$(realpath "${FORGE_EXE:-build/debug/bin/forge_sandbox.exe}")"
[ -x "$EXE" ] || { echo "gate: no exe at $EXE (run tools/dev/build.bat)"; exit 2; }
JOBS="${FORGE_GATE_JOBS:-4}"
SUITES=("$@")
[ ${#SUITES[@]} -gt 0 ] || SUITES=(all surface spillway mesh ending deaths pack book nav quests combat wood opening ground play1 play3 out1 out3)

# One cache of encoded textures for every run folder (ADR-038).
export FORGE_TEXCACHE="${FORGE_TEXCACHE:-$(cygpath -am "$ROOT/build/_texcache")}"

declare -A EXPECT=([all]=82 [surface]=126 [spillway]=121 [mesh]=16 [ending]=21 [deaths]=42 [pack]=53 [book]=22 [nav]=28 [quests]=34 [combat]=32 [wood]=69 [opening]=26 [ground]=15 [play1]=41 [play3]=41 [out1]=16 [out3]=16)
declare -A LIMIT=([all]=420 [surface]=700 [spillway]=700 [mesh]=120 [ending]=240 [deaths]=200 [pack]=200 [book]=120 [nav]=120 [quests]=120 [combat]=120 [wood]=220 [opening]=280 [ground]=260 [play1]=420 [play3]=420 [out1]=300 [out3]=300) # seconds
declare -A PID START ENDED OUTCOME

# Vulkan may list only the integrated GPU on a hybrid laptop with a stale
# driver registration: point the loader at the NVIDIA manifest, only if needed.
if [ -z "$VK_ADD_DRIVER_FILES$VK_DRIVER_FILES" ] && ! { vulkaninfoSDK --summary 2>/dev/null ||
    "$VULKAN_SDK/Bin/vulkaninfoSDK.exe" --summary 2>/dev/null ||
    "$ROOT/../vulcan/Bin/vulkaninfoSDK.exe" --summary 2>/dev/null; } | grep -aq 'deviceName.*NVIDIA'; then
    ICD=$(ls -t /c/Windows/System32/DriverStore/FileRepository/nv*/nv-vk64.json 2>/dev/null | head -1)
    [ -n "$ICD" ] && export VK_ADD_DRIVER_FILES="$(cygpath -w "$ICD")"
fi

unlink_assets() { # remove the junction itself, never what it points to
    local d="$ROOT/build/_run/$1/assets"
    [ -e "$d" ] && MSYS2_ARG_CONV_EXCL='*' cmd.exe /c rmdir "$(cygpath -w "$d")" >/dev/null 2>&1
}

start() {
    local s=$1 d="$ROOT/build/_run/$1"
    mkdir -p "$d/build"
    rm -rf "$d/build/_saves" "$d/build/_cmd.lua"
    unlink_assets "$s"
    MSYS2_ARG_CONV_EXCL='*' cmd.exe /c mklink /J "$(cygpath -w "$d/assets")" \
        "$(cygpath -w "$ROOT/assets")" >/dev/null || { echo "gate: cannot link assets"; exit 2; }
    printf 'volume=0\nfullscreen=0\n' >"$d/settings.ini" # silent; defaults otherwise
    case $s in # one robot, two pairs of eyes (test_play.lua)
        play1) { echo 'PLAY_VIEW = "first"'; cat tools/dev/test_play.lua; } >"$d/build/_cmd.lua" ;;
        play3) { echo 'PLAY_VIEW = "third"'; cat tools/dev/test_play.lua; } >"$d/build/_cmd.lua" ;;
        out1) { echo 'PLAY_VIEW = "first" PLAY_SET = "out"'; cat tools/dev/test_play.lua; } >"$d/build/_cmd.lua" ;;
        out3) { echo 'PLAY_VIEW = "third" PLAY_SET = "out"'; cat tools/dev/test_play.lua; } >"$d/build/_cmd.lua" ;;
        *) cp "tools/dev/test_$s.lua" "$d/build/_cmd.lua" ;;
    esac
    (cd "$d" && FORGE_DEV=1 FORGE_AUTOPLAY=1 FORGE_RELOAD=0 FORGE_TITLE="Forge gate $s" exec "$EXE" >run.log 2>&1) &
    PID[$s]=$!
    START[$s]=$SECONDS
}

alive() { kill -0 "${PID[$1]}" 2>/dev/null; }

stop() { # close the window (clean shutdown), force after 5 s; only our PID
    local s=$1 i winpid
    alive "$s" || return 0
    # Read now, not at launch: until the exec has happened /proc still names
    # the forked shell's Windows process, not the game's.
    winpid=$(cat "/proc/${PID[$s]}/winpid" 2>/dev/null)
    taskkill //PID "$winpid" >/dev/null 2>&1
    for i in $(seq 25); do
        alive "$s" || return 0
        sleep 0.2
    done
    kill -9 "${PID[$s]}" 2>/dev/null
}

cleanup() {
    for s in "${!PID[@]}"; do stop "$s"; done
    for s in "${SUITES[@]}"; do unlink_assets "$s"; done
}
trap cleanup EXIT
trap 'exit 130' INT TERM

queue=("${SUITES[@]}")
running=()
while [ ${#queue[@]} -gt 0 ] || [ ${#running[@]} -gt 0 ]; do
    while [ ${#queue[@]} -gt 0 ] && [ ${#running[@]} -lt "$JOBS" ]; do
        [ -n "${EXPECT[${queue[0]}]}" ] || { echo "gate: unknown suite ${queue[0]}"; exit 2; }
        start "${queue[0]}"
        running+=("${queue[0]}")
        queue=("${queue[@]:1}")
    done
    sleep 1
    still=()
    for s in "${running[@]}"; do
        log="$ROOT/build/_run/$s/run.log"
        if grep -aq 'T> DONE' "$log" 2>/dev/null; then
            OUTCOME[$s]=done
        elif grep -aq 'script onUpdate (hook disabled' "$log" 2>/dev/null; then
            OUTCOME[$s]="script error" # nothing more will come
        elif ! alive "$s"; then
            OUTCOME[$s]=exited
        elif [ $((SECONDS - START[$s])) -ge "${LIMIT[$s]}" ]; then
            OUTCOME[$s]=timeout
        else
            still+=("$s")
            continue
        fi
        ENDED[$s]=$((SECONDS - START[$s]))
        stop "$s"
        unlink_assets "$s"
    done
    running=("${still[@]}")
done

status=0
for s in "${SUITES[@]}"; do
    log="$ROOT/build/_run/$s/run.log"
    # (surface's documented 126 includes its PASS-COUNT-MARK line)
    pass=$(grep -ac 'T> PASS' "$log")
    fail=$(grep -acE 'T> (FAIL |TEST ERROR)' "$log")
    vuid=$(grep -aciE 'vuid|validation error' "$log")
    errors=$(grep -ac '\[ERROR\]' "$log")
    layer=$(grep -aq 'validation layer: ON' "$log" && echo on || echo OFF)
    gpu=$(sed -n 's/.*selected GPU: \(.*\) (score.*/\1/p' "$log" | head -1)
    ok=ok
    if [ "${OUTCOME[$s]}" != done ] || [ "$pass" -ne "${EXPECT[$s]}" ] || [ "$fail" -ne 0 ] ||
        [ "$vuid" -ne 0 ]; then
        ok=FAILED
        status=1
    fi
    echo "$s: $pass/${EXPECT[$s]} passed, $fail failed, vuid/validation $vuid (layer $layer)," \
        "errors $errors, selected GPU: ${gpu:-unknown}, ${ENDED[$s]}s ${OUTCOME[$s]} -> $ok"
done
exit $status
