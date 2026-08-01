# 006F.1 Internal Installer Foundation

`opencad_mcp.setup.installer` is an internal, experimental, non-destructive foundation for 009A.
It is not a public install/update/uninstall command.

## Typed model

- `ComponentId` freezes wheel, sdist, FreeCAD add-on, client configuration, documentation, and
  license inventory categories.
- `DestinationCategory` separates Python environment, FreeCAD Mod root, client configuration,
  documentation, and no-install materials.
- `ComponentVersion`, `InstallationLayout`, and `InstallationManifest` provide closed-world
  product/component/file metadata with full source commit, size, and SHA-256.
- `InstallationPlan` classifies each destination as copy, unchanged, backup-then-copy, or
  conflict. It records `write_performed=false`.
- `AtomicCopyPlan` names a same-directory temporary file and deterministic external backup but
  performs no copy, rename, or replacement.
- `RollbackMetadata` binds recovery entries to the canonical SHA-256 digest of the dry-run plan.

## Path and backup policy

Portable relative paths reject blanks, NULs, absolute roots, UNC roots, drive qualifiers,
alternate-stream colons, empty segments, `.`, `..`, and paths longer than 512 characters.
Destinations are joined only beneath an explicit trusted root. Existing symbolic-link or Windows
reparse ancestors are rejected rather than resolved through.

Windows collision comparison is case-insensitive. Each source must be a bounded regular non-link
file whose size and SHA-256 match its declaration. Existing destination links, directories, and
special files are conflicts.

Backups use `<name>.backup-YYYYMMDD-HHMMSSZ` with a deterministic two-digit collision suffix. A
replacement plan always requires a backup; a new file is recorded for removal during rollback;
an identical file is unchanged. The foundation never deletes an old backup.

## Add-on copy classification

Names classify as active candidate, duplicate active/case variant, backup inside load path,
harmless backup outside load path, legacy candidate, nested duplicate, unsafe alias, or unrelated.
Doctor applies bounded traversal and reports remediation only. It does not move or delete copies.

## Deferred to 009A

009A must separately review and authorize actual filesystem transactions, durable rollback state,
crash recovery, privilege boundaries, installer UI/CLI, registry/PATH/preferences changes,
uninstall behavior, upgrade policy, lock coordination, and signed distribution. None is exposed
or performed in 006F.1.
