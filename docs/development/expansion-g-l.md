# Expansion contract and execution ledger (R7)

Baseline: main `dac23f0d8fcdd908f3f7e553f54ed489bdc3d55b`, same tree as the verified A–F candidate. Original AetherCircuit Master Implementation Handoff, section 8, is authoritative. New work is on feature/expansion-g-l; no merge or release authorization inferred. Separate analog schema, optional external tools and accelerator capability detection; no runtime network dependency for v1. Scope tests on pushes, full original matrix at integration.

| Stage | Contract / required evidence | State |
|---|---|---|
| G1 | Safe Boolean grammar, editable graph, exact bounded SOP/POS, independent minimal cover | SCOPED_PASS |
| G2 | Exhaustive two-state miter, explicit maps, replayed difference, UNKNOWN on cap | SCOPED_PASS |
| G3 | Bounded reset/clock exploration, safety/response, witness replay, known subset | SCOPED_PASS |
| G4 | DAG path sums, predecessor paths, explicit domains, no fabricated slack | SCOPED_PASS |
| G5 | Immutable modeled faults, exact baseline comparison, coverage/CSV/waveforms | SCOPED_PASS |
| H1 | Structural Verilog subset import, location diagnostics and independent tool comparison | SCOPED_PASS |
| H2 | Structural export, known-state benches and independent external compare | SCOPED_PASS |
| H3 | Named Logisim subset with format/license evidence or neutral adapter partial | PARTIAL |
| H4 | Neutral netlist, DOT, source maps, diff and offline editor | INTEGRATION_PENDING |
| H5 | Isolated optional tool adapter, real execution and cleanup | SCOPED_PASS |
| I1 | Separate analog schema, DC MNA, residual/conditioning | SCOPED_PASS |
| I2 | BE transient RLC and analytic convergence | SCOPED_PASS |
| I3 | Complex AC MNA, Bode output and independent formulas | SCOPED_PASS |
| I4 | Diode Newton damping/residual and independent root oracle | SCOPED_PASS |
| I5 | Explicit sampled digital/analog bridge, hysteresis, loop rejection, studio | PARTIAL |
| J1 | Versioned richer CPU8 ISA and bounded assembler; original ISA retained | SCOPED_PASS |
| J2 | Editable 16-bit hierarchical multicycle CPU, interpreter retirements | SCOPED_PASS |
| J3 | Pipeline hazards/flush/drain, differential retirement | SCOPED_PASS |
| J4 | Cache policies, trace and integrated mode, independent scoreboard | SCOPED_PASS |
| J5 | Guided curriculum, challenges, debug and real videos | INTEGRATION_PENDING |
| K1 | Multi-scene presentation editor/seek and invariant electrical graph | INTEGRATION_PENDING |
| K2 | Offline local voice optional; real audio mixing, timing and missing-model error | PARTIAL |
| K3 | Eight trace-driven templates, both orientations, inspected videos | INTEGRATION_PENDING |
| K4 | Versioned bundles and verified real consumer or explicit unverified | PARTIAL |
| K5 | Declarative batch publishing, resume, provenance and no overwrite | INTEGRATION_PENDING |
| L1 | Pinned representative workloads and profiling | INTEGRATION_PENDING |
| L2 | Optional packed logic accelerator and measured differential parity | INTEGRATION_PENDING |
| L3 | Digest cache and independent process sweeps, deterministic ordering | PARTIAL |
| L4 | Optional accelerator, real hardware parity or blocked validation | BLOCKED |
| L5 | Trusted extension SDK and authenticated independent-job adapter | PARTIAL |

G assumptions: use exhaustive bounded finite enumeration, no SAT proof claim. G2 supports explicit zero-delay known two-state subset and checks an independently implemented integer vector encoding against settled production simulator output. G3 uses direct scalar reset and clock switches, rising-edge dff/register/counter subset, zero delays and exhaustive fixed-depth sequences; response obligations beyond horizon remain undecided. G4 ideal setup/hold zero, nonphysical logical delays, external inputs unconstrained unless explicitly modeled in future. No change to v1 circuit schema required by G; analysis contracts separate. G–L remain independently gated, and unavailable external tools/hardware cannot count as pass.

G5: explicit frozen per-run fault configuration, resolved net bit stuck-at/flip and whole-run component delay override; transient markers re-resolve both endpoints without changing raw driver ownership. Baseline hashes unchanged in no-fault mode. Compare settled transition boundaries and horizon; timeout/invalid separate from denominator. G CLI accepts versioned JSON jobs with safe relative project paths. Acceptance tests enumerate all 256 three-input Boolean functions against independent cover DP, replay miter and bounded counterexamples, check timing paths and count faults independently. Integration evidence pending.

G scoped exact head 0d0f4ad2fc255bc2cd51fd7820a62c4dc4390fc0 run 47114208912: 77 tests passed. H design: strict ANSI structural Verilog subset (scalar primitive instances, explicit vector continuous bitwise expressions, named complete hierarchy maps); no behavioral constructs, directives, signedness coercion, or raw user HDL execution. Export generated names plus explicit port map, known settled-state comparison only. H5 Linux optional Icarus process uses fixed regenerated source and testbench, confined temporary workdir, CPU/address-space/file caps, timeout/cancel and process-group cleanup; no mandatory tool dependency. H3 compatibility requires separate tested format adapter; GPL upstream inspected but no source vendoring. Neutral interchange is lossless v1 wrapper with digest and DOT.

H3: implemented narrow hand-authored flat pin-and-wire XML subset for Logisim Evolution 5.0.0/classic 2.7.1, strict known width and explicit endpoint connectivity; no DTD/entities or external libraries; no copying GPL code. Sources consulted: https://github.com/logisim-evolution/logisim-evolution/blob/main/src/main/java/com/cburch/logisim/file/XmlWriter.java and https://github.com/logisim-evolution/logisim-evolution/blob/main/src/main/resources/doc/en/html/libs/wiring/pin.html and upstream license https://github.com/logisim-evolution/logisim-evolution. Original wire geometry cannot be preserved by v1 boundary-pin layout, so CLI requires explicit layout-loss acknowledgement. General gates, hierarchy and independent Logisim comparison remain PARTIAL. H1/H2/H5 real Icarus comparison uses regenerated constrained source, with external-tool lane requiring actual installed executable. H4 CLI neutral, DOT, source map and diff implemented; HDL browser workflow still pending.

Scoped H 47115341221: 81 tests passed, one failed because neutral canonical serialization normalizes semantically unordered lists. Repair the acceptance test to compare canonical bytes, project identity, unchanged layout and all input rows against independent XOR reference. Do not require raw incidental list order. H4 browser import/export and expression-to-editable-graph with undo now connected to revisioned API; no JS simulator. Full browser gate pending.

H scoped 47115569004 passed all 82 tests at 2ddc058064860fbdd624e88049bbbec26357e560. Optional external lane 47115341369 on 9eab21b passed with Icarus Verilog 12.0, 8+64 exhaustive known-state rows and timeout/cancel cleanup. H3 partial by explicit layout-loss and component scope; external Icarus comparison covers supported HDL only, not Logisim. I1–I5 numerical core added as separate versioned schema and optional pinned NumPy 2.2.6, no digital dependency. Sign convention p→n; MNA reference ground, no artificial shunt, backward Euler and consistent explicit initial C voltage/L current, linear AC, DC Shockley damped Newton, macro-step digital settle/hold/analog advance/next boundary sample. Analytic reference and independent bisection/BE recurrences in tests. No SPICE equivalence or physical safety claims. Analog studio/diagram library remains follow-up; numerical and OS evidence pending.

I scoped exact head 66c88b20af0685a74361742c58fcbec8a7dd64eb run 47116303911: 88 tests passed, including analytic DC/RC/RL/AC/RLC references, diode bisection and mixed-signal recurrence. Add actual analog schematic/plot library and independent JSON schema, revision-preserving browser panel and headless visual artifact generation. Analog graph uses repeated explicit node labels, not geometric connectivity; editable analog text separate from digital graph. J remains next.

J1/J2: independent versioned AC-8v2 / AC-16v1 ISA. Instruction width word+8, 4-bit opcode, 2-bit ra/rb and immediate; byte-addressed 256-word ROM/data RAM, separate 256-word stack with 9-bit pointer, four 8/16-bit registers, Z flag, explicit fetch/execute phase and retirement. Original CPU8 unchanged. Circuit generated entirely from existing primitives and hierarchy (main/core/regfile); kernel guard only observes control and rejects unknown/invalid fetch/stack state. Reset clears architectural registers/PC/SP/Z/halt/phase and preserves RAM. Two-pass bounded assembler and independent interpreter tests. J3–J5 remain separate. Exact scoped verification pending.

J1/J2 scoped 47117365301 at c992d2acf5db4f11b62c54311e85328f1738007f: 92 tests PASS, both actual graph CPU word widths compared to separate interpreter, original CPU8 tests unchanged. J3 independent three-stage educational cycle model (F/X/R, valid bits, ordered retirement, forwarding, load-use stall, branch/halt flush, memory latency); gate-level pipelined circuit not supplied and should not be claimed. J4 common cache engine (LRU/FIFO, write-through/back, write-allocate, explicit simulated latency, dirty flush/reset), integrated into cycle model. J5 fixed lesson rubrics, wrong-answer rejection and retirement debugger; media/curriculum breadth pending final evidence.


J3–J5 scoped 47117915826: 96 tests passed. K scoped 47119113052: 100 passed. L scoped 47119697046: 105 passed, including packed differential, cache/process order, trusted adapter and authenticated loopback endpoint. K1–K5 integrated evidence now includes actual multi-scene edit/seek/save/reopen, both aspect ratios, batch resume, checked archive and PCM mixing. External Aether consumers not yet verified (K4). Voice executable optional, supplied WAV exercised; real eSpeak evidence pending. L2 reference remains default; paired performance evidence pending. L3 full-design invalidation only (no subtree incremental reuse); L4 GPU device validation unavailable; L5 explicit trusted versioned combinational adapter and authenticated loopback service, no remote TLS deployment. I5 bridge is headless; analog studio is separate text-based editor, no graphical mixed editor. J3 is a cycle model, not gate-level. No promotion from scoped to exact integration pass until observed.

## Consolidated acceptance (2026-12-03)
The final candidate a1f19e103981a73f838c86d3211ed76d35da4096 passed scoped core (109 tests, 47131008234), full integration 47131023691 (four OS/Python lanes), and optional real Kokoro voice 47131008178 (Windows/Ubuntu, pinned owner fork, cache and narrated MP4). Merged commit 674ee2b3e06cb1abd7264f59e2e29e9036f08296 has the identical tested tree d266eb4993e30d85e8fa5bd3b9307f4550b04ff4. Earlier pending labels above are historical; exact disposition is recorded in [PR #2](https://github.com/SaridakisStamatisChristos/AetherCircuit/pull/2). H3, I5, K4, L3, L5 remain partial; L4 hardware validation blocked. J3 is an educational cycle model, not a gate-level pipeline. K2 real Kokoro acceptance now passes. No general SAT, SPICE, physical timing, GPU or security certification. Owner delegated Apache-2.0 license selection; no formal release tag authorized. [Future development](FUTURE_DEVELOPMENT.md).
