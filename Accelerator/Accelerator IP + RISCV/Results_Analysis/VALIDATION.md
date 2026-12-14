> **Historical validation scope:** PicoRV32 references here describe the legacy
> flow. The current processor coupling uses [CVA6](../CVA6/README.md); use its
> runner and results for CVA6 measurements. Shared accelerator RTL/ABI details
> remain applicable.

# Non-FP32 RISC-V accelerator validation

Unsigned INT8, signed INT8, Q4 fixed point and FP8 use the completed streaming arrays. FP32 retains its existing path and is excluded from this handoff.

| Check | Result |
|---|---:|
| Full accelerator + real PicoRV32 configurations | 36 passed |
| Smoke accelerator + real PicoRV32 configurations | 36 passed |
| Full core matrix cases | 519,156 |
| Full core MAC updates | 22,615,776 |
| Full firmware matrix cases | 288 |
| Yosys structural checks | 72 passed |
| Flow unit tests | 12 passed |
| Full-run VCDs | 72 |
| Additional smoke VCDs | 72 |

Full core tests cover all 65,536 8-bit operand pairs per fixed region. Firmware checks eight representative matrices per configuration on the actual PicoRV32 CPU. The testbenches also check MMIO ownership, byte strobes, error/IRQ behavior, abort/reset, completion tags/counts and exact native busy cycles.

The adapter keeps native integer words at 17/18/19 bits for N=2/4/8 and extends results to the existing 24-bit software contract. It adds no duplicated result bank or arithmetic.

Each full-run directory contains `core.vcd`, `soc.vcd`, `manifest.json` and the firmware image. Core waveforms capture the first four matrices; SoC waveforms include the first completed software-checked job through its acknowledgement. All full/smoke SoC traces were checked for actual launch, busy and completion activity. Source, firmware and waveform hashes were verified.

These are functional integration results. No OpenROAD physical run was started, and the integration does not yet have measured timing or power closure.

[Machine-readable validation and VCD index](validation_non_fp32.json)

## Full-run waveform directories

| Configuration | Core waveform | CPU-system waveform |
|---|---|---|
| four-computation-pipeline_1x1_fixed | [core.vcd](../build/full/four-computation-pipeline_1x1_fixed/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_1x1_fixed/soc.vcd) |
| four-computation-pipeline_1x1_fp8 | [core.vcd](../build/full/four-computation-pipeline_1x1_fp8/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_1x1_fp8/soc.vcd) |
| four-computation-pipeline_1x1_signed | [core.vcd](../build/full/four-computation-pipeline_1x1_signed/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_1x1_signed/soc.vcd) |
| four-computation-pipeline_1x1_unsigned | [core.vcd](../build/full/four-computation-pipeline_1x1_unsigned/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_1x1_unsigned/soc.vcd) |
| four-computation-pipeline_2x2_fixed | [core.vcd](../build/full/four-computation-pipeline_2x2_fixed/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_2x2_fixed/soc.vcd) |
| four-computation-pipeline_2x2_fp8 | [core.vcd](../build/full/four-computation-pipeline_2x2_fp8/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_2x2_fp8/soc.vcd) |
| four-computation-pipeline_2x2_signed | [core.vcd](../build/full/four-computation-pipeline_2x2_signed/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_2x2_signed/soc.vcd) |
| four-computation-pipeline_2x2_unsigned | [core.vcd](../build/full/four-computation-pipeline_2x2_unsigned/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_2x2_unsigned/soc.vcd) |
| four-computation-pipeline_4x4_fixed | [core.vcd](../build/full/four-computation-pipeline_4x4_fixed/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_4x4_fixed/soc.vcd) |
| four-computation-pipeline_4x4_fp8 | [core.vcd](../build/full/four-computation-pipeline_4x4_fp8/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_4x4_fp8/soc.vcd) |
| four-computation-pipeline_4x4_signed | [core.vcd](../build/full/four-computation-pipeline_4x4_signed/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_4x4_signed/soc.vcd) |
| four-computation-pipeline_4x4_unsigned | [core.vcd](../build/full/four-computation-pipeline_4x4_unsigned/core.vcd) | [soc.vcd](../build/full/four-computation-pipeline_4x4_unsigned/soc.vcd) |
| four-regions_2x2_fixed | [core.vcd](../build/full/four-regions_2x2_fixed/core.vcd) | [soc.vcd](../build/full/four-regions_2x2_fixed/soc.vcd) |
| four-regions_2x2_fp8 | [core.vcd](../build/full/four-regions_2x2_fp8/core.vcd) | [soc.vcd](../build/full/four-regions_2x2_fp8/soc.vcd) |
| four-regions_2x2_signed | [core.vcd](../build/full/four-regions_2x2_signed/core.vcd) | [soc.vcd](../build/full/four-regions_2x2_signed/soc.vcd) |
| four-regions_2x2_unsigned | [core.vcd](../build/full/four-regions_2x2_unsigned/core.vcd) | [soc.vcd](../build/full/four-regions_2x2_unsigned/soc.vcd) |
| four-regions_4x4_fixed | [core.vcd](../build/full/four-regions_4x4_fixed/core.vcd) | [soc.vcd](../build/full/four-regions_4x4_fixed/soc.vcd) |
| four-regions_4x4_fp8 | [core.vcd](../build/full/four-regions_4x4_fp8/core.vcd) | [soc.vcd](../build/full/four-regions_4x4_fp8/soc.vcd) |
| four-regions_4x4_signed | [core.vcd](../build/full/four-regions_4x4_signed/core.vcd) | [soc.vcd](../build/full/four-regions_4x4_signed/soc.vcd) |
| four-regions_4x4_unsigned | [core.vcd](../build/full/four-regions_4x4_unsigned/core.vcd) | [soc.vcd](../build/full/four-regions_4x4_unsigned/soc.vcd) |
| four-regions_8x8_fixed | [core.vcd](../build/full/four-regions_8x8_fixed/core.vcd) | [soc.vcd](../build/full/four-regions_8x8_fixed/soc.vcd) |
| four-regions_8x8_fp8 | [core.vcd](../build/full/four-regions_8x8_fp8/core.vcd) | [soc.vcd](../build/full/four-regions_8x8_fp8/soc.vcd) |
| four-regions_8x8_signed | [core.vcd](../build/full/four-regions_8x8_signed/core.vcd) | [soc.vcd](../build/full/four-regions_8x8_signed/soc.vcd) |
| four-regions_8x8_unsigned | [core.vcd](../build/full/four-regions_8x8_unsigned/core.vcd) | [soc.vcd](../build/full/four-regions_8x8_unsigned/soc.vcd) |
| proposed_2x2_fixed | [core.vcd](../build/full/proposed_2x2_fixed/core.vcd) | [soc.vcd](../build/full/proposed_2x2_fixed/soc.vcd) |
| proposed_2x2_fp8 | [core.vcd](../build/full/proposed_2x2_fp8/core.vcd) | [soc.vcd](../build/full/proposed_2x2_fp8/soc.vcd) |
| proposed_2x2_signed | [core.vcd](../build/full/proposed_2x2_signed/core.vcd) | [soc.vcd](../build/full/proposed_2x2_signed/soc.vcd) |
| proposed_2x2_unsigned | [core.vcd](../build/full/proposed_2x2_unsigned/core.vcd) | [soc.vcd](../build/full/proposed_2x2_unsigned/soc.vcd) |
| proposed_4x4_fixed | [core.vcd](../build/full/proposed_4x4_fixed/core.vcd) | [soc.vcd](../build/full/proposed_4x4_fixed/soc.vcd) |
| proposed_4x4_fp8 | [core.vcd](../build/full/proposed_4x4_fp8/core.vcd) | [soc.vcd](../build/full/proposed_4x4_fp8/soc.vcd) |
| proposed_4x4_signed | [core.vcd](../build/full/proposed_4x4_signed/core.vcd) | [soc.vcd](../build/full/proposed_4x4_signed/soc.vcd) |
| proposed_4x4_unsigned | [core.vcd](../build/full/proposed_4x4_unsigned/core.vcd) | [soc.vcd](../build/full/proposed_4x4_unsigned/soc.vcd) |
| proposed_8x8_fixed | [core.vcd](../build/full/proposed_8x8_fixed/core.vcd) | [soc.vcd](../build/full/proposed_8x8_fixed/soc.vcd) |
| proposed_8x8_fp8 | [core.vcd](../build/full/proposed_8x8_fp8/core.vcd) | [soc.vcd](../build/full/proposed_8x8_fp8/soc.vcd) |
| proposed_8x8_signed | [core.vcd](../build/full/proposed_8x8_signed/core.vcd) | [soc.vcd](../build/full/proposed_8x8_signed/soc.vcd) |
| proposed_8x8_unsigned | [core.vcd](../build/full/proposed_8x8_unsigned/core.vcd) | [soc.vcd](../build/full/proposed_8x8_unsigned/soc.vcd) |
