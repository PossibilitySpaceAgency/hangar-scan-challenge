"""Run the pipeline on one object, or serve the upload page and job API.

    python -m hangar.service run OBJECT.stl --out DIR      one job, in the foreground
    python -m hangar.service serve --port 8080              upload page and job API

The hangar map comes from --hangar, else $HANGAR_MAP, else .local/site/assets/Hangar_model.stl.
The pipeline comes from $HANGAR_PIPELINE (default: ground-drone).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from hangar.runs import limits
from hangar.service.contract import JobStatus, pipeline_from_env
from hangar.service.runner import Job, run_job

DEFAULT_MAP = Path(".local/site/assets/Hangar_model.stl")


def _map(arg: Path | None) -> Path:
    path = arg or Path(os.environ.get("HANGAR_MAP", DEFAULT_MAP))
    if not path.is_file():
        sys.exit(f"hangar map not found at {path}; pass --hangar or set HANGAR_MAP")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m hangar.service",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subs = parser.add_subparsers(dest="command", required=True)
    run = subs.add_parser("run", help="Run one object STL to a PLY and report")
    run.add_argument("object", type=Path)
    run.add_argument("--out", type=Path, required=True, help="New job folder")
    run.add_argument("--hangar", type=Path)
    run.add_argument("--no-judge", action="store_true", help="Skip scoring against the STL")
    srv = subs.add_parser("serve", help="Serve the upload page and job API")
    srv.add_argument("--hangar", type=Path)
    srv.add_argument("--root", type=Path, default=Path("runs/service"))
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8080)
    args = parser.parse_args(argv)
    pipeline = pipeline_from_env()

    if args.command == "run":
        hangar = _map(args.hangar)
        (args.out / "input").mkdir(parents=True, exist_ok=False)
        upload = args.out / "input/object.stl"
        try:
            with limits.admission(args.object.stat().st_size):
                shutil.copyfile(args.object, upload)
        except OSError:
            upload.unlink(missing_ok=True)
            raise
        status = JobStatus(id=args.out.name, pipeline=pipeline.name)
        status = run_job(Job(args.out, hangar, pipeline, judge=not args.no_judge), status)
        sys.stdout.write(
            json.dumps(
                dict(
                    state=status.state,
                    error=status.error,
                    summary=status.summary,
                    outputs=[str(args.out / "out" / n) for n in status.outputs],
                ),
                indent=2,
            )
            + "\n"
        )
        return 0 if status.state == "done" else 1

    from hangar.service.server import serve

    server = serve(args.root, _map(args.hangar), pipeline, args.host, args.port)
    url = f"http://{args.host}:{server.server_port}"
    sys.stdout.write(f"hangar service on {url} (pipeline {pipeline.name})\n")
    sys.stdout.flush()
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
