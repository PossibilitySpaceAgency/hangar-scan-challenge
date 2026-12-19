"""Bridge the external job contract to an internal run, without exposing private inputs."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hangar.runs import Store, file_hash, freeze_config
from hangar.runs.revision import check_scan
from hangar.service.contract import REPO, JobStatus, require_map


def configuration(hangar: Path) -> dict[str, Any]:
    require_map(hangar)
    return freeze_config(REPO, REPO / "config/layouts/recommended.installation.json")


@dataclass(frozen=True)
class Execution:
    store: Store
    record: dict[str, Any]

    @classmethod
    def accept(
        cls, root: Path, hangar: Path, obj: Path, *, run_id: str | None = None
    ) -> "Execution":
        store = Store(root)
        revision = configuration(hangar)
        check_scan(REPO, REPO / "config/layouts/recommended.installation.json")
        return cls(store, store.create(revision, {"scenario": file_hash(obj)}, run_id=run_id))

    def verify(self, hangar: Path, obj: Path) -> None:
        if configuration(hangar)["revision_id"] != self.record["revision_id"]:
            raise ValueError("operational configuration changed after acceptance")
        if self.record["inputs"]["scenario"] != file_hash(obj):
            raise ValueError("upload changed after acceptance")

    def update(self, status: JobStatus, stage: str, out: Path) -> None:
        run_id = self.record["run_id"]
        status.run_id = run_id
        status.revision_id = self.record["revision_id"]
        artifacts = {}
        for name, key in (
            ("scan.ply", "cloud"),
            ("report.json", "report"),
            ("score.json", "score"),
        ):
            source = out / name
            if not source.is_file() or (key == "score" and status.stage("judge").state != "done"):
                continue
            target = self.store.path(run_id) / "out" / name
            target.parent.mkdir(exist_ok=True)
            if not target.exists():
                target.hardlink_to(source)
            artifacts[key] = dict(
                path=f"out/{name}",
                available=True,
                inputs=dict(revision=status.revision_id, **self.record["inputs"]),
            )
        self.store.update(
            run_id,
            state="complete" if status.state == "done" else status.state,
            stage=stage,
            reason=status.error,
            artifacts=artifacts,
        )
