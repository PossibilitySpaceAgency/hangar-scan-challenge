"""Content-addressed operational revisions. Never read Sim's object here."""

import hashlib
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, TypedDict, Unpack

DEFAULT_SPACING_MM = 12.0
HASH = re.compile("[a-f0-9]{64}")
_HASHES = {"map", "installation", "catalog", "stage_config", "method"}


def digest(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def file_hash(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _code() -> str:
    root = Path(__file__).resolve().parents[1]
    return digest(
        {
            str(path.relative_to(root)): file_hash(path)
            for path in root.rglob("*.py")
            if path.relative_to(root).parts[0] not in {"lab", "service", "ui"}
        }
    )


def validate_revision(revision: dict[str, Any]) -> None:
    if (
        set(revision) != {"schema", "inputs", "revision_id"}
        or revision["schema"] != "hsc.revision/1"
    ):
        raise ValueError("unknown revision format")
    data = revision["inputs"]
    if not isinstance(data, dict) or set(data) != _HASHES | {
        "seed",
        "spacing_mm",
        "downsample",
        "code",
        "pipeline",
    }:
        raise ValueError("invalid revision inputs")
    if not all(isinstance(data[k], str) and HASH.fullmatch(data[k]) for k in _HASHES):
        raise ValueError("invalid input hash")
    for key in ("seed", "downsample"):
        if type(data[key]) is not int:
            raise ValueError("integer required")
    spacing = data["spacing_mm"]
    if (
        type(spacing) not in (float, int)
        or not math.isfinite(spacing)
        or spacing <= 0
        or data["downsample"] < 1
    ):
        raise ValueError("invalid spacing or downsample")
    if not all(isinstance(data[k], str) and data[k] for k in ("pipeline", "code")):
        raise ValueError("missing pipeline or code")
    if revision["revision_id"] != digest(data):
        raise ValueError("revision content mismatch")


class Options(TypedDict, total=False):
    seed: int
    spacing_mm: float
    pipeline: str
    code: str | None
    method: dict[str, Any] | None


def freeze(
    *,
    installation: Path,
    map_path: Path,
    stage_config: Path,
    catalog: list[Path],
    downsample: int = 8,
    **options: Unpack[Options],
) -> dict[str, Any]:
    code = options.get("code")
    inputs = dict(
        map=file_hash(map_path),
        installation=file_hash(installation),
        stage_config=file_hash(stage_config),
        catalog=digest(sorted(file_hash(p) for p in catalog)),
        method=digest(options.get("method") or {}),
        seed=options.get("seed", 7),
        spacing_mm=float(options.get("spacing_mm", DEFAULT_SPACING_MM)),
        pipeline=options.get("pipeline", "fixed-tls"),
        code=_code() if code is None else code,
        downsample=downsample,
    )
    rev = dict(schema="hsc.revision/1", revision_id=digest(inputs), inputs=inputs)
    validate_revision(rev)
    return rev


def freeze_config(
    repo: Path,
    installation: Path,
    downsample: int = 8,
    *,
    stage_config: Path | None = None,
    **options: Unpack[Options],
) -> dict[str, Any]:
    config = repo / "config"
    published = repo / ".local/site/assets/Hangar_model.stl"
    if Path(os.environ.get("HSC_HANGAR_MAP", published)).resolve() != published.resolve():
        raise ValueError("HSC_HANGAR_MAP must point to the published hangar map")
    return freeze(
        installation=installation,
        map_path=published,
        stage_config=stage_config or config / "stations/fixed-tls-12.json",
        catalog=[p for p in config.glob("*.toml") if p.name != "cases.toml"],
        downsample=downsample,
        **options,
    )


def verify_revision(revision: dict[str, Any], **kwargs: Any) -> None:
    if revision != freeze(**kwargs):
        raise ValueError("inputs changed since acceptance")


def check_scan(repo: Path, installation: Path) -> None:
    """Ask the pipeline to apply Catalog admission checks before allocating a scan."""
    stations = repo / "config/stations/fixed-tls-12.json"
    result = subprocess.run(
        [sys.executable, "-I", "-m", "hangar.pipeline.admission", str(installation), str(stations)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "invalid scan installation")
