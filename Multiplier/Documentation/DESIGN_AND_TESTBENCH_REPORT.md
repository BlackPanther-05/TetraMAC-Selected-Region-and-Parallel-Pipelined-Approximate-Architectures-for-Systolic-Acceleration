# Design and testbench report

This report describes the current source tree and its measurement contracts. The [results report](RESULTS_REPORT.md) and [complete appendix](ALL_RESULTS.md) contain the captured measurements. Source fingerprints are preserved in the [manifest](data/manifest.json).

## Mathematical foundation and encoding

The proposed cores no longer expose configuration-mask ports; the baseline and SOTA interfaces retain their functional configuration ports. The archived handover predates this interface cleanup; current pipeline measurements use the new interface.

The public normalized core uses `WIDTH=W`, unsigned fractional inputs `x,y` of `W-1` bits and a `2W`-bit unsigned result `f`. Let `S=2^(W-1)`, `X=1+x/S` and `Y=1+y/S`. Thus `X,Y∈[1,2)`. The standalone result encodes an approximation to `S·X·Y`; it is not a raw unsigned `x*y` product. The guarded companion adds `OUTPUT_FRAC` low-order fractional bits. Wrappers translate this normalized convention to their own number format.

For a center `(c_x,c_y)`, define `d_x=X-c_x` and `d_y=Y-c_y`. Multiplication has the exact identity

```text
X·Y = c_y·X + c_x·Y - c_x·c_y + d_x·d_y
      └──────── Taylor base B ────────┘   correction

P_approx = B + Q_x(d_x)·Q_y(d_y)
Q(d) = sign(d) · h/S · floor(|S·d|/h + 1/2)
```

Distances are rounded to the nearest quantization step, with ties away from zero. If `Q_x(d_x)=d_x+ε_x` and `Q_y(d_y)=d_y+ε_y`, the pre-output-rounding error is

```text
P_approx - X·Y = d_x·ε_y + d_y·ε_x + ε_x·ε_y.
```

There are no missing higher Taylor terms for this bilinear function. Error comes from distance quantization, finite internal precision and output-format processing. Dividing the operand domain reduces distances, but retaining the same quantization step does not guarantee a fourfold reduction in final relative error. Output quantization can dominate small formats; denominators and underflow matter for floating point. Changing a fitted constant alone cannot eliminate the cross-coupled quantization residual.

## Original single-TEP design

Source: [original approx_t.v](../RTL_proposed_Approx_t/approx_t.v).

The center is `(1.5,1.5)`. Its ideal base is `1.5(X+Y)-2.25`, with a signed distance-product correction. The integer base is formed from `(x+y) + floor((x+y)/2) + 3·2^(W-3)`. Quantized absolute distances have a normalized step of `1/64`, giving magnitudes `q∈[0,32]` in the supported widths.

The small correction multiplier uses a **5×5 low-part product** plus endpoint terms for `q=32`. At that endpoint the low five bits are zero; the disjoint endpoint contribution is a shift, so the RTL can combine terms with OR without adding another general multiplier. This endpoint identity relies on the bounded magnitude domain; it is not a generic way to OR partial products. The signed correction and subtraction carry enter a 3:2 carry-save stage before the final carry-propagating addition. Internal base and product flooring affect bit-exact behavior; evaluate the RTL/model, not just the ideal real-valued equation.

The input operands are not distances. The multiplier internally forms distances from the TEP to cheaply reconstruct a correction to the linear base.

## Selected four-region design

Source: [selected-region approx_t.v](../RTL_proposed_Approx_t_Parallel_four_regions/approx_t.v).

![Normalized domain and centers](figures/region_map.svg)

Black dots mark the four region centers; the cross at `(1.5,1.5)` marks the original single TEP. The domain excludes the upper edge at 2 even though the plot draws its boundary.

Each normalized axis splits at `1.5`. Fractional MSBs select `r_x,r_y`; the region index is `2r_x+r_y`. Boundary `1.5` belongs to the upper half.

| Region | X interval | Y interval | Center | WIDTH=24 distance step X / Y |
| --- | --- | --- | --- | --- |
| 0 / `00` | `[1,1.5)` | `[1,1.5)` | `(1.25,1.25)` | `1/256`, `1/256` |
| 1 / `01` | `[1,1.5)` | `[1.5,2)` | `(1.25,1.75)` | `1/256`, `1/128` |
| 2 / `10` | `[1.5,2)` | `[1,1.5)` | `(1.75,1.25)` | `1/128`, `1/256` |
| 3 / `11` | `[1.5,2)` | `[1.5,2)` | `(1.75,1.75)` | `1/128`, `1/128` |

Each region has its own Taylor coefficients. The **current tailoring is region-dependent quantization**, not an empirical additive bias. Let `c_x=A/4`, `c_y=B/4`, where `A,B∈{5,7}`. Then

```text
B(X,Y) = (B·X + A·Y)/4 - A·B/16
region 00: 1.25X + 1.25Y - 1.5625
region 01: 1.75X + 1.25Y - 2.1875
region 10: 1.25X + 1.75Y - 2.1875
region 11: 1.75X + 1.75Y - 3.0625.
```

For integer local fractions `u,v∈[0,S/2)`, the output-scale base can also be expressed as

```text
S·B = 5(u+v)/4 + r_y·u/2 + r_x·v/2 + k·S/16,
k = 15, 23, 23, 35 for regions 00, 01, 10, 11.
```

This shared structure avoids replicating four full multipliers. The current source elaborates differently by width:

- **WIDTH=8:** `approx_t_previous_precision` retains exact integer local distances, with normalized step `1/128`. A shared 5×5 correction product with endpoint terms serves four Taylor base expressions. Selection happens before the final addition. Guard bits retain quarter-scale terms until the final truncation, avoiding repeated premature flooring.
- **WIDTH=24:** `approx_t_region_adaptive` computes fine/coarse quantizers per axis, selects according to the region bits and expresses both in fine-step units. A 6×6 low-part product plus endpoint shifts supplies one shared correction. Six aligned base/correction operands enter a carry-save tree and then one final carry-propagating adder. Two guard bits are retained in the standalone path. Refinement of lower-center axes was chosen to improve relative error without blindly replicating arithmetic.
- **Guarded wrapper path:** `approx_t_guarded` exposes extra fractional output precision for format conversion; FP32 uses `OUTPUT_FRAC=2`. The full wrapper is not necessarily the same elaboration as the standalone public core benchmark.
- **Other widths:** the RTL retains a fallback implementation, but this handover only qualifies the tested widths 8 and 24. Parameter acceptance is not complete verification.

![Selected-region datapath](figures/selected_region_datapath.svg)

The historical directory name “Parallel_four_regions” refers to region computation, not four independent external result channels. The public interface still has one operand pair and one output. Cost comparisons must use the actual elaborated width and wrapper.

## Four independent computation lanes

Source: [four-computation approx_t.v](../RTL_proposed_Approx_t_Parallel_four_computation/approx_t.v).

The public `approx_t` exposes `x0,y0,…,x3,y3` and `f0,…,f3`. Each lane instantiates a private scalar helper with a constant `REGION=0,1,2,3`. Format wrappers similarly expose independent `A0/B0/R0` through `A3/B3/R3` channels. All outputs are simultaneously live. There is no result mux, region router, shared output port or arbitration.

Each lane receives the full normalized fractional operand width and reconstructs a signed distance to its fixed TEP. Inputs are allowed outside that lane’s nominal quadrant. Consequently its distance range can exceed the selected-region local bound; the implementation uses appropriately wider signed intermediates and a general small quantized product, not the selected core’s bounded endpoint trick.

For a lane with `A,B∈{5,7}`, integer fractional centers are `(A-4)S/4` and `(B-4)S/4`. The guarded helper computes the equivalent scaled numerator

```text
N_base = (B·x + A·y)·S/4 + (4A+4B-A·B)·S²/16
N_corr = sign(d_x·d_y) · q_x·q_y · 2^(s_x+s_y)
f      = (N_base + N_corr) >>> (W-1-OUTPUT_FRAC).
```

For WIDTH=24, `s_x=W-9+r_x` and `s_y=W-9+r_y`; for WIDTH=8 the step is an exact input-integer unit. Sign extension occurs before subtracting the center and multiplying the quantized magnitudes. These arithmetic guards prevent unsigned wraparound for negative local distances.

Raw 8-bit integer/fixed-point helpers retain the exact full raw product before final format rounding. This avoids losing small operands through normalization and shifting back. Each helper remains a fixed-center computation, with exact integer distances at that precision.

Four independent lanes increase total area. Per-product cost can improve at full utilization, but area and power must be reported both in aggregate and, where useful, divided by four. A region-aware dispatcher could improve typical FP32 error, but its queues, interconnect and imbalance costs are absent from the measured design. The present test intentionally evaluates every lane across the full common domain.

## Pipelined four-computation implementation and measured results

The new [pipeline RTL](../RTL_proposed_Approx_t_prallel_four_computation_pipeline/README.md) registers each independent lane at distance/base preparation, correction multiplication, reconstruction and final format conversion. Its synchronous reset clears all in-flight valid operations. Per-lane valid streams are independent; there is no backpressure or MAC accumulator. The input/output-registered FPGA benchmark surrounds these native stages rather than treating them as a one-cycle combinational core. See the [completed pipeline FPGA report](PIPELINE_FPGA_RESULTS.md): 21 configurations have timing/resources/images, five passed power validation and 16 failed activity validation. Arithmetic matches the existing independent-lane model; achieved full-format clocks improve 1.22×–2.13× with additional LUTs/registers. Accepted unsigned energy/product increases.

## Number-format contracts

| Test format | Input / output convention | Rounding and exceptional behavior in corrected four-center wrappers |
| --- | --- | --- |
| Unsigned integer | 8-bit unsigned inputs, 16-bit unsigned product | Exact raw integer helper for tested 8-bit inputs |
| Signed integer | 8-bit two’s-complement inputs, 16-bit signed product | Magnitude/sign path supports `-128`; restore sign after multiplication |
| Fixed point | Signed Q4.4 inputs; signed 16-bit Q12.4 output | Preserve full raw product, shift four fraction bits with round-to-nearest ties-to-even; this output is **not Q8.8** |
| FP8 | E4M3FN: sign 1, exponent 4, fraction 3, bias 7 | Subnormals and signed zero; finite saturation at ±448; canonical NaN `0x7f`; exponent 15 fraction 0–6 are finite, fraction 7 NaN; no infinity encoding |
| FP32 | Sign 1, exponent 8, fraction 23, bias 127 | Normal/subnormal normalization, two core guard bits, jammed right shifts, gradual underflow, final RNE, overflow to infinity, canonical NaN `0x7fc00000` |

FP32 also classifies zero, infinity and NaN before the finite datapath. No floating-point exception flags are exposed. Correct special-value behavior and output rounding do not make every finite multiplication correctly rounded: the mantissa correction remains approximate. The normal-target-result metric may include subnormal inputs; the selection concerns the exact rounded **result** classification.

The corrected four-center wrappers differ from older baseline, proposed and SOTA wrappers in format handling. Do not attribute every cross-design full-format accuracy difference solely to the mantissa/core architecture.

## Baseline and SOTA comparison scope

The runner includes `RTL_base`, original proposed and four implementations under `RTL_SOTA`: AMPPS, OPACT, PCTM and scaleTRIM. Their local README/RTL files define the tested implementations. They have not all been independently established as bit-exact reproductions of the corresponding publications; treat the labels as repository implementation identities.

| Family | Implemented approximation mechanism | Configuration interpretation |
| --- | --- | --- |
| Base | Mask-selected correction terms `delta_f0…delta_f5` | Six levels, L0–L5 |
| AMPPS | Approximate partial-product speculation | L0/L1 use S2, L2 S3, L3/L4 S4, L5 S6; wider extension is repository-specific |
| OPACT | Approximate low-significance compression with an exact upper portion | Increasing approximate low columns; inspect RTL for exact mask mapping |
| PCTM | Partial carry truncation | L0/L1 high-accuracy PCTM8, then T8/T10/T12/T15 |
| scaleTRIM | Leading-one normalization, truncation and segment correction | L0→L5 reduce retained precision and compensation segments |

The numerically best level need not be monotonic across wrappers. Select a specific level and preserve its actual quality/PPA pair when comparing hardware.

## Verification architecture and coverage

The main [run_testbenches.py](../run_testbenches.py) registry contains **204 jobs**:

| Group | Configurations |
| --- | --- |
| Baseline: six levels × five formats | 30 |
| Original proposed: five formats | 5 |
| Four SOTA families: six levels × five formats each | 120 |
| Selected-region and four-computation: five formats each | 10 |
| Normalized core: baseline six levels × two widths | 12 |
| Normalized core: original, selected, quad × two widths | 6 |
| Pipelined four-computation: five formats + two core widths | 7 |
| Runtime power-mode pipeline: high/low × (five formats + two core widths) | 14 |
| Total | 204 |

Icarus Verilog compiles isolated top modules with SystemVerilog enabled (`-g2012`). Isolation matters because multiple design directories intentionally use the same module names. The canonical benches use common stimulus; `--legacy-benches` is retained for compatibility and should not silently replace a controlled comparison.

**Eight-bit full formats:** exhaust all `256×256=65,536` raw input pairs, including sign bits and exceptional FP8 encodings. The quad uses the same set once per lane, cyclically offset by `16381` entries: **262,144 lane evaluations but only 65,536 unique operand pairs**. Each simultaneous step drives four independent pairs.

**FP32:** use 65,536 deterministic corner-plus-stratified samples with seed 2026, not exhaustive `2^64` enumeration. A 144-value corner pool combines 12 exponent values, six fraction patterns and both signs; all 20,736 corner pairs precede 44,800 unique stratified random pairs. The generator includes broad raw encodings, normal ranges and balanced exponent combinations to avoid measuring mostly overflow/underflow. Each quad lane sees the same sample set in a different order. This is useful coverage, not a proof over all FP32 values.

**Normalized WIDTH=8:** seven fractional bits give `128×128=16,384` exhaustive pairs per lane; quad produces 65,536 lane records. **WIDTH=24:** use 65,536 common sampled pairs per lane, including 121 shared region-boundary combinations before deterministic random values. Scalar benches also include directed rounding-boundary checks. Quad core stimulus offsets by 4093 entries. The width-24 core and FP32 full-format datasets are different tests.

The Verilog bench checks unknown outputs and records result bits; independent Python models in [parallel_four_support.py](../parallel_four_support.py) reproduce the approximate arithmetic. [format_reference.py](../format_reference.py) separately supplies exact rounded-format references. [validate_four_core_formats.py](../validate_four_core_formats.py) checks both four-center implementations. A model mismatch means an implementation disagreement; a rounded-reference mismatch is an expected approximation statistic unless a case is required to be exact. FP32 special cases are checked separately.

The format validator currently expects the default 65,536-pair setup. If changing sample counts, update or explicitly account for that assumption. The standalone `exhaustive_sweep.py` supports chunked domains/resume and is separate from the default runner; full raw FP32 enumeration is not a practical recommendation.

The repository contains 47 Python test methods across error-distance, format-reference, FP32 vectors, FPGA flow/storage, parallel lanes, tailoring and result-analysis test modules. This is an inventory, not a claim that tests were rerun for this results-documentation update.

## Metric definitions

```text
signed_relative_error_pct = 100 · (observed - reference) / reference
MAPE_pct                  = mean(abs(signed_relative_error_pct))
mismatch_pct              = 100 · differing_results / tested_results
distance_to_TEP            = hypot(X-c_x, Y-c_y)
beam_span_deg              = max(0, max atan2(error_pct, distance))
                             - min(0, min atan2(error_pct, distance))
```

The angle formula is converted from radians to degrees. Zero references are reported separately rather than used as divisors; NaN/nonfinite exclusions are counted explicitly. Raw mathematical reference and rounded-format reference answer different questions. Main rounded NaN comparison accepts both-NaN equivalence; the independent validator additionally checks canonical bit patterns. Core reference uses normalized fixed-scale truncation.

The default beam is the full all-points angular envelope for the dataset, without fitting/subsampling; percentile envelopes are optional descriptive alternatives. Axes use normalized distance and error in **percent**. Rescaling either axis changes the angle. WIDTH=24 plots remain sampled; `plot_error_distance.py` analyzes normalized cores at widths 8/24, not five separate full-format domains. Quad own-region filtering must be labeled when comparing its angles with full-domain error metrics.

VCD switching factor is `DUT bit transitions / (tracked DUT bits × input steps)`. Quad input steps equal lane evaluations divided by four. Aliased VCD IDs are deduplicated and reference scopes excluded. Toggles per product divide by actual lane evaluations. Hierarchy, signal width, zero-reset sequencing and workload all affect this statistic; it is not a physical power model. Scalar core benches reset inputs to zero between cases while quad core benches run continuously. Simulator wall-time and vectors/second describe host execution, not hardware latency or Fmax.

## FPGA implementation, activity and persistence

![Registered implementation and power flow](figures/fpga_measurement_flow.svg)

The [FPGA README](../FPGA/README.md), [runner](../run_fpga_synthesis.py), Tcl files and [boards.json](../FPGA/boards.json) define an out-of-context registered benchmark. Inputs and outputs are registered around the combinational DUT; no external pinout or board bitstream is produced. For the combinational designs, the measured transfer is one cycle between captured input and registered result; added I/O registers are benchmark infrastructure, not a claim that the original RTL contains a pipeline.

| Profile | Part | Initial search period |
| --- | --- | --- |
| ZCU106 | `xczu7ev-ffvc1156-2-e` | 5 ns |
| Artix-35T | `xc7a35tcpg236-1` | 10 ns |
| Artix-50T | `xc7a50tcsg324-1` | 10 ns |

Artix packages/speed grades are selected part profiles; verify them against a physical board before integration. XDC constrains the clock, setup/hold uncertainty, min/max I/O delays and output loading. Clock-placement hints are target-specific. Pin assignments and board I/O standards are intentionally outside this OOC experiment. There are no broad false-path exceptions to hide failing computation paths.

The current flow is **without DSP only**: temporary source copies force `use_dsp="no"`, synthesis also sets the DSP limit to zero, and mapped DSP count is checked. Original RTL is not rewritten by this temporary enforcement. Vivado runs synthesis, optimization, placement, physical optimization and routing, searching periods from 0.5 to 100 ns with a bounded trial count and approximately 0.05 ns resolution. A passing candidate must satisfy setup, hold, pulse-width and constraint/route checks. The maximum passing tested clock is recorded; a budget-limited search is flagged. Core datapath delay and full constrained period are distinct fields.

Activity processing uses source VCD input transitions to build up to 65,536 known-state replay vectors. The actual post-route netlist is simulated with maximum-delay SDF at the accepted clock. A warm-up interval and drain cycles bracket activity collection. The gate-level VCD becomes SAIF for the implemented hierarchy, and Vivado annotates that SAIF before power reporting. Default acceptance requires at least **95% annotation coverage** and no more than **0.1% unknown physical-net time**. This is stronger than simply feeding behavioral VCD into an unrelated routed instance, but current failures show it is not yet fully validated for every case.

Power is estimated at each design’s own achieved clock and nominal ambient 25°C; process/voltage/settings are recorded by Vivado. It is not a physical rail measurement. Supply XML is used for sufficient dynamic-power precision. Whole-device static/total power should not be interpreted as isolated core energy. Dynamic energy per product is `P_dynamic[W] × period[ns] × 1000 / occupied_lanes`, with the report assuming peak full occupancy. Comparing power at different clocks is a performance-point comparison, not a common-frequency comparison.

`--jobs 18 --threads 1` runs up to 18 independent pipelines, each with one requested Vivado thread. More threads per process can oversubscribe the host; job count is not a promise of linear speedup. Each pipeline uses isolated directories, and the coordinator serializes CSV commits and cleanup. A global runner lock prevents conflicting FPGA coordinators. For each configuration the flow retains reports and placement/routing images, commits the CSV durably, deletes transient DCP/netlist/SDF/waveform/project data and then reuses the slot. The source simulation VCD is separate and remains available. Historical deleted workspaces cannot be reopened; regenerate a specific run if a checkpoint is required.

Images render physical primitive positions and routed-PIP occupancy from the final implementation. They are not board photographs, fabricated schematics or measurements from a programmed device. Image-generation failures are retained as failures, not replaced by decorative diagrams.

## Reproduction and troubleshooting

From the repository root:

```bash
python3 Multiplier/run_testbenches.py --list
python3 Multiplier/run_testbenches.py --compile-only --jobs 18
python3 Multiplier/run_testbenches.py --jobs 18
python3 Multiplier/validate_four_core_formats.py --design all --jobs 18
python3 Multiplier/plot_error_distance.py --include-parallel --jobs 18
python3 Multiplier/run_fpga_synthesis.py --jobs 18 --threads 1
```

Dependencies include Python 3, NumPy/Matplotlib, Icarus (`iverilog`, `vvp`) and, for FPGA, a configured Vivado installation with target-device support and its simulator tools. The scripts resolve design paths from their own locations. If launching inside a testbench subdirectory, use the script’s absolute path or first change to the repository root; appending `Multiplier/…` to an arbitrary working directory recreates the earlier file-not-found error.

Use runner `--help` for filters and analysis-only options. Compile-only checks elaboration and syntax but does not generate numerical/error/power results. Analysis-only needs existing simulation CSV/VCD evidence. Legacy benches and historical partial sweeps are not interchangeable with the current canonical dataset. Never run `--clean-only` merely to refresh tables; it removes persistent FPGA generated output and summary rows.

For high FP32 errors, first distinguish format/exponent/special-value failures from quantized core error. For missing power, inspect `fpga_error`, annotation coverage, unknown-time fraction and retained logs. Do not relax thresholds simply to fill the CSV. For apparent quad area/speed wins, compare total LUTs, throughput, occupancy and numerical quality together. When changing widths, formats or sampling, regenerate source/stimulus fingerprints, independent-model validation and the applicable numerical coverage before publishing new conclusions.
