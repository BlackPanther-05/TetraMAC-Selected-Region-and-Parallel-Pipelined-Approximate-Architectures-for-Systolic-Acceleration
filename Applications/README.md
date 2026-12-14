# Application experiments and NSGA-II layer selection

Run all commands from the repository root. Paths are resolved relative to this
checkout. Python 3.10+, CUDA-enabled PyTorch and a compatible NVIDIA GPU are
required for approximate inference. Install the appropriate PyTorch/torchvision
CUDA build for your system, then:

```bash
python3 -m pip install -r Applications/requirements.txt
python3 Applications/download_weights.py
python3 Applications/download_weights.py --verify-only
```

## Trained weights

| Model | Weight path under `Applications/` | Distribution |
| --- | --- | --- |
| LeNet-5 | `Lenet_5_MNIST/lenet5_3conv_weights.pth` | Included in Git |
| BERT/SST-2 | `bert_sst2/bert_sst2_final.pth` | Included in Git |
| GPT-2/SST-2 | `GPT2/gpt2_sst2_best_lora/adapter_model.safetensors` | Included adapter and classifier weights; upstream GPT-2 base also required |
| HuBERT/ECG | `HuBert_model/hubert_ecg_ptbxl.pth` | [GitHub release asset](https://github.com/BlackPanther-05/TetraMAC-Selected-Region-and-Parallel-Pipelined-Approximate-Architectures-for-Systolic-Acceleration/releases/tag/model-weights-v1), 1.1 GB |

The download helper fetches the HuBERT checkpoint into its expected location
and checks all four files against `weights_manifest.json`. It uses only Python's
standard library. No Git LFS configuration is needed. Trained checkpoint files
should be loaded only from a source you trust.

## Datasets and upstream model assets

Datasets are downloaded separately; compiler caches and VCDs are generated locally.
Prepare MNIST before running LeNet:

```bash
python3 -c 'from torchvision.datasets import MNIST; MNIST("Applications/Lenet_5_MNIST/data", train=False, download=True)'
```

For HuBERT, obtain PTB-XL 1.0.3 from PhysioNet and extract it into
`Applications/HuBert_model/ptb-xl-1.0.3/`, including `ptbxl_database.csv`,
`scp_statements.csv` and the waveform records. The test loader uses the dataset's
fold metadata. Do not substitute a training split for held-out evaluation.

The benchmark defaults to offline Hugging Face loading. Before BERT, GPT-2 or
HuBERT runs, cache the upstream repositories and SST-2 with network access:

```bash
python3 - <<'PYSETUP'
from huggingface_hub import snapshot_download
from datasets import load_dataset
for model in ("gpt2", "google/bert_uncased_L-6_H-128_A-2", "Edoardo-BS/hubert-ecg-base"):
    snapshot_download(model)
load_dataset("glue", "sst2")
PYSETUP
```

HuBERT uses the upstream model's custom code (`trust_remote_code=True`).
The repository contains fine-tuned weights/adapters; upstream model assets and
tokenizers are separate prerequisites.

## Run the current NSGA-II application experiment

`run_multiplier_applications.py` is the current entry point. It imports the
NSGA-II implementation `run_nsga` from `multiplier_benchmark.py` and the shared
model loader from `run_layer_search.py`. Keep these scripts and both backend
modules together in the checkout. Icarus Verilog, Verilator, a C++ compiler and
Make are required for RTL table preparation.

First prepare and validate the current RTL products:

```bash
python3 Applications/run_multiplier_applications.py --prepare --jobs 4
```

A bounded LeNet development run (subset results are not final accuracy evidence):

```bash
python3 Applications/run_multiplier_applications.py \
  --models lenet --designs proposed four-regions four-computation-pipeline \
  --numeric-modes int8 --device cuda:0 --fast \
  --out-dir Applications/results/nsga_smoke
```

Full model/design/format selection with NSGA-II budgets:

```bash
python3 Applications/run_multiplier_applications.py \
  --models hubert gpt2 lenet bert \
  --numeric-modes uint8 int8 fixed8 fp8 fp32 \
  --device cuda:0 --population 12 --generations 12 --max-evals 48 \
  --patience 3 --all-layer-max-drop 0.01 \
  --max-accuracy-drop 0.02 --worst-case-accuracy-drop 0.03 \
  --out-dir Applications/Multiplier_Results
```

The runner first evaluates replacing all eligible multiplication sites. A search
loss strictly below 1% skips NSGA-II by default. Otherwise NSGA-II searches layer
masks, preferring at most 2% relative loss and allowing a labeled 3% fallback.
Use `--all-layer-max-drop 0` to require zero measured degradation for the early
stop. Search and held-out examples are disjoint; held-out evaluation does not
tune the layer mask. `--max-evals`, `--generations`, `--patience` and
`--max-seconds` bound the search. GPU inference runs sequentially; `--jobs`
controls CPU RTL preparation.

Outputs include `configuration.json`, `comparison.csv`, `candidates.csv` and
per-model/design/format selection and accuracy records. Existing runs resume by
default; choose a fresh output directory or pass `--no-resume` for a new run.
See [MULTIPLIER_APPLICATIONS.md](MULTIPLIER_APPLICATIONS.md) for lane semantics,
verification and all result fields. [LAYER_SEARCH.md](LAYER_SEARCH.md) documents
the older `run_layer_search.py` workflow.
