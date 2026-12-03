# AetherCircuit — future development
**Baseline disposition:** A–F foundational laboratory consolidated at dac23f0, verified candidate ab59b9c. G–L and fork-based Kokoro consolidated at `674ee2b`, whose tree equals exact verified candidate `a1f19e1`: [109 tests and four integration lanes](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47131023691), [two real Kokoro voice lanes](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47131008178). This note is a roadmap, not a release certificate. Original Master Implementation Handoff sections 8–10 remain the authoritative acceptance contract.

## What is already covered
The basic local-first digital electronics laboratory is implemented: editable hierarchical schematics, four-state event-driven simulation, arithmetic and sequential components, RAM/ROM, deterministic traces, testbenches, waveform viewer, original CPU8, revisioned workspace, visual exports and CPU-rendered video. A–F engineering evidence includes 70 tests per lane, Windows/Ubuntu and Python 3.11/3.13, independently checked assets and real browser workflows. F5 license selected by owner delegation: Apache-2.0. A formal release/tag has not been authorized; broad accessibility certification and crash-atomic multi-file publication are not claimed.

The expanded laboratory already includes bounded Boolean analysis, structural HDL, separate MNA analog solver, sampled mixed bridge, editable AC-8v2/AC-16v1 circuits, cycle-level pipeline/cache, offline curricula, story editor and media, packed simulation and parallel experiments. The 410a906 integrated baseline passed 108 tests per lane. Current optional Kokoro source is the owner fork pinned at 3596b26764286a7de9d90c363e988d50578918e5, CPU only, with upstream checksum-pinned assets and explicit acquisition. Earlier 47127291385 failed in the verification script; corrected exact-head 47131008178 passed on both OS, including actual speech, synchronized 240-frame MP4, decode, provenance and cache checks. Do not equate earlier green runs with the latest revision.

## Priority 1 — usability and integration closure
| Gate | Next deliverable | Acceptance |
|---|---|---|
| H3 | Version-specific Logisim gate/hierarchy library, layout/rotation/wire mapping, explicit unsupported constructs | Real Logisim import/export fixtures; preserve electrical graph and geometry; independent simulator comparison; license provenance |
| I5 | Graphical analog and mixed-signal editor, editable component/port mapping, reset/replay, plots | Actual browser create/edit/seek/save/reopen and independent RC crossing/hysteresis/unknown/loop rejection tests |
| K1/K3 | Richer timeline manipulation, scene transitions, typography, readable complete lessons | Trace-invariant editing and actual inspected long-form landscape/portrait exports, not just one-second fixtures |
| K2 | Optional shared offline voice assets, robust narration+video naming, measured alignment, voice selection UI | Exact fork provenance; real two-voice CPU tests on Windows/Linux, valid audio/SRT, bounded timing and no truncation; no automatic downloads |
| K4 | Native consumer adapter for AetherRendering or AetherMotionStudio first | Execute import/render in an actual consumer with hash parity; versioned fixtures and licenses. No other repository changes without approval |
| K5 | Failed-item batch recovery and robust transactional artifact publication | Inject interrupted/failed output, resume selectively, no overwrite or stale manifest; distinguish power-loss guarantees |

## Priority 2 — computational laboratory expansion
| Gate | Next deliverable | Acceptance |
|---|---|---|
| G | Larger Boolean/SAT backend with explicit supported semantics and proof/counterexample verification; timing/fault tools broadened only with defined models | Independent exhaustive small oracle, witness replay, resource UNKNOWN, no solver-timeout-as-proof |
| J3 | Optional editable pipelined circuit beyond existing educational cycle model | Actual graph-based valid/stall/forward/flush control, ordered retirement vs independent interpreter including memory stalls, no speculative side effects |
| J5 | Full lesson library and debugger UX | Deterministic rubrics, wrong-answer rejection, accessible actual diagrams and media |
| L1/L2 | Wider representative benchmarks and adversarial packed trace differential | Cold/warm data, realistic graph sizes and memory, deterministic output hashes; no universal speedup claim |
| L3 | Incremental subtree compilation keyed by semantic dependencies | Cold/warm equivalence, edits invalidate affected ancestors/dependencies, deterministic parallel results and cancel cleanup |
| L4 | Optional real GPU validation | CPU/GPU bit parity and transfer-inclusive throughput on real hardware; remain BLOCKED without hardware, no mandatory GPU |
| L5 | Authenticated independent-job network mode and typed extension registry | User-configured trust, TLS where appropriate, bounded execution, explicit capabilities, extension compatibility and worker parity |

## Priority 3 — research-grade extensions (proposed, not required for basic version)
Optional independent ngspice comparison for supported models, adaptive integration and more nonlinear components with numerical convergence evidence; larger architectures and cache hierarchy; schematic accessibility, export polish and external HDL compatibility; optional shared model asset distribution with verified redistribution rights. These are separate incremental campaigns, not reasons to replace the reference simulator or defer use of the current foundational laboratory.

## Development and release discipline
Keep core-code-first, local-first, CPU-capable operation; preserve A–F contracts, exact four-state scheduling and original CPU8. Existing eSpeak and WAV documents must still work. Do not introduce a second authority for digital state. No project-controlled code execution or mandatory downloads. Every new gate needs an independent oracle or real tool/browser/media evidence. Run scoped tests during implementation, exact-head full integration and affected optional lanes before consolidation; check merged tree identity and distinguish merge from release. Preserve full history. Apache-2.0 applies to original project work; do not infer a new license, tag, publication or deployment authorization. See [A–F closure](closure-campaign.md), [G–L ledger](expansion-g-l.md), [Kokoro journal](kokoro-voice.md), [current PR evidence](https://github.com/SaridakisStamatisChristos/AetherCircuit/pull/2).
