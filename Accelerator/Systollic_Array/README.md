# Systolic arrays with pipelined, interleaved PEs

The standalone MAC RTL is unchanged. `RTL/systolic_matmul.v` contains an
array-local `systolic_pe` that uses the existing multiplier interface and array-owned forwarding
and replaces the unused local accumulation with a pipelined, rotating-context
array datapath. Synthesis removes the unused original accumulator.

## Configurations

| Design | Tile | Supported tile counts per dimension | Scalar dimensions |
|---|---|---|---|
| proposed | one scalar PE | 2, 4, 8 | 2, 4, 8 |
| four-regions | one selected-region scalar PE | 2, 4, 8 | 2, 4, 8 |
| four-computation-pipeline | four independent PEs in a 2x2 spatial tile | 1, 2, 4 | 2, 4, 8 |

All three designs support unsigned/signed INT8, Q4 fixed point, FP8 E4M3FN
and FP32: 45 configurations. Four lanes calculate four distinct output elements,
not four partial sums of the same element. FP32 quad lanes retain LOCAL_TEP=1.
The matching original multiplier remains the arithmetic reference.

## Timing architecture

The array adds product pipeline boundaries and a feedback pipeline. Integer
and fixed formats use two product stages and one feedback stage. FP8 uses
three product stages, one exact scaled-integer feedback stage and two output
format stages. FP32 uses four product stages and five feedback stages.
All formats reuse the existing forwarding registers as local multiplier inputs.
This adds one cycle of local compute latency without another operand bank.
The retiming flow preserves that input boundary until arithmetic retiming ends,
then flattens it for physical implementation.

FP32 running contexts rotate through the feedback pipeline itself, without a
duplicate accumulator bank. A context returns every five clocks; additions
retain increasing-k order and the original separately rounded multiply/add
semantics. Integer/fixed/FP8 feedback holds through bubbles and needs only one
context. Single-context outputs reuse their feedback or format register;
rotating FP32 retains one visible result copy for idle cycles.

Data registers have no reset; reset clears validity and visible output state.
First-token clear initializes each dot product. The feed-forward multiplier
reset is held inactive inside the array; the array-owned 1+ML+MP validity chain
flushes old products without changing standalone MAC reset behavior. Operand
forwarding holds data through bubbles and resets only validity. Invalid
products/feedback inputs are isolated to zero. Clock activity still exists;
this is not a clock-gated design or a measured power-reduction claim.

**Use the systolic OpenROAD launcher.** Its retiming pass distributes pipeline
registers into arithmetic cones. Delay chains alone do not break physical
paths. The flow replays retimed netlists and checks routed setup/hold at 1 ns.
Register count, area and power must be measured after retiming.
The latest correction addresses the previously reported setup paths; its
routed timing has not been rerun. See `TIMING_CORRECTION.md`.

C=1 for integer/fixed/FP8 and C=5 for FP32. The update latency L is:

| Architecture | Integer/fixed L | FP8 L | FP32 L |
|---|---:|---:|---:|
| proposed / four-regions | 3 | 6 | 10 |
| four-computation-pipeline | 7 | 10 | 14 |

The quad multiplier has four pre-existing stages, included in L. A/B operands
still move east/south one registered hop each clock. Context/first/last tags
travel with A, with the same hop delay. Product validity and all tags are
aligned with the arithmetic pipeline.

### Compact, exact FP8 accumulation

For N<=8, every finite E4M3FN product is a multiple of 2^-9 bounded by 448.
Each partial sum therefore needs at most 21 magnitude bits, within FP32's
24-bit significand. All those FP32 additions are exact. The FP8 PE accumulates
signed scaled-integer units plus a canonical-NaN flag, then converts to FP32
through two format stages. This removes the full FP32 align/add/normalize
feedback datapath without changing matrix outputs or overflow semantics.
The supported N=2/4/8 sizes use 20/21/22-bit signed unit sums respectively.
FP32 continues using the original binary32 RNE addition function. Larger
unsupported FP8 dot lengths fall back to that floating implementation.

## Streaming contract: sustained N² MACs/clock

`systolic_stream` accepts row/column-skewed boundary vectors. New ports:

- `west_context`: N packed context IDs, CB bits each; CB=max(1,clog2(C)).
- `result_context`: N*N packed context IDs, aligned with each PE result.

All context IDs must be less than C. FP32 updates to one dot product must be
exactly five clocks apart; idle gaps between completed matrix groups are
supported. The RTL checks FP32 scheduling in simulation. Single-context
integer/fixed/FP8 feedback can hold state during matched idle bubbles. Assert first to begin a dot product
and last with its Nth term. Match A/B matrix identity and k on both boundaries;
the interface does not reorder mismatched operands or provide backpressure.

For a continuously loaded group of C matrices, frame f has context f%C.
Inject A[r,k] and B[k,c] at clock slots:

```
A: floor(f/C)*N*C + k*C + f%C + r
B: floor(f/C)*N*C + k*C + f%C + c
```

Assert west_first for k=0, west_last for k=N-1, with the corresponding row's
valid and context. Each PE produces the final result for frame f at slot:

```
floor(f/C)*N*C + (N-1)*C + f%C + r + c + L
```

Consume result/overflow/context whenever that PE's result_valid is high.
Results from distinct matrices are interleaved; an external collector stores
them at their matrix/PE addresses. There is no whole-matrix snapshot or queue.

With C independent matrices available, each PE accepts one update every clock
and peak sustained throughput is N² MAC/clock: at a *verified* 1 GHz, 4/16/64
GMAC/s for scalar dimensions 2/4/8. The average frame interval remains N clocks.
Completion is grouped and individual-frame latency increases. Partial final
groups, fill/drain and insufficient independent work reduce finite-batch rates.
The memory adapter must sustain the input and output bandwidth and supply the
interleaved schedule. These storage/bandwidth costs belong in system comparisons.

## Compatibility matrix interface

`systolic_matmul` keeps its original flattened row-major matrix ports and
start/ready/busy/done handshake. Hold A/B stable from accepted start through
done. It uses context 0 and spaces k terms C clocks apart; starts while busy
are ignored. No extra matrix input bank is added.

For N=SIZE*TILE and start accepted at E0, done occurs at:

```
E_(2*N + (N-1)*C + L)
```

This one-matrix wrapper cannot exploit independent-matrix interleaving.
Its latency and finite-frame throughput differ from the fully loaded streaming
interface; the design does not promise unchanged single-matrix latency.
Reset aborts all pending operations and clears externally visible state.

## Verification and waveforms

Requires Python 3, Icarus Verilog; structure checks also require Yosys.
Run from the repository root:

```bash
# Quick directed/corner/random check, both interfaces, all 45 configurations.
python3 Accelerator/Systollic_Array/run_systolic_testbenches.py --smoke --fp32-pairs 256 --jobs 5

# Exhaustive 8-bit operand-pair coverage per spatial lane class; sampled FP32.
python3 Accelerator/Systollic_Array/run_systolic_testbenches.py --jobs 5

python3 Accelerator/Systollic_Array/test_context_reset.py
python3 Accelerator/Systollic_Array/check_structure.py --jobs 5
python3 -m unittest discover -s OpenROAD/tests -v
```

The suite uses isolated matching RTL multiplier products and independent Python
integer/FP32 RNE accumulation. It checks matrix data/overflow, per-PE timing,
consecutive streaming groups, group gaps, context IDs, busy-start rejection
and reset aborts. Eight-bit full runs cover all 65,536 operand pairs per spatial
lane class, not all matrices or all accumulation histories. FP32 is sampled.

`build_smoke/<job>/` contains smoke waveforms; `build/<job>/` contains full-run
waveforms. Both `activity.vcd` (matrix) and `stream_activity.vcd` (stream) have
bounded initial capture windows at a simulated 1 ns clock. Manifests record
source/vector/VCD hashes. These are RTL boundary waveforms, not exhaustive
post-layout activity or evidence of timing closure. Waveforms use Git LFS.

To verify a generated retimed netlist, select one matching configuration:

```bash
python3 Accelerator/Systollic_Array/run_systolic_testbenches.py --smoke \
  --design proposed --size 2 --format fp32 --fp32-pairs 256 \
  --netlist /absolute/path/to/inputs/systolic_stream.v --netlist-top stream
```

Retimed checks use the same independent arithmetic reference, architectural
ports and timing checks. Their artifacts go to `build_retimed/`. RTL checks
also inspect internal token timing. Simulation is regression evidence, not
formal equivalence or physical signoff.

## Physical implementation

```bash
source /path/to/OpenROAD-flow-scripts/env.sh
python3 OpenROAD/run_systolic_arrays.py --select stream_four-computation-pipeline_1x1_fp32
```

See `OpenROAD/SYSTOLIC_RUN.md` for constraints, provenance validation, retiming,
physical results and current validation limits. A 1 ns target is not a guarantee
that every configuration closes timing. Do not publish area/power/frequency
improvements without matched physical comparisons and current-source reports.
