> Historical status before the array-local interleaved PE redesign. The
> throughput/latency tables and release scope below describe that older RTL.
> See [README.md](README.md) and [the current OpenROAD flow](../../OpenROAD/SYSTOLIC_RUN.md).

# Systolic-array optimization status — 2026-11-16

## Implemented RTL

- The compatibility `systolic_matmul` wrapper now selects from one statically
  wired row/column with a narrow element index, rather than indexing the entire
  flattened matrix with a wide variable expression. Its handshake is unchanged.
- A separate `systolic_stream` top accepts skewed boundary tokens and overlaps
  successive matrix waves. First/last tags travel with operands. Each PE emits
  its own final sum and overflow with `result_valid`. Accumulation order within
  each dot product remains increasing k; floating-point sums are not regrouped.
- Parallel-array FP32 lanes enable `LOCAL_TEP=1`: each normalized operand selects
  its own local expansion center and correction precision. A compact 6x6
  low-field product plus endpoint logic handles the residual. Guard/sticky
  quantization avoids a full-width absolute-value subtractor.
- The local-TEP FP32 pipeline carries 14-bit sign/exponent/exception metadata
  instead of two complete operands through its three arithmetic stages.
  Data registers in the new correction and metadata paths hold during bubbles.
- Streaming integer accumulators default to 16+ceil(log2(N)) bits for N terms:
  17, 18, or 19 bits for the supported scalar dimensions, rather than the
  compatibility wrapper's 24 bits. FP8/FP32 accumulation remains FP32.
- Standalone MACs keep `LOCAL_TEP=0` by default. The array explicitly enables
  the new policy; previous standalone multiplier/MAC physical results are not
  silently reinterpreted as results for the new array policy.

## Throughput contract

| Scalar dimension N | Compatibility parallel-array start-to-done intervals | Streaming frame initiation interval | Streaming peak MAC/cycle |
|---|---:|---:|---:|
| 2 | 9 | 2 | 4 |
| 4 | 15 | 4 | 16 |
| 8 | 27 | 8 | 64 |

Latency and initiation interval are different quantities. Streaming overlaps
frames; it does not remove the first frame's wavefront/pipeline latency. Its
peak figures require sustained input and result bandwidth. Finite-batch rates
include the initial wave and final drain and are reported separately in CSV.
At a *physically achieved* 1 GHz, MAC/cycle numerically equals GMAC/s.

The streaming top has no downstream backpressure or whole-matrix output bank.
The consumer must accept each valid PE result. Existing accelerator/RISC-V
wrappers retain the complete-matrix interface and therefore do not inherit the
streaming frame interval until a suitable memory adapter is integrated.

## Generic synthesis evidence

The following comparison uses flattened, technology-independent Yosys synthesis
for one four-lane FP32 tile (2x2 scalar PEs). These counts are not standard-cell
area, routed delay, or measured power. See
`Results_Analysis/optimization_generic_synthesis.json`.

| Version | Generic cells | Register cells |
|---|---:|---:|
| Previous matrix wrapper and fixed-center pipeline | 20,284 | 1,674 |
| Updated compatibility matrix wrapper | 19,890 | 1,046 |
| New streaming top | 19,648 | 1,049 |

The streaming top has about 3.1% fewer generic cells and 37.3% fewer register
cells than the previous matrix design. Its external storage/bandwidth costs
must be included in an end-to-end accelerator comparison.

## Validation and reproducibility

The refreshed full run passed all 45 configurations for both interfaces:
550,500 matrix cases and 23,850,336 MAC updates in the reference dataset.
The streaming bench exercises that dataset twice, with continuous frames and
with one-cycle inter-frame gaps. All current source hashes and all 90 VCD hashes
were verified. See `Results_Analysis/optimization_validation.json` and
`optimization_full.log`. The 45-configuration smoke run and structural checks
also passed, as did the six FPGA replay/flow tests and seven OpenROAD flow tests.

`test_local_tep.py` compares 104,225 normalized products against an independent
integer mathematical oracle, including region boundaries, centers and rounding
ties. It also checks 10,169 FP32 products against the original format packer fed
independently computed core products, including zeros, subnormals, infinities,
NaNs and bubbles.

The array regression checks both interfaces against independently accumulated
matching multiplier results. Streaming tests include consecutive frames,
one-cycle frame gaps, per-PE validity, overflow and reset aborts. Small-format
full runs cover all 65,536 operand pairs per spatial lane class; FP32 is sampled.
The reference checks array composition, not exhaustive real-number GEMM accuracy.

```bash
python3 Accelerator/Systollic_Array/test_local_tep.py
python3 Accelerator/Systollic_Array/run_systolic_testbenches.py --jobs 5
python3 Accelerator/Systollic_Array/check_structure.py --jobs 5
```

Full runs write `build/<job>/activity.vcd` and `stream_activity.vcd`, their
hashes, and `Results_Analysis/openroad_activity_map.json`. Smoke runs use
`build_smoke/` so they cannot overwrite full-run activity provenance. Sources
are hashed before compilation and checked again before accepting results.

## Physical validation limits

The final-source representative run completed through GDS generation for
`stream_four-computation-pipeline_1x1_fp32` (2x2 scalar PEs), ASAP7 TC/RVT,
with a 1 ns clock. **It did not close timing:** extracted setup slack is
**-1.37131 ns**, and hold slack is +0.00001 ns at report precision.
The mapped cell area is 2842.53 um^2. Reported power is approximately 0.055 W
under **vectorless activity assumptions**, not measured workload power and
not evidence of a reduction versus a matched baseline. The timing report
identifies the multiplier-valid/FP32-accumulation/overflow path as critical.

Results: `OpenROAD/outputs/systolic_optimization/comparison.csv`, run signature
`b11437e2d3c5e7aa3eb9532a6ec2dcfdabd2e2a6fe6b399857eb67b805ee0e60`.
The report reader was corrected to accept OpenSTA's `worst slack max/min`
syntax and scientific notation, so the CSV explicitly records `timing_met=False`.
Only report parsing was repeated after this fix; the physical implementation
and its original input/source manifest were retained.

Reduced power and lower routed delay have not been established by the generic
counts or the 1 ns RTL testbench. The FP32 accumulator feedback remains a
possible critical path. No guarantee of simultaneous area, power, frequency
and throughput improvement is made.

The first representative ASAP7 run failed during final image reporting because
Qt attempted to connect to a display. The batch runner now defaults Qt to
`offscreen`, respecting an explicit environment override. This fixes the report
environment issue; it does not establish timing closure. Physical results must
match the final source signature and meet both setup and hold constraints.

Historical FPGA failures remain historical failures until fresh routed/SDF
runs pass. The FPGA runner now retains failed work directories for diagnosis
instead of deleting their netlists and activity artifacts. Activity coverage
and unknown-value thresholds have not been relaxed.

```bash
source /path/to/OpenROAD-flow-scripts/env.sh
python3 OpenROAD/run_systems.py --kind stream --select 'stream_*' \
  --clock-period-ns 1 --jobs 1 --threads 5 \
  --activity-map Accelerator/Systollic_Array/Results_Analysis/openroad_activity_map.json \
  --require-activity
```

`--jobs 1 --threads 5` runs one physical design at a time with five tool threads.
The RTL test runner's `--jobs 5` runs five independent simulation configurations.

## Release scope

The experimental MAC feedback timing changes were reverted. The accumulator
and FP32 adder match the existing GitHub MAC. Only the optional LOCAL_TEP
wrapper parameter supports array integration. No interleaved accumulator
redesign is included. See `OpenROAD/SYSTOLIC_RUN.md` for the portable launcher.
