# OpenCADBridge

Source package for the OpenCAD Forge FreeCAD add-on.

Install the staged bundle built by `scripts/build-freecad-addon.ps1`, not this raw source folder.

Current milestone rules:

- Do not expose arbitrary Python execution.
- Do not mutate FreeCAD documents.
- Do not open network listeners beyond loopback in future bridge work.
- Keep bridge protocol work behind explicit schemas and tests.
