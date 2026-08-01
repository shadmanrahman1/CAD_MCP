# Known Limitations

- FreeCAD 1.1.1 is the only release-validated runtime. Other 1.1.x builds are classified as
  supported but unvalidated.
- OpenCADBridge must be installed manually and started from the FreeCAD GUI.
- `cadforge doctor` diagnoses setup state but never repairs, installs, deletes, or moves files.
- No full installer, updater, or automatic uninstaller exists yet; that work remains in 009A.
- The bridge is loopback-only and needs an ephemeral credential in the client environment.
- The MCP surface remains the frozen five read-only 006F tools. 006G and later work is deferred.
- Claude Code requires a separately installed functional launcher and is not bundled.
