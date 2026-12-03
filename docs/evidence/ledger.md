# Evidence ledger — implementation candidate, not an accepted v1 release

Baseline: aea45146f45aa142b61f115b4e156535a58351fe, empty repository initialized without selecting a license.
Latest observed scoped success before final integration: [run 47084309747](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47084309747), SHA 5b03c32f9b30b3e7464bd913380527d4ec828e56. Earlier [run 47084062347](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47084062347) failed one of 31 tests: pending queue cap incorrectly conflated with processed event limit. Repaired in 5b03c32f, failing test preserved. Full integration [run 47084820205](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47084820205) encountered runner/toolchain and browser-test compatibility failures: Playwright 1.51 does not support Ubuntu 26.04; CSP blocks wait_for_function's injected evaluation on Windows. The Windows 3.11 lane passed all 32 Python tests and reached browser verification after mutation, example and benchmark execution. Repair: pin Ubuntu 24.04 LTS and use native Playwright locator assertions, preserving CSP. Full integration evidence must be read from exact-head workflow artifacts and PR.

| Stage | Status | Implemented surface / outstanding acceptance |
|---|---|---|
| A1 | PARTIAL | Model, package, registry, strict fixture tests, schema; fresh cross-platform install pending full CI. |
| A2 | PARTIAL | Four-state exhaustive tables, permutations, integer vectors and width tests; broader random wide vectors remain. |
| A3 | PARTIAL | Qualified aliases, direction/width checks, SCC, stable digests; independent instance-state and crossing browser coverage still limited. |
| A4 | PARTIAL | Transport scheduler, batched writes, initialization, oscillator and race tests; more simultaneous causal-delta cases remain. |
| A5 | PARTIAL | Exact-delta independent DAG reference, indexed trace, sparse-time and failure tests; trace/resource stress coverage remains. |
| B1 | PARTIAL | Implemented sources/gates/bus components; not every catalog item has separate complete reference tests or conventional symbol. |
| B2 | PARTIAL | Exhaustive widths 1–5 arithmetic oracle; ALU/shift catalog-wide corners remain. |
| B3 | PARTIAL | Storage/clock semantics and race tests; complete latch/counter/reset matrix and independent hierarchical state tests remain. |
| B4 | PARTIAL | RAM/ROM uncertainty, read-after-write and CPU writes checked; full independent memory scoreboard/cap coverage remains. |
| B5 | PARTIAL | Real CPU graph, independent interpreter, seeded programs and wrap/halt/reset tests; unknown-control supervision only through CPU retirement command. |
| C1 | PARTIAL | Declarative set/pulse/clock, masks and exact assertions; full CLI failure/diagnostic matrix remains. |
| C2 | PARTIAL | Truth table and graph diagnostics; detailed cone/propagation inspection and broader oracle coverage remain. |
| C3 | PARTIAL | VCD/CSV/JSON, indexed windows, independent VCD parser; broader interchange checks remain. |
| C4 | PARTIAL | Strict model, atomic storage, bundle checks, injected failure and stale edits; full migration and import corpus remains. |
| C5 | PARTIAL | CLI, SDK and benchmark runner; measured final integration pending. |
| D1 | PARTIAL | Loopback session, token, origin/Host, immutable revision jobs; final browser evidence pending. |
| D2 | PARTIAL | Actual placement, pin wiring, net joins, drag/pan/zoom/delete/undo; full selection rectangle and crossing/junction browser acceptance remain. |
| D3 | PARTIAL | Parameter and hierarchy editing, manual waypoints, validation and debug controls; bounded collision-aware auto-router/layout and rotation handling remain. |
| D4 | PARTIAL | Waveform windows, bus expansion, cursor, testbench rows and trace exports; comprehensive failure-navigation browser workflow remains. |
| D5 | PARTIAL | Save/open, crash recovery, themes and installers; broader keyboard/accessibility/example browser and OS workflow checks remain. |
| E1 | PARTIAL | Shared vector scene, four themes, labeled block symbols; visual contact sheets must be inspected, conventional symbols and overlap improvements remain. |
| E2 | PARTIAL | SVG/PNG/waveform outputs; actual visual clipping/readability checks remain. |
| E3 | PARTIAL | Camera and captions, rational frame sampling; highlight/reveal/title-card tracks and complete seek evidence remain. |
| E4 | PARTIAL | Actual FFmpeg chunk pipeline, optional audio, cancellation/cache manifests; full integration media evidence pending. |
| E5 | PARTIAL | Four editable examples and three video workloads; scene-bundle integration and visual inspection remain. |
| F1 | PARTIAL | Adversarial regressions and independent oracles; additional hard-invariant attack surface remains. |
| F2 | PARTIAL | Seeded differential and mutation runner; full mutation execution and broader metamorphic testing pending. |
| F3 | PARTIAL | Real Windows/Ubuntu matrix with Python 3.11/3.13 configured; exact SHA conclusions pending. |
| F4 | PARTIAL | Measured benchmark runner and visual evidence generation; actual results and inspection pending. |
| F5 | BLOCKED | No accepted release until all mandatory gates close and owner selects license. Draft PR only. |

G1–G5, H1–H5, I1–I5, J1–J5, K1–K5, L1–L5: PLANNED, not started. No merge or release authorization inferred.

## Closure campaign
Baseline full CI 47085207246 verified at fe498d90202a1ef891360c26fbd99bce44702954. See [closure campaign](../development/closure-campaign.md) for new changes and pending acceptance; earlier green evidence does not automatically transfer to closure commits.

Closure evidence: 47090273548 passed on e665a32f; 47091075899 passed on 34886c7; 47092636552 passed on 5df08eb (57 tests). Later candidates require exact-head re-verification. See closure journal and PR for actual gate disposition. No release approval.
