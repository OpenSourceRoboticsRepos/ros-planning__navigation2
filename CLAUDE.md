# CLAUDE.md

## What this is

Nav2 (`navigation2`), the ROS 2 navigation stack described in "The Marathon 2: A
Navigation System" (Macenski, Martin, White, Ginés Clavero, IROS 2020). This checkout
is the `main` branch (ROS 2 Rolling, Ubuntu 26.04), far ahead of the 2020 Foxy-era
system in the paper, but with the same architecture: lifecycle-managed servers,
a behavior-tree navigator, and plugin-based planners, controllers, behaviors
(recoveries) and costmap layers.

## Layout (main packages)

- `nav2_bt_navigator` + `nav2_behavior_tree`: BehaviorTree.CPP navigator (NavigateToPose,
  NavigateThroughPoses) and BT node plugins; default trees in `nav2_bt_navigator/behavior_trees`.
- `nav2_planner` (server) + `nav2_navfn_planner`, `nav2_smac_planner`, `nav2_theta_star_planner`.
- `nav2_controller` (server) + `nav2_mppi_controller` (default), `nav2_regulated_pure_pursuit_controller`,
  `nav2_dwb_controller`, `nav2_graceful_controller`, `nav2_rotation_shim_controller`.
- `nav2_behaviors` (spin, backup, wait, ...: the paper's "recoveries"), `nav2_smoother`,
  `nav2_velocity_smoother`, `nav2_collision_monitor`, `nav2_waypoint_follower`, `nav2_route`,
  `nav2_docking`, `nav2_following`.
- `nav2_costmap_2d`, `nav2_voxel_grid`, `nav2_amcl`, `nav2_map_server`, `nav2_lifecycle_manager`.
- `nav2_bringup`: launch files, `params/nav2_params.yaml`, maps (`tb3_sandbox`, `depot`, `warehouse`).
- `nav2_loopback_sim`: lightweight simulator (integrates cmd_vel, publishes odom/TF and a
  scan ray-cast from the map) used instead of Gazebo.
- `nav2_simple_commander`: Python API (`BasicNavigator`) and examples.
- `nav2_system_tests`: integration tests (need Gazebo for most).
- `tools/`: upstream CI Dockerfiles, benchmarking scripts.

## Build

Upstream: `./Dockerfile` (FROM ros:rolling, underlay + overlay with colcon mixins,
CI-oriented; kept untouched). Native: `rosdep install --from-paths . --ignore-src`,
then `colcon build`.

## Docker (OSRR replication)

`docker/Dockerfile.demo`: lean source build of this checkout on `ros:rolling-ros-base`
(Release, `BUILD_TESTING=OFF`, `--parallel-workers 1`, `MAKEFLAGS=-j3`), skipping
`nav2_rviz_plugins` and `nav2_system_tests`; no Gazebo (only the TB3 URDF is extracted from
the `nav2_minimal_tb3_sim` .deb).

```bash
docker build -f docker/Dockerfile.demo -t osrr/ros-planning__navigation2:demo --build-arg JOBS=3 .
docker run --rm --cpus=3 --name osrr_nav2 -e ROS_DOMAIN_ID=337 -e MARATHON_MIN=20 \
  -v $PWD/out:/out osrr/ros-planning__navigation2:demo
```

`docker/demo/run_marathon.sh` launches `nav2_bringup tb3_loopback_simulation_launch.py
use_rviz:=False` and `docker/demo/marathon.py`, which sends NavigateToPose goals around a
7-waypoint lap of the TB3 sandbox for `MARATHON_MIN` sim-minutes and reports distance,
goals reached/failed, recoveries and planner times (`marathon_summary.json`), plus the
controller's missed-rate warnings; final line `[demo] RESULT: PASS|FAIL`.
