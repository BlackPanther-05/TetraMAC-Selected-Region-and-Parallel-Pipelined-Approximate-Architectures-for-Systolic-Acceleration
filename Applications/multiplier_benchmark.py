"""
Unified multiplier benchmark for three applications:
  • BERT on SST-2 (binary sentiment)
  • HuBERT ECG on PTB-XL (5-way multi-label)
  • LeNet-5 on MNIST

Features
--------
* Baseline (exact FP32) reference for every model.
* RTL, RTL_proposed, RTL_proposed_2 multiplier emulation.
* NSGA-II layer-level search for BERT and HuBERT.
* LeNet-5 forces all layers to use the chosen multiplier.
* Latency measured per-sample; results exported to per-model folders.
* Progress bars shown for ALL evaluation passes (BERT, HuBERT, LeNet).
* Detailed, intuitive plots saved per model.

Folder layout
-------------
  <out_dir>/
    lenet/
      results.json
      lenet_design_mode.png           (LeNet-specific design×mode chart)
      plots/
        lenet_summary.png
        lenet_<design>_<mode>_layer_sensitivity.png
        ...
    bert/
      results.json
      plots/  ...
    hubert/
      results.json
      plots/  ...
    all_models_comparison.png
    multiplier_results.json    (full combined dump)

Usage
-----
  python3 Applications/multiplier_benchmark.py --models bert hubert lenet \\
          --device cuda --out_dir Results_tabulation
"""

from __future__ import annotations

import argparse
import copy
import csv
import glob
import json
import math
import os
import random
import re
import sys
import textwrap
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.cm as cm
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader
from tqdm import tqdm

# ---------------------------------------------------------------------------
# Repository root on sys.path
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

# ---------------------------------------------------------------------------
# Asset paths  (never changed)
# ---------------------------------------------------------------------------
ASSETS               = ROOT / "Applications"
PATH_BERT_WEIGHTS    = ASSETS / "bert_sst2"     / "bert_sst2_final.pth"
PATH_GPT2_WEIGHTS    = ASSETS / "GPT2" / "gpt2_sst2_best_lora"
PATH_HUBERT_WEIGHTS  = ASSETS / "HuBert_model"  / "hubert_ecg_ptbxl.pth"
PATH_PTBXL_DIR       = ASSETS / "HuBert_model"  / "ptb-xl-1.0.3"
PATH_LENET_WEIGHTS   = ASSETS / "Lenet_5_MNIST" / "lenet5_3conv_weights.pth"
PATH_MNIST_ROOT      = ASSETS / "Lenet_5_MNIST" / "data"
PATH_SST2_CACHE_ROOT = (
    Path.home() / ".cache" / "huggingface" / "datasets" / "glue" / "sst2"
)

# ---------------------------------------------------------------------------
# Optional CuPy
# ---------------------------------------------------------------------------
try:
    import cupy as cp  # noqa: F401
    _HAS_CUPY = True
except Exception:
    _HAS_CUPY = False

# ---------------------------------------------------------------------------
# HuggingFace offline mode
# ---------------------------------------------------------------------------
os.environ.setdefault("HF_HUB_OFFLINE",                "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE",           "1")
os.environ.setdefault("HF_DATASETS_OFFLINE",            "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS",  "1")

# ---------------------------------------------------------------------------
# Project-local imports
# ---------------------------------------------------------------------------
from Applications.HuBert_model.custom_inference_Hubert import DEFAULT_OUT_CHUNK
from Applications.HuBert_model.approx_hubert_ecg_inference import (
    HuBERTECGClassifier,
    get_test_loader as get_ptbxl_loader,
    compute_metrics as hubert_metrics,
)

from peft import PeftModel
from transformers import (
    AutoConfig,
    AutoModelForSequenceClassification,
    AutoModelForCausalLM,
    GPT2Config,
    AutoTokenizer,
    BertConfig,
    BertForSequenceClassification,
    HubertConfig,
    HubertModel,
)
from datasets import Dataset, load_dataset


# ============================================================================
# Design / numeric-mode constants
# ============================================================================

class Design:
    RTL       = "rtl"
    RTL_PROP  = "rtl_proposed"
    RTL_PROP2 = "rtl_proposed_2"
    OPACT     = "opact"
    SCALETRIM = "scaletrim"
    ACBAM     = "acbam"
    FPLNS     = "fplns"

    @classmethod
    def all(cls):
        return [cls.RTL, cls.RTL_PROP2, cls.OPACT, cls.SCALETRIM, cls.ACBAM, cls.FPLNS]

    @classmethod
    def label(cls, d: str) -> str:
        return {"rtl": "Baseline", 
                "rtl_proposed_2": "Proposed-2",
                "opact": "OPACT", "scaletrim": "scaleTRIM",
                "acbam": "ACBAM", "fplns": "FPLNS"}.get(d, d)


class NumericMode:
    FP32   = "fp32"
    FP8    = "fp8"
    INT8   = "int8"
    UINT8  = "uint8"
    FIXED8 = "fixed8"

    @classmethod
    def all(cls):
        return [cls.FP32, cls.FP8, cls.INT8, cls.UINT8, cls.FIXED8]


REGION_NAMES          = ("LL", "LH", "HL", "HH")
DEFAULT_REGION_LEVELS = (2, 2, 2, 2)

# ---------------------------------------------------------------------------
# Hardware reference numbers  (will be overridden by Genus reports when available)
# ---------------------------------------------------------------------------
_HW_TABLE = {
    "baseline":        (0.0,  0.0),
    Design.RTL:        (10.0, 1.00),
    Design.RTL_PROP:   (10.0, 0.33),
    Design.RTL_PROP2:  (30.0, 1.00),
    Design.OPACT:      (12.0, 1.00),
    Design.SCALETRIM:  (15.0, 1.00),
    Design.ACBAM:      (14.0, 1.00),
    Design.FPLNS:      (11.0, 1.00),
}

# ---------------------------------------------------------------------------
# Genus Report Parser — extract power, timing, and energy from opt reports
# ---------------------------------------------------------------------------

# Mapping between numeric mode names and Genus report data-type prefixes.
# The repository uses distinct folders for FP8 reports (fp8_e4m3) while the
# other modes use the more generic names below.
_NM_TO_DTYPE = {
    NumericMode.FP32:   ["floating_point"],
    NumericMode.FP8:    ["fp8_e4m3", "floating_point"],
    NumericMode.INT8:   ["signed_int"],
    NumericMode.UINT8:  ["unsigned_int"],
    NumericMode.FIXED8: ["fixed_point"],
}

# Mapping for SOTA report folder naming convention
_NM_TO_SOTA_DTYPE = {
    NumericMode.FP32:   "FP32",
    NumericMode.FP8:    "FP32",
    NumericMode.INT8:   "int8",
    NumericMode.UINT8:  "UINT8",
    NumericMode.FIXED8: "Fixed8",
}

# Design to report prefix used by the repository's Genus report tree.
# The generated folders follow names such as base_floating_point_mul_L0,
# proposed_1_fixed_point_mul_L0, and acbam_signed_int_mul_L0.
_DESIGN_TO_PREFIX = {
    Design.RTL:       "base",
    Design.RTL_PROP:  "proposed_1",
    Design.RTL_PROP2: "proposed_2",
    Design.OPACT:     "opact",
    Design.SCALETRIM: "scaletrim",
    Design.ACBAM:     "acbam",
    Design.FPLNS:     "fplns",
}

# Legacy mapping retained for older report layouts.
_LEGACY_DESIGN_TO_P = {
    Design.RTL:       "p_0",
    Design.RTL_PROP:  "p_1",
    Design.RTL_PROP2: "p_2",
}

REFERENCE_PERIOD_PS = 1000.0   # 1 GHz target


def _parse_genus_qor(qor_path: Path) -> Dict:
    """Parse a Genus QoR report for clock period and critical path slack."""
    clock_period = None
    worst_slack = None
    for line in qor_path.read_text().splitlines():
        line = line.strip()
        # Clock period line:  VCLK  1000.0  or  clk  1000.0
        if clock_period is None:
            m = re.match(r'^(?:VCLK|vclk|clk)\s+([\d.]+)', line)
            if m:
                clock_period = float(m.group(1))
                continue
        # Slack line:  VCLK   -377.5  -11560.6   31   or  clk   0.0  0.0  0
        if worst_slack is None:
            m = re.match(r'^(?:VCLK|vclk|clk)\s+([+-]?[\d.]+)\s+([+-]?[\d.]+)\s+(\d+)', line)
            if m:
                worst_slack = float(m.group(1))
    return {
        "clock_period_ps": clock_period or REFERENCE_PERIOD_PS,
        "worst_slack_ps": worst_slack if worst_slack is not None else 0.0,
    }


def _parse_genus_power(power_path: Path) -> Dict:
    """Parse a Genus power report for leakage, internal, switching, total power."""
    for line in power_path.read_text().splitlines():
        m = re.match(
            r'\s*Subtotal\s+'
            r'([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s+'
            r'([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s+'
            r'([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s+'
            r'([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)',
            line
        )
        if m:
            return {
                "leakage_W": float(m.group(1)),
                "internal_W": float(m.group(2)),
                "switching_W": float(m.group(3)),
                "total_power_W": float(m.group(4)),
            }
    return {"leakage_W": 0.0, "internal_W": 0.0, "switching_W": 0.0, "total_power_W": 0.0}


def _compute_operating_freq_ghz(slack_ps: float) -> float:
    """Compute actual operating frequency from worst slack.
    If slack >= 0, design meets 1 GHz. Otherwise, period must increase.
    """
    if slack_ps >= 0:
        return 1.0
    actual_period_ps = REFERENCE_PERIOD_PS + abs(slack_ps)
    return REFERENCE_PERIOD_PS / actual_period_ps


def _find_report_pair(reports_root: Path, design: str, nm: str, level: int = 0
                      ) -> Optional[Tuple[Path, Path]]:
    """Find QoR and power report files for a given design/numeric-mode/level."""
    dtype_prefixes = _NM_TO_DTYPE.get(nm, ["floating_point"])
    if design in _DESIGN_TO_PREFIX:
        prefixes = [_DESIGN_TO_PREFIX[design]]
        legacy_p = _LEGACY_DESIGN_TO_P.get(design)
        if legacy_p is not None:
            prefixes.append(legacy_p)
        prefixes.append(design)
        for prefix in prefixes:
            for dtype_prefix in dtype_prefixes:
                module_name = f"{prefix}_{dtype_prefix}_mul_L{level}"
                opt_dir = reports_root / module_name / "cadence_45nm" / "opt"
                qor = opt_dir / f"{module_name}_syn_opt_qor.rpt"
                pwr = opt_dir / f"{module_name}_syn_opt_power.rpt"
                if qor.exists() and pwr.exists():
                    return qor, pwr

        # Fallback to the older layout that embedded the design code in the module name.
        for dtype_prefix in dtype_prefixes:
            legacy_module = f"{dtype_prefix}_mul_{_LEGACY_DESIGN_TO_P.get(design, 'p_0')}_L{level}"
            opt_dir = reports_root / legacy_module / "cadence_45nm" / "opt"
            qor = opt_dir / f"{legacy_module}_syn_opt_qor.rpt"
            pwr = opt_dir / f"{legacy_module}_syn_opt_power.rpt"
            if qor.exists() and pwr.exists():
                return qor, pwr

    if design in (Design.OPACT, Design.SCALETRIM, Design.ACBAM, Design.FPLNS):
        sota_dtype = _NM_TO_SOTA_DTYPE.get(nm, "FP32")
        folder_name = f"{design}_{sota_dtype}"
        opt_dir = reports_root / "SOTA_Reports" / folder_name / "cadence_45nm" / "opt"
        module_name = f"{design}_{sota_dtype}"
        qor = opt_dir / f"{module_name}_syn_opt_qor.rpt"
        pwr = opt_dir / f"{module_name}_syn_opt_power.rpt"
        if qor.exists() and pwr.exists():
            return qor, pwr
    return None


def parse_design_energy(reports_root: Path, design: str, nm: str, level: int = 0
                        ) -> Optional[Dict]:
    """Parse Genus reports and compute energy per multiply for a design."""
    pair = _find_report_pair(reports_root, design, nm, level)
    if pair is None:
        return None
    qor_path, pwr_path = pair
    qor = _parse_genus_qor(qor_path)
    pwr = _parse_genus_power(pwr_path)
    freq_ghz = _compute_operating_freq_ghz(qor["worst_slack_ps"])
    freq_hz = freq_ghz * 1e9
    # Energy per multiply = Power / Frequency  (Joules)
    energy_per_mul_J = pwr["total_power_W"] / freq_hz if freq_hz > 0 else 0.0
    energy_per_mul_pJ = energy_per_mul_J * 1e12
    period_ns = 1.0 / freq_ghz if freq_ghz > 0 else float("inf")
    return {
        "design": design,
        "design_label": Design.label(design),
        "numeric_mode": nm,
        "level": level,
        "clock_period_ps": qor["clock_period_ps"],
        "worst_slack_ps": qor["worst_slack_ps"],
        "op_freq_ghz": round(freq_ghz, 6),
        "period_ns": round(period_ns, 4),
        "leakage_W": pwr["leakage_W"],
        "internal_W": pwr["internal_W"],
        "switching_W": pwr["switching_W"],
        "total_power_W": pwr["total_power_W"],
        "total_power_mW": pwr["total_power_W"] * 1e3,
        "energy_per_mul_pJ": round(energy_per_mul_pJ, 6),
        "throughput_Gmul_s": round(freq_ghz, 6),  # 1 mul/cycle for combinational
    }


# ---------------------------------------------------------------------------
# Model multiply-count calculator
# ---------------------------------------------------------------------------

def _conv2d_muls(in_ch, out_ch, kH, kW, Ho, Wo):
    """Multiplications for one Conv2d layer."""
    return in_ch * kH * kW * out_ch * Ho * Wo


def _linear_muls(in_f, out_f):
    """Multiplications for one Linear/FC layer."""
    return in_f * out_f


def count_lenet_muls() -> int:
    """Total multiplications for one inference of LeNet-5 (input 1×28×28)."""
    # conv1: 1->6, k=5, input 28x28 -> output 24x24
    m = _conv2d_muls(1, 6, 5, 5, 24, 24)
    # pool 24->12
    # conv2: 6->16, k=5, input 12x12 -> output 8x8
    m += _conv2d_muls(6, 16, 5, 5, 8, 8)
    # pool 8->4
    # conv3: 16->32, k=3, input 4x4 -> output 2x2
    m += _conv2d_muls(16, 32, 3, 3, 2, 2)
    # pool 2->1 -> flatten to 32
    # fc1: 32->120
    m += _linear_muls(32, 120)
    # fc2: 120->84
    m += _linear_muls(120, 84)
    # fc3: 84->10
    m += _linear_muls(84, 10)
    return m



def count_gpt2_muls() -> int:
    """Total multiplications for one inference of GPT-2 small (12 layers, 768 hidden, 12 heads, seq=64)."""
    h = 768; L = 12; seq = 64
    per_layer = 0
    # QKV: 3 * seq * h * h
    per_layer += 3 * seq * h * h
    # attn scores & out: seq * seq * h + seq * seq * h
    per_layer += 2 * seq * seq * h
    # proj: seq * h * h
    per_layer += seq * h * h
    # FFN: seq * h * 4*h + seq * 4*h * h
    per_layer += 8 * seq * h * h
    total = L * per_layer
    # Classification head: h * 2
    total += h * 2
    return total


def count_gpt2_muls() -> int:
    """Total multiplications for one inference of GPT-2 small (12 layers, 768 hidden, 12 heads, seq=256)."""
    h = 768; L = 12; seq = 256
    per_layer = 0
    # QKV: 3 * seq * h * h
    per_layer += 3 * seq * h * h
    # attn scores & out: seq * seq * h + seq * seq * h
    per_layer += 2 * seq * seq * h
    # proj: seq * h * h
    per_layer += seq * h * h
    # FFN: seq * h * 4*h + seq * 4*h * h
    per_layer += 8 * seq * h * h
    total = L * per_layer
    # Classification head: h * 2
    total += h * 2
    return total

def count_bert_muls() -> int:
    """Total multiplications for one inference of BERT (h=128, L=6, heads=2, ffn=512, seq=64)."""
    h = 128; L = 6; heads = 2; ffn = 512; seq = 64
    per_layer = 0
    # QKV projections: 3 * (seq * h * h)
    per_layer += 3 * seq * h * h
    # Attention scores: seq * seq * (h // heads) * heads = seq * seq * h
    per_layer += seq * seq * h
    # Attention output: seq * seq * (h // heads) * heads
    per_layer += seq * seq * h
    # Output projection: seq * h * h
    per_layer += seq * h * h
    # FFN: seq * h * ffn + seq * ffn * h
    per_layer += seq * h * ffn + seq * ffn * h
    total = L * per_layer
    # Classifier head: h * 2
    total += h * 2
    return total


def count_hubert_muls() -> int:
    """Total multiplications for one inference of HuBERT (h=768, L=12, heads=12, ffn=3072).
    Approximate: conv feature extractor + transformer encoder + classification head.
    Input: 16000 samples (1 second of audio at 16kHz).
    """
    # Conv feature extractor (5 layers, approx output length ~ 49 frames)
    # conv1: 1->512, k=10, stride=5, L_in=16000 -> L_out=3199
    conv_muls = 1 * 512 * 10 * 3199
    # conv2: 512->512, k=3, stride=2, L_in=3199 -> L_out=1599
    conv_muls += 512 * 512 * 3 * 1599
    # conv3: 512->512, k=3, stride=2, L_in=1599 -> L_out=799
    conv_muls += 512 * 512 * 3 * 799
    # conv4: 512->512, k=2, stride=2, L_in=799 -> L_out=399
    conv_muls += 512 * 512 * 2 * 399
    # conv5: 512->512, k=2, stride=2, L_in=399 -> L_out=199
    conv_muls += 512 * 512 * 2 * 199
    # Feature projection: 512->768, L=199
    conv_muls += 199 * 512 * 768

    seq = 199  # sequence length after conv
    h = 768; L = 12; heads = 12; ffn = 3072
    per_layer = 0
    per_layer += 3 * seq * h * h       # QKV
    per_layer += seq * seq * h          # attn scores
    per_layer += seq * seq * h          # attn output
    per_layer += seq * h * h            # output proj
    per_layer += seq * h * ffn + seq * ffn * h  # FFN
    total = conv_muls + L * per_layer
    # Classification head: h->h//2 + h//2->5
    total += h * (h // 2) + (h // 2) * 5
    return total


_MODEL_MUL_COUNTS = {
    "lenet": count_lenet_muls(),
    "bert": count_bert_muls(),
    "hubert": count_hubert_muls(),
    "gpt2": count_gpt2_muls(),
}


def compute_energy_per_inference(energy_per_mul_pJ: float, model_name: str) -> float:
    """Compute energy per inference in µJ."""
    n_muls = _MODEL_MUL_COUNTS.get(model_name, 0)
    return energy_per_mul_pJ * n_muls * 1e-6  # pJ * count -> µJ


# ---------------------------------------------------------------------------
# Full energy analysis: parse all Genus reports
# ---------------------------------------------------------------------------

def run_energy_analysis(reports_root: Path, designs: List[str],
                        numeric_modes: List[str]) -> List[Dict]:
    """Parse Genus reports for all design×dtype combinations and compute energy metrics."""
    rows = []
    for design in designs:
        # For base and proposed designs, levels go up to L5/L2; SOTA has no levels.
        if design in _DESIGN_TO_PREFIX:
            max_levels = {Design.RTL: 6, Design.RTL_PROP: 3, Design.RTL_PROP2: 3}
            n_levels = max_levels.get(design, 1)
        else:
            n_levels = 1  # SOTA designs have no level concept in reports
        for nm in numeric_modes:
            for lv in range(n_levels):
                entry = parse_design_energy(reports_root, design, nm, lv)
                if entry is None:
                    continue
                # Add energy per inference for each model
                for model_name in ("lenet", "bert", "hubert", "gpt2"):
                    n_muls = _MODEL_MUL_COUNTS[model_name]
                    epi_uJ = compute_energy_per_inference(entry["energy_per_mul_pJ"], model_name)
                    entry[f"muls_{model_name}"] = n_muls
                    entry[f"energy_inf_{model_name}_uJ"] = round(epi_uJ, 6)
                rows.append(entry)
    return rows


def export_energy_csv(energy_rows: List[Dict], out_path: Path):
    """Write comprehensive energy comparison CSV."""
    if not energy_rows:
        return
    fieldnames = [
        "Design", "Design_Label", "DataType", "Level",
        "Total_Power_mW", "Leakage_W", "Internal_W", "Switching_W",
        "Worst_Slack_ps", "Op_Freq_GHz", "Period_ns",
        "Energy_per_Mul_pJ", "Throughput_Gmul_s",
        "LeNet_Muls", "LeNet_Energy_Inf_uJ",
        "BERT_Muls", "BERT_Energy_Inf_uJ",
        "HuBERT_Muls", "HuBERT_Energy_Inf_uJ", "GPT2_Energy_Inf_uJ",
        "GPT2_Muls", "GPT2_Energy_Inf_uJ",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in energy_rows:
            w.writerow({
                "Design": r["design"],
                "Design_Label": r["design_label"],
                "DataType": r["numeric_mode"],
                "Level": r["level"],
                "Total_Power_mW": f"{r['total_power_mW']:.4f}",
                "Leakage_W": f"{r['leakage_W']:.6e}",
                "Internal_W": f"{r['internal_W']:.6e}",
                "Switching_W": f"{r['switching_W']:.6e}",
                "Worst_Slack_ps": f"{r['worst_slack_ps']:.1f}",
                "Op_Freq_GHz": f"{r['op_freq_ghz']:.4f}",
                "Period_ns": f"{r['period_ns']:.4f}",
                "Energy_per_Mul_pJ": f"{r['energy_per_mul_pJ']:.4f}",
                "Throughput_Gmul_s": f"{r['throughput_Gmul_s']:.4f}",
                "LeNet_Muls": r.get("muls_lenet", 0),
                "LeNet_Energy_Inf_uJ": f"{r.get('energy_inf_lenet_uJ', 0):.4f}",
                "BERT_Muls": r.get("muls_bert", 0),
                "BERT_Energy_Inf_uJ": f"{r.get('energy_inf_bert_uJ', 0):.4f}",
                "HuBERT_Muls": r.get("muls_hubert", 0),
                "HuBERT_Energy_Inf_uJ": f"{r.get('energy_inf_hubert_uJ', 0):.4f}",
                "GPT2_Energy_Inf_uJ": f"{r.get('energy_inf_gpt2_uJ', 0):.4f}",
                "GPT2_Muls": r.get("muls_gpt2", 0),
                "GPT2_Energy_Inf_uJ": f"{r.get('energy_inf_gpt2_uJ', 0):.4f}",
            })
    print(f"[CSV] Energy comparison → {out_path}")


def resolve_reports_root(explicit_root: Optional[Path]) -> Path:
    """Resolve a usable Genus reports root, preferring the repository copy."""
    candidates = []
    if explicit_root is not None:
        candidates.append(explicit_root)
    candidates.extend([
        ROOT / "Paper_Results" / "genus" / "reports",
        ROOT / "reports",
        Path("Paper_Results/genus/reports"),
        Path("reports"),
    ])
    for c in candidates:
        if c.exists():
            return c
    return explicit_root or (ROOT / "Paper_Results" / "genus" / "reports")


def make_json_safe(obj):
    """Recursively convert numpy/torch/path objects into JSON-serializable values."""
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, dict):
        return {str(k): make_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [make_json_safe(v) for v in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, torch.Tensor):
        return obj.detach().cpu().tolist()
    return obj


def export_paper_artifacts(results: Dict, energy_rows: List[Dict], out_dir: Path,
                           reports_root: Path):
    """Export a compact JSON summary and LaTeX snippets for paper-ready tables."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paper_dir = out_dir / "paper"
    paper_dir.mkdir(parents=True, exist_ok=True)

    preferred_designs = ["rtl_proposed_2", "rtl_proposed", "rtl", "opact", "scaletrim", "acbam", "fplns"]
    energy_entry = None
    for design in preferred_designs:
        entry = next((r for r in energy_rows if r.get("design") == design and r.get("numeric_mode") == "fp32" and r.get("level") == 0), None)
        if entry is not None:
            energy_entry = entry
            break
    if energy_entry is None and energy_rows:
        energy_entry = energy_rows[0]

    summary_rows = []
    for model_name in ("lenet", "bert", "hubert"):
        model_data = results.get(model_name, {})
        baseline = model_data.get("baseline", {}) if isinstance(model_data, dict) else {}
        acc_pct = float(baseline.get("acc", 0.0)) * 100.0
        lat_ms = float(baseline.get("latency", 0.0)) * 1000.0
        if energy_entry is None:
            energy_per_mul_pJ = 0.0
            energy_per_inf_uJ = 0.0
            fmax_ghz = 0.0
        else:
            energy_per_mul_pJ = float(energy_entry.get("energy_per_mul_pJ", 0.0))
            energy_per_inf_uJ = compute_energy_per_inference(energy_per_mul_pJ, model_name)
            fmax_ghz = float(energy_entry.get("op_freq_ghz", 0.0))
        summary_rows.append({
            "model": model_name,
            "accuracy_pct": round(acc_pct, 2),
            "latency_ms": round(lat_ms, 3),
            "energy_per_mul_pJ": round(energy_per_mul_pJ, 3),
            "energy_per_inference_uJ": round(energy_per_inf_uJ, 3),
            "fmax_ghz": round(fmax_ghz, 3),
            "design": energy_entry.get("design_label", "") if energy_entry else "",
            "numeric_mode": energy_entry.get("numeric_mode", "fp32") if energy_entry else "fp32",
        })

    paper_summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "reports_root": str(reports_root),
        "design": energy_entry.get("design_label", "") if energy_entry else "",
        "numeric_mode": energy_entry.get("numeric_mode", "fp32") if energy_entry else "fp32",
        "models": summary_rows,
    }
    json_path = paper_dir / "paper_summary.json"
    with open(json_path, "w") as f:
        json.dump(make_json_safe(paper_summary), f, indent=2)
    print(f"[JSON] Paper summary → {json_path}")

    latex_rows = []
    for row in summary_rows:
        latex_rows.append(
            f"{row['model'].upper()} & {row['accuracy_pct']:.2f} & {row['energy_per_mul_pJ']:.3f} & {row['energy_per_inference_uJ']:.3f} & {row['fmax_ghz']:.3f} \\\n"
        )

    latex_path = paper_dir / "paper_energy_table.tex"
    latex_content = f"""\\begin{{table}}[t]
\\centering
\\caption{{Accuracy, energy-per-multiply, energy-per-inference, and maximum frequency for LeNet-5, BERT, and HuBERT using the {paper_summary['design']} multiplier in {paper_summary['numeric_mode'].upper()}.}}
\\label{{tab:energy-accuracy}}
\\resizebox{{\\columnwidth}}{{!}}{{%
\\begin{{tabular}}{{lcccc}}
\\toprule
Model & Accuracy (\\%) & Energy/Multiply (pJ) & Energy/Inference (\\(\\mu\\)J) & \\(f_{{\\max}}\\) (GHz) \\
\\midrule
{''.join(latex_rows)}\\bottomrule
\\end{{tabular}}%
}}
\\end{{table}}
"""
    with open(latex_path, "w") as f:
        f.write(latex_content)
    print(f"[LATEX] Paper table → {latex_path}")

    explanation_path = paper_dir / "paper_explanation.tex"
    explanation_text = r"""The table reports the accuracy achieved by each full network with the selected multiplier configuration, along with the corresponding energy per multiplication, energy per inference, and maximum operating frequency. The energy-per-inference values are computed as $E_{\text{inf}} = E_{\text{mul}} \times N_{\text{mul}} \times 10^{-6}$, where $N_{\text{mul}}$ is the number of multiply operations in one inference. The reported $f_{\max}$ is derived from the post-synthesis timing report and reflects the achievable operating frequency of the chosen multiplier implementation."""
    with open(explanation_path, "w") as f:
        f.write(explanation_text)
    print(f"[LATEX] Paper explanation → {explanation_path}")

# ---------------------------------------------------------------------------
# Visual style constants
# ---------------------------------------------------------------------------
_DC = {
    Design.RTL:      "#2563eb",
    Design.RTL_PROP: "#16a34a",
    Design.RTL_PROP2:"#dc2626",
    Design.OPACT:    "#8b5cf6",
    Design.SCALETRIM:"#f59e0b",
    Design.ACBAM:    "#06b6d4",
    Design.FPLNS:    "#ec4899",
    "baseline":      "#111111",
}
_NM_MARKER = {
    NumericMode.FP32:   "o",
    NumericMode.FP8:    "P",
    NumericMode.INT8:   "s",
    NumericMode.UINT8:  "^",
    NumericMode.FIXED8: "D",
}
_NM_COLOR = {
    NumericMode.FP32:   "#2563eb",
    NumericMode.FP8:    "#0f766e",
    NumericMode.INT8:   "#16a34a",
    NumericMode.UINT8:  "#d97706",
    NumericMode.FIXED8: "#9333ea",
}

plt.rcParams.update({
    "font.family":       "DejaVu Sans",
    "font.size":         12,
    "axes.titlesize":    14,
    "axes.labelsize":    12,
    "xtick.labelsize":   11,
    "ytick.labelsize":   11,
    "legend.fontsize":   11,
    "axes.spines.top":   False,
    "axes.spines.right": False,
    "axes.grid":         True,
    "grid.alpha":        0.25,
    "grid.linestyle":    "--",
    "figure.facecolor":  "white",
    "axes.facecolor":    "#fcfcfd",
})

PAPER_TITLE_FS = 26
PAPER_LABEL_FS = 22
PAPER_TICK_FS = 18
PAPER_LEGEND_FS = 18
PAPER_NOTE_FS = 16
PAPER_EXPORT_DPI = 600


# ============================================================================
# Math: approximate multiplier kernels
# ============================================================================

def normalize_region_levels(rl) -> Tuple[int, int, int, int]:
    if rl is None:
        return DEFAULT_REGION_LEVELS
    if len(rl) != 4:
        raise ValueError(f"Expected 4 region levels, got {rl}")
    return tuple(int(max(0, min(2, v))) for v in rl)


def ptq_tensor(x: torch.Tensor, mode: str) -> torch.Tensor:
    x = torch.nan_to_num(x.float(), nan=0.0, posinf=0.0, neginf=0.0)
    if mode == NumericMode.FP32:
        return x
    if mode == NumericMode.FP8:
        return fp8_e4m3_quantize(x)
    eps = torch.finfo(torch.float32).eps
    if mode == NumericMode.INT8:
        scale = x.detach().abs().max().clamp_min(eps) / 127.0
        return torch.round(x / scale).clamp(-128, 127) * scale
    if mode == NumericMode.UINT8:
        lo, hi = x.detach().min(), x.detach().max()
        scale  = (hi - lo).clamp_min(eps) / 255.0
        zp     = torch.round(-lo / scale).clamp(0, 255)
        return (torch.round(x / scale + zp).clamp(0, 255) - zp) * scale
    if mode == NumericMode.FIXED8:
        ma = x.detach().abs().max()
        if not torch.isfinite(ma):
            ma = torch.tensor(0.0, device=x.device)
        ma  = ma.clamp_min(eps)
        ib  = max(1, int(torch.ceil(torch.log2(ma)).item()) + 1)
        fb  = max(0, 7 - ib)
        sc  = float(1 << fb)
        return torch.round(x * sc).clamp(-128, 127) / sc
    raise ValueError(f"Unknown numeric mode: {mode}")


def fp8_e4m3_quantize(x: torch.Tensor) -> torch.Tensor:
    x = torch.nan_to_num(x.float(), nan=0.0, posinf=0.0, neginf=0.0)
    abs_x = x.abs()
    sign = torch.sign(x)
    zero_mask = abs_x == 0

    exp = torch.floor(torch.log2(abs_x.clamp_min(torch.finfo(torch.float32).tiny)))
    exp = exp.clamp(-6, 7)
    mant = abs_x / torch.pow(2.0, exp) - 1.0
    mant_q = torch.round(mant * 8.0).clamp(0, 7) / 8.0
    y = sign * (1.0 + mant_q) * torch.pow(2.0, exp)
    y = torch.where(abs_x < 2.0 ** -6, torch.zeros_like(y), y)
    y = torch.where(zero_mask, torch.zeros_like(y), y)
    return y


def _rtl_mantissa(mx: torch.Tensor, my: torch.Tensor, level: int) -> torch.Tensor:
    val = 1.5 * mx + 1.5 * my - 2.25
    if level >= 1:
        term = (mx - 1.5) / 4.0
        val  = val + torch.where(my > 1.5, term, -term)
    if level >= 2:
        xh = mx > 1.5; yh = my > 1.5
        b  = torch.where(yh, mx.new_full((), 1.75), mx.new_full((), 1.25))
        s  = torch.where(xh, mx.new_full((), 1.0),  mx.new_full((), -1.0))
        val = val + s * (my - b) / 8.0
    if level >= 3:
        st = 1.0/8.0; idx = torch.clamp(((mx-1.0)/st).floor(), 0, 7)
        a  = 1.0 + st*(idx+0.5)
        val = val + torch.where(my > 1.5, 1.0, -1.0) * (mx-a) / 16.0
    if level >= 4:
        st = 1.0/16.0; idx = torch.clamp(((my-1.0)/st).floor(), 0, 15)
        b  = 1.0 + st*(idx+0.5)
        val = val + torch.where(mx > 1.5, 1.0, -1.0) * (my-b) / 32.0
    if level >= 5:
        st = 1.0/32.0; idx = torch.clamp(((mx-1.0)/st).floor(), 0, 31)
        a  = 1.0 + st*(idx+0.5)
        val = val + torch.where(my > 1.5, 1.0, -1.0) * (mx-a) / 64.0
    return val


def _prop_mantissa(mx, my, level, rl=None):
    rl   = normalize_region_levels(rl)
    xh   = mx > 1.5; yh = my > 1.5
    q125 = mx.new_full((), 1.25); q175 = mx.new_full((), 1.75)
    ri   = (~xh & yh).to(torch.int64) + 2*(xh & ~yh).to(torch.int64) + 3*(xh & yh).to(torch.int64)
    rlt  = mx.new_tensor(rl, dtype=torch.int64)[ri]
    r00  = 1.25*mx + 1.25*my - 25/16
    r01  = 1.75*mx + 1.25*my - 35/16
    r10  = 1.25*mx + 1.75*my - 35/16
    r11  = 1.75*mx + 1.75*my - 49/16
    val  = torch.where(~xh & ~yh, r00, torch.where(~xh & yh, r01, torch.where(xh & ~yh, r10, r11)))
    if level >= 1:
        bl0 = torch.where(yh, q175, q125)
        xsh = ((mx >= 1.25)&(mx < 1.5))|(mx >= 1.75)
        df1 = torch.where(xsh, (my-bl0)/8.0, -(my-bl0)/8.0)
        val = val + torch.where(rlt >= 1, df1, torch.zeros_like(df1))
    if level >= 2:
        al1 = torch.where(mx<1.25, mx.new_full((),1.125),
              torch.where(mx<1.5,  mx.new_full((),1.375),
              torch.where(mx<1.75, mx.new_full((),1.625), mx.new_full((),1.875))))
        ysh = ((my>=1.25)&(my<1.5))|(my>=1.75)
        df2 = torch.where(ysh, (mx-al1)/8.0, -(mx-al1)/8.0)
        val = val + torch.where(rlt >= 2, df2, torch.zeros_like(df2))
    return val


def design_to_mode(design: str) -> Tuple[str, int]:
    if design == Design.RTL:       return "approx_t",        5
    if design == Design.RTL_PROP:  return "approx_t_hetero", 2
    if design == Design.RTL_PROP2: return "approx_t_hetero", 2
    if design in (Design.OPACT, Design.SCALETRIM, Design.ACBAM, Design.FPLNS): return design, 5
    raise ValueError(f"Unknown design: {design}")

def _opact_mantissa(mx, my, level):
    A = torch.floor(mx * 128).to(torch.int32)
    B = torch.floor(my * 128).to(torch.int32)
    if level <= 1: approx_cols = 2
    elif level == 2: approx_cols = 4
    elif level == 3: approx_cols = 6
    elif level == 4: approx_cols = 8
    elif level == 5: approx_cols = 10
    else: approx_cols = 12
    
    result_approx = torch.zeros_like(A)
    carry = torch.zeros_like(A)
    
    for col in range(approx_cols):
        col_approx = torch.zeros_like(A)
        for row in range(max(0, col - 8 + 1), min(8, col + 1)):
            A_bit = (A >> (col - row)) & 1
            B_bit = (B >> row) & 1
            col_approx = col_approx | (A_bit & B_bit)
            
        result_approx = result_approx | (col_approx ^ carry) << col
        carry = col_approx & carry
        
    exact_top = (A * B) >> approx_cols
    exact_top = exact_top + carry
    result = result_approx | (exact_top << approx_cols)
    return result.to(torch.float32) / 16384.0

def _acbam_mantissa(mx, my, level):
    A = torch.floor(mx * 128).to(torch.int32)
    B = torch.floor(my * 128).to(torch.int32)
    if level <= 1: k, m = 0, 0
    elif level == 2: k, m = 0, 2
    elif level == 3: k, m = 1, 2
    elif level == 4: k, m = 1, 4
    elif level == 5: k, m = 2, 4
    else: k, m = 2, 6
    
    B_ext = B << 1
    def booth_pp(bits, shift):
        mag = torch.zeros_like(A)
        neg = torch.zeros_like(A, dtype=torch.bool)
        mag = torch.where((bits == 1) | (bits == 2), A, mag)
        mag = torch.where((bits == 3), A << 1, mag)
        neg = torch.where((bits == 4) | (bits == 5) | (bits == 6), torch.ones_like(neg), neg)
        mag = torch.where((bits == 4), A << 1, mag)
        mag = torch.where((bits == 5) | (bits == 6), A, mag)
        shifted = mag << shift
        return torch.where(neg, (~shifted) + 1, shifted)
        
    pp0 = booth_pp(B_ext & 7, 0)
    pp1 = booth_pp((B_ext >> 2) & 7, 2)
    pp2 = booth_pp((B_ext >> 4) & 7, 4)
    pp3 = booth_pp((B_ext >> 6) & 7, 6)
    
    if k >= 1: pp0 = torch.zeros_like(pp0)
    if k >= 2: pp1 = torch.zeros_like(pp1)
    if k >= 3: pp2 = torch.zeros_like(pp2)
    
    mask = ~((1 << m) - 1)
    pp0 = pp0 & mask
    pp1 = pp1 & mask
    pp2 = pp2 & mask
    pp3 = pp3 & mask
    
    sign_corr = torch.zeros_like(A)
    if k >= 1: sign_corr = sign_corr | ((B_ext & 4) >> 2) << m
    if k >= 2: sign_corr = sign_corr | (((B_ext >> 2) & 4) >> 2) << (m + 2)
        
    unsigned_corr = A << 8
    result = pp0 + pp1 + pp2 + pp3 + sign_corr + unsigned_corr
    return result.to(torch.float32) / 16384.0

def _scaletrim_mantissa(mx, my, level):
    if level <= 1: h, ee = 7, 1
    elif level == 2: h, ee = 6, 1
    elif level == 3: h, ee = 5, 2
    elif level == 4: h, ee = 4, 2
    else: h, ee = 2, 3

    Xh = torch.floor((mx - 1.0) * (1 << h))
    Yh = torch.floor((my - 1.0) * (1 << h))
    sum_xy = Xh + Yh
    shifted = torch.floor(sum_xy / (1 << ee))
    p_lin = sum_xy + shifted

    if level <= 1:
        idx = torch.floor(sum_xy / 64)
        comp = torch.where(idx==0, 1.0, torch.where(idx==1, 2.0, torch.where(idx==2, 3.0, torch.where(idx==3, 4.0, torch.where(idx==4, 5.0, torch.where(idx==5, 4.0, torch.where(idx==6, 3.0, 2.0)))))))
    elif level == 2:
        idx = torch.floor(sum_xy / 32)
        comp = torch.where(idx==0, 2.0, torch.where(idx==1, 3.0, torch.where(idx==2, 5.0, torch.where(idx==3, 6.0, torch.where(idx==4, 7.0, torch.where(idx==5, 6.0, torch.where(idx==6, 4.0, 3.0)))))))
    elif level == 3:
        idx = torch.floor(sum_xy / 32)
        comp = torch.where(idx==0, 3.0, torch.where(idx==1, 6.0, torch.where(idx==2, 8.0, 5.0)))
    elif level == 4:
        idx = torch.floor(sum_xy / 16)
        comp = torch.where(idx==0, 5.0, torch.where(idx==1, 10.0, torch.where(idx==2, 12.0, 8.0)))
    elif level == 5:
        comp = torch.where(sum_xy >= 8, 15.0, 8.0)
    else:
        comp = torch.where(sum_xy >= 4, 20.0, 12.0)
        
    p_comp = p_lin + comp
    return 1.0 + p_comp / (1 << h)

def _fplns_mantissa(mx, my, level):
    if level <= 1: bias = 0.0; tr = 7
    elif level == 2: bias = 5.0 / 128.0; tr = 7
    elif level == 3: bias = 10.0 / 128.0; tr = 7
    elif level == 4: bias = 0.0; tr = 6
    elif level == 5: bias = 0.0; tr = 4
    else: bias = 0.0; tr = 2
    
    xA = mx - 1.0
    xB = my - 1.0
    xA_tr = torch.floor(xA * (1 << tr)) / (1 << tr)
    xB_tr = torch.floor(xB * (1 << tr)) / (1 << tr)
    frac_sum = xA_tr + xB_tr + 2.0 * bias
    carry = frac_sum >= 1.0
    mp = torch.where(carry, 2.0 * frac_sum, 1.0 + frac_sum)
    return mp

def approx_product_tensor(a, b, design, level, rl=None):
    a  = torch.nan_to_num(a.float(), nan=0., posinf=0., neginf=0.)
    b  = torch.nan_to_num(b.float(), nan=0., posinf=0., neginf=0.)
    zm = (a == 0)|(b == 0)
    sg = torch.sign(a) * torch.sign(b)
    mx, ex = torch.frexp(a.abs()); mx = mx * 2.0
    my, ey = torch.frexp(b.abs()); my = my * 2.0
    if design == Design.RTL:
        mp = _rtl_mantissa(mx, my, level)
    elif design in (Design.RTL_PROP, Design.RTL_PROP2):
        mp = _prop_mantissa(mx, my, min(level, 2), rl=rl)
    elif design == Design.OPACT:
        mp = _opact_mantissa(mx, my, level)
    elif design == Design.ACBAM:
        mp = _acbam_mantissa(mx, my, level)
    elif design == Design.SCALETRIM:
        mp = _scaletrim_mantissa(mx, my, level)
    elif design == Design.FPLNS:
        mp = _fplns_mantissa(mx, my, level)
    else:
        raise ValueError(design)
    prod = torch.ldexp(mp, ex + ey - 2) * sg
    prod = torch.where(zm, torch.zeros_like(prod), prod)
    return torch.nan_to_num(prod, nan=0., posinf=0., neginf=0.)


def approx_matmul_benchmark(a, w, design, level, out_chunk=DEFAULT_OUT_CHUNK, rl=None):
    B, I = a.shape; O = w.shape[0]
    
    # SOTA architectures with deep bitwise loops require a smaller chunk size to prevent OOM
    if design in (Design.OPACT, Design.ACBAM):
        out_chunk = min(out_chunk, 16)
        
    out  = torch.zeros(B, O, device=a.device, dtype=torch.float32)
    for s in range(0, O, out_chunk):
        e = min(s + out_chunk, O)
        out[:, s:e] = approx_product_tensor(
            a.unsqueeze(1), w[s:e].unsqueeze(0), design, level, rl).sum(dim=2)
    return out


# ============================================================================
# NSGA-II
# ============================================================================

@dataclass
class Individual:
    genes: torch.Tensor
    acc: float
    latency: float
    domination_count: int = 0
    dominates: List[int] = None
    rank: int = 0
    crowd: float = 0.0


def _dom(a: Individual, b: Individual) -> bool:
    return (a.acc >= b.acc and a.latency <= b.latency) and (a.acc > b.acc or a.latency < b.latency)


def non_dominated_sort(pop: List[Individual]) -> List[List[int]]:
    fronts: List[List[int]] = []
    for i, p in enumerate(pop):
        p.dominates = []; p.domination_count = 0
        for j, q in enumerate(pop):
            if i == j: continue
            if _dom(p, q):   p.dominates.append(j)
            elif _dom(q, p): p.domination_count += 1
        if p.domination_count == 0:
            p.rank = 0
            if not fronts: fronts.append([])
            fronts[0].append(i)
    k = 0
    while k < len(fronts):
        nf = []
        for i in fronts[k]:
            for j in pop[i].dominates:
                pop[j].domination_count -= 1
                if pop[j].domination_count == 0:
                    pop[j].rank = k + 1; nf.append(j)
        if nf: fronts.append(nf)
        k += 1
    return fronts


def crowding_distance(pop: List[Individual], front: List[int]):
    if not front: return
    accs = np.array([pop[i].acc     for i in front])
    lats = np.array([pop[i].latency for i in front])
    oa = np.argsort(accs); ol = np.argsort(lats)
    for idx in front: pop[idx].crowd = 0.0
    if len(front) < 3:
        for idx in front: pop[idx].crowd = float("inf")
        return
    for ep in [front[oa[0]], front[oa[-1]], front[ol[0]], front[ol[-1]]]:
        pop[ep].crowd = float("inf")
    ar = accs.max()-accs.min()+1e-9; lr = lats.max()-lats.min()+1e-9
    for i in range(1, len(front)-1):
        pop[front[oa[i]]].crowd += (accs[oa[i+1]]-accs[oa[i-1]])/ar
        pop[front[ol[i]]].crowd += (lats[ol[i+1]]-lats[ol[i-1]])/lr


def tournament(pop):
    if len(pop) == 1:
        return pop[0]
    a, b = random.sample(pop, 2)
    if a.rank < b.rank: return a
    if b.rank < a.rank: return b
    return a if a.crowd > b.crowd else b


def crossover(p1, p2, prob):
    if random.random() > prob or p1.numel() == 1:
        return p1.clone(), p2.clone()
    pt = random.randint(1, p1.numel()-1)
    return torch.cat([p1[:pt], p2[pt:]]), torch.cat([p2[:pt], p1[pt:]])


def mutate(g, prob, gene_bounds):
    for idx, bound in enumerate(gene_bounds):
        if random.random() >= prob or bound <= 0: continue
        cur = int(g[idx].item()); cnd = random.randint(0, bound)
        if cnd == cur: cnd = (cnd+1)%(bound+1)
        g[idx] = cnd


def random_gene_vector(gene_bounds):
    return torch.tensor([random.randint(0, b) for b in gene_bounds], dtype=torch.int16)


def unique_gene_population(candidates):
    seen = set(); out = []
    for c in candidates:
        k = tuple(int(v) for v in c.tolist())
        if k in seen: continue
        seen.add(k); out.append(c.clone().to(torch.int16))
    return out


def search_space_size(gene_bounds):
    sz = 1
    for b in gene_bounds: sz *= max(1, int(b)+1)
    return sz


def evaluate_gene_pool(genes_list, eval_fn, workers):
    if workers <= 1 or len(genes_list) <= 1:
        return [eval_fn(g) for g in genes_list]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(eval_fn, genes_list))


def run_nsga(gene_bounds, eval_fn, pop_size, generations,
             cx_prob=0.9, mut_prob=0.05, initial_population=None, workers=1,
             patience=5, accuracy_tol=1e-4, latency_rtol=0.01, status=None):
    max_uniq    = search_space_size(gene_bounds)
    pop_size    = max(1, min(int(pop_size), max_uniq))
    generations = max(0, int(generations))
    n_genes     = len(gene_bounds)
    pop: List[Individual] = []
    seeds = unique_gene_population(initial_population or [])
    att = 0; ma = max(16, pop_size*8)
    while len(seeds) < pop_size and len(seeds) < max_uniq and att < ma:
        seeds.append(random_gene_vector(gene_bounds))
        seeds = unique_gene_population(seeds); att += 1
    history: Dict[Tuple[int, ...], Individual] = {}
    for g, (a, l) in zip(seeds[:pop_size], evaluate_gene_pool(seeds[:pop_size], eval_fn, workers)):
        ind = Individual(genes=g.clone().to(torch.int16), acc=a, latency=l)
        pop.append(ind)
        history[tuple(int(v) for v in g.tolist())] = ind
    fronts = non_dominated_sort(pop)
    archive = [(pop[i].acc, pop[i].latency) for i in fronts[0]]

    def _best_state():
        best_tier, best_layers, best_acc = 0, 0, -1e9
        best_infeas = -1e9
        for ind in history.values():
            layers = int(ind.genes.sum().item())
            if ind.acc >= 0:
                tier = 2 if (ind.acc >= 1.0 and layers > 0) else (1 if layers > 0 else 0)
                if (tier, layers, ind.acc) > (best_tier, best_layers, best_acc):
                    best_tier, best_layers, best_acc = tier, layers, ind.acc
            elif layers > 0 and ind.acc > best_infeas:
                best_infeas = ind.acc
        return best_tier, best_layers, best_acc, best_infeas

    best_tier, best_layers, best_acc, best_infeas = _best_state()
    stale = 0
    completed = 0
    stop_reason = "generation_limit"
    step_size = min(pop_size, 6) if pop_size >= 6 else pop_size

    for generation in range(generations):
        if len(history) >= max_uniq:
            stop_reason = "pareto_saturation"
            break
        if best_layers == n_genes and best_tier >= 2:
            completed = generation + 1
            stop_reason = "pareto_saturation"
            break
        fronts = non_dominated_sort(pop)
        for f in fronts: crowding_distance(pop, f)
        off_g: List[torch.Tensor] = []
        seen_batch = set(history.keys())

        def _add_candidate(vec):
            t = tuple(int(v) for v in vec.tolist())
            if t not in seen_batch and len(off_g) < step_size:
                seen_batch.add(t)
                off_g.append(vec.clone().to(torch.int16))

        # Guided fast-convergence candidates (union, bisection, span expansion, halving)
        feas_inds = sorted(
            [ind for ind in history.values() if ind.acc >= 0],
            key=lambda ind: (1 if ind.acc >= 1.0 else 0, int(ind.genes.sum().item()), ind.acc),
            reverse=True,
        )
        if feas_inds:
            best_f = feas_inds[0]
            bf_list = [int(v) for v in best_f.genes.tolist()]
            bf_layers = sum(bf_list)
            # 1. Union of top complementary feasible masks
            for other in feas_inds[1:8]:
                ot_list = [int(v) for v in other.genes.tolist()]
                union_list = [a | b for a, b in zip(bf_list, ot_list)]
                if sum(union_list) > bf_layers:
                    _add_candidate(torch.tensor(union_list, dtype=torch.int16))
                    break
            # 2. Binary-search bisection between best_f and closest infeasible supersets
            infeas_supers = [
                ind for ind in history.values()
                if ind.acc < 0 and int(ind.genes.sum().item()) > bf_layers
                and all(int(b) >= a for a, b in zip(bf_list, ind.genes.tolist()))
            ]
            if not infeas_supers:
                infeas_supers = [
                    ind for ind in history.values()
                    if ind.acc < 0 and int(ind.genes.sum().item()) > bf_layers
                ]
            for near_inf in sorted(infeas_supers, key=lambda ind: (int(ind.genes.sum().item()) - bf_layers, -ind.acc))[:2]:
                inf_list = [int(v) for v in near_inf.genes.tolist()]
                diff = [idx for idx, (a, b) in enumerate(zip(bf_list, inf_list)) if a == 0 and b == 1]
                if len(diff) >= 2:
                    mid = len(diff) // 2
                    c1 = list(bf_list); c2 = list(bf_list)
                    for idx in diff[:mid]: c1[idx] = 1
                    for idx in diff[mid:]: c2[idx] = 1
                    _add_candidate(torch.tensor(c1, dtype=torch.int16))
                    _add_candidate(torch.tensor(c2, dtype=torch.int16))
            # 3. Directional left/right span boundary expansion from best_f
            if 0 < bf_layers < n_genes:
                ones = [idx for idx, b in enumerate(bf_list) if b == 1]
                a_idx, b_idx = ones[0], ones[-1]
                if a_idx > 0:
                    cl = list(bf_list)
                    step_l = max(1, (a_idx + 1) // 2)
                    for idx in range(max(0, a_idx - step_l), a_idx): cl[idx] = 1
                    _add_candidate(torch.tensor(cl, dtype=torch.int16))
                if b_idx < n_genes - 1:
                    cr = list(bf_list)
                    step_r = max(1, (n_genes - b_idx) // 2)
                    for idx in range(b_idx + 1, min(n_genes, b_idx + 1 + step_r)): cr[idx] = 1
                    _add_candidate(torch.tensor(cr, dtype=torch.int16))
            # 4. If no non-zero feasible mask exists yet, bisect the least-violating infeasible mask
            if bf_layers == 0:
                nonz_inf = [ind for ind in history.values() if ind.acc < 0 and int(ind.genes.sum().item()) > 1]
                if nonz_inf:
                    best_inf = max(nonz_inf, key=lambda ind: ind.acc)
                    ones = [idx for idx, b in enumerate(best_inf.genes.tolist()) if int(b) == 1]
                    mid = len(ones) // 2
                    c1 = [0] * n_genes; c2 = [0] * n_genes
                    for idx in ones[:mid]: c1[idx] = 1
                    for idx in ones[mid:]: c2[idx] = 1
                    _add_candidate(torch.tensor(c1, dtype=torch.int16))
                    _add_candidate(torch.tensor(c2, dtype=torch.int16))
                    if len(ones) >= 4:
                        q1, q3 = len(ones) // 4, (3 * len(ones)) // 4
                        c3 = [0] * n_genes
                        for idx in ones[q1:q3]: c3[idx] = 1
                        _add_candidate(torch.tensor(c3, dtype=torch.int16))

        att = 0
        while len(off_g) < step_size and len(seen_batch) < max_uniq and att < ma:
            c1, c2 = crossover(tournament(pop).genes, tournament(pop).genes, cx_prob)
            mutate(c1, mut_prob, gene_bounds); mutate(c2, mut_prob, gene_bounds)
            for c in (c1, c2):
                if tuple(int(v) for v in c.tolist()) in seen_batch and n_genes > 0:
                    idx = random.randint(0, n_genes - 1)
                    if gene_bounds[idx] > 0:
                        c[idx] = (int(c[idx].item()) + 1) % (gene_bounds[idx] + 1)
                _add_candidate(c)
            att += 1
        if not off_g:
            stop_reason = "pareto_saturation"
            break
        offspring = []
        for g, (a, l) in zip(off_g, evaluate_gene_pool(off_g, eval_fn, workers)):
            ind = Individual(g.clone().to(torch.int16), a, l)
            offspring.append(ind)
            history[tuple(int(v) for v in g.tolist())] = ind
        # Deduplicate combined population by gene vector before non-dominated sorting
        combined_map: Dict[Tuple[int, ...], Individual] = {}
        for ind in pop + offspring:
            combined_map[tuple(int(v) for v in ind.genes.tolist())] = ind
        pop = list(combined_map.values())
        fronts = non_dominated_sort(pop); new = []
        for f in fronts:
            crowding_distance(pop, f)
            if len(new)+len(f) <= pop_size:
                new.extend(pop[i] for i in f); continue
            fs = sorted(f, key=lambda i: pop[i].crowd, reverse=True)
            new.extend(pop[i] for i in fs[:pop_size-len(new)]); break
        pop = new
        completed = generation + 1
        fronts = non_dominated_sort(pop)
        current = [(pop[i].acc, pop[i].latency) for i in fronts[0]]
        cur_tier, cur_layers, cur_acc, cur_infeas = _best_state()
        if (cur_tier, cur_layers) > (best_tier, best_layers):
            improved = True
        elif (cur_tier, cur_layers) == (best_tier, best_layers) and cur_layers > 0 and cur_acc > best_acc + max(accuracy_tol, 2e-3):
            improved = True
        elif cur_layers == 0 and cur_infeas > best_infeas + max(accuracy_tol, 1e-2):
            improved = True
        else:
            improved = False
        if improved:
            best_tier, best_layers, best_acc, best_infeas = cur_tier, cur_layers, cur_acc, cur_infeas
            archive.extend(current)
            stale = 0
        else:
            stale += 1
        if patience > 0 and stale >= patience:
            stop_reason = "pareto_saturation"
            print(f"[NSGA-II] Saturated after {completed} generations "
                  f"({stale} without material Pareto improvement); moving on.")
            break
    non_dominated_sort(pop)
    if status is not None:
        status.update(stop_reason=stop_reason, generations_completed=completed,
                      stagnant_generations=stale, patience=patience,
                      accuracy_tolerance=accuracy_tol,
                      latency_relative_tolerance=latency_rtol)
    return pop


# ============================================================================
# Approximate layer wrappers
# ============================================================================

class BenchmarkApproxLinear(nn.Module):
    def __init__(self, linear, design, level, nm, rl=None):
        super().__init__()
        _, ml = design_to_mode(design)
        if level > ml: raise ValueError(f"Level {level} > max {ml}")
        self.design = design; self.level = level; self.nm = nm
        self.rl = normalize_region_levels(rl) if design in (Design.RTL_PROP, Design.RTL_PROP2) else None
        
        self.is_conv1d = linear.__class__.__name__ == "Conv1D"
        if self.is_conv1d:
            self.in_features = linear.nx
            self.out_features = linear.nf
            self.register_buffer("weight", linear.weight.detach().t().float())
        else:
            self.in_features = linear.in_features
            self.out_features = linear.out_features
            self.register_buffer("weight", linear.weight.detach().float())
            
        if getattr(linear, "bias", None) is not None:
            self.register_buffer("bias", linear.bias.detach().float())
        else:
            self.bias = None

    def forward(self, x):
        orig = x.shape; x2 = x.reshape(-1, self.in_features).float()
        xq = ptq_tensor(x2, self.nm); wq = ptq_tensor(self.weight, self.nm)
        bq = ptq_tensor(self.bias, self.nm) if self.bias is not None else None
        out = approx_matmul_benchmark(xq, wq, self.design, self.level, rl=self.rl)
        if bq is not None: out = out + bq.unsqueeze(0)
        return torch.nan_to_num(out, nan=0., posinf=0., neginf=0.).reshape(*orig[:-1], self.out_features)


def make_approx_linear(linear, design, level, nm, rl=None):
    return BenchmarkApproxLinear(linear, design, level, nm, rl=rl)


class ApproxConv2d(nn.Module):
    def __init__(self, conv, design, level, nm):
        super().__init__()
        _, ml = design_to_mode(design)
        if level > ml: raise ValueError(f"Level {level} > max {ml}")
        self.register_buffer("weight", conv.weight.detach().float())
        if conv.bias is not None:
            self.register_buffer("bias", conv.bias.detach().float())
        else:
            self.bias = None
        self.stride = conv.stride; self.padding = conv.padding
        self.dilation = conv.dilation; self.groups = conv.groups
        self.out_channels = conv.out_channels; self.kernel_size = conv.kernel_size
        self.design = design; self.level = level; self.nm = nm

    def forward(self, x):
        B, C, H, W = x.shape; kH, kW = self.kernel_size
        uf = F.unfold(x, kernel_size=self.kernel_size, stride=self.stride,
                      padding=self.padding, dilation=self.dilation)
        L  = uf.shape[-1]
        A  = uf.transpose(1,2).reshape(-1, C*kH*kW)
        A  = ptq_tensor(A,  self.nm)
        Wm = ptq_tensor(self.weight.view(self.out_channels,-1), self.nm)
        bias = ptq_tensor(self.bias, self.nm) if self.bias is not None else None
        of  = approx_matmul_benchmark(A, Wm, self.design, self.level)
        out = of.view(B, L, self.out_channels).transpose(1,2)
        Ho = int((H+2*self.padding[0]-self.dilation[0]*(kH-1)-1)/self.stride[0]+1)
        Wo = int((W+2*self.padding[1]-self.dilation[1]*(kW-1)-1)/self.stride[1]+1)
        out = out.view(B, self.out_channels, Ho, Wo)
        if bias is not None: out = out + bias.view(1,-1,1,1)
        return torch.nan_to_num(out, nan=0., posinf=0., neginf=0.)


# ============================================================================
# Model definitions
# ============================================================================

class LeNet5(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv1 = nn.Conv2d(1,  6,  kernel_size=5)
        self.conv2 = nn.Conv2d(6,  16, kernel_size=5)
        self.conv3 = nn.Conv2d(16, 32, kernel_size=3)
        self.fc1   = nn.Linear(32,  120)
        self.fc2   = nn.Linear(120,  84)
        self.fc3   = nn.Linear( 84,  10)

    def forward(self, x):
        x = F.relu(self.conv1(x)); x = F.max_pool2d(x, 2)
        x = F.relu(self.conv2(x)); x = F.max_pool2d(x, 2)
        x = F.relu(self.conv3(x)); x = F.max_pool2d(x, 2)
        x = x.view(x.size(0), -1)
        x = F.relu(self.fc1(x)); x = F.relu(self.fc2(x))
        return self.fc3(x)


def load_lenet_weights(model, path):
    model.load_state_dict(torch.load(path, map_location="cpu"))


def build_local_bert_model(num_labels=2):
    cfg = BertConfig(vocab_size=30522, hidden_size=128, num_hidden_layers=6,
                     num_attention_heads=2, intermediate_size=512, hidden_act="gelu",
                     hidden_dropout_prob=0.1, attention_probs_dropout_prob=0.1,
                     max_position_embeddings=512, type_vocab_size=2,
                     classifier_dropout=None, num_labels=num_labels)
    cfg._attn_implementation = "eager"
    return BertForSequenceClassification(cfg)


def build_local_hubert_backbone():
    cfg = HubertConfig(hidden_size=768, num_hidden_layers=12, num_attention_heads=12,
                       intermediate_size=3072, hidden_act="gelu", hidden_dropout=0.1,
                       activation_dropout=0.1, attention_dropout=0.1,
                       feat_proj_layer_norm=True, feat_proj_dropout=0.0, final_dropout=0.1,
                       layerdrop=0.1, feat_extract_norm="group", feat_extract_activation="gelu",
                       conv_dim=(512,512,512,512,512), conv_stride=(5,2,2,2,2),
                       conv_kernel=(10,3,3,2,2), conv_bias=False,
                       num_conv_pos_embeddings=128, num_conv_pos_embedding_groups=16,
                       do_stable_layer_norm=False, apply_spec_augment=True)
    cfg._attn_implementation = "eager"
    return HubertModel(cfg)


def build_local_hubert_classifier(num_classes=5, dropout=0.0):
    class _M(nn.Module):
        def __init__(self):
            super().__init__()
            self.backbone = build_local_hubert_backbone()
            h = self.backbone.config.hidden_size
            self.head = nn.Sequential(nn.LayerNorm(h), nn.Dropout(dropout),
                                      nn.Linear(h, h//2), nn.GELU(),
                                      nn.Dropout(dropout), nn.Linear(h//2, num_classes))
        def forward(self, x):
            return self.head(self.backbone(input_values=x).last_hidden_state.mean(1))
    return _M()


def load_hubert_flexible(model: nn.Module, state: dict) -> None:
    """Load checkpoint tolerating unexpected / shape-mismatched keys."""
    ms = model.state_dict()
    ok: dict = {}; unk: List[str] = []; shp: List[str] = []
    for k, v in state.items():
        if k not in ms:
            unk.append(k)
        elif v.shape != ms[k].shape:
            shp.append(f"{k}: ckpt={tuple(v.shape)} vs model={tuple(ms[k].shape)}")
        else:
            ok[k] = v
    missing = [k for k in ms if k not in ok]
    if unk:
        print(f"[WARN] HuBERT: dropping {len(unk)} unexpected key(s): "
              + ", ".join(unk[:6]) + (" ..." if len(unk)>6 else ""))
    if shp:
        print(f"[WARN] HuBERT: shape mismatch {len(shp)} key(s): " + "; ".join(shp[:4]))
    if missing:
        print(f"[WARN] HuBERT: {len(missing)} key(s) not in checkpoint (random init): "
              + ", ".join(missing[:6]) + (" ..." if len(missing)>6 else ""))
    model.load_state_dict(ok, strict=False)


def patch_lenet(model, design, level, nm):
    model.conv1 = ApproxConv2d(model.conv1, design, level, nm)
    model.conv2 = ApproxConv2d(model.conv2, design, level, nm)
    model.conv3 = ApproxConv2d(model.conv3, design, level, nm)
    model.fc1   = make_approx_linear(model.fc1, design, level, nm)
    model.fc2   = make_approx_linear(model.fc2, design, level, nm)
    model.fc3   = make_approx_linear(model.fc3, design, level, nm)
    return model


def build_model_clone(m, device):
    return copy.deepcopy(m).to(device)


def collect_linear_targets(model, prefix=""):
    targets = []
    for name, mod in model.named_children():
        fn = f"{prefix}.{name}" if prefix else name
        if isinstance(mod, nn.Linear) or mod.__class__.__name__ == "Conv1D":
            targets.append((model, name, mod, fn))
        else:
            targets.extend(collect_linear_targets(mod, fn))
    return targets


def apply_config(targets, genes, design, level, nm, rl=None):
    for bit, (par, name, base, _) in zip(genes.tolist(), targets):
        par._modules[name] = make_approx_linear(base, design, level, nm, rl=rl) if bit else base


def decode_candidate(genes, num_layers, design):
    lb = genes[:num_layers].to(torch.int8)
    if design == Design.RTL_PROP2 and genes.numel() >= num_layers+4:
        return lb, normalize_region_levels(genes[num_layers:num_layers+4].tolist())
    if design in (Design.RTL_PROP, Design.RTL_PROP2):
        return lb, DEFAULT_REGION_LEVELS
    return lb, None


# ============================================================================
# Seed-population helpers
# ============================================================================

def build_seed_population(num_layers, design, level, layer_indices=None, max_candidates=None):
    tail  = list(DEFAULT_REGION_LEVELS if design == Design.RTL_PROP2 else [])
    zeros = torch.tensor([0]*num_layers + tail, dtype=torch.int16)
    ones  = torch.tensor([1]*num_layers + tail, dtype=torch.int16)
    seeds = [zeros, ones]
    sel   = list(range(num_layers)) if layer_indices is None else sorted(set(int(i) for i in layer_indices))
    for idx in sel:
        c = zeros.clone(); c[idx] = 1; seeds.append(c)
    if design == Design.RTL_PROP2:
        for rl in ((0,0,0,0),(1,1,1,1),(2,2,2,2),(0,2,2,0),(2,0,0,2),(0,1,1,0),(1,2,2,1)):
            c = ones.clone()
            c[num_layers:num_layers+4] = torch.tensor(rl, dtype=torch.int16)
            seeds.append(c)
    if max_candidates is not None:
        seeds.extend(_warm_start(num_layers, design, max_candidates, random.Random(7)))
    return unique_gene_population(seeds[:max_candidates] if max_candidates else seeds)


def _warm_start(num_layers, design, mc, rng):
    mc   = max(4, mc)
    tail = list(DEFAULT_REGION_LEVELS if design == Design.RTL_PROP2 else [])
    z    = torch.tensor([0]*num_layers + tail, dtype=torch.int16)
    cands = [z, torch.tensor([1]*num_layers + tail, dtype=torch.int16)]
    for d in (0.1, 0.2, 0.35, 0.5):
        c = z.clone(); n = max(1, min(num_layers, int(round(num_layers*d))))
        c[rng.sample(range(num_layers), n)] = 1
        if design == Design.RTL_PROP2:
            c[num_layers:num_layers+4] = torch.tensor(
                [rng.randint(0,2) for _ in range(4)], dtype=torch.int16)
        cands.append(c)
    while len(cands) < mc:
        c = z.clone()
        n = rng.randint(0, max(1, min(num_layers, int(math.sqrt(max(1,num_layers))*2))))
        if n: c[rng.sample(range(num_layers), n)] = 1
        if design == Design.RTL_PROP2:
            c[num_layers:num_layers+4] = torch.tensor(
                [rng.randint(0,2) for _ in range(4)], dtype=torch.int16)
        cands.append(c)
    return unique_gene_population(cands[:mc])


def sample_layer_indices(num_layers, budget):
    if num_layers <= 0 or budget <= 0: return []
    if budget >= num_layers: return list(range(num_layers))
    anchors = {0, num_layers-1, num_layers//2}
    if num_layers > 3: anchors |= {num_layers//4, (3*num_layers)//4}
    ordered = sorted(i for i in anchors if 0 <= i < num_layers)
    if len(ordered) >= budget: return ordered[:budget]
    grid   = np.linspace(0, num_layers-1, num=budget+len(ordered), dtype=int).tolist()
    merged = []
    for i in ordered + grid:
        if i not in merged: merged.append(i)
        if len(merged) >= budget: break
    return sorted(merged[:budget])


# ============================================================================
# Data loaders
# ============================================================================

def get_sst2(tokenizer=None, batch_size=8, max_samples=None, max_length=64):
    if max_length == 64:
        for arrow in sorted(PATH_SST2_CACHE_ROOT.glob("*/*/*.arrow")):
            try:
                ds = Dataset.from_file(str(arrow))
                if {"input_ids","attention_mask","label"}.issubset(ds.column_names):
                    if max_samples: ds = ds.select(range(min(max_samples, len(ds))))
                    ds.set_format(type="torch", columns=["input_ids","attention_mask","label"])
                    return DataLoader(ds, batch_size=batch_size, shuffle=False)
            except Exception:
                continue
    try:
        ds = load_dataset("glue","sst2", download_mode="reuse_dataset_if_exists")
    except Exception:
        raise RuntimeError("SST-2 not cached; set HF_HUB_OFFLINE=0 or pre-download.")
    val = ds["validation"]
    if max_samples: val = val.select(range(min(max_samples, len(val))))
    if tokenizer is None:
        raise RuntimeError("tokenizer needed for raw SST-2")
    val = val.map(
        lambda b: tokenizer(b["sentence"], padding="max_length", truncation=True, max_length=max_length),
        batched=True)
    val.set_format(type="torch", columns=["input_ids","attention_mask","label"])
    return DataLoader(val, batch_size=batch_size, shuffle=False)


# ============================================================================
# Evaluation  — progress bars always ON (unless --hide_progress)
# ============================================================================

@torch.no_grad()
def eval_bert(model, loader, device, desc="BERT", show_progress=True):
    model.eval(); total = correct = 0; t0 = time.perf_counter()
    bar = tqdm(loader, total=len(loader), desc=desc,
               leave=True, disable=not show_progress,
               unit="batch", dynamic_ncols=True, colour="blue")
    with torch.no_grad():
        for batch in bar:
            ids   = batch["input_ids"].to(device)
            attn  = batch["attention_mask"].to(device)
            lbl   = batch["label"].to(device)
            preds = model(input_ids=ids, attention_mask=attn).logits.argmax(-1)
            correct += (preds == lbl).sum().item(); total += lbl.numel()
        if show_progress:
            bar.set_postfix(acc=f"{correct/max(1,total)*100:.2f}%")
    return correct / max(1, total), (time.perf_counter()-t0) / max(1, total)


@torch.no_grad()
def eval_hubert_safe(model, loader, device, desc="HuBERT", show_progress=True):
    model.eval(); all_lbl = []; all_prb = []; t0 = time.perf_counter()
    bar = tqdm(loader, total=len(loader), desc=desc,
               leave=True, disable=not show_progress,
               unit="batch", dynamic_ncols=True, colour="green")
    with torch.no_grad():
        for x, y in bar:
            x   = x.to(device); y = y.to(device)
            out = model(x)
            logits = out.logits if hasattr(out, "logits") else out
            all_lbl.append(y.cpu().numpy())
            all_prb.append(torch.sigmoid(logits).cpu().numpy())
        if show_progress and all_lbl:
            done = sum(arr.shape[0] for arr in all_lbl)
            bar.set_postfix(samples=done)
    lat = (time.perf_counter()-t0) / max(1, len(loader.dataset))
    lbl = np.concatenate(all_lbl); prb = np.concatenate(all_prb)
    metrics = hubert_metrics(lbl, prb)
    acc = metrics.get("acc", metrics.get("macro_acc", 0.0))
    if acc > 1.0:
        acc = acc / 100.0
    return acc, lat


@torch.no_grad()
def eval_lenet(model, loader, device, desc="LeNet", show_progress=True):
    model.eval(); correct = total = 0; t0 = time.perf_counter()
    bar = tqdm(loader, total=len(loader), desc=desc,
               leave=True, disable=not show_progress,
               unit="batch", dynamic_ncols=True, colour="yellow")
    with torch.no_grad():
        for x, y in bar:
            x = x.to(device); y = y.to(device)
            preds = model(x).argmax(-1)
            correct += (preds == y).sum().item(); total += y.numel()
            if show_progress:
                bar.set_postfix(acc=f"{correct/max(1,total)*100:.2f}%")
    return correct / max(1, total), (time.perf_counter()-t0) / max(1, total)


# ============================================================================
# Utility
# ============================================================================

def genes_to_layers(genes, targets):
    return [fn for bit, (*_, fn) in zip(genes, targets) if bit]

def latency_to_throughput(v):  return 1.0/v if v > 0 else 0.0
def fmt_pct(v):   return f"{v*100:.2f}%"
def fmt_lat(v):   return f"{v*1000:.3f} ms/sample"
def fmt_tp(v):    return f"{v:.2f} samples/s"
def sanitize(s):  return s.replace("/","_").replace(" ","_")

def hw_nums(design):    return _HW_TABLE.get(design, (0.0, 0.0))
def hw_display(design):
    ns, t = hw_nums(design)
    return ("-","-") if (ns == 0 and t == 0) else (f"{ns:.0f} ns", f"{t:.2f} op/cyc")

def layer_count(entry):
    g = entry.get("genes")
    return sum(int(v) for v in g) if isinstance(g, list) else 0

def search_workers_for_args(args):
    if getattr(args, "search_workers", None): return max(1, args.search_workers)
    if str(args.device).startswith("cuda"):   return 1
    return max(1, min(4, os.cpu_count() or 1))


# ============================================================================
# Printing
# ============================================================================

def print_table(title, headers, rows):
    print(f"\n{'='*60}\n{title}\n{'='*60}")
    if not rows: print("  (no entries)"); return
    w = [len(h) for h in headers]
    for row in rows:
        for i, c in enumerate(row): w[i] = max(w[i], len(str(c)))
    print(" | ".join(h.ljust(w[i]) for i, h in enumerate(headers)))
    print("-+-".join("-"*w[i] for i in range(len(headers))))
    for row in rows:
        print(" | ".join(str(c).ljust(w[i]) for i, c in enumerate(row)))


def print_model_summary(model_name, data):
    if "baseline" not in data:
        print(f"\n{model_name.upper()} summary unavailable"); return
    bl = data["baseline"]
    print_table(f"{model_name.upper()} — Baseline",
                ["mode","accuracy","latency","throughput","hw latency","hw throughput"],
                [["fp32-exact", fmt_pct(bl["acc"]), fmt_lat(bl["latency"]),
                  fmt_tp(bl["throughput"]), "-", "-"]])
    rows = []
    for design, entries in data.items():
        if design == "baseline": continue
        hl, ht = hw_display(design)
        for e in entries:
            rows.append([design, e.get("numeric_mode","fp32"),
                         fmt_pct(e["acc"]), fmt_lat(e["latency"]), fmt_tp(e["throughput"]),
                         hl, ht,
                         (e.get("layers","-") if e.get("region_summary","-") in ("","-")
                          else f"{e.get('layers','-')} | {e.get('region_summary','-')}")])
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    print_table(f"{model_name.upper()} — Approximate Results",
                ["design","dtype","accuracy","latency","throughput","hw lat","hw thr","layers"],
                rows)


# ============================================================================
# Folder helpers
# ============================================================================

def model_dirs(out_dir: Path, model_name: str) -> Tuple[Path, Path]:
    """Return (model_root, plots_dir) and create both."""
    root  = out_dir / model_name
    plots = root / "plots"
    root.mkdir(parents=True, exist_ok=True)
    plots.mkdir(parents=True, exist_ok=True)
    return root, plots


def dump_model_results(model_name: str, data: Dict, root: Path):
    with open(root / "results.json", "w") as f:
        json.dump(data, f, indent=2)
    print(f"[JSON] {root / 'results.json'}")


# ============================================================================
# Plotting  — clean, intuitive, well-annotated
# ============================================================================

def _style(ax, title, xlabel, ylabel, legend=True, loc="best"):
    ax.set_title(title, fontsize=PAPER_TITLE_FS, fontweight="bold", pad=9)
    ax.set_xlabel(xlabel, fontsize=PAPER_LABEL_FS)
    ax.set_ylabel(ylabel, fontsize=PAPER_LABEL_FS)
    ax.tick_params(labelsize=PAPER_TICK_FS)
    if legend:
        ax.legend(fontsize=PAPER_LEGEND_FS, loc=loc, framealpha=0.9)


def _finite(values):
    arr = np.asarray(values, dtype=np.float64).reshape(-1)
    return arr[np.isfinite(arr)]


def _set_axis_margins(ax, xs=None, ys=None, xpad=0.05, ypad=0.08, min_span=1e-6):
    if xs is not None:
        xf = _finite(xs)
        if xf.size:
            xmin, xmax = float(xf.min()), float(xf.max())
            span = max(xmax - xmin, min_span)
            ax.set_xlim(xmin - span * xpad, xmax + span * xpad)
    if ys is not None:
        yf = _finite(ys)
        if yf.size:
            ymin, ymax = float(yf.min()), float(yf.max())
            span = max(ymax - ymin, min_span)
            ax.set_ylim(ymin - span * ypad, ymax + span * ypad)


def _safe_linear_trend(xs, ys):
    x = np.asarray(xs, dtype=np.float64).reshape(-1)
    y = np.asarray(ys, dtype=np.float64).reshape(-1)
    mask = np.isfinite(x) & np.isfinite(y)
    x = x[mask]
    y = y[mask]
    if x.size < 2 or np.unique(x).size < 2:
        return None
    try:
        with np.errstate(all="raise"):
            coeffs = np.polyfit(x, y, 1)
    except (FloatingPointError, np.linalg.LinAlgError, ValueError):
        return None
    if not np.all(np.isfinite(coeffs)):
        return None
    return np.poly1d(coeffs), x


def _save_plot(fig, path: Path, extra_paths: Optional[Sequence[Path]] = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=PAPER_EXPORT_DPI, bbox_inches="tight",
                pad_inches=0.12, facecolor="white")
    if extra_paths:
        for extra in extra_paths:
            extra.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(extra, dpi=PAPER_EXPORT_DPI, bbox_inches="tight",
                        pad_inches=0.12, facecolor="white")
            print(f"[PLOT] {extra}")
    plt.close(fig)
    print(f"[PLOT] {path}")


def _label_box_kwargs():
    return {
        "boxstyle": "round,pad=0.18",
        "facecolor": "white",
        "edgecolor": "none",
        "alpha": 0.9,
    }


def _annotate_point_label(ax, x, y, text, color="#111111", dx=6, dy=6):
    ax.annotate(
        text,
        (x, y),
        xytext=(dx, dy),
        textcoords="offset points",
        fontsize=PAPER_NOTE_FS,
        color=color,
        bbox=_label_box_kwargs(),
        annotation_clip=True,
    )


def _label_bars(ax, bars, values, fmt, base_offset=0.01, step=0.012, fontsize=None):
    finite_vals = [float(v) for v in values if np.isfinite(v)]
    if not finite_vals:
        return
    scale = max(max(finite_vals) - min(finite_vals), max(finite_vals), 1.0)
    for idx, (bar, value) in enumerate(zip(bars, values)):
        if not np.isfinite(value):
            continue
        offset = scale * (base_offset + step * (idx % 3))
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            float(value) + offset,
            fmt.format(float(value)),
            ha="center",
            va="bottom",
            fontsize=fontsize or PAPER_NOTE_FS,
            fontweight="bold",
            bbox=_label_box_kwargs(),
            clip_on=True,
        )


def _legend_below(ax, ncol=2, yshift=-0.22):
    handles, labels = ax.get_legend_handles_labels()
    if not handles:
        return
    ax.legend(handles, labels,
              loc="upper center",
              bbox_to_anchor=(0.5, yshift),
              ncol=ncol,
              fontsize=PAPER_LEGEND_FS,
              framealpha=0.92,
              borderaxespad=0.0)


# --------------------------------------------------------------------------
# 1.  Per-model 4-panel summary
# --------------------------------------------------------------------------

def plot_model_summary(model_name: str, data: Dict, plots_dir: Path):
    """
    Panel A – Accuracy Drop (pp) vs Latency — 1 pp budget dashed line
    Panel B – Software Throughput (samples/s) per design × numeric mode
    Panel C – Hardware latency (ns) + throughput (op/cyc) side-by-side bars
    """
    if "baseline" not in data: return
    bl_acc = data["baseline"]["acc"]
    bl_lat = data["baseline"]["latency"] * 1000.0
    designs = [d for d in data if d != "baseline" and data[d]]
    if not designs: return

    fig, axes = plt.subplots(1, 3, figsize=(20, 5.5))
    axA, axB, axC = axes
    all_lat_ms = [bl_lat]
    all_drop_pp = [0.0]

    # ---- A: Accuracy Drop vs Latency -----------------------------------
    axA.axhline(0,   color="#111",    ls=":", lw=1.0, alpha=0.5)
    axA.axhline(1.0, color="#dc2626", ls="--",lw=1.8, label="1 pp drop budget")
    axA.axhspan(1.0, 999, alpha=0.05, color="#dc2626")

    for design in designs:
        color = _DC.get(design, "#888")
        for nm in {e.get("numeric_mode","fp32") for e in data[design]}:
            es = sorted([e for e in data[design] if e.get("numeric_mode","fp32")==nm],
                        key=lambda e: e["latency"])
            if not es: continue
            xs = [e["latency"]*1000 for e in es]
            ys = [(bl_acc-e["acc"])*100 for e in es]
            all_lat_ms.extend(xs)
            all_drop_pp.extend(ys)
            mk = _NM_MARKER.get(nm,"o")
            axA.plot(xs, ys, marker=mk, color=color, lw=1.6, ms=6, alpha=0.85,
                     label=f"{Design.label(design)} / {nm}")

    _style(axA, f"{model_name.upper()} — Accuracy Drop vs Latency",
           "Latency  (ms / sample)", "Accuracy Drop  (pp)", legend=False)
    _set_axis_margins(axA, xs=all_lat_ms, ys=all_drop_pp + [1.0], xpad=0.08, ypad=0.16)
    axA.legend(fontsize=8, loc="upper left", framealpha=0.9, ncol=1)

    # ---- B: Throughput bar chart ----------------------------------------
    design_nm_tp: Dict[str, Dict[str, float]] = {}
    for design in designs:
        for e in data[design]:
            nm = e.get("numeric_mode", "fp32")
            tp = e.get("throughput", 0)
            design_nm_tp.setdefault(design, {}).setdefault(nm, [])
            design_nm_tp[design][nm].append(tp)
    nms = sorted({nm for d in design_nm_tp.values() for nm in d})
    if nms:
        xs2 = np.arange(len(designs)); bw2 = 0.7/max(len(nms),1)
        for k, nm in enumerate(nms):
            vals = [np.mean(design_nm_tp.get(d,{}).get(nm,[0])) for d in designs]
            bars = axB.bar(xs2 + k*bw2 - (len(nms)-1)*bw2/2, vals, bw2,
                           color=_NM_COLOR.get(nm,"#888"), alpha=0.85,
                           edgecolor="white", lw=0.5, label=nm.upper())
        axB.set_xticks(xs2)
        axB.set_xticklabels([Design.label(d) for d in designs], fontsize=10,
                            rotation=25, ha="right")
    _style(axB, f"{model_name.upper()} — Software Throughput",
           "Design", "Throughput  (samples/s)", legend=False)
    axB.legend(fontsize=8, loc="upper right", ncol=2, framealpha=0.9)

    # ---- C: Hardware latency & throughput --------------------------------
    hw_d = [d for d in designs if hw_nums(d)[0] > 0]
    if hw_d:
        xs  = np.arange(len(hw_d)); bw = 0.32
        ax2 = axC.twinx()
        ns  = [hw_nums(d)[0] for d in hw_d]
        thr = [hw_nums(d)[1] for d in hw_d]
        b1  = axC.bar(xs-bw/2, ns,  bw, color=[_DC[d] for d in hw_d],
                      alpha=0.80, edgecolor="white", lw=0.5, label="HW Latency (ns)")
        b2  = ax2.bar(xs+bw/2, thr, bw, color=[_DC[d] for d in hw_d],
                      alpha=0.45, edgecolor="white", lw=0.5, hatch="//",
                      label="HW Throughput (op/cyc)")
        _label_bars(axC, b1, ns, "{:.0f}", base_offset=0.03, step=0.012, fontsize=9)
        _label_bars(ax2, b2, thr, "{:.2f}", base_offset=0.035, step=0.015, fontsize=9)
        axC.set_xticks(xs)
        axC.set_xticklabels([Design.label(d) for d in hw_d], fontsize=10,
                            rotation=25, ha="right")
        axC.set_ylabel("HW Latency  (ns)", fontsize=12, color="#2563eb")
        ax2.set_ylabel("HW Throughput  (op/cyc)", fontsize=12, color="#16a34a")
        axC.set_title(f"{model_name.upper()} — Hardware Characteristics",
                      fontsize=PAPER_TITLE_FS, fontweight="bold", pad=9)
        axC.tick_params(labelsize=10)
        ax2.tick_params(labelsize=10)
        axC.set_ylim(0, max(ns) * 1.25)
        ax2.set_ylim(0, max(thr) * 1.3)
        from matplotlib.patches import Patch
        axC.legend([Patch(color="grey",alpha=0.8), Patch(color="grey",alpha=0.45,hatch="//")],
                   ["HW Latency (ns)","HW Throughput (op/cyc)"],
                   fontsize=8, loc="upper right", ncol=1, framealpha=0.9)
    else:
        axC.text(0.5,0.5,"No HW data",ha="center",va="center",transform=axC.transAxes)
        axC.set_title(f"{model_name.upper()} — Hardware Characteristics",
                      fontsize=PAPER_TITLE_FS, fontweight="bold")

    fig.tight_layout(pad=2.0)
    p = plots_dir / f"{model_name}_summary.png"
    _save_plot(fig, p, extra_paths=[plots_dir.parent / f"{model_name}_summary.png"])


# --------------------------------------------------------------------------
# 2.  Layer sensitivity  (2-panel)
# --------------------------------------------------------------------------

def plot_layer_sensitivity(model_name, design, nm, bl_acc, rows, plots_dir):
    if not rows: return
    rows = sorted(rows, key=lambda r: -(bl_acc-r["acc"]))
    labels = [r["layer"] for r in rows]
    drops  = [(bl_acc-r["acc"])*100 for r in rows]
    lats   = [r["latency"]*1000      for r in rows]
    n = len(labels)

    fig, (ax_d, ax_l) = plt.subplots(
        1, 2, figsize=(max(15, n*0.65+4), max(6, n*0.42)),
        gridspec_kw={"width_ratios":[2.5,1.0]})

    yp   = np.arange(n)
    cols = ["#dc2626" if d > 1.0 else "#2563eb" for d in drops]
    bars = ax_d.barh(yp, drops, color=cols, alpha=0.85,
                     edgecolor="white", lw=0.5, height=0.7)
    ax_d.axvline(1.0, color="#dc2626", ls="--", lw=2.0, label="1 pp budget (safe threshold)")
    ax_d.set_yticks(yp)
    ax_d.set_yticklabels(labels, fontsize=max(9, min(12, 12-n//14)))
    ax_d.invert_yaxis()
    ax_d.set_xlabel("Accuracy Drop  (percentage points)", fontsize=PAPER_LABEL_FS)
    for bar, d in zip(bars, drops):
        ax_d.text(max(bar.get_width(),0)+0.02, bar.get_y()+bar.get_height()/2,
                  f"{d:.2f} pp", va="center", fontsize=PAPER_NOTE_FS,
                  color="#dc2626" if d > 1.0 else "#111")
    ax_d.legend(handles=[
        mpatches.Patch(color="#dc2626", alpha=0.85, label="> 1 pp  (high impact)"),
        mpatches.Patch(color="#2563eb", alpha=0.85, label="≤ 1 pp  (safe to approximate)"),
        Line2D([0],[0], color="#dc2626", ls="--", lw=2, label="1 pp budget line"),
    ], fontsize=PAPER_LEGEND_FS, loc="lower right")

    ax_l.plot(lats, yp, marker="o", color="#d97706", lw=1.8, ms=5)
    ax_l.set_yticks(yp); ax_l.set_yticklabels([])
    ax_l.invert_yaxis()
    ax_l.set_xlabel("Latency  (ms / sample)", fontsize=PAPER_LABEL_FS)
    ax_l.set_title("Latency\nper layer", fontsize=PAPER_TITLE_FS-2, fontweight="bold")
    for pos, v in zip(yp, lats):
        ax_l.text(v+0.001, pos, f"{v:.3f}", va="center", fontsize=PAPER_NOTE_FS)

    _set_axis_margins(ax_d, xs=drops + [1.0], xpad=0.12)
    _set_axis_margins(ax_l, xs=lats, xpad=0.12)
    fig.tight_layout()
    p = plots_dir / f"{model_name}_{sanitize(design)}_{nm}_layer_sensitivity.png"
    _save_plot(fig, p)



# --------------------------------------------------------------------------
# 3.  NSGA-II Pareto  (2-panel)
# --------------------------------------------------------------------------

def plot_nsga_pareto(model_name, design, nm, bl_acc, individuals, plots_dir):
    if not individuals: return
    ranks = np.array([i.rank     for i in individuals])
    lats  = np.array([i.latency*1000 for i in individuals])
    accs  = np.array([i.acc*100  for i in individuals])
    mr    = int(ranks.max()) if len(ranks) else 0

    fig, (ax_r, ax_c) = plt.subplots(1, 2, figsize=(15, 6.8))

    # Left: all individuals, coloured by Pareto rank
    cmap = cm.get_cmap("RdYlGn", max(mr+1, 2))
    for rk in range(mr+1):
        m = ranks == rk
        if not m.any(): continue
        col = cmap(rk/max(mr,1))
        ax_r.scatter(lats[m], accs[m],
                     color=col, s=80 if rk==0 else 35,
                     edgecolors="black" if rk==0 else "none",
                     lw=0.7, alpha=0.9, zorder=5 if rk==0 else 3,
                     label=f"Rank {rk}{'  (non-dominated = Pareto front)' if rk==0 else ''}")
    # Pareto staircase
    fm = ranks == 0
    if fm.sum() > 1:
        pts = sorted(zip(lats[fm], accs[fm]))
        fx, fy = zip(*pts)
        ax_r.step(fx, fy, where="post", color="#111", lw=2.2, ls="-",
                  zorder=7, label="Pareto front (staircase)")

    ax_r.axhline(bl_acc*100,        color="#111",    ls=":", lw=1.4,
                 label=f"Baseline  {bl_acc*100:.2f}%")
    ax_r.axhline((bl_acc-0.01)*100, color="#dc2626", ls="--",lw=1.8,
                 label="−1 pp accuracy budget")
    ax_r.axhspan(0, (bl_acc-0.01)*100, alpha=0.04, color="#dc2626")
    _style(ax_r,
           "All Evaluated Configs — Coloured by Pareto Rank\n"
           "Rank 0 (large dots) = non-dominated (best trade-off)\n"
           "Red shading = infeasible (> 1 pp accuracy loss)",
           "Latency  (ms / sample)", "Accuracy  (%)", loc="lower right")

    # Right: Pareto-front only, dot size = crowding distance
    fi  = [i for i in individuals if i.rank == 0]
    if fi:
        fl  = np.array([i.latency*1000 for i in fi])
        fa  = np.array([i.acc*100      for i in fi])
        fcd = np.array([min(i.crowd, 1e3) for i in fi])
        fsz = 40 + np.clip(fcd/(fcd.max()+1e-9), 0, 1)*200
        sc  = ax_c.scatter(fl, fa, c=fcd, cmap="Blues", s=fsz,
                           edgecolors="#2563eb", lw=0.9, alpha=0.9)
        cb  = fig.colorbar(sc, ax=ax_c, fraction=0.04, pad=0.02)
        cb.set_label("Crowding distance\n(larger = point is more isolated = more diverse)",
                     fontsize=PAPER_NOTE_FS)
        for idx in np.argsort(-fcd)[:4]:
            ax_c.annotate(f"cd={fcd[idx]:.0f}",
                          (fl[idx], fa[idx]), xytext=(5,4), textcoords="offset points",
                          fontsize=PAPER_NOTE_FS,
                          arrowprops=dict(arrowstyle="->", color="grey", lw=0.5))
    ax_c.axhline(bl_acc*100,        color="#111",    ls=":", lw=1.4,
                 label=f"Baseline  {bl_acc*100:.2f}%")
    ax_c.axhline((bl_acc-0.01)*100, color="#dc2626", ls="--",lw=1.8,
                 label="−1 pp accuracy budget")
    ax_c.axhspan(0, (bl_acc-0.01)*100, alpha=0.04, color="#dc2626")
    _style(ax_c,
           "Pareto Front — Solution Diversity (Crowding Distance)\n"
           "Larger dot = more isolated = covers more of the trade-off space",
           "Latency  (ms / sample)", "Accuracy  (%)", loc="lower right")

    _set_axis_margins(ax_r, xs=lats, ys=np.append(accs, [bl_acc*100, (bl_acc-0.01)*100]),
                      xpad=0.08, ypad=0.12)
    if fi:
        _set_axis_margins(ax_c, xs=fl, ys=np.append(fa, [bl_acc*100, (bl_acc-0.01)*100]),
                          xpad=0.08, ypad=0.12)
    fig.tight_layout()
    p = plots_dir / f"{model_name}_{sanitize(design)}_{nm}_nsga_pareto.png"
    _save_plot(fig, p)


# --------------------------------------------------------------------------
# 4.  Feasible-config scatter  (2-panel)
# --------------------------------------------------------------------------

def plot_config_scatter(model_name, design, nm, bl_acc, entries, plots_dir):
    if not entries: return
    entries = sorted(entries, key=lambda e: (e["latency"], -e["acc"]))
    lm  = np.array([e["latency"]*1000 for e in entries], dtype=np.float64)
    ac  = np.array([e["acc"]*100      for e in entries], dtype=np.float64)
    dr  = bl_acc*100 - ac
    cnt = np.array([layer_count(e)    for e in entries], dtype=np.float64)
    sz  = 55 + cnt*25

    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(15, 6.8))

    # Left: latency vs accuracy, dot size/colour = # approx layers
    sc = ax0.scatter(lm, ac, c=cnt, cmap="viridis", s=sz,
                     edgecolors="black", lw=0.4, alpha=0.88, zorder=3)
    ax0.axhline(bl_acc*100,       color="#111",    ls=":", lw=1.5,
                label=f"Baseline  {bl_acc*100:.2f}%")
    ax0.axhline((bl_acc-0.01)*100,color="#dc2626", ls="--",lw=1.8,
                label="−1 pp budget (feasibility boundary)")
    ax0.axhspan(0, (bl_acc-0.01)*100, alpha=0.04, color="#dc2626")
    cb0 = fig.colorbar(sc, ax=ax0, fraction=0.04, pad=0.02)
    cb0.set_label("# approximated layers\n(more layers = larger dot + brighter colour)",
                  fontsize=PAPER_NOTE_FS)
    # annotate 5 best
    finite_best = np.where(np.isfinite(lm) & np.isfinite(ac) & np.isfinite(dr))[0]
    ranked_best = finite_best[np.argsort(dr[finite_best])] if finite_best.size else np.array([], dtype=int)
    for idx in ranked_best[:5]:
        short = (entries[idx].get("layers","") or "")[:28]
        ax0.annotate(short or f"cfg{idx}", (lm[idx], ac[idx]),
                     xytext=(5,4), textcoords="offset points", fontsize=PAPER_NOTE_FS,
                     arrowprops=dict(arrowstyle="->", color="grey", lw=0.5),
                     annotation_clip=True)
    _style(ax0,
           "Accuracy vs Latency  (feasible configs only)\n"
           "dot size ∝ number of approximated layers",
           "Latency  (ms / sample)", "Accuracy  (%)", loc="lower right")

    # Right: # approx layers vs accuracy drop
    sc2 = ax1.scatter(cnt, dr, c=lm, cmap="plasma", s=65,
                      edgecolors="black", lw=0.4, alpha=0.88)
    trend = _safe_linear_trend(cnt, dr)
    if trend is not None:
        poly, trend_x = trend
        xs = np.linspace(float(trend_x.min()), float(trend_x.max()), 80)
        ax1.plot(xs, poly(xs), color="#111", lw=1.5, ls="--", alpha=0.6, label="Trend")
    ax1.axhline(1.0, color="#dc2626", ls="--", lw=1.8, label="1 pp budget")
    ax1.axhspan(1.0, max(float(dr.max())*1.1, 1.1), alpha=0.05, color="#dc2626")
    cb1 = fig.colorbar(sc2, ax=ax1, fraction=0.04, pad=0.02)
    cb1.set_label("Latency  (ms / sample)\n(warmer colour = slower)", fontsize=PAPER_NOTE_FS)
    _style(ax1,
           "Approximation Depth vs Accuracy Drop\n"
           "(use this to decide how many layers are safe to approximate)",
           "# Approximate Layers", "Accuracy Drop  (pp)")
    _set_axis_margins(ax0, xs=lm, ys=np.append(ac, [bl_acc*100, (bl_acc-0.01)*100]),
                      xpad=0.08, ypad=0.12)
    _set_axis_margins(ax1, xs=cnt, ys=np.append(dr, [1.0]), xpad=0.12, ypad=0.16)

    fig.tight_layout()
    p = plots_dir / f"{model_name}_{sanitize(design)}_{nm}_config_scatter.png"
    _save_plot(fig, p)


# --------------------------------------------------------------------------
# 5.  Region heatmap (RTL_proposed_2)
# --------------------------------------------------------------------------

def plot_region_heatmap(model_name, nm, entries, bl_acc, plots_dir):
    entries = [e for e in entries if e.get("region_levels") and len(e["region_levels"])==4]
    if not entries: return
    entries = sorted(entries, key=lambda e: (e["latency"], -e["acc"]))
    mat = np.array([e["region_levels"] for e in entries], dtype=np.float32)
    n   = len(entries)
    ylabels = [
        f"cfg{i:02d}  acc={e['acc']*100:.2f}%  "
        f"Δ={(bl_acc-e['acc'])*100:.2f}pp  "
        f"lat={e['latency']*1000:.3f}ms  L={layer_count(e)}"
        for i, e in enumerate(entries)]

    fig, (ax_h, ax_s) = plt.subplots(1, 2, figsize=(15, max(5, n*0.4)),
                                      gridspec_kw={"width_ratios":[3,1]})

    im = ax_h.imshow(mat, aspect="auto", cmap="YlOrRd", vmin=0, vmax=2)
    ax_h.set_xticks(range(4))
    ax_h.set_xticklabels(REGION_NAMES, fontsize=PAPER_TICK_FS+1, fontweight="bold")
    ax_h.set_yticks(range(n))
    ax_h.set_yticklabels(ylabels, fontsize=max(8, min(10, 10-n//12)))
    for ri in range(mat.shape[0]):
        for ci in range(mat.shape[1]):
            v = int(mat[ri,ci])
            ax_h.text(ci, ri, str(v), ha="center", va="center",
                      fontsize=PAPER_NOTE_FS+1, fontweight="bold",
                      color="white" if v == 2 else "black")
    fig.colorbar(im, ax=ax_h, fraction=0.03,
                 label="Approximation level  (0 = exact,  1 = medium,  2 = most approx)")
    ax_h.set_title("Per-Config Region Levels\n"
                   "(rows = configs sorted by latency, cols = mantissa quadrants)",
                   fontsize=PAPER_TITLE_FS-1, fontweight="bold")

    mn  = mat.mean(0); sd = mat.std(0)
    clrs= ["#2563eb","#16a34a","#dc2626","#d97706"]
    brs = ax_s.bar(REGION_NAMES, mn, yerr=sd, capsize=6,
                   color=clrs, alpha=0.82, edgecolor="black", lw=0.7)
    ax_s.set_ylim(0, 2.8)
    for b, m_v, s_v in zip(brs, mn, sd):
        ax_s.text(b.get_x()+b.get_width()/2, m_v+s_v+0.07,
                  f"{m_v:.2f}\n±{s_v:.2f}", ha="center", fontsize=PAPER_NOTE_FS)
    ax_s.set_title("Region Statistics\n(mean ± std across feasible configs)",
                   fontsize=PAPER_TITLE_FS-1, fontweight="bold")
    ax_s.set_ylabel("Mean approximation level", fontsize=PAPER_LABEL_FS)
    ax_s.tick_params(labelsize=PAPER_TICK_FS)

    fig.tight_layout()
    p = plots_dir / f"{model_name}_{sanitize(Design.RTL_PROP2)}_{nm}_region_heatmap.png"
    _save_plot(fig, p)


# --------------------------------------------------------------------------
# 6.  LeNet design×mode chart
# --------------------------------------------------------------------------

def plot_lenet_design_mode(data, bl_acc, plots_dir):
    designs = [d for d in data if d != "baseline"]
    if not designs: return
    nms = [nm for nm in NumericMode.all()
           if any(e.get("numeric_mode")==nm for d in designs for e in data[d])]
    xs = np.arange(len(designs)); bw = 0.7/max(len(nms),1)

    fig, (ax_a, ax_d) = plt.subplots(1, 2, figsize=(15, 6.8))

    for k, nm in enumerate(nms):
        accs = [np.mean([e["acc"]*100 for e in data[d] if e.get("numeric_mode")==nm] or [np.nan])
                for d in designs]
        drops= [max(0, bl_acc*100-a) if not np.isnan(a) else np.nan for a in accs]
        offset = k*bw-(len(nms)-1)*bw/2
        bars_a = ax_a.bar(xs+offset, accs,  bw, color=_NM_COLOR[nm], alpha=0.85,
                          edgecolor="black", lw=0.5, label=nm)
        bars_d = ax_d.bar(xs+offset, drops, bw, color=_NM_COLOR[nm], alpha=0.85,
                          edgecolor="black", lw=0.5, label=nm)
        _label_bars(ax_a, bars_a, accs, "{:.1f}", base_offset=0.004, step=0.003)
        _label_bars(ax_d, bars_d, drops, "{:.2f}", base_offset=0.02, step=0.01)

    ax_a.axhline(bl_acc*100,       color="#111",    ls=":", lw=1.5,
                 label=f"Baseline {bl_acc*100:.2f}%")
    ax_a.axhline((bl_acc-0.01)*100,color="#dc2626", ls="--",lw=1.8,
                 label="−1 pp budget")
    ax_a.set_xticks(xs)
    ax_a.set_xticklabels([Design.label(d) for d in designs], fontsize=PAPER_TICK_FS)
    _style(ax_a, "Accuracy by Design & Numeric Mode",
           "Multiplier Design", "Accuracy  (%)", legend=False)
    _legend_below(ax_a, ncol=min(3, max(1, len(nms) + 2)), yshift=-0.24)

    ax_d.axhline(1.0, color="#dc2626", ls="--", lw=1.8, label="1 pp budget")
    ax_d.axhspan(1.0, 999, alpha=0.05, color="#dc2626")
    ax_d.set_xticks(xs)
    ax_d.set_xticklabels([Design.label(d) for d in designs], fontsize=PAPER_TICK_FS)
    _style(ax_d, "Accuracy Drop by Design & Numeric Mode\n(lower is better)",
           "Multiplier Design", "Accuracy Drop  (pp)", legend=False)
    _legend_below(ax_d, ncol=min(3, max(1, len(nms) + 1)), yshift=-0.24)
    all_accs = [e["acc"] * 100 for d in designs for e in data[d]]
    all_drops = [max(0.0, bl_acc * 100 - v) for v in all_accs]
    _set_axis_margins(ax_a, ys=all_accs + [bl_acc*100, (bl_acc-0.01)*100], ypad=0.12)
    _set_axis_margins(ax_d, ys=all_drops + [1.0], ypad=0.16)

    fig.tight_layout(rect=[0, 0.08, 1, 1])
    p = plots_dir / "lenet_design_mode.png"
    _save_plot(fig, p, extra_paths=[plots_dir.parent / "lenet_design_mode.png"])


# --------------------------------------------------------------------------
# 7.  Cross-model comparison
# --------------------------------------------------------------------------

def plot_all_models_comparison(results: Dict, out_dir: Path):
    models = [m for m in results if "baseline" in results[m]]
    if len(models) < 1: return

    fig, axes = plt.subplots(1, 3, figsize=(10, 3.5))

    bl_acc = {m: results[m]["baseline"]["acc"]       for m in models}
    bl_tp  = {m: results[m]["baseline"]["throughput"] for m in models}
    
    # Keep the SOTAs + Proposed-2
    designs = Design.all()
    xs     = np.arange(len(models)); bw = 0.7/max(len(designs),1)

    # Panel 1: Maximum accuracy (instead of accuracy drop)
    ax0 = axes[0]
    for k, design in enumerate(designs):
        accs = []
        for m in models:
            es = results[m].get(design, [])
            if es:
                accs.append(max(e["acc"] * 100 for e in es))
            else:
                accs.append(np.nan)
        bars = ax0.bar(xs+k*bw-(len(designs)-1)*bw/2, accs, bw,
                       color=_DC[design], alpha=0.82, edgecolor="black", lw=0.5,
                       label=Design.label(design))
        _label_bars(ax0, bars, accs, "{:.1f}", base_offset=0.02, step=0.01)
    
    # Optional budget line, but user only wants accuracy graph
    ax0.set_xticks(xs)
    ax0.set_xticklabels([m.upper() for m in models], fontsize=PAPER_TICK_FS)
    _style(ax0, "A  —  Best Accuracy per Design\\n(higher = better)",
           "Model", "Accuracy  (%)", legend=False)
    _legend_below(ax0, ncol=2, yshift=-0.24)
    # add baseline points as a dotted line across models
    bl_acc_vals = [bl_acc[m]*100 for m in models]
    ax0.plot(xs, bl_acc_vals, marker="*", color="black", ls=":", lw=2, ms=10, label="Baseline FP32")

    # Panel 2: Hardware latency (same for all models — RTL property)
    ax1 = axes[1]
    for k, design in enumerate(designs):
        ns_v = [hw_nums(design)[0]]*len(models)
        bars = ax1.bar(xs+k*bw-(len(designs)-1)*bw/2, ns_v, bw,
                       color=_DC[design], alpha=0.82, edgecolor="black", lw=0.5,
                       label=Design.label(design))
        _label_bars(ax1, bars, ns_v, "{:.0f}", base_offset=0.03, step=0.012)
    ax1.set_xticks(xs)
    ax1.set_xticklabels([m.upper() for m in models], fontsize=PAPER_TICK_FS)
    _style(ax1, "B  —  Hardware Latency per Design (ns)\\n"
                "(hardware property — same across models)",
           "Model", "HW Latency  (ns)", legend=False)
    _legend_below(ax1, ncol=2, yshift=-0.24)

    # Panel 3: Software throughput baseline vs best approx
    ax2 = axes[2]
    all_designs_plus = ["baseline"] + designs
    bw3 = 0.7/max(len(all_designs_plus),1)
    for k, design in enumerate(all_designs_plus):
        tps = []
        for m in models:
            if design == "baseline":
                tps.append(bl_tp[m])
            else:
                es = results[m].get(design,[])
                tps.append(max((e["throughput"] for e in es), default=np.nan))
        color = _DC.get(design,"#888")
        lbl   = "Baseline" if design=="baseline" else Design.label(design)
        ax2.bar(xs+k*bw3-(len(all_designs_plus)-1)*bw3/2, tps, bw3,
                color=color, alpha=0.82, edgecolor="black", lw=0.5, label=lbl)
    ax2.set_xticks(xs)
    ax2.set_xticklabels([m.upper() for m in models], fontsize=PAPER_TICK_FS)
    _style(ax2, "C  —  Software Throughput  (samples / second)\\n"
                "(higher = faster inference)",
           "Model", "Throughput  (samples / s)", legend=False)
    _legend_below(ax2, ncol=2, yshift=-0.24)
    
    # Adjust margins
    all_accs = [bl_acc[m]*100 for m in models]
    for design in designs:
        all_accs.extend(max((e["acc"]*100 for e in results[m].get(design, [])), default=np.nan) for m in models)
    _set_axis_margins(ax0, ys=all_accs, ypad=0.16)
    
    _set_axis_margins(ax1, ys=[hw_nums(d)[0] for d in designs], ypad=0.2)
    
    all_tps = [bl_tp[m] for m in models]
    for design in designs:
        all_tps.extend(max((e["throughput"] for e in results[m].get(design, [])), default=np.nan)
                       for m in models)
    _set_axis_margins(ax2, ys=all_tps, ypad=0.18)

    fig.tight_layout(rect=[0, 0.08, 1, 1])
    p = out_dir / "all_models_comparison.png"
    _save_plot(fig, p)

    # Export CSV summary
    import csv
    csv_path = out_dir / "all_models_comparison.csv"
    with open(csv_path, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["Model", "Design", "Accuracy (%)", "HW Latency (ns)", "Software Throughput (batch/s)"])
        for m in models:
            for design in all_designs_plus:
                if design == "baseline":
                    acc = bl_acc[m] * 100
                    lat = 0.0
                    tp = bl_tp[m]
                else:
                    es = results[m].get(design, [])
                    acc = max(e["acc"] * 100 for e in es) if es else 0.0
                    lat = hw_nums(design)[0]
                    tp = max(e["throughput"] for e in es) if es else 0.0
                writer.writerow([m.upper(), Design.label(design), f"{acc:.2f}", f"{lat:.2f}", f"{tp:.2f}"])


def plot_combined_accuracy_by_mode(results: Dict, out_dir: Path):
    """
    Creates a 1x4 plot showing Accuracy by Design & Numeric Mode for LeNet, BERT, HuBERT, and GPT-2.
    All models include only FP32 and FP8.
    No titles are displayed on the subplots.
    """
    models = ["lenet", "bert", "hubert", "gpt2"]
    models = [m for m in models if m in results and "baseline" in results[m]]
    if not models: return

    fig, axes = plt.subplots(1, len(models), figsize=(6 * len(models), 6.8))
    if len(models) == 1: axes = [axes]

    for ax, m in zip(axes, models):
        data = results[m]
        bl_acc = data["baseline"]["acc"]
        designs = [d for d in data if d != "baseline"]
        
        nms = [nm for nm in NumericMode.all() if nm in ["fp32", "fp8"] and
               any(e.get("numeric_mode")==nm for d in designs for e in data[d])]
            
        xs = np.arange(len(designs))
        bw = 0.7 / max(len(nms), 1)

        for k, nm in enumerate(nms):
            accs = [np.mean([e["acc"]*100 for e in data[d] if e.get("numeric_mode")==nm] or [np.nan])
                    for d in designs]
            offset = k * bw - (len(nms) - 1) * bw / 2
            bars = ax.bar(xs + offset, accs, bw, color=_NM_COLOR.get(nm, "#888"), alpha=0.85,
                          edgecolor="black", lw=0.5, label=nm)
            _label_bars(ax, bars, accs, "{:.1f}", base_offset=0.004, step=0.003)

        ax.axhline(bl_acc * 100, color="#111", ls=":", lw=1.5,
                   label=f"Baseline {bl_acc*100:.2f}%")
        ax.axhline((bl_acc - 0.01) * 100, color="#dc2626", ls="--", lw=1.8,
                   label="−1 pp budget")
        
        ax.set_xticks(xs)
        ax.set_xticklabels([Design.label(d) for d in designs], fontsize=PAPER_TICK_FS)
        
        _style(ax, "", "Multiplier Design", "Accuracy  (%)" if ax == axes[0] else "", legend=False)
        _legend_below(ax, ncol=min(3, max(1, len(nms) + 2)), yshift=-0.24)

        all_accs = [e["acc"] * 100 for d in designs for e in data[d] if e.get("numeric_mode") in ["fp32", "fp8"]]
        _set_axis_margins(ax, ys=all_accs + [bl_acc * 100, (bl_acc - 0.01) * 100], ypad=0.12)

    fig.tight_layout(rect=[0, 0.08, 1, 1])
    out_path = out_dir / "combined_accuracy_by_mode.png"
    _save_plot(fig, out_path, extra_paths=[])
    print(f"[PLOT] {out_path}")

def plot_nsga2_summary_image(out_dir: Path):
    fig = plt.figure(figsize=(18, 10.5), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    def add_box(x, y, w, h, title, lines, fc, ec="#1f2937"):
        wrap_width = max(28, int(w * 95))
        wrapped_lines = [textwrap.fill(line, width=wrap_width) for line in lines]
        patch = FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.012,rounding_size=0.02",
            linewidth=1.6, edgecolor=ec, facecolor=fc
        )
        ax.add_patch(patch)
        title_artist = ax.text(
            x + 0.018, y + h - 0.024, title,
            fontsize=13.5, fontweight="bold", ha="left", va="top", color="#111827",
            clip_on=True
        )
        title_artist.set_clip_path(patch)
        body_artist = ax.text(
            x + 0.018, y + h - 0.070, "\n".join(wrapped_lines),
            fontsize=10.4, ha="left", va="top", color="#374151", linespacing=1.34,
            clip_on=True
        )
        body_artist.set_clip_path(patch)
        return {"x": x, "y": y, "w": w, "h": h}

    def _anchor(box, side):
        if side == "left":
            return (box["x"], box["y"] + box["h"] / 2)
        if side == "right":
            return (box["x"] + box["w"], box["y"] + box["h"] / 2)
        if side == "top":
            return (box["x"] + box["w"] / 2, box["y"] + box["h"])
        if side == "bottom":
            return (box["x"] + box["w"] / 2, box["y"])
        raise ValueError(f"unknown side: {side}")

    def connect(box_a, side_a, box_b, side_b, color="#475569", rad=0.0):
        ax.add_patch(FancyArrowPatch(
            _anchor(box_a, side_a), _anchor(box_b, side_b),
            arrowstyle="-|>", mutation_scale=18, linewidth=2.0, color=color,
            shrinkA=12, shrinkB=12,
            connectionstyle=f"arc3,rad={rad}"
        ))

    # Workflow lane
    workflow = [
        (0.05, 0.72, 0.18, 0.16, "1. Initialize Population", [
            "Create seed candidates plus random gene vectors.",
            "Genes encode which layers are approximated.",
            "RTL-Proposed-2 also encodes 4 region levels."
        ], "#dbeafe"),
        (0.29, 0.72, 0.18, 0.16, "2. Decode Each Candidate", [
            "Map genes to layer masks and region settings.",
            "Build a patched model copy for that configuration."
        ], "#dcfce7"),
        (0.53, 0.72, 0.18, 0.16, "3. Evaluate Objectives", [
            "Run inference with the chosen multiplier setting.",
            "Measure accuracy and latency for every candidate."
        ], "#fef3c7"),
        (0.77, 0.72, 0.18, 0.16, "4. Pareto Ranking", [
            "Apply non-dominated sorting.",
            "Rank 0 keeps the best accuracy-latency trade-offs."
        ], "#fee2e2"),
        (0.17, 0.43, 0.18, 0.16, "5. Crowding Distance", [
            "Estimate how isolated each front point is.",
            "Favor diversity across the trade-off curve."
        ], "#ede9fe"),
        (0.41, 0.43, 0.18, 0.16, "6. Selection", [
            "Use tournament selection based on rank first,",
            "then crowding distance as the tie-breaker."
        ], "#e0f2fe"),
        (0.65, 0.43, 0.18, 0.16, "7. Variation", [
            "Generate offspring through crossover and mutation.",
            "Keep gene values within legal bounds."
        ], "#fae8ff"),
        (0.41, 0.15, 0.24, 0.18, "8. Next Generation / Output", [
            "Merge parents and offspring, then keep the best population.",
            "Repeat for the configured generations.",
            "Export Pareto, feasible, sensitivity, and region plots."
        ], "#ecfccb"),
    ]

    boxes = [add_box(x, y, w, h, title, lines, fc) for x, y, w, h, title, lines, fc in workflow]

    connect(boxes[0], "right", boxes[1], "left")
    connect(boxes[1], "right", boxes[2], "left")
    connect(boxes[2], "right", boxes[3], "left")
    connect(boxes[3], "bottom", boxes[4], "top", rad=-0.06)
    connect(boxes[4], "right", boxes[5], "left")
    connect(boxes[5], "right", boxes[6], "left")
    connect(boxes[6], "bottom", boxes[7], "right", rad=-0.05)
    connect(boxes[7], "left", boxes[4], "bottom", rad=-0.32)

    add_box(0.03, 0.03, 0.35, 0.23, "Optimization Targets in This Benchmark", [
        "Objective 1: maximize model accuracy.",
        "Objective 2: minimize inference latency.",
        "Final shortlist: configurations with accuracy drop <= 1 percentage point.",
        "Used for BERT and HuBERT layer-level approximate multiplier search."
    ], "#f8fafc")

    add_box(0.64, 0.03, 0.33, 0.23, "Why NSGA-II Fits This Problem", [
        "Accuracy and latency are conflicting objectives.",
        "Pareto fronts expose multiple publishable design trade-offs.",
        "Crowding distance preserves diverse solutions instead of one single optimum.",
        "The exported feasible set directly feeds the paper figures."
    ], "#f8fafc")

    ax.text(0.5, 0.94, "NSGA-II Workflow for Approximate Multiplier Benchmarking",
            ha="center", va="center", fontsize=20, fontweight="bold", color="#0f172a")
    ax.text(0.5, 0.905,
            "Population-based search used to explore layer-wise approximation choices under accuracy-latency trade-offs",
            ha="center", va="center", fontsize=12.5, color="#334155")

    p = out_dir / "nsga2_workflow_summary.png"
    _save_plot(fig, p)


# ============================================================================
# Energy Analysis Plots  — ICCAD-quality, minimal, informative
# ============================================================================

_ENERGY_DESIGN_ORDER = [
    Design.RTL, Design.RTL_PROP2,
    Design.OPACT, Design.SCALETRIM, Design.ACBAM, Design.FPLNS,
]

_ECOLOR = {
    Design.RTL:       "#1e3a5f",
    Design.RTL_PROP:  "#2e7d32",
    Design.RTL_PROP2: "#c62828",
    Design.OPACT:     "#6a1b9a",
    Design.SCALETRIM: "#e65100",
    Design.ACBAM:     "#00838f",
    Design.FPLNS:     "#ad1457",
}

# ICCAD double-column: 3.5in wide → fonts must be ≥8pt after scaling
_FS = {"title": 16, "label": 13, "tick": 11, "legend": 10, "annot": 9}


def _avg_energy_rows(energy_rows: List[Dict]) -> List[Dict]:
    """Average energy metrics across all levels per (design, dtype)."""
    from collections import defaultdict
    groups = defaultdict(list)
    for r in energy_rows:
        groups[(r["design"], r["numeric_mode"])].append(r)
    averaged = []
    for (design, nm), rows in groups.items():
        avg = {
            "design": design, "numeric_mode": nm,
            "design_label": rows[0]["design_label"],
            "n_levels": len(rows),
            "total_power_mW": np.mean([r["total_power_mW"] for r in rows]),
            "op_freq_ghz": np.mean([r["op_freq_ghz"] for r in rows]),
            "energy_per_mul_pJ": np.mean([r["energy_per_mul_pJ"] for r in rows]),
            "leakage_W": np.mean([r["leakage_W"] for r in rows]),
            "internal_W": np.mean([r["internal_W"] for r in rows]),
            "switching_W": np.mean([r["switching_W"] for r in rows]),
        }
        for mn in ("lenet", "bert", "hubert", "gpt2"):
            avg[f"energy_inf_{mn}_uJ"] = np.mean([r.get(f"energy_inf_{mn}_uJ", 0) for r in rows])
        averaged.append(avg)
    # Sort by design order then dtype
    dt_order = [NumericMode.FP32, NumericMode.INT8, NumericMode.UINT8, NumericMode.FIXED8]
    def sort_key(r):
        di = _ENERGY_DESIGN_ORDER.index(r["design"]) if r["design"] in _ENERGY_DESIGN_ORDER else 99
        dti = dt_order.index(r["numeric_mode"]) if r["numeric_mode"] in dt_order else 99
        return (di, dti)
    averaged.sort(key=sort_key)
    return averaged


def _setup_ax(ax, ylabel, title):
    """Apply minimal ICCAD styling to an axis."""
    ax.set_ylabel(ylabel, fontsize=_FS["label"], fontweight="bold")
    ax.set_title(title, fontsize=_FS["title"], fontweight="bold", pad=10)
    ax.tick_params(labelsize=_FS["tick"])
    ax.grid(True, axis="y", alpha=0.3, lw=0.5, ls="--")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def plot_energy_per_multiply(energy_rows: List[Dict], out_dir: Path):
    """Grouped bar: avg energy/mul (pJ) — designs on x-axis, datatypes as groups."""
    avg = _avg_energy_rows(energy_rows)
    if not avg:
        return
    dtypes = list(dict.fromkeys(r["numeric_mode"] for r in avg))
    designs = list(dict.fromkeys(r["design"] for r in avg))
    dt_colors = {NumericMode.FP32: "#1565c0", NumericMode.INT8: "#2e7d32",
                 NumericMode.UINT8: "#e65100", NumericMode.FIXED8: "#6a1b9a"}

    fig, ax = plt.subplots(figsize=(7, 3.5))
    xs = np.arange(len(designs))
    bw = 0.8 / max(len(dtypes), 1)
    for k, dt in enumerate(dtypes):
        vals = []
        for d in designs:
            match = [r for r in avg if r["design"] == d and r["numeric_mode"] == dt]
            vals.append(match[0]["energy_per_mul_pJ"] if match else 0)
        offset = (k - (len(dtypes)-1)/2) * bw
        bars = ax.bar(xs + offset, vals, bw*0.92, color=dt_colors.get(dt, "#888"),
                      edgecolor="white", lw=0.5, label=dt.upper(), zorder=3)
        for bar, v in zip(bars, vals):
            if v > 0:
                ax.text(bar.get_x() + bar.get_width()/2, v + max(vals)*0.02,
                        f"{v:.2f}", ha="center", va="bottom", fontsize=_FS["annot"],
                        fontweight="bold", color="#333")
    ax.set_xticks(xs)
    ax.set_xticklabels([Design.label(d) for d in designs], fontsize=_FS["tick"],
                       rotation=25, ha="right")
    _setup_ax(ax, "Energy/Multiply (pJ)", "Energy per Multiply (avg. across levels)")
    ax.legend(fontsize=_FS["legend"], ncol=len(dtypes), loc="upper right",
              framealpha=0.9, edgecolor="#ddd")
    fig.tight_layout()
    _save_plot(fig, out_dir / "energy_per_multiply.png")


def plot_energy_per_inference(energy_rows: List[Dict], out_dir: Path):
    """Horizontal grouped bar: energy/inference for all 3 models, one figure."""
    avg = _avg_energy_rows(energy_rows)
    if not avg:
        return
    designs = list(dict.fromkeys(r["design"] for r in avg))
    # Use FP32 average for clean comparison; fall back to first available
    fp32 = {r["design"]: r for r in avg if r["numeric_mode"] == NumericMode.FP32}
    if not fp32:
        fp32 = {r["design"]: r for r in avg}
    designs = [d for d in designs if d in fp32]
    if not designs:
        return

    models = [("lenet", "LeNet-5"), ("bert", "BERT"), ("hubert", "HuBERT"), ("gpt2", "GPT-2")]
    fig, axes = plt.subplots(1, 4, figsize=(10, 3.5), sharey=True)

    for ax, (mn, mlbl) in zip(axes, models):
        vals = [fp32[d].get(f"energy_inf_{mn}_uJ", 0) for d in designs]
        colors = [_ECOLOR.get(d, "#888") for d in designs]
        ys = np.arange(len(designs))
        ax.barh(ys, vals, color=colors, edgecolor="white", lw=0.5, height=0.7, zorder=3)
        for y, v in zip(ys, vals):
            txt = f"{v:.1f}" if v < 1000 else f"{v/1000:.1f}k" if v < 1e6 else f"{v/1e6:.1f}M"
            ax.text(v + max(vals)*0.03, y, txt, va="center", fontsize=_FS["annot"],
                    fontweight="bold", color="#333")
        ax.set_yticks(ys)
        ax.set_yticklabels([Design.label(d) for d in designs], fontsize=_FS["tick"])
        ax.set_xlabel("Energy (µJ)", fontsize=_FS["label"])
        ax.set_title(mlbl, fontsize=_FS["title"], fontweight="bold")
        ax.set_xscale("log")
        ax.grid(True, axis="x", alpha=0.3, lw=0.5, ls="--")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.tick_params(labelsize=_FS["tick"])

    fig.suptitle("Energy per Inference (FP32, avg. across levels)",
                 fontsize=_FS["title"]+1, fontweight="bold", y=1.02)
    fig.tight_layout()
    _save_plot(fig, out_dir / "energy_per_inference.png")


def plot_power_breakdown(energy_rows: List[Dict], out_dir: Path):
    """Stacked bar: power breakdown (leakage/internal/switching) per design, FP32 avg."""
    avg = _avg_energy_rows(energy_rows)
    fp32 = [r for r in avg if r["numeric_mode"] == NumericMode.FP32]
    if not fp32:
        fp32 = avg
    designs = [r["design"] for r in fp32 if r["design"] in _ENERGY_DESIGN_ORDER]
    fp32_map = {r["design"]: r for r in fp32}
    designs = [d for d in _ENERGY_DESIGN_ORDER if d in fp32_map]
    if not designs:
        return

    fig, ax = plt.subplots(figsize=(7, 3.5))
    xs = np.arange(len(designs))
    leak = [fp32_map[d]["leakage_W"]*1e3 for d in designs]
    intr = [fp32_map[d]["internal_W"]*1e3 for d in designs]
    swit = [fp32_map[d]["switching_W"]*1e3 for d in designs]

    ax.bar(xs, leak, 0.6, color="#ef6c00", label="Leakage", edgecolor="white", lw=0.5, zorder=3)
    ax.bar(xs, intr, 0.6, bottom=leak, color="#1565c0", label="Internal", edgecolor="white", lw=0.5, zorder=3)
    bot2 = [l+i for l, i in zip(leak, intr)]
    ax.bar(xs, swit, 0.6, bottom=bot2, color="#2e7d32", label="Switching", edgecolor="white", lw=0.5, zorder=3)
    totals = [l+i+s for l, i, s in zip(leak, intr, swit)]
    for x, t in zip(xs, totals):
        ax.text(x, t + max(totals)*0.02, f"{t:.2f}", ha="center", va="bottom",
                fontsize=_FS["annot"], fontweight="bold", color="#333")

    ax.set_xticks(xs)
    ax.set_xticklabels([Design.label(d) for d in designs], fontsize=_FS["tick"],
                       rotation=25, ha="right")
    _setup_ax(ax, "Power (mW)", "Power Breakdown (FP32, avg. across levels)")
    ax.legend(fontsize=_FS["legend"], ncol=3, loc="upper right", framealpha=0.9, edgecolor="#ddd")
    fig.tight_layout()
    _save_plot(fig, out_dir / "power_breakdown.png")


def plot_energy_heatmap(energy_rows: List[Dict], out_dir: Path):
    """Heatmap: energy/mul across designs × datatypes — compact overview."""
    avg = _avg_energy_rows(energy_rows)
    if not avg:
        return
    dtypes = [NumericMode.FP32, NumericMode.INT8, NumericMode.UINT8, NumericMode.FIXED8]
    dtypes = [dt for dt in dtypes if any(r["numeric_mode"] == dt for r in avg)]
    designs = [d for d in _ENERGY_DESIGN_ORDER if any(r["design"] == d for r in avg)]
    if not designs or not dtypes:
        return

    matrix = np.zeros((len(designs), len(dtypes)))
    for i, d in enumerate(designs):
        for j, dt in enumerate(dtypes):
            match = [r for r in avg if r["design"] == d and r["numeric_mode"] == dt]
            matrix[i, j] = match[0]["energy_per_mul_pJ"] if match else np.nan

    fig, ax = plt.subplots(figsize=(5, 4))
    im = ax.imshow(matrix, cmap="YlOrRd", aspect="auto")
    ax.set_xticks(np.arange(len(dtypes)))
    ax.set_xticklabels([dt.upper() for dt in dtypes], fontsize=_FS["tick"])
    ax.set_yticks(np.arange(len(designs)))
    ax.set_yticklabels([Design.label(d) for d in designs], fontsize=_FS["tick"])
    # Annotate cells
    for i in range(len(designs)):
        for j in range(len(dtypes)):
            v = matrix[i, j]
            if not np.isnan(v):
                color = "white" if v > np.nanmax(matrix)*0.6 else "black"
                ax.text(j, i, f"{v:.2f}", ha="center", va="center",
                        fontsize=_FS["annot"]+1, fontweight="bold", color=color)
    cb = fig.colorbar(im, ax=ax, shrink=0.85, pad=0.02)
    cb.set_label("Energy/Multiply (pJ)", fontsize=_FS["label"])
    cb.ax.tick_params(labelsize=_FS["tick"])
    ax.set_title("Energy/Multiply Heatmap\n(avg. across levels)", fontsize=_FS["title"], fontweight="bold")
    fig.tight_layout()
    _save_plot(fig, out_dir / "energy_heatmap.png")


def export_summary_csv(energy_rows: List[Dict], out_path: Path):
    """Write a single comprehensive summary CSV with averaged metrics for all apps."""
    avg = _avg_energy_rows(energy_rows)
    if not avg:
        return
    fieldnames = [
        "Design", "DataType", "Num_Levels_Averaged",
        "Avg_Power_mW", "Avg_Freq_GHz", "Avg_Energy_per_Mul_pJ",
        "LeNet_Energy_Inf_uJ", "BERT_Energy_Inf_uJ", "HuBERT_Energy_Inf_uJ",
        "GPT2_Muls", "GPT2_Energy_Inf_uJ",
        "Leakage_mW", "Internal_mW", "Switching_mW",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in avg:
            w.writerow({
                "Design": r["design_label"],
                "DataType": r["numeric_mode"].upper(),
                "Num_Levels_Averaged": r["n_levels"],
                "Avg_Power_mW": f"{r['total_power_mW']:.4f}",
                "Avg_Freq_GHz": f"{r['op_freq_ghz']:.4f}",
                "Avg_Energy_per_Mul_pJ": f"{r['energy_per_mul_pJ']:.4f}",
                "LeNet_Energy_Inf_uJ": f"{r.get('energy_inf_lenet_uJ', 0):.4f}",
                "BERT_Energy_Inf_uJ": f"{r.get('energy_inf_bert_uJ', 0):.4f}",
                "HuBERT_Energy_Inf_uJ": f"{r.get('energy_inf_hubert_uJ', 0):.4f}",
                "GPT2_Energy_Inf_uJ": f"{r.get('energy_inf_gpt2_uJ', 0):.4f}",
                "GPT2_Muls": r.get("muls_gpt2", 0),
                "GPT2_Energy_Inf_uJ": f"{r.get('energy_inf_gpt2_uJ', 0):.4f}",
                "Leakage_mW": f"{r['leakage_W']*1e3:.4f}",
                "Internal_mW": f"{r['internal_W']*1e3:.4f}",
                "Switching_mW": f"{r['switching_W']*1e3:.4f}",
            })
    print(f"[CSV] Summary → {out_path}")


def run_and_plot_energy(reports_root: Path, designs: List[str],
                        numeric_modes: List[str], out_dir: Path):
    """Top-level entry: run energy analysis, export CSVs, generate all plots."""
    print(f"\n{'='*60}")
    print(f"  ENERGY ANALYSIS — Parsing Genus opt reports")
    print(f"{'='*60}")

    energy_rows = run_energy_analysis(reports_root, designs, numeric_modes)
    if not energy_rows:
        print("[WARN] No Genus reports found — skipping energy analysis.")
        return []

    print(f"  Parsed {len(energy_rows)} design×dtype×level combinations")

    # Print summary table (Level 0 only for console)
    print(f"\n{'─'*100}")
    print(f"  {'Design':<14} {'DataType':<8} {'Lv':<3} {'Power(mW)':<12} "
          f"{'Freq(GHz)':<10} {'E/mul(pJ)':<12} "
          f"{'E/inf LeNet(µJ)':<18} {'E/inf BERT(µJ)':<18}")
    print(f"{'─'*100}")
    for r in energy_rows:
        if r["level"] == 0:
            print(f"  {r['design_label']:<14} {r['numeric_mode']:<8} {r['level']:<3} "
                  f"{r['total_power_mW']:<12.4f} "
                  f"{r['op_freq_ghz']:<10.4f} {r['energy_per_mul_pJ']:<12.4f} "
                  f"{r.get('energy_inf_lenet_uJ', 0):<18.4f} "
                  f"{r.get('energy_inf_bert_uJ', 0):<18.4f}")
    print(f"{'─'*100}")

    # Export detailed CSV (all levels)
    csv_path = out_dir / "energy_comparison.csv"
    export_energy_csv(energy_rows, csv_path)

    # Export summary CSV (averaged across levels)
    summary_csv = out_dir / "energy_summary.csv"
    export_summary_csv(energy_rows, summary_csv)

    # Generate plots
    energy_plots_dir = out_dir / "energy_plots"
    energy_plots_dir.mkdir(parents=True, exist_ok=True)
    plot_energy_per_multiply(energy_rows, energy_plots_dir)
    plot_energy_per_inference(energy_rows, energy_plots_dir)
    plot_power_breakdown(energy_rows, energy_plots_dir)
    plot_energy_heatmap(energy_rows, energy_plots_dir)

    print(f"\n  Energy analysis complete. Outputs:")
    print(f"    {csv_path}")
    print(f"    {summary_csv}")
    print(f"    {energy_plots_dir}/*.png")
    return energy_rows


# ============================================================================
# CSV helpers
# ============================================================================

def write_csv(path: Path, rows: List[Dict], fieldnames: Sequence[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader(); w.writerows(rows)


def maybe_limit_loader(loader: DataLoader, max_samples: Optional[int]) -> DataLoader:
    if not max_samples:
        return loader
    dataset = loader.dataset
    if len(dataset) <= max_samples:
        return loader
    subset = torch.utils.data.Subset(dataset, range(max_samples))
    return DataLoader(
        subset,
        batch_size=loader.batch_size,
        shuffle=False,
        num_workers=getattr(loader, "num_workers", 0),
        pin_memory=getattr(loader, "pin_memory", False),
    )


# ============================================================================
# Core search engine
# ============================================================================

def run_layer_region_search(model_name, base_model, loader, device,
                            base_acc, eval_fn, args) -> Dict[str, List[Dict]]:
    targets  = collect_linear_targets(base_model)
    nl       = len(targets)
    root, plots = model_dirs(args.out_dir, model_name)
    workers  = search_workers_for_args(args)
    by_design: Dict[str, List[Dict]] = {}

    for design in args.designs:
        _, max_lv = design_to_mode(design)
        level     = max_lv if args.level < 0 else min(args.level, max_lv)
        d_results: List[Dict] = []; feasible: List[Dict] = []

        for nm in args.numeric_modes:
            cache: Dict = {}; lock = Lock()
            budget  = max(4, int(args.search_max_evals))
            max_sec = max(0.0, float(args.search_max_seconds))
            state   = {"n": 0, "t0": time.perf_counter()}

            def eval_fn_cached(genes: torch.Tensor) -> Tuple[float, float]:
                key = tuple(int(v) for v in genes.tolist())
                with lock:
                    if key in cache: return cache[key]
                    elapsed = time.perf_counter()-state["t0"]
                    if state["n"] >= budget or (max_sec > 0 and elapsed >= max_sec):
                        return (0.0, float("inf"))
                    state["n"] += 1
                    lb, rl = decode_candidate(genes, nl, design)
                m = build_model_clone(base_model, device)
                apply_config(collect_linear_targets(m), lb, design, level, nm, rl=rl)
                result = eval_fn(m, loader, device, desc="", show_progress=False)
                
                # Explicitly clean up memory
                del m
                import gc
                gc.collect()
                if str(device) == "cuda" or (hasattr(device, "type") and device.type == "cuda"):
                    torch.cuda.empty_cache()
                    
                with lock:
                    cache.setdefault(key, result)
                return cache[key]

            si    = sample_layer_indices(nl, min(max(1, args.search_layer_budget), nl))
            seeds = build_seed_population(nl, design, level, layer_indices=si,
                                          max_candidates=max(4, min(budget, args.nsga_pop+len(si)+8)))
            sens_rows: List[Dict] = []
            for seed in [s for s in seeds if int(s[:nl].sum())==1][:len(si)]:
                lb, rl = decode_candidate(seed, nl, design)
                if int(lb.sum()) != 1: continue
                a, lat = eval_fn_cached(seed)
                active = genes_to_layers(lb.tolist(), targets)
                if not active: continue
                sens_rows.append({"layer": active[0], "acc": a, "latency": lat,
                                  "accuracy_drop": base_acc-a,
                                  "region_levels": ",".join(map(str, rl or []))})

            gene_bounds = [1]*nl + ([2]*4 if design == Design.RTL_PROP2 else [])
            search_status = {}
            pop = run_nsga(gene_bounds, eval_fn_cached,
                           min(search_space_size(gene_bounds), max(args.nsga_pop, len(seeds))),
                           args.nsga_generations, mut_prob=args.nsga_mutation,
                           initial_population=seeds, workers=workers,
                           patience=args.nsga_patience,
                           accuracy_tol=args.nsga_accuracy_tol,
                           latency_rtol=args.nsga_latency_rtol,
                           status=search_status)
            (root / f"{sanitize(design)}_{nm}_search_status.json").write_text(
                json.dumps(search_status, indent=2) + "\n")

            plot_nsga_pareto(model_name, design, nm, base_acc, pop, plots)
            sens_rows.sort(key=lambda r: r["accuracy_drop"])
            plot_layer_sensitivity(model_name, design, nm, base_acc, sens_rows, plots)

            feasible_entries: List[Dict] = []
            for ind in [p for p in pop if p.rank == 0]:
                lb, rl = decode_candidate(ind.genes, nl, design)
                layers = genes_to_layers(lb.tolist(), targets)
                hw_ns, hw_tp = hw_nums(design)
                entry = {
                    "acc":       ind.acc,
                    "latency":   ind.latency,
                    "throughput":latency_to_throughput(ind.latency),
                    "hw_latency":  hw_ns,
                    "hw_throughput": hw_tp,
                    "genes":     ind.genes.tolist(),
                    "numeric_mode": nm,
                    "layers":    ", ".join(layers) if layers else "none",
                    "region_levels": list(rl) if rl else [],
                    "region_summary": (", ".join(f"{n}=L{v}" for n,v in zip(REGION_NAMES,rl))
                                       if rl else "-"),
                }
                if base_acc - ind.acc <= 0.01:
                    feasible_entries.append(entry); feasible.append(entry)
                d_results.append(entry)

            plot_config_scatter(model_name, design, nm, base_acc, feasible_entries, plots)
            if design == Design.RTL_PROP2:
                plot_region_heatmap(model_name, nm, feasible_entries, base_acc, plots)

            write_csv(root / f"{sanitize(design)}_{nm}_sensitivity.csv", sens_rows,
                      ["layer","acc","latency","accuracy_drop","region_levels"])
            write_csv(root / f"{sanitize(design)}_{nm}_pareto.csv",
                      [{"acc":e["acc"],"latency":e["latency"],"throughput":e["throughput"],
                        "layers":e["layers"],"region_summary":e["region_summary"]}
                       for e in d_results if e["numeric_mode"]==nm],
                      ["acc","latency","throughput","layers","region_summary"])

        by_design[design] = sorted(feasible,
                                   key=lambda e: (-e["acc"], e["latency"], layer_count(e)))

    return by_design


# ============================================================================
# Model runners
# ============================================================================

def run_bert(args, results):
    device    = args.device
    bert_name = "google/bert_uncased_L-6_H-128_A-2"
    print("\n" + "="*60); print("  BERT  on  SST-2"); print("="*60)

    try:
        loader = get_sst2(batch_size=args.batch_size, max_samples=args.max_samples)
    except RuntimeError:
        try:
            tok = AutoTokenizer.from_pretrained(bert_name, local_files_only=True)
        except Exception:
            raise RuntimeError("BERT tokenizer not cached. Unset HF_HUB_OFFLINE or pre-download.")
        loader = get_sst2(tok, batch_size=args.batch_size, max_samples=args.max_samples)

    try:
        model = AutoModelForSequenceClassification.from_pretrained(
            bert_name, num_labels=2, local_files_only=True, use_safetensors=False)
    except Exception:
        model = build_local_bert_model(num_labels=2)

    model.load_state_dict(torch.load(PATH_BERT_WEIGHTS, map_location="cpu"))
    model.to(device)

    print(f"[BERT] Evaluating baseline on {device} ...")
    base_acc, base_lat = eval_bert(model, loader, device,
                                   desc="BERT baseline", show_progress=args.show_progress)
    results["bert"]["baseline"] = {
        "acc": base_acc, "latency": base_lat,
        "throughput": latency_to_throughput(base_lat)}
    print(f"[BERT] Baseline → acc={base_acc*100:.2f}%  lat={base_lat*1000:.3f} ms")

    results["bert"].update(
        run_layer_region_search("bert", model, loader, device, base_acc, eval_bert, args))

    root, plots = model_dirs(args.out_dir, "bert")
    dump_model_results("bert", results["bert"], root)
    plot_model_summary("bert", results["bert"], plots)
    print_model_summary("bert", results["bert"])



# ─────────────────────────────────────────────────────────────
# Dataset configuration (mirrors training script) for GPT-2
# ─────────────────────────────────────────────────────────────
DATASET_CONFIG = {
    "sst2": {
        "task": "glue", "subset": "sst2", "num_classes": 2,
        "text_cols": ["sentence"], "label_col": "label",
        "metric": "accuracy", "regression": False,
    }
}

class GPT2TextDataset(torch.utils.data.Dataset):
    def __init__(self, texts, labels, tokenizer, max_length=256, regression=False):
        self.texts = texts
        self.labels = labels
        self.tokenizer = tokenizer
        self.max_length = max_length
        self.regression = regression

    def __len__(self):
        return len(self.texts)

    def __getitem__(self, idx):
        text = str(self.texts[idx])
        label = self.labels[idx]
        enc = self.tokenizer(
            text,
            truncation=True,
            padding="max_length",
            max_length=self.max_length,
            return_tensors="pt",
        )
        if self.regression:
            label_tensor = torch.tensor(label, dtype=torch.float32)
        else:
            label_tensor = torch.tensor(int(label), dtype=torch.long)
        return {
            "input_ids": enc["input_ids"].squeeze(0),
            "attention_mask": enc["attention_mask"].squeeze(0),
            "label": label_tensor,
        }

def load_val_dataset(name: str, tokenizer, max_length: int = 256) -> tuple:
    config = DATASET_CONFIG[name]
    ds = load_dataset("glue", config["subset"])

    def get_text(example):
        if len(config["text_cols"]) == 1:
            return str(example[config["text_cols"][0]])
        return f"{example[config['text_cols'][0]]} [SEP] {example[config['text_cols'][1]]}"

    val_split = ds["validation"]

    val_texts = [get_text(ex) for ex in val_split]
    val_labels = [ex[config["label_col"]] for ex in val_split]

    val_data = [(t, l) for t, l in zip(val_texts, val_labels) if l != -1]
    val_texts, val_labels = zip(*val_data) if val_data else ([], [])

    dataset = GPT2TextDataset(val_texts, val_labels, tokenizer, max_length, config["regression"])
    return dataset, config

def load_gpt2_model_from_checkpoint(checkpoint_dir: Path):
    meta_path = checkpoint_dir / "metadata.json"
    if meta_path.exists():
        import json
        with meta_path.open() as f:
            metadata = json.load(f)
    else:
        metadata = {}

    model_name = metadata.get("model_name", "gpt2")
    num_classes = metadata.get("num_classes", 2)
    is_regression = metadata.get("is_regression", False)
    use_lora = metadata.get("use_lora", True)

    tokenizer = AutoTokenizer.from_pretrained(str(checkpoint_dir))
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    config = AutoConfig.from_pretrained(model_name)
    config._attn_implementation = "eager"
    config.num_labels = 1 if is_regression else num_classes
    config.problem_type = "regression" if is_regression else "single_label_classification"
    config.pad_token_id = tokenizer.pad_token_id

    if use_lora:
        base_model = AutoModelForSequenceClassification.from_pretrained(
            model_name, config=config, ignore_mismatched_sizes=True
        )
        base_model.config.pad_token_id = tokenizer.pad_token_id
        model = PeftModel.from_pretrained(base_model, str(checkpoint_dir))
        model = model.merge_and_unload()
    else:
        model = AutoModelForSequenceClassification.from_pretrained(
            str(checkpoint_dir), config=config, ignore_mismatched_sizes=True
        )
        model.config.pad_token_id = tokenizer.pad_token_id

    return model.eval(), tokenizer, metadata

def run_gpt2(args, results):
    device = args.device
    print("\n" + "="*60); print("  GPT-2  on  SST-2"); print("="*60)

    print(f"[GPT-2] Loading base model and LoRA adapter...")
    model, tokenizer, metadata = load_gpt2_model_from_checkpoint(PATH_GPT2_WEIGHTS)
    model.float().to(device)

    print(f"[GPT-2] Loading SST-2 validation dataset...")
    test_ds, config = load_val_dataset("sst2", tokenizer, max_length=256)
    
    if args.max_samples:
        test_ds = torch.utils.data.Subset(test_ds, range(min(args.max_samples, len(test_ds))))
        
    loader = DataLoader(test_ds, batch_size=args.batch_size, shuffle=False)

    print(f"[GPT-2] Evaluating baseline on {device} ...")
    base_acc, base_lat = eval_bert(model, loader, device,
                                   desc="GPT-2 baseline", show_progress=args.show_progress)
    results["gpt2"]["baseline"] = {
        "acc": base_acc, "latency": base_lat,
        "throughput": latency_to_throughput(base_lat),
        "dtype": "float32", "dataset": "glue/sst2",
        "split": "validation", "samples": len(test_ds),
        "checkpoint": str(PATH_GPT2_WEIGHTS), "device": str(device)}
    print(f"[GPT-2] Baseline → acc={base_acc*100:.2f}%  lat={base_lat*1000:.3f} ms")

    # Persist the exact reference before any potentially long approximate run.
    root, plots = model_dirs(args.out_dir, "gpt2")
    dump_model_results("gpt2", results["gpt2"], root)

    results["gpt2"].update(
        run_layer_region_search("gpt2", model, loader, device, base_acc, eval_bert, args))

    root, plots = model_dirs(args.out_dir, "gpt2")
    dump_model_results("gpt2", results["gpt2"], root)
    plot_model_summary("gpt2", results["gpt2"], plots)
    print_model_summary("gpt2", results["gpt2"])


def run_hubert(args, results):
    device = args.device
    print("\n" + "="*60); print("  HuBERT  on  PTB-XL ECG"); print("="*60)

    batch_size = max(1, int(args.batch_size))
    loader = maybe_limit_loader(
        get_ptbxl_loader(str(PATH_PTBXL_DIR), batch_size=batch_size),
        args.max_samples,
    )

    try:
        model = HuBERTECGClassifier()
    except Exception:
        model = build_local_hubert_classifier(num_classes=5, dropout=0.0)

    state = torch.load(PATH_HUBERT_WEIGHTS, map_location="cpu")
    if isinstance(state, dict) and "model_state" in state:
        state = state["model_state"]
    load_hubert_flexible(model, state)
    model.to(device)

    print(f"[HuBERT] Evaluating baseline on {device} ...")
    try:
        base_acc, base_lat = eval_hubert_safe(
            model, loader, device, desc="HuBERT baseline",
            show_progress=args.show_progress)
    except RuntimeError as exc:
        msg = str(exc).lower()
        if "out of memory" not in msg or batch_size == 1:
            raise
        if str(device).startswith("cuda"):
            torch.cuda.empty_cache()
        batch_size = max(1, batch_size // 2)
        print(f"[HuBERT] Retrying with smaller batch_size={batch_size} after OOM.")
        loader = maybe_limit_loader(
            get_ptbxl_loader(str(PATH_PTBXL_DIR), batch_size=batch_size),
            args.max_samples,
        )
        base_acc, base_lat = eval_hubert_safe(
            model, loader, device, desc="HuBERT baseline",
            show_progress=args.show_progress)
    results["hubert"]["baseline"] = {
        "acc": base_acc, "latency": base_lat,
        "throughput": latency_to_throughput(base_lat)}
    print(f"[HuBERT] Baseline → acc={base_acc*100:.2f}%  lat={base_lat*1000:.3f} ms")

    results["hubert"].update(
        run_layer_region_search("hubert", model, loader, device,
                                base_acc, eval_hubert_safe, args))

    root, plots = model_dirs(args.out_dir, "hubert")
    dump_model_results("hubert", results["hubert"], root)
    plot_model_summary("hubert", results["hubert"], plots)
    print_model_summary("hubert", results["hubert"])


def run_lenet(args, results):
    from torchvision import datasets, transforms

    device = args.device
    print("\n" + "="*60); print("  LeNet-5  on  MNIST"); print("="*60)

    tf    = transforms.Compose([transforms.ToTensor(),
                                 transforms.Normalize((0.1307,),(0.3081,))])
    mnist = datasets.MNIST(root=str(PATH_MNIST_ROOT), train=False, download=False, transform=tf)
    mnist = torch.utils.data.Subset(mnist, range(6000, 10000))
    if args.max_samples:
        mnist = torch.utils.data.Subset(mnist, range(min(args.max_samples, len(mnist))))
    loader = DataLoader(mnist, batch_size=args.batch_size, shuffle=False)

    base = LeNet5(); load_lenet_weights(base, str(PATH_LENET_WEIGHTS)); base.to(device)
    print(f"[LeNet] Evaluating baseline on {device} ...")
    base_acc, base_lat = eval_lenet(base, loader, device,
                                    desc="LeNet baseline",
                                    show_progress=args.show_progress)
    results["lenet"]["baseline"] = {
        "acc": base_acc, "latency": base_lat,
        "throughput": latency_to_throughput(base_lat)}
    print(f"[LeNet] Baseline → acc={base_acc*100:.2f}%  lat={base_lat*1000:.3f} ms")

    root, plots = model_dirs(args.out_dir, "lenet")

    for design in args.designs:
        _, ml = design_to_mode(design); level = ml if args.level < 0 else min(args.level, ml)
        d_results = []
        for nm in args.numeric_modes:
            m = LeNet5(); load_lenet_weights(m, str(PATH_LENET_WEIGHTS))
            m = patch_lenet(m, design, level, nm); m.to(device)
            acc, lat = eval_lenet(m, loader, device,
                                  desc=f"LeNet {Design.label(design)}/{nm}",
                                  show_progress=args.show_progress)
            hw_ns, hw_tp = hw_nums(design)
            entry = {"acc": acc, "latency": lat,
                     "throughput": latency_to_throughput(lat),
                     "hw_latency": hw_ns, "hw_throughput": hw_tp,
                     "genes": "all", "numeric_mode": nm,
                     "layers": "conv1,conv2,conv3,fc1,fc2,fc3"}
            d_results.append(entry)
            print(f"[LeNet] {Design.label(design)}/{nm} → "
                  f"acc={acc*100:.2f}%  lat={lat*1000:.3f} ms")
        results["lenet"][design] = d_results

    plot_lenet_design_mode(results["lenet"], base_acc, plots)
    dump_model_results("lenet", results["lenet"], root)
    plot_model_summary("lenet", results["lenet"], plots)
    print_model_summary("lenet", results["lenet"])


# ============================================================================
# Final comprehensive summary CSV  (all models × all designs × all dtypes)
# ============================================================================

def export_accuracy_summary_csv(results: Dict, out_dir: Path):
    """Write an accuracy summary matrix: rows=(Design, DataType), cols=(Models)"""
    models = [m for m in results if "baseline" in results[m]]
    if not models: return

    # Collect all unique (design, dtype) combinations
    combinations = set()
    for m in models:
        for design, entries in results[m].items():
            if design == "baseline":
                combinations.add(("Baseline", "FP32"))
                continue
            if not isinstance(entries, list): continue
            for e in entries:
                combinations.add((design, e.get("numeric_mode", "fp32")))
    
    # Sort combinations: Baseline first, then by design, then dtype
    combinations = sorted(list(combinations), key=lambda x: (x[0] != "Baseline", x[0], x[1]))

    fieldnames = ["Design", "DataType"] + [f"{m.upper()}_Acc(%)" for m in models]
    rows = []
    
    for design, dtype in combinations:
        label = design if design == "Baseline" else Design.label(design)
        row = {"Design": label, "DataType": dtype.upper()}
        for m in models:
            if design == "Baseline":
                acc = results[m]["baseline"]["acc"] * 100
                row[f"{m.upper()}_Acc(%)"] = f"{acc:.2f}"
            else:
                entries = [e for e in results[m].get(design, []) if e.get("numeric_mode", "fp32") == dtype]
                if entries:
                    acc = max(e["acc"] * 100 for e in entries)
                    row[f"{m.upper()}_Acc(%)"] = f"{acc:.2f}"
                else:
                    row[f"{m.upper()}_Acc(%)"] = "-"
        rows.append(row)

    csv_path = out_dir / "accuracy_summary.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"[CSV] Accuracy Summary → {csv_path}")

def export_final_summary_csv(results: Dict, out_dir: Path):
    """Write a single CSV combining inference results from all applications."""
    fieldnames = [
        "Model", "Design", "DataType", "Accuracy_%", "Accuracy_Drop_pp",
        "Latency_ms", "Throughput_samples_s",
        "HW_Latency_ns", "HW_Throughput_op_cyc", "Layers_Used",
    ]
    rows = []
    for model_name, data in results.items():
        if not isinstance(data, dict) or "baseline" not in data:
            continue
        bl_acc = data["baseline"]["acc"]
        for design, entries in data.items():
            if design == "baseline":
                rows.append({
                    "Model": model_name.upper(),
                    "Design": "Baseline (Exact)",
                    "DataType": "FP32",
                    "Accuracy_%": f"{bl_acc*100:.2f}",
                    "Accuracy_Drop_pp": "0.00",
                    "Latency_ms": f"{data['baseline']['latency']*1000:.3f}",
                    "Throughput_samples_s": f"{data['baseline']['throughput']:.2f}",
                    "HW_Latency_ns": "-",
                    "HW_Throughput_op_cyc": "-",
                    "Layers_Used": "-",
                })
                continue
            if not isinstance(entries, list):
                continue
            hl, ht = hw_display(design)
            for e in entries:
                drop = (bl_acc - e["acc"]) * 100
                rows.append({
                    "Model": model_name.upper(),
                    "Design": Design.label(design),
                    "DataType": e.get("numeric_mode", "fp32").upper(),
                    "Accuracy_%": f"{e['acc']*100:.2f}",
                    "Accuracy_Drop_pp": f"{drop:.2f}",
                    "Latency_ms": f"{e['latency']*1000:.3f}",
                    "Throughput_samples_s": f"{e['throughput']:.2f}",
                    "HW_Latency_ns": hl,
                    "HW_Throughput_op_cyc": ht,
                    "Layers_Used": e.get("layers", "-"),
                })
    if not rows:
        return
    csv_path = out_dir / "final_summary.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"[CSV] Final summary → {csv_path}")


# ============================================================================
# CLI
# ============================================================================

def main():
    p = argparse.ArgumentParser(description="Multiplier benchmark (BERT / HuBERT / LeNet)")
    p.add_argument("--models",   nargs="+", default=["lenet","bert","hubert","gpt2"],
                   choices=["bert","hubert","lenet","gpt2"])
    p.add_argument("--designs",  nargs="+", default=Design.all(), choices=Design.all())
    p.add_argument("--device", default="cuda",
                   help="CUDA device for reference and approximate evaluations (e.g. cuda:0); no CPU fallback")
    p.add_argument("--baseline_only", action="store_true",
                   help="Evaluate only the unmodified FP32 model reference; skip approximate search and hardware energy analysis")
    p.add_argument("--batch_size",       type=int,   default=8)
    p.add_argument("--max_samples",      type=int,   default=None)
    p.add_argument("--level",            type=int,   default=-1,
                   help="Approximation level (-1 = max per design)")
    p.add_argument("--nsga_pop",         type=int,   default=2)
    p.add_argument("--nsga_generations", type=int,   default=1)
    p.add_argument("--nsga_mutation",    type=float, default=0.08)
    p.add_argument("--nsga_patience", type=int, default=5,
                   help="Stop a search after this many stagnant Pareto generations; 0 disables")
    p.add_argument("--nsga_accuracy_tol", type=float, default=1e-4,
                   help="Accuracy tolerance for saturation, in fractional accuracy units")
    p.add_argument("--nsga_latency_rtol", type=float, default=0.01,
                   help="Relative timing tolerance for saturation")
    p.add_argument("--search_workers",   type=int,   default=None)
    p.add_argument("--search_max_evals", type=int,   default=24)
    p.add_argument("--search_max_seconds", type=float, default=120.0)
    p.add_argument("--search_layer_budget", type=int, default=12)
    p.add_argument("--hide_progress", action="store_true",
                   help="Suppress tqdm progress bars (default: shown for all models)")
    p.add_argument("--numeric_modes", nargs="+", default=["fp32", "fp8"],
                   choices=NumericMode.all())
    p.add_argument("--out_dir", type=Path, default=Path("results"))
    p.add_argument("--reports_root", type=Path, default=None,
                   help="Root directory containing Genus synthesis reports")
    args = p.parse_args()
    if not str(args.device).startswith("cuda"):
        p.error("All reference and approximate evaluations require --device cuda or cuda:N")
    if not torch.cuda.is_available():
        p.error("CUDA is unavailable. Fix the GPU driver/PyTorch CUDA setup; CPU fallback is disabled.")
    if args.nsga_patience < 0 or args.nsga_accuracy_tol < 0 or args.nsga_latency_rtol < 0:
        p.error("NSGA-II patience and tolerances must be nonnegative")
    requested_device = torch.device(args.device)
    if requested_device.index is not None:
        torch.cuda.set_device(requested_device)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    # Progress bars ON by default — pass --hide_progress to suppress
    args.show_progress = not args.hide_progress
    if args.baseline_only:
        args.designs = []

    args.out_dir.mkdir(parents=True, exist_ok=True)
    results: Dict[str, Dict] = {m: {} for m in args.models}

    for model_name in args.models:
        try:
            if   model_name == "lenet":   run_lenet(args, results)
            elif model_name == "bert":    run_bert(args, results)
            elif model_name == "hubert":  run_hubert(args, results)
            elif model_name == "gpt2":    run_gpt2(args, results)
        except Exception as e:
            import traceback
            print(f"\n[WARN] {model_name} failed: {e}")
            traceback.print_exc()

    reports_root = resolve_reports_root(args.reports_root)

    # Combined JSON at root
    combined = args.out_dir / "multiplier_results.json"
    with open(combined, "w") as f:
        json.dump(make_json_safe(results), f, indent=2)
    print(f"\n[JSON] Combined results → {combined}")

    if args.baseline_only:
        export_accuracy_summary_csv(results, args.out_dir)
        if any("baseline" not in results[m] for m in args.models):
            raise RuntimeError("At least one requested FP32 reference evaluation failed")
        print("Exact FP32 reference evaluation complete.")
        return

    # Cross-model comparison
    plot_all_models_comparison(results, args.out_dir)
    plot_combined_accuracy_by_mode(results, args.out_dir)
    plot_nsga2_summary_image(args.out_dir)

    # Energy Analysis
    energy_rows = run_and_plot_energy(reports_root, args.designs, args.numeric_modes, args.out_dir)
    export_paper_artifacts(results, energy_rows, args.out_dir, reports_root)

    print(f"\n{'='*60}")
    print(f"  ALL DONE  —  Results saved under:  {args.out_dir}/")
    print(f"{'='*60}")
    print("  Folder structure:")
    # Final comprehensive summary CSV across all applications
    export_final_summary_csv(results, args.out_dir)
    export_accuracy_summary_csv(results, args.out_dir)

    for m in args.models:
        print(f"    {args.out_dir}/{m}/results.json")
        print(f"    {args.out_dir}/{m}/plots/*.png")
    print(f"    {args.out_dir}/all_models_comparison.png")
    print(f"    {args.out_dir}/nsga2_workflow_summary.png")
    print(f"    {args.out_dir}/multiplier_results.json")
    print(f"    {args.out_dir}/energy_comparison.csv")
    print(f"    {args.out_dir}/energy_summary.csv")
    print(f"    {args.out_dir}/accuracy_summary.csv")
    print(f"    {args.out_dir}/final_summary.csv")
    print(f"    {args.out_dir}/paper/paper_summary.json")
    print(f"    {args.out_dir}/paper/paper_energy_table.tex")
    print(f"    {args.out_dir}/paper/paper_explanation.tex")
    print(f"    {args.out_dir}/energy_plots/*.png")


if __name__ == "__main__":
    main()
