"""Catalog: commercial products from config/*.toml, with grades and sources; assemblies of
them; and the BOM, sensor config and compliance report derived from an assembly."""

from hangar.catalog.assembly import Assembly, Line, list_assemblies, load_assembly
from hangar.catalog.bom import bom_csv, build_bom, compliance, sensor_config
from hangar.catalog.products import Price, Product, load_catalog
from hangar.catalog.sensors import (
    CameraOptics,
    CatalogError,
    Graded,
    camera_optics,
    load_optics,
    load_sensors,
)

OPTICS_TOML = "config/optics.toml"

__all__ = [
    "OPTICS_TOML",
    "Assembly",
    "CameraOptics",
    "CatalogError",
    "Graded",
    "Line",
    "Price",
    "Product",
    "bom_csv",
    "build_bom",
    "camera_optics",
    "compliance",
    "list_assemblies",
    "load_assembly",
    "load_catalog",
    "load_optics",
    "load_sensors",
    "sensor_config",
]
