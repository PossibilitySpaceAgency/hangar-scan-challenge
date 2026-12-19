"""Final-cloud Judge: coverage at 3 and 100 mm, RMS and per-component coverage against truth."""

from hangar.judge.cloud.ply import PlyCloud, PlyError, iter_ply_xyz, read_ply
from hangar.judge.cloud.score import SCHEMA, score_cloud, score_files

__all__ = [
    "SCHEMA",
    "PlyCloud",
    "PlyError",
    "iter_ply_xyz",
    "read_ply",
    "score_cloud",
    "score_files",
]
