#!/bin/bash
# Title: DOOM
# Description: The classic 1993 FPS, optimized for Pager
# Author: @lmacken
# Version: 7.0
# Category: Games

# Where this payload lives: the firmware says (1.0.9 and later), and it is
# installed here
PAYLOAD_DIR="/root/payloads/user/games/doom"
[ -n "$_PAYLOAD_HOME" ] && [ -f "$_PAYLOAD_HOME/doomgeneric" ] && PAYLOAD_DIR="$_PAYLOAD_HOME"
GAME_LOG="${TMPDIR:-/tmp}/doom.log"

# Something is missing: a dialog where the firmware has one (1.0.8 and
# later), and a line in the payload's log in any case
fail() {
    LOG red "ERROR: $1"
    command -v ERROR_DIALOG >/dev/null 2>&1 && ERROR_DIALOG "DOOM: $1" >/dev/null 2>&1
    exit 1
}

cd "$PAYLOAD_DIR" || fail "$PAYLOAD_DIR not found"
[ -f "./doomgeneric" ] || fail "doomgeneric not found"
chmod +x ./doomgeneric

# Find any WAD file
WAD_FILE=$(ls "$PAYLOAD_DIR"/*.wad 2>/dev/null | head -1)
[ -n "$WAD_FILE" ] || fail "No .wad file found"

# Display controls (single LOG for faster rendering)
LOG "DOOM

D-pad=Move  Red=Fire  Power=Weapon
Green+Up=Use  Green+L/R=Strafe
Green+Pwr=Save  Red+Pwr=Load
Red+Green=Menu

Press any button to start..."
WAIT_FOR_INPUT >/dev/null 2>&1

# Firmware that cannot hand its screen over takes a few seconds to stop its
# program: a spinner for that time (it goes with the program)
command -v UI_TAKEOVER >/dev/null 2>&1 || START_SPINNER "Loading DOOM..." >/dev/null 2>&1

# >>> the screen, the buttons and the buzzer go to the game (tools/pager-lib.sh) >>>
# Firmware 1.1.2 and later hand the screen and the buttons to a payload
# (UI_TAKEOVER) and take them back (UI_RELEASE) with the Pager's own
# program still running: nothing has to start again after the game, the
# log and the dialogs work the moment it ends, and the web interface stays
# up throughout. On older firmware, or if the Pager says no, its program
# is stopped for the game and started again after it. Bluetooth and
# PineAP's scanning stop for the game either way: it shares one small
# processor with them.
#
# (INITD: where the services' scripts are. The tests put stand-ins there.)
: "${INITD:=/etc/init.d}"

# the D-pad lights as they are now, to put back afterwards
LEDS=$(for f in /sys/class/leds/*-led-*/brightness; do [ -f "$f" ] && echo "$f=$(cat "$f")"; done)
TOOK=

# However this script ends from here on, the Pager gets its screen and its
# services back, the motor is off and the lights are as they were. (bash
# acts on a signal only once the game has ended: to stop a game that
# hangs, kill the game.)
restore() {
    trap - EXIT
    { echo 0 > /sys/class/gpio/vibrator/value; } 2>/dev/null
    for kv in $LEDS; do { echo "${kv##*=}" > "${kv%=*}"; } 2>/dev/null; done
    if [ "$TOOK" = ui ]; then
        PINEAPPLE_PINEAPD_RESPAWN on >/dev/null 2>&1
        # (should the Pager's program not answer, starting it again gives
        # the screen back as well)
        UI_RELEASE >/dev/null 2>&1 || "$INITD/pineapplepager" restart 2>/dev/null
    elif [ "$TOOK" = service ]; then
        "$INITD/php8-fpm" start 2>/dev/null &
        "$INITD/nginx" start 2>/dev/null &
        "$INITD/pineapplepager" start 2>/dev/null &
        "$INITD/pineapd" start 2>/dev/null &
    fi
    "$INITD/bluetoothd" start 2>/dev/null &
    TOOK=
}
trap restore EXIT
trap 'exit 1' HUP INT TERM

"$INITD/bluetoothd" stop 2>/dev/null
if command -v UI_TAKEOVER >/dev/null 2>&1 && UI_TAKEOVER >/dev/null 2>&1; then
    TOOK=ui
    PINEAPPLE_PINEAPD_STOP >/dev/null 2>&1
else
    TOOK=service
    # (the web interface of firmware 1.x; 2.0 and later have neither)
    "$INITD/php8-fpm" stop 2>/dev/null
    "$INITD/nginx" stop 2>/dev/null
    "$INITD/pineapplepager" stop 2>/dev/null
    "$INITD/pineapd" stop 2>/dev/null
fi
sleep 0.5
# <<< from here on the Pager gets them back however this ends <<<
# Run DOOM. Sound effects and music play through the buzzer. What is
# changed on the game's "Pager extras" page (Options) is kept in
# extras.cfg, for this payload and the WAD payloads alike.
./doomgeneric -iwad "$WAD_FILE" -features "$PAYLOAD_DIR/extras.cfg" >"$GAME_LOG" 2>&1
RC=$?

HOW=$TOOK
restore
if [ "$HOW" = ui ]; then
    # The Pager's program never left: it can say how the game ended.
    if [ $RC = 0 ]; then
        LOG "DOOM exited."
    else
        LOG red "DOOM stopped (exit $RC): $(tail -n 1 "$GAME_LOG")"
        ERROR_DIALOG "DOOM stopped: $(tail -n 1 "$GAME_LOG")" >/dev/null 2>&1
    fi
else
    LOG "DOOM exited. Press any button..."
    WAIT_FOR_INPUT >/dev/null 2>&1
fi
