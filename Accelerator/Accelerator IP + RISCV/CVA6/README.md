# CVA6 + systolic array performance simulation

This platform runs the actual upstream CVA6 core and the existing accelerator RTL in Verilator. The default core configuration is `cv64a6_imafdc_sv39` (64-bit, hardware multiply, 16KiB I-cache, 32KiB write-through D-cache). Bare-metal firmware uses RV64IMAC; F/D hardware is present but unused. All four non-FP32 formats are included: UINT8, signed INT8, signed Fixed8/Q4 and FP8 E4M3FN.

`Results/kernel_cycles.csv` contains measured CPU-only and CPU+accelerator kernel cycles, retired instructions and CPI. The CPU computes exact reference arithmetic using native multiply; the accelerator uses approximate products. Both use identical input fixtures and validate every output against their respective expected values. Each measurement contains eight matrices. Boot and golden-output validation are excluded from timed regions. MMIO transfers, polling and result writes are included. CSR measurement overhead is included.

The simulation uses an assumed shared 1GHz clock and ideal 2MiB AXI RAM. It does not establish physical 1GHz timing closure. The SV top is a simulation platform, with DPI-backed RAM and host reporting, not a synthesizable SoC. There is no DRAM, DMA, OS, multi-clock CDC or full neural-network execution. Uncached accelerator MMIO remains at `0x40000000` with the existing ABI. RAM and boot are at `0x80000000`; exit reporting is at `0x20000000`. The AXI bridge handles independent AR/AW/W channels, read bursts, ID/response retention and 64-bit byte lanes for 32-bit registers. Atomic and burst writes are rejected because the firmware does not issue them.

Three families and all previously requested sizes are tested:

| Family | SIZE | TILE | Effective array N |
|---|---|---|---|
| proposed | 2, 4, 8 | 1 | 2, 4, 8 |
| four-regions | 2, 4, 8 | 1 | 2, 4, 8 |
| four-computation-pipeline | 1, 2, 4 | 2 | 2, 4, 8 |

The four arithmetic modes are separate accelerator instances in one simulation binary, selected at runtime. This saves CPU compilation time; it is not an area/power proposal. No new hardware area, power or physical Fmax numbers are claimed.

Run from the repository root:

```bash
cd 'Accelerator/Accelerator IP + RISCV'
python3 CVA6/run.py --jobs 2 --compile-jobs 8
python3 CVA6/project_inference.py
python3 CVA6/verify.py
```

A fast signed INT8 check:

```bash
python3 CVA6/run.py --design proposed --size 8 --modes int8 --jobs 1 --compile-jobs 8
```

A partial run replaces the aggregate kernel CSV with that run's selected configurations. Rerun the full command before generating the full inference table. Per-configuration logs, binaries, fixtures and measurements remain under `CVA6/build/`.

Builds are cached using RTL and tool-version signatures. A whitespace-free `/tmp` object directory is necessary because Verilator's GNU Make flow cannot build inside this project's directory name. Temporary path aliases point at the original source tree; build/run logs and result manifests remain in this directory. The runner gives ccache writable temporary/cache directories. Wave tracing is disabled for faster performance runs.

Dependency setup on another machine:

```bash
git clone --depth 1 https://github.com/openhwfoundation/cva6.git vendor/cva6
git -C vendor/cva6 fetch --depth 1 origin 742dc82a0c706e0a3bfb98b709fd3ee06d50d12a
git -C vendor/cva6 checkout 742dc82a0c706e0a3bfb98b709fd3ee06d50d12a
git -C vendor/cva6 submodule update --init --depth 1 core/cvfpu core/cache_subsystem/hpdcache
git -C vendor/cva6/core/cvfpu submodule update --init --recursive --depth 1
```

Dependencies: Verilator, host C++ compiler, Python 3 and `riscv64-unknown-elf-gcc`/objcopy. Existing validated input fixtures in `build/full/` and exact CPU fixtures in `Inference/build/estimates/calibration/` are required. The source core is pinned by commit in `Results/run.json`; upstream license files remain under `vendor/cva6/`.

`project_inference.py` recalibrates the earlier saved application layer-count study using these CVA6 measurements. It retains the prior accepted/rejected multiplier selections, including signed INT8. Its model results are **estimates, not executed inference**. Both CPU and accelerator remain at an assumed shared 1GHz; maximum-frequency extrapolations and hypothetical CDC costs have been removed. Model names select saved MAC counts and offload fractions, not model-specific execution traces. Fully offloaded models with the same assumed other-work fraction have almost identical projected ratios because total MAC count cancels. See `Results/methodology.json` for all packing, memory, accuracy and clock assumptions.

The simulator now audits accelerator launch/completion events, native busy cycles and status polling without changing firmware. `Results/kernel_cycles.csv` separates native compute latency from CPU/MMIO timing. `verify.py` also checks that the audit preserved every original firmware hash and measured cycle/instruction count. The earlier tables are preserved under `Results/before_audit/`. See [Results/SUMMARY.md](Results/SUMMARY.md) for the mathematical cause of repeated model projections.

For a **common mathematical workload across different array sizes**, run:

```bash
python3 CVA6/common_workload.py --jobs 2
```

This computes the same eight 8×8 matrix multiplications on every array, tiling M/N/K onto smaller arrays and combining partial sums. Results are in [Results/COMMON_WORKLOAD_COMPARISON.md](Results/COMMON_WORKLOAD_COMPARISON.md). Compare SIZE=2 or SIZE=4 across families for equal tile-grid counts; the pipeline has four times the scalar PEs in that comparison. Compare pipeline SIZE=1/2/4 against scalar SIZE=2/4/8 for equal scalar-PE counts. The common-workload driver includes generic software packing and partial-sum merging, so its speedups must be kept separate from the original single-job small-kernel calibration.
