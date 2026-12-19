# Four-blade marine propeller

[OpenFOAM Foundation tutorial geometry](https://github.com/OpenFOAM/OpenFOAM-dev/blob/2a85f4ea2a7cbc483af15f3b241efe8ee24c3350/tutorials/resources/geometry/propeller.obj.gz), downloaded 2026-12-18. The model and its adaptation here are supplied under the project's [GNU GPL v3](COPYING). Rebuild with `.venv/bin/python .local/objects/marine-propeller/build.py --fetch`. The pinned upstream OBJ and this script are the sources.

On 2026-12-18 we removed the separate CFD shaft sections at y ≥ 0.049, closed the hub, scaled by 15 for a roughly 3 m diameter, rotated the shaft axis upright and added a drilled mounting flange under the hub. The assumed size and fixture represent a shipyard workpiece. The flange participates in the scan and score.
