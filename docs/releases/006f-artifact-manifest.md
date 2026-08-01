# 006F Artifact Manifest

Status: release procedure frozen; post-commit values are generated beside the artifacts

The canonical machine-readable manifest is `<repository>/.cache/006f-release/artifact-manifest.json`.
It is generated only after the milestone commit exists and the wheel and sdist are rebuilt from
that exact committed tree. It records each filename, version, byte size, SHA-256, UTC build time,
exact build command, source commit, supported Python/Windows/FreeCAD notes, and known limitations.

Release command:

```powershell
$env:UV_CACHE_DIR = (Resolve-Path .cache\uv).Path
uv build --out-dir .cache\006f-release
```

The release report and final response must copy the actual post-commit values from that adjacent
manifest. Any rebuild invalidates the prior checksums and requires manifest regeneration. The
artifacts intentionally exclude tests, evidence, CAD files, caches, virtual environments, user
documents, and runtime credentials.
