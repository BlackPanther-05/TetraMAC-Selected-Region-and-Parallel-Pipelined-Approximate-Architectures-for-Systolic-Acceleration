# CVA6: identical-workload comparison across array sizes

Every configuration computes the **same eight 8×8 matrix multiplications**, each with K=8: 4,096 scalar MACs total. CPU and accelerator both run at an assumed shared 1GHz. This is actual RTL cosimulation with ideal AXI RAM, not whole inference or physical CPU timing closure.

Smaller physical arrays tile M/N/K in software. Timed accelerator work includes packing/loading operands, starting/polling each hardware job, reading results and merging partial sums. Every final output is checked against the matching full-8×8 reference. The CPU performs the same exact scalar C workload for every configuration. Accelerator products are approximate.

## All physical arrays on the same workload

| Family | Tile-grid size | Scalar array | Scalar PEs | Hardware jobs | UINT8 speedup | INT8 speedup | Fixed8 speedup | FP8 speedup |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Proposed | 2×2 | 2×2 | 4 | 512 | 0.3665× | 0.4241× | 0.4530× | 1.5096× |
| Proposed | 4×4 | 4×4 | 16 | 64 | 1.0201× | 1.1806× | 1.2611× | 3.5219× |
| Proposed | 8×8 | 8×8 | 64 | 8 | 2.2407× | 2.5933× | 2.7700× | 6.3443× |
| Four-region | 2×2 | 2×2 | 4 | 512 | 0.3665× | 0.4241× | 0.4530× | 1.5067× |
| Four-region | 4×4 | 4×4 | 16 | 64 | 1.0201× | 1.1806× | 1.2611× | 3.5109× |
| Four-region | 8×8 | 8×8 | 64 | 8 | 2.2407× | 2.5933× | 2.7700× | 6.3127× |
| Pipeline | 1×1 | 2×2 | 4 | 512 | 0.3665× | 0.4241× | 0.4530× | 1.5067× |
| Pipeline | 2×2 | 4×4 | 16 | 64 | 1.0201× | 1.1806× | 1.2611× | 3.4753× |
| Pipeline | 4×4 | 8×8 | 64 | 8 | 2.2407× | 2.5933× | 2.7700× | 6.3020× |

## Equal tile-grid comparison

At tile-grid SIZE=2 or SIZE=4, the pipeline has four scalar lanes per tile while the other families have one. It therefore has **4× as many scalar PEs** and twice the scalar array dimension. This comparison includes that hardware-resource advantage; it does not isolate the effect of adding pipeline registers.

| Tile-grid size | Format | Proposed cycles | Four-region cycles | Pipeline cycles | Pipeline time advantage vs proposed |
|---|---|---:|---:|---:|---:|
| 2×2 | uint8 | 141920 | 141920 | 50985 | 2.7836× |
| 2×2 | int8 | 141920 | 141920 | 50985 | 2.7836× |
| 2×2 | fixed8 | 141920 | 141920 | 50985 | 2.7836× |
| 2×2 | fp8 | 196868 | 197250 | 85515 | 2.3021× |
| 4×4 | uint8 | 50985 | 50985 | 23211 | 2.1966× |
| 4×4 | int8 | 50985 | 50985 | 23211 | 2.1966× |
| 4×4 | fixed8 | 50985 | 50985 | 23211 | 2.1966× |
| 4×4 | fp8 | 84382 | 84647 | 47158 | 1.7893× |

## Equal scalar-PE comparison

Pipeline SIZE=1/2/4 should be matched to proposed/four-region SIZE=2/4/8 for equal 4/16/64 scalar PEs. At a shared clock, all have the same peak scalar updates per cycle. Pipeline latency and software polling can differ. The equal tile-grid and equal scalar-PE comparisons answer different questions; the ranking must always state which one is used.

The earlier kernel table changed the mathematical matrix size with the physical array size. It was valid as a small-kernel calibration but did not provide this common-workload equal-grid comparison. Its equality at equal scalar PE count should not have been generalized into an equal-tile-grid conclusion.

FP8 partial sums are decoded into exact 2^-9 integer units and merged without using the CVA6 FPU; NaNs are preserved. For these <=8-term dot products all finite sums fit exactly in FP32. Signed/unsigned/fixed partial sums are merged as 32-bit integers without overflow for this workload. No new accelerator RTL was introduced.

Raw counts and firmware identities: [common_workload_cycles.csv](common_workload_cycles.csv). Detailed counters/goldens are in `../build/common_workload/`.
