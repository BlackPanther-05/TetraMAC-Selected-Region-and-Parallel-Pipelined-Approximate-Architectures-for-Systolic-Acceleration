# Systolic timing correction

The prior RTL arithmetic regressions passed, including proposed single-TEP
8x8 FP32 and its retimed-netlist replay. The reported failures were physical
setup violations, not demonstrated floating-point numerical mismatches.

Saved routed paths included:

| Configuration | Setup slack | Critical-path start |
|---|---:|---|
| four-regions 4x4 FP32 | -98.19 ps | register |
| four-computation-pipeline 1x1 FP32 | -9.09 ps | north operand input |
| four-regions 8x8 FP8 | -33.61 ps | north operand input |
| four-computation-pipeline 4x4 FP8 | -9.79 ps | west operand input |

The interrupted local proposed 8x8 FP32 physical run also reported unrepaired
setup violations during floorplanning. Newer GitHub records from another host
show an initial netlist-validation failure followed by a successful netlist
verification and a make exit code 2. The detailed failing flow.log was not
uploaded, so that exit code alone does not identify a separate RTL error or
prove a router-memory limit. No completed routed timing result is available
for that configuration.

The newer top-parameter restoration fix is retained and strengthened: missing
simulation parameters are restored only on the named top module, without
duplicating existing declarations or modifying a preceding helper module.
Retimed-netlist validation remains enabled by default. Explicitly skipped
verification receives a distinct run signature.

The correction reuses each PE's existing A/B forwarding registers as its
local multiplier inputs. Their small register module preserves hierarchy
through ABC retiming, so retiming cannot expose multiplier logic directly to
an array operand input. The flow removes the hierarchy only after retiming.
This introduces no second operand bank and preserves one-hop-per-clock
neighbor transport and idle data holding.

FP32 feedback increases from four to five stages, providing another retiming
boundary for the long accumulation cone. Five independent matrix contexts
rotate inside those stages; no duplicate context bank is added. The FP32
context ports are now three bits per PE, with legal IDs 0 through 4. Boundary
scheduling must use five slots. This is an interface/scheduling change.

All arithmetic functions and rounding order are preserved. The standalone
MAC and multiplier RTL are unchanged. Local update latency becomes 3/6/10
clocks for integer/fixed, FP8 and FP32 in scalar arrays, and 7/10/14 in the
four-computation pipeline. Peak fully loaded throughput remains one update
per PE per clock; FP32 now requires five independent matrices. Single-frame
latency increases. Added feedback/control registers cost area and clock power;
no measured area or power reduction is claimed.

The correction is verified with RTL arithmetic, cycle, throughput, structural
and reset tests and retimed-netlist simulation. OpenROAD physical runs remain
stopped at the user's request. Prior routed results do not establish timing
closure for this changed RTL; a new physical run is required to verify 1 GHz.

## Verification record

The corrected RTL passed all 45 full and 45 smoke configurations, with
550,500 matrix cases and 23,850,336 reported MAC updates. All 45 structural
checks, 18 RTL hot-reset configurations and 11 flow unit tests passed.
Seven retimed-interface replays passed, including proposed 8x8 FP32. The
three largest replays use an explicitly bounded 32-matrix composition test;
full Cartesian corner/exhaustive coverage remains in the RTL regression.
Four FP32 retimed hot-reset configurations passed, including proposed 8x8.
The 198 RTL testbench VCD files and their manifests are included.

Machine-readable hashes and coverage are in
[the validation record](Results_Analysis/timing_correction_validation.json).
Physical timing closure has not been rerun.
