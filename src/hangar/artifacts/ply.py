"""World-metre binary PLY for mobile scans and fixed-station replay.

The sensor byte follows three little-endian float32 coordinates. Writers can
replace the zero-count header in place without moving any point records.
"""

import numpy as np

VERTEX = np.dtype([("xyz", "<f4", 3), ("sensor", "u1")])


def header(n: int) -> bytes:
    if not 0 <= n < 10**16:
        raise ValueError("vertex count must fit the 16-digit header field")
    return (
        "ply\nformat binary_little_endian 1.0\ncomment world metres\n"
        f"element vertex {n:016d}\nproperty float x\nproperty float y\nproperty float z\n"
        "property uchar sensor\nend_header\n"
    ).encode("ascii")
