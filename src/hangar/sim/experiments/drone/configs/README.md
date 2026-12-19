# Drone robot configs

Up: [sim.drone](../README.md)

One TOML per drone as a platform thread recommends it: airframe, scanner, navigation camera, trackers, power, dock, transit height and planner role. `hangar.sim.experiments.drone.load_config(name)` resolves one into `DroneSim` keyword arguments and planner settings, so a multi-robot sketch sim builds one `DroneSim` per robot and overrides `dock_m` per robot. Values and sources: `agents/research/drone-platform/README.md` § Sim parameter audit.
