# Multiplier application backend validation

All eight requested design families and five formats were prepared from the current `Multiplier/` RTL. The four 8-bit formats were exhaustively enumerated over 65,536 input pairs per real lane. Each FP32 model was checked on 5,481 pairs: 4,096 random, 361 corner combinations, and 1,024 balanced-normal pairs. All four pipeline lanes were checked separately. Source and artifact identities are current.

Eleven CPU tests passed, including all-layer no-degradation skipping, NSGA-II after degradation, nonfinite fallback, wall-time budget fallback, incremental CSV consolidation, subset preloading, FP8 decoding, full-graph tracing of the new FP32 ports, and 40 design/format matrix-product subcases with batches and odd tile boundaries. CPU tracing does not establish CUDA compiler correctness; CUDA startup performs additional runtime checks.

The GPU preflight correctly rejected inference because the NVIDIA driver is unavailable in this session. No new ML application accuracy, GPU performance, ASIC/FPGA performance, or energy results are claimed. The application `comparison.csv` is created by an actual CUDA inference run, separately from this backend validation CSV.

See `../../MULTIPLIER_APPLICATIONS.md` for commands and numerical scope. `validation_manifest.json` records source/backend identities; `unit_tests.log`, `prepare.log`, `cuda_preflight.log`, and `backend_validation.csv` provide the checked evidence.
