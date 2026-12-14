# Pipelined four-computation Approx-T multiplier

This is a new implementation of the four independent fixed-center multiplication lanes. The original combinational designs remain available. Each lane receives its own full operand pair and has its own input/output valid signals. The arithmetic matches the existing four-computation models; no MAC accumulator, RISC-V instruction interface, dispatcher or backpressure logic is added.

## Interface

All six public top modules share `clk` and synchronous active-high `rst`:

| Top module | Operand ports per lane | Result ports | Default format |
| --- | --- | --- | --- |
| `approx_t` | `x0,y0` through `x3,y3` | `f0` through `f3` | Normalized WIDTH=8, also tested at 24 |
| `unsigned_int_mul` | `A0,B0` through `A3,B3` | `R0` through `R3` | Unsigned 8×8 → 16 bits |
| `signed_int_mul` | Same | Same | Signed 8×8 → signed 16 bits |
| `fixed_point_mul` | Same | Same | Q4.4 → Q12.4; one final RNE conversion |
| `fp8_e4m3_mul` | Same | Same | E4M3FN, saturation to ±448 |
| `floating_point_mul` | Same | Same | Approximate FP32, canonical special values and gradual underflow |

Each lane additionally exposes `in_valid0…3` and `out_valid0…3`. A high input valid marks the operand pair sampled on that rising edge. No mask ports exist. Reset discards all in-flight valid transactions and clears result registers. Data on a cycle with output valid low must be ignored.

## Actual arithmetic pipeline

| Register stage | Work completed before that register | Information kept aligned |
| --- | --- | --- |
| S1 | Signed center distances, magnitude quantization and fixed-coefficient Taylor base | Quantized X/Y, full-width base and correction sign |
| S2 | Quantized distance multiplication | Product, delayed base and delayed correction sign |
| S3 | Correction scale/sign restoration, carry-save compression, final binary addition and normalized rescaling | Reconstructed raw/normalized product and valid |
| S4 | Output format conversion and final output registration | Result and valid |

Registers genuinely split the multiplication datapath; this is not a combinational multiplier followed by four output-delay registers. At S3 the CSA and final CPA are in the same stage. The normalized output has no extra format conversion, so S4 registers the reconstructed value. The completed FPGA results now measure the timing improvement and register/resource cost; see the results section below. Further stage balancing still requires new implementation evidence.

For floating point, operand normalization precedes S1; signed exponents and exceptional-value handling are reconstructed from matching operands delayed alongside the three arithmetic stages. The combinational codec is used as a preparation view and a finishing view with the multiplier removed. Unused outputs allow synthesis to remove unused branches of each view. S4 includes product normalization, jam shifts and rounding/packing. This preserves the existing arithmetic contract but can make S1/S4 significant timing paths. The present design is four stages for every tested format, rather than claiming that FP32 necessarily meets an arbitrary target frequency in four stages.

The integer kernel retains exact raw distances at the tested 8-bit precision; signed/fixed wrappers supply magnitudes and restore the correctly delayed sign. Fixed-point rounding occurs once in S4. FP32 retains two additional normalized product fraction bits through S3 for its existing format conversion. The final outputs intentionally retain the original multiplier contracts rather than defining a fused or extended-precision MAC.

### Edge-by-edge timing

For operands stable before edge E0:

```text
E0: capture S1 quantizers/base; accept input valid
E1: capture S2 distance product
E2: capture S3 reconstructed product
E3: capture S4 output; corresponding out_valid becomes visible after E3
E4: a conventional downstream synchronous consumer can capture that output
```

Thus there are four registered stages, initiation interval one per lane and an exact output-valid relationship specified above. The bench samples after nonblocking assignments settle at each edge; its four-entry scoreboard follows this relationship. With valid asserted continuously, four occupied lanes produce four results every clock after fill. A bubble on one lane propagates only through that lane’s valid chain. The data registers still advance during bubbles; they are not power-gated.

## Centers and independence

| Lane | Fixed TEP | WIDTH=24 normalized distance steps |
| --- | --- | --- |
| 0 | (1.25,1.25) | X: 1/256, Y: 1/256 |
| 1 | (1.25,1.75) | X: 1/256, Y: 1/128 |
| 2 | (1.75,1.25) | X: 1/128, Y: 1/256 |
| 3 | (1.75,1.75) | X: 1/128, Y: 1/128 |

No shared region selector or output mux is present. Region-specific scheduling is external. The kernels retain the original well-defined out-of-region behavior, and the canonical benches intentionally evaluate each lane over the same complete/sampled common domain for fair numerical comparison with the combinational version.

## Verification and reporting

Seven canonical jobs are registered as `four-computation-pipeline` (five formats) and `four-computation-pipeline-core` (widths 8 and 24). They retain the existing CSV schemas and lane identity. Eight-bit formats cover 65,536 operand pairs per lane; FP32 uses the shared deterministic corner/stratified sample set, default 65,536 per lane. WIDTH=8 normalized cores exhaust 16,384 pairs per lane. WIDTH=24 uses the original seeded boundary-plus-random core pool.

The streaming benches start with continuous traffic, then insert different bubbles in each lane. A four-stage operand/valid scoreboard checks latency, output counts and drain. Python compares every recorded result with the independent existing four-computation model. Dedicated regressions also cover signed extremes, random and special values, reset while operations are in flight, and all generated FPGA wrappers.

The main report remains `Results_Analysis/comparison.csv`, with per-lane reports under its existing `lanes/` tree. Compile-only results go to `compilation.csv`. Pipeline rows add `pipeline_stages` and `pipeline_clock_cycles`. Switching normalization uses elapsed simulated clock cycles, including reset/bubbles/drain, rather than pretending all cycles were occupied. Clock/control and pipeline-register transitions are part of the DUT scope; this factor is not directly interchangeable with a combinational-only switching factor.

FPGA jobs use the same DSP-free boards, period search, post-route SDF/VCD→SAIF power validation, image/report retention and per-job workspace cleanup. Their benchmark connects the native clock, holds input valid high, and includes the existing benchmark input/output registers. Warm-up and drain are extended to cover native latency. This measures a full-utilization implemented pipeline; it does not measure RISC-V queueing or accumulator performance.

## Commands: this design only

Run from the repository root:

```bash
# Both five-format and two normalized-core configurations: seven jobs.
python3 Multiplier/run_testbenches.py --filter four-computation-pipeline --compile-only --jobs 18
python3 Multiplier/run_testbenches.py --filter four-computation-pipeline --jobs 18

# Additional recorded-format validation.
python3 Multiplier/validate_four_core_formats.py --design four-computation-pipeline --jobs 18

# FPGA: seven configurations × three targets, up to 18 concurrent jobs.
python3 Multiplier/run_fpga_synthesis.py --filter four-computation-pipeline --jobs 18 --threads 1

# Small isolated regression tests; no Vivado run and no main comparison changes.
python3 -m unittest discover -s Multiplier/tests -p test_pipeline_four.py
```

Optional analysis-only refresh and angle comparison, after corresponding simulation CSV/VCDs exist:

```bash
python3 Multiplier/run_testbenches.py --filter four-computation-pipeline --analyze-only --jobs 18
python3 Multiplier/plot_error_distance.py --include-parallel --include-pipeline --jobs 18
```

Angle plots compare existing original/selected/combinational/pipelined core datasets; the last command reads them and does not run other designs. Existing historical snapshots are not regenerated by this addition.

## Completed FPGA measurements — documentation updated 3 November 2026

All **21 DSP-free configurations** have routed timing, resource reports and final physical images. **Five passed power validation; 16 failed activity checks** (ten unknown-time failures and six insufficient-annotation failures). These are tool estimates, not physical-board measurements. No pipeline configuration failed routed timing.

| Full-format target | Unsigned MHz | Signed MHz | Fixed MHz | FP8 MHz | FP32 MHz |
| --- | --- | --- | --- | --- | --- |
| Artix-35T / Artix-50T | 179.083 | 174.459 | 176.741 | 96.5997 | 60.9533 |
| ZCU106 | 566.251 | 589.623 | 578.035 | 346.021 | 207.297 |

Relative to the unpipelined four-computation wrappers, full-format clocks improve approximately 1.22×–2.13×, while LUTs increase approximately 7.23%–30.85% and flip-flop counts rise substantially. Both designs already have four lanes, so peak-throughput gains equal the clock ratios at full occupancy; this is not another fourfold lane-count gain.

Unsigned dynamic energy rises from 15.0518 to 31.7604 pJ/product on Artix and from 9.97234 to 17.0690 pJ/product on ZCU106. Pipelining therefore improves measured throughput but does not improve energy/product in those accepted comparisons. Missing power must not be reported as zero or used to claim an energy advantage.

All seven numerical simulation jobs pass the independent model with zero mismatches. FP32 rounded-reference MAPE remains 0.0256505%; normalized WIDTH=24 MAPE remains 0.0338199%. The pipeline preserves the intended arithmetic.

See [PIPELINE_FPGA_RESULTS.md](../Documentation/PIPELINE_FPGA_RESULTS.md) for every configuration, direct comparisons, failure diagnostics and physical-image/report links. Results remain in the existing `Results_Analysis/comparison.csv`; the documentation snapshot has been refreshed while preserving the prior handover archive. No hardware run was launched for this documentation update.

## Connecting a future MAC or RISC-V interface

Every valid output must be consumed or buffered; this unit has no `ready` input and cannot stall. Reserve storage externally before issuing work. Track any accumulator destination or instruction tag through an external matching valid/tag delay, and suppress cancelled operations before architectural state is updated. Shared `rst` clears all lanes; per-instruction/per-lane kill is not implemented. An accumulator, partial-sum reduction and RISC-V protocol remain separate future components.
