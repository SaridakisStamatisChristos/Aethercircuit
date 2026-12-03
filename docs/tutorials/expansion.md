# Expansion laboratory guide

From the repository root, install the package with python -m pip install . for digital, analysis and lessons; python -m pip install '.[analog]' for numerical experiments. Install FFmpeg/ffprobe separately for videos. On Linux, optionally install Icarus Verilog and eSpeak NG with the system package manager. Nothing downloads a voice model or launches a remote service by default.

## Analysis and interchange
    aethercircuit analyze examples/analysis/expression.json --output carry.acircuit.json
    aethercircuit analyze examples/analysis/minimize.json
    aethercircuit interchange import-verilog examples/hdl/carry.v --output carry-hdl.acircuit.json
    aethercircuit interchange compare-icarus carry-hdl.acircuit.json
G2/G3 use finite bounded enumeration (not general SAT); G4 is ideal logical timing only. For analysis job types use analysis_cli.py and the explicit JSON contract. H3 admits only the documented named flat pin-and-wire subset, with explicit loss-of-layout acknowledgement.

## Numerical laboratory
    aethercircuit analog examples/analog/rc-transient.json --output rc.json --plot rc.svg --signal out
    aethercircuit analog examples/analog/rc-ac.json --plot bode.svg --quantity db
Analog documents have separate SI schema. Backward Euler is first order, not an exact continuous-time solver. The mixed bridge is sampled, with explicit X/Z levels and threshold hysteresis. Diode nonconvergence is a result, not a fabricated solution.

## CPU, pipeline and cache
    aethercircuit assemble examples/architecture/stack-call.asm --width 16 --output cpu16.acircuit.json
    aethercircuit cpu-run cpu16.acircuit.json
    aethercircuit cpu-debug cpu16.acircuit.json --watch r0
    aethercircuit pipeline examples/architecture/pipeline-hazard.asm --cache examples/architecture/cache-config.json
    aethercircuit cache examples/architecture/cache-job.json
    aethercircuit curriculum examples/curriculum.json
The AC-8v2 and AC-16v1 programs use four registers, 16 opcodes, byte-addressed program/data/stack memory and explicit two-phase execution. The original CPU8 remains supported. Pipeline is a separate three-stage cycle model, not an editable gate-level pipelined circuit. Cache timing is modeled latency, not hardware measurement.

## Story production
    aethercircuit story validate examples/stories/half-adder.story.json --root examples
    aethercircuit story preview examples/stories/half-adder.story.json --root examples --frame 23 --output lesson.svg
    aethercircuit story render examples/stories/half-adder.story.json --root examples --output lesson.mp4
    aethercircuit story batch examples/story-batch.json --root examples --output lessons
    aethercircuit story batch examples/story-batch.json --root examples --output lessons --resume
Use 720x1280 for portrait. Scene start/end are trace ticks (pipeline: timeline index); frame sampling is rational. The separate JSON timeline is editable in the studio, with preview, save-new and reopen. All paths are under the chosen root. Object tracks are normalized graphical callouts/masks; the electrical graph is never altered.
Narration: use story narrate with a schema_version=1 object containing fps, frames, segments (start/end frames, text, optional wav and gain), optionally bed and bed_gain. Local eSpeak must be installed explicitly; supplied PCM WAV is the fallback. Mix records RMS/peak and source hashes; captions are segment-aligned, not word alignment. Use story render --audio mix.wav to mux a track. A storyboard can export assets and verify-assets; downstream Aether consumer execution is not assumed.

## Experiments and extensions
    aethercircuit experiments jobs.json --workers 2
    aethercircuit gpu-info
JSON experiments schema_version=1, jobs list of id, embedded project, bench ID, optional overrides [{module,instance,params}] and backend reference or packed. Independent spawn workers, deterministic result order, bounded deadline. DesignCache keys full design and configuration; a hierarchy change invalidates the whole compiled design, not just a subtree.
The packed backend is opt-in and falls back to reference for other component types. GPU prototype is restricted to independent 64-bit binary gate batches; real device parity required before use claims. Trusted adapters register via the Python host's extensions.register and explicit version. Project data cannot import code. AETHER_JOB_TOKEN (at least 32 characters) enables job-server, loopback only. No public remote service or untrusted code sandbox is provided.

## Kokoro neural narration (optional)
Install `python -m pip install '.[kokoro]' -c constraints.txt` (Python 3.11 recommended for the optional voice lane), then run `aethercircuit kokoro-setup` once. The explicit setup downloads the pinned int8 ONNX and voice bank from the upstream model-files-v1.0 release and validates both SHA-256 values. Alternatively, set KOKORO_MODEL_DIR to the existing AetherMotionStudio models/kokoro directory; no duplicate download. No automatic download or GPU selection during synthesis.

    aethercircuit voice-info
    aethercircuit story narrate examples/stories/kokoro-narration.json --root examples --output narration.wav
    aethercircuit story render examples/stories/kokoro-lesson.story.json --root examples --audio narration.wav --output lesson.mp4

Choose backend "kokoro", voice "af_heart" (US) or "bf_emma" (UK), speed 0.75–1.5; optional language must match the voice. Per-segment backend/voice/speed overrides supported. Existing narration documents default to eSpeak; WAV still takes priority only without conflicting segment synthesis settings. No silent fallbacks, no speech truncation: if a segment is too short, extend the timeline. Cache is per job, bounded to 16 MiB, fingerprinted by exact text, voice, speed, language, model and runtime. Output 24 kHz mono PCM; report records measured sample counts and source hashes. Real voice acceptance is separate from digital CI. English voices only in this initial integration.

### Aether-maintained Kokoro source
The optional extra installs `kokoro-onnx` from [the Aether-owned fork](https://github.com/SaridakisStamatisChristos/kokoro-onnx), pinned to `3596b26764286a7de9d90c363e988d50578918e5` (package 0.6.1). Git is required for the initial source installation. The installed PEP 610 source record is checked and included in narration provenance and cache identity. This metadata establishes installation origin, not cryptographic code integrity. If migrating an environment that already contains the PyPI version, uninstall kokoro-onnx first and reinstall the extra from this checkout. The fork currently has no model release assets; the existing upstream model-files-v1.0 download remains checksum-pinned and shared with AetherMotionStudio. This change does not modify the fork itself or other Aether repositories. After setup synthesis is local. Use distinct basenames for narration WAV and video MP4 (both publish a subtitle sidecar).
