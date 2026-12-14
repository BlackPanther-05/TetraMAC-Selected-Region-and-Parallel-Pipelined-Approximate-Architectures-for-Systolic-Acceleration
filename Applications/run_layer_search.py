#!/usr/bin/env python3
"""CUDA-only, RTL-backed L5/L0 layer selection. See LAYER_SEARCH.md."""
import argparse
from contextlib import contextmanager
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sys
import time
from functools import lru_cache

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from torch import nn
from torch.overrides import TorchFunctionMode
from torch.utils.data import DataLoader, Subset
from Applications import multiplier_benchmark as old
from Applications.rtl_layer_backend import DESIGNS, FORMATS, CACHE, ProductBackend, ApproxLayer, prepare


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def load_application(name, args):
    if name == "gpt2":
        model, tokenizer, _ = old.load_gpt2_model_from_checkpoint(old.PATH_GPT2_WEIGHTS)
        dataset, _ = old.load_val_dataset("sst2", tokenizer, max_length=256)
        checkpoint = old.PATH_GPT2_WEIGHTS / "adapter_model.safetensors"
    elif name == "bert":
        bert_name = "google/bert_uncased_L-6_H-128_A-2"
        tokenizer = old.AutoTokenizer.from_pretrained(bert_name, local_files_only=True)
        # Explicit raw validation split: never take an arbitrary cached arrow
        # which could contain training examples or another tokenization.
        dataset, _ = old.load_val_dataset("sst2", tokenizer, max_length=64)
        model = old.build_local_bert_model(num_labels=2)
        checkpoint = old.PATH_BERT_WEIGHTS
        model.load_state_dict(torch.load(checkpoint, map_location="cpu"), strict=True)
    elif name == "hubert":
        dataset = old.get_ptbxl_loader(str(old.PATH_PTBXL_DIR), batch_size=1).dataset
        model = old.build_local_hubert_classifier(num_classes=5, dropout=0.0)
        checkpoint = old.PATH_HUBERT_WEIGHTS
        state = torch.load(checkpoint, map_location="cpu")
        state = state.get("model_state", state)
        # Training's HuBERT checkpoint also stores unused pretraining heads.
        # They are not part of HubertModel's feature-extraction forward pass.
        unused = {"backbone.final_proj.0.weight", "backbone.final_proj.0.bias",
                  "backbone.label_embedding.0.weight"}
        state = {k: v for k, v in state.items() if k not in unused}
        # Do not silently evaluate randomly initialized missing weights.
        model.load_state_dict(state, strict=True)
    else:
        from torchvision import datasets, transforms
        dataset = datasets.MNIST(str(old.PATH_MNIST_ROOT), train=False, download=False,
            transform=transforms.Compose([transforms.ToTensor(), transforms.Normalize((0.1307,), (0.3081,))]))
        model = old.LeNet5()
        checkpoint = old.PATH_LENET_WEIGHTS
        old.load_lenet_weights(model, str(checkpoint))
    if args.max_samples:
        dataset = Subset(dataset, range(min(args.max_samples, len(dataset))))
    # Eager attention exposes QK^T and AV to the product interceptor. SDPA
    # is rejected if any implementation still tries to use a fused path.
    for mod in model.modules():
        if hasattr(mod, "config"):
            mod.config._attn_implementation = "eager"
    return model.float().eval().to(args.device), dataset, checkpoint


class LayerScope:
    """Inventory projection/conv layers and attention matrix products."""
    def __init__(self, model):
        self.targets = []
        self.attentions = []
        for name, mod in model.named_modules():
            if isinstance(mod, (nn.Linear, nn.Conv1d, nn.Conv2d)) or mod.__class__.__name__ == "Conv1D":
                self.targets.append((name, mod))
            cls = mod.__class__.__name__.lower()
            if "attention" in cls and (hasattr(mod, "q_proj") or hasattr(mod, "query") or hasattr(mod, "c_attn")):
                self.attentions.append((name + ".attention_products", mod))
        self.names = [n for n, _ in self.targets] + [n for n, _ in self.attentions]
        self.active_attention = []
        self.counts = {n: 0 for n in self.names}

    @contextmanager
    def configure(self, model, genes, backend=None, count=False):
        handles, replaced = [], []
        selected = dict(zip(self.names, genes))
        self.active_attention = []
        if count:
            self.counts = {n: 0 for n in self.names}
        def counter(name):
            def hook(mod, ins, out):
                if isinstance(mod, (nn.Conv1d, nn.Conv2d)):
                    per = mod.weight[0].numel()
                else:
                    per = ins[0].shape[-1]
                self.counts[name] += out.numel() * per
            return hook
        try:
            for name, mod in self.targets:
                if count:
                    handles.append(mod.register_forward_hook(counter(name)))
                if selected[name]:
                    parent_name, _, child = name.rpartition(".")
                    parent = model.get_submodule(parent_name) if parent_name else model
                    replaced.append((parent, child, mod))
                    parent._modules[child] = ApproxLayer(mod, backend)
            for name, mod in self.attentions:
                def pre(module, ins, key=name):
                    self.active_attention.append(key)
                def post(module, ins, out):
                    self.active_attention.pop()
                handles.append(mod.register_forward_pre_hook(pre))
                handles.append(mod.register_forward_hook(post))
            with AttentionProducts(self, selected, backend, count):
                yield
        finally:
            for handle in handles:
                handle.remove()
            for parent, child, mod in replaced:
                parent._modules[child] = mod
            self.active_attention = []


class AttentionProducts(TorchFunctionMode):
    def __init__(self, scope, selected, backend, count):
        self.scope, self.selected, self.backend, self.count = scope, selected, backend, count

    def __torch_function__(self, func, types, args=(), kwargs=None):
        kwargs = kwargs or {}
        name = getattr(func, "__name__", "")
        if self.scope.active_attention:
            key = self.scope.active_attention[-1]
            if "scaled_dot_product" in name:
                raise RuntimeError("Fused attention remains active; use an eager-attention model implementation")
            if name in ("matmul", "bmm", "baddbmm"):
                a, b = args[:2] if name != "baddbmm" else args[1:3]
                if self.count:
                    batch = math.prod(torch.broadcast_shapes(a.shape[:-2], b.shape[:-2]))
                    self.scope.counts[key] += batch * a.shape[-2] * a.shape[-1] * b.shape[-1]
                if self.selected[key]:
                    out = self.backend.matmul(a, b)
                    if name == "baddbmm":
                        out = kwargs.get("alpha", 1) * out
                        if kwargs.get("beta", 1) != 0:
                            out = out + kwargs.get("beta", 1) * args[0]
                    return out
        return func(*args, **kwargs)


@lru_cache(maxsize=2)
def evaluation_loader(dataset, batch_size, workers):
    options = dict(batch_size=batch_size, shuffle=False, pin_memory=True,
                   num_workers=workers, persistent_workers=workers > 0)
    if workers:
        options["prefetch_factor"] = 2
    return DataLoader(dataset, **options)


@torch.inference_mode()
def evaluate(model, dataset, name, args, desc):
    from tqdm import tqdm
    loader = evaluation_loader(dataset, args.batch_size, args.data_workers)
    labels, probabilities = [], []
    correct = torch.zeros((), device=args.device, dtype=torch.int64)
    finite = torch.ones((), device=args.device, dtype=torch.bool)
    total = 0
    torch.cuda.synchronize()
    started = time.perf_counter()
    for batch in tqdm(loader, desc=desc, disable=args.hide_progress):
        if name in ("gpt2", "bert"):
            target = batch["label"].to(args.device, non_blocking=True)
            logits = model(input_ids=batch["input_ids"].to(args.device, non_blocking=True),
                           attention_mask=batch["attention_mask"].to(args.device, non_blocking=True)).logits
        else:
            x, target = batch
            target = target.to(args.device, non_blocking=True)
            logits = model(x.to(args.device, non_blocking=True))
            logits = logits.logits if hasattr(logits, "logits") else logits
        finite &= torch.isfinite(logits).all()
        if name == "hubert":
            labels.append(target)
            probabilities.append(torch.sigmoid(logits))
        else:
            correct += (logits.argmax(-1) == target).sum()
        total += len(target)
    torch.cuda.synchronize()
    if not finite.item():
        return {"accuracy": None, "seconds_per_sample": None, "failure": "nonfinite_logits"}
    metrics = {}
    if name == "hubert":
        metrics = old.hubert_metrics(torch.cat(labels).cpu().numpy(), torch.cat(probabilities).cpu().numpy())
        acc = metrics["macro_acc"] / 100
        metrics = {k: float(v) for k, v in metrics.items() if np.isscalar(v) and np.isfinite(v)}
    else:
        acc = correct.item() / total
    return {"accuracy": acc, "seconds_per_sample": (time.perf_counter()-started)/total,
            "samples": total, "metrics": metrics}


def loss(reference, value):
    return max(0.0, (reference - value) / reference) if value is not None else math.inf


class BudgetStop(Exception):
    pass


def search_layers(n, reference, evaluate_genes, args):
    """All on first; backward seeds then NSGA-II accuracy/coverage search."""
    archive = {}
    started = time.perf_counter()
    def score(genes):
        key = tuple(int(g) for g in genes)
        if key not in archive:
            if len(archive) >= args.max_evals or (args.max_seconds > 0 and time.perf_counter()-started >= args.max_seconds):
                raise BudgetStop()
            result = evaluate_genes(key)
            drop = loss(reference, result["accuracy"])
            archive[key] = dict(result, genes=list(key), relative_drop=drop if math.isfinite(drop) else None,
                                feasible=drop < args.max_accuracy_drop,
                                approximate_layers=sum(key), total_layers=n)
        row = archive[key]
        if row["feasible"]:
            return row["accuracy"], 1 - sum(key)/n
        violation = row["relative_drop"] if row["relative_drop"] is not None else 1e6
        # Feasible candidates dominate all infeasible ones; no fake timings.
        return -1 - violation, 2 + violation
    all_on = torch.ones(n, dtype=torch.int16)
    score(all_on)
    status = {"stop_reason": "all_layers_feasible", "generations_completed": 0}
    if not archive[tuple(all_on.tolist())]["feasible"]:
        seeds = [all_on, torch.zeros(n, dtype=torch.int16)]
        # Back off from the output toward the input; NSGA-II can subsequently
        # toggle any layer, so the result is not restricted to a prefix.
        for off in range(1, n):
            gene = all_on.clone()
            gene[n-off:] = 0
            seeds.append(gene)
        try:
            # Seed at evenly spaced depths when the population is smaller.
            indices = np.unique(np.rint(np.linspace(2, len(seeds)-1, max(0, args.population-2))).astype(int)) if len(seeds) > 2 else []
            selected_seeds = seeds[:2] + [seeds[i] for i in indices]
            old.run_nsga([1]*n, score, args.population, args.generations,
                         initial_population=selected_seeds, workers=1,
                         mut_prob=1/max(n, 1), patience=args.patience,
                         accuracy_tol=1e-4, latency_rtol=0.0, status=status)
        except BudgetStop:
            status["stop_reason"] = "evaluation_or_time_budget"
    feasible = [r for r in archive.values() if r["feasible"]]
    selected = max(feasible, key=lambda r: (r["approximate_layers"], r["accuracy"])) if feasible else None
    status["evaluations"] = len(archive)
    status["objectives"] = ["maximize_accuracy", "maximize_approximate_layer_fraction"]
    if "latency_relative_tolerance" in status:
        status["coverage_relative_tolerance"] = status.pop("latency_relative_tolerance")
    return selected, list(archive.values()), status


@lru_cache(maxsize=8)
def genus_rows(path):
    with Path(path).open() as f:
        return tuple(csv.DictReader(f))


def energy_record(args, design, mode, counts, genes):
    rows = genus_rows(str(args.genus_csv))
    level = 0 if design == "proposed_2" else 5
    matches = [r for r in rows if r["Family"].lower() == design and r["DataType"] == FORMATS[mode] and int(r["Level"]) == level]
    if len(matches) != 1:
        raise ValueError(f"Expected one Genus row for {design}/{mode}/L{level}, found {len(matches)}")
    r = matches[0]
    # Use the power-reference frequency, not inferred maximum frequency.
    freq = args.power_frequency_mhz or 1e6 / float(r["Clock_Period_ps"])
    esw = float(r["Switching_Power_mW"]) * 1000 / freq
    etotal = float(r["Total_Power_mW"]) * 1000 / freq
    approx = sum(c for c, g in zip(counts.values(), genes) if g)
    exact = sum(counts.values()) - approx
    return {"approximate_multiplications_per_sample": approx,
            "exact_multiplications_per_sample": exact,
            "genus_design": r["Design"], "power_reference_frequency_mhz": freq,
            "frequency_assumption": "user supplied" if args.power_frequency_mhz else "Genus constraint clock; verify against power activity",
            "switching_energy_per_mul_pj": esw, "total_energy_per_mul_pj": etotal,
            "approximate_switching_energy_per_sample_pj": approx * esw,
            "approximate_total_energy_per_sample_pj": approx * etotal,
            "combined_multiplier_energy_per_sample_pj": approx * etotal + exact * (args.exact_energy_pj or 0) if exact == 0 or args.exact_energy_pj is not None else None,
            "exclusions": "non-multiplier arithmetic, quantization adapters, memory, control; exact-layer energy unknown unless provided"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepare", action="store_true", help="Build/verify RTL tables only; no application runs")
    p.add_argument("--baseline-only", action="store_true")
    p.add_argument("--models", nargs="+", default=["gpt2", "bert", "hubert", "lenet"], choices=["gpt2", "bert", "hubert", "lenet"])
    p.add_argument("--designs", nargs="+", default=list(DESIGNS), choices=DESIGNS)
    p.add_argument("--numeric-modes", nargs="+", default=["fp32"], choices=list(FORMATS))
    p.add_argument("--device", default="cuda")
    p.add_argument("--batch-size", type=int, default=1)
    p.add_argument("--product-chunk", type=int, default=32)
    p.add_argument("--tile-group", type=int, default=4,
                   help="Output tiles per GPU reduction launch; larger values use more temporary memory")
    p.add_argument("--row-group", type=int, default=4,
                   help="Row tiles per reduction launch; combines with --tile-group")
    p.add_argument("--data-workers", type=int, default=2,
                   help="Persistent CPU data-loading workers; 0 disables multiprocessing")
    p.add_argument("--compile-threads", type=int, default=0,
                   help="TorchInductor compile workers; 0 uses all CPU cores")
    p.add_argument("--product-backend", default="torch-compile", choices=["torch-compile", "torch-eager", "numba"],
                   help="CUDA product implementation for approximate multipliers; numba is experimental and may segfault")
    p.add_argument("--no-compile-products", action="store_true", help="Disable CUDA product fusion for debugging (slower)")
    p.add_argument("--verify-backend", action="store_true",
                   help="Run extra CUDA/RTL backend self-checks during backend construction; slower")
    p.add_argument("--population", type=int, default=16)
    p.add_argument("--generations", type=int, default=40)
    p.add_argument("--patience", type=int, default=5)
    p.add_argument("--max-evals", type=int, default=256)
    p.add_argument("--max-seconds", type=float, default=0)
    p.add_argument("--fast", action="store_true",
                   help="Short development run: fewer samples and search evaluations")
    p.add_argument("--max-accuracy-drop", type=float, default=0.02, help="Strict relative loss bound")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max-samples", type=int, default=None, help="Debug subset; do not use for final paper results")
    p.add_argument("--hide-progress", action="store_true")
    p.add_argument("--cache", type=Path, default=CACHE)
    p.add_argument("--out-dir", type=Path, default=ROOT / "Applications" / "l5_layer_search" / "rtl_cuda")
    p.add_argument("--genus-csv", type=Path, default=ROOT / "Paper_Results/ASIC_Results/genus/asic_genus_summary.csv")
    p.add_argument("--power-frequency-mhz", type=float, default=None)
    p.add_argument("--exact-energy-pj", type=float, default=None, help="Exact FP32 multiplier total energy per multiply")
    args = p.parse_args()
    if args.prepare:
        prepare(args.cache)
        return
    if not args.device.startswith("cuda") or not torch.cuda.is_available():
        p.error("CUDA is required for all inference, including FP32 references; no CPU fallback")
    if min(args.batch_size, args.product_chunk, args.tile_group, args.row_group, args.population, args.max_evals) < 1 or args.generations < 0 or args.patience < 0 or args.data_workers < 0 or args.compile_threads < 0:
        p.error("Invalid batch, chunk, population, evaluation or generation limit")
    if not 0 < args.max_accuracy_drop < 1:
        p.error("--max-accuracy-drop must lie between zero and one")
    if args.power_frequency_mhz is not None and args.power_frequency_mhz <= 0:
        p.error("Power reference frequency must be positive")
    if args.exact_energy_pj is not None and args.exact_energy_pj < 0:
        p.error("Exact energy must be nonnegative")
    if args.no_compile_products:
        args.product_backend = "torch-eager"
    if args.fast:
        args.max_samples = args.max_samples or 1000
        args.population = min(args.population, 8)
        args.generations = min(args.generations, 8)
        args.max_evals = min(args.max_evals, 32)
        args.patience = min(args.patience, 3)
    if args.product_backend == "numba" and any(mode != "fp32" for mode in args.numeric_modes):
        p.error("--product-backend numba currently supports --numeric-modes fp32 only")
    if args.product_backend == "numba":
        print("Warning: --product-backend numba is disabled for full-model runs because it can segfault; using torch-compile instead", flush=True)
        args.product_backend = "torch-compile"
    if args.product_backend == "torch-compile":
        compile_threads = args.compile_threads or (os.cpu_count() or 1)
        os.environ["TORCHINDUCTOR_COMPILE_THREADS"] = str(compile_threads)
        try:
            import torch._inductor.config as inductor_config
            inductor_config.compile_threads = compile_threads
        except Exception:
            pass
        print(f"Using {compile_threads} TorchInductor compile threads", flush=True)
    torch.cuda.set_device(torch.device(args.device).index or 0)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cudnn.benchmark = False
    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if not args.baseline_only:
        if not (args.cache / "manifest.json").exists():
            p.error("RTL tables are missing; first run this script with --prepare")
        # Fail before costly reference inference when hardware rows are absent.
        for design in args.designs:
            for mode in args.numeric_modes:
                energy_record(args, design, mode, {"preflight": 0}, [1])
    config = {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()}
    save(args.out_dir / "configuration.json", config)
    summary = []
    backend_cache = {}
    for name in args.models:
        model, dataset, checkpoint = load_application(name, args)
        scope = LayerScope(model)
        if not scope.names or len(dataset) < 2:
            raise RuntimeError("No eligible layers or insufficient evaluation examples")
        indices = np.random.default_rng(args.seed).permutation(len(dataset)).tolist()
        midpoint = len(indices)//2
        search_data, test_data = Subset(dataset, indices[:midpoint]), Subset(dataset, indices[midpoint:])
        folder = args.out_dir / name
        save(folder / "inventory.json", {"layers": scope.names, "search_indices": indices[:midpoint],
             "heldout_indices": indices[midpoint:], "checkpoint_sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
             "metric": "macro binary accuracy at threshold 0.5" if name == "hubert" else "classification accuracy",
             "scope": "Linear/Conv projections, Conv1d/Conv2d, attention QK and AV; remaining arithmetic exact FP32"})
        zeros = [0]*len(scope.names)
        with scope.configure(model, zeros, count=True):
            ref_search = evaluate(model, search_data, name, args, f"{name} FP32 search reference")
        counts_search = {k: v/len(search_data) for k, v in scope.counts.items()}
        with scope.configure(model, zeros, count=True):
            ref_test = evaluate(model, test_data, name, args, f"{name} FP32 held-out reference")
        counts_test = {k: v/len(test_data) for k, v in scope.counts.items()}
        if not ref_search["accuracy"] or not ref_test["accuracy"]:
            raise RuntimeError("Invalid/zero reference accuracy; relative loss cannot be evaluated")
        if any(counts_test[n] == 0 for n, _ in scope.attentions):
            raise RuntimeError("An attention product site was not intercepted; refusing incomplete coverage")
        save(folder / "reference_fp32.json", {"search": ref_search, "heldout": ref_test,
             "full_accuracy": (ref_search["accuracy"]*len(search_data)+ref_test["accuracy"]*len(test_data))/len(dataset),
             "search_multiplications_per_sample": counts_search, "heldout_multiplications_per_sample": counts_test})
        if args.baseline_only:
            del model
            torch.cuda.empty_cache()
            continue
        effective_product_backend = args.product_backend
        for design in args.designs:
            for mode in args.numeric_modes:
                backend_key = (design, mode, args.device, str(args.cache), args.product_chunk,
                               args.tile_group, args.row_group, effective_product_backend)
                if backend_key not in backend_cache:
                    backend_cache[backend_key] = ProductBackend(design, mode, args.device, args.cache, args.product_chunk,
                        compile_products=effective_product_backend != "torch-eager",
                        tile_group=args.tile_group, row_group=args.row_group,
                        product_backend=effective_product_backend, verify_backend=args.verify_backend)
                backend = backend_cache[backend_key]
                target = folder / f"{design}_{mode}"
                target.mkdir(parents=True, exist_ok=True)
                def candidate(genes):
                    with scope.configure(model, genes, backend):
                        row = evaluate(model, search_data, name, args, f"{name} {design}/{mode} {sum(genes)}/{len(genes)} layers")
                    save(target / ("candidate_" + "".join(map(str, genes)) + ".json"), dict(row, genes=list(genes)))
                    return row
                selected, archive, status = search_layers(len(scope.names), ref_search["accuracy"], candidate, args)
                result = {"model": name, "design": design, "level": 0 if design == "proposed_2" else 5,
                          "numeric_mode": mode, "status": status, "selected": selected, "search_archive": archive}
                if selected is not None:
                    with scope.configure(model, selected["genes"], backend):
                        heldout = evaluate(model, test_data, name, args, f"{name} {design}/{mode} held-out")
                    drop = loss(ref_test["accuracy"], heldout["accuracy"])
                    result.update(heldout=heldout, heldout_relative_drop=drop if math.isfinite(drop) else None,
                        heldout_feasible=drop < args.max_accuracy_drop,
                        selected_layers=[n for n, bit in zip(scope.names, selected["genes"]) if bit],
                        energy=energy_record(args, design, mode, counts_test, selected["genes"]))
                feasible_rows = [r for r in archive if r["feasible"]]
                with (target / "layer_suitability.csv").open("w", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=["layer", "selected", "multiplications_per_sample",
                        "feasible_configurations", "feasible_configurations_including_layer"])
                    writer.writeheader()
                    for i, layer in enumerate(scope.names):
                        writer.writerow({"layer": layer,
                            "selected": bool(selected and selected["genes"][i]),
                            "multiplications_per_sample": counts_test[layer],
                            "feasible_configurations": len(feasible_rows),
                            "feasible_configurations_including_layer": sum(r["genes"][i] for r in feasible_rows)})
                save(target / "result.json", result)
                summary.append({"model": name, "design": design, "numeric_mode": mode,
                    "approximate_layers": selected["approximate_layers"] if selected else 0,
                    "total_layers": len(scope.names), "heldout_feasible": result.get("heldout_feasible", False),
                    "heldout_accuracy": result.get("heldout", {}).get("accuracy"),
                    "heldout_relative_drop": result.get("heldout_relative_drop"),
                    "approximate_energy_pj": result.get("energy", {}).get("approximate_total_energy_per_sample_pj"),
                    "combined_energy_pj": result.get("energy", {}).get("combined_multiplier_energy_per_sample_pj"),
                    "stop_reason": status["stop_reason"]})
                with (args.out_dir / "summary.csv").open("w", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=list(summary[0])); writer.writeheader(); writer.writerows(summary)
                print(f"Completed {name}/{design}/{mode}: {status['stop_reason']}", flush=True)
                torch.cuda.empty_cache()
        del model
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
