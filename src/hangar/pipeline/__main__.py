"""Run the case, scan or suite pipeline."""

import sys

from hangar.pipeline import cases, scan


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in ("case", "scan", "suite"):
        sys.stderr.write("usage: python -m hangar.pipeline {case,scan,suite} [options]\n")
        raise SystemExit(0 if sys.argv[1:] == ["--help"] else 2)
    mode = sys.argv.pop(1)
    if mode == "case":
        cases.main()
    else:
        if mode == "suite":
            sys.argv.insert(1, "--suite")
        scan.main()


if __name__ == "__main__":
    main()
