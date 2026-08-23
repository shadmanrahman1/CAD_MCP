# Known Limitations

- FreeCAD 1.1.1 is the only release-validated runtime. Other 1.1.x builds are classified as
  supported but unvalidated.
- OpenCADBridge must be installed manually and started from the FreeCAD GUI.
- `cadforge doctor` diagnoses setup state but never repairs, installs, deletes, or moves files.
- No full installer, updater, or automatic uninstaller exists yet; that work remains in 009A.
- The bridge is loopback-only and needs an ephemeral credential in the client environment.
- Targeted inspection is limited to reviewed Boolean and length/angle properties on exact native
  Box, Cylinder, and Pad TypeIds; Body, Sketch, and Group are metadata-only.
- Claude Code requires a separately installed functional launcher and is not bundled.
