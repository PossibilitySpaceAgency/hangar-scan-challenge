#!/bin/sh
set -eu
ruff format --check src tests tools config
ruff check src tests tools config
pyright
lint-imports
python tools/arch_graph.py --check
python tools/system_map.py --check
python tools/repo_lint.py
python tools/reviews.py
python -m pytest -q
if [ -f config/validate.py ]; then
    python config/validate.py config/sensors.toml config/platforms.toml config/components.toml
fi
