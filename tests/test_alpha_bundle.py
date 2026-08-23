from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import shutil
import zipfile
from pathlib import Path
from types import ModuleType

import pytest
from opencad_mcp.setup.bundle import AlphaBundleManifest
from opencad_mcp.setup.doctor import DoctorConfig, _inspect_bundle
from opencad_mcp.setup.installer import file_sha256, safe_destination


def load_builder() -> ModuleType:
    script = Path(__file__).resolve().parents[1] / "scripts" / "build_alpha_bundle.py"
    spec = importlib.util.spec_from_file_location("cadforge_alpha_builder", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "names",
    [
        ("../escape",),
        ("/absolute",),
        ("C:/drive",),
        ("root\\windows",),
        ("root/./same",),
        ("root/a/../../escape",),
        ("root/control\x1f.txt",),
        ("root/CON.txt",),
        ("root/com1",),
        ("root/trailing.",),
        ("root/trailing ",),
        ("root/question?.txt",),
        ("root/File.txt", "root/file.TXT"),
        ("root/same", "root/same"),
    ],
)
def test_archive_name_validation_rejects_unsafe_or_colliding_names(names: tuple[str, ...]) -> None:
    with pytest.raises(ValueError):
        load_builder().validate_archive_names(names)


def test_deterministic_zip_has_stable_bytes_and_normalized_metadata(tmp_path: Path) -> None:
    builder = load_builder()
    root = tmp_path / "cadforge-alpha-0.7.1"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "b.txt").write_text("b\n", encoding="utf-8")
    (root / "a.txt").write_text("a\n", encoding="utf-8")
    first = tmp_path / "first.zip"
    second = tmp_path / "second.zip"
    builder.write_deterministic_zip(root, first, epoch=1_784_000_000)
    builder.write_deterministic_zip(root, second, epoch=1_784_000_000)
    assert first.read_bytes() == second.read_bytes()
    with zipfile.ZipFile(first) as archive:
        assert archive.namelist() == [
            "cadforge-alpha-0.7.1/a.txt",
            "cadforge-alpha-0.7.1/docs/b.txt",
        ]
        assert all(info.external_attr >> 16 == 0o100644 for info in archive.infolist())


def test_bundle_builder_refuses_reparse_output_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "real"
    target.mkdir()
    builder = load_builder()
    monkeypatch.setattr(
        builder,
        "_is_reparse_or_symlink",
        lambda path: path == target,
    )
    with pytest.raises(ValueError, match="reparse|symbolic"):
        builder.build_bundle(target)


def test_bundle_builder_rejects_dirty_source_provenance_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    builder = load_builder()

    def fake_git(*arguments: str) -> str:
        if arguments[:2] == ("rev-parse", "HEAD"):
            return "1" * 40
        if arguments[:2] == ("tag", "--points-at"):
            return "setup-doctor-alpha-v0.7.1"
        if arguments[:2] == ("status", "--porcelain=v1"):
            return " M pyproject.toml"
        if arguments[:2] == ("show", "-s"):
            return "1784000000"
        raise AssertionError(arguments)

    monkeypatch.setattr(builder, "_git", fake_git)
    with pytest.raises(RuntimeError, match="differ from HEAD"):
        builder._source_metadata(allow_dirty=False)
    commit, tag, _epoch, dirty = builder._source_metadata(allow_dirty=True)
    assert commit == "1" * 40
    assert tag is None
    assert dirty is True


def test_real_alpha_bundle_inventory_hashes_security_and_reproducibility(tmp_path: Path) -> None:
    builder = load_builder()
    output_root = tmp_path / "release"
    bundle_root, archive, adjacent = builder.build_bundle(output_root, allow_dirty=True)
    first_archive_hash = file_sha256(archive)
    first_manifest = (bundle_root / "manifest.json").read_bytes()

    manifest = AlphaBundleManifest.model_validate_json(first_manifest)
    expected_commit, expected_tag, _epoch, expected_dirty = builder._source_metadata(
        allow_dirty=True
    )
    assert manifest.bundle_name == "cadforge-alpha-0.8.0"
    assert manifest.product_version == "0.8.0"
    assert manifest.source_commit == expected_commit
    assert re.fullmatch(r"[0-9a-f]{40}", manifest.source_commit)
    assert manifest.source_dirty is expected_dirty
    assert manifest.source_tag == expected_tag
    paths = {component.path for component in manifest.components}
    assert paths == builder._expected_component_paths(tuple((bundle_root / "artifacts").iterdir()))
    assert any(path.endswith(".whl") for path in paths)
    assert any(path.endswith(".tar.gz") for path in paths)
    assert "freecad/OpenCADBridge/Init.py" in paths
    assert "config/codex-config.toml" in paths
    assert "config/claude-mcp.json" in paths
    assert "docs/windows-manual-install.md" in paths
    assert "LICENSE" in paths
    observation = _inspect_bundle(DoctorConfig(bundle_manifest=bundle_root / "manifest.json"))
    assert observation.valid is True

    incomplete = tmp_path / "incomplete-bundle"
    shutil.copytree(bundle_root, incomplete)
    incomplete_manifest = incomplete / "manifest.json"
    payload = json.loads(incomplete_manifest.read_text(encoding="utf-8"))
    payload["components"] = payload["components"][:-1]
    incomplete_manifest.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    rejected = _inspect_bundle(DoctorConfig(bundle_manifest=incomplete_manifest))
    assert rejected.valid is False
    assert rejected.error == "bundle manifest or component validation failed"

    wheel_path = next(path for path in paths if path.endswith(".whl"))
    with zipfile.ZipFile(bundle_root / wheel_path) as wheel:
        assert not any(
            "__pycache__" in name or name.endswith((".pyc", ".pyo")) for name in wheel.namelist()
        )

    for component in manifest.components:
        path = safe_destination(bundle_root, component.path)
        assert path.is_file()
        assert path.stat().st_size == component.size_bytes
        assert file_sha256(path) == component.sha256

    checksum_lines = (bundle_root / "CHECKSUMS.sha256").read_text(encoding="utf-8").splitlines()
    assert len(checksum_lines) == len(manifest.components)
    assert checksum_lines == [
        f"{component.sha256}  {component.path}" for component in manifest.components
    ]
    expected_adjacent = f"{first_archive_hash}  {archive.name}"
    assert adjacent.read_text(encoding="utf-8").strip() == expected_adjacent

    with zipfile.ZipFile(archive) as packaged:
        names = tuple(packaged.namelist())
        builder.validate_archive_names(names)
        assert len(names) == len(manifest.components) + 2
        assert all(
            (info.external_attr >> 16) & 0o170000 != 0o120000 for info in packaged.infolist()
        )
        combined = b"\n".join(packaged.read(name) for name in names)
    lowered_names = "\n".join(names).casefold()
    assert not any(
        forbidden in lowered_names
        for forbidden in (
            "/.git/",
            "/.venv/",
            "/.cache/",
            "/tests/",
            "/evidence/",
            "external-cad",
            ".fcstd",
        )
    )
    decoded = combined.decode("utf-8", errors="ignore")
    assert "OPENCAD_BRIDGE_TOKEN=<" not in decoded
    assert not re.search(r"(?im)^[A-Z]:\\Users\\", decoded)
    assert "F:\\Skill_WORK" not in decoded
    assert "G:\\FREECAD" not in decoded

    second_root, second_archive, _second_adjacent = builder.build_bundle(
        output_root, allow_dirty=True
    )
    assert file_sha256(second_archive) == first_archive_hash
    assert (second_root / "manifest.json").read_bytes() == first_manifest
    assert hashlib.sha256(second_archive.read_bytes()).hexdigest() == first_archive_hash
