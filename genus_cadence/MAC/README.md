> Final pending-design update: [PENDING_DESIGNS_UPDATE.md](PENDING_DESIGNS_UPDATE.md). All 40 RTL/VCD packages refreshed, including the compact pipelined FP32 kernel.

> Latest RTL revision: see [COMPACT_MAC_REWRITE.md](COMPACT_MAC_REWRITE.md). The current exported FP32 external MAC measures 16,087 generic cells; earlier counts below are historical. Genus worker-launch behavior remains to be verified.

# Genus MAC input package

40 existing MAC configurations: four architectures, five number formats, and two accumulation modes. This package uses the Accelerator source copies, not the separately updated Multiplier sources.

| Architecture | Lanes | Formats | Accumulation modes | Bundles |
| --- | --- | --- | --- | --- |
| Original proposed | 1 | Unsigned, signed, fixed, FP8 E4M3, FP32 | local and external | 10 |
| Selected four-region | 1 | All five | local and external | 10 |
| Independent four-computation | 4 | All five | local and external | 10 |
| Pipelined four-computation | 4 | All five | local and external | 10 |

No baseline, SOTA, or runtime power-mode MAC is included: these architectures are not implemented in the existing MAC runner.

## Layout and RTL conventions

Each configuration has `rtl/<design>/<design>.v`, `constraints/<design>/<design>.sdc`, and `vcd/<design>/<design>.vcd`. The design folder, RTL filename stem and top module match. The RTL file embeds uniquely namespaced dependency modules. Defaults are specialized to the format, lane count and accumulation mode. Unsigned/signed/fixed inputs are 8 bits, FP8 inputs are 8 bits and FP32 inputs are 32 bits; integer/fixed accumulators are 24 bits, floating accumulators are FP32. MAX_TERMS is 256 and fixed-point DEC_POINT_POS is 4, as in existing tests.

The export preprocesses MAC_QUAD/MAC_PIPE, removes parameter-check initial blocks, elaborates parameters and lowers procedural logic with Yosys into portable Verilog-2005. Arithmetic, ports and register behavior are preserved. No FPGA shell or extra pipeline is added. Dependencies are elaborated, so preserve this fixed configuration rather than overriding exported parameters. Debug product ports are retained, as in the source interface.

## Timing and waveform interpretation

All 40 SDC files are byte-identical to the clean multiplier package: 1.000 ns clock target, 0.100 ns input/output delays, 0.050 ns uncertainty, 0.020 ns transition. Every MAC has a real clk port. These are synthesis targets, not measured timing closure.

The copied VCDs are the existing verified MAC testbench waveforms with a **10 ns stimulus clock**. Timestamps are preserved; they have not been relabeled as 1 ns activity. Use the correct activity timescale during power analysis and report the activity workload rate separately from the synthesis target. Generate new 1 ns testbench activity if power comparison at 1 GHz is required.

VCD source scope is `mac_tb.dut`; configure the Genus VCD scope accordingly. The existing testbench uses `$dumpvars(1,dut)`: boundary signals are present, internal cell activity is not comprehensively captured. Genus must propagate/estimate that activity; inspect annotation coverage, unmatched signals and power warnings. Do not describe this as fully annotated internal switching power.

Each VCD was checked against its activity manifest, and all source hashes in that manifest were checked against the packaged source revision. `manifest.json` records paths, hashes, source provenance and validation. No old Genus results were copied here.

## Validation and reproduction

All 40 bundles pass Yosys hierarchy/process/driver checks and standalone Verilog-2005 elaboration. Each also passes a 267-cycle, bit-identical source-versus-export trace comparison with deterministic independent operands, bubbles, clear/last controls, mid-stream reset and pipeline drain. This is an export regression, not exhaustive MAC verification or ASIC timing closure.

From the repository root:

```bash
python3 genus_cadence/MAC/build_mac_bundles.py
python3 genus_cadence/MAC/check_bundles.py
```

Building reuses existing MAC VCDs and fails if their source provenance is stale. Source RTL and testbenches are unchanged. For synthesis, copy this package and use your external Genus Tcl flow and technology-library setup. They are not included here. Use each folder name as its top module and create required output directories before writing reports.


## Latest RTL revision

See [RTL_COMPLEXITY_OPTIMIZATION.md](RTL_COMPLEXITY_OPTIMIZATION.md) for the verified FP32 accumulator simplification and refreshed VCDs. Existing Genus reports predate this revision; ST-120 avoidance has not yet been verified in Genus.
