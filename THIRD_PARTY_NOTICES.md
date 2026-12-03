# Third-party notices
Runtime raster dependency: Pillow 11.3.0, HPND license (see installed distribution). FFmpeg/ffprobe are separately installed tools; distribution license depends on their build. No third-party artwork or source copied. Browser verification uses separately installed Playwright and Chromium. Repository license selection remains pending owner approval.

Expansion optional tools: NumPy 2.2.6 (BSD-3-Clause, optional analog dependency); Icarus Verilog (GPL external executable, not bundled); eSpeak NG (GPL external executable, not bundled, explicit invocation); CuPy (optional external install, GPU prototype, not bundled). Logisim Evolution format subset independently authored; no upstream implementation copied. Verify installed tool licenses before redistribution. No new repository license inferred.

Optional Kokoro ONNX wrapper and Kokoro-82M voice model: upstream https://github.com/thewh1teagle/kokoro-onnx and https://huggingface.co/hexgrad/Kokoro-82M; model files are acquired explicitly from upstream release, not redistributed in this repository. ONNX Runtime, NumPy, phonemizer and eSpeak NG loader have their own licenses; review installed distributions before redistribution.

Kokoro ONNX Python source is installed from the Aether-maintained fork https://github.com/SaridakisStamatisChristos/kokoro-onnx at 3596b26764286a7de9d90c363e988d50578918e5. Original upstream attribution and licensing remain unchanged. Model assets remain original upstream releases with pinned hashes.
