> **Legacy CPU/SoC scope:** this OpenROAD flow still targets PicoRV32.
> The current processor–accelerator coupling uses CVA6 via the separate
> [CVA6 simulation platform](../Accelerator/Accelerator%20IP%20%2B%20RISCV/CVA6/README.md).
> These physical-flow results are not CVA6 timing, area or power measurements.

# ASAP7 RTL-to-GDS flows

Three independent entry points use a shared runner and the installed **OpenROAD-flow-scripts (ORFS)**. Existing project RTL, Genus constraints, FPGA constraints, and results are not modified. ORFS performs technology synthesis with Yosys, floorplanning, power-grid generation, placement, clock-tree synthesis where applicable, routing, parasitic extraction, final reports, and GDS merging through its `all` target. This follows the [official ORFS design configuration workflow](https://openroad-flow-scripts.readthedocs.io/en/latest/user/AddingNewDesign.html).

## Coverage

| Script | Configurations | Source |
|---|---:|---|
| `run_multipliers.py` | 50 | All 10 existing packaged architecture families × unsigned 8-bit, signed 8-bit, fixed 8-bit, FP8 E4M3, FP32 |
| `run_macs.py` | 40 | All four implemented proposed MAC architectures × five formats × local/external accumulation |
| `run_systems.py` | 181 inventory entries | 45 matrix arrays + 45 streaming arrays + 45 accelerator cores + 45 accelerator/PicoRV32 systems + one standalone PicoRV32 |

Multiplier and MAC sources are the existing self-contained, synthesis-prepared bundles under `genus_cadence/multiplier/rtl` and `genus_cadence/MAC/rtl`. Their bundled configuration defaults and configurable multiplier mask ports are preserved. This evaluates the packaged configuration, not every possible configuration-mask setting. No SOTA/baseline MAC or system architecture is invented where the project does not implement one.

System sources come from `Accelerator/Systollic_Array`, `Accelerator/MAC`, and `Accelerator/Accelerator IP + RISCV`. Original/selected scalar tiles use 2×2, 4×4, 8×8 sizes. Quad pipelined tiles use 1×1, 2×2, 4×4 sizes with equivalent 2×2, 4×4, 8×8 scalar PE grids. Each size covers the five formats. `MAC_QUAD` and `MAC_PIPE` are applied only for quad pipelined sources. Yosys elaborates the fixed parameters into portable Verilog before ORFS technology synthesis; it checks hierarchy, drivers, and absence of latches. The systolic arrays now include array-local pipelined/interleaved PEs; use `run_systolic_arrays.py` for their retiming and netlist replay. Standalone MAC and multiplier sources retain their existing behavior. See [SYSTOLIC_RUN.md](SYSTOLIC_RUN.md).

PicoRV32 alone matches the SoC's RV32I configuration: counters, PCPI, multiplier, divider, and interrupts disabled. Its external memory interface remains exposed. The combined SoC retains its existing **4096-word/16 KiB RAM** by default. RAM maps to standard cells; this flow does not substitute fake SRAM timing/GDS macros. This can dominate SoC area and runtime. `--ram-words` changes the capacity explicitly and is recorded; reduced-capacity runs are different experiments. The default synthesis image is the existing empty `FIRMWARE` parameter: the GDS is not a preloaded executable system. Existing firmware simulation remains a separate verification step.

## Prerequisites and commands

An installed ORFS tree with populated ASAP7 NLDM Liberty, LEF and GDS views, Yosys, OpenROAD, KLayout, GNU Make, Python, and the remaining ORFS runtime dependencies is required. Set `ORFS_ROOT` (default `~/OpenROAD-flow-scripts`). On another machine use `--orfs /absolute/path/to/OpenROAD-flow-scripts` or set `ORFS_ROOT`. No tool installation, library download, or expensive physical run is performed merely by adding these scripts.

From the project root:

```bash
source "${ORFS_ROOT:-$HOME/OpenROAD-flow-scripts}/env.sh"

# Multiplier families: baseline, SOTA, all implemented proposed variants.
python3 OpenROAD/run_multipliers.py --jobs 1 --threads 18

# All existing MAC configurations.
python3 OpenROAD/run_macs.py --jobs 1 --threads 18

# Arrays, accelerator alone, CPU alone, and accelerator + CPU.
python3 OpenROAD/run_systems.py --jobs 1 --threads 18
```

Defaults are one independent design at a time and up to eight threads per design; the commands above explicitly request 18 threads. Not every implementation stage scales to all threads. `--jobs 2 --threads 9` permits two independent flows with a nominal 18-thread total; peak memory scales with parallel designs, especially for FP32 arrays and the standard-cell RAM. The runner never starts 18 large physical flows by default. Each design has its own `WORK_HOME` and Make variables, so concurrent jobs do not share stage outputs.

Inspect and filter before launching:

```bash
python3 OpenROAD/run_multipliers.py --list
python3 OpenROAD/run_macs.py --list
python3 OpenROAD/run_systems.py --list

# Generate inputs/configuration only; does not run place-and-route.
python3 OpenROAD/run_systems.py --prepare-only --no-activity \
  --select 'array_four-computation-pipeline_1x1_fp32'

# One physical run to check the installed toolchain first.
python3 OpenROAD/run_multipliers.py --select RTL_base_Unsigned_int --threads 18

# Subsets of the system family.
python3 OpenROAD/run_systems.py --kind riscv --threads 18
python3 OpenROAD/run_systems.py --kind accelerator --threads 18
python3 OpenROAD/run_systems.py --kind soc --threads 18

# Representative selected-region accelerator only.
python3 OpenROAD/run_systems.py --select accelerator_four-regions_2x2_fp32 --threads 18
```

Patterns are case-sensitive; quote shell wildcards. Build/output paths must be free of whitespace and Make/Tcl metacharacters. Original source paths may contain spaces: system elaboration quotes them and emits sanitized Make inputs. Scripts work regardless of the terminal's current directory.

## Constraints and technology assumptions

- Platform: `asap7`; standard cells: RVT; timing model: NLDM; default corner: **TC**, with `--corner BC` or `--corner WC` available. ORFS selects that corner's Liberty, voltage, and temperature. These are ASAP7 research technology results, not the earlier Genus process or FPGA results.
- Default clock target: **1 ns** (`--clock-period-ns 1`). ASAP7 NLDM Liberty uses **1 ps** timing units. The generated SDC therefore uses a period of **1000**, 100 ps input/output delays, 50 ps uncertainty, and 20 ps data-input transition. A 20 ps clock transition applies to real clocks only; virtual clocks have no transition setting. See the platform's [official ASAP7 configuration](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/master/flow/platforms/asap7/config.mk) and supplied Liberty headers. The script does not reuse Cadence collection commands or incorrectly interpret a period of 1 as 1 ns.
- Sequential blocks get a real clock on the existing `clk` port. Combinational multipliers get a virtual clock and the same I/O timing budgets. No clock port/registers are added to combinational RTL. Synchronous resets remain timed; no broad reset false paths are inserted.
- Core utilization: 35%; placement density: 0.60; aspect ratio: 1; core margin: 2 µm. `--utilization` and `--place-density` override the first two. These are starting settings, not an automatic maximum-frequency or congestion search.
- Clock target is not achieved frequency. Extracted setup and hold slack determine `timing_met`. Raw setup/hold/violations reports and route DRC metrics must also be inspected. Missing metrics remain missing; they are not reported as zero/pass.
- No FPGA DSPs exist in this technology. Arithmetic is mapped to ASAP7 standard cells. Do not compare physical areas or power directly with FPGA resource counts.

## VCD/SAIF and power

Packaged multiplier and MAC VCDs are selected automatically when present. The runner infers a unique `dut`/`uut` scope from each VCD header, records SHA256 identity, preserves original timestamps, and calls OpenSTA `read_vcd -scope ...` after loading the final routed database and extracted SPEF. It writes an activity annotation report and a separate power report. **Direct VCD input is supported; no unnecessary VCD-to-SAIF conversion is performed.** An existing SAIF can instead be supplied through the activity map.

For system jobs, or an explicit scope/activity override, create a JSON file mapping the exact `--list` job name to its waveform:

```json
{
  "accelerator_four-regions_2x2_unsigned": {
    "path": "/absolute/path/to/current_verified/core.vcd",
    "scope": "accelerator_tb/dut"
  },
  "soc_proposed_2x2_unsigned": {
    "path": "/absolute/path/to/current_verified/soc.saif",
    "scope": "soc_tb/dut"
  }
}
```

Use actual scopes from your waveforms, not assumed names. Activity-map paths are resolved against the terminal's working directory; absolute paths are recommended. Supply matching RTL revisions, widths, lane counts and parameter configurations. The runner records waveform identity but does not prove that an arbitrary user-supplied waveform was generated by the current RTL.

```bash
python3 OpenROAD/run_systems.py --kind accelerator soc \
  --activity-map /absolute/path/to/system_activity.json --require-activity --threads 18
```

With `--require-activity`, every selected job must have activity; missing jobs fail explicitly. Without it, jobs without supplied activity run with a labeled **vectorless estimate**. `--no-activity` explicitly requests vectorless power and avoids reading/hashing VCDs. Automatic waveform inference does not invent a scope when multiple DUT scopes exist; use an explicit map to resolve it.

RTL activity does not fully annotate the mapped/routed cell network, particularly after flattening and logic optimization. Review `asap7_activity.rpt`, unmatched-signal warnings and internal activity propagation. These measurements are labeled **RTL activity plus propagated/estimated internal activity**, not fully annotated gate-level power. Preserve each waveform's real 1 ns/10 ns workload timing; no timestamp scaling is done. A 1 ns timing constraint does not make a 10 ns stimulus waveform a 1 GHz workload. Obtain post-route gate-level switching activity and adequate annotation for stronger power conclusions. No energy/product is fabricated from incomplete utilization/workload information.

For runtime power-mode multiplier hardware, primary packaged VCDs represent high mode. To evaluate low mode, supply the corresponding `variants/low` waveform in an activity map, select the five power-mode jobs, and use a separate `--out-dir OpenROAD/outputs/multiplier_low`. Both activity modes should use the same hardware configuration; they are separate workloads, not two new architectures.

## Outputs and resume behavior

Each group writes a separate summary after every job:

```text
OpenROAD/outputs/multiplier/comparison.csv
OpenROAD/outputs/mac/comparison.csv
OpenROAD/outputs/systems/comparison.csv
```

Per-job layout:

```text
<group>/runs/<job>/<configuration-hash>/
  inputs_manifest.json       original source, activity, flow-script hashes
  inputs/
    <top>.v                  synthesis input
    constraint.sdc           ASAP7-compatible timing constraints
    config.mk                independent ORFS configuration
    elaborate.ys             system parameter elaboration, when needed
    postroute.tcl            extracted STA/power reporting, for physical runs
  run.json                   status and summary
  elaborate.log              system elaboration log
  flow.log                   complete ORFS stdout/stderr
  postroute.log              extracted STA/activity/power stdout/stderr
  metrics.json               preserved final-stage ORFS metrics
  work/
    results/asap7/<job>/base/
      6_final.gds            final merged layout
      6_final.odb            OpenROAD database
      6_final.def            placed/routed design
      6_final.v              mapped physical netlist
      6_final.sdc            final constraints
      6_final.spef           extracted parasitics
    reports/asap7/<job>/base/
      asap7_setup.rpt
      asap7_hold.rpt
      asap7_wns.rpt
      asap7_hold_wns.rpt
      asap7_tns.rpt
      asap7_violations.rpt
      asap7_power.rpt
      asap7_activity.rpt     only when activity supplied
    logs/asap7/<job>/base/   original ORFS logs and stage metrics
```

ORFS also saves implementation images when built with GUI support; these are retained in its report tree. The runner does not claim images exist for headless builds. It keeps all implementation files, including final GDS and databases. It neither deletes previous Genus/FPGA results nor auto-deletes new physical results.

CSV includes job/status, target period, real/virtual clock, corner, run paths, area/instances when available, extracted setup/hold slack and setup TNS in **ns**, power components in **W**, timing result, activity basis, wall time, and errors. Power is internal + switching + leakage; dynamic is internal + switching. ORFS default/vectorless power metrics remain in the raw metrics JSON, while CSV power is read from the explicitly regenerated extracted post-route report.

Failed jobs are recorded and the runner continues to subsequent designs. Completed signatures with existing GDS are reused; source/activity/settings/runner or selected ORFS script changes create a new run directory. `--rerun` reinvokes Make in the same directory, so valid stage outputs may remain up to date. Use a new output directory to force a fully independent clean implementation. A per-output lock prevents concurrent runners from corrupting the CSV. CPU thread count is part of the recorded run configuration. Different selected subsets preserve other existing rows in the same CSV.

**GDS production alone is not proof of timing closure, DRC/LVS cleanliness, or foundry manufacturability.** ASAP7 is a predictive research platform. Consult the retained checks and technology limitations before treating results as publication-quality PPA or signoff. No full physical implementation was performed while preparing these scripts.

## Local validation

```bash
python3 -m unittest discover -s OpenROAD/tests -v
```

The tests cover all 226 inventory entries, real/virtual clocks, ns-to-ps constraints, quad pipeline flags, activity scopes, CSV replacement, negative-slack/power parsing, and actual Yosys elaboration/re-read of representative CPU, array, accelerator and SoC configurations. They do not substitute for running the complete physical flow or for arithmetic equivalence testing.
