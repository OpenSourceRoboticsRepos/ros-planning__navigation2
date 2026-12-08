#!/usr/bin/env python3
"""Scaled-down "marathon" (cf. Macenski et al., IROS 2020, Sec. VI) in simulation.

Drives the TurtleBot3 (nav2_loopback_sim, tb3_sandbox map) around a lap of
waypoints with nav2_simple_commander (NavigateToPose, i.e. the BT navigator with
the default behavior tree incl. recoveries) until MARATHON_MIN minutes of sim time
have elapsed. Records per goal: success, sim time, recoveries (from the
NavigateToPose feedback), planner time (wall-clock round trip of a separate
ComputePathToPose request to the same planner server; the result's planning_time
is in sim time with 10 ms clock granularity), the controller output rate
(cmd_vel_nav messages per wall second, target controller_frequency 20 Hz) and the
distance travelled (integrated from /odom).
Writes a JSON summary to $OUT_DIR/marathon_summary.json.
"""
import json
import math
import os
import statistics
import sys
import time

from geometry_msgs.msg import PoseStamped, TwistStamped
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult
from nav_msgs.msg import Odometry
import rclpy
from rclpy.parameter import Parameter

# lap in the TB3 sandbox (hexagonal arena with a 3x3 grid of pillars):
# outer ring + passages between the pillars
LAP = [
    (-0.55, -1.65, 0.0),
    (0.55, -0.55, math.pi / 2),
    (1.70, 0.50, math.pi / 2),
    (0.55, 1.65, math.pi),
    (-0.55, 0.55, -math.pi / 2),
    (-1.70, 0.55, math.pi),
    (-2.00, -0.50, -math.pi / 2),
]
START = (-2.00, -0.50, 0.0)
GOAL_TIMEOUT_S = 180.0


def make_pose(nav, x, y, yaw):
    p = PoseStamped()
    p.header.frame_id = 'map'
    p.header.stamp = nav.get_clock().now().to_msg()
    p.pose.position.x = x
    p.pose.position.y = y
    p.pose.orientation.z = math.sin(yaw / 2)
    p.pose.orientation.w = math.cos(yaw / 2)
    return p


class Odo:
    def __init__(self):
        self.last = None
        self.dist = 0.0
        self.n = 0

    def cb(self, msg):
        p = msg.pose.pose.position
        self.n += 1
        if self.last is not None:
            d = math.hypot(p.x - self.last[0], p.y - self.last[1])
            if d < 1.0:  # ignore jumps (initial pose)
                self.dist += d
        self.last = (p.x, p.y)


class CmdRate:
    """Wall-clock rate of the controller output (cmd_vel_nav) while a goal is active."""

    def __init__(self):
        self.n = 0
        self.total = 0
        self.t = None
        self.dt = 0.0

    def cb(self, _msg):
        if self.t is not None:
            self.n += 1
            self.total += 1

    def start(self):
        self.n, self.t = 0, time.perf_counter()

    def stop(self):
        self.dt = time.perf_counter() - self.t
        self.t = None

    def rate(self):
        return self.n / self.dt if self.dt > 0 else 0.0


def main():
    minutes = float(os.environ.get('MARATHON_MIN', '20'))
    out_dir = os.environ.get('OUT_DIR', '/tmp')
    rclpy.init()
    nav = BasicNavigator()
    nav.set_parameters([Parameter('use_sim_time', Parameter.Type.BOOL, True)])
    odo = Odo()
    nav.create_subscription(Odometry, 'odom', odo.cb, 10)
    cmd = CmdRate()
    nav.create_subscription(TwistStamped, 'cmd_vel_nav', cmd.cb, 50)

    # the loopback simulator starts publishing odom/TF once it gets an initial pose
    while odo.n < 5:
        nav.setInitialPose(make_pose(nav, *START))
        for _ in range(10):
            rclpy.spin_once(nav, timeout_sec=0.1)
    nav.waitUntilNav2Active(localizer='robot_localization')  # no AMCL with loopback sim
    for _ in range(20):
        rclpy.spin_once(nav, timeout_sec=0.1)
    odo.dist = 0.0

    t0 = nav.get_clock().now()
    w0 = time.time()
    goals = []
    i = 0
    while (nav.get_clock().now() - t0).nanoseconds * 1e-9 < minutes * 60.0:
        x, y, yaw = LAP[i % len(LAP)]
        lap = i // len(LAP) + 1
        goal = make_pose(nav, x, y, yaw)
        # planner timing: separate ComputePathToPose request from the current pose
        tp = time.perf_counter()
        res = nav._getPathImpl(goal, goal, use_start=False)
        plan_wall_ms = (time.perf_counter() - tp) * 1e3  # action round trip, wall clock
        plan_ms = res.planning_time.sec * 1e3 + res.planning_time.nanosec * 1e-6  # sim clock
        plan_len = 0.0
        ps = res.path.poses
        for a, b in zip(ps, ps[1:]):
            plan_len += math.hypot(b.pose.position.x - a.pose.position.x,
                                   b.pose.position.y - a.pose.position.y)
        d0 = odo.dist
        g0 = nav.get_clock().now()
        cmd.start()
        nav.goToPose(goal)
        rec = 0
        while not nav.isTaskComplete():
            fb = nav.getFeedback()
            if fb:
                rec = max(rec, fb.number_of_recoveries)
            if (nav.get_clock().now() - g0).nanoseconds * 1e-9 > GOAL_TIMEOUT_S:
                nav.cancelTask()
        cmd.stop()
        r = nav.getResult()
        err = nav.getTaskError()
        g = dict(idx=i + 1, lap=lap, goal=[x, y], result=str(r).split('.')[-1],
                 error=list(err) if r != TaskResult.SUCCEEDED else None,
                 sim_s=round((nav.get_clock().now() - g0).nanoseconds * 1e-9, 2),
                 recoveries=rec, plan_ms=round(plan_ms, 2), plan_wall_ms=round(plan_wall_ms, 2),
                 ctrl_hz=round(cmd.rate(), 2),
                 plan_len_m=round(plan_len, 2),
                 dist_m=round(odo.dist - d0, 2))
        goals.append(g)
        print('[marathon] goal %(idx)d (lap %(lap)d) -> %(result)s  t=%(sim_s)ss '
              'dist=%(dist_m)sm recoveries=%(recoveries)d plan=%(plan_wall_ms)sms ctrl=%(ctrl_hz)sHz' % g,
              flush=True)
        i += 1

    sim_total = (nav.get_clock().now() - t0).nanoseconds * 1e-9
    wall_total = time.time() - w0
    ok = [g for g in goals if g['result'] == 'SUCCEEDED']
    pts = [g['plan_wall_ms'] for g in goals]
    hz = [g['ctrl_hz'] for g in goals if g['ctrl_hz'] > 0]
    summary = dict(
        sim_minutes=round(sim_total / 60, 2), wall_minutes=round(wall_total / 60, 2),
        laps_completed=sum(1 for g in ok if g['idx'] % len(LAP) == 0),
        goals_sent=len(goals), goals_reached=len(ok),
        goals_failed=len(goals) - len(ok),
        recoveries_total=sum(g['recoveries'] for g in goals),
        distance_m=round(odo.dist, 1),
        mean_speed_mps=round(odo.dist / sim_total, 3) if sim_total > 0 else 0,
        planner_ms_mean=round(statistics.mean(pts), 2) if pts else None,
        planner_ms_median=round(statistics.median(pts), 2) if pts else None,
        planner_ms_max=round(max(pts), 2) if pts else None,
        controller_hz_mean=round(statistics.mean(hz), 2) if hz else None,
        controller_hz_min=round(min(hz), 2) if hz else None,
        cmd_vel_nav_msgs=cmd.total,
        goals=goals)
    with open(os.path.join(out_dir, 'marathon_summary.json'), 'w') as f:
        json.dump(summary, f, indent=1)
    print('[marathon] SUMMARY ' + json.dumps({k: v for k, v in summary.items()
                                              if k != 'goals'}), flush=True)
    nav.destroy_node()
    rclpy.shutdown()
    return 0


if __name__ == '__main__':
    sys.exit(main())
