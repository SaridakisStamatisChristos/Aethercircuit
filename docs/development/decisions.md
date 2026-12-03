# Decisions and remaining limitations
- Core uses the Python standard library with immutable four-state string values and one event owner. Raster output adds Pillow; FFmpeg is an explicit local executable.
- The pending queue has an independent bounded capacity (at least 100,000 or the configured event cap); processed events remain limited by max_events. Regression in run 47084062347 exposed conflation; fixed without changing the reproducer.
- CPU uses a visible 12-bit control ROM and a single rising-edge datapath, with combinational fetch and settling between edges. The CPU8 retirement observer checks unknown controls before instruction edges and inspects actual RAM writes. Generic raw simulation of the graph is not an instruction supervisor.
- Explicit JSON fields and runtime validator are authoritative for width-dependent parameters. Unknown keys fail. Metadata is inert.
- Local HTTPServer and bundled JS/SVG provide no remote service. All simulation and testbench semantics reside in Python. Multiple clients share a single editor session with revision checks.
- No repository license chosen because the initial repository was empty and owner approval was not supplied. No third-party code or art copied.
- No analog/HDL/GPU capabilities begun; G–L remain planned.

- CI pins Ubuntu 24.04 LTS because the moving ubuntu-latest label advanced to a release unsupported by the pinned Playwright toolchain. Browser tests use locator assertions rather than weakening CSP to allow eval.
