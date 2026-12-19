"""Trade studies: the source resolves, the screen and the sensitivity maths hold, the UI copy is fresh."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from hangar.catalog.trade import TradeError, _scores, _sensitivity, _totals, build

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def trades() -> dict:
    return build()


def test_every_trade_resolves_and_scores_its_pick(trades: dict) -> None:
    assert trades["schema"] == "hsc.trades/1"
    assert {"brief", "customer"} <= set(trades["weights"])
    for t in trades["trades"]:
        pick = next(a for a in t["alts"] if a["id"] == t["pick"])
        assert pick["feasible"], f"{t['id']}: the recorded pick fails a must"
        for a in t["alts"]:
            for cid, v in a["values"].items():
                assert v.get("grade") and (v.get("src") or v.get("why")), (t["id"], a["id"], cid)
        for r in t["results"].values():
            assert r["winner"] in r["rank"] and 0 <= r["evidence_share"] <= 1.0001


def test_failed_must_is_not_scored(trades: dict) -> None:
    drone = next(t for t in trades["trades"] if t["id"] == "drone-platform")
    m400 = next(a for a in drone["alts"] if a["id"] == "m400")
    assert not m400["feasible"] and not m400["musts"]["blue"]["pass"]
    assert m400["scores"] is None and "m400" not in drone["results"]["brief"]["totals"]


def test_sensitivity_break_even_is_exact() -> None:
    crits = {"a": {"unit": "x", "better": "higher"}, "b": {"unit": "x", "better": "higher"}}
    values = {"p": {"a": {"v": 10}, "b": {"v": 5}}, "q": {"a": {"v": 5}, "b": {"v": 10}}}
    sc = _scores(values, crits, ["p", "q"])
    w = {"a": 3.0, "b": 1.0}
    assert max(_totals(sc, w).items(), key=lambda x: x[1])[0] == "p"
    sens = {s["criterion"]: s for s in _sensitivity(sc, w, "p")}
    # p and q tie when weight a falls to weight b's value
    assert sens["a"]["holds_from"] == pytest.approx(1.0) and sens["a"]["below_wins"] == "q"
    assert sens["b"]["holds_to"] == pytest.approx(3.0) and sens["b"]["above_wins"] == "q"


def test_unknown_criterion_is_an_error(tmp_path: Path) -> None:
    src = (
        (ROOT / "config" / "trades.toml")
        .read_text()
        .replace(
            'criteria = ["cost", "time", "versatility", "maturity"]', 'criteria = ["cost", "nope"]'
        )
    )
    p = tmp_path / "t.toml"
    p.write_text(src)
    with pytest.raises(TradeError):
        build(p)


def test_ui_copy_is_fresh() -> None:
    r = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "trade.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    json.loads((ROOT / "ui" / "src" / "shell" / "trade" / "trades.json").read_text())
