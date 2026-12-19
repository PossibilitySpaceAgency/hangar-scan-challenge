"""Layout file listing for the Placement picker (lab U5 stopgap)."""

from pathlib import Path

from hangar.lab import layouts


def test_lists_config_and_research_layouts(tmp_path: Path) -> None:
    names = layouts.files()
    assert "multiview8c03" in names
    assert "cardinal8_roll0" in names
    rows = {r["name"]: r for r in layouts.listing(tmp_path)}
    assert rows["cardinal8_roll0"]["source"] == "envelope"
    assert rows["multiview8c03"]["source"] == "config"
    assert not rows["multiview8c03"]["designed"]


def test_unknown_layout_starts_nothing() -> None:
    assert layouts.start("no-such-layout") is None
