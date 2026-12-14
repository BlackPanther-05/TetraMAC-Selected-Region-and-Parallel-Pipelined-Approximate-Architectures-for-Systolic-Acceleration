# Part IV — Experimental setup, verification, constraints and measurement contracts

## IV.1 What was actually measured

The experiments have two distinct layers. Icarus simulation checks RTL output values, coverage, pipeline behavior and behavioral switching. Vivado performs out-of-context synthesis, placement, routing, timing search and activity-driven power estimation on target FPGA parts. These are not photographs or rail measurements from a programmed board; no board-specific pinout, external bus integration, bitstream validation or complete RISC-V MAC measurement is claimed.

The runner registry now has 204 jobs: baseline 30 full-format + 12 cores; original proposed 5+2; four SOTA families 120 full-format; selected-region 5+2; combinational quad 5+2; pipeline 5+2; power-mode high/low each 5+2. Three targets give 612 FPGA configurations. The report's numerical evidence merges the older archived simulation snapshot with current simulation rows by exact job ID, preferring current rows. This recovers comparison context without inserting historical rows into the live CSV.

Older FPGA rows retain older RTL/stimulus hashes; current source code may postdate those measurements, notably the mask-port cleanup. The report retains per-row provenance and does not claim every stored hardware result was generated from the exact current source snapshot. Compact metadata or dedicated clock-gating suggestions are not measured revisions.

## IV.2 Numerical stimuli and exhaustive versus sampled coverage

Eight-bit full formats enumerate every 8-bit pattern pair: 256×256=65,536. Signed and fixed bits are reinterpreted under their format contracts; FP8 includes exceptional encodings. Four-lane fixtures supply a cyclic permutation of the same common set to each lane, offset by 16381 entries. Four lanes therefore produce 262,144 evaluations, but not 262,144 unique operand pairs. The simultaneous inputs can differ across lanes.

FP32 uses 65,536 deterministic pairs with seed 2026. The corner pool has 144 encodings built from both signs, 12 exponent values and six fraction patterns; its full cross-product contributes 20,736 pairs. The rest comprises 44,800 unique stratified random pairs. Raw encodings, normal ranges and balanced exponent pairs improve coverage beyond a sample dominated by overflow/underflow. This remains a sample from a 2^64 raw pair domain, not exhaustive FP32 verification.

Normalized WIDTH=8 inputs have seven fractional bits, so the core domain is 128×128=16,384 pairs per lane. WIDTH=24 uses a shared seeded pool of 65,536 per lane, with 121 region-boundary combinations followed by the established random sequence. Quad core streams offset by 4093 entries. Scalar benches additionally include directed rounding checks. Core stimulus is distinct from full FP32 stimulus.

Power-mode fixtures offer each pair until a ready-qualified transfer occurs, so lower acceptance rate does not drop input cases. Scoreboards advance per enabled lane edge and record each returned result once. Fixtures verify exact vertical-pair selection, independent bubbles, inactive result stability, final counts and pipeline drain. Regression tests additionally exercise runtime mode transitions, reset with in-flight work, signed extremes, random arithmetic and internal inactive-register hold.

The original pipelined fixtures use global-clock valid delay. Power-mode latency is four enabled stages, not a fixed four global clocks in low mode. Both preserve valid/data association. Functional correctness is checked separately from approximate numerical error: a zero independent-model mismatch count does not mean an exact FP32 product.

## IV.3 References, metrics and zero/nonfinite handling

The independent fixed-center model calculates the algebraic base, quantized distances and final scale without reusing the RTL netlist. A separate format reference calculates exact rounded products. Tests must distinguish disagreement with the approximate specification from disagreement with exact multiplication.

```text
signed relative error (%) = 100·(observed−reference)/reference
MAPE (%)                  = mean(abs(signed relative error)) over nonzero valid references
MAE                       = mean absolute error under the row's stated reference
mismatch rate (%)         = differing results / tested results × 100
```

Zero denominators are counted separately; they are not silently replaced by an arbitrary epsilon. Nonfinite references/outputs and invalid rows are explicit fields. Main rounded NaN comparison accepts both-NaN equivalence, whereas independent format validation can require the canonical output encoding. Core error compares with the truncated normalized reference. The broad mathematical MAPE, rounded-format MAPE, normal-result FP32 MAPE and exact-bit mismatch rate answer different questions and must not share one unlabeled “error” column.

Normal-result FP32 metrics select cases whose exact rounded result is normal; inputs may still be subnormal. High rounded-bit mismatch can coexist with low relative error because many finite outputs differ by a few low bits. Conversely broad real-product error can be influenced heavily by underflow, output rounding and saturation.

The distance/beam analysis uses distance to the appropriate TEP, normally Euclidean `hypot(X−cx,Y−cy)`, and signed relative error in percent. Its full-point span is the maximum angle above zero minus the minimum angle below zero, using atan2(error_percent,distance), converted to degrees. It depends on axis units and dataset coverage. It is not a physical angle or timing parameter. Quad/pipeline plots filter each lane to its own region for region-local comparison; their full-format aggregate error tables include full-domain lane evaluation. Percentile beams are optional descriptive alternatives, not confidence bounds.

The plot's exact reference is the untruncated normalized product: `error_percent=100·(f·S−(S+x)(S+y))/((S+x)(S+y))`. This deliberately differs from the core CSV's truncated `f_exact_bin` reference. A W=8 implementation can therefore have zero CSV core mismatch/MAPE yet a nonzero error beam against the real product; this is not a contradiction or evidence of failed pipelining.

## IV.4 RTL switching factor versus physical power

Behavioral VCD analysis deduplicates aliased signal IDs and tracks the selected DUT scope, excluding reference circuitry. It counts bit transitions, tracked bits, unknown changes and elapsed simulation time. The factor is transitions divided by tracked bits times input steps for combinational fixtures, or elapsed clock cycles for pipeline fixtures. Pipeline elapsed cycles include reset, bubbles and drain. Toggles/product divides by actual lane evaluations, not simultaneous input steps.

These quantities depend on hierarchy, widths, reset sequencing and workload. Scalar core benches reset inputs between pairs while quad streams run continuously. Clock/control and metadata registers add transitions in pipelines. A lower normalized RTL factor can coexist with more total transitions or more physical power. RTL VCD omits physical capacitance and post-route glitches; it is not a substitute for routed activity-driven power.

## IV.5 FPGA target profiles and tools

The exact part profiles and constraints are reproduced below from the live repository. The Artix labels identify chosen part/package/speed-grade profiles, not a verified pin-compatible physical board. ZCU106 uses its selected device profile. Initial periods are search starting values, not the final measured Fmax and not claims about on-board oscillator frequencies.

Recorded successful timing/resource captures identify Vivado 2023.1. The six configurations lacking a timing result do not contain a captured version string. Python 3, Icarus `iverilog`/`vvp`, NumPy/Matplotlib and configured Vivado simulator tools are workflow dependencies. The retained CSV does not provide a controlled CPU/RAM/host specification or every simulator version; those details must not be invented. Simulator wall-time is affected by worker concurrency and cannot be interpreted as circuit speed.

`--jobs 18` permits up to eighteen isolated configurations concurrently; `--threads 1` requests one thread per Vivado/xelab process. Those settings are host scheduling choices, not hardware lane counts. File locks and atomic CSV writes protect result persistence; each worker slot is reused after commit and cleanup.

## IV.6 Exact constraints and their meaning

Each XDC creates `benchmark_clk` with a trial-dependent PERIOD_NS. ZCU setup/hold uncertainties are 0.100/0.040 ns; Artix uses 0.150/0.050 ns. Data inputs launch relative to the falling edge with maximum delay 20% of the trial period and minimum delay 0.100 ns. Output constraints reference the rising clock with the same 20% maximum and 0.100 ns minimum assumptions. Output load is 0.050 in the design's capacitance units. These are reproducible OOC interface assumptions, not board trace measurements.

The `HD.CLK_SRC` property fixes an assumed global clock-buffer source for OOC delay analysis. The existing BUFGCE/BUFGCTRL location hint is **not** evidence that new dedicated pair clock gating was implemented. Power-mode register enables remain on the common clock. Runtime mode is included as a constrained input through the benchmark mode register. No general false paths or relaxed two-cycle exceptions are added to hide arithmetic timing failures.

There are no PACKAGE_PIN or board I/O-standard assignments. A physical system would additionally need its real clock source, pinout, clock-domain crossings, system timing and I/O constraints. The actual XDC text follows.

## IV.7 Registered benchmark boundary and mode fairness

Combinational DUTs are surrounded by input/output registers, giving a constrained register-to-register computation path. Native pipelines keep their internal stages in addition to those benchmark registers. Thus their reported resource totals include more than the arithmetic core, and native pipeline latency is not the same as the combinational benchmark's one-cycle transfer.

For power-mode jobs the generated benchmark exposes `low_power_mode` as a runtime input and registers it before the DUT. High/low synthesis wrappers are identical; the mode is selected in the post-route activity bench. Synthesis therefore cannot delete low-mode support from the high measurement by tying the control to a constant. Physical lane count is four for both, while useful steady-state products/clock is four or two.

Benchmark input/output registers continue to contribute activity and clock load. The report does not subtract them from power. No accumulator, instruction queue, memory system or CPU writeback interface is included.

## IV.8 Synthesis, routing and bounded frequency search

For every trial the flow creates an isolated project and runs OOC `synth_design` with hierarchy rebuilt, PerformanceOptimized and `-max_dsp 0`. Temporary RTL copies enforce `use_dsp=no` where relevant; originals are not rewritten. Optimization uses Explore; placement ExtraNetDelay_high; physical optimization AggressiveExplore; routing AggressiveExplore; post-route physical optimization ExploreWithAggressiveHoldFix; and a final Explore route.

The candidate must satisfy setup, hold and pulse-width checks, have no relevant unconstrained/no-clock or missing I/O-delay conditions, and have no partial/unrouted/conflicting nets. Missing paths are failures, not zero delay. Resource fields count implemented LUT/FF/DSP/BRAM/carry cells from the mapped primitive netlist.

The default clock-period search is bounded by 0.5–100 ns, ten trials and approximately 0.05 ns tolerance, with quantized periods. Fmax is `1000/period_ns` for the highest passing tested point. `bracketed` and `trial_budget_reached` are different confidence descriptions of the search. They do not establish a mathematical global maximum. The separately stored core datapath delay and core slack estimate must not be substituted for the full constrained period or its achieved throughput.

## IV.9 Post-route activity and power validation

The source RTL VCD is used to extract up to 65,536 changed known input states for replay. The routed netlist and maximum-delay SDF are simulated using xvlog/xelab/xsim with device primitive libraries and glbl. Inputs update on falling edges; the accepted implementation clock is used. Warm-up accounts for the 100 ns global startup plus extra clocks: eight for ordinary registered combinational cases, twelve for native pipelines and twenty for low-mode runs. Drain is extended to sixteen clocks for low mode, eight for normal pipelines and four for combinational benchmarks.

The gate-level VCD, not just the behavioral trace, becomes SAIF. The converter maps physical nets while avoiding primitive-model internals, preserves per-bit known/unknown time and toggle counts, and annotates the `fpga_top` hierarchy. Default acceptance requires at least 95% SAIF design-net coverage and at most 0.1% unknown physical-net time. Rejected cases remain rejected; their dynamic energy is unavailable.

Power Tcl reopens the routed checkpoint, sets maximum process and ambient 25°C, reads SAIF and emits hierarchical power, XML, switching and operating-condition reports. Dynamic rail power is refined from the XML supply table to preserve sub-mW precision rather than using only rounded headline values. Static/total headline power has different reporting precision; do not infer a core-only static value or reconstruct inconsistent totals from independently rounded quantities.

\[
\text{ideal products/s}=k/T,\qquad
E_{dynamic/product}[pJ]=P_{dynamic}[W]\,T[ns]\,1000/k.
\]

Use k=1 for scalar, k=4 for quad/pipeline/high mode and k=2 for alternating low mode. The divisor already accounts for simultaneous lanes; do not divide again by four or multiply by pipeline depth. This is full-utilization steady-state dynamic energy, not total job energy or measured rail energy. For short jobs include fill/drain, idle intervals and transitions; for MACs include accumulation and data movement.

## IV.10 Retention, images, cleanup and reproducibility limits

Before deleting a workspace, the runner retains reports and physical images and commits the CSV durably. Final images render actual placed primitives and routed-PIP occupancy; they are not board photographs or decorative architecture drawings. Checkpoints, generated timing netlists, SDF, simulation waveforms and projects are intentionally disposable. The source simulation CSV/VCD files are outside that cleanup scope. Recorded old paths can be provenance rather than currently available transient files.

Each FPGA row records source-job identity, board/part, mode, tool version, source/XDC/stimulus hashes, operating conditions, replay policy, resource/timing/power acceptance and permanent evidence paths. Current RTL per-file hashes use a different convention from the runner's aggregate generated-RTL/wrapper hash. Do not compare those hashes as if they were the same digest operation.

Filtered simulation and FPGA runs update matching jobs while preserving unrelated existing comparison rows. Earlier archives are retained separately. Numerical domains, wrapper semantics, exact source version, throughput occupancy and accepted-power status must accompany any publication comparison.
