#!/usr/bin/env python3
"""Score the engineering trade studies in config/trades.toml and write them for the UI.

    python tools/trade.py            # -> ui/src/shell/trade/trades.json
    python tools/trade.py --check    # exit 1 if the committed file is stale

Method and rules: src/hangar/catalog/trade.py and the header of config/trades.toml.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from hangar.catalog.trade import build

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "ui" / "src" / "shell" / "trade" / "trades.json"


def render() -> str:
    return json.dumps(build(), indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Score config/trades.toml and write the UI copy.")
    ap.add_argument(
        "--check", action="store_true", help="fail if the committed trades.json is stale"
    )
    args = ap.parse_args()
    text = render()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run python tools/trade.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    d = json.loads(text)
    for t in d["trades"]:
        r = t["results"]
        print(
            f"{t['id']:16} pick {t['pick']:8} brief -> {r['brief']['winner']:8} customer -> {r['customer']['winner']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
