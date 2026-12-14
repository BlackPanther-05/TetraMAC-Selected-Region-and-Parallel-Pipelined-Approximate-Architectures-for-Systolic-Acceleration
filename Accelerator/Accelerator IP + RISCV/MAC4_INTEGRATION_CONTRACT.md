> **Historical validation scope:** PicoRV32 references here describe the legacy
> flow. The current processor coupling uses [CVA6](CVA6/README.md); use its
> runner and results for CVA6 measurements. Shared accelerator RTL/ABI details
> remain applicable.

# Non-FP32 streaming-array integration contract

The RISC-V accelerator now consumes the completed `systolic_stream` arrays for
unsigned INT8, signed INT8, Q4 fixed point and FP8 E4M3FN. Standalone MAC and
multiplier RTL is unchanged. FP32 retains its existing `systolic_matmul` branch
and is excluded from the default handoff regression.

| Property | Integrated implementation |
|---|---|
| Accelerator controller | `accelerator_core`, existing single-outstanding MMIO protocol |
| Matrix-to-stream adapter | `accelerator_stream_array` |
| Array top for FORMAT=0..3 | `systolic_stream` |
| Clock/reset | Shared `clk`; synchronous active-high reset/abort |
| Supported families | Proposed and selected four-region sizes 2/4/8; pipelined tile sizes 1/2/4 |
| Scalar dimensions | N=2/4/8; one pipelined tile contains four scalar PEs |
| Operand encoding | 8-bit unsigned, signed, Q4 fixed or FP8 E4M3FN |
| Token schedule | A row r and B column c inject term k at steps r+k and c+k |
| Per-dot controls | Explicit first/last; single context ID 0 for these formats |
| Forwarding | One registered neighbor hop per clock |
| Accumulation ownership | Existing array-local PE feedback/format registers |
| Native integer state width | 17/18/19 bits at N=2/4/8 |
| Integer software result | Sign/zero extended to the existing 24-bit result contract, then to 32-bit MMIO |
| FP8 accumulation | Exact scaled-integer feedback for N≤8, returned as binary32 |
| Result ownership | Per-PE sums remain visible; no extra output-copy bank |
| Completion | Adapter collects all N² final-valid bits and emits one done pulse |
| Ready/backpressure | One owned matrix at a time; no output backpressure |
| Native busy cycles | 3*N-1+L; L=3/6 for scalar integer-FP8, 7/10 for pipelined integer-FP8 |
| Operand banks | One existing A/B register bank, frozen throughout the job |
| Reset/abort | Flush adapter completion and array validity; reset visibility follows array contract |
| Software contract | Existing INFO, operand/result windows, tags, IRQ, ownership and counters preserved |
| Physical status | RTL/firmware verification; no new integration timing or power result |

For every legal N-term integer dot product, 2*WIDTH+ceil(log2(N)) bits are
sufficient for all partial sums. Therefore the native-width accumulation and
sign/zero extension preserve the existing 24-bit software results and overflow
behavior for the supported dimensions. The integration adds neither an adder
nor a second partial-sum bank.

The matrix adapter owns first/last scheduling. The controller still enforces
load → tag → start → wait → read → acknowledge. An acknowledgement does not
clear operand/result data; abort flushes in-flight work. The completion-edge
ownership, abort priority and acknowledgement priority tests remain enabled.

The core test checks exact native busy-cycle counts and the unchanged INFO
encoding in addition to arithmetic and MMIO behavior. Real PicoRV32 firmware
continues loading, polling and comparing the same memory-mapped interface.
Full and smoke manifests retain source, firmware, vector and VCD hashes.
See [the validation record](Results_Analysis/VALIDATION.md).
