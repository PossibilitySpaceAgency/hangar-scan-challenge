"""Storage and scheduling checks with tiny synthetic jobs."""

import subprocess
import sys

from hangar.runs import retention


def test_adapter_child_can_enter_but_independent_process_must_wait(tmp_path, monkeypatch):
    # All three processes share a real directory lock, independent of live lab scans.
    monkeypatch.setattr(retention, "ROOT", tmp_path)
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from hangar.runs import retention\n"
        "retention.ROOT = Path(sys.argv[1])\n"
        "print('ready',flush=True)\n"
        "with retention.exclusive(): print('entered', flush=True)"
    )
    command = [sys.executable, "-c", code, str(tmp_path)]
    with retention.exclusive(), retention.exclusive():
        child = subprocess.run(
            command,
            **retention.child_options(),
            timeout=10,
            capture_output=True,
            check=True,
        )
        assert b"entered" in child.stdout
        other = subprocess.Popen(command, stdout=subprocess.PIPE)
        assert other.stdout and other.stdout.readline() == b"ready\n"
        import pytest

        with pytest.raises(subprocess.TimeoutExpired):
            other.wait(timeout=0.1)
    assert other.communicate(timeout=10)[0] == b"entered\n"
    assert other.returncode == 0


def test_storage_includes_hidden_files_and_hardlinks_once(tmp_path, monkeypatch):
    from hangar.runs import limits

    monkeypatch.setattr(retention, "ROOT", tmp_path)
    size = limits.usage(tmp_path)
    file = tmp_path / ".ignored"
    file.write_bytes(b"a" * 100_000)
    allocated = limits.usage(tmp_path) - size
    (tmp_path / "alias").hardlink_to(file)
    assert 0 < allocated <= limits.usage(tmp_path) - size < 2 * allocated
    monkeypatch.setattr(limits, "LIMIT", limits.usage(tmp_path) + limits.RESERVE + 100)
    assert limits.capacity() == 100
    import pytest

    with pytest.raises(limits.StorageLimitError):
        limits.capacity(101)


def test_monitor_rejects_large_scratch_before_publish(tmp_path, monkeypatch):
    import pytest

    from hangar.runs import limits

    monkeypatch.setattr(limits, "WORK", 4096)
    with pytest.raises(limits.StorageLimitError), limits.monitor(tmp_path):
        (tmp_path / "oversize").write_bytes(b"x" * 100_000)


def test_discard_observations_keeps_metadata_and_avoids_links(tmp_path):
    for path in ("obs/drone-1", "ground/obs/station-1"):
        folder = tmp_path / path
        folder.mkdir(parents=True)
        for name in ("ranges.f32", "cap.npz", "scan.json"):
            (folder / name).touch()
    outside = tmp_path / "private"
    outside.mkdir()
    (outside / "protected.npz").touch()
    (tmp_path / "obs/link").symlink_to(outside)
    retention.discard_raw(tmp_path)
    assert len(list(tmp_path.rglob("scan.json"))) == 2
    assert not list(tmp_path.rglob("*.f32"))
    assert list(tmp_path.rglob("*.npz")) == [outside / "protected.npz"]


def test_rotation_preserves_replay_export_and_unrelated_files(tmp_path, monkeypatch):
    monkeypatch.setattr(retention, "ROOT", tmp_path)
    runs = tmp_path / "runs"
    old = runs / "scan/a"
    current = runs / "r/abc/scan"
    for folder in (old, current):
        (folder / "public/result").mkdir(parents=True)
        (folder / "public/result/cloud.ply").touch()
        (folder / "summary.json").touch()
        (folder / "report.json").touch()
        (folder / "motion.json").touch()
    export = tmp_path / "export.ply"
    export.touch()
    (runs / "extra.ply").touch()
    retention.rotate(export)
    assert (old / "public/result/cloud.ply").exists()
    retention.rotate(current / "public/result/cloud.ply")
    assert not (old / "public/result/cloud.ply").exists()
    assert (old / "motion.json").exists()
    assert (current / "public/result/cloud.ply").exists()
    assert export.exists() and (runs / "extra.ply").exists()


def test_service_rotation_clears_hardlink_without_following_symlink(tmp_path, monkeypatch):
    monkeypatch.setattr(retention, "ROOT", tmp_path)
    base = tmp_path / "runs/service"
    job = base / "job123"
    (job / "out").mkdir(parents=True)
    (job / "status.json").write_text('{"schema":"hsc.job/1","state":"done","id":"job123"}')
    old = job / "out/scan.ply"
    old.touch()
    link = base / "r/abc/out/scan.ply"
    link.parent.mkdir(parents=True)
    link.hardlink_to(old)
    outside = tmp_path / "external"
    outside.mkdir()
    (outside / "scan.ply").hardlink_to(old)
    (base / "r/abc2").mkdir()
    (base / "r/abc2/out").symlink_to(outside)
    latest = base / "current.ply"
    latest.touch()
    retention.rotate(latest)
    assert not old.exists() and not link.exists()
    assert (outside / "scan.ply").exists()


def test_local_budget_can_use_headroom_above_ten_gb(monkeypatch):
    from types import SimpleNamespace

    import pytest

    from hangar.runs import limits

    if limits.HOSTED:
        pytest.skip("local budget only")
    gb = limits.GB
    monkeypatch.setattr(limits, "usage", lambda _: 12 * gb)
    monkeypatch.setattr(limits.shutil, "disk_usage", lambda _: SimpleNamespace(free=80 * gb))
    assert limits.capacity() == 14 * gb
    assert limits.capacity(14 * gb - 1) == 1
    with pytest.raises(limits.StorageLimitError, match="30 GB"):
        limits.capacity(14 * gb)
    monkeypatch.setattr(limits.shutil, "disk_usage", lambda _: SimpleNamespace(free=6 * gb))
    assert limits.capacity() == 2 * gb
