# Run the pipelined systolic arrays at a 1 GHz target

The shared standalone MAC source is unchanged. Array-local PEs add pipelining
and interleaved accumulation. Integer/fixed/FP8 formats use one context; FP32 uses
five independent dot-product contexts per PE. Streaming accepts one update
per PE each clock under the documented interleaved input schedule. The
one-matrix compatibility wrapper has higher latency and cannot exploit a
batch of independent matrices. See `Accelerator/Systollic_Array/README.md`.

## Generate and verify RTL VCDs

From the repository root, with Python 3 and Icarus Verilog installed:

```bash
python3 Accelerator/Systollic_Array/run_systolic_testbenches.py --smoke --fp32-pairs 256 --jobs 5

# Full operand-pair coverage for the 8-bit formats, sampled FP32.
python3 Accelerator/Systollic_Array/run_systolic_testbenches.py --jobs 5

python3 Accelerator/Systollic_Array/test_context_reset.py
python3 Accelerator/Systollic_Array/check_structure.py --jobs 5
python3 -m unittest discover -s OpenROAD/tests -v
```

Both interfaces are checked against independently accumulated matching
multiplier products. The streaming bench checks context identity, exact
completion cycles, full-rate updates, group gaps and reset aborts. Floating
sums are not reassociated. Simulation at 1 ns establishes functional behavior,
not physical timing closure.

Per configuration, `activity.vcd` is the matrix waveform and
`stream_activity.vcd` is the streaming waveform. Smoke artifacts are under
`Accelerator/Systollic_Array/build_smoke/`; full artifacts are under `build/`.
Capture covers an initial activity window. Manifests include source and VCD
hashes. Waveforms use Git LFS; run `git lfs pull` if a checkout has pointers.

## OpenROAD/ASAP7

Requires an installed OpenROAD-flow-scripts tree with ASAP7 libraries, Yosys,
OpenROAD, KLayout and its normal runtime dependencies. Tools are not bundled.

```bash
source /path/to/OpenROAD-flow-scripts/env.sh

# Default: all 45 streaming arrays, 1 ns target, one design, five threads.
python3 OpenROAD/run_systolic_arrays.py

# One four-lane tile (2x2 scalar PEs), FP32.
python3 OpenROAD/run_systolic_arrays.py --select stream_four-computation-pipeline_1x1_fp32

# One architecture and size, all five formats.
python3 OpenROAD/run_systolic_arrays.py --select 'stream_proposed_2x2_*'

# Compatibility matrix interface.
python3 OpenROAD/run_systolic_arrays.py --kind array --select 'array_*'

# Both interfaces: validate and generate configurations without routing.
python3 OpenROAD/run_systolic_arrays.py --kind array stream --prepare-only --jobs 3
```

The launcher:

1. Rejects missing/stale source and VCD hashes, rebuilding paths for this clone.
2. Prefers verified full-run activity, with verified smoke activity as fallback.
3. Matches VCD timestamps to the requested physical period without modifying
   the original testbench VCDs.
4. Retimes the elaborated data paths using Yosys/ABC, distributing pipeline
   registers into arithmetic. Output delay registers alone are insufficient.
5. Replays each retimed netlist through the arithmetic regression before P&R.
6. Runs the real ASAP7 flow and checks extracted setup and hold slack. A GDS
   file alone does not count as timing closure; failed timing returns nonzero.

`--prepare-only` generates the retimed netlist without running its replay or
physical implementation. The normal physical invocation performs replay.
Snapshots before/after retiming and `netlist_validation.log` remain in the
run directory. Netlist simulation is regression evidence, not formal proof.

For a bounded composition check of an already generated large netlist:

```bash
python3 Accelerator/Systollic_Array/verify_retimed_subset.py \
  --design proposed --size 8 --format fp32 \
  --netlist /path/to/inputs/systolic_stream.v
```

This separate check retains directed, corner-diagonal and seeded random
matrices, plus the existing cycle/context/reset assertions. It uses at most
32 matrices by default and generates no extra gate-netlist VCD. It does not
replace the full RTL arithmetic regression or the normal flow's netlist replay.

The explicit on-chip benchmark assumptions are a 1 ns period, 2% I/O delays,
20 ps setup uncertainty and 20 ps hold uncertainty. No paths are waived.
Implementation repair targets an additional 20 ps setup and 10 ps hold slack
to reduce violations introduced by detailed routing. These margins do not
relax the SDC timing requirements. They are recorded in each run signature.
These are assumed integration budgets, not measured SRAM timing or jitter.
Override `--io-delay-fraction`, `--setup-uncertainty-ns`,
`--hold-uncertainty-ns` to match the real integration. The shared runner keeps
its legacy defaults; this systolic launcher opts into this profile.

Outputs default to `OpenROAD/outputs/systolic_arrays/`. `comparison.csv` records
clock, extracted setup/hold slack, cell area, power basis and netlist replay
status. Source manifests and signatures distinguish revisions and settings.
Use a separate `--out-dir` for independent experiments; repeated matching runs
resume existing completed GDS results. Activity-dependent power estimates
include estimated/propagated internal switching; they are not gate-level
workload measurements. Check annotation coverage before publishing power.

## Area, power and throughput interpretation

The design uses the minimum context count for its chosen feedback pipeline,
two integer product stages, three FP8 product stages and four FP32 product stages.
Each multiplier consumes the existing registered forwarding operands. That
register module retains hierarchy during ABC retiming, then is flattened.
FP32 uses five feedback stages/contexts; the other formats keep one context.
For the supported FP8 sizes, exact scaled-integer accumulation replaces the
full FP32 adder; two output format stages preserve the public latency.
Running contexts rotate inside the feedback pipeline, eliminating duplicate
accumulator banks and indexed bank muxes. First-token clear initializes a dot
product; data pipelines have no reset, while visible output/valid state resets.
Idle input isolation reduces data toggles after drain. Clock power and the
retimer's extra registers still count, and pipeline stages still cost hardware. The FP32 interleaved schedule is fixed within a dot product; gaps are
supported between completed groups. Integer/fixed/FP8 feedback holds on idle.

Sustained peak throughput requires independent matrices, the interleaved
boundary schedule, and sufficient external memory/collection bandwidth.
Latency/fill/drain and incomplete groups affect finite workloads. Do not
claim simultaneous area/power/frequency improvements without matched physical
results. A 1 ns constraint is a target until each selected design has passed
current-source routed timing. GDS/work directories are not part of the release.
