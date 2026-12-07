#!/bin/bash
#
# bench-lab.sh - measure each DOOM Lab variant on the Pager.
#
# TAKES OVER THE PAGER'S SCREEN for about five minutes: the Pager UI is
# stopped while a recorded demo plays in each variant, then started again.
# Only run it when you are at the device. It refuses to start while DOOM is
# running.
#
# The benchmark runs detached on the Pager, so a dropped USB/SSH link does
# not interrupt it or leave the UI stopped; this script only follows its
# output. If the link drops, fetch the results afterwards with
#     tools/bench-lab.sh --results
#
# For each variant: frames per second that reached the panel, the panel
# push time, the game's own work per frame, and how evenly game tics were
# spread over frames. Then an uncapped run for raw render speed.
# Raw per-second logs stay on the Pager as /tmp/bench-lab-fps<N>.log, N
# counting the runs in the order they are listed (not the lab's number).
#
# Usage: tools/bench-lab.sh [--results] [user@host]   (default root@172.16.52.1)
#        install first: tools/install-lab-payloads.sh
#
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
. "$R/tools/pager-lib.sh"
RESULTS=0
[ "$1" = "--results" ] && { RESULTS=1; shift; }
HOST="${1:-root@172.16.52.1}"
SSH="ssh -o BatchMode=yes -o ConnectTimeout=8"

pager_reachable "$HOST" || { echo "Cannot reach $HOST." >&2; exit 1; }

if [ $RESULTS = 1 ]; then
    $SSH "$HOST" '[ -f /tmp/bench-lab.done ] || echo "(still running)"; cat /tmp/bench-lab.out 2>/dev/null || echo "no results on the Pager (they are lost on reboot)"'
    exit
fi

# before the warning and the wait, not after (the script on the Pager
# checks again as it starts)
if pager_busy "$HOST"; then
    echo "DOOM is running on the Pager - quit it first." >&2; exit 1
fi
if [ "$($SSH "$HOST" 'ps w | grep -c "[b]ench-lab-remote"')" != 0 ]; then
    echo "A benchmark is still running on the Pager (tools/bench-lab.sh --results shows it)." >&2; exit 1
fi

echo "This blanks the Pager's screen for about five minutes. Starting in 5 seconds (Ctrl-C to cancel)..."
sleep 5

$SSH "$HOST" 'cat > /tmp/bench-lab-remote.sh' <<'EOF' || { echo "Cannot reach $HOST." >&2; exit 1; }
#!/bin/sh
G=/root/payloads/user/games; B=$G/doom-lab-1
finish() { touch /tmp/bench-lab.done; }
# the same list as PAGER_BUSY_PATTERN in tools/pager-lib.sh
if [ "$(ps w | grep -E -c "[d]oomgeneric|[d]oom-native|[d]oom-320|[d]oom-snd|[s]ndlab|[g]ames/doom[^ ]*/payload")" != 0 ]; then
    echo "DOOM is running; not starting."; finish; exit 1
fi
W=$(ls $B/*.wad $G/doom/*.wad 2>/dev/null | head -1)
[ -n "$W" ] || { echo "no WAD found"; finish; exit 1; }

restore() {
    /etc/init.d/pineapplepager start
    /etc/init.d/pineapd start 2>/dev/null
    echo "Pager UI restarted."
    finish
}
trap restore EXIT
trap 'exit 1' HUP INT TERM PIPE
/etc/init.d/pineapplepager stop 2>/dev/null
/etc/init.d/pineapd stop 2>/dev/null
sleep 2
cd $B

n=0
run() {
    label=$1; bin=$2; shift 2; n=$((n+1))
    rm -f /tmp/doom-fps.log
    timeout 16 ./$bin -iwad $W -playdemo demo3 -fpslog -nosound "$@" >/tmp/bench-lab-run$n.txt 2>&1
    rc=$?
    cp /tmp/doom-fps.log /tmp/bench-lab-fps$n.log 2>/dev/null
    [ -s /tmp/doom-fps.log ] || { printf '%-22s exit %3d  no frame log; last output: %s\n' "$label" $rc "$(tail -1 /tmp/bench-lab-run$n.txt)"; return; }
    awk -v l="$label" -v rc=$rc '
        NR > 4 {
            split($0, a, "|")
            p = a[2]; gsub(/[^0-9.]/, "", p); panel += p; if (p + 0 < mn || !mn) mn = p + 0
            x = a[4]; gsub(/[^0-9.]/, "", x); push += x
            w = a[5]; gsub(/[^0-9.]/, "", w); work += w
            m = $0; sub(/.*tics\/frame /, "", m); split(m, t, /[ :]/)
            t0 += t[2]; t1 += t[4]; t2 += t[6]; t3 += t[8]
            n++
        }
        END {
            tot = t0 + t1 + t2 + t3
            if (!n || !tot) { printf "%-22s exit %3d  no data\n", l, rc; exit }
            printf "%-22s exit %3d  panel %5.1f fps (min %4.1f)  push %5.1f ms  work %4.1f ms  1-tic %4.1f%%  2-tic %4.1f%%  (%d s)\n",
                   l, rc, panel / n, mn, push / n, work / n, 100 * t1 / tot, 100 * t2 / tot, n
        }' /tmp/doom-fps.log
}
# the variants as tools/make-lab-payloads.sh has them: with the status bar
# and DOOM's own sky, which were the defaults when they were compared
OLD="-sbar stretch -sky vanilla"
run "1 Old"              doom-320    -nosectorinterp $OLD
run "2 Old smooth"       doom-320    -nosectorinterp -smoothscale $OLD
run "3 Native 90"        doom-native -fov 90 -nosectorinterp $OLD
run "4 Native wide"      doom-native -nosectorinterp $OLD
run "5 Doors"            doom-native $OLD
run "8 Dither"           doom-native -dither $OLD
run "5 at 328 rows"      doom-native -rows 328 $OLD
[ -x ./doom-native-pgo ] && run "5 Doors, PGO build" doom-native-pgo $OLD
run "Default (HUD, sky)" doom-native
grep -h "Gameplay\|field of view\|Present" /tmp/bench-lab-run5.txt | head -4
echo "(exit 124 = stopped by the 16 s timer, as intended.)"

# raw render speed, not waiting for the panel; each run is cut off after 75 s
unc() {
    label=$1; bin=$2; shift 2
    r=$(timeout 75 ./$bin -iwad $W -timedemo demo3 -uncap -nosound "$@" 2>&1 | grep -o "timed.*fps)")
    echo "uncapped $label: ${r:-no result (timed out or failed)}"
}
unc "doom-320"            doom-320
unc "doom-native"         doom-native
unc "doom-native -fov 90" doom-native -fov 90
[ -x ./doom-native-pgo ] && unc "doom-native-pgo" doom-native-pgo
true
EOF

$SSH "$HOST" 'rm -f /tmp/bench-lab.done; : > /tmp/bench-lab.out
              setsid sh /tmp/bench-lab-remote.sh >>/tmp/bench-lab.out 2>&1 </dev/null &' \
    || { echo "Could not start the benchmark." >&2; exit 1; }

# follow the output until the Pager says it is finished
$SSH -o ServerAliveInterval=5 -o ServerAliveCountMax=3 "$HOST" '
    tail -f /tmp/bench-lab.out & T=$!
    while [ ! -f /tmp/bench-lab.done ]; do sleep 1; done
    sleep 1; kill $T 2>/dev/null'
rc=$?
if [ $rc != 0 ]; then
    echo
    echo "Lost the connection to the Pager (ssh exit $rc). The benchmark keeps running there and"
    echo "restarts the Pager UI itself when done. Fetch the results with: tools/bench-lab.sh --results"
    exit 1
fi
