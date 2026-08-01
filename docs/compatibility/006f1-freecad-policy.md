# 006F.1 FreeCAD Compatibility Policy

The centralized doctor classifier uses four states:

| State | Rule | Meaning |
| --- | --- | --- |
| validated | exactly 1.1.1 | Passed the recorded Windows runtime evidence for this release line. |
| supported unvalidated | another well-formed 1.1.x | Expected compatibility, but no release claim. |
| unsupported | any other well-formed semantic version | Do not proceed as a supported alpha setup. |
| unknown | malformed, missing, timed out, or unverifiable | No compatibility claim. |

Newer minor/major versions are not assumed compatible. A candidate must first pass bounded static
x86_64 PE and FreeCAD product-marker checks; filename alone never authorizes execution. The fixed
probe then records build identifier, embedded Python, PySide, Qt, and OCCT. The release-compatible
runtime families are Python 3.11.x, Qt/PySide 6.8.x, and OCCT 7.8.x. The exact validated tuple is
FreeCAD 1.1.1 with embedded Python 3.11.14, Qt/PySide 6.8.3, and OCCT 7.8.1. Other combinations
receive no release-validation claim.

Bridge 0.1.0 and protocol 0.1 must match exactly. The add-on, running bridge, and MCP package are
versioned independently; product 0.7.1 is not incorrectly compared to bridge 0.1.0.
