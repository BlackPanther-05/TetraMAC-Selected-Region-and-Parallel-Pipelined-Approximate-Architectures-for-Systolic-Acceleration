# RTL-backed CUDA application evaluation

Use `Applications/run_layer_search.py` for this experiment. The older
`multiplier_benchmark.py` approximate path is not the RTL-backed workflow.

## Commands

From the repository root, prepare once (or after any RTL edit):

```bash
python3 Applications/run_layer_search.py --prepare
```

Preparation uses Verilator/C++ on the host to build truth tables and check
the FP32 arithmetic; it does not evaluate application models. It generates
24 exhaustive 65,536-entry 8-bit tables and checks each of the six FP32
backends against 4,217 RTL vectors, including special encodings. Source and
table hashes prevent silently using stale tables after RTL edits.

Run all experiments:

```bash
python3 Applications/run_layer_search.py \
  --models gpt2 bert hubert lenet \
  --designs base ampps pctm opact scaletrim proposed_2 \
  --numeric-modes fp32 fp8 int8 uint8 fixed8 \
  --device cuda --batch-size 1 \
  --population 16 --generations 40 --patience 5 --max-evals 256 \
  --max-accuracy-drop 0.02 \
  --out-dir Applications/l5_layer_search/rtl_cuda
```

Each model's exact FP32 reference runs first. GPT-2 completes all requested
design/format combinations before BERT, HuBERT, and LeNet. To do GPT-2 only,
use `--models gpt2`. No approximate application multiplication uses the CPU.
CUDA unavailability is an error; TF32 is disabled. Accumulation, biases,
nonlinear operations, and quantization adapter arithmetic remain FP32.

Optional reference-only run:

```bash
python3 Applications/run_layer_search.py --models gpt2 bert hubert lenet \
  --baseline-only --device cuda --batch-size 1 \
  --out-dir Applications/l5_layer_search/exact_references
```

Reference-only outputs are informational; a subsequent full run reevaluates
its own references with the same splits and settings. Existing output paths
are overwritten; use a fresh `--out-dir` for separate experiments. This runner
does not resume partially completed searches.

## Arithmetic and scope

- Baseline and AMPPS/PCTM/OPACT/scaleTRIM use L5 (mask 63); proposed-2 uses
  corrected L0 (mask 1). These are the implementations in this repository,
  including their existing non-IEEE special-value and saturation behavior.
- All eligible Linear, GPT-2 Conv1D projection, Conv1d and Conv2d layers
  are candidates. Attention QK-transpose and attention-V products are
  included, jointly controlled by a gene for each attention module.
  An exact baseline operation count verifies that each attention site is
  actually reached. Fused attention is rejected rather than silently skipped.
- FP32 uses an integer tensor translation of the full RTL wrapper, tested
  bitwise against the simulator, including zero, subnormal, infinity and
  NaN encodings. It does not replace the RTL's behavior with IEEE behavior.
- FP8 encodes nearest E4M3FN with saturation at 448, then looks up the actual
  FP8 RTL output (whose saturation behavior can differ from input encoding).
- INT8 uses per-tensor symmetric scaling. UINT8 uses per-tensor affine
  encoding with exact FP32 offset correction. These scales are computed
  before tiling, not separately for each multiplication tile.
- Fixed8 uses signed Q3.4 operands and the RTL's 16-bit, four-fractional-bit
  output. No retraining or learned calibration is performed.
- Nonfinite model logits invalidate a candidate; they are never silently
  replaced with zeros. Zero approximate layers means the original FP32 model.
- All layer counts and energy coverage refer to the eligible multiplication
  sites above, not every elementwise multiplication in normalization or
  nonlinear functions. A multiply-add counts as one multiplication.

## Selection and reporting

The strict constraint is relative loss
`max(0, (reference_accuracy - candidate_accuracy) / reference_accuracy) < 0.02`.
For HuBERT this is macro binary accuracy at probability threshold 0.5;
macro AUROC and macro F1 are also reported. The other tasks use classification
accuracy (GPT-2 is the saved SST-2 classifier, not language-model perplexity).

Each dataset is deterministically divided into disjoint search and held-out
halves. The full FP32 accuracy is reported from both halves. Search candidates
are compared to the reference on the search half; the selected candidate is
evaluated once on the held-out half, against that half's reference. No search
decision uses the held-out result. This is an internal split of the available
evaluation data, not a new external test set.

All layers are tested first. If feasible, coverage is maximal and NSGA-II is
skipped. Otherwise, output-to-input backward configurations seed NSGA-II,
which can subsequently toggle any eligible layer. Its objectives are accuracy
and fraction of layers approximated, with feasible configurations dominating
infeasible ones. Within feasible configurations the final selection maximizes
layer count, then accuracy. This is not an energy-minimization objective.

Five generations without material Pareto improvement stop that search and
advance to the next format/design. Population, patience and evaluation budget
are configurable. A finite NSGA-II search finds the best evaluated candidate,
not a proof of global optimality. Held-out failure is reported explicitly;
the runner does not tune further using the held-out data.

Outputs:

- `summary.csv`: per-model/design/format selected coverage, held-out accuracy,
  feasibility, energy and stopping reason.
- `<model>/reference_fp32.json`: exact reference results and counted operations.
- `<model>/inventory.json`: eligible layer names, dataset indices and checkpoint hash.
- `<model>/<design>_<format>/result.json`: candidate archive, selected genes,
  held-out results, Genus energy details and stopping reason.
- `layer_suitability.csv`: selected layers and inclusion counts across feasible
  evaluated configurations. These counts are conditional search observations,
  not isolated causal sensitivity scores.
- `candidate_<mask>.json`: incremental search checkpoints for inspection.

## Genus energy

Energy is an ASIC multiplier estimate, not measured GPU energy. The runner
matches the exact design, numeric type, and level in
`Paper_Results/ASIC_Results/genus/asic_genus_summary.csv`. It reports switching
and total-power-based estimates separately:

`energy_per_multiply_pJ = power_mW * 1000 / power_reference_frequency_MHz`.

The default frequency is derived from the Genus constraint clock period, not
from maximum achievable frequency. This assumes the power report's activity
corresponds to that clock and one multiply per cycle. Verify that assumption
against the actual power/VCD setup or supply `--power-frequency-mhz VALUE`.
Genus power is not recomputed from application-specific switching traces.

Operation counts come from model execution hooks and attention interception,
including executed padding positions, and are averaged per example. They are
multiplied by the corresponding design's energy per multiplication. This
excludes memory, adds, activation functions, quantization adapters and control.

Partial configurations need an exact FP32 multiplier reference for a combined
total. Supply `--exact-energy-pj VALUE` if one is available. Otherwise the
approximate portion is reported and combined energy is null, rather than
treating the missing exact portion as free or as baseline Approx-T hardware.

## Practical limits and checks

GPU scheduling uses `--tile-group 4` to combine up to four output tiles per
product-reduction call while retaining the existing K-chunk accumulation
order. Increase to 8 if memory permits; reduce to 1 for the original launch
granularity. `--row-group 4` also combines four row tiles, reducing reduction
calls by up to 16x relative to individual row/column tiles on large matrices.
Temporary product storage increases with both groups; lower either on OOM.
This changes scheduling, not quantization scales. Separate FP32
compiler entry points and a shared tensor-parameterized LUT kernel avoid
unnecessary recompilation between design/format combinations.

`--data-workers 2` enables persistent data workers, pinned memory and prefetch;
use 0 if multiprocessing is unsuitable. Transfers are nonblocking and accuracy
and finite-output checks accumulate on the GPU until the end of an evaluation.
Larger `--batch-size` values can improve throughput but also change per-tensor
INT8/UINT8 quantization scales; retain the same batch size for comparable runs.

RTL emulation is much slower than native CUDA GEMM. Product operations are
fused with `torch.compile` by default; first-use compilation can take time.
Compiled reducers use dynamic shapes and contiguous tiles to reduce shape and
stride recompilations. If Dynamo still reaches its recompilation limit, the
affected backend warns once and continues with identical eager arithmetic on
the same CUDA device. Other compiler/kernel errors are not suppressed.
The first CUDA use of each FP32 backend also checks its outputs against the
stored RTL vectors. `--no-compile-products` selects the slower eager path for
compiler debugging. `--product-chunk 16` can reduce temporary memory usage;
`--max-samples 16` is a smoke test only, not a paper result.

The implementation has host-side arithmetic and small synthetic model tests:

```bash
python3 -m unittest discover -s tests -p test_rtl_layer_workflow.py -v
```

Full application accuracy, CUDA runtime, and CUDA compiler behavior must be
checked on a working GPU; they have not been measured in this environment.

To diagnose low GPU utilization without rerunning the application search:

```bash
python3 Applications/profile_rtl_backend.py --device cuda:0 \
  --design base --mode fp32 --row-group 4 --tile-group 4
```

`Applications/gpu_profile/summary.json` records warmup separately from steady
state and reports whether compilation remained active. `operators.txt` and
`trace.json` contain profiler data for GPU kernels and CPU launch gaps. Repeat
with `--row-group 1 --tile-group 1 --out Applications/gpu_profile_ungrouped`
for a controlled comparison. Profiling itself adds overhead; reported steady
state timings are collected separately, before tracing. GPU utilization is
not expected to stay high during CPU compilation or NSGA-II selection, and
high utilization alone is not proof of good throughput.
