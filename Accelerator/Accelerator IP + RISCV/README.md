# CVA6-coupled systolic accelerator

The current processor–accelerator integration uses **CVA6**, not PicoRV32.
The simulation top is `CVA6/RTL/cva6_accelerator_sim.sv`; the CPU runner is
`CVA6/run.py`. The older PicoRV32 wrapper and regressions remain as
[legacy reference material](LEGACY_PICORV32.md).

## Architecture

```mermaid
flowchart LR
  CPU[CVA6 RV64] --> AXI[64-bit AXI interface]
  AXI --> RAM[Ideal 2 MiB RAM via DPI]
  AXI --> BRIDGE[AXI to 32-bit MMIO adapter]
  BRIDGE --> CTRL[accelerator_core]
  CTRL --> STREAM[accelerator_stream_array]
  STREAM --> ARRAY[systolic_stream arithmetic mesh]
  CTRL --> STATUS[Status, results, tags and counters]
  STATUS --> BRIDGE
```

`cva6_accelerator_sim` instantiates the upstream `cva6` core, configured as
`cv64a6_imafdc_sv39`. Firmware executes RV64IMAC with hardware multiply;
F/D units are present but unused by these tests. AXI transactions are adapted
to `accelerator_core`'s valid/ready interface, 32-bit registers and byte strobes.
The adapter handles independent AR/AW/W channels, read bursts, IDs and response
retention. Atomic and burst writes are rejected. Firmware polls completion;
CPU interrupts are tied inactive.

| CPU address | Target |
| --- | --- |
| `0x80000000` | Boot and ideal 2 MiB AXI RAM |
| `0x40000000`–`0x40000fff` | Uncached accelerator MMIO |
| `0x20000000` | Simulation exit/host reporting |

The top is a **Verilator simulation platform**, with DPI-backed memory and
reporting. It is not a synthesizable CVA6 SoC or a physical timing/power result.
The assumed shared 1 GHz clock does not establish 1 GHz timing closure.

## Accelerator configurations

| Family | SIZE | TILE | Effective scalar dimension N |
| --- | --- | --- | --- |
| `proposed` | 2, 4, 8 | 1 | 2, 4, 8 |
| `four-regions` | 2, 4, 8 | 1 | 2, 4, 8 |
| `four-computation-pipeline` | 1, 2, 4 | 2 | 2, 4, 8 |

The CVA6 runner measures UINT8, signed INT8, Q4 fixed point and FP8 E4M3FN:
36 family/size/format combinations. It does not run FP32 kernels. Four
arithmetic instances share one CPU simulation build and are selected per run;
this compilation shortcut is not a proposed run-time area/power architecture.
The four-lane tile maps to four C coordinates in a 2×2 spatial block.

`accelerator_core` can also run without a CPU. Its non-FP32 branch uses
`accelerator_stream_array` and the existing streaming mesh; no second
accumulation datapath is introduced. Ownership follows
**load → tag → start → poll → read → acknowledge**. Operand writes and new
starts are rejected while a job is in flight or completion remains unacknowledged.

## MMIO ABI

The accelerator endpoint is processor-independent: `mem_valid`, 12-bit byte
`mem_addr`, 32-bit `mem_wdata`, four `mem_wstrb` byte strobes, `mem_ready` and
32-bit `mem_rdata`. The CVA6 platform supplies its AXI adapter. Requests remain
stable until ready; reads use zero write strobes. See `Software/accelerator.h`.

| Offset | Register |
| --- | --- |
| `0x000` | CONTROL: start, acknowledge, abort |
| `0x004` | STATUS: busy, completed, error |
| `0x008` | INFO: format, tile size, dimension and accumulator width |
| `0x00c` / `0x010` | Task tag / completion tag |
| `0x014` / `0x018` | Native busy cycles / completed count |
| `0x01c` / `0x020` | Error code / IRQ enable |
| `0x100+4*i` | A operands |
| `0x200+4*i` | B operands |
| `0x300+4*i` | C results |
| `0x400+4*i` | Per-output overflow |

## Setup and execution

From the repository root, install Python 3, NumPy, Icarus Verilog, Verilator,
GNU Make, a host C++ compiler, and the RISC-V bare-metal GNU toolchain
(`riscv64-unknown-elf-gcc`, objcopy and objdump). Then:

```bash
python3 'Accelerator/Accelerator IP + RISCV/CVA6/setup.py'
python3 'Accelerator/Accelerator IP + RISCV/CVA6/setup.py' --check
python3 'Accelerator/Accelerator IP + RISCV/CVA6/run.py' --design proposed --size 2 --modes int8 --jobs 1 --compile-jobs 8 --results-dir 'Accelerator/Accelerator IP + RISCV/CVA6/Results/partial_check'
```

For all 36 kernels, omit the design/size/mode filters:

```bash
python3 'Accelerator/Accelerator IP + RISCV/CVA6/run.py' --jobs 2 --compile-jobs 8
```

The pinned upstream CVA6 source is fetched into `vendor/cva6` by the setup
helper. CPU and accelerator fixtures are included under `CVA6/Fixtures/`;
no PicoRV32 build or execution is required by the CVA6 runner.

See [CVA6/README.md](CVA6/README.md) for common-workload tiling,
projection commands, measurement scope and verification. Timed kernels include
MMIO transfers, polling and result writes; boot and golden checks are excluded.
CPU-only kernels use exact native multiplication, while the accelerator uses
the selected approximate multiplier. Each is checked against its own oracle.
Whole-model inference tables are projections, not executed CVA6 inference.

Saved results are under `CVA6/Results/`. Rebuilding records the actual sources,
firmware hashes and tool versions. Saved verification records describe their
original run; a partial rerun replaces the aggregate kernel CSV, so use the full
matrix before regenerating and auditing full projection tables.

## Legacy artifacts

`RTL/accelerator_picorv32.v`, `run_tests.py`, `check_structure.py`,
`Inference/run_estimates.py` and their PicoRV32 results are retained for
historical reproduction. They are not the current CVA6 coupling or CVA6
performance baseline. Likewise, the old OpenROAD CPU/SoC flow synthesizes
PicoRV32 and cannot establish physical CVA6 timing, area or power.
