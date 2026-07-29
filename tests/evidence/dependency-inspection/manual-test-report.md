# 006E Real FreeCAD Manual Test Report

## API capability map

Pinned FreeCAD returned exact built-in list values for OutList. Observed links were direct and non-recursive.

## Fixture results

No-active, empty, isolated, one-edge, heterogeneous, PartDesign, group, App
Link, deduplication, identity, repeated, concurrent, and restart fixtures
passed.

## Before and after comparison

The complete supported observation map and extended fixture map were identical before and after dependency inspection.

## Bounds and latency

High-node returned 500 of 501 native objects in 1333.056 ms.
High-edge created 2001 direct relations and returned 466; the response byte ceiling preceded the edge-count ceiling.
The adjacent accepted and next candidate responses straddle 65,536 bytes exactly as recorded.

## Cleanup

Repeated Stop was safe. Runtime state, listener, observer, temporary documents, and process were cleaned.

## Evidence scan

Evidence scan command: validator context-aware all-artifact scan
Evidence scan result: PASS

## Final result

Listener cleanup: PASS
Observer detach: PASS
Process cleanup: PASS
Runtime errors: NONE
Final result: PASS
