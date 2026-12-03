# AetherCircuit
**Digital electronics · logic simulation · computer architecture · educational visualization**

A local-first CPU-based digital laboratory, currently an implementation candidate. It is not a SPICE, physical timing-signoff or HDL simulator. A–F acceptance remains evidence-gated; G–L have not been started.

```mermaid
flowchart LR
  A[Editable JSON / SDK / browser] --> B[Strict validation]
  B --> C[Hierarchy and net compiler]
  C --> D[Four-state event kernel]
  D --> E[Exact tick/delta trace]
  E --> F[Waveform / VCD / CSV]
  B --> G[Shared vector scene]
  E --> G
  G --> H[SVG / PNG / FFmpeg MP4]
```

## Actual generated schematic

![Half-adder generated from the real four-state simulation and shared renderer](docs/assets/half-adder.svg)

Generated from the editable half-adder truth bench at its final settled tick (1280×720). This compact SVG preserves the actual renderer geometry, not an illustrative mock-up. See the [verified integration artifacts](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47101928399) for real Chromium dark/light screenshots, CPU overview, detail atlas, waveform diagrams and videos.

## Run locally

**Ubuntu**: `bash scripts/install.sh` then `.venv/bin/aethercircuit studio --workspace workspace`

**Windows PowerShell**: `powershell -ExecutionPolicy Bypass -File scripts/install.ps1` then `.\.venv\Scripts\aethercircuit.exe studio --workspace workspace`

Open **http://127.0.0.1:8765/** in your browser. The service binds to loopback only. FFmpeg and ffprobe are needed for video, not simulation. Python 3.11+ and Pillow are the runtime requirements. No paid API, account, GPU, Blender or runtime network dependency.

## Actual editable experiments

| Example | What it demonstrates |
|---|---|
| [Half adder](examples/arithmetic/half-adder.acircuit.json) | XOR sum and AND carry |
| [Four-state contention](examples/gates/four-state.acircuit.json) | Z, 0, X, 1 via two tri-state drivers |
| [Counter](examples/sequential/counter.acircuit.json) | Clocked modulo-16 register and rollover |
| [4-bit adder](examples/arithmetic/adder4.acircuit.json) | Bus-width arithmetic and carry |
| [Bus slicing](examples/gates/bus-join.acircuit.json) | Split and concatenate four-state vectors |
| [RAM lab](examples/sequential/ram-lab.acircuit.json) | Clocked write, read and unknown addresses |
| [CPU8](examples/cpu8/cpu8.acircuit.json) | Hierarchical accumulator CPU, editable ROM, RAM, control ROM, ALU and registers |

Select an editable experiment from the Examples menu, or copy a project into your workspace and open it. Use Select area, Rotate, Group, Auto-layout and Waypoint for schematic organization. Place components from the palette, click two pins to connect, drag nodes, inspect parameters, undo/redo edits, and run a testbench. Connection is defined by explicit logical nets, never by visual crossings. All simulation and assertion semantics execute in Python.

## Headless workflow

```bash
aethercircuit doctor
aethercircuit validate examples/arithmetic/half-adder.acircuit.json
aethercircuit test examples/arithmetic/half-adder.acircuit.json --bench truth
aethercircuit truth-table examples/arithmetic/half-adder.acircuit.json --inputs a,b --outputs sum_wire,carry_wire
aethercircuit simulate examples/sequential/counter.acircuit.json --bench count --until 62 --trace out/trace.json
aethercircuit waveform examples/cpu8/cpu8.acircuit.json --bench sum --format vcd --output out/cpu.vcd
aethercircuit export examples/cpu8/cpu8.acircuit.json --module core --format png --output out/cpu.png
aethercircuit render examples/sequential/counter.acircuit.json --presentation lesson --frames 48 --output out/counter.mp4
aethercircuit cpu8-run examples/cpu8/cpu8.acircuit.json
aethercircuit export examples/cpu8/cpu8.acircuit.json --module core --format atlas --theme textbook --width 1920 --height 1080 --output out/cpu8-atlas.zip
aethercircuit verify-video out/counter.mp4
```

Print atlas ZIPs contain vector overview and overlapping readable detail sheets, a complete connection register, machine-readable pin/net inventory, and hashes. Use these instead of forcing all dense CPU labels onto a single 1080p page. Media verification checks the final MP4 and any caption sidecar against the commit marker. Ordinary publication errors roll back; a power/process crash can interrupt a multi-file export, so verify before consuming it.

The shared simulator supervises CPU8 instruction boundaries; the independent interpreter lives in tests only. VCD preserves timestamps but does not encode delta cycles. CSV/JSON preserve delta metadata. Digital ticks are not physical propagation measurements.

## Evidence and contracts

[Current campaign ledger](docs/evidence/ledger.md) · [Core contracts](docs/contracts.md) · [Decisions](docs/development/decisions.md) · [JSON schema](schemas/project-v1.schema.json) · [CI runs](../../actions)

The integration workflow generates actual screenshots, rendered SVG/PNG, videos, trace files, mutation reports, measured benchmark JSON, an offline wheelhouse and SHA-256 checksums. Inspect the specific candidate SHA and required jobs before accepting any release. No fabricated visuals or performance claims.

Repository licensing: owner decision pending; no redistribution license has been assigned. See [third-party notices](THIRD_PARTY_NOTICES.md).

## Tutorials and release evidence
- [Studio and rendering tutorial](docs/tutorials/studio.md)
- [A–F closure journal](docs/development/closure-campaign.md)
- [Verified intermediate actual screenshots, diagrams and videos](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47090273548)
- [Candidate pull request with latest evidence](https://github.com/SaridakisStamatisChristos/AetherCircuit/pull/1)

The last link is the release acceptance checkpoint, not a claim that intermediate evidence certifies the current revision.

## G–L expansion

The expansion adds bounded Boolean and fault analysis, structural HDL, a separate optional numerical analog laboratory, two new editable teaching CPU architectures, a cycle-level pipeline/cache model, offline lesson production and opt-in packed simulation. See [expansion guide](docs/tutorials/expansion.md), [evidence ledger](docs/development/expansion-g-l.md), [PR #2 acceptance evidence](https://github.com/SaridakisStamatisChristos/AetherCircuit/pull/2) and [future development roadmap](docs/development/FUTURE_DEVELOPMENT.md). Restrictions are explicit: this is not a general HDL/SPICE solver, physical timing signoff tool, or certified GPU accelerator.
