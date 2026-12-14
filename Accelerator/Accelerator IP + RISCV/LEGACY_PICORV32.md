# Legacy PicoRV32 integration reference

This document records the earlier RV32I wrapper and its historical verification.
The current accelerator coupling and CPU measurements use **CVA6**, documented
in [README.md](README.md) and [CVA6/README.md](CVA6/README.md).
`run_tests.py`, `check_structure.py` and `RTL/accelerator_picorv32.v` remain
legacy tools; their processor results must not be reported as CVA6 results.

# Fixed-array accelerator and PicoRV32 control system

Unsigned INT8, signed INT8, Q4 fixed point and FP8 now use the completed
`systolic_stream` arrays through `RTL/accelerator_stream_array.v`. The MMIO
controller, real PicoRV32 firmware interface and standalone MAC/multiplier RTL
are preserved. FP32 retains its existing `systolic_matmul` branch and is excluded
from this handoff and the default verification selection.

The input architecture document is [Reconfigurable_MAC_Systolic_Architecture_Research_Plan.md](Reconfigurable_MAC_Systolic_Architecture_Research_Plan.md). This implementation supplies its **fixed-array, single-task control baseline**: array integration, local operand storage, safe job ownership, software access, completion, counters, and reproducible verification. It does **not** implement the document's full research architecture. Cluster CUT/STITCH, concurrent tasks, run-time shape selection, ping-pong/DMA storage, context switching, an offline mapper, and bank-aware scheduling remain extensions. Claims of reconfigurability, measured power savings, or ISCA-level novelty require those mechanisms and further evaluation.

## 1. Available configurations

| Build selection | Existing arithmetic family | SIZE choices | TILE | Scalar matrix dimension N |
|---|---|---|---|---|
| `proposed` | Original proposed Approx-T | 2, 4, 8 | 1 | 2, 4, 8 |
| `four-regions` | Selected four-region Approx-T | 2, 4, 8 | 1 | 2, 4, 8 |
| `four-computation-pipeline` | Four independent pipelined computations | 1, 2, 4 | 2 | 2, 4, 8 |

This handoff covers 36 accelerator configurations and 36 matching processor-system configurations: three architectures × three sizes × four non-FP32 formats. Nine legacy FP32 configurations remain outside this validation scope. One architecture and one format are elaborated per build. This avoids synthesizing three complete fabrics and a run-time format mux merely to compare implementations.

| Format selection | FORMAT | Operand width | Accumulator / result | Representation |
|---|---:|---:|---:|---|
| `unsigned` | 0 | 8 | 24 | Unsigned integer |
| `signed` | 1 | 8 | 24 | Two's-complement integer |
| `fixed` | 2 | 8 | 24 | Signed, 4 fractional bits; inherited multiplier rescales before accumulation |
| `fp8` | 3 | 8 | 32 | E4M3FN product; exact scaled-integer accumulation for N≤8, returned as FP32 |
| `fp32` | 4 | 32 | 32 | FP32 approximate multiplication followed by FP32 addition |

Multiplication and addition are separate rounding operations; these are not fused FMAs. Approximate products are intentionally inherited. Signed 24-bit results are sign-extended on the 32-bit software interface; unsigned results are zero-extended. Floating-point results retain their raw encodings.

A four-lane MAC tile is a 2×2 spatial block. Its lanes correspond to four different C coordinates, not four terms that are automatically reduced into a single C. Lane parity is fixed by the existing array: lane 0=(0,0), 1=(0,1), 2=(1,0), 3=(1,1). There is no newly added region dispatcher; inherited extrapolation behavior is preserved for operands outside a lane's nominal region.

## 2. Architecture

```mermaid
flowchart LR
  CPU[PicoRV32 RV32I] --> BUS[Single outstanding native bus]
  BUS --> RAM[16 KiB unified instruction/data RAM]
  BUS --> MMIO[Accelerator MMIO controller]
  MMIO --> AB[A and B operand registers]
  AB --> ARRAY[Completed non-FP32 streaming mesh]
  ARRAY --> C[Existing per-PE accumulator registers]
  C --> READ[Indexed result read mux]
  READ --> BUS
  ARRAY --> STATUS[Sticky completion, tag, counters]
  STATUS --> MMIO
```

`accelerator_core` can be used without a processor. `accelerator_picorv32` integrates exactly one such core with PicoRV32, a unified program/data memory, a small address decoder, and a simulation/host-report register.

### Hardware economy

- The completed streaming mesh owns accumulation. There is no second MAC adder or duplicated partial-sum bank.
- A and B storage contains exactly `2*N*N*WIDTH` data bits: 64/256/1024 bits at N=2/4/8 for 8-bit operands; 256/1024/4096 bits for FP32.
- Operand banks are loaded over a narrow 32-bit host bus and held stable throughout each wave. They directly feed the existing array's injection logic.
- Native integer accumulators use 17/18/19 bits at N=2/4/8, matching the completed streaming arrays. Combinational sign/zero extension preserves the 24-bit MMIO result contract and INFO field. Every legal N-term partial sum fits the native width.
- C is read directly from existing accumulator/FP8-format registers. No `N*N*AW` output-copy bank is added. Software must acknowledge results before launching the next job.
- One shared controller and one outstanding command replace per-PE command queues and replicated instruction decoding.
- The CPU implements RV32I with multiply, divide, compressed instructions, PCPI, and performance counters disabled. It does not duplicate accelerator multiplication hardware.
- Operand and tag writes are rejected while work is in flight. Idle operand storage holds its value, and the existing MAC valid logic controls accumulator updates.

These are structural cost choices, not evidence of minimum achievable silicon area or a particular energy saving. The input register reset network and output muxes still have physical cost. The existing array injection selects stored operands dynamically; A/B storage is deliberately register based, not claimed to infer a single-port SRAM capable of feeding N rows/columns simultaneously. There is no newly implemented clock or power gating.

### Compute and data movement

For row-major inputs, `C[r,c]` accumulates the inherited products `A[r,k]*B[k,c]` for k=0…N−1. A moves east and B moves south through the existing registered forwarding links. Injection is skewed by row/column; aligned operands reach PE(r,c) at wave step r+c+k. All four included formats use one context and one registered neighbor hop per clock. First-product clear and final-product last controls remain owned by the array.

The adapter injects explicit first/last tokens and collects the per-PE final
valid bitmap. Its accepted-start-to-done busy time is `3*N-1+L`, where L is
3 for scalar integer/fixed, 6 for scalar FP8, 7 for pipelined integer/fixed,
and 10 for pipelined FP8. No result-copy bank or additional arithmetic is added.

| Family / format | N=2 | N=4 | N=8 |
|---|---:|---:|---:|
| Proposed / four-region integer and fixed | 8 | 14 | 26 |
| Proposed / four-region FP8 | 11 | 17 | 29 |
| Pipelined integer and fixed | 12 | 18 | 30 |
| Pipelined FP8 | 15 | 21 | 33 |

These are native busy cycles; the pipelined tile sizes are 1/2/4 respectively. MMIO command acceptance precedes the array start, and sticky completion is captured after the array's done pulse. Consequently software latency includes bus transactions and wrapper overhead, not just the compute wave. `CYCLES` counts cycles when the native array asserts busy; it excludes operand loading, result reads, and CPU polling.

### Ownership and reset

The normal sequence is **load → tag → start → wait → read → acknowledge**. A completed job retains C and its completion tag until acknowledgement and the next start. A start issued while busy or while a prior completion remains unacknowledged is rejected. Acknowledgement clears sticky completion/error state; it does not erase operands, results, or lifetime completion count.

The controller also locks ownership during the native done-pulse to sticky-completion handoff. A same-edge abort suppresses completion/counting, and an acknowledgement cannot erase a newly arriving completion. Abort synchronously resets the array and invalidates completion. Operand banks remain available for a retry. Core reset clears operands, control state, counters, and the array. CPU/system reset also resets processor control and bus logic; it does not erase program RAM. Reconfiguration is static at elaboration; no in-flight job can be reinterpreted under a new run-time shape/format.

## 3. Native bus and MMIO

The core has `clk`, synchronous high `rst`, `mem_valid`, 12-bit byte `mem_addr`, 32-bit `mem_wdata`, four byte strobes `mem_wstrb`, registered `mem_ready`, 32-bit `mem_rdata`, and level `irq`.

Keep a request and its address/data/strobes stable until ready. Read data is valid with ready. The master must retire that transfer at the handshake; holding the same request indefinitely can represent another transfer after ready deasserts. Reads use zero write strobes. Registers and element slots are word aligned. Unsupported accesses are acknowledged, return zero where applicable, and set a sticky error instead of deadlocking the bus. This is a PicoRV32 native bus endpoint, not AXI/APB.

| Offset | Register | Access / semantics |
|---|---|---|
| `0x000` | CONTROL | Write low byte: bit0 start, bit1 acknowledge, bit2 abort. Abort overrides start; acknowledge+start requires a separate later start when completion was pending. |
| `0x004` | STATUS | Read: bit0 busy (including pending launch/abort), bit1 completed, bit2 error |
| `0x008` | INFO | Version in bits31:24, AW in23:16, FORMAT in15:12, TILE in11:8, N in7:0 |
| `0x00c` | TASK_TAG | Idle-only read/write, byte enabled |
| `0x010` | COMPLETION_TAG | Read tag of last completed command |
| `0x014` | CYCLES | Read current/last native-array busy-cycle count |
| `0x018` | COMPLETED_COUNT | Read lifetime completion count since reset |
| `0x01c` | ERROR_CODE | Read last sticky error code |
| `0x020` | IRQ_ENABLE | Low-byte bit0 enables level completion/error IRQ |
| `0x100+4*i` | A[i] | Idle-only writes; readback supported |
| `0x200+4*i` | B[i] | Idle-only writes; readback supported |
| `0x300+4*i` | C[i] | Read completed result only |
| `0x400+4*i` | OVERFLOW[i] | Read per-output sticky overflow bit for completed result |

Element index i=r*N+c. Only N² slots in each window are legal. For 8-bit inputs, only byte strobe 0 changes operand data; higher bytes are ignored. FP32 operand writes respect all four byte strobes. Counters wrap modulo 2³².

Error codes: 1=invalid/misaligned access; 2=start while busy or unacknowledged completion; 3=operand/tag write while busy; 4=result access before completion; 5=array alignment diagnostic. A rejected busy write does not cancel the computation. IRQ is `IRQ_ENABLE && (completed || error)`; acknowledgement removes the sticky cause unless a new event occurs.

## 4. PicoRV32 system

The unmodified official source and ISC license are in `vendor/picorv32`. The upstream commit and file hashes are recorded in `PROVENANCE.json`.

| CPU address | Target |
|---|---|
| `0x00000000`…`0x00003fff` | Default 16 KiB unified program/data RAM |
| `0x20000000` | Host-report write register; output pulse and data |
| `0x40000000`…`0x40000fff` | Accelerator MMIO |
| Other addresses | Acknowledged zero response and sticky `bus_fault` diagnostic |

Boot PC is zero; the stack starts at 0x4000. `FIRMWARE` can name a word-hex initialization file for synthesis flows that support memory initialization. Simulation loads the same image into the actual RAM through the testbench. RAM contents survive reset. ASIC deployment needs a technology-specific program-loading/boot mechanism; this baseline has no JTAG/UART loader or external memory controller.

PicoRV32 uses its native valid/ready interface and executes RV32I firmware. The accelerator IRQ is exposed as a system output; **the current CPU build polls STATUS and has PicoRV32 interrupt support disabled**. The output is useful for integration with an external interrupt controller, but no RISC-V privileged/standard interrupt interface is claimed. `trap`, `bus_fault`, host report, and IRQ are observable top-level signals.

`Software/accelerator.h` supplies the memory map and bounded poll/abort helper. `start.S` initializes the stack; `link.ld` bounds code/data below 0x3c00, reserving 1 KiB for stack. `test_main.c` performs real volatile MMIO transactions, verifies C/overflow/tags/completion counts, acknowledges results, and writes 1 to the host-report port on success.

## 5. Verification and reproducibility

`run_tests.py` builds an isolated reference multiplier from the matching existing architecture, then uses the independent Python accumulation oracle already used by the MAC/array regressions. The accelerator test compares every completed matrix element and overflow bit against that reference. Approximation error relative to exact GEMM is a separate property; passing integration tests does not establish zero approximation error.

- Focused controller test: a deterministic array test double checks exact completion-edge tag writes, start rejection, abort priority, and acknowledgement priority. The real arithmetic is tested separately in both end-to-end benches.
- Core test: reset, byte strobes, invalid/misaligned/read-only accesses, premature reads, sticky errors, acknowledgement, IRQ behavior, start/result ownership, busy operand-write protection, abort, reset abort, task tags, completion count, repeated complete matrices, and a bounded completion watchdog.
- Default 8-bit matrix dataset exhausts all 65,536 operand pairs across spatial PEs, per fixed region for the quad family. It does not exhaust all possible matrices or all transaction interleavings.
- When explicitly selected, legacy FP32 tests cover the inherited 19-encoding corner set (zero/sign/subnormal/normal/infinity/NaN) and deterministic random matrices with at least 65,536 random MAC updates per configuration. FP32 is sampled, not exhaustive.
- Processor test boots the real PicoRV32 core and executes compiled RV32I firmware. It verifies a representative subset (eight matrices by default) through software, not forced CPU outputs. This subset is deliberately smaller than the full accelerator test dataset.
- The default regression covers the 36 non-FP32 combinations in both the accelerator-only testbench and real processor/firmware testbench. FP32 is excluded; `--format all` or `--format fp32` is an explicit legacy selection, not evidence of a validated FP32 handoff.
- `check_structure.py` separately checks both top levels with Yosys hierarchy/process lowering, driver consistency, and absence of inferred latches: 72 checks for the default non-FP32 selection.
- The 1ns simulation clock is a functional stimulus rate. No physical 1GHz timing closure, FPGA implementation, board execution, ASIC synthesis, or power measurement has been performed for these new wrappers.

Outputs are separate from existing multiplier/MAC/array results. `Results_Analysis/comparison.csv` stores full runs; `smoke_comparison.csv` stores smoke runs. Updates are atomic and preserve other configurations. Each build directory retains logs, firmware ELF/binary/hex, reference and DUT executables, input data header, source hashes, vector hash and VCD hashes. Large intermediate matrix/product files are removed after a passing run unless `--keep-traces` is selected.

`core.vcd` records the accelerator boundary through the first four matrices; `soc.vcd` records both system and accelerator boundaries through the first completed, software-checked matrix and its acknowledgement, including operand loading and result reads. The legacy FP32 capture limit remains unchanged. These bounded RTL traces are useful for debugging; they are not complete routed internal switching traces suitable for claiming final power. A future FPGA flow must replay the complete sequential transactions, capture routed internal VCD activity, convert to SAIF, and validate annotation coverage, as the existing array FPGA flow does. Do not feed boundary-only traces into a power report and label it full-net activity.

## 6. Run commands

From the repository root, with Icarus Verilog, Python 3, and the RISC-V GNU toolchain on PATH:

```bash
# All 36 non-FP32 configurations: full core operand coverage + firmware tests.
python3 'Accelerator/Accelerator IP + RISCV/run_tests.py' --format non-fp32 --jobs 8

# Shorter non-FP32 regression with the same real firmware checks.
python3 'Accelerator/Accelerator IP + RISCV/run_tests.py' --smoke --format non-fp32 --jobs 8

# Only the four-computation pipeline, all sizes and non-FP32 formats.
python3 'Accelerator/Accelerator IP + RISCV/run_tests.py' --design four-computation-pipeline --format non-fp32 --jobs 8

# One largest pipelined FP8 configuration (4x4 quad tiles = 8x8 scalar PEs).
python3 'Accelerator/Accelerator IP + RISCV/run_tests.py' --design four-computation-pipeline --size 4 --format fp8 --jobs 1

# Both top-level structural checks, for all 36 non-FP32 configurations.
python3 'Accelerator/Accelerator IP + RISCV/check_structure.py' --format non-fp32 --jobs 8
```

The default tool prefix is `riscv64-unknown-elf-`, explicitly invoked with `-march=rv32i -mabi=ilp32`. Use `--toolchain-prefix riscv32-unknown-elf-` for a differently named RV32 compiler. Test images are self-contained; no compiler runtime or floating-point library is needed. Firmware only moves and compares raw operand/result encodings.

The runner compiles one original multiplier directory at a time because arithmetic modules intentionally share names. Quad builds use `MAC_QUAD` and `MAC_PIPE`. Reuse the source list and parameters from the per-build manifest for subsequent hardware integration. Do not compile all three arithmetic directories together.

## 7. Extensions toward the research plan

The next hardware step is a banked streaming/scratchpad adapter to overlap operand movement and computation, then a partitionable fabric with separately verified CUT/STITCH boundaries. Those changes should have explicit command validation, task/epoch isolation, drainage, memory ownership and end-to-end tests. Runtime shape/format registers must not be added until the fabric actually implements their semantics. Performance claims must include input loading, compute fill/drain, output collection and controller/CPU overhead.

The current controller deliberately offers one outstanding matrix and no DMA. It reduces integration hardware but serializes software loading and result collection. CPU MMIO overhead can dominate small matrices. Compare future buffering/DMA improvements against this measured baseline rather than assuming four lanes alone yield fourfold system speedup.

## Fast exploratory application-cost estimates

The optional [inference-cost workflow](Inference/README.md) uses saved
application layer selections, real RV32I software-kernel cycle calibrations,
existing MMIO firmware timings and historical frequency estimates. It excludes
FP32 experiments. Its outputs are explicitly modeled estimates, not executed
whole-model RISC-V inference or new physical timing closure.

CVA6 CPU-only and accelerator kernel measurements, including signed INT8, are available in [CVA6/Results/SUMMARY.md](CVA6/Results/SUMMARY.md). The reproducible Verilator flow is documented in [CVA6/README.md](CVA6/README.md). Model inference tables are explicitly labeled layer-count projections.
