# CADForge 006F.1 Alpha-Bundle Layout

`uv run python scripts/build_alpha_bundle.py` writes the intentionally retained release output:

```text
release/
  cadforge-alpha-0.7.1/
  cadforge-alpha-0.7.1.zip
  cadforge-alpha-0.7.1.zip.sha256
```

The extracted root contains one wheel, one sdist, the exact staged OpenCADBridge payload,
`manifest.json`, `CHECKSUMS.sha256`, supported-version metadata, portable Codex and Claude Code
examples, manual installation, doctor and troubleshooting guides, release notes, limitations,
license, and notices represented by repository metadata.

Archive names are sorted, relative, forward-slash paths. Absolute, drive-qualified, traversal,
backslash, symlink, normalized duplicate, and Windows case-collision members are rejected. ZIP
timestamps derive from the source commit and permissions are normalized. Package builds receive
the same source epoch. Building twice from the same commit must yield the same logical inventory;
byte reproducibility is recorded by the release gate.

The strict `cadforge.alpha-bundle/0.7.1` manifest records bundle/milestone/product version,
40-character source commit, source tag when one points at HEAD, deterministic build timestamp,
supported runtimes, limitations, and every payload component's relative path, media type, byte
size, SHA-256, component version, destination category, and required flag. The adjacent checksum
covers the complete ZIP. `CHECKSUMS.sha256` covers all inventoried payload components.

The bundle excludes Git state, virtual environments, caches, tests, CAD documents, evidence,
credentials, tokens, user files, absolute local paths, external-CAD materials, temporary build
state, and unapproved future components.
