"""Saved viewer samples survive API restarts and full-cloud rotation."""

import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from hangar.lab.server import Store, serve_in_thread


def test_saved_preview(tmp_path: Path) -> None:
    folder = tmp_path / "scan/test"
    folder.mkdir(parents=True)
    (folder / "summary.json").write_text("{}")
    sample = folder / "points.bin"
    sample.write_bytes(bytes(range(40)))
    for _ in range(2):
        server, _thread = serve_in_thread(Store(tmp_path, tmp_path))
        url = f"http://127.0.0.1:{server.server_port}/api/scans/test/"
        try:
            with urllib.request.urlopen(url + "report.json") as response:
                report = json.load(response)
                assert report["preview_available"] and not report["cloud_available"]
            with urllib.request.urlopen(url + "points.bin") as response:
                assert response.headers["X-Shape"] == "2,5"
                assert response.read() == sample.read_bytes()
            with pytest.raises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(url + "scan.ply")
            assert error.value.code == 404
        finally:
            server.shutdown()
            server.server_close()


def test_only_writeup_may_differ(tmp_path: Path) -> None:
    from hangar.lab.scans import compatible
    from hangar.runs import digest, file_hash

    prose = tmp_path / "writeup.toml"
    sensors = tmp_path / "sensors.toml"
    prose.write_text("original")
    sensors.write_text("camera")
    inputs = dict(code="planner", catalog=digest(sorted([file_hash(prose), file_hash(sensors)])))
    journal = tmp_path / digest(inputs)
    journal.mkdir()
    (journal / "writeup.sha256").write_text(file_hash(prose))
    prose.write_text("edited")
    current = dict(revision_id="other", inputs=dict(inputs, catalog="new"))
    assert compatible(journal, tmp_path, current)
    assert not compatible(journal, tmp_path, dict(current, inputs=dict(inputs, code="new")))
    sensors.write_text("different")
    assert not compatible(journal, tmp_path, current)
