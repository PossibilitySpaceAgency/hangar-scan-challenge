"""Build local placement-a camera and joint replays independently of the UI process."""

import json
import time
from typing import Any

from hangar.lab.jobs import Job, Jobs, load_cases
from hangar.lab.scans import playback, sample
from hangar.runs import file_hash, freeze_config, limits, retention

ROOT = retention.ROOT
LAYOUT = "multiview8c03"


class PlaybackJobs(Jobs):
    def _results(self, job: Job) -> tuple[dict[str, Any], str | None]:
        """Capture the viewer's exact sample while the checkout lease still protects the PLY."""
        artifacts, reason = super()._results(job)
        if job.spec.kind == "scan" and not reason and not job.returncode:
            folder = self.store.path(job.id) / "scan"
            if "score" not in artifacts or not (folder / "motion.json").is_file():
                return artifacts, "missing Judge or motion"
            cloud = folder / "public/result/cloud.ply"
            data = sample(cloud)
            limits.capacity(len(data))
            (folder / "points.bin").write_bytes(data)
            retention.discard_raw(folder / "public")
            (folder / "playback.json").write_text(
                json.dumps(
                    dict(
                        case=job.spec.case,
                        placement=job.spec.placement,
                        layout=job.spec.layout,
                        cloud_bytes=cloud.stat().st_size,
                        preview_bytes=len(data),
                    )
                )
            )
        return artifacts, reason


def main() -> None:
    jobs = PlaybackJobs(ROOT, ROOT / "runs")
    installation = ROOT / "runs/design" / LAYOUT / "installation.json"
    revision = freeze_config(ROOT, installation)
    journal = ROOT / "runs/local-playback" / revision["revision_id"]
    journal.mkdir(parents=True, exist_ok=True)
    (journal / "writeup.sha256").write_text(file_hash(ROOT / "config/writeup.toml"))
    complete = playback(jobs.runs, ROOT / "config")
    failed = []
    for case in load_cases(jobs.cases_path):
        if not case.get("mesh") or case["id"] in complete:
            continue
        for kind in ("case", "scan"):
            limits.capacity()
            if freeze_config(ROOT, installation) != revision:
                raise RuntimeError("Backend changed during batch")
            key = f"{case['id']}-{kind}"
            marker = journal / key
            job = jobs.submit(dict(case=case["id"], placement="a", layout=LAYOUT, kind=kind))
            print(time.ctime(), key, job.id, flush=True)
            while job.status in ("queued", "running"):
                time.sleep(1)
            print(time.ctime(), job.status, job.reason, flush=True)
            if job.status == "done":
                marker.write_text(job.id)
            else:
                failed.append(key)
    if failed:
        raise SystemExit(str(failed))


if __name__ == "__main__":
    main()
