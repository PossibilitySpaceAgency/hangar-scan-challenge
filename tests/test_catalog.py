"""Catalog optics: graded values in, pinhole intrinsics out, never more field than the datasheet."""

import math

import pytest

from hangar.catalog import CatalogError, camera_optics, load_optics


def test_catalog_choices_build_and_respect_fov():
    choices = load_optics("config/optics.toml")
    for oid, choice in choices.items():
        o = camera_optics(choice)
        hfov, vfov = o.intrinsics.fov_deg
        spec_h = float(o.values["fov_h_deg"].v)
        spec_v = float(o.values["fov_v_deg"].v)
        assert hfov <= spec_h + 0.05 and vfov <= spec_v + 0.05, oid
        assert o.values["focal_mm"].grade in {"vendor", "spec", "derived"}


def test_axis_from_fov_focal():
    o = camera_optics(load_optics("config/optics.toml")["axis-q1809-le-41mp"])
    expected = (7424 * 2.315e-6 / 2) / math.tan(math.radians(87) / 2)
    assert o.intrinsics.focal_m == pytest.approx(expected)
    assert o.intrinsics.height_px < 5568  # cropped to the 64 deg spec VFOV


def test_missing_values_fail_loudly():
    with pytest.raises(CatalogError):
        camera_optics({"id": "x", "product": "axis-q1809-le", "mode": "41 MP"})
    with pytest.raises(CatalogError):
        camera_optics({"id": "x", "product": "no-such-camera", "focal": "from-fov"})
