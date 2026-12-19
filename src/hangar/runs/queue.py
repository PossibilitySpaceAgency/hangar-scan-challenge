"""FIFO callbacks with local crash recovery for accepted jobs."""

import fcntl
import json
import logging
import os
import threading
from collections.abc import Callable
from pathlib import Path
from queue import Queue
from tempfile import NamedTemporaryFile
from typing import Any, TextIO

from hangar.runs.store import Store

INTERRUPTED = "Server restarted before completion. Submit a new job."
Recovery = Callable[[dict[str, Any]], None]


class RunQueue:
    def __init__(self, root: Path | None = None, recover: Recovery | None = None) -> None:
        self._jobs: Queue[Callable[[], object]] = Queue()
        self.root = root
        self.recover = recover
        if root:
            root.mkdir(parents=True, exist_ok=True)
            for marker in root.glob("*.json"):
                if (handle := self._open(marker)) is None:
                    continue
                with handle:
                    if not marker.exists():
                        continue
                    self._fail(json.load(handle))
                    marker.unlink()
        threading.Thread(target=self._work, daemon=True).start()

    @staticmethod
    def _open(marker: Path) -> TextIO | None:
        try:
            handle = marker.open()
        except FileNotFoundError:
            return None
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            handle.close()
            return None
        return handle

    def _fail(self, ticket: dict[str, Any]) -> None:
        assert self.root
        store = Store(self.root.parent)
        uid = ticket.get("run_id")
        if uid and (record := store.get(uid)) and record["state"] in {"running", "queued"}:
            store.update(uid, state="failed", stage=record["stage"], reason=INTERRUPTED)
        if self.recover:
            self.recover(ticket)

    def submit(
        self,
        callback: Callable[[], object],
        ticket: dict[str, Any] | None = None,
        *,
        publish: Callable[[], object] | None = None,
    ) -> None:
        if self.root is None:
            if publish:
                publish()
            self._jobs.put(callback)
            return
        if not ticket:
            raise ValueError("Durable queues need a job ticket")
        # Publish only after locking. Other live servers sharing this root skip our work.
        with NamedTemporaryFile(mode="w", dir=self.root, delete=False) as temp:
            json.dump(ticket, temp)
        handle = Path(temp.name).open()  # noqa: SIM115 - worker owns the open lease
        fcntl.flock(handle, fcntl.LOCK_EX)
        marker = Path(temp.name + ".json")
        os.replace(temp.name, marker)

        try:
            if publish:
                publish()
        except Exception:
            with handle:
                self._fail(ticket)
                marker.unlink()
            raise

        def execute() -> None:
            with handle:
                try:
                    callback()
                except Exception:
                    self._fail(ticket)
                    marker.unlink()
                    raise
                marker.unlink()

        self._jobs.put(execute)

    def _work(self) -> None:
        while True:
            job = self._jobs.get()
            try:
                job()
            except Exception:
                logging.exception("Run callback failed")
            finally:
                self._jobs.task_done()

    def qsize(self) -> int:
        return self._jobs.qsize()
