"""Tests for tools/arch_graph.py on small fixture repositories."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "arch_graph.py"
_SPEC = importlib.util.spec_from_file_location("arch_graph", _TOOL)
assert _SPEC is not None and _SPEC.loader is not None
arch_graph = importlib.util.module_from_spec(_SPEC)
sys.modules["arch_graph"] = arch_graph  # dataclasses look the module up while it executes
_SPEC.loader.exec_module(arch_graph)

DESIGN_DOC = "# Design\n\n## The firewall\n\nText.\n\n## Code structure\n\nText.\n"
SPEC = "../../../../docs/design.md#the-firewall"


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def manifest(
    module_id: str,
    *,
    part: str = "kernel",
    status: str = "experimental",
    owner: str = "claude",
    depends: str = "[]",
    spec: str = SPEC,
    body: str = "",
    drop: str | None = None,
) -> str:
    lines = [
        "---",
        f"id: {module_id}",
        f"part: {part}",
        "stage: shared",
        f"status: {status}",
        f"owner: {owner}",
        "inputs: [meshes, rays]",
        "outputs: [hits]",
        f"depends_on: {depends}",
        f"spec: {spec}",
        "---",
        f"# {module_id}",
        "",
        body,
    ]
    return "\n".join(line for line in lines if drop is None or not line.startswith(f"{drop}:"))


def make_repo(root: Path, modules: dict[str, str]) -> Path:
    write(root, "docs/design.md", DESIGN_DOC)
    for name, text in modules.items():
        write(root, f"src/hangar/kernel/{name}/README.md", text)
    return root


def errors_of(root: Path) -> list[str]:
    return arch_graph.build(root).errors


def test_valid_graph_writes_sorted_json_and_mermaid(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        {
            "alpha": manifest("kernel.alpha", depends="[kernel.beta]"),
            "beta": manifest("kernel.beta", status="stable"),
        },
    )
    result = arch_graph.build(root)
    assert result.errors == []
    assert set(result.outputs) == {arch_graph.OUT_JSON, arch_graph.OUT_MMD}

    graph = json.loads(result.outputs[arch_graph.OUT_JSON])
    assert graph["_generated"].startswith("DO NOT EDIT")
    assert [module["id"] for module in graph["modules"]] == ["kernel.alpha", "kernel.beta"]
    assert graph["modules"][0]["path"] == "src/hangar/kernel/alpha"
    assert graph["edges"] == [{"from": "kernel.alpha", "to": "kernel.beta"}]
    assert graph["parts"]["kernel"]["modules"] == ["kernel.alpha", "kernel.beta"]

    mermaid = result.outputs[arch_graph.OUT_MMD]
    assert mermaid.startswith("%% DO NOT EDIT")
    assert 'subgraph p_kernel["kernel"]' in mermaid
    assert "-->" in mermaid
    assert result.outputs[arch_graph.OUT_JSON].endswith("\n")


def test_check_mode_detects_stale_then_passes_after_write(tmp_path: Path) -> None:
    root = make_repo(tmp_path, {"alpha": manifest("kernel.alpha")})
    assert arch_graph.main(["--check"], root=root) == 1
    assert arch_graph.main([], root=root) == 0
    assert arch_graph.main(["--check"], root=root) == 0
    write(root, arch_graph.OUT_JSON, "{}\n")
    assert arch_graph.main(["--check"], root=root) == 1


def test_missing_field_fails(tmp_path: Path) -> None:
    root = make_repo(tmp_path, {"alpha": manifest("kernel.alpha", drop="owner")})
    errors = errors_of(root)
    assert any("missing required field 'owner'" in error for error in errors)
    assert arch_graph.main(["--check"], root=root) == 1


def test_invalid_enum_fails(tmp_path: Path) -> None:
    root = make_repo(tmp_path, {"alpha": manifest("kernel.alpha", status="wip")})
    assert any("status must be one of" in error for error in errors_of(root))


def test_broken_link_fails(tmp_path: Path) -> None:
    body = "See [missing](does-not-exist.md)."
    root = make_repo(tmp_path, {"alpha": manifest("kernel.alpha", body=body)})
    errors = errors_of(root)
    assert any("broken link 'does-not-exist.md'" in error for error in errors)


def test_broken_anchor_fails(tmp_path: Path) -> None:
    spec = "../../../../docs/design.md#no-such-heading"
    root = make_repo(tmp_path, {"alpha": manifest("kernel.alpha", spec=spec)})
    errors = errors_of(root)
    assert any("anchor '#no-such-heading' not found" in error for error in errors)


def test_link_inside_code_fence_is_ignored(tmp_path: Path) -> None:
    body = "```\n[ignored](does-not-exist.md)\n```"
    root = make_repo(tmp_path, {"alpha": manifest("kernel.alpha", body=body)})
    assert errors_of(root) == []


def test_unresolved_depends_on_fails(tmp_path: Path) -> None:
    root = make_repo(tmp_path, {"alpha": manifest("kernel.alpha", depends="[kernel.ghost]")})
    errors = errors_of(root)
    assert any("depends_on 'kernel.ghost' is not a known manifest id" in e for e in errors)


def test_stable_depending_on_experimental_fails(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        {
            "alpha": manifest("kernel.alpha", status="stable", depends="[kernel.beta]"),
            "beta": manifest("kernel.beta", status="experimental"),
        },
    )
    errors = errors_of(root)
    assert any("stable module depends on experimental 'kernel.beta'" in e for e in errors)


def test_dependency_cycle_fails(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        {
            "alpha": manifest("kernel.alpha", depends="[kernel.beta]"),
            "beta": manifest("kernel.beta", depends="[kernel.alpha]"),
        },
    )
    errors = errors_of(root)
    assert any("dependency cycle" in e for e in errors)


def test_duplicate_id_fails(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        {"alpha": manifest("kernel.same"), "beta": manifest("kernel.same")},
    )
    assert any("duplicate id 'kernel.same'" in e for e in errors_of(root))


def test_missing_manifest_in_new_package_fails_and_legacy_warns(tmp_path: Path) -> None:
    root = make_repo(tmp_path, {"alpha": manifest("kernel.alpha")})
    write(root, "src/hangar/kernel/helper/extra.py", "X = 1\n")
    write(root, "src/hangar/legacy/old.py", "Y = 2\n")
    result = arch_graph.build(root)
    assert any("src/hangar/kernel/helper" in error for error in result.errors)
    assert any("src/hangar/legacy" in warning for warning in result.warnings)
    assert not any("legacy" in error for error in result.errors)


def test_ordinary_readme_without_front_matter_is_ignored(tmp_path: Path) -> None:
    root = make_repo(tmp_path, {"alpha": manifest("kernel.alpha")})
    write(root, "src/hangar/kernel/notes/README.md", "# Just prose\n")
    result = arch_graph.build(root)
    assert result.errors == []
    assert "src/hangar/kernel/notes/README.md" not in json.dumps(result.outputs)


@pytest.mark.parametrize(
    ("front_matter", "message"),
    [
        ("---\nid: kernel.x\nspec: [a, b\n---\n", "inline list is not closed"),
        ("---\nid kernel.x\n---\n", "expected 'key: value'"),
        ("---\nid: kernel.x\n", "not closed"),
    ],
)
def test_malformed_front_matter_fails(tmp_path: Path, front_matter: str, message: str) -> None:
    root = tmp_path
    write(root, "docs/design.md", DESIGN_DOC)
    write(root, "src/hangar/kernel/bad/README.md", front_matter)
    assert any(message in error for error in errors_of(root))
