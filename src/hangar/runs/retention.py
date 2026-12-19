"""Local execution lease, storage limits and cleanup of scan-owned files."""

from __future__ import annotations

import fcntl
import json
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NotRequired, TypedDict

ROOT = Path(__file__).resolve().parents[3]
_FD = "HANGAR_RUN_LOCK_FD"
_local = threading.local()


@contextmanager
def exclusive() -> Iterator[None]:
    """One checkout-wide scan, including nested calls and adapter-launched pipelines.

    Lock the checkout directory itself. It cannot be evicted with run data and is
    readable in the container's read-only installation. The descriptor is passed
    only to the orchestrator, never to System. Its last close releases the lease.
    """
    if getattr(_local, "fd", None) is not None:
        yield
        return
    inherited = os.environ.get(_FD)
    if inherited is None:
        fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
    else:
        fd = os.dup(int(inherited))
    try:
        if not os.path.samestat(os.fstat(fd), ROOT.stat()):
            raise ValueError("Unexpected scan lock descriptor")
        fcntl.flock(fd, fcntl.LOCK_EX)
        _local.fd = fd
        yield
    finally:
        _local.fd = None
        os.close(fd)


class ChildOptions(TypedDict):
    env: dict[str, str]
    pass_fds: NotRequired[tuple[int, ...]]


def child_options() -> ChildOptions:
    """Keep the parent's lease across exec and limit numerical threads on local runs."""
    fd = getattr(_local, "fd", None)
    env = os.environ.copy()
    env.update(thread_limits())
    if fd is None:
        return {"env": env}
    env[_FD] = str(fd)
    return {"env": env, "pass_fds": (fd,)}


def thread_limits() -> dict[str, str]:
    """Limit local numerical libraries without forwarding private environment variables."""
    if os.environ.get("HANGAR_STORE_URL"):
        return {}
    return dict.fromkeys(
        (
            "OMP_NUM_THREADS",
            "OPENBLAS_NUM_THREADS",
            "VECLIB_MAXIMUM_THREADS",
            "MKL_NUM_THREADS",
            "NUMEXPR_NUM_THREADS",
        ),
        "1",
    )


def discard_raw(public: Path) -> None:
    """After joint fusion, keep observation metadata used by the replay, never raw returns."""
    for obs in (public / "obs", public / "ground/obs"):
        if not obs.is_dir() or obs.resolve() != obs.absolute():
            continue
        for path in obs.rglob("*"):
            if path.is_file() and path.suffix != ".json":
                path.unlink()


def _clouds(base: Path) -> Iterator[Path]:
    """Recognize completed scan outputs, excluding arbitrary user files and in-flight work."""
    for summary in base.rglob("summary.json"):
        folder = summary.parent
        if folder.parent.name == "work" or summary.resolve() != summary:
            continue
        cloud = folder / "public/result/cloud.ply"
        if (folder / "report.json").is_file() and cloud.is_file() and cloud.resolve() == cloud:
            yield cloud
    for status in base.rglob("status.json"):
        cloud = status.parent / "out/scan.ply"
        if not cloud.is_file() or cloud.resolve() != cloud or status.resolve() != status:
            continue
        try:
            meta = json.loads(status.read_text())
        except (OSError, ValueError):
            continue
        if (
            isinstance(meta, dict)
            and meta.get("schema") == "hsc.job/1"
            and meta.get("state") in ("done", "failed")
            and meta.get("id") == status.parent.name
        ):
            yield cloud


def remove_cloud(cloud: Path) -> None:
    """Unlink the service's internal artifact alias only when it names the very same file."""
    if cloud.name == "scan.ply" and cloud.is_file() and cloud.resolve() == cloud:
        job = cloud.parents[1]
        for root in (job, job.parent):
            for link in (root / "r").glob("*/out/scan.ply"):
                if link.resolve() == link and link.is_file() and cloud.samefile(link):
                    link.unlink()
    cloud.unlink(missing_ok=True)


@exclusive()
def rotate(latest: Path | None = None) -> None:
    """Keep one local PLY. An explicit export outside runs/ is controlled by its owner."""
    base = ROOT / "runs"
    if not base.is_dir() or base.resolve() != base:
        return
    if latest is not None:
        latest = latest.absolute()
        if not latest.is_relative_to(base) or latest.resolve() != latest or not latest.is_file():
            return
    clouds = list(_clouds(base))
    if not clouds:
        return
    if latest is None:
        latest = max(clouds, key=lambda path: path.stat().st_mtime_ns)
    for cloud in clouds:
        if cloud != latest:
            remove_cloud(cloud)


if __name__ == "__main__":
    rotate()
