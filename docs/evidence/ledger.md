# Evidence ledger — final v1 engineering candidate

Exact verified predecessor: `529a1cd6ec667d5f7be2d0cab5b8faa6247bef1c`, [full 47101928399](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47101928399), all four OS/Python lanes passed. 69 unit tests per lane, real Chromium, media, offline packaging, mutation gates and benchmark artifacts. [Scoped 47101919756](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47101919756) passed. This final documentation/render patch adds a component-label separation regression; the new revision requires exact-head integration, recorded in PR #1. Evidence is not inherited across changed surfaces without revalidation.

| Stage | Status on predecessor | Acceptance evidence / scope |
|---|---|---|
| A1 | CI_VERIFIED | Strict schema, registry, doctor, malformed input, installed offline wheel. |
| A2 | CI_VERIFIED | Independent tuple, resolution permutations, 4096-bit differential vectors. |
| A3 | CI_VERIFIED | Hierarchy state, external port slots, reorder/rename/flatten exact trace. |
| A4 | CI_VERIFIED | Transport, initialization, simultaneous inputs, oscillation, clock-step after debug delta. |
| A5 | CI_VERIFIED | Independent DAG, atomic delta publication, sparse time, cancellation/resource and indexed trace. |
| B1 | CI_VERIFIED | Every registered component covered by catalog, source, gate/bus/codec, arithmetic, state or memory references; shared symbols, documented contracts. |
| B2 | CI_VERIFIED | Independent integer arithmetic, flags, shifts, wide vectors, unknown input. |
| B3 | CI_VERIFIED | State reference, rising/falling edge, resets, enables and rollover. |
| B4 | CI_VERIFIED | Independent RAM scoreboard, ROM immutability, cap and uncertainty checks. |
| B5 | CI_VERIFIED | Real editable CPU8 graph, interpreter retirements, seeded programs and generic guard. |
| C1 | CI_VERIFIED | Good/bad masked assertions, exact structured CLI diagnostics. |
| C2 | CI_VERIFIED | Truth tables, dependency/cone diagnostics and cap cases. |
| C3 | CI_VERIFIED | Trace indexing, independent VCD parse, selected CSV/JSON and browser download. |
| C4 | CI_VERIFIED | Canonical save/load, digests, migration, bundle validation, stale-edit and failure. |
| C5 | CI_VERIFIED | SDK/CLI, offline installed examples, measured benchmarks. |
| D1 | CI_VERIFIED | Loopback/token/origin, immutable revisions, export worker and real Chromium. |
| D2 | CI_VERIFIED | Browser construction, rectangle/multi-move/rotate/undo, explicit join cancel/accept, real geometric crossing counterexample. |
| D3 | CI_VERIFIED | Router, hierarchy context, width error, clock-step/regression and stable kernel observations. |
| D4 | CI_VERIFIED | Bench, failed assertion navigation, selected trace download, cursor and waveform. |
| D5 | CI_VERIFIED | Save/reopen, keyboard focus, offline assets, recovery tests and both OS launch. Broader accessibility certification not claimed. |
| E1 | CI_VERIFIED (exercised fixtures) | Actual 720/1080 PNG and SVG, symbols, zero distinct-net route overlaps for authored CPU; label-spacing defect fixed and verified at ab59b9c; actual visuals rechecked in subsequent integration. |
| E2 | CI_VERIFIED (exercised atlas) | CPU print atlas, all 45 components/51 nets/146 pin mappings, 5 detail/8 register sheets, portrait safe area; final render patch verified; Overview may omit crowded labels; full atlas inventory is authoritative. |
| E3 | CI_VERIFIED | Tracks, rational first/last frame and rendered random-seek independence. |
| E4 | CI_VERIFIED | Eight real MP4s, audio, cancellation/resume, corrupt chunk regeneration, final MP4/SRT marker and injected I/O rollback. No multi-file crash atomicity promise. |
| E5 | CI_VERIFIED | Seven editable examples, gate/counter/CPU videos, scene archive and print atlas. |
| F1 | CI_VERIFIED | Adversarial regressions, transaction failures, input/storage safety. |
| F2 | CI_VERIFIED | Three semantic mutants and wider rename/flatten/reorder differential traces. |
| F3 | CI_VERIFIED | Four lanes, correctness Ruff, strict typed logic core, constraints, browser, offline wheel. Full-repository strict typing is not claimed. |
| F4 | CI_VERIFIED | Measured kernel, geometry and long trace; browser workflow; no universal speed/RSS claim. |
| F5 | PARTIAL (formal release only) | Documentation, real graphics, tutorials, API/contracts, verified packaging and checksums; owner delegated Apache-2.0 selection, license/notice added. No formal release/tag requested. |

A–F consolidated at dac23f0, verified candidate ab59b9c with 70 tests per lane. G–L and pinned-fork Kokoro merged at `674ee2b` (tree equals `a1f19e1`), with [109 tests and 4/4 integration lanes](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47131023691), [2/2 real voice lanes](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47131008178), and scoped core pass. See [expansion contract and evidence](../development/expansion-g-l.md) and [PR #2](https://github.com/SaridakisStamatisChristos/AetherCircuit/pull/2) for supported scope and residual gates. The release is not published. See [final closure journal](../development/final-closure.md) and [PR #1](https://github.com/SaridakisStamatisChristos/AetherCircuit/pull/1) for current exact-head evidence and residual limits. Empirical tests are not formal certification.
