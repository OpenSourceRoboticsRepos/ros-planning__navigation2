---
venue: IROS
year: 2020
repo: ros-planning__navigation2
url: https://github.com/ros-planning/navigation2
commit: c3dea92
paper: "The Marathon 2: A Navigation System"
languages: C++, Python
ros: ROS 2 Rolling (Ubuntu 26.04)
upstream_docker: Dockerfile not used (CI-oriented underlay/overlay build of the whole stack; kept untouched, a lean variant on the same ros:rolling base was used)
replication_files: CLAUDE.md, docker/Dockerfile.demo, docker/demo/run_marathon.sh, docker/demo/marathon.py, docker/demo/fastdds.xml
base_image: ros:rolling-ros-base
gpu_required: "no"
data: bundled (nav2_bringup tb3_sandbox map)
demo: headless scaled-down marathon with nav2_bringup and nav2_loopback_sim on the TB3 sandbox. nav2_simple_commander sends NavigateToPose goals around a 7-waypoint lap for 25 sim-minutes and reports distance, goals, recoveries, planner and controller timings
run_command: docker build -f docker/Dockerfile.demo -t osrr/ros-planning__navigation2:demo --build-arg JOBS=3 . && docker run --rm --cpus=3 --name osrr_nav2 -e ROS_DOMAIN_ID=337 -e MARATHON_MIN=25 -v $PWD/out:/out osrr/ros-planning__navigation2:demo
result: partial
result_detail: "25.1 sim-min loopback marathon: 342.8 m, 193/193 goals reached (27 laps), 1 recovery (local costmap clear after 'Failed to make progress'), 0 failures; planner (NavFn) 1.8 ms mean / 5.7 ms max; MPPI controller 20.0 Hz mean (min 19.9), 1 missed-rate warning; load avg ~6-11 on 16 cores"
fixes: "source build of HEAD on ros:rolling with BUILD_TESTING=OFF, --parallel-workers 1, -j3 (44 packages, 22 min), skipping nav2_rviz_plugins and nav2_system_tests (rosdep skip keys for them, rviz, gazebo, slam_toolbox); rolling has no nav2 binaries, so the source build is required; only the TB3 URDF extracted from the nav2_minimal_tb3_sim .deb (its deps pull ~950 Gazebo packages); FastDDS profile with domainIDGain=100 because ROS_DOMAIN_ID 337 > 232 overflows RTPS ports; manifests for rosdep copied outside src/ (else a stray src/navigation2/package.xml shadows the workspace)"
image_size: 3.77 GB
build_minutes: 26
work_minutes: 65
date: "2026-12-07"
---

## Summary

Nav2 at HEAD (`main` = ROS 2 Rolling, version 1.5.0, commit c3dea92) builds from source in a lean
`ros:rolling-ros-base` (Ubuntu 26.04) image: 44 packages in 22 min on 3 jobs. Only
`nav2_rviz_plugins` and `nav2_system_tests` are skipped. The system runs headless with
`nav2_bringup tb3_loopback_simulation_launch.py` (the lightweight loopback simulator, no Gazebo,
no rviz). This brings up the whole stack: map server, BT navigator, planner, controller,
smoother, behavior, waypoint, route, docking and following servers, the velocity smoother and the
collision monitor, all lifecycle-managed and composed in one container.

A scaled-down "marathon" drives the TurtleBot3 around a 7-waypoint lap through the sandbox's pillar
field for 25 simulated minutes. Each goal is a NavigateToPose action, so it runs through the default
`NavigateToPoseWReplanningAndRecovery` behavior tree. Result: 342.8 m, 193/193 goals reached,
1 recovery and 0 failures. The NavFn planner took 1.8 ms on average and the MPPI controller held
20 Hz. Result: PASS.

The real-robot marathon (37.4 miles, 22.8 h) cannot be reproduced. The simulation reproduces its
qualitative claims: long unattended operation, every navigation task completed, and recoveries
triggered by the behavior tree when needed.

## Repository

- Monorepo of ~45 ROS 2 packages, mostly C++ (servers and plugins) with Python (bringup launch
  files, `nav2_simple_commander`). Architecture as in the paper: lifecycle nodes managed by
  `nav2_lifecycle_manager`, a BehaviorTree.CPP navigator (`nav2_bt_navigator`,
  `nav2_behavior_tree`), and plugin servers for planners, controllers and behaviors. The paper's
  "recovery server" is now `nav2_behaviors`. Since 2020 the repo has grown: MPPI, Smac, RPP,
  docking, route server, collision monitor, loopback simulator.
- The upstream `Dockerfile` is a CI image: underlay plus overlay, ccache/colcon-cache, all RMWs,
  full build with tests. I kept it untouched and did not use it. It would build all packages,
  including rviz plugins and system tests, with several RMWs, which is too heavy for 3 cores.
- The paper's own experiment data and robot configurations (TIAGo, RB-1) are not in the repo.
- `CLAUDE.md` was added at the root (the repo does not track one).

## Steps

1. I checked for binary packages. `ros:rolling` (Ubuntu 26.04) has the dependencies
   (BehaviorTree.CPP 4.11, bond, ompl, ...) and `nav2_minimal_tb3_sim`, but no `ros-rolling-nav2-*`
   packages. A source build is therefore required to run HEAD. The Lyrical binaries would be the
   only alternative, so I did not use them.
2. I wrote `docker/Dockerfile.demo`. The rosdep layer uses only the package manifests, with
   `--skip-keys` for slam_toolbox, ros_gz_*, tb3/tb4 sims, ros2_control controllers, rviz, and the
   skipped nav2 packages. The source COPY uses `--exclude` for docker/, nav2_rviz_plugins and
   nav2_system_tests. The build is `colcon build --parallel-workers 1` with `MAKEFLAGS=-j3`,
   Release and `BUILD_TESTING=OFF`, and `build/` and `log/` are removed afterwards. The TB3 URDF
   comes from `apt-get download ros-rolling-nav2-minimal-tb3-sim` plus `dpkg -x`, because
   installing it pulls about 950 Gazebo packages.
3. Two build failures:
   - rosdep failed with `navigation2: Cannot locate rosdep definition for [nav2_rviz_plugins]`.
     Fix: add the skipped packages to `--skip-keys`.
   - colcon failed with `CMake Error: The source directory "/opt/nav2_ws/src/navigation2" does
     not appear to contain CMakeLists.txt`. The manifest copy left the metapackage's package.xml
     at `src/navigation2/package.xml`. Fix: copy the manifests to `/opt/nav2_ws/manifests` and
     delete that folder before the build.
   - After those two fixes the build succeeded: `Summary: 44 packages finished [21min 45s]`,
     26 min for the whole image (host load average 7-12 from other jobs).
4. Two run failures:
   - `setup.bash: COLCON_TRACE: unbound variable`. Fix: removed `set -u` from the run script.
   - All nodes died with `RTPS Error: Calculated port number is too high. Probably the domainId
     is over 232`, because ROS_DOMAIN_ID=337 exceeds the default FastDDS port mapping. Fix:
     `docker/demo/fastdds.xml` sets `domainIDGain=100` (domain 337 maps to ports around 41100),
     loaded through `FASTDDS_DEFAULT_PROFILES_FILE`.
5. A 2-minute test run passed: 16/16 goals. It showed that `ComputePathToPose.planning_time` is
   measured in sim time (/clock from the loopback sim, so planning shows 0 ms). I changed
   `marathon.py` to measure the planner as the wall-clock round trip of a separate
   ComputePathToPose request. It also measures the controller output rate, as `cmd_vel_nav`
   messages per wall second while a goal is active.
6. I ran the full 25 sim-minute marathon (01:25 to 01:51 CET). The container used about 0.5 core.
   Host `uptime` load average was 9.27/11.04/11.29 at the start and 5.96/7.06/8.69 at the end
   (16 cores).
7. nav2_system_tests were not run. Most of them need Gazebo with the TB3/TB4 sims, and the package
   was excluded from the lean build. The package unit tests were not built either
   (`BUILD_TESTING=OFF`).

## Result

```
[demo] Nav2 1.5.0 on ROS rolling, marathon of 25 sim-min
[marathon] goal 1 (lap 1) -> SUCCEEDED  t=6.91s dist=1.86m recoveries=0 plan=2.82ms ctrl=19.98Hz
[marathon] goal 2 (lap 1) -> SUCCEEDED  t=8.38s dist=2.14m recoveries=0 plan=2.75ms ctrl=20.06Hz
...
[marathon] goal 109 (lap 16) -> SUCCEEDED  t=23.67s dist=2.09m recoveries=1 plan=1.78ms ctrl=19.98Hz
...
[marathon] goal 193 (lap 28) -> SUCCEEDED  t=6.25s dist=2.04m recoveries=0 plan=1.53ms ctrl=20.0Hz
[marathon] SUMMARY {"sim_minutes": 25.06, "wall_minutes": 25.06, "laps_completed": 27, "goals_sent": 193, "goals_reached": 193, "goals_failed": 0, "recoveries_total": 1, "distance_m": 342.8, "mean_speed_mps": 0.228, "planner_ms_mean": 1.79, "planner_ms_median": 1.59, "planner_ms_max": 5.67, "controller_hz_mean": 20.02, "controller_hz_min": 19.88, "cmd_vel_nav_msgs": 30093}
[demo] controller: 'Control loop missed its desired rate' warnings: 1
[demo] controller: missed-rate loop rates (Hz): min 9.1 median 9.1
[demo] launch log errors: 9 (log: /out/nav2_launch.log)
[demo] marathon: 342.8 m in 25.1 sim-min (25.1 wall-min), 193/193 goals reached, 27 laps, 1 recoveries, 0 failures; planner mean 1.8 ms (max 5.7 ms), controller 20.0 Hz mean (min 19.9 Hz)
[demo] RESULT: PASS
```

What the launch log shows:
- 8 of the 9 errors are `loopback_simulator: Transform lookup failed: "base_scan"` in the first
  second, before robot_state_publisher is up. They are harmless.
- The 9th error is `controller_server: Failed to make progress` on goal 109. The behavior tree
  then cleared the local costmap (`Clearing all layers in costmap: local_costmap`), which counts
  as the 1 recovery, and the goal succeeded after 23.7 s instead of the usual 6-9 s.
- The single missed-rate warning (9.1 Hz, "Waited 0.11 s for costmap update") happened at the
  same moment.
- Mean time per goal is 7.8 s. The mean speed of 0.23 m/s includes rotations at the waypoints and
  the gaps between goals.

Comparison with the paper (Table III: TIAGo + RB-1 in a university building, 22.8 h, 37.4 miles,
168 recoveries = 4.3 per mile, average speed 0.37 m/s, 0 collisions, 0 emergency stops, every
navigation task completed):

| | Paper (real robots) | This replication (simulation) |
|---|---|---|
| Duration | 22.8 h | 25 sim-min |
| Distance | 60.2 km | 0.34 km |
| Recoveries | 168 (4.3 per mile) | 1 (about 4.7 per mile) |
| Average speed | 0.37 m/s | 0.23 m/s |
| Collisions | 0 | 0 (none possible in the loopback sim) |
| Tasks completed | all | 193 of 193 |

The recovery rate per mile happens to be similar, but in the paper it came from crowds of
students. Here it came from a single costmap/progress-checker event in a static world, so the two
numbers are not really comparable.

## How to reproduce

```bash
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/ros-planning__navigation2.git
cd ros-planning__navigation2
docker build -f docker/Dockerfile.demo -t osrr/ros-planning__navigation2:demo --build-arg JOBS=3 .
mkdir -p out
docker run --rm --cpus=3 --name osrr_nav2 -e ROS_DOMAIN_ID=337 -e MARATHON_MIN=25 \
  -v $PWD/out:/out osrr/ros-planning__navigation2:demo
# -> out/marathon_summary.json (per-goal records), out/nav2_launch.log; last line [demo] RESULT: PASS|FAIL
```

`MARATHON_MIN` sets the length in sim-minutes (default 20). `PASS_RATIO` is the fraction of goals
that must be reached (default 0.9). Any ROS_DOMAIN_ID works, because `docker/demo/fastdds.xml`
lowers the FastDDS domain gain.

## Limitations / notes

- This is Nav2 HEAD (Rolling, 2026), not the 2020 Foxy system from the paper. The defaults have
  changed: MPPI controller instead of DWB, and the BT has more nodes. The architecture the paper
  describes is intact.
- The real-robot marathon cannot be reproduced: no robots, no campus, and no dynamic obstacles
  (people). The loopback simulator integrates cmd_vel perfectly and ray-casts the scan from the
  static map, so localization (AMCL is not used), perception and dynamics are idealized. This is
  why the run is almost recovery-free.
- Not built: nav2_rviz_plugins and nav2_system_tests. Not run: unit and system tests
  (`BUILD_TESTING=OFF`). Gazebo is not installed.
- Planner time is a wall-clock action round trip measured from Python, which slightly
  overestimates the planner's compute time. The controller rate is the achieved output rate of
  cmd_vel_nav; MPPI's internal compute time is not exposed.
- Everything ran CPU-only with `--cpus=3`. The container needed only about 0.5 core, even with the
  host load average between 6 and 11 from other jobs.

## Reviewer note (result changed from success to partial)

The system builds from source at HEAD and the scaled-down mission ran cleanly (193/193 goals, 342.8 m, one
recovery), but the paper's main experiment is a marathon on real robots in a university building (tens of km over
many hours, with people around). Here it is replaced by 25 simulated minutes in nav2_loopback_sim, which has no
sensor noise, no dynamic obstacles and perfect odometry, and by the 2026 code rather than the 2020 Foxy-era
system the paper evaluates. The architecture runs as described, but the paper's reliability numbers are not
checked.

## Comparison with Reproducibility of Robotics Research Papers With ROS 2 (2026)

The paper (Table II, Table III) singles out navigation2 as the only repository that scores 5/5 on all indicators (B, D, E, V, C): well documented, supported across ROS versions, and with prebuilt images. It compiles and executes without errors, and the ROS2Rep Dockerfile just installs the `ros-jazzy-navigation2`, `nav2-bringup` and TurtleBot3 binaries, then runs `tb3_simulation_launch.py` in Gazebo with RViz.

- **Different route:** this replication used ROS 2 Rolling, which has no Nav2 binaries, so HEAD was built from source (44 packages, about 22 min, skipping `nav2_rviz_plugins` and `nav2_system_tests`). The paper's apt-based route was therefore not available on that distribution and the 5/5 version-support score does not extend to Rolling without extra work.
- **Fixes needed here:** the Fast DDS `domainIDGain` workaround for ROS_DOMAIN_ID above 232, rosdep manifests moved outside `src/` (a stray `package.xml` shadows the workspace), and the TB3 URDF taken from the `.deb` to avoid about 950 Gazebo packages.
- **Beyond demo-only execution:** the demo is a headless 25-sim-minute marathon, scaled down from the paper's, with `nav2_loopback_sim`: 193/193 goals, 342.8 m, 1 recovery, NavFn 1.8 ms and MPPI at 20 Hz. The full marathon of the paper was not reproduced, so the result is `partial`.
