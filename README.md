<div align="center">

<img src="docs/assets/hero.svg" width="100%" alt="AetherCircuit — circuits, computation and scientific storytelling">

**Design circuits. Explore computation. Animate what actually happens.**

[![License](https://img.shields.io/badge/license-Apache%202.0-0d9488)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)](pyproject.toml)
[![Verified tests](https://img.shields.io/badge/verified-109%20tests-22863a)](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47131023691)
[![CPU voice](https://img.shields.io/badge/Kokoro-offline%20CPU-7c3aed)](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47131008178)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-334155)](#quick-start)

[Quick start](#quick-start) · [Laboratories](#one-workbench-six-laboratories) · [Architecture](#architecture) · [Examples](#editable-experiments) · [Evidence](#engineering-evidence) · [Roadmap](docs/development/FUTURE_DEVELOPMENT.md)

</div>

AetherCircuit is a **local-first electronics and computer architecture workstation** for students, educators, developers and researchers. Build an editable schematic, exercise a deterministic four-state simulator, inspect exact traces, assemble a processor program, analyze an analog network or turn a running experiment into a narrated lesson — from one Python application.

The A–F foundational laboratory and G–L expansion are consolidated. The verified baseline (`a1f19e1`, merged as `674ee2b`) passed all seven CI jobs, including real local Kokoro speech synthesis. The package is currently `0.1.0`; no formal release tag or production certification is claimed.

## Studio

![Actual Chromium capture of the AetherCircuit dark studio, with half-adder circuit and waveform workspace](docs/assets/evidence/studio-dark.png)

<p align="center"><em>Actual browser verification capture, not a mock-up. Component palette, editable canvas, pin connections, inspector, waveform and testbench controls.</em></p>

<details>
<summary>Light theme — actual studio capture</summary>

![Actual light-theme Chromium studio](docs/assets/evidence/studio-light.png)

</details>

## One workbench, six laboratories

| Laboratory | Capabilities |
| --- | --- |
| **Digital electronics** | Four-state 0/1/X/Z logic, gates, arithmetic, buses, tri-state nets, registers, counters, RAM/ROM, hierarchy and exact tick/delta traces |
| **Circuit analysis** | Boolean expression synthesis, bounded exact SOP/POS, combinational miter, bounded safety/response checks, logical static timing, fault coverage |
| **Interchange** | Constrained structural Verilog, optional independent Icarus comparison, neutral netlists, DOT, source maps and a narrow Logisim pin/wire import subset |
| **Analog & mixed signal** | Separate SI MNA schema, DC, fixed-step RLC transient, complex AC response, DC diode Newton iteration, sampled digital/analog bridge |
| **Computer architecture** | Original CPU8, editable AC-8v2 and AC-16v1 circuits, assembler, retirements, debugger, educational pipeline and cache experiments |
| **Scientific storytelling** | Declarative scene timelines, camera/object tracks, waveforms, captions, offline speech, H.264 MP4, portrait/landscape templates and resumable lesson batches |

## Quick start

### Windows PowerShell

```powershell
git clone https://github.com/SaridakisStamatisChristos/AetherCircuit.git
cd AetherCircuit
powershell -ExecutionPolicy Bypass -File scripts/install.ps1
.\.venv\Scripts\aethercircuit.exe studio --workspace workspace
```

### Ubuntu / Linux

```bash
git clone https://github.com/SaridakisStamatisChristos/AetherCircuit.git
cd AetherCircuit
bash scripts/install.sh
.venv/bin/aethercircuit studio --workspace workspace
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/) in your browser. The studio binds to loopback. Python 3.11+ and Pillow are the core requirements; FFmpeg/ffprobe are needed for videos, not simulation. Use the project's virtual environment for subsequent CLI commands.

<details>
<summary>Optional analog and Kokoro installation</summary>

```bash
python -m pip install ".[analog,kokoro]" -c constraints.txt
aethercircuit kokoro-setup
aethercircuit voice-info
```

The Kokoro optional extra requires Git for initial installation from the [Aether-owned fork](https://github.com/SaridakisStamatisChristos/kokoro-onnx), pinned to `3596b26764286a7de9d90c363e988d50578918e5`. Explicit model setup validates both upstream asset SHA-256 values. Set `KOKORO_MODEL_DIR` to an existing compatible AetherMotionStudio model directory to reuse the weights. After setup synthesis is local and CPU-only. No required model download for core operation; older eSpeak and supplied-WAV documents remain supported.

</details>

## Digital circuit design

<table>
<tr>
<td width="50%"><img src="docs/assets/evidence/half-adder-demo.png" alt="Rendered half-adder with XOR and AND gates"><br><strong>Half adder</strong><br>Real settled logic, shared renderer.</td>
<td width="50%"><img src="docs/assets/evidence/four-state-contact-1080.png" alt="Four-state contention contact sheet"><br><strong>Four-state contention</strong><br>Observe explicit 0, 1, X and Z.</td>
</tr>
<tr>
<td><img src="docs/assets/evidence/adder4.png" alt="Four-bit arithmetic circuit"><br><strong>Bus arithmetic</strong><br>Width-aware logic and carries.</td>
<td><img src="docs/assets/evidence/counter-waveform.png" alt="Counter timing waveform"><br><strong>Clocked state</strong><br>Exact sampled traces and rollover.</td>
</tr>
</table>

Select an example, drag and rotate components, connect pins, group nodes, auto-layout, edit waypoints, inspect parameters, undo/redo and run testbenches. Connections are defined by explicit logical nets, never by visual wire crossings. All digital simulation and assertions execute in the Python core.

```bash
aethercircuit test examples/arithmetic/half-adder.acircuit.json --bench truth
aethercircuit truth-table examples/arithmetic/half-adder.acircuit.json --inputs a,b --outputs sum_wire,carry_wire
aethercircuit analyze examples/analysis/expression.json --output carry.acircuit.json
aethercircuit interchange import-verilog examples/hdl/carry.v --output carry-hdl.acircuit.json
aethercircuit interchange compare-icarus carry-hdl.acircuit.json
```

## Computer architecture laboratory

![Actual CPU8 detail atlas preview](docs/assets/evidence/cpu8-detail-preview.png)

![Actual CPU8 waveform](docs/assets/evidence/cpu8-waveform.png)

The three editable teaching CPU architectures use real circuit primitives and hierarchy. The original CPU8 remains unchanged as a compatibility fixture; the extended AC-8v2 / AC-16v1 add four registers, 16 opcodes, fetch/execute microstate, data RAM, stack and subroutines. Independent interpreter tests compare actual graph retirements. The separate pipeline/cache laboratory models hazards, forwarding, stalls, flushes and simulated memory cycles; it is **not a gate-level pipelined circuit**.

```bash
aethercircuit cpu8-run examples/cpu8/cpu8.acircuit.json
aethercircuit assemble examples/architecture/stack-call.asm --width 16 --output cpu16.acircuit.json
aethercircuit cpu-run cpu16.acircuit.json
aethercircuit cpu-debug cpu16.acircuit.json --watch r0
aethercircuit pipeline examples/architecture/pipeline-hazard.asm --cache examples/architecture/cache-config.json
aethercircuit curriculum examples/curriculum.json
```

Dense designs can export a vector overview, tiled detail sheets, complete connection registers, machine-readable pin/net inventory and SHA-256 manifest rather than crowding every label onto a single page.

## Analog laboratory

<p align="center"><img src="docs/assets/evidence/i-rc-schematic.png" alt="Actual net-labeled RC schematic" width="90%"></p>

<table>
<tr>
<td width="50%"><img src="docs/assets/evidence/i-transient.png" alt="RC capacitor voltage versus time"><br><strong>Transient response</strong><br>Fixed-step backward Euler.</td>
<td width="50%"><img src="docs/assets/evidence/i-bode.png" alt="RC low-pass Bode magnitude response"><br><strong>AC frequency response</strong><br>Complex MNA and 20 log10 amplitude ratio.</td>
</tr>
</table>

```bash
aethercircuit analog examples/analog/rc-transient.json --output rc.json --plot rc.svg --signal out
aethercircuit analog examples/analog/rc-ac.json --plot bode.svg --quantity db
```

The independent numerical tests include DC superposition, singular/inconsistent circuits, RC/RL refinement, RLC energy decay, complex transfer functions and diode root comparison. The mixed-signal bridge uses explicit sampled macro-steps and threshold hysteresis. Analog layouts use labeled terminals; graphical mixed-signal authoring remains future work. This is an educational numerical model, **not SPICE compatibility or physical electrical signoff**.

## Educational media and offline narration

![Actual eight-template portrait contact sheet](docs/assets/evidence/k-portrait-contact.png)

<details>
<summary>Eight-template landscape gallery</summary>

![Actual eight-template landscape contact sheet](docs/assets/evidence/k-landscape-contact.png)

</details>

Create scenes from real circuit traces, combine camera motion, timed callouts, masks, waveforms and subtitles. Eight editable templates cover gates, bus splitting, half-adders, ripple carry, flip-flops, memory, CPU datapaths and pipeline hazards. The contact sheets show actual short engineering fixtures rather than finished full-length courses.

```bash
aethercircuit story narrate examples/stories/kokoro-narration.json --root examples --output narration.wav
aethercircuit story render examples/stories/kokoro-lesson.story.json --root examples --audio narration.wav --output lesson.mp4
aethercircuit verify-video lesson.mp4
aethercircuit story batch examples/story-batch.json --root examples --output lessons
aethercircuit story batch examples/story-batch.json --root examples --output lessons --resume
```

Kokoro voice selection supports English US/UK voices and speaking speed, measured segment duration, a bounded phrase cache and source provenance. eSpeak and local PCM WAV remain alternatives. Use different basenames for the audio and video because each publishes a subtitle sidecar. Actual neural voice/video acceptance: [both OS lanes and downloadable artifacts](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47131008178).

## Architecture

```mermaid
flowchart TD
    UI["Browser studio · CLI · Python SDK"] --> V["Strict declarative validation"]
    V --> C["Hierarchy + net compiler"]
    C --> S["Canonical four-state event kernel"]
    C --> A["Bounded Boolean / timing analysis"]
    S --> T["Exact tick / delta trace"]
    V --> M["Separate numerical analog MNA"]
    S <-->|"Explicit sampled bridge"| M
    T --> W["Waveform · JSON · CSV · VCD"]
    T --> R["Shared scene renderer"]
    V --> R
    R --> P["SVG · PNG · atlas · story timeline"]
    M --> B["DC · transient · AC results"]
    B --> P
    P --> F["FFmpeg CPU video"]
    N["Optional Kokoro / eSpeak / WAV"] --> F
    T --> E["Independent experiment reports"]
```

One canonical digital state authority; no JavaScript simulation duplicate. The optional packed backend changes gate/resolver evaluation, not event scheduling. The analog solver and cycle-level pipeline have separately declared mathematical models. Independent processes handle experiment sweeps; user projects cannot import executable plugins or launch commands.

## Engineering evidence

![Measured compile/simulation and packed-gate timing charts from the verified Ubuntu run](docs/assets/evidence/performance.svg)

| Verified workload | Observed result |
| --- | ---: |
| 1,000 gates — median compilation | 25.24 ms |
| 1,000 gates — median simulation | 28.71 ms |
| 10,000 gates — median compilation | 280.84 ms |
| 10,000 gates — median simulation | 356.07 ms |
| 500-component geometry | 85.87 ms · 0 diagnostics |
| Indexed 1,001-transition window, 200,002 stored transitions | 32.29 µs |
| 10k-gate peak Python allocations | 37.38 MB (not RSS) |

Source: exact candidate `a1f19e1`, Ubuntu 24.04, Python 3.11.18, shared 4-CPU x86-64 runner, about 16.46 GB reported physical RAM. Three repetitions for compile/sim and packed-gate benchmark. The packed first pass and warm-cache median are distinct; warm timing is **not** a whole-simulator speedup. See [raw baseline measurements](docs/assets/evidence/benchmark.json), [paired packed/reference data](docs/assets/evidence/expansion-benchmark.json) and [asset provenance](docs/assets/evidence/provenance.json).

| Gate | Exact verified evidence |
| --- | --- |
| Core | 109 tests; independent oracles, four-state/CPU/numerical and failure regressions |
| Integration | 4/4 Windows/Ubuntu × Python 3.11/3.13; Chromium, offline wheelhouse, render and mutation checks |
| Real HDL comparison | Icarus Verilog 12.0, 72/72 known-state rows on supported fixtures |
| Kokoro | 2/2 Windows/Ubuntu, fork provenance, two voices, real audio and 240-frame video |
| Media | 25 MP4s in integration evidence; 8 templates × 2 orientations, plus other demos |
| Integrity | 166/166 file checksums independently verified in selected Ubuntu artifact |

[Full integration](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47131023691) · [Kokoro](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47131008178) · [Icarus](https://github.com/SaridakisStamatisChristos/AetherCircuit/actions/runs/47115341369) · [Merged PR #2](https://github.com/SaridakisStamatisChristos/AetherCircuit/pull/2) · [Evidence ledger](docs/evidence/ledger.md)

## Editable experiments

| Open the fixture | Explore |
| --- | --- |
| [Half adder](examples/arithmetic/half-adder.acircuit.json) | XOR sum and AND carry |
| [4-bit adder](examples/arithmetic/adder4.acircuit.json) | Bus-width arithmetic |
| [Four-state contention](examples/gates/four-state.acircuit.json) | Multiple tri-state drivers |
| [Bus slicing](examples/gates/bus-join.acircuit.json) | Split and concatenate vectors |
| [Counter](examples/sequential/counter.acircuit.json) | Clocked modulo-16 rollover |
| [RAM](examples/sequential/ram-lab.acircuit.json) | Reads, writes and unknown addresses |
| [Original CPU8](examples/cpu8/cpu8.acircuit.json) | Editable accumulator machine |
| [Assembly](examples/architecture/stack-call.asm) | Subroutines, stack and memory |
| [Analog RC](examples/analog/rc.analog.json) | MNA, transient and low-pass response |
| [Lessons](examples/story-batch.json) | Eight trace-backed video templates |

## Headless reference

```bash
aethercircuit doctor
aethercircuit validate examples/arithmetic/half-adder.acircuit.json
aethercircuit simulate examples/sequential/counter.acircuit.json --bench count --until 62 --trace out/trace.json
aethercircuit waveform examples/cpu8/cpu8.acircuit.json --bench sum --format vcd --output out/cpu.vcd
aethercircuit export examples/cpu8/cpu8.acircuit.json --module core --format png --output out/cpu.png
aethercircuit export examples/cpu8/cpu8.acircuit.json --module core --format atlas --theme textbook --width 1920 --height 1080 --output out/cpu8-atlas.zip
aethercircuit render examples/sequential/counter.acircuit.json --presentation lesson --frames 48 --output out/counter.mp4
aethercircuit gpu-info
```

VCD preserves timestamps but not delta cycles; JSON and CSV preserve delta metadata. Digital ticks are not physical propagation measurements. Media publication uses a verifiable commit marker; ordinary errors roll back, but multi-file crash atomicity is not promised.

## Documentation and future work

- [Studio and rendering tutorial](docs/tutorials/studio.md)
- [Expansion laboratory guide](docs/tutorials/expansion.md)
- [Core contracts](docs/contracts.md) · [Architecture decisions](docs/development/decisions.md)
- [Digital schema](schemas/project-v1.schema.json) · [Analog schema](schemas/analog-v1.schema.json)
- [A–F closure journal](docs/development/closure-campaign.md) · [G–L evidence ledger](docs/development/expansion-g-l.md)
- [Kokoro verification journal](docs/development/kokoro-voice.md)
- [Future development roadmap](docs/development/FUTURE_DEVELOPMENT.md)

Remaining research work is explicit: broader Logisim import, graphical mixed-signal editing, native downstream Aether consumer tests, richer pipeline circuits, incremental subtree reuse, remote jobs and real GPU parity. Reference CPU simulation remains the default. No general HDL, unbounded SAT proof, SPICE, physical timing, accessibility/security certification or GPU-performance claim.

## License

Original AetherCircuit code, documentation and original demonstration assets are licensed under the [Apache License 2.0](LICENSE). Commercial use, modification and redistribution are permitted under its terms. Retain the required notices; see [NOTICE](NOTICE) and [third-party notices](THIRD_PARTY_NOTICES.md) for separately licensed tools, dependencies and models. The project is supplied without warranty.

<div align="center">

**AetherCircuit · Aether scientific workstation ecosystem**

</div>
