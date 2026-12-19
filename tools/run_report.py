#!/usr/bin/env python3
"""Operator run report for one scan run folder: thin CLI over hangar.artifacts.run_report.

uv run --locked python tools/run_report.py runs/r/<id>/scan
"""

from hangar.artifacts.run_report import main

if __name__ == "__main__":
    main()
