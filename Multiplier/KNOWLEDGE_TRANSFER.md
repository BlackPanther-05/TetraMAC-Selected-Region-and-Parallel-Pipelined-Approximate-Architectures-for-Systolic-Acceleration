# Approx-T multiplier: knowledge transfer

This handover documents the RTL, numerical contracts, verification infrastructure and measured results, including the pipelined four-computation design. **Updated 3 November 2026** from existing result files; no simulation or FPGA implementation was launched for this documentation update.

The registry now contains **204 simulation configurations and 612 DSP-free FPGA configurations** across ZCU106, Artix-35T and Artix-50T. The live CSV currently retains **seven pipeline simulation rows and 570 FPGA rows**: **256 FPGA flows passed and 314 failed** implementation/activity validation. The [2 November archive](Documentation/data/archive_2026-11-02/comparison_snapshot.csv) preserves the earlier 183 simulation rows. All 21 new pipeline FPGA configurations have timing/resources/images; five passed power validation and 16 failed activity checks. Missing power is not zero. All 570 generated workspaces have recorded cleanup status `deleted`; persistent reports/images remain.

## Reading path

The single-file [complete proposed-design and results report](PROPOSED_MULTIPLIERS_COMPLETE_DESIGN_AND_RESULTS.md) covers all proposed RTL generations, every datatype, the exact FPGA constraints, all proposed measurements and comparison context, followed by full current RTL appendices. It is the most detailed consolidated handover.

The new [runtime power-mode pipeline](RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/README.md) adds fourteen configurations (high/low, five formats and two core widths each). Those jobs are registered but have no measured results yet. High mode advances all lanes; low mode alternates the left and right vertical pairs with clock enables and operand isolation.

For the best recorded baseline/SOTA/proposed results, start with [BEST_DESIGN_COMPARISON.md](Documentation/BEST_DESIGN_COMPARISON.md). It compares all nine families using configuration-matched hardware and explicit accuracy budgets, with independent speed/area/energy choices.

For a component-by-component explanation of the selected four-region RTL, including worked examples and a layperson’s explanation, read the [detailed four-region design report](Documentation/PROPOSED_FOUR_REGION_DETAILED_DESIGN_REPORT.md).

0. [Pipeline FPGA results](Documentation/PIPELINE_FPGA_RESULTS.md): all 21 new implementations, numerical equivalence, clock/area/register tradeoffs and rejected power results.
1. [Design and testbench report](Documentation/DESIGN_AND_TESTBENCH_REPORT.md): equations, RTL structure, interfaces, formats, verification and commands.
2. [Results report](Documentation/RESULTS_REPORT.md): accuracy, switching, timing, area, power, coverage limits and conclusions.
3. [Complete result appendix](Documentation/ALL_RESULTS.md): every simulation and FPGA configuration, with report/image links and failure diagnostics.
4. [Publication-style figure guide](Documentation/FIGURES.md): editable vector diagrams, exports and paper integration.
5. [Frozen comparison CSV](Documentation/data/comparison_snapshot.csv) and [SHA-256 manifest](Documentation/data/manifest.json): full-precision evidence and current source fingerprints.
6. [Data dictionary](Documentation/DATA_DICTIONARY.md): metric definitions, row joins, transient versus retained artifacts and transfer instructions.

The unused configuration-mask ports have since been removed from all three proposed RTL interfaces and their benches. Historical measurements retain their original source hashes; the new pipeline rows record the newer interface. The updated snapshot contains mixed run provenance, not a claim that every recorded implementation matches the current RTL. Arithmetic behavior is unchanged.

## Architecture at a glance

![Architecture variants](Documentation/figures/architecture_variants.svg)

**TEP means Taylor expansion point.** Normalized operands lie in `[1,2)`. The original design uses `(1.5,1.5)`. The four-region design uses `(1.25,1.25)`, `(1.25,1.75)`, `(1.75,1.25)` and `(1.75,1.75)`. The approximation is a linear Taylor base plus a quantized distance-product correction. The operands are the numbers being multiplied; distances from a center are internal correction signals.

The names conceal an important interface distinction:

| Implementation | Inputs / outputs | Center policy | Ideal products/cycle in the registered benchmark |
| --- | --- | --- | --- |
| `RTL_proposed_Approx_t` | One pair / one result | Fixed single center | 1 |
| `RTL_proposed_Approx_t_Parallel_four_regions` | One pair / one result | Select nearby region | 1 |
| `RTL_proposed_Approx_t_Parallel_four_computation` | Four independent pairs / four results | One fixed center per lane | 4, if all lanes occupied |

The selected-region implementation shares the correction arithmetic; it is not four independent full multipliers. The independent-lane design has no arbiter, automatic region router, clock or handshake in its public combinational RTL. A surrounding FPGA benchmark adds input and output registers. Scheduling a pair to its closest fixed-center lane is a separate system-level responsibility.

## Main findings and limits

- Selected-region and independent-lane implementations match the rounded reference for all 65,536 8-bit operand pairs in unsigned, signed, fixed-point and FP8 tests. Fixed-point and FP8 still have representational rounding/saturation error against mathematical multiplication.
- Selected-region FP32 rounded-reference MAPE is **0.00955893%**; four independent lanes average **0.0256505%** under the full-domain per-lane test. Fixed-center lanes also receive out-of-region inputs, explaining this difference.
- Normalized WIDTH=24 MAPE falls from **0.0704205%** in original proposed to **0.0126891%** in selected-region, approximately **81.98% lower**. Full-format and core metrics use different references and should not be substituted for one another.
- For unsigned Artix-35T, original/selected/quad use **171/149/480 LUTs** and reach **88.574/124.471/140.017 MHz**. Quad ideal throughput is **560.067 million products/s**, with four occupied lanes. This is replication with a throughput benefit, not zero-cost parallelism.
- Current FPGA results are out-of-context implemented estimates, not measurements from a programmed physical board. Images show actual placed cells and routed resource occupancy on the target part.
- FP32 activity validation still fails for selected-region and quad power runs on every board. Legacy FP32 wrappers and baseline L5 WIDTH=24 also have numerical anomalies. The report retains these limitations rather than claiming every configuration is validated.

The pipelined four-lane design preserves the existing numerical approximation while improving measured full-format clock frequency by approximately **1.22×–2.13×** relative to the unpipelined four-lane design. It uses more LUTs and registers. Accepted unsigned energy/product is higher, so these results do not establish a blanket energy-efficiency gain.

## Repository map and ownership boundaries

| Location | Purpose |
| --- | --- |
| `RTL_base/` | Configurable baseline and format wrappers |
| `RTL_proposed_Approx_t/` | Original single-TEP core and wrappers |
| `RTL_proposed_Approx_t_Parallel_four_regions/` | Scalar selected-region implementation, guarded core and corrected wrappers |
| `RTL_proposed_Approx_t_Parallel_four_computation/` | Four independent fixed-center cores and format wrappers |
| `RTL_proposed_Approx_t_prallel_four_computation_pipeline/` | Four independent four-stage multiplier pipelines |
| `RTL_SOTA/{AMPPS,OPACT,PCTM,scaleTRIM}/` | Repository implementations of the comparison methods |
| `Test_Bench/`, `tests/` | Verilog benches and Python regression tests |
| `Simulation_Results/`, `vcd/` | Per-vector arithmetic results and activity traces |
| `Results_Analysis/` | Live comparison, validation, angles and historical development studies |
| `FPGA/` | Part profiles, XDC, Tcl flow, persistent reports and placement/routing images |
| `Documentation/` | This handover, frozen evidence and figure sources |

The live [comparison.csv](Results_Analysis/comparison.csv) remains the workflow output. Documentation uses a frozen copy so future reruns do not silently change the captured conclusions. Earlier refinement and tailoring reports describe intermediate versions; prefer the current RTL plus this snapshot when they differ.

## Commands for the next owner

The new [pipelined four-computation multiplier](RTL_proposed_Approx_t_prallel_four_computation_pipeline/README.md) has seven additional registered test configurations. Select only those with `--filter four-computation-pipeline` in the testbench or FPGA runner. Its native clock/valid interface and stage timing are documented in that README. Its FPGA run is now included in the updated results; see the [pipeline results report](Documentation/PIPELINE_FPGA_RESULTS.md).

Run from the repository root. These are instructions for future execution; this handover did not launch them.

```bash
# Discover configurations and compile without running simulation.
python3 Multiplier/run_testbenches.py --list
python3 Multiplier/run_testbenches.py --compile-only --jobs 18

# Simulate and regenerate the live arithmetic/switching comparison.
python3 Multiplier/run_testbenches.py --jobs 18

# Validate both four-center implementations and generate distance/angle plots.
python3 Multiplier/validate_four_core_formats.py --design all --jobs 18
python3 Multiplier/plot_error_distance.py --include-parallel --jobs 18

# Run up to 18 independent DSP-free FPGA pipelines, one Vivado thread each.
python3 Multiplier/run_fpga_synthesis.py --jobs 18 --threads 1

# Refresh documentation only after deciding to capture new live results.
python3 Multiplier/Documentation/build_results_report.py
python3 Multiplier/Documentation/generate_architecture_figures.py
```

An absolute script path works from other directories. `--jobs 18` requests up to 18 concurrent configurations; it does not mean each design has 18 hardware lanes. FPGA workspaces are isolated and automatically cleaned after durable reporting. Do not use `--clean-only` as a routine prerequisite: it removes generated FPGA results/images and corresponding live FPGA summary rows.

Before a publication claim, resolve failed activity annotation, establish equal numerical-format contracts for the SOTA wrappers, investigate the baseline anomaly and compare equivalent accuracy/occupancy/frequency assumptions. Wider parameter values other than the qualified core widths 8 and 24 need fresh validation.
