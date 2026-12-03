# A–F closure campaign (R7)

Baseline: `fe498d90202a1ef891360c26fbd99bce44702954`, full CI 47085207246 (four lanes passed). This campaign retains v1 semantics and does not start G–L.

| Batch | Hard requirements | Evidence required | State |
|---|---|---|---|
| 1 | A4/A5/B5 atomic delta publication, stable observation, CPU unknown-control stop | Regression plus existing delta and CPU interpreter oracles | IMPLEMENTED; execution pending |
| 2 | A1–A3/B1–B4 strict input, vector, hierarchy and component semantics | Independent vector/state/memory oracles | IMPLEMENTED; execution pending |
| 3 | C1–C5 canonical storage, diagnostic and interchange contracts | Reorder, rollback, CLI and import tests | IMPLEMENTED; execution pending |
| 4 | D1–D5 interaction and editing, common geometry | Real browser workflows and graph-preservation tests | IMPLEMENTED; browser coverage and visual verification pending |
| 5 | E1–E5 visual/media and bundle contracts | Actual inspected rendered artifacts and deterministic cache/cancellation tests | OPEN |
| 6 | F1–F5 complete acceptance, CI, packaging | Exact candidate matrix and gate ledger | OPEN |

Decisions: no new simulation engine, no UI simulation, no schema version change for the optional allowlisted CPU8 execution-contract metadata. The marker is part of the design digest; the supervisor reads nets and stops, never computes instruction state. Atomic delta commit preflights resource limits; terminal failures retain previously committed state and explicitly report last settled time. A prior audit overstated ordinary step() behavior: it already settles remaining deltas; the concrete bug is clock-step missing a clock transition already consumed by a debug delta step. Regression tests target that failure.

Security scope: loopback application, safe declarative input; distributed/enterprise controls not applicable. Owner license selection and merge authorization remain external gates.

Observed batch 1 core 47088348932 PASS; full 47088355621 FAIL at early_capture mutation source anchor drift (not a semantic regression). Batch 2 core 47088876381 PASS. Mutation checker now targets projected-vs-old D input in the staged kernel; unchanged assertion requirement still rejects syntax/import errors as kills. Reverify all dependent integration gates. Canonical serialization preserves authored default bench order and ordered camera/waypoint tracks; asset paths casefold collision checked.

C core 47089427729 FAIL: old save/open regression detected normalized save vs unnormalized load. Repair normalizes v1 loads using the same canonical project serialization, preserving the original regression. D/E common geometry: bounded compressed-coordinate A* router reserves distinct-net segments, reports manual/search collisions, keeps junctions net-local, handles rotation, and adds dependency-layered layout. CPU layout positions changed without changing electrical graph. Browser and visual artifact acceptance pending.

Geometry/canonical repair core 47090266068 passed. Studio closure adds selection, multi-node moves/rotation/z-order/group, shared routes and waypoints, auto-layout, instance contexts, input stimulus replay, examples packaged as data files, run summaries, cursor/navigation and selected exports, and one bounded asynchronous local export worker. UI verification still required. No real OmO runtime exposed; native orchestration only.

- E visual closure: shared gate glyphs, single-terminal net stubs, bounded fallback routing, fitted titles/captions, declarative highlight/label/title tracks. D integration failure 47091087318 traced to status/history selector ambiguity; test now targets the actual status element, not a relaxed assertion.

- Media: actual source fingerprint, matching settled trace, per-chunk SHA-256 + ffprobe, unique temporaries, cancellation checkpoints during final mux, audio duration check, scene bundle. New evidence tests corrupt and regenerate a cached chunk, resume an interrupted render, and mux a local WAV. Multi-file overwrite is not crash-atomic; the manifest is the commit marker.

- Added three editable arithmetic, bus, RAM experiments, memory-copy oracle, scene archive round-trip, portrait frame, failure-navigation browser workflow and installed example library test. Fixed E SVG ring syntax error observed at 65f3745. Benchmarks now identify the candidate SHA and include 500-node geometry and a 100,000-tick indexed trace window.

- F verification: add correctness-focused Ruff checks across all Python source and tests, strict mypy on typed logic primitives, exact dependency constraints, locked build dependency, packaging inventory, tutorial and candidate release notes. The original 500-node benchmark fixture accidentally contained 501 nodes (500 NOT gates plus source), rejected by the layout cap; correct it to 499 gates plus source. The large-trace display bins dense pixels while retaining exact cursor and export data. All new evidence must pass the final matrix.

- Core 47093212929 PASS on 7d77e5b (57 tests). Integration 47093221045 passed unit and Ruff gates but failed mypy because package imports transitively expanded the strict scope to eight untyped modules. No diagnostics were reported against the intended typed logic.py surface. Fix scope to report strict errors in that explicitly documented module; full-repository typing remains outside this gate and is not claimed. Full matrix re-execution required.

- Verified exact head `f6a06385764e258d35a397bbd0a66c80a0db423e`: scoped 47093521563 and full 47093528406 passed all four lanes. 57 unit tests, 3/3 semantic mutants killed, 7 actual examples, media, Chromium and offline install. Inspected Ubuntu 3.11 artifact; 66 of 67 manifest entries present and matched, generated WAV omitted. Fix upload glob and POSIX manifest keys. Local wheel experiment found 15 CPU8 route diagnostics; extra bounded channels, fanout-first deterministic order and wider authored positions produced zero warnings and zero overlapping distinct-net segments. Add independent segment test, real rendered seek and browser keyboard/width/save/open checks; final integration remains mandatory.
