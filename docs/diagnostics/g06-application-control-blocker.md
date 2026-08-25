# G-06 Environmental Blocker Diagnostic

## Summary

Smart App Control (SAC) on this Windows host has transitioned to enforcement
mode and now blocks unsigned OCCT DLLs required by the build123d/OCP
generation stack. The G-05 benchmark ran successfully earlier on Aug 24;
the block appeared on Aug 25 at ~17:21 local time. No CADForge code change
caused this.

## Root cause

| Field | Value |
| --- | --- |
| Mechanism | Smart App Control (SAC) |
| SAC state | Enforcement (`VerifiedAndReputablePolicyState = 1`) |
| Policy ID | `{0283ac0f-fff1-49ae-ada1-8a933130cad6}` |
| Event IDs | 3077 (block), 3033 (violation), 3089 (signature info), 3118 (SAC block details) |
| Blocked file | `cadquery_ocp_novtk.libs\TKDESTL-1d59f334d4feb525d8503c33dc7f510b.dll` |
| Full blocked path | `.spike-venv\Lib\site-packages\cadquery_ocp_novtk.libs\TKDESTL-*.dll` |
| Signing status | NotSigned |
| Reason | Did not meet Enterprise signing level requirements |
| Requesting process | `C:\Users\shadm\AppData\Local\Programs\Python\Python311\python.exe` |

The initial import failure surfaces as OCP.pyd but the CodeIntegrity log
shows the actual trigger is TKDESTL.dll (an OpenCASCADE TKDESTL toolkit
library bundled inside the cadquery_ocp_novtk wheel). Once SAC blocks one
OCCT DLL, the entire OCP module fails to load.

## Why clean environment recreation will not help

All DLLs inside the `cadquery_ocp_novtk` wheel are compiled from the
OpenCASCADE Technology (OCCT) open-source project. They are not digitally
signed by any certificate meeting Enterprise signing level. Reinstalling
into a new venv produces byte-identical unsigned binaries that SAC will
block again. The block is signature-based, not path-based or hash-based.

## Compliant remediation options

1. Owner disables Smart App Control (irreversible; requires Windows
   Security app → Privacy & Security → Windows Security → App & browser
   control → Smart App Control settings → Off). This is a permanent,
   device-wide change requiring owner consent.
2. Owner adds a supplemental App Control policy allowing the specific
   OCCT DLL hashes (requires admin PowerShell + signed policy binary).
3. Use a different machine whose security policy permits unsigned
   development dependencies.
4. Wait for the cadquery-ocp-novtk project to publish signed builds
   (no timeline available).

Options 1–2 require admin privileges and are explicitly out of scope for
autonomous agent action per the G-06 security boundary.

## Impact

G-06 implementation is complete (914 unit/integration tests pass).
Real assembly smoke cannot run until the environmental blocker is resolved.
No tag is created. No product code needs modification.
