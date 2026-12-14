# Multiplier-only GPU application simulation

Use **`Applications/run_multiplier_applications.py`** for the current multipliers. The older `run_layer_search.py` is reused for model loading and layer interception, but its obsolete RTL preparation and Genus-energy path are not called. No MAC, systolic-array, accelerator-controller, RISC-V, or FPGA simulation runs in this workflow.

## Included designs and formats

| CLI design | Actual RTL |
|---|---|
| `base` | `Multiplier/RTL_base` |
| `ampps` | `Multiplier/RTL_SOTA/AMPPS` |
| `pctm` | `Multiplier/RTL_SOTA/PCTM` |
| `opact` | `Multiplier/RTL_SOTA/OPACT` |
| `scaletrim` | `Multiplier/RTL_SOTA/scaleTRIM` |
| `proposed` | Original `Multiplier/RTL_proposed_Approx_t` |
| `four-regions` | `Multiplier/RTL_proposed_Approx_t_Parallel_four_regions` |
| `four-computation-pipeline` | `Multiplier/RTL_proposed_Approx_t_prallel_four_computation_pipeline` |

Nonpipelined four-computation, power-mode variants, ACBAM and FPLNS are excluded. Baseline/SOTA use the existing application policy L5 (mask 63); the three proposed implementations have no mask and one precision configuration. L5 is a fixed experiment choice, not a search across all hardware precision levels. `base` denotes the repository's approximate baseline, separately from the original FP32 model reference.

All five numeric modes run by default: **`uint8 int8 fixed8 fp8 fp32`**. Fixed8 has four fractional bits. FP8 input encoding is E4M3FN, rounded with finite saturation to 448; each actual RTL output convention is preserved, including legacy saturation/normalization differences. INT8 is symmetrically scaled per input tensor; UINT8 uses affine encoding with exact FP32 offset correction. Fixed8 uses a fixed 1/16 input step. FP32 preserves each RTL wrapper's own behavior, including its treatment of exceptional encodings.

## Required execution policy

Each model receives an original FP32 reference on disjoint search/held-out halves. Each design/format then follows this sequence:

1. Replace multiplication in **all eligible sites** and evaluate the search split first.
2. If relative search accuracy loss is **strictly below 1%**, skip NSGA-II and select all sites. Default `--all-layer-max-drop 0.01` enables this policy. An exact 1% drop triggers search. Setting this option to zero restores the no-degradation policy. Early stopping does not mean bit-identical outputs.
3. Otherwise, including nonfinite outputs, run the existing NSGA-II implementation with backward inventory seeds and arbitrary layer toggles. The preferred bound is at most 2% **relative** accuracy loss: `max(0,(reference-candidate)/reference) <= 0.02`. The hard worst-case bound is 3%, controlled by `--worst-case-accuracy-drop 0.03`.
4. Prefer tested configurations that replace at least one layer and meet the 2% limit; maximize layer coverage within that set, breaking ties by accuracy. Only when no tested nonzero-layer configuration meets 2%, select a configuration in the 2–3% range, labeled `worst_case`. Above 3% is rejected. The zero-layer exact FP32 fallback remains available when no approximate candidate meets the hard bound. Search saturation, generation, evaluation and soft wall-time budgets bound the work; this does not guarantee a globally optimal layer assignment.
5. Evaluate the selected configuration on the held-out half, record its result, and advance to the next format/design. Held-out data never directs the search. If held-out accuracy degrades, that is reported; the runner does not tune against held-out examples.

An all-layer configuration with a small degradation can still be selected after NSGA-II if it satisfies the configured loss budget. Such a result is labeled with its loss and a search stopping reason; it is not described as perfect. `--all-layer-max-drop 0.002`, for example, permits an early stop below 0.2% relative search loss. Thresholds must obey `0 <= all-layer-max-drop <= max-accuracy-drop <= worst-case-accuracy-drop < 1`. These are relative losses, not percentage-point differences: with 90% reference accuracy, the 1%, 2%, and 3% boundaries correspond to 89.1%, 88.2%, and 87.3% accuracy.

Search and held-out accuracy tiers are saved separately in `comparison.csv` as `preferred`, `worst_case`, or `rejected`. Held-out `PASS` means within the 3% hard limit, while `heldout_preferred` identifies the 2% target. A search-feasible selection may fail on held-out data; such measurements are retained and explicitly rejected, rather than silently omitted or used to tune on held-out examples. `all_layers_no_degradation` and `heldout_no_degradation` mean zero measured loss; they are separate from the below-1% early-stop decision.

For classification tasks the metric is classification accuracy. HuBERT ECG uses macro binary accuracy at probability threshold 0.5, and also records its existing additional metrics. GPT-2 is the saved SST-2 classification application, not a language-model perplexity experiment.

### Terminal accuracy and application summaries

The runner prints accuracy as a percentage after each reference, search-candidate, and held-out evaluation. Cached candidate evaluations and resumed completed jobs also display their accuracy. These messages remain enabled with `--hide-progress`, which hides only batch progress bars.

After each application finishes all requested design/format combinations, a terminal table shows all-layer search accuracy, selected search accuracy, held-out accuracy, relative held-out accuracy loss, selected/total layers, the held-out accuracy-budget PASS/FAIL result, and execution status. Only jobs requested in the current invocation appear in that table; older CSV rows are retained in the CSV but are not added to the terminal table. Failures appear with `N/A` for unavailable measurements. CSV accuracies remain fractions, while terminal accuracies and relative losses are percentages. Search and held-out columns use different data splits and should be compared with their respective reference accuracies. HuBERT uses the macro binary accuracy metric described above.

“All layers” means eligible Linear, GPT-2 Conv1D projections, Conv1d, Conv2d, and attention QK/AV multiplication sites. The original FP32 pass verifies those sites were reached. Elementwise multiplication inside normalization/nonlinear functions is not replaced. Accumulation, biases, nonlinear operations and quantization adapters remain FP32. This is **multiplier numerical-impact simulation**, not simulation of datatype-specific MAC accumulation or cycle-accurate hardware execution. Quantized-format accuracy loss includes input quantization as well as multiplier error; it does not isolate approximation error from a format-matched exact implementation.

## Four-lane semantics

The pipeline is not silently represented by lane 0 or by the selected-region function. Each output dot product is assigned to the same fixed 2x2 spatial parity convention as the arrays:

`lane = 2 * (output_row % 2) + (output_column % 2)`.

That lane handles the complete K reduction for that output. Global row/column offsets are retained across odd tiles and edge tiles. Each matmul/group restarts its local output coordinate system. All four FP32 lane functions are separately checked against the sequential RTL with valid/drain alignment. No operand-dependent nearest-region routing is added to fixed-center lanes; out-of-region extrapolation remains part of the implementation being evaluated. The selected-region design continues selecting its own region from each operand pair.

There is no claim that four lanes make the GPU emulation four times faster. Reported GPU time includes emulation, adapters, reduction, and possibly first-use compilation; it is not hardware latency, achieved FPGA throughput, or ASIC energy.

## Commands

Run from the repository root. Python dependencies follow the existing application environment: PyTorch with working CUDA, NumPy, Transformers, PEFT, datasets, torchvision, tqdm, and the existing ECG dependencies. Icarus Verilog (`iverilog`, `vvp`) is required for preparation. Existing trained checkpoints and evaluation datasets are used locally; no training or model download is requested by this runner.

```bash
# 1. Build/reuse current RTL tables and verify FP32 tensor ports.
# CPU preparation is deliberately allowed even when no GPU is available.
python3 Applications/run_multiplier_applications.py --prepare --jobs 18

# 2. Quick development run on LeNet; produces an early consolidated CSV.
# Subset results are explicitly labeled and are not final paper accuracy.
python3 Applications/run_multiplier_applications.py \
  --models lenet --fast --device cuda:0 \
  --jobs 18 --compile-threads 18 \
  --out-dir Applications/Multiplier_Results_Smoke

# 3. Full datasets: all 8 designs x 5 formats x 4 models (160 combinations).
# LeNet runs first so the first application results arrive sooner.
python3 Applications/run_multiplier_applications.py \
  --models lenet bert gpt2 hubert \
  --numeric-modes uint8 int8 fixed8 fp8 fp32 \
  --device cuda:0 --jobs 18 --compile-threads 18 \
  --out-dir Applications/Multiplier_Results

# Only the three requested proposed designs, all formats and models.
python3 Applications/run_multiplier_applications.py \
  --designs proposed four-regions four-computation-pipeline \
  --device cuda:0 --jobs 18 --compile-threads 18 \
  --out-dir Applications/Multiplier_Results_Proposed

# CPU correctness tests, after preparation; these do not run ML inference.
python3 -m unittest Applications.tests.test_multiplier_applications -v
```

GPU inference fails explicitly when CUDA is unavailable; there is no silent CPU inference fallback. The session used to implement this runner reported that the NVIDIA driver was unavailable and `torch.cuda.is_available()` was false. Consequently application accuracy, CUDA compilation and GPU speed have **not** been measured in that session. See the backend validation record for what was actually checked.

## Why the runner is faster

- Exhaustive 8-bit product LUTs replace RTL simulator calls during inference.
- FP32 uses integer tensor translations checked against the actual full RTL wrappers. CUDA kernels fuse product generation and reduction with TorchInductor.
- Separate FP32 compiler entries and a shared LUT reducer reduce repeated design-specific compilation. Only a Dynamo recompilation-limit failure falls back to eager products on the **same CUDA device**, with a warning and recorded fallback. Other errors are reported normally.
- Row/column grouping and K chunks bound temporary product storage. Default row/column groups are 4x8 with `--product-chunk 32`; column grouping doubles the outputs processed per kernel versus the earlier 4x4 default without changing K-reduction order.
- Default inference batch size is 4 (previously 1), with four CPU data-loader workers, pinned input memory, and existing persistent-worker prefetching. This increases concurrent GPU work. Early nonfinite checks synchronize every 64 batches (previously 16), with an unconditional final check; the first batch remains checked.
- CUDA allocator blocks are retained between designs for reuse and released at application boundaries. Product kernels remain compiled by default; `--jobs 18` controls CPU preparation and `--compile-threads 18` controls CPU compilation, not GPU inference concurrency.
- Increase `--batch-size` or `--tile-group` if GPU memory permits; reduce them on out-of-memory errors. Small networks, first-use compilation, and Python launch overhead can still cause low GPU utilization. No fixed utilization percentage or speedup is promised without measurement on the target GPU. Batch size also affects per-tensor quantization in INT8/UINT8, so keep it identical across compared designs; settings are recorded and invalidate incompatible cached application results.
- CPU tensor preloading performs tokenization, normalization and ECG decoding once per model, instead of once per search evaluation. `--no-preload-data` saves host memory if needed.
- Persistent data workers and pinned/nonblocking transfers feed the GPU.
- No-degradation all-layer cases skip the entire search. Nonfinite candidates are rejected early rather than finishing an already-invalid dataset pass.
- Exact references and matching candidate evaluations are resumable. Unchanged completed jobs are skipped. Model-weight, dataset/split, code, RTL and search identities guard reuse.
- Results are written after each all-layer stage and completed job, not held until the entire experiment finishes.

`--jobs 18` parallelizes host preparation, up to the number of selected designs. It does not launch 18 competing model processes on one GPU. One inference/search worker owns the selected GPU. `--compile-threads 18` controls CPU compilation work and `--data-workers 2` controls input loading.

A larger `--batch-size` can improve GPU utilization, but it changes per-tensor quantization scales in INT8/UINT8. Keep batch size fixed for comparable experiments. If CUDA runs out of memory, reduce `--row-group` and/or `--tile-group`; `--product-chunk 16` also reduces memory but changes FP32 K-reduction order. `--no-compile-products` is a slower CUDA debugging path.

## Results and resuming

`Applications/Multiplier_Results/comparison.csv` is the consolidated application table. It contains a row per model/design/format, updated from running to all-layer evaluation to completed/failed. It records reference/all-layer/selected/held-out accuracy, relative loss, layer and operation coverage, stopping reason, evaluation count, GPU timing scope, configuration identity and failures. Hardware energy is left unavailable: the older required Genus CSV path is missing, and no energy is invented from GPU wall time or a four-lane peak rate.

Other outputs:

- `candidates.csv`: incremental candidate observations, identified by signature.
- `<model>/inventory.json`: eligible sites, splits, checkpoint and loaded-weight identities, and dataset identity.
- `<model>/reference_fp32.json`: reusable exact references and executed multiplication counts.
- `<model>/<design>_<mode>/candidate_<genes>.json`: resumable search evaluations.
- `<model>/<design>_<mode>/result.json`: candidate archive, selected sites, search status and held-out metrics.
- `configuration.json`: GPU/software and command configuration.

The default is resume. A changed signature invalidates the affected cached result. Use `--no-resume` to recompute, or a fresh `--out-dir` to preserve separate experiments. One process locks each output directory. Results from filtered runs preserve other jobs; signatures, sample counts and dataset-scope columns distinguish settings. CSV failures are never converted to zero error or successful accuracy. If a model's reference cannot load/evaluate, its requested combinations are marked `FAILED_REFERENCE` and other models are attempted.

Preparation produces a per-design manifest and raw product checks under `Applications/multiplier_application_cache`. Each 8-bit table has 65,536 operand pairs per real lane. Scalar output columns are repeated for storage uniformity, not additional unique coverage. Default FP32 verification uses 4,096 random pairs, 361 exceptional/corner pairs and 1,024 balanced-normal pairs, checking all four pipeline lanes separately. This is sampled FP32 verification, not a proof over all 2^64 operand pairs.
