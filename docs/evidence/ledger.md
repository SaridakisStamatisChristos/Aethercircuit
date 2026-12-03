# Evidence ledger — implementation candidate, not an accepted v1 release

Verified predecessor: `f6a06385764e258d35a397bbd0a66c80a0db423e`, [integration 47093528406](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47093528406), four of four lanes passed (57 tests per lane). [Ubuntu 3.11 artifact](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47093528406/artifacts/15710379530) inspected: 66 present manifest entries matched SHA-256, one WAV omitted from upload. This patch adds that WAV and portable relative manifest names, CPU8 layout/routing regression, rendered seek and browser persistence checks. The table records the observed predecessor and residual risks; the new head is pending exact-SHA re-verification. See the draft PR for latest verified results.

| Stage | Status | Evidence / residual risk |
|---|---|---|
| A1 | CI_VERIFIED | Strict schema/registry/doctor, contextual invalid input tests, installed wheel examples, offline install. |
| A2 | CI_VERIFIED | Exhaustive four-state, resolver permutation, and wide-vector independent oracles. |
| A3 | CI_VERIFIED | Hierarchy state isolation, boundary driver mapping, graph order/hash invariance and electrical crossing separation. |
| A4 | CI_VERIFIED | Transport, initialization, simultaneous inputs, bounded oscillation and clock-step after debug delta. |
| A5 | CI_VERIFIED | Independent DAG oracle, atomic delta publication, sparse time, cancellation/resource failure and trace index. |
| B1 | PARTIAL | Registry and shared symbols, component oracle tests; separate exhaustive reference for every registry entry not certified. |
| B2 | CI_VERIFIED | Independent integer arithmetic and wide-vector, shifts, unknown flags. |
| B3 | CI_VERIFIED | Independent sequential reference cases, resets/enables/rollover and hierarchical state isolation. |
| B4 | CI_VERIFIED | Independent memory scoreboard and cap checks, uncertainty and CPU writes. |
| B5 | CI_VERIFIED | Editable CPU8, separate interpreter, seeded execution, memory copy, reset/halt and kernel unknown-control guard. |
| C1 | CI_VERIFIED | Declarative bench, exact/masked observations, CLI failures and structured diagnostics. |
| C2 | CI_VERIFIED | Truth table and cone inspection, graph diagnostics and resource limits. |
| C3 | CI_VERIFIED | Indexed trace, selected export, VCD independent parse, CSV/JSON checks. |
| C4 | CI_VERIFIED | Canonical save/load, digests, migration, bundle validation, stale-edit and failure regressions. |
| C5 | CI_VERIFIED | SDK and CLI examples, offline packaging, measured runner benchmark. |
| D1 | CI_VERIFIED | Loopback/token/origin guards, immutable revision jobs and live Chromium. |
| D2 | PARTIAL | Placement/pin wiring/selection/rotation implemented; browser half-adder verified, exhaustive multiselect/drag/junction interaction coverage pending. |
| D3 | PARTIAL | Hierarchy, parameter validation, layout/router, clock debug and rotation implemented; final browser regression and additional clock workflow evidence pending. |
| D4 | CI_VERIFIED | Browser runs actual bench, navigates failed assertion to retained observation, selected trace and cursor tested. |
| D5 | PARTIAL | Both OS browser lanes and offline wheel passed; save/reopen keyboard regression added, accessibility/recovery breadth limited. |
| E1 | PARTIAL | Actual 720p/1080p contact sheets and shared glyphs; authored CPU routing improvement requires final artifact reinspection. |
| E2 | PARTIAL | SVG/PNG/waveforms/portrait actual outputs; full dense-diagram label completeness and print legibility not certified. |
| E3 | PARTIAL | Tracks, rational frame endpoints and seek tests; new rendered random-order seek regression pending CI. |
| E4 | CI_VERIFIED | FFmpeg actual output, audio, cancellation/resume, corrupt chunk regeneration and source/hash checks. |
| E5 | CI_VERIFIED | Seven editable example projects, gate/counter/CPU videos and scene-bundle round trip. |
| F1 | CI_VERIFIED | Adversarial and reference regressions, transactional failure, input/storage safety. |
| F2 | PARTIAL | Three injected semantic mutants killed; wider rename/flatten metamorphic breadth remains. |
| F3 | CI_VERIFIED | All four exact-SHA lanes; Ruff, strict logic typing, constraints, browser, offline wheel. Reverification needed after final patch. |
| F4 | CI_VERIFIED | Measured 1k/10k kernel, 500-component geometry, indexed long trace; no unmeasured browser-latency claim. |
| F5 | BLOCKED | Draft PR, tutorial, release notes, artifact hashes; owner license selection and residual gates required before release. |

G1–G5, H1–H5, I1–I5, J1–J5, K1–K5, L1–L5: PLANNED, not started. No merge or release authorization inferred. Full historical repair trail: [closure campaign](../development/closure-campaign.md). Empirical tests are not formal equivalence proofs.
