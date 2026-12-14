#!/bin/bash
# Title: DOOM Deathmatch
# Description: Multiplayer deathmatch with item respawns!
# Author: @lmacken
# Version: 7.0
# Category: Games

# Where this payload lives: the firmware says (1.0.9 and later), and it is
# installed here
PAYLOAD_DIR="/root/payloads/user/games/doom-deathmatch"
[ -n "$_PAYLOAD_HOME" ] && [ -f "$_PAYLOAD_HOME/doomgeneric" ] && PAYLOAD_DIR="$_PAYLOAD_HOME"
GAME_LOG="${TMPDIR:-/tmp}/doom.log"
CONFIG_FILE="$PAYLOAD_DIR/server.conf"

# Defaults
DEFAULT_SERVER_IP="64.227.99.100"
DEFAULT_PLAYER_NAME="Pager"
DEFAULT_CONNECTION_MODE="automatch"
DEFAULT_MAP="E1M1"
DEFAULT_TIMELIMIT="10"

# Load saved config
[ -f "$CONFIG_FILE" ] && source "$CONFIG_FILE"

# Apply defaults
: "${PLAYER_NAME:=$DEFAULT_PLAYER_NAME}"
: "${CONNECTION_MODE:=$DEFAULT_CONNECTION_MODE}"
: "${SERVER_IP:=$DEFAULT_SERVER_IP}"
: "${SERVER_PORT:=2342}"
: "${MAP:=$DEFAULT_MAP}"
: "${TIMELIMIT:=$DEFAULT_TIMELIMIT}"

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

WAD_FILE=$(ls "$PAYLOAD_DIR"/*.wad 2>/dev/null | head -1)
[ -n "$WAD_FILE" ] || fail "No .wad file found"

# Quick setup - go straight to settings, press enter to accept defaults
# Player name (just hit enter to keep current)
new_name=$(TEXT_PICKER "Player Name" "$PLAYER_NAME")
[ -n "$new_name" ] && PLAYER_NAME="$new_name"

# Connection mode
mode_choice=$(NUMBER_PICKER "1=Auto 2=Browse 3=Direct" "1")
case "$mode_choice" in
    2) CONNECTION_MODE="browse" ;;
    3) CONNECTION_MODE="direct" ;;
    *) CONNECTION_MODE="automatch" ;;
esac

# Direct connect needs IP
if [ "$CONNECTION_MODE" = "direct" ]; then
    new_ip=$(IP_PICKER "Server IP" "$SERVER_IP")
    [ -n "$new_ip" ] && SERVER_IP="$new_ip"
fi

# Save config
cat > "$CONFIG_FILE" << EOF
PLAYER_NAME="$PLAYER_NAME"
CONNECTION_MODE="$CONNECTION_MODE"
SERVER_IP="$SERVER_IP"
SERVER_PORT="$SERVER_PORT"
MAP="$MAP"
TIMELIMIT="$TIMELIMIT"
EOF

# Firmware that cannot hand its screen over takes a few seconds to stop its
# program: a spinner for that time (it goes with the program)
command -v UI_TAKEOVER >/dev/null 2>&1 || START_SPINNER "Connecting..." >/dev/null 2>&1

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

# Parse map (E1M4 -> 1 4)
EPISODE=$(echo "$MAP" | sed -n 's/^E\([0-9]\)M[0-9]$/\1/p')
MAP_NUM=$(echo "$MAP" | sed -n 's/^E[0-9]M\([0-9]\)$/\1/p')
[ -z "$EPISODE" ] && EPISODE=1
[ -z "$MAP_NUM" ] && MAP_NUM=1

# Build args:
# -altdeath: Items respawn after 30 sec
# -skill 3: Normal damage
# -nomonsters: No monsters
ARGS="-iwad $WAD_FILE -name $PLAYER_NAME -warp $EPISODE $MAP_NUM"
ARGS="$ARGS -altdeath -skill 3 -nomonsters"
# The settings of the "Pager extras" page that the DOOM payload keeps,
# the music among them: none unless it was turned on there
ARGS="$ARGS -features /root/payloads/user/games/doom/extras.cfg"
[ "$TIMELIMIT" -gt 0 ] 2>/dev/null && ARGS="$ARGS -timer $TIMELIMIT"

case "$CONNECTION_MODE" in
    automatch) ARGS="$ARGS -automatch" ;;
    browse)    ARGS="$ARGS -browse" ;;
    direct)    ARGS="$ARGS -connect $SERVER_IP:$SERVER_PORT" ;;
    *)         ARGS="$ARGS -automatch" ;;
esac

# Run DOOM
"$PAYLOAD_DIR/doomgeneric" $ARGS >"$GAME_LOG" 2>&1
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
    LOG "DOOM exited."
    WAIT_FOR_INPUT >/dev/null 2>&1
fi
