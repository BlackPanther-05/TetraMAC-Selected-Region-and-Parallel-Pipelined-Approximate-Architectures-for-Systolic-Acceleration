# Concurrent DSP-free FPGA analysis

`Multiplier/run_fpga_synthesis.py` covers every design, format, configuration
level and normalized core bench registered by `run_testbenches.py`. The default
matrix is 204 jobs x 3 FPGA targets = **612 DSP-free configurations**.
No multiplier RTL or original simulation CSV/VCD is deleted or edited.

## Run from the repository root

```bash
source "$VIVADO_ROOT/settings64.sh"

# Inspect the queue without running tools or writing results.
python3 Multiplier/run_fpga_synthesis.py --list

# All designs and targets: up to 18 independent configurations concurrently.
python3 Multiplier/run_fpga_synthesis.py --jobs 18 --threads 1

# Optional: restrict to the four-output design.
python3 Multiplier/run_fpga_synthesis.py --design four-computation --jobs 18 --threads 1
```

Existing simulation VCDs are required for power stimulus. If missing, generate
only those simulations with `run_testbenches.py` before starting the FPGA queue.
`--jobs` controls concurrent isolated configurations (default **18**). `--threads`
controls each Vivado/XSim process, from 1 to 8 (default **1**). Eighteen jobs with
one thread is the recommended starting command; raising both settings increases
CPU, RAM and temporary disk demand. Use `--jobs 1 --threads 8` for the sequential,
lower-storage mode.

Each job has its own workspace. A slot is reused only after that job's reports
are archived, its CSV row is committed and its temporary workspace is removed.
The coordinator serializes result commits and image rendering is protected from
Matplotlib thread races. At most `--jobs` configurations are active or awaiting
commit/cleanup; this bounds their number, not their size. Eighteen jobs can still
use substantially more disk space than one job. A runner lock prevents a second
independent queue from resetting or sharing the same FPGA output folder.

## Targets and constraints

| Target key | Default part | XDC |
| --- | --- | --- |
| zcu106 | xczu7ev-ffvc1156-2-e | constraints/zcu106.xdc |
| artix35t | xc7a35tcpg236-1 | constraints/artix35t.xdc |
| artix50t | xc7a50tcsg324-1 | constraints/artix50t.xdc |

Use `--boards` to restrict targets and `--zcu106-part`, `--artix35t-part` or
`--artix50t-part` to override a full package/speed-grade part name. The Artix
packages/speed grades are defaults because only XC7A35T / XC7A50T were supplied.

The multipliers are combinational. A generated wrapper registers every input
and result, preserving all four independent lanes of the parallel design.
Each XDC has explicit clock, setup/hold uncertainty, minimum/maximum I/O delay,
loading and upstream global-clock source constraints. Inputs launch on falling
edges; datapath registers use rising edges. Maximum input/output delays are
20% of the clock period, minimum delays 0.1 ns and output load 0.05 pF.
These are declared IP benchmark assumptions, not measured PCB timings.

The flow is **registered out-of-context characterization on the selected FPGA
part**, not physical-board testing or a board-ready bitstream. OOC I/O routing
is estimated. A complete board system additionally needs the exact interface,
pinout, voltage standards and clock-generation design. No guessed package-pin
assignments or blanket timing exceptions are added.

Only `without_dsp` is supported. Copied RTL attributes are set to `use_dsp="no"`,
synthesis uses `-max_dsp 0`, and any nonzero mapped DSP count fails validation.
The source RTL remains unchanged. `--dsp with_dsp` is rejected.

## Storage lifecycle

For each design/target configuration:

1. Create one temporary workspace with copied RTL, constraints and input vectors.
2. Search the routed clock period (default bounds 0.5..100 ns, ten trials,
   0.05 ns tolerance). Retain the best passing checkpoint and the current trial;
   discard losing checkpoint/netlist/SDF/project caches immediately. Keep their
   small text reports for the final archive.
3. Export the winning physical placement and routed PIP tile data; render the
   final `placed_and_routed.png` in the permanent images directory.
4. Replay input states from the original VCD through the winning post-route
   timing netlist with maximum-delay SDF. Convert its VCD to SAIF, excluding
   startup/warmup and primitive-model-only internals using the real net list.
   Import that SAIF into the same routed checkpoint and run power analysis.
5. Copy timing/resource/power reports, diagnostics, manifest, constraint snapshot
   and search history to the permanent reports directory. Logs larger than
   1 MiB retain their final 1 MiB, with an explicit truncation notice.
6. Atomically commit the result to the **existing**
   `Multiplier/Results_Analysis/comparison.csv`. This happens before deletion.
7. Delete the entire temporary workspace, including projects, checkpoints,
   netlists, SDFs, VCDs, SAIFs, WDBs and simulator caches. Update
   `fpga_cleanup_status=deleted` in the CSV, then reuse that job slot for the next configuration.

Failed tool/power runs also retain available images, reports and diagnostic
summaries before cleanup. Their failures remain failures; missing power is not
replaced with zero. An archive or CSV-write failure stops the queue and retains
uncommitted work. A cleanup failure is recorded and also stops the queue, so
unused builds cannot accumulate silently. Ctrl+C terminates the active tool
process group; the interrupted run is archived/committed/cleaned and all active workers are drained before the queue
stops. A hard kill/power failure may leave up to `--jobs` workspaces behind.

```
FPGA/
  boards.json
  constraints/                      preserved source configuration
  tcl/                              preserved source scripts
  work/<target>/without_dsp/<job>/<timestamp>/
                                    temporary; deleted after CSV commit
  reports/<target>/without_dsp/<job>/<timestamp>/
    manifest.json, result.json, board.xdc, frequency_search.json
    trial_*/                        retained text timing/resource reports
    activity/                       retained waveform summary and tool logs
    power.rpt, power.xml, power_metrics.json, saif_annotation.rpt, ...
  images/<target>/without_dsp/<job>/<timestamp>/
    placement.csv, routed_tiles.csv, placed_and_routed.png
```

The image depicts actual final placed primitive locations and actual routed-PIP
tile occupancy for that FPGA target. It is an implementation map, not a physical
board photograph or a Vivado GUI screenshot. The checkpoint is deliberately
removed after image/report collection, so interactive checkpoint reopening is
not available after cleanup; rerun that configuration if needed.

## CSV and quality checks

The main comparison CSV preserves simulation accuracy rows and upserts one
`record_type=fpga` row per configuration. It records tested frequency, routed
register-to-register delay, setup/hold/pulse slack, LUT/FF/DSP/BRAM/carry counts,
power/energy, SAIF coverage/confidence, hashes, permanent image/report paths
and cleanup status. Deleted checkpoint/project/SAIF link fields are cleared.
`fpga_work_dir` remains a provenance string; `fpga_report_dir` is the permanent
location. A per-run `result.json` is also retained there.

A passing period requires setup, hold, pulse width, routing and constraint
coverage checks. `hardware_fmax_mhz` is the highest passing **tested** point in
the bounded search, not proof of an absolute maximum. The separately labelled
core-Fmax estimate extrapolates from core slack. Resource totals include the
wrapper registers and all four lanes where present; ideal products/cycle is
four for the independent-lane design, one otherwise.

Power is evaluated at that configuration's tested operating frequency, maximum
process and ambient 25 C by default (`--ambient-c` overrides). Post-warmup unknown
physical-net waveform time must not exceed 0.1%, and SAIF must annotate at least
95% of design nets by default. These checks remain enforced; this storage change
does not relax the earlier failed power runs into passing results. Investigate
unknown waveforms or missing annotations using the preserved diagnostics.
Dynamic watts use the XML supply-table precision to preserve sub-mW values;
total/static watts retain Vivado's summary precision. Power is a routed-tool
estimate, not a measured board wattage. Dynamic energy/product assumes every
lane is occupied continuously.

## Explicit reset and preparation

To remove *all generated FPGA output*, including saved images/reports and old
FPGA rows, without running synthesis:

```bash
python3 Multiplier/run_fpga_synthesis.py --clean-only
```

This preserves scripts, constraints, original RTL, simulation CSV/VCDs and
simulation rows. Old FPGA summary rows are archived in the small
`Results_Analysis/fpga_previous_summary.csv` before the main CSV is reset.
The previous generated FPGA artifacts were already cleared when the storage-saving workflow
was installed; another reset is not required for the fresh run.

`--prepare-only` is an explicit inspection mode: it prepares a workspace without
running Vivado or changing the CSV, and retains that prepared workspace. Normal
execution always uses the automatic commit-and-clean lifecycle above.

Storage/order tests use mocked tool calls; no FPGA synthesis is launched by
those tests. All generated wrappers can be inspected through `--list` and the
retained report manifests after actual execution.

## Pipeline run recorded — 3 November 2026 documentation update

The new `four-computation-pipeline` and `four-computation-pipeline-core` jobs contribute 21 target configurations. All have routed timing/resources/images; five passed power validation and 16 failed activity checks. The full live FPGA matrix has 256 passed and 314 failed flows. See the [pipeline results report](../Documentation/PIPELINE_FPGA_RESULTS.md) for measured values and the [complete appendix](../Documentation/ALL_RESULTS.md) for evidence paths. Native pipeline stages remain inside the existing input/output-registered benchmark; replay warm-up/drain accounts for them. No thresholds were relaxed and no new implementation was launched for this documentation update.

## Runtime high/low-power pipeline

Select `--filter four-computation-pipeline-power-` for the 42 new configurations. Both builds retain the mode as a runtime input; the replay bench drives high or low. Physical lanes remain four, but throughput/energy normalization uses four products per clock in high mode and two in low mode. See the [power-mode README](../RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/README.md). FPGA clock-enable gating and operand isolation reduce switching opportunities; actual power savings remain to be measured.
