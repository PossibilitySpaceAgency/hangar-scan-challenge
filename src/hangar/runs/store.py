"""Atomic run documents. Acceptance order is serialized across local processes."""

import fcntl
import json
import os
import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from hangar.runs.record import ID, TRANSITIONS, check_artifact, validate_record
from hangar.runs.revision import validate_revision

Document = dict[str, Any]


def _write(path: Path, data: Document) -> None:
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(data, handle, allow_nan=False)
    os.replace(handle.name, path)


def _read(path: Path) -> Document:
    if path.is_symlink():
        raise ValueError("linked metadata")
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError("invalid metadata")
    return data


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve() / "r"

    @contextmanager
    def _lock(self) -> Iterator[None]:
        self.root.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.root, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def path(self, run_id: str) -> Path:
        if not ID.fullmatch(run_id) or self.root.is_symlink() or (self.root / run_id).is_symlink():
            raise ValueError("invalid run path")
        return self.root / run_id

    def create(
        self, revision: Document, inputs: dict[str, str], *, run_id: str | None = None
    ) -> Document:
        validate_revision(revision)
        run_id = secrets.token_hex(16) if run_id is None else run_id
        folder = self.path(run_id)
        with self._lock():
            index = self.root / ".sequence"
            sequence = _read(index)["last"] + 1 if index.exists() else 1
            record = dict(
                schema="hsc.run/1",
                run_id=run_id,
                revision_id=revision["revision_id"],
                sequence=sequence,
                created=time.time(),
                inputs=inputs,
                state="queued",
                stage="queued",
                reason=None,
                artifacts={},
            )
            validate_record(record)
            folder.mkdir()
            _write(index, {"last": sequence})
            _write(folder / "revision.json", revision)
            _write(folder / "record.json", record)
            return record

    def get(self, run_id: str) -> Document | None:
        folder = self.path(run_id)
        path = folder / "record.json"
        if not path.exists():
            return None
        record = _read(path)
        validate_record(record)
        revision = _read(folder / "revision.json")
        validate_revision(revision)
        if record["run_id"] != run_id or revision["revision_id"] != record["revision_id"]:
            raise ValueError("mismatched record")
        for entry in record["artifacts"].values():
            if not check_artifact(folder, entry).is_file():
                entry["available"] = False
        return record

    def update(
        self,
        run_id: str,
        *,
        state: str,
        stage: str,
        reason: str | None = None,
        artifacts: dict[str, Document] | None = None,
    ) -> Document:
        with self._lock():
            record = self.get(run_id)
            if record is None:
                raise KeyError(run_id)
            if state not in TRANSITIONS[record["state"]]:
                raise ValueError("invalid state transition")
            folder = self.path(run_id)
            for name, entry in (artifacts or {}).items():
                path = check_artifact(folder, entry)
                if entry["available"] and not path.is_file():
                    raise ValueError("artifact missing")
                record["artifacts"][name] = entry
            record.update(state=state, stage=stage, reason=reason)
            validate_record(record)
            _write(folder / "record.json", record)
            return record

    def list(self) -> list[Document]:
        if self.root.is_symlink():
            raise ValueError("invalid run root")
        records = []
        for directory in self.root.glob("*"):
            if ID.fullmatch(directory.name) and (row := self.get(directory.name)):
                records.append(row)
        return sorted(records, key=lambda row: row["sequence"], reverse=True)

    def last_run(self, revision_id: str) -> Document | None:
        return next(
            (
                row
                for row in self.list()
                if row["state"] == "complete" and row["revision_id"] == revision_id
            ),
            None,
        )
