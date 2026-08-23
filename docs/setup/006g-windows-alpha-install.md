# CADForge 0.8.0 Windows Public-Alpha Manual Installation

Verify the adjacent ZIP SHA-256 before extraction. Install the single 0.8.0 wheel into a Python
3.11 environment with MCP 1.28 or 1.29. Copy the exact bundled `freecad/OpenCADBridge` directory
to the active FreeCAD user `Mod` directory only after closing FreeCAD and confirming that no
duplicate OpenCADBridge directory exists in any scanned add-on path. Keep any backup outside all
FreeCAD add-on scan paths.

Configure the loopback host, port, ephemeral token, and two-second timeout through environment
variables. Never store the token in the client configuration. Start OpenCADBridge from the
CADForge Workbench, then run:

```powershell
cadforge doctor --bundle-manifest <bundle>\manifest.json --format json
```

Doctor remains diagnostic-only and performs no installation or repair. Successful discovery
lists exactly six read-only tools. Targeted inspection requires a current opaque object
reference returned by `cadforge_list_objects`; it never accepts a FreeCAD Name or property name.
