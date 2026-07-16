# 006A Real FreeCAD GUI Smoke

Environment: FreeCAD 1.1.1 GUI launched from the freshly staged OpenCADBridge add-on.
Bridge host: 127.0.0.1
Bridge port: 8765

## Steps
- Rebuilt the staged add-on and replaced the installed OpenCADBridge folder.
- Launched FreeCAD GUI with a fresh process-local session secret.
- Invoked OpenCAD_StartBridge and OpenCAD_StopBridge through FreeCADGui.runCommand.
- Exercised dispatcher.probe through the repository protocol envelope models.
- Captured document and selection snapshots before and after probe traffic.

## Results
- Single probe GUI thread check: PASS
- Invalid params check: PASS
- Sequential 100 probes: PASS
- Concurrent burst: PASS
- Stop/restart lifecycle: PASS
- Non-mutation snapshots match: PASS
- Report view traceback detected by widget scan: False
- Secret value leakage detected in evidence: False

## Failures
- None

## Remaining GUI-Only Uncertainty
- Report View was scanned through Qt text widgets and sanitized booleans were saved; raw Report View text was not stored.
- Dispatcher generation ID is not exposed by the current probe payload, so restart generation was inferred from Stop-to-Start command behavior and request correlation only.

Final recommendation: PASS
