"""Budget the whole checkout plus active pipeline scratch, in decimal bytes."""

from __future__ import annotations

import fcntl
import os
import shutil
import signal
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import FrameType

from hangar.runs import retention

GB = 1_000_000_000
HOSTED = bool(os.environ.get("HANGAR_STORE_URL"))
LIMIT = (20 if HOSTED else 30) * GB
RESERVE = 4 * GB
WORK = 10 * GB if HOSTED else LIMIT
INTERVAL = 2.0


class StorageLimitError(OSError):
    """Refuse a write or stop an active scan before consuming the safety margin."""


def usage(path: Path) -> int:
    """Count allocated blocks, including ignored files, without following links or doubling hardlinks."""
    error = ""
    for _ in range(2):
        result = subprocess.run(
            ["du", "-sk", str(path)], capture_output=True, text=True, check=False
        )
        error = result.stderr[:300]
        if not result.returncode:
            return int(result.stdout.split()[0]) * 1024
    raise StorageLimitError(f"Cannot measure project size: {error}")


def capacity(extra: int = 0) -> int:
    root = retention.ROOT
    available = min(LIMIT - usage(root), shutil.disk_usage(root).free) - RESERVE - extra
    if available <= 0:
        raise StorageLimitError(
            f"{LIMIT / GB:g} GB project budget or {RESERVE / GB:g} GB free-space reserve reached. Clear old runs."
        )
    return min(available, WORK)


@contextmanager
def admission(size: int) -> Iterator[None]:
    """Serialize upload checks and copies separately from the long-running scan lock."""
    fd = os.open(retention.ROOT / "src", os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        capacity(size)
        yield
    finally:
        os.close(fd)


def _interrupt(_number: int, _frame: FrameType | None) -> None:
    raise StorageLimitError("Scan exceeded its storage budget. Raw observations discarded.")


@contextmanager
def monitor(scratch: Path) -> Iterator[None]:
    """Watch temporary writes during Sim and child processes, then check again before publish.

    The CLI orchestrator owns its main thread. A signal interrupts subprocess.run, which
    kills and waits for its child before the temporary directory is released. Library
    callers with a custom handler or a non-main thread get synchronous boundary checks.
    """
    budget = capacity()
    stop = threading.Event()
    interrupt = (
        threading.current_thread() is threading.main_thread()
        and signal.getsignal(signal.SIGUSR1) == signal.SIG_DFL
    )
    failures: list[OSError] = []

    def check(limit: int) -> None:
        if usage(scratch) > limit or shutil.disk_usage(scratch).free < RESERVE:
            raise StorageLimitError(f"Scan exceeds {limit / GB:.2f} GB allocated scratch budget")

    def watch() -> None:
        try:
            ticks = 0
            while not stop.wait(INTERVAL):
                ticks += 1
                check(min(capacity(), budget) if ticks % 10 == 0 else budget)
        except OSError as exc:
            failures.append(exc)
            if interrupt and not stop.is_set():
                os.kill(os.getpid(), signal.SIGUSR1)

    if interrupt:
        signal.signal(signal.SIGUSR1, _interrupt)
    worker = threading.Thread(target=watch, daemon=True)
    worker.start()
    try:
        yield
    except StorageLimitError as exc:
        # Preserve the monitor's cause, including a failed size measurement.
        if failures:
            raise failures[0] from exc
        raise
    finally:
        stop.set()
        worker.join()
        if interrupt:
            signal.signal(signal.SIGUSR1, signal.SIG_DFL)
    if failures:
        raise failures[0]
    check(min(capacity(), budget))
