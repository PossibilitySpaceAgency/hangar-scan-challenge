"""Record validation and dependency-specific artifact freshness."""

import math
import re
from pathlib import Path
from typing import Any

from hangar.runs.revision import HASH

ID = re.compile("[A-Za-z0-9_-]{1,128}")
TRANSITIONS = {
    "queued": {"running", "failed"},
    "running": {"running", "complete", "failed"},
    "complete": set(),
    "failed": set(),
}


def valid_hashes(values: Any) -> bool:
    return isinstance(values, dict) and all(
        isinstance(k, str) and k and isinstance(v, str) and HASH.fullmatch(v)
        for k, v in values.items()
    )


def artifact_state(record: dict[str, Any] | None, name: str, expected: dict[str, str]) -> str:
    if record is None:
        return "missing"
    if record.get("schema") != "hsc.run/1":
        return "unknown"
    artifact = record.get("artifacts", {}).get(name)
    if not artifact or not artifact.get("available"):
        return "missing"
    actual = artifact.get("inputs")
    if (
        not expected
        or not valid_hashes(expected)
        or not valid_hashes(actual)
        or actual.keys() != expected.keys()
    ):
        return "unknown"
    return "current" if actual == expected else "stale"


def check_artifact(base: Path, entry: dict[str, Any]) -> Path:
    if (
        set(entry) != {"path", "available", "inputs"}
        or type(entry["available"]) is not bool
        or not valid_hashes(entry["inputs"])
    ):
        raise ValueError("invalid artifact")
    value = entry["path"]
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or Path(value).is_absolute()
        or any(x in ("", ".", "..", "private", "private.json") for x in value.split("/"))
    ):
        raise ValueError("invalid artifact path")
    path = base
    for part in Path(value).parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("symbolic link in artifact path")
    return path


def validate_record(record: dict[str, Any]) -> None:
    if (
        set(record)
        != {
            "schema",
            "run_id",
            "revision_id",
            "sequence",
            "created",
            "inputs",
            "state",
            "stage",
            "reason",
            "artifacts",
        }
        or record["schema"] != "hsc.run/1"
    ):
        raise ValueError("unknown run format")
    if (
        not ID.fullmatch(record["run_id"])
        or not HASH.fullmatch(record["revision_id"])
        or not valid_hashes(record["inputs"])
    ):
        raise ValueError("invalid run identity")
    if (
        type(record["sequence"]) is not int
        or record["sequence"] < 1
        or not math.isfinite(record["created"])
    ):
        raise ValueError("invalid acceptance sequence or time")
    if (
        record["state"] not in TRANSITIONS
        or not isinstance(record["stage"], str)
        or not record["stage"]
    ):
        raise ValueError("invalid state or stage")
    if record["reason"] is not None and not isinstance(record["reason"], str):
        raise ValueError("invalid reason")
    if record["state"] == "failed" and not record["reason"]:
        raise ValueError("failure reason required")
    if not isinstance(record["artifacts"], dict):
        raise ValueError("invalid artifacts")
