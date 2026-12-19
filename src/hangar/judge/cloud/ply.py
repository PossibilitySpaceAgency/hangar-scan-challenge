"""Read the vertex element of a PLY point cloud. Standard library and numpy only.

The Judge reads whatever the pipeline wrote, so it parses the header itself rather than
trusting a loader: ascii, binary little endian and binary big endian vertex elements.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import numpy as np
from numpy.typing import NDArray

_TYPES = {
    "char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1",
    "short": "i2", "int16": "i2", "ushort": "u2", "uint16": "u2",
    "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4",
    "float": "f4", "float32": "f4", "double": "f8", "float64": "f8",
}  # fmt: skip


class PlyError(ValueError):
    pass


@dataclass(frozen=True)
class PlyCloud:
    format: str
    xyz: NDArray[np.float64]
    """World XYZ in metres, shape (n, 3)."""
    fields: tuple[str, ...]
    """Every vertex property name, in file order."""
    extra: dict[str, NDArray]
    """Vertex properties other than x, y, z (for example a per-point sensor tag)."""


Props = list[tuple[str, str]]


def _property(words: list[str], elements: list[tuple[str, int, Props]]) -> None:
    if not elements:
        raise PlyError("property before element")
    name, kind = words[-1], words[1]
    if kind == "list":
        if elements[-1][0] == "vertex":
            raise PlyError("list property in vertex element")
        elements[-1][2].append((name, "list"))
        return
    if kind not in _TYPES:
        raise PlyError(f"unknown property type {kind}")
    elements[-1][2].append((name, _TYPES[kind]))


def _header(f: BinaryIO) -> tuple[str, int, Props]:
    """Parse the header; return the format and the vertex element's count and properties."""
    if f.readline().strip() != b"ply":
        raise PlyError("not a PLY file")
    fmt = ""
    elements: list[tuple[str, int, Props]] = []
    while (line := f.readline()) and (words := line.decode("ascii", "replace").split()) != [
        "end_header"
    ]:
        if not words or words[0] in ("comment", "obj_info"):
            continue
        if words[0] == "format":
            fmt = words[1]
        elif words[0] == "element":
            elements.append((words[1], int(words[2]), []))
        elif words[0] == "property":
            _property(words, elements)
    if not line:
        raise PlyError("header has no end_header")
    if fmt not in ("ascii", "binary_little_endian", "binary_big_endian"):
        raise PlyError(f"unsupported format {fmt!r}")
    if not elements or elements[0][0] != "vertex":
        raise PlyError("first element must be vertex")
    _, count, props = elements[0]
    if not {"x", "y", "z"} <= {n for n, _ in props}:
        raise PlyError("vertex element lacks x, y, z")
    return fmt, count, props


def _vertices(f: BinaryIO, fmt: str, count: int, props: Props) -> dict[str, NDArray]:
    names = [n for n, _ in props]
    if fmt == "ascii":
        rows = [f.readline().split() for _ in range(count)]
        if any(len(r) < len(props) for r in rows):
            raise PlyError("short ascii vertex row")
        table = np.array(rows, dtype=np.float64).reshape(count, len(props))
        return {n: table[:, i] for i, n in enumerate(names)}
    order = "<" if fmt == "binary_little_endian" else ">"
    dtype = np.dtype([(n, order + t) for n, t in props])
    raw = f.read(dtype.itemsize * count)
    if len(raw) != dtype.itemsize * count:
        raise PlyError(f"expected {count} vertices, file is truncated")
    data = np.frombuffer(raw, dtype=dtype)
    return {n: data[n] for n in names}


def read_ply(path: Path) -> PlyCloud:
    """Read the vertex element of a PLY file. Raises PlyError for anything malformed."""
    with path.open("rb") as f:
        fmt, count, props = _header(f)
        columns = _vertices(f, fmt, count, props)
    xyz = np.column_stack([np.asarray(columns[a], np.float64) for a in "xyz"]).reshape(-1, 3)
    extra = {n: np.asarray(v) for n, v in columns.items() if n not in ("x", "y", "z")}
    return PlyCloud(fmt, xyz, tuple(n for n, _ in props), extra)


def iter_ply_xyz(
    path: Path, chunk: int, where: tuple[str, int] | None = None
) -> tuple[str, tuple[str, ...], Iterator[NDArray[np.float64]]]:
    """Header facts and a generator of (k, 3) XYZ chunks. Binary files are memory-mapped,
    so a cloud larger than RAM streams; ascii files are read whole. ``where=(field, bits)``
    keeps only the vertices whose integer property shares a bit with ``bits`` (for example
    ``("mask", 1)``: the ground platform contributed to the fused point)."""
    with path.open("rb") as f:
        fmt, count, props = _header(f)
        offset = f.tell()
    names = tuple(n for n, _ in props)
    if where is not None and where[0] not in names:
        raise PlyError(f"no vertex property {where[0]!r}")
    if fmt == "ascii" or count == 0:
        cloud = read_ply(path)
        xyz = (
            cloud.xyz
            if where is None
            else cloud.xyz[(cloud.extra[where[0]].astype(np.int64) & where[1]) != 0]
        )
        return fmt, names, (xyz[i : i + chunk] for i in range(0, len(xyz), chunk))
    order = "<" if fmt == "binary_little_endian" else ">"
    dtype = np.dtype([(n, order + t) for n, t in props])
    if path.stat().st_size - offset < dtype.itemsize * count:
        raise PlyError(f"expected {count} vertices, file is truncated")
    data = np.memmap(path, dtype=dtype, mode="r", offset=offset, shape=(count,))

    def chunks() -> Iterator[NDArray[np.float64]]:
        for i in range(0, count, chunk):
            part = data[i : i + chunk]
            if where is not None:
                part = part[(part[where[0]] & where[1]) != 0]
            yield np.column_stack([np.asarray(part[a], np.float64) for a in "xyz"])

    return fmt, names, chunks()
