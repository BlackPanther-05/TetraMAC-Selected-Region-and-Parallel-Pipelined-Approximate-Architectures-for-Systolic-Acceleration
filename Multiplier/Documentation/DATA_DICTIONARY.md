# Result schema and evidence guide

The [frozen comparison](data/comparison_snapshot.csv) preserves all live CSV columns. Use this dictionary to avoid interpreting a simulator metric as a physical hardware measurement. The main file combines simulation rows and FPGA rows; join FPGA to its source simulation job, not just to the design family.

| Column family | Meaning and comparison rules |
| --- | --- |
| `job`, `design`, `format` | Unique configuration identity, family and wrapper/core category. Level and width may be encoded in the job name; use that full identity. |
| `record_type` | `fpga` for implemented hardware rows; empty for simulation rows in this snapshot. |
| `status`, `fpga_status` | Main status uses simulation `passed` or FPGA-prefixed status; FPGA-specific status is `passed`/`failed`. Completion is distinct from mathematical exactness. |
| `csv_file`, `vcd_file` | Original simulation numerical trace and switching trace. Usually absolute workspace paths; regenerate if moved or deleted. |
| `recorded_samples`, `samples`, `relative_samples` | Total recorded results, usable finite rows and nonzero relative-error denominators; these counts can differ. |
| `mape_pct`, `mae`, `max_abs_error`, `mismatch_pct` | Error against the benchmark’s mathematical/core reference. Floating-point nonfinite exclusions and zero-reference cases are separate. |
| `rounded_*` | Comparison against exact multiplication rounded to the wrapper’s output format. MAPE, mismatch and denominator counts are separate statistics. |
| `normal_fp32_pairs`, `normal_fp32_mape_pct` | Subset whose exact rounded FP32 result is normal; not simply “normal inputs.” |
| `nonfinite_*`, `invalid_rows`, `zero_reference_errors` | Exclusion/exception counters. Never infer these counts from MAPE alone. |
| `coverage_status`, `fp32_target_pairs`, `fp32_seed`, `stimulus_sha256` | Dataset coverage and reproducibility metadata. Sampled FP32 is not exhaustive. |
| `parallel_lanes`, `pairs_per_lane`, `parallel_input_steps`, `lane_report` | Quad occupancy/accounting. Four lane results per step; per-lane summaries prevent an aggregate from hiding one weak lane. |
| `model_mismatches` | Disagreement with independent approximate arithmetic, distinct from disagreement with exact multiplication. |
| `dut_bits`, `dut_bit_toggles`, `unknown_bit_changes`, `switching_factor` | RTL VCD signal statistics under tracked scope and stimulus; hierarchy/bit-count normalization matters. |
| `switching_scope`, `switching_denominator`, `dut_toggles_per_product` | Explicit scope, normalization and work accounting. Do not equate a normalized factor to watts. |
| `simulation_wall_seconds`, `simulation_vectors_per_second`, `concurrent_workers` | Host/runtime behavior, affected by concurrent jobs; not hardware delay/throughput. |
| `hardware_fmax_mhz`, `fpga_period_ns` | Maximum passing tested routed clock and its period. Missing on timing failures; search budget/resolution limits apply. |
| `hardware_delay_ns`, `fpga_worst_path_delay_ns`, `fpga_core_*` | Implemented delay/core slack and estimated core limit. Not interchangeable with full constrained clock period. Read `fpga_timing_scope`. |
| `fpga_wns_ns`, `fpga_whs_ns`, `fpga_wpws_ns` | Worst setup, hold and pulse-width slack. Passing timing requires all applicable checks plus route/constraint validation. |
| `fpga_luts`, `fpga_flip_flops`, `fpga_dsps`, `fpga_brams`, `fpga_carry_cells` | Resources of the registered implemented benchmark, not just the arithmetic submodule. Current accepted mappings are DSP-free. |
| `fpga_board`, `fpga_part`, `fpga_dsp_mode`, `fpga_vivado_version` | Exact target/implementation context. Part family alone does not specify package or speed grade. |
| `fpga_search_status`, `fpga_search_resolution_ns` | Bracketed versus trial-budget-limited search and frequency-search resolution. |
| `fpga_products_per_cycle`, `fpga_peak_products_per_second` | Ideal peak work rate, assuming occupied lanes. No scheduling/backpressure overhead is modeled. |
| `fpga_dynamic_power_w`, `fpga_static_power_w`, `fpga_total_power_w` | Vivado activity-driven estimates. Whole-device static power and high-precision dynamic rail sums have different reporting precision. |
| `fpga_power_frequency_mhz`, `fpga_ambient_c`, `fpga_power_confidence`, `fpga_power_precision` | Operating point, ambient condition and tool reporting context. Compare common frequency if that is the intended question. |
| `fpga_dynamic_energy_pj_per_product` | Dynamic watts × period ns × 1000 / products per occupied cycle. Full quad occupancy is assumed. |
| `fpga_saif_*`, `fpga_activity_*`, `fpga_source_vcd` | Activity source, replay vectors, hierarchy annotation coverage and unknown-time validation. Deleted SAIF paths are provenance, not promised retained files. |
| `fpga_rtl_sha256`, `fpga_constraints_sha256`, `fpga_stimulus_sha256` | Historical generated RTL/wrapper, XDC and replay-stimulus fingerprints from the actual run. |
| `fpga_image`, `fpga_report_dir`, `fpga_power_report` | Persistent physical image/report evidence where present. A reported directory can survive a failed downstream stage. |
| `fpga_project_dir`, `fpga_work_dir`, `fpga_checkpoint`, `fpga_saif_file` | Transient workspace locations. Current cleanup deliberately removes their contents after reporting. |
| `fpga_cleanup_status`, `fpga_build_artifacts_retained` | Recorded disposition of generated projects/waveforms/checkpoints. |
| `fpga_error` | Stage diagnostic. Missing power due to validation is not zero power and does not automatically invalidate existing arithmetic simulation. |

## Artifact lifecycle and portability

The handover’s CSV snapshot is byte-for-byte copied from the live comparison; its SHA-256 is in [manifest.json](data/manifest.json). The manifest also records current RTL, testbench, runner, test, Tcl, board-profile and XDC file fingerprints. Those per-file hashes use a different convention from the runner’s aggregate generated-RTL hash and should not be compared directly as equal values.

Small format-validation, angle, per-lane and historical generic-area summaries are copied into `data/`. Large simulation CSVs/VCDs and FPGA reports/images remain in their existing directories. The Markdown appendix converts retained report/image paths to repository-relative links, while the frozen CSV preserves original absolute provenance. To transfer the entire evidence set to another computer, copy `Simulation_Results/`, `vcd/`, `FPGA/reports/`, `FPGA/images/`, the source tree and this documentation together. Generated checkpoints and gate-level waveforms were already deleted and require a new run if needed.

Snapshot tables are rounded for readability; perform numerical post-processing on the full-precision CSV. Do not add historical refinement rows to the current matrix or compare “best level” accuracy with a different level’s hardware. If the live results change, deliberately regenerate the documentation snapshot and review the narrative conclusions before sharing it as a new handover revision.

## Pipeline snapshot update — 3 November 2026

The current frozen CSV has 577 rows: seven pipeline simulation rows and 570 FPGA rows. The [archived 2 November snapshot](data/archive_2026-11-02/comparison_snapshot.csv) preserves the earlier 183 simulation and 549 FPGA rows. Do not merge these files without deduplicating job identities and retaining provenance. The combined accuracy table explicitly labels older simulation evidence; the current appendix lists only current rows. New `pipeline_stages` and `pipeline_clock_cycles` fields identify the native stage count and simulated cycles, including bubbles/reset/drain. Clocked-DUT switching includes registers and control signals and cannot be directly equated with the combinational switching denominator.
