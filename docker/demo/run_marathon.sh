#!/bin/bash
# Headless Nav2 "marathon" demo: tb3_loopback_simulation (no Gazebo, no rviz) +
# waypoint laps via nav2_simple_commander for MARATHON_MIN sim-minutes.
# Env: MARATHON_MIN (default 20), OUT_DIR (default /out if mounted, else /tmp),
#      PASS_RATIO (default 0.9: fraction of goals that must be reached).

source /opt/nav2_ws/install/setup.bash
export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-337}
MARATHON_MIN=${MARATHON_MIN:-20}
PASS_RATIO=${PASS_RATIO:-0.9}
if [ -z "${OUT_DIR:-}" ]; then [ -d /out ] && OUT_DIR=/out || OUT_DIR=/tmp; fi
export OUT_DIR MARATHON_MIN
LOG=$OUT_DIR/nav2_launch.log

echo "[demo] Nav2 $(grep -oPm1 '(?<=<version>)[^<]+' /opt/nav2_ws/src/navigation2/navigation2/package.xml) on ROS $ROS_DISTRO, marathon of ${MARATHON_MIN} sim-min"
ros2 launch nav2_bringup tb3_loopback_simulation_launch.py use_rviz:=False > "$LOG" 2>&1 &
LPID=$!

timeout $(( ${MARATHON_MIN%.*} * 60 * 4 + 600 )) python3 /opt/demo/marathon.py
RC=$?

kill -INT $LPID 2>/dev/null; sleep 5; kill -9 $LPID 2>/dev/null
pkill -9 -f "/opt/nav2_ws/install" 2>/dev/null

MISSED=$(grep -c "Control loop missed its desired rate" "$LOG")
echo "[demo] controller: 'Control loop missed its desired rate' warnings: $MISSED"
if [ "$MISSED" -gt 0 ]; then
  grep -oP "Current loop rate is \K[0-9.]+" "$LOG" | python3 -c "
import sys,statistics as s; v=[float(x) for x in sys.stdin]
print('[demo] controller: missed-rate loop rates (Hz): min %.1f median %.1f' % (min(v), s.median(v)))"
fi
echo "[demo] launch log errors: $(grep -c '\[ERROR\]' "$LOG") (log: $LOG)"
grep '\[ERROR\]' "$LOG" | sed 's/^/[demo]   /' | sort | uniq -c | sort -rn | head -5

python3 - "$OUT_DIR/marathon_summary.json" "$PASS_RATIO" "$RC" <<'EOF'
import json, sys
try:
    s = json.load(open(sys.argv[1]))
except Exception as e:
    print('[demo] RESULT: FAIL (no summary: %s, rc=%s)' % (e, sys.argv[3])); sys.exit(1)
ok = s['goals_sent'] > 0 and s['goals_reached'] >= float(sys.argv[2]) * s['goals_sent'] \
     and s['distance_m'] > 0
print('[demo] marathon: %.1f m in %.1f sim-min (%.1f wall-min), %d/%d goals reached, '
      '%d laps, %d recoveries, %d failures; planner mean %.1f ms (max %.1f ms), controller %.1f Hz mean (min %.1f Hz)' % (
        s['distance_m'], s['sim_minutes'], s['wall_minutes'], s['goals_reached'],
        s['goals_sent'], s['laps_completed'], s['recoveries_total'], s['goals_failed'],
        s['planner_ms_mean'] or 0, s['planner_ms_max'] or 0, s['controller_hz_mean'] or 0, s['controller_hz_min'] or 0))
print('[demo] RESULT: %s' % ('PASS' if ok else 'FAIL'))
sys.exit(0 if ok else 1)
EOF
