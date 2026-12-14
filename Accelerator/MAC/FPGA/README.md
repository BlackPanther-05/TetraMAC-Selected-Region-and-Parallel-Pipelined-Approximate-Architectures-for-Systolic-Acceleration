# MAC FPGA characterization and activity-driven power

This flow characterizes the four copied proposed multiplier/MAC designs across all five datatypes, using both local accumulation and token-associated external partial sums. All implementations are **without DSPs**. The defaults select 40 MAC configurations × 3 targets = 120 independent configurations. It creates registered out-of-context IP implementations, not board-programming bitstreams or physical rail-power measurements.

## Targets and constraints

| Profile | Part | Initial search period |
| --- | --- | --- |
| zcu106 | xczu7ev-ffvc1156-2-e | 5 ns |
| artix35t | xc7a35tcpg236-1 | 10 ns |
| artix50t | xc7a50tcsg324-1 | 10 ns |

[boards.json](boards.json) and [constraints](constraints/) use the multiplier flow's profiles. Artix entries identify FPGA package/speed-grade targets, not validated board pinouts. Override parts with `--zcu106-part`, `--artix35t-part` or `--artix50t-part` followed by a complete valid Vivado part name.

Constraints create `benchmark_clk` using the trial period. Setup/hold uncertainties are 0.100/0.040 ns for ZCU106 and 0.150/0.050 ns for Artix. Falling-edge input launch uses maximum delay 0.20×period and minimum delay 0.100 ns; output delay is 0.20×period maximum and 0.100 ns minimum. Output load is 0.050 in design capacitance units. Clock source hints are inherited from the multiplier OOC flow. There are no invented board pins, broad false paths or power-gating primitives.

The benchmark shell registers all MAC inputs and outputs; reported resources/power include these registers. In particular, native MAC result latency gains an input and an output boundary for measurement. Native architecture latency remains documented in [the MAC interface guide](../README.md). Clock frequency is not a claim of application throughput.

## Complete activity path

1. The Icarus functional MAC testbench creates `build/<job>/activity.vcd` using `$dumpfile`/`$dumpvars`. Depth-one DUT signals include the operands, reset, per-lane valid, clear/last and partial sums. The validated activity manifest fingerprints this VCD, copied multiplier RTL, MAC RTL and testbench.
2. Preparation checks the manifest against current sources and requires the matching passing, VCD-enabled simulation row. Source changes require rerunning that testbench.
3. VCD replay extracts one complete input snapshot on **every rising clock edge**. Identical states, idle cycles and independent lane controls are retained. Changed-state extraction would corrupt a sequential MAC's schedule and is not used here. By default up to 65,536 cycles are replayed; this is an activity window, not a claim that every exhaustive functional-test pair appears in the power window.
4. Vivado synthesizes, places and routes each trial. `-max_dsp 0` and copied source attributes enforce DSP-free implementation. The search defaults to 0.5–100 ns, at most 10 routed trials, and 0.05 ns bracket tolerance. A passing trial requires constrained setup/hold/pulse-width timing and no unrouted nets. Results are the best passing **tested** period, not a globally proven maximum frequency.
5. The selected routed netlist and maximum-delay SDF run in Vivado `xvlog`/`xelab`/`xsim`. The simulator records `activity/routed.vcd` from the actual implemented DUT nets. The testbench first holds reset through FPGA GSR release and a warmup, then replays the clocked snapshots and drains the pipeline.
6. The converter produces `activity/routed.saif`, excludes warmup and restricts activity to actual implemented net names. Vivado `power.tcl` reads this SAIF into the routed checkpoint before `report_power`. The functional RTL VCD is **not** directly annotated onto the optimized routed design.
7. Power estimates are accepted only with known transitions, no more than 0.1% unknown physical-net time and at least 95% matched design-net annotation. Rejected measurements retain diagnostics; they do not become zero power or a valid energy estimate. The operating assumption is maximum process and ambient 25 °C by default, overridable with `--ambient-c`.

[mac_fpga_support.py](../mac_fpga_support.py) adapts the established [multiplier engine](../../../Multiplier/run_fpga_synthesis.py), including its timing/resource parser, VCD-to-SAIF converter and full-precision XML supply-power calculation. MAC-specific Tcl is stored in [tcl](tcl/). The shared engine must remain available in this repository.

The flow performs routed activity simulation and annotation checks; it does not currently compare every routed numerical result against a golden scoreboard. The pre-run functional scoreboard and structural tests provide separate correctness evidence. Review SDF/simulator diagnostics and rejected power cases before publishing measurements. No Vivado implementation run was launched when adding this flow.

## Throughput and energy accounting

Peak MAC-update capacity is `LANES × frequency` outside fill/drain, assuming independent work and no bubbles. An update is one lane's multiplication followed by its accumulation update, not a completed dot product or a four-lane reduction.

The gate testbench also counts actual `out_valid` updates during the SAIF measurement interval. Dynamic energy is calculated using measured completed work:

\[
E_{\mathrm{dyn}}\,[\mathrm{pJ/MAC\ update}]
=\frac{P_{\mathrm{dyn}}\,[\mathrm W]\;T_{\mathrm{activity}}\,[\mathrm{ns}]\;1000}
{N_{\mathrm{completed\ MAC\ updates}}}.
\]

This accounts for bubbles, reset-related flushes and drain clocks in the same interval used for power. The dedicated CSV field is `fpga_dynamic_energy_pj_per_mac_update`; the existing `fpga_dynamic_energy_pj_per_product` field is an explicit alias because one MAC update consumes one product. It is **not** computed from ideal peak lane occupancy. No energy is emitted when the measurement is rejected or there are no completed updates. Static power is reported separately and excluded from this dynamic-energy metric.

The CSV also records accepted input tokens, completed updates, activity duration, useful update rate, peak capacity, lane count, accumulator mode, target/part, LUTs, FFs, DSPs, BRAMs, carry cells, routed timing/slack, frequency-search status, dynamic/static/total power, activity coverage/confidence, source hashes, errors, image paths and report paths. Measurements at different selected frequencies do not isolate an equal-frequency power comparison.

## Output locations and cleanup

- `../Results_Analysis/mac_comparison.csv`: simulation and FPGA rows, atomically merged under a lock. Existing jobs and multiplier results are preserved.
- `generated/<simulation-job>/`: specialized wrapper source with the correct scalar/quad/pipeline compile-time choices.
- `work/<target>/without_dsp/<job>/<timestamp>/`: disposable Vivado project, routed checkpoint/netlist/SDF, VCD and SAIF.
- `reports/<target>/without_dsp/<job>/<timestamp>/`: persistent timing/resource/power reports, source/activity manifest, diagnostics and result JSON.
- `images/<target>/without_dsp/<job>/<timestamp>/`: placed primitives, routed PIP occupancy and `placed_and_routed.png`. These are physical implementation maps, not board photographs.

Each worker archives reports/images, commits the CSV and only then deletes its disposable workspace before accepting another job. With 18 jobs, at most 18 active workspaces occupy slots. Add `--keep-build` to retain the routed checkpoints, SDF and VCD/SAIF for inspection; the default deletes them after reporting to save disk space. Functional source VCDs stay under `../build` for replay on other targets. `--prepare-only` keeps preparation files and runs no Vivado or CSV update. Persistent reports from failed runs remain available.

Do not manually delete the whole FPGA directory: it contains source constraints/Tcl and saved evidence. Source constraints are copied into each work directory for provenance.

## Commands

First load your installed Vivado environment using its actual `settings64.sh` path, then execute from the repository root. The runner locates `xvlog`, `xelab` and `xsim` next to Vivado. Images require Python `matplotlib` and `numpy`.

All designs, all formats, both accumulator modes, all targets:

```bash
python3 Accelerator/MAC/run_mac_testbenches.py --jobs 18
python3 Accelerator/MAC/run_fpga_synthesis.py --jobs 18 --threads 1
```

Only the pipelined quad, local accumulation (all formats and all targets):

```bash
python3 Accelerator/MAC/run_mac_testbenches.py --design four-computation-pipeline --accumulation local --jobs 18
python3 Accelerator/MAC/run_fpga_synthesis.py --design four-computation-pipeline --accumulation local --jobs 18 --threads 1
```

Restrict an FPGA run to ZCU106 by adding `--boards zcu106`, or to the Artix parts with `--boards artix35t artix50t`. Eighteen concurrent configurations with one Vivado thread each is the default. `--threads 2` permits two threads per Vivado job; 18 such jobs can demand substantial CPU/RAM and need not be faster.

List jobs or prepare without launching implementation:

```bash
python3 Accelerator/MAC/run_fpga_synthesis.py --list
python3 Accelerator/MAC/run_fpga_synthesis.py --design four-regions --format unsigned --accumulation local --boards zcu106 --prepare-only
```

Retain waveforms/checkpoints for one configuration:

```bash
python3 Accelerator/MAC/run_fpga_synthesis.py --design four-regions --format unsigned --accumulation local --boards zcu106 --keep-build --jobs 1
```

Test replay/conversion plumbing without Vivado:

```bash
python3 Accelerator/MAC/test_fpga_flow.py
```
