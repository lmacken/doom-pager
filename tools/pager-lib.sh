# pager-lib.sh - what the tools that talk to the Pager have in common.
# Not run by itself: source it.  . "$R/tools/pager-lib.sh"

# Never asks for a password, gives up on a Pager that is not there, and
# notices within a quarter of a minute when the USB link drops under it.
PAGER_SSH="ssh -o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=5 -o ServerAliveCountMax=3"
PAGER_SCP="scp -q -o BatchMode=yes -o ConnectTimeout=8"

# What a process list on the Pager shows while DOOM, one of its test builds
# or the sound player is running: the binaries by name, wherever they were
# started from (the WAD payloads start doomgeneric by its full path), and
# any payload of this repository that is still on its opening screen. The
# brackets keep the pattern from finding itself in the list. tools/bench-lab.sh
# carries a copy for the part of it that runs on the Pager.
PAGER_BUSY_PATTERN='[d]oomgeneric|[d]oom-native|[d]oom-320|[d]oom-snd|[s]ndlab|[g]ames/doom[^ ]*/payload'

# pager_reachable HOST
pager_reachable() {
    $PAGER_SSH -n "$1" true 2>/dev/null
}

# pager_busy HOST: is any of the above running there? ("ps w": without the
# w, busybox cuts each line at the width of a terminal it does not have,
# and a long path loses its end.) An answer that is not a count, such as
# none at all, counts as busy.
pager_busy() {
    local n
    n=$($PAGER_SSH -n "$1" "ps w | grep -E -c '$PAGER_BUSY_PATTERN'" 2>/dev/null) || true
    [ "$n" != 0 ]
}

# pager_put HOST FILE REMOTE-PATH [MODE]: copy under another name, then
# rename. A file that is being run or read on the Pager (a binary, a payload
# script on its opening screen) is replaced in one step and never seen half
# written; whoever has the old one open keeps reading the old one.
pager_put() {
    $PAGER_SCP "$2" "$1:$3.new" || return 1
    $PAGER_SSH -n "$1" "chmod ${4:-644} '$3.new' && mv '$3.new' '$3'"
}

# pager_listing HOST DIR: what is in DIR on the Pager, a line each:
# "<sha256>  <name>" for a file, "link <name> <target>" for a link. Nothing
# when the directory is not there.
pager_listing() {
    $PAGER_SSH -n "$1" "[ -d '$2' ] || exit 0; cd '$2' && for f in * .[!.]*; do if [ -L \"\$f\" ]; then echo \"link \$f \$(readlink \"\$f\")\"; elif [ -f \"\$f\" ]; then sha256sum \"\$f\"; fi; done"
}

# pager_sync_file HOST FILE REMOTE-DIR LISTING [MODE]: FILE into REMOTE-DIR,
# unless LISTING (pager_listing) shows it there already. What arrives is
# compared with the file. Says what it did and returns 0 when there was
# nothing to do, 2 when the file was copied and 1 when the Pager does not
# have it now.
pager_sync_file() {
    local host="$1" src="$2" dir="$3" listing="$4" mode="${5:-644}"
    local name sum
    name=$(basename "$src")
    sum=$(sha256sum "$src" | cut -d' ' -f1)
    if echo "$listing" | grep -qxF "$sum  $name"; then
        echo "    $name: unchanged"
        return 0
    fi
    if ! pager_put "$host" "$src" "$dir/$name" "$mode"; then
        echo "    $name: the copy failed" >&2
        return 1
    fi
    if [ "$($PAGER_SSH -n "$host" "sha256sum '$dir/$name'" 2>/dev/null | cut -d' ' -f1)" != "$sum" ]; then
        echo "    $name: the copy on the Pager is not the same as the file here" >&2
        return 1
    fi
    echo "    $name: copied ($(stat -c%s "$src") bytes)"
    return 2
}

# pager_payload_takeover: prints the lines of a game payload (bash, run on
# the Pager) that hand the screen, the buttons and the buzzer to the game,
# and that give them back however the payload ends after that, with the
# vibration motor off and the D-pad lights as they were found. For the
# generators (make-lab-payloads.sh, make-sound-lab.sh) to put ahead of the
# line that starts the game; the payloads of the release hold the same
# lines between two marks, and the suite fails when they differ (the
# payload-block case).
pager_payload_takeover() {
    cat <<'TAKEOVER'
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
# (TAKEOVER=service, set ahead of these lines: the Pager's program is
# stopped also where it could lend its screen. Lent, it keeps its idle
# timers running and sees no buttons, the game having them: it dims the
# screen after dim_timeout and switches it off after lcd_timeout.)
if [ "${TAKEOVER:-ui}" != service ] && command -v UI_TAKEOVER >/dev/null 2>&1 && UI_TAKEOVER >/dev/null 2>&1; then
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
TAKEOVER
}
