# ZCU106 systolic FPGA analysis

This is the same registered out-of-context (OOC), DSP-free implementation methodology used for the existing MACs/multipliers. It targets the ZCU106 device, **xczu7ev-ffvc1156-2-e**. It does not create a deployed RISC-V/AXI system, assign board pins, generate a board boot image, or program a physical board.

## Functional execution already completed

| Architecture | Configurations | Matrix cases | MAC updates |
| --- | ---: | ---: | ---: |
| Original proposed: 2x2/4x4/8x8 | 15 | 97,484 | 4,280,096 |
| Selected four-region: 2x2/4x4/8x8 | 15 | 97,484 | 4,280,096 |
| Four-lane pipeline: 1x1/2x2/4x4 tiles | 15 | 355,532 | 15,290,144 |
| Total | 45 | 550,500 | 23,850,336 |

All 45 full simulations and 45 structural checks passed. Five formats: unsigned/signed/fixed 8-bit, FP8 E4M3FN, FP32. Eight-bit operand pairs are exhaustive across PEs and each fixed-region lane; FP32 is sampled plus directed corners. These are functional simulations, not completed Vivado implementation measurements.

## Exact constraint and flow parity

The following are byte-identical copies of the MAC FPGA flow, checked before any expensive run:

- `constraints/zcu106.xdc` (also byte-identical to the multiplier XDC).
- `tcl/implement.tcl`, `tcl/power.tcl`, `tcl/images.tcl`.

The shared Python implementation engine is imported from `Multiplier/run_fpga_synthesis.py`. Systolic-specific adapters specialize MAC compilation, generate the registered benchmark shell and preserve clocked matrix protocols.

| Setting | Value |
| --- | --- |
| Device | xczu7ev-ffvc1156-2-e |
| Clock | `benchmark_clk`, period selected by routed timing search |
| Initial search period | 5.0 ns |
| Default search bounds | 0.5–100 ns, up to 10 trials, 0.05 ns period tolerance |
| Setup uncertainty | 0.100 ns |
| Hold uncertainty | 0.040 ns |
| Input delay | Falling-edge launch, max 20% of period, min 0.100 ns |
| Output delay | Max 20% of period, min 0.100 ns |
| Output load | 0.050, same XDC/tool units as the reference flow |
| OOC clock source | BUFGCE_X0Y0 |
| DSP policy | `use_dsp="no"` and synthesis `-max_dsp 0`; nonzero implemented DSP count fails |

These FPGA constraints differ from the ASIC Genus 1 ns SDC. The 1 ns functional testbench clock is also not a physical frequency claim.

The complete array is placed inside the same type of input/output-register shell as the MAC benchmarks. All shell resources are included. Full matrices remain external port values in the native array; the shell adds a matrix input register bank for characterization, not a software/DMA interface. Native frame latency is `3*N-1+L` clocks, L=0 or 4; the benchmark shell adds two clocks from input sampling to observable completion.

## Routed timing and power sequence

1. Require a passing full-suite functional row and current source/bench/VCD hashes. Smoke-only or stale activity is rejected.
2. Copy RTL and XDC into a fresh per-run workspace. Resolve MAC_QUAD/MAC_PIPE conditionals without modifying source files.
3. Replay input snapshots from **every recorded rising clock edge**, preserving identical cycles, starts, reset, busy-start attempts and idle time. Crop only after a complete recorded matrix if `--power-vectors` limits the prefix.
4. Run the reference synthesis/opt/place/phys-opt/route flow for each search trial. Require setup, hold, pulse width, clock/I/O constraint coverage and route-completion checks to pass. Keep the fastest tested passing trial; this is not proof of the absolute global maximum frequency.
5. Export the routed timing netlist, max-SDF and checkpoint.
6. Replay at the selected period with XSim, using a GSR/reset warmup. Compare **every completed matrix and overflow vector** against the functional VCD's recorded result. A missing/extra/mismatched matrix fails. Compiling the replay explicitly in SystemVerilog enables `$fatal` assertions.
7. Capture routed internal VCD, then convert it to SAIF using the shared converter and actual routed net-name list. Exclude warmup; reject no-switching or excessive unknown-time activity.
8. Apply SAIF to the routed checkpoint and report power. Default minimum matched-net coverage is 95%; maximum unknown-time percentage is 0.1%. These checks must pass; vectorless fallback is not accepted as a successful result.
9. Save timing/utilization/power/SAIF-annotation reports, activity accounting, hashes, search status and placed/routed images. Archive and atomically commit the CSV before deleting disposable implementation files.

The functional VCD is a **stimulus source**, not directly the internal switching model for routed power. The actual chain is:

```
verified functional VCD -> clock-preserving replay
-> routed max-SDF simulation -> routed internal VCD -> SAIF
-> routed-checkpoint report_power
```

The current functional VCDs contain reset/abort plus the first eight complete matrix cases. They are bounded workloads, not all 550,500 matrices or a claim of application-representative power. Use a larger `--vcd-cases` when regenerating functional activity if a longer workload is needed. All measured throughput/energy values correspond to the actual replay window.

## Throughput and energy accounting

A full N x N by N x N multiplication performs N^3 scalar MAC updates. Peak N^2 products/clock is an upper bound; finite matrices include skew/fill/drain overhead.

```
measured_matrix_rate = completed_matrices / SAIF_duration_seconds
measured_MAC_rate    = completed_matrices * N^3 / SAIF_duration_seconds
energy_per_matrix_pJ = dynamic_power_W * SAIF_duration_ns * 1000 / completed_matrices
energy_per_MAC_pJ    = energy_per_matrix_pJ / N^3
```

Reset/aborted/idle/fill/drain energy in the measurement interval remains in the numerator; aborted work is not counted as a useful completed matrix. This avoids an optimistic energy estimate from dividing only by peak lane count.

## Runtime and storage policy

- Default up to **18 independent jobs**, one Vivado thread per job. This accelerates independent configurations rather than promising a hardware speed improvement. `--jobs`/`--threads` are configurable.
- Jobs are bounded: each worker archives, commits and cleans its current configuration before taking the next.
- Successful identical results are reused by default. Signatures cover RTL, VCD, adapter/engine/helper/Tcl/XDC files, board part, launcher identity and search/power settings. Change the source/settings or use `--force` to rerun. Do not change the installed Vivado libraries in place and expect the launcher hash alone to detect every installation modification; use `--force` after such changes.
- Default cleanup removes projects, checkpoints, routed netlists/SDF, intermediate routed VCD/SAIF and simulator caches **after** durable reporting. Functional source VCDs remain in `../build/`. Hashes of the routed VCD and SAIF remain in the CSV and archived provenance JSON.
- `--keep-build` retains the heavy work files, including routed VCD/SAIF/checkpoints, for inspection.
- A CSV/archive failure preserves the workspace instead of deleting uncommitted evidence.

## Persistent output layout

```
Accelerator/Systollic_Array/
  Results_Analysis/systolic_comparison.csv  # functional rows + FPGA rows
  FPGA/
    boards.json
    constraints/zcu106.xdc
    tcl/{implement,power,images}.tcl
    generated/<job>/accelerator_mac.v
    work/zcu106/without_dsp/<job>/<run>/   # disposable unless --keep-build
    reports/zcu106/without_dsp/<job>/<run>/
      result.json, manifest.json, activity_provenance.json
      frequency_search.json, power.rpt, power.xml
      saif_annotation.rpt, switching_activity.rpt
      per-trial timing/utilization/route reports and logs
    images/zcu106/without_dsp/<job>/<run>/
      placed_and_routed.png
      placement.csv, routed_tiles.csv
```

Images are generated from the implemented device/placement data and retained outside the workspace. Inspect failures and `fpga_status`; do not interpret a timing-only or failed-power row as a successful power measurement. Existing MAC/multiplier CSVs are not modified by this runner.

## Terminal commands

From the repository root, after sourcing your Vivado `settings64.sh`:

```bash
# All 45 ZCU106 configurations; skip only identical successful prior results
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --boards zcu106 --jobs 18 --threads 1

# One architecture, all requested tile sizes and formats
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --design proposed --jobs 18 --threads 1
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --design four-regions --jobs 18 --threads 1
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --design four-computation-pipeline --jobs 18 --threads 1

# One example: 4x4 four-lane tiles = 8x8 scalar PEs, FP32
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --design four-computation-pipeline --size 4 --format fp32 --jobs 1 --threads 4

# List or validate/pre-generate without running Vivado or changing CSV
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --list
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --prepare-only --jobs 18

# Override resume and retain large evidence when explicitly needed
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --design four-computation-pipeline --size 1 --format unsigned --force --keep-build --jobs 1
```

`--size` counts MAC tiles. Smaller `--jobs` can be used when RAM, disk or license availability limits parallelism. A run can fail if the complete design does not fit the selected part; the flow records that failure rather than silently reducing array size or changing arithmetic.

## Preparation/replay validation

All 45 current configurations prepared successfully without running implementation. `../test_fpga_flow.py` tests constraint identity, safe complete-frame cropping, registered RTL replay across 17 architecture/size/format cases, VCD-to-SAIF conversion, actual-work energy accounting and durable CSV/cleanup behavior. These tests do not establish routed timing, real SAIF annotation coverage, physical power or successful board execution. The full Vivado run must establish those results.

## Replay validation in this export

The packaged FPGA scripts list all configurations, but replay checks against
existing local activity traces found matrix/overflow mismatches for the
four-computation pipeline. Regenerate functional VCDs against the RTL in this
checkout and rerun `test_fpga_flow.py` before accepting implementation or power
results. A passing job-list check does not validate routed hardware.
