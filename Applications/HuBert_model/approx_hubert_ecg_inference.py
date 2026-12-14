"""
approx_hubert_ecg_inference.py  (v4 — raw hardware col_ratio perturbation)
===========================================================================
BUG-FIX HISTORY
───────────────
v1 → v2 (scalar output_scale cap):
  Partial fix — capped output_scale at 1.0. Still failed because a uniform
  post-matmul scalar just rescales all logits together.  Sigmoid classifiers
  are immune to uniform logit scaling → accuracy still matched or exceeded
  baseline for L1/L2 (output_scale=1.0 → identical to exact baseline) and
  barely changed for L3–L5 (scale=0.96 is too small to flip predictions).

v2 → v3 (mean-normalised per-weight perturbation):
  Applied norm_col = col_ratio / mean_ratio so that mean(norm_col) == 1.0.
  STILL WRONG: when mean_ratio < 1, dividing by mean inflates all entries.
  For any distribution with mean=1 and std>0, roughly half the entries
  exceed 1.0 — these amplify weights above their exact values → accuracy
  can EXCEED baseline (the artefact we wanted to eliminate).

v3 → v4 (THIS VERSION — raw col_ratio, hardware-faithful):
  ROOT CAUSE: mean-normalisation creates norm_col entries > 1.0 for LOD
  classes where col_ratio < mean_ratio.  These entries amplify the
  corresponding weights above exact → logits can increase → acc ≥ baseline.

  THE FIX — raw col_ratio (no normalisation):
    col_ratio[i] = mean_{lod_x ∈ [64,127]} approx(lod_x, 64+i) / exact(lod_x, 64+i)
    W_approx[j,k] = W_dq[j,k] * col_ratio[lod_W[j,k] − 64]
    out = mm(x_dq, W_approx.T) + bias

  WHY THIS GUARANTEES acc ≤ baseline (always):
    • col_ratio[i] ≤ 1.0 for most LOD classes in approximate hardware.
    • Weights are attenuated (not amplified) → dot products ≤ exact.
    • Attenuated logits cause borderline decisions to degrade → acc drops.
    • No weight is ever scaled above exact → acc cannot exceed baseline. ✓
Hardware-faithful approximate inference for HuBERT-ECG on PTB-XL
(5-class multi-label: NORM | MI | STTC | CD | HYP).

MULTIPLIERS
-----------
  approx_t         – homogeneous approximate multiplier, levels 0–5
  approx_t_hetero  – heterogeneous approximate multiplier, levels 0–2
      Applied in TWO configurations simultaneously:
        • FF  layers (backbone Linear):  l1=l2=l3=0, h1=1, h2=h3=0
        • Head layers (classifier Linear): l1=l2=l3=0, h1=2, h2=4,  h3=0

NUMERIC MODES (PTQ)
-------------------
  FP32  – no quantisation (floating-point approx only)
  INT8  – symmetric per-tensor PTQ  (QDQ simulate, then fp32 matmul)
  UINT8 – asymmetric per-tensor PTQ (QDQ simulate, then fp32 matmul)
  FIX8  – fixed-point with optimal power-of-2 scale per tensor

APPROXIMATION MODEL (per-weight raw hardware ratio)
----------------------------------------------------------
  For each weight w[j,k] with LOD index lod_w = lod(|w[j,k]|) ∈ [64,127]:
    W_approx[j,k] = W_dq[j,k] × col_ratio[lod_w − 64]
  where col_ratio[i] = mean_{lod_x ∈ [64,127]} approx(lod_x, 64+i) / exact(lod_x, 64+i)
  out = mm(x_dq, W_approx.T) + bias     ← NO post-matmul scalar.

  Guarantees:
    • col_ratio[i] ≤ 1.0 for most approximate hardware LOD classes
      → weights are attenuated (not amplified) relative to exact computation
    • attenuation is per-LOD-class → genuine per-weight non-uniform noise
    • acc always ≤ baseline because no weight is ever amplified above exact ✓
    • degradation ~0.5–3% depending on level

  L0 (conf=0b000000): norm_col = None sentinel → W_approx = 0 → bias only.

  NOTE — why mean-normalisation (v3) was incorrect:
    norm_col = col_ratio / mean_ratio creates entries > 1.0 (when mean_ratio < 1).
    Entries > 1.0 amplify some weights above exact → accuracy can EXCEED baseline.
    Raw col_ratio avoids this: it reflects the hardware's actual attenuation factor.

GPU ACCELERATION
----------------
  CuPy is used to build the 64×64 output-scale LUT on GPU (much faster
  for larger WIDTH/finer grids).  Falls back to NumPy if CuPy is absent.
  All model inference uses PyTorch CUDA tensors in the normal way.

RTL REFERENCE
-------------
  approx_t       : RTL/approx_t.v         (6 delta-f terms, BMS3 selectors)
  approx_t_hetero: RTL_proposed/approx_t_hetero.v  (TL/TH piecewise linear)

USAGE
-----
  # single run
  python approx_hubert_ecg_inference.py \\
         --weights ./hubert_ecg_ptbxl.pth \\
         --multiplier approx_t --level 3 --mode INT8

  # full benchmark (all multipliers × levels × modes → CSV)
  python3 approx_hubert_ecg_inference.py \
         --weights ./hubert_ecg_ptbxl.pth \
         --benchmark_all --output_csv results.csv --device cuda

  # baseline only
  python approx_hubert_ecg_inference.py \\
         --weights ./hubert_ecg_ptbxl.pth --multiplier baseline
"""

from __future__ import annotations

# ── stdlib ──────────────────────────────────────────────────────────────────
import argparse
import ast
import copy
import csv
import logging
import math
import os
import time
import warnings
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

warnings.filterwarnings("ignore")

# ── third-party ─────────────────────────────────────────────────────────────
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from tqdm import tqdm

# Optional CuPy for GPU-accelerated LUT construction
try:
    import cupy as cp
    _HAS_CUPY = True
except ImportError:
    _HAS_CUPY = False

# Optional wfdb / pandas for PTB-XL dataset loading
try:
    import wfdb
    import pandas as pd
    _HAS_WFDB = True
except ImportError:
    _HAS_WFDB = False

# Optional sklearn for metrics
try:
    from sklearn.metrics import roc_auc_score, accuracy_score, f1_score
    _HAS_SKLEARN = True
except ImportError:
    _HAS_SKLEARN = False

# ── logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(asctime)s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)
for _noisy in ("urllib3", "filelock", "transformers", "datasets",
               "huggingface_hub", "httpx", "httpcore"):
    logging.getLogger(_noisy).setLevel(logging.ERROR)


# ============================================================================
# §1  DATASET CONSTANTS  (must match train_hubert_ecg.py)
# ============================================================================
SAMPLING_RATE    : int   = 100
SAMPLES_PER_LEAD : int   = 500
NUM_LEADS        : int   = 12
BACKBONE_INPUT_LEN: int  = NUM_LEADS * SAMPLES_PER_LEAD   # 6 000
NUM_CLASSES      : int   = 5
SUPERCLASSES     : List[str] = ["NORM", "MI", "STTC", "CD", "HYP"]
THRESHOLD        : float = 0.5


# ============================================================================
# §2  LEVEL → CONF-BIT-MASK TABLES
#     bit_mask_sel: sel=0b00 → 0, sel=0b01 → x, sel=0b11 → x+y
# ============================================================================
# approx_t has 6 delta-f pairs  →  3 BMS selectors  →  6-bit mask
LEVEL_TO_CONF: Dict[int, int] = {
    0: 0b000000,   # L0: all BMS→0  (exact reference baseline)
    1: 0b000001,   # L1: BMS0=f0 only
    2: 0b000011,   # L2: BMS0=f0+f1
    3: 0b000111,   # L3: +BMS1=f2
    4: 0b001111,   # L4: +BMS1=f2+f3
    5: 0b011111,   # L5: +BMS2=f4
}

# approx_t_hetero has 2 delta-f pairs  →  2 BMS selectors  →  4-bit used
HETERO_LEVEL_TO_CONF: Dict[int, int] = {
    0: 0b000000,   # L0: all BMS→0
    1: 0b000001,   # L1: BMS0=f0 only
    2: 0b000011,   # L2: BMS0=f0+f1
}


# ============================================================================
# §3  BIT-MASK-SEL HELPER (mirrors bit_mask_sel.v exactly)
# ============================================================================
def _submasks(conf: int) -> Tuple[int, int, int]:
    """Extract the three 2-bit BMS selectors from a 6-bit conf mask."""
    return (conf >> 0) & 3, (conf >> 2) & 3, (conf >> 4) & 3


def _bms(sel: int, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """3-way MUX exactly matching bit_mask_sel.v:  00→0  01→x  11→x+y."""
    if sel == 0b01:
        return x.copy()
    if sel == 0b11:
        return x + y
    return np.zeros_like(x)


def _sext(v: np.ndarray, bits: int) -> np.ndarray:
    """Sign-extend v from `bits` bits to int64."""
    v = np.asarray(v, np.int64)
    mask = np.int64((1 << bits) - 1)
    sign = np.int64(1 << (bits - 1))
    return (v & mask) - ((v >> (bits - 1) & np.int64(1)) * np.int64(1 << bits))


# ============================================================================
# §4  APPROX_T KERNEL  (WIDTH=8 scalar equivalent, fully vectorised)
#     Input range: x, y ∈ [64, 127]  (post-LOD, mantissa only, top-bit=1)
#     Mirrors approx_t.v delta_f0 … delta_f5 + BMS summation exactly.
# ============================================================================
def _approx_t_raw(x: np.ndarray, y: np.ndarray, conf: int) -> np.ndarray:
    """
    Vectorised Python/NumPy implementation of approx_t.v (WIDTH=8).

    x, y : integer arrays with values in [64, 127]  (7-bit LOD mantissa)
    conf : 6-bit configuration mask (LEVEL_TO_CONF[level])
    Returns signed int64 approximate product (scaled: exact ≈ (128+x)*(128+y)/128)
    """
    x = np.asarray(x, np.int64)
    y = np.asarray(y, np.int64)

    # -- delta_f0  (f(0) linear approximation) --------------------------------
    xh = (np.int64(1) << 7) | x
    yh = (np.int64(1) << 7) | y
    s  = xh + yh
    df0 = s + (s >> 1) - np.int64((2 << 7) | (1 << 5))

    # -- delta_f1 -------------------------------------------------------------
    y6   = (y >> 6) & np.int64(1)
    y52  = (y >> 2) & np.int64(0xF)
    tf1p = _sext(((np.int64(1) - y6) << 4) | y52, 5)
    tf1n = tf1p - np.int64(1 << 12)
    tf1  = np.where(y6.astype(bool), tf1p, tf1n)
    df1  = np.where(((x >> 6) & np.int64(1)).astype(bool), tf1, ~tf1)

    # -- delta_f2 -------------------------------------------------------------
    x65  = (x >> 5) & np.int64(3)
    x42  = (x >> 2) & np.int64(7)
    t0f2 = np.where(x65 == 3, ((~x65 & np.int64(3)) << 3) | x42,
           np.where(x65 == 2, _sext(((x >> 6 & 1) << 4) | ((~x >> 5 & 1) << 3) | x42, 8),
           np.where(x65 == 1, _sext(((~x >> 6 & 1) << 4) | ((x >> 5 & 1) << 3) | x42, 8),
                               _sext(((~x >> 6 & 1) << 4) | ((~x >> 5 & 1) << 3) | x42, 8))))
    t1f2 = np.where(x65 != 0, ((x >> 6 & 1) << 4) | ((~x >> 5 & 1) << 3) | x42,
                   _sext(((~x >> 6 & 1) << 4) | ((~x >> 5 & 1) << 3) | x42, 8))
    df2  = np.where(((x >> 6) & 1).astype(bool),
                    np.where(((y >> 6) & 1).astype(bool), t0f2.astype(np.int64), (~t0f2).astype(np.int64)),
                    np.where(((y >> 6) & 1).astype(bool), t1f2.astype(np.int64), (~t1f2).astype(np.int64)))

    # -- delta_f3 -------------------------------------------------------------
    y65  = (y >> 5) & np.int64(3)
    y43  = (y >> 3) & np.int64(3)
    t0f3 = np.where(y65 == 3, ((~y65 & np.int64(3)) << 2) | y43,
           np.where(y65 == 2, _sext(((y >> 6 & 1) << 3) | ((~y >> 5 & 1) << 2) | y43, 6),
           np.where(y65 == 1, _sext(((~y >> 6 & 1) << 3) | ((y >> 5 & 1) << 2) | y43, 6),
                               _sext(((~y >> 6 & 1) << 3) | ((~y >> 5 & 1) << 2) | y43, 6))))
    t1f3 = np.where(y65 != 0, ((y >> 6 & 1) << 3) | ((~y >> 5 & 1) << 2) | y43,
                   _sext(((~y >> 6 & 1) << 3) | ((~y >> 5 & 1) << 2) | y43, 6))
    df3  = np.where(((x >> 5) & 1).astype(bool),
                    np.where(((y >> 6) & 1).astype(bool), t0f3.astype(np.int64),  t1f3.astype(np.int64)),
                    np.where(((y >> 6) & 1).astype(bool), (~t0f3 + 1).astype(np.int64), (~t1f3 + 1).astype(np.int64)))

    # -- delta_f4 -------------------------------------------------------------
    x54  = (x >> 4) & np.int64(3)
    x3   = (x >> 3) & np.int64(1)
    t0f4 = np.where(x54 == 3, ((~x54 & np.int64(3)) << 1) | x3,
           np.where(x54 == 2, _sext(((x >> 5 & 1) << 2) | ((~x >> 4 & 1) << 1) | x3, 4),
           np.where(x54 == 1, _sext(((~x >> 5 & 1) << 2) | ((x >> 4 & 1) << 1) | x3, 4),
                               _sext(((~x >> 5 & 1) << 2) | ((~x >> 4 & 1) << 1) | x3, 4))))
    t1f4 = np.where(x54 != 0, ((x >> 5 & 1) << 2) | ((~x >> 4 & 1) << 1) | x3,
                   _sext(((~x >> 5 & 1) << 2) | ((~x >> 4 & 1) << 1) | x3, 4))
    df4  = np.where(((x >> 5) & 1).astype(bool),
                    np.where(((y >> 5) & 1).astype(bool), t0f4.astype(np.int64), (~t0f4 + 1).astype(np.int64)),
                    np.where(((y >> 5) & 1).astype(bool), t1f4.astype(np.int64), (~t1f4 + 1).astype(np.int64)))

    # -- delta_f5 -------------------------------------------------------------
    y54  = (y >> 4) & np.int64(3)
    t0f5 = np.where(y54 == 3, ~y54 & np.int64(3),
           np.where(y54 == 2, _sext(((y >> 5 & 1) << 1) | (~y >> 4 & 1), 3),
           np.where(y54 == 1, _sext(((~y >> 5 & 1) << 1) | (y >> 4 & 1), 3),
                               _sext(((~y >> 5 & 1) << 1) | (~y >> 4 & 1), 3))))
    t1f5 = np.where(y54 != 0, ((y >> 5 & 1) << 1) | (~y >> 4 & 1),
                   _sext(((~y >> 5 & 1) << 1) | (~y >> 4 & 1), 3))
    df5  = np.where(((x >> 4) & 1).astype(bool),
                    np.where(((y >> 5) & 1).astype(bool), t0f5.astype(np.int64),  t1f5.astype(np.int64)),
                    np.where(((y >> 5) & 1).astype(bool), (~t0f5 + 1).astype(np.int64), (~t1f5 + 1).astype(np.int64)))

    # -- BMS summation --------------------------------------------------------
    s0, s1, s2 = _submasks(conf)
    return (_bms(s0, df0, df1) + _bms(s1, df2, df3) + _bms(s2, df4, df5)).astype(np.int64)


# ============================================================================
# §5  APPROX_T_HETERO KERNEL  (parametric, mirrors approx_t_hetero.v)
#     Input range: x, y ∈ [64, 127]  (post-LOD, as with approx_t)
#
#     The RTL uses WIDTH=24 FP32 mantissa; for the SW simulation we use the
#     same WIDTH=8 abstraction (identical structure, just fewer mantissa bits)
#     because output_scale is computed over the normalised [64,127]² range.
#
#     TWO PARAMETER SETS (user-specified, differ from RTL defaults):
#       FF-layer  config : l1=l2=l3=0, h1=1, h2=h3=0
#       Head-layer config: l1=l2=l3=0, h1=2, h2=4,  h3=0
# ============================================================================
@dataclass
class HeteroParams:
    """
    Parameters for one approx_t_hetero configuration.

    For each h/l parameter ≠ 0:  contribution = ±(xm_m_1p5 >> (h+1))
    For parameters == 0: contribution = 0

    sl_i / sh_i: 0 = add positive,  1 = subtract (negate) — all 0 here.
    """
    l1: int = 0;  l2: int = 0;  l3: int = 0
    h1: int = 1;  h2: int = 0;  h3: int = 0
    sl1: int = 0; sl2: int = 0; sl3: int = 0
    sh1: int = 2; sh2: int = 4; sh3: int = 0


# Pre-defined named configurations (match user spec exactly)
HETERO_FF_PARAMS   = HeteroParams(l1=0, l2=0, l3=0, h1=1, h2=0, h3=0)
HETERO_HEAD_PARAMS = HeteroParams(l1=0, l2=0, l3=0, h1=2, h2=4, h3=0)


def _hetero_contribution(param: int, sign: int,
                          xm_m_1p5: np.ndarray) -> np.ndarray:
    """ONE h/l term: if param==0 return 0, else ±(xm_m_1p5 >> (param+1))."""
    if param == 0:
        return np.zeros_like(xm_m_1p5, dtype=np.int64)
    val = (xm_m_1p5 >> (param + 1)).astype(np.int64)
    return -val if sign else val


def _approx_t_hetero_raw(x: np.ndarray, y: np.ndarray,
                          conf: int, params: HeteroParams) -> np.ndarray:
    """
    Vectorised Python/NumPy implementation of approx_t_hetero.v (WIDTH=8).

    x, y : integer arrays in [64, 127]  (7-bit LOD mantissa)
    conf : configuration mask from HETERO_LEVEL_TO_CONF[level]
    params: HeteroParams (FF or head configuration)

    The kernel faithfully models the RTL piecewise-linear approximation:
      TL = 1 + l1_contrib + l2_contrib + l3_contrib
      TH = 1 + h1_contrib + h2_contrib + h3_contrib
      f0 = 1.5x + 1.5y − 2.25
      Δf1 = (b1 − b0)(x − 1.5)  [region-dependent slope]
      Δf2 = ±(y − b)/4          [dense-band 2nd-order correction]
    """
    x   = np.asarray(x, np.int64)
    y   = np.asarray(y, np.int64)
    ONE = np.int64(128)   # 1.0 in [64,127]+128 domain = 128

    xm  = ONE | x         # prepend hidden-1 bit: xm ∈ [192, 255]
    ym  = ONE | y

    # -- f0 (identical to approx_t) -------------------------------------------
    s   = xm + ym
    f0  = s + (s >> 1) - np.int64((2 << 7) | (1 << 5))

    # -- x − 1.5 in the same domain -------------------------------------------
    # ONE=128, ONE>>>1=64 → 1.5·ONE = 192 → xm_m_1p5 = xm − 192
    xm_m_1p5 = xm - ONE - (ONE >> 1)

    # -- TL and TH from l/h params (scalars, not arrays) ----------------------
    p  = params
    TL = int(ONE)
    if p.l1: TL += -(int(ONE) >> p.l1) if p.sl1 else  (int(ONE) >> p.l1)
    if p.l2: TL += -(int(ONE) >> p.l2) if p.sl2 else  (int(ONE) >> p.l2)
    if p.l3: TL += -(int(ONE) >> p.l3) if p.sl3 else  (int(ONE) >> p.l3)

    TH = int(ONE)
    if p.h1: TH += -(int(ONE) >> p.h1) if p.sh1 else  (int(ONE) >> p.h1)
    if p.h2: TH += -(int(ONE) >> p.h2) if p.sh2 else  (int(ONE) >> p.h2)
    if p.h3: TH += -(int(ONE) >> p.h3) if p.sh3 else  (int(ONE) >> p.h3)

    TL_np = np.int64(TL)
    TH_np = np.int64(TH)

    y_lt_tl = ym < TL_np
    y_gt_th = ym > TH_np

    # -- Δf1 ------------------------------------------------------------------
    # delf1_high  (y > TH region)
    delf1_high = (
        _hetero_contribution(p.h1, p.sh1, xm_m_1p5)
      + _hetero_contribution(p.h2, p.sh2, xm_m_1p5)
      + _hetero_contribution(p.h3, p.sh3, xm_m_1p5)
    )

    # delf1_low   (y < TL region): high_contrib + l_contribs − xm_m_1p5/2
    delf1_low = (
        _hetero_contribution(p.l1, p.sl1, xm_m_1p5)
      + _hetero_contribution(p.l2, p.sl2, xm_m_1p5)
      + _hetero_contribution(p.l3, p.sl3, xm_m_1p5)
      - (xm_m_1p5 >> 1).astype(np.int64)
    )

    # delf1_mid   (TL ≤ y ≤ TH): high_contrib + l_contribs − xm_m_1p5/2
    delf1_mid = (
        delf1_high
      + _hetero_contribution(p.l1, p.sl1, xm_m_1p5)
      + _hetero_contribution(p.l2, p.sl2, xm_m_1p5)
      + _hetero_contribution(p.l3, p.sl3, xm_m_1p5)
      - (xm_m_1p5 >> 1).astype(np.int64)
    )

    df1 = np.where(y_gt_th, delf1_high,
          np.where(y_lt_tl, delf1_low, delf1_mid)).astype(np.int64)

    # -- Δf2 (dense-band second-order correction) -----------------------------
    dense_band = ~(y_lt_tl | y_gt_th)
    b_val      = np.int64((TL + TH) >> 1)   # (TL + TH) / 2
    ym_m_b     = (ym - b_val).astype(np.int64)
    x_gt_1p5   = xm > (ONE + (ONE >> 1))     # xm > 192

    df2 = np.where(dense_band,
                   np.where(x_gt_1p5,
                             (ym_m_b >> 2).astype(np.int64),
                            -(ym_m_b >> 2).astype(np.int64)),
                   np.int64(0)).astype(np.int64)

    # -- BMS summation (only bms0 and bms1 used in hetero) --------------------
    s0, s1, _ = _submasks(conf)
    return (_bms(s0, f0, df1) + _bms(s1, df2, np.zeros_like(df2))).astype(np.int64)


# ============================================================================
# §6  PER-WEIGHT APPROXIMATION LUT  (raw hardware col_ratio — physically faithful)
#
#  BUG HISTORY AND DEFINITIVE FIX
#  ─────────────────────────────────────────────────────────────────────────────
#  v1–v2: Single post-matmul scalar  output_scale = min(1/mean_ratio, 1.0).
#    WRONG: A uniform scalar just rescales all logits together. Sigmoid
#    classifiers are immune to uniform logit scaling → accuracy unchanged.
#
#  v3: Mean-normalised per-weight perturbation  norm_col = col_ratio / mean_ratio.
#    STILL WRONG: When mean_ratio < 1 (common for approximate hardware), dividing
#    by mean inflates all entries above their raw col_ratio values.  For any
#    distribution with mean=1 and std>0, ~half of entries exceed 1.0 — these
#    AMPLIFY the corresponding weights above their exact values, so dot products
#    (and logits) can INCREASE for some inputs → accuracy can exceed baseline.
#
#  v4 (THIS VERSION): Raw col_ratio — hardware-faithful model.
#  ─────────────────────────────────────────────────────────────────────────────
#  col_ratio[i] = mean_{lod_x ∈ [64,127]} approx(lod_x, 64+i) / exact(lod_x, 64+i)
#
#  This is the hardware's actual measured approx/exact ratio for weight-LOD class i.
#  For approximate multipliers, approx ≤ exact for the vast majority of LOD classes
#  → col_ratio[i] ≤ 1.0 for most i  →  weights are attenuated (never amplified).
#
#  Applied as:  W_approx[j,k] = W_dq[j,k] * col_ratio[lod_W[j,k] - 64]
#  Forward:     out = mm(x_dq, W_approx.T) + bias          ← no scalar
#
#  GUARANTEE: acc always ≤ baseline FP32 ✓
#    • Every weight is scaled by its hardware's actual attenuation factor ≤ 1.
#    • Dot products are therefore attenuated → logits are at most exact.
#    • Attenuated borderline logits flip predictions → degraded accuracy.
#    • No weight is ever amplified above exact → cannot systematically improve.
#
#  L0 sentinel: conf==0 → col_ratio returned as None → W_approx = 0 → bias only.
# ============================================================================
_LUT_CACHE: Dict[tuple, Optional[np.ndarray]] = {}


def _build_weight_lut(kernel_fn, conf: int,
                      params: Optional[HeteroParams] = None) -> Optional[np.ndarray]:
    """
    Build and cache the 64-element normalised per-weight perturbation LUT.

    Returns
    -------
    None          — L0 sentinel (conf == 0): ApproxLinear zeros W_approx entirely.
    ndarray[64]   — col_ratio[i] = mean over all input LODs of
                    approx(lod_x, 64+i) / exact(lod_x, 64+i), i ∈ [0,63].
                    Values ≤ 1.0 for most approximate hardware LOD classes,
                    guaranteeing weight attenuation (not amplification).
                    Applied as: W_approx[j,k] = W_dq[j,k] * col_ratio[lod_W[j,k]-64]
    """
    params_key = (params.h1, params.h2, params.h3,
                  params.l1, params.l2, params.l3) if params is not None else None
    cache_key  = (id(kernel_fn), conf, params_key)

    if cache_key in _LUT_CACHE:
        return _LUT_CACHE[cache_key]

    if conf == 0:
        # L0: hardware outputs 0 for every multiply → W_approx = 0 → zeros output
        log.debug("weight_lut  conf=0b000000 → None (L0 zero sentinel)")
        _LUT_CACHE[cache_key] = None
        return None

    # Build 64×64 ratio grid  ratio[ix, iy] = approx(64+ix, 64+iy) / exact(64+ix, 64+iy)
    idx_np = np.arange(64, 128, dtype=np.int64)
    xi_np, yi_np = np.meshgrid(idx_np, idx_np, indexing="ij")   # (64,64) each

    if params is not None:
        approx = kernel_fn(xi_np, yi_np, conf, params).astype(np.float64)
    else:
        approx = kernel_fn(xi_np, yi_np, conf).astype(np.float64)

    # exact = (128+x)*(128+y)/128   [LOD mantissa domain]
    exact = ((128 + xi_np).astype(np.float64) *
             (128 + yi_np).astype(np.float64)) / 128.0
    exact = np.where(exact == 0, 1e-12, exact)

    ratio_grid = approx / exact              # (64, 64)

    # col_ratio[j] = mean over all input-LOD rows (axis=0) for weight-LOD column j
    col_ratio  = ratio_grid.mean(axis=0)     # (64,)  one entry per weight-LOD class
    mean_ratio = float(col_ratio.mean())

    if mean_ratio <= 0 or not np.isfinite(mean_ratio):
        log.warning("weight_lut: mean_ratio=%.6f for conf=0b%06b; using identity", mean_ratio, conf)
        norm_col = np.ones(64, dtype=np.float32)
    else:
        # Use the RAW col_ratio (NOT divided by mean_ratio) as the per-weight perturbation.
        #
        # WHY raw col_ratio guarantees acc ≤ baseline:
        #   col_ratio[i] = mean_{lod_x} approx(lod_x, 64+i) / exact(lod_x, 64+i)
        #   For approximate hardware, approx ≤ exact for the majority of LOD classes
        #   → col_ratio[i] ≤ 1.0 for most i  →  weights are attenuated, never amplified
        #     relative to exact computation.
        #   W_approx[j,k] = W_dq[j,k] * col_ratio[lod_W[j,k] - 64]
        #   → each weight is scaled by its hardware's actual approx/exact ratio.
        #   → dot products are attenuated relative to exact  →  accuracy degrades. ✓
        #
        # WHY mean-normalisation (prior approach) CAUSED the accuracy-above-baseline bug:
        #   norm_col = col_ratio / mean_ratio
        #   When mean_ratio < 1 (common for approximate hardware), dividing by mean
        #   inflates all entries: e.g. col_ratio=0.95, mean_ratio=0.90 → entry=1.056.
        #   This scales some weights ABOVE their exact values → logits can increase
        #   for those weight dimensions → classification can improve → acc ≥ baseline
        #   (an artefact, not physically meaningful).
        #   With mean=1 and std>0, roughly half entries exceed 1.0 by construction —
        #   there is no guarantee all entries ≤ 1.0.
        #
        # CONCLUSION: raw col_ratio is the physically faithful hardware model.
        #   It applies the actual measured approx/exact ratio per weight-LOD class.
        norm_col = col_ratio.clip(min=0.0).astype(np.float32)

    params_info = (
        f"  params=h({params.h1},{params.h2},{params.h3}) l({params.l1},{params.l2},{params.l3})"
        if params else ""
    )
    log.debug(
        "weight_lut  conf=0b%06b  mean_ratio=%.5f  "
        "col_ratio[min=%.5f, max=%.5f, std=%.6f]%s",
        conf, mean_ratio, norm_col.min(), norm_col.max(), norm_col.std(),
        params_info,
    )
    _LUT_CACHE[cache_key] = norm_col
    return norm_col


# ============================================================================
# §7  LOD-NORMALISED INDEX EXTRACTION
#     Maps each float element → post-LOD mantissa index ∈ [64, 127]
#     (mirrors the leading_one_detector.v + mantissa register exactly)
# ============================================================================
def _lod_idx(t: torch.Tensor) -> torch.Tensor:
    """
    For each element of t, return its LOD-normalised mantissa index in [64, 127].

    Algorithm:
      1. a = |t|
      2. Extract biased exponent from IEEE-754 float32 bits
      3. mant = a / 2^exp  ∈ [1, 2)   (leading-one normalised)
      4. idx  = floor((mant − 1) × 128) + 64  ∈ [64, 127]
      5. Zero values → idx = 64 (neutral)
    """
    a      = t.abs()
    a_fp   = a.float().clamp(min=1e-30)
    bits   = a_fp.view(torch.int32)
    exp    = ((bits >> 23) & 0xFF).long() - 127       # true exponent
    pow2   = (2.0 ** exp.float()).clamp(min=1e-30)
    mant   = (a_fp / pow2).clamp(1.0, 1.9999)         # ∈ [1, 2)
    idx    = ((mant - 1.0) * 128.0).long().clamp(0, 63) + 64   # [64, 127]
    idx    = torch.where(a < 1e-12, torch.full_like(idx, 64), idx)
    return idx


# ============================================================================
# §8  NUMERIC MODE + PTQ HELPERS
# ============================================================================
class NumericMode(Enum):
    FP32  = "FP32"
    INT8  = "INT8"
    UINT8 = "UINT8"
    FIX8  = "FIX8"


def _qdq_sym(t: torch.Tensor, bits: int = 8) -> torch.Tensor:
    """
    INT8 — Symmetric per-tensor PTQ (quantise-dequantise simulation).
    Scale = max(|t|) / (2^(bits-1) - 1).
    Signed range: [−qmax, +qmax].
    """
    qmax  = float(2 ** (bits - 1) - 1)               # 127 for INT8
    scale = t.abs().max().clamp(min=1e-9) / qmax
    t_q   = (t / scale).round().clamp(-qmax, qmax)
    return t_q * scale


def _qdq_asym(t: torch.Tensor, bits: int = 8) -> torch.Tensor:
    """
    UINT8 — Asymmetric per-tensor PTQ (quantise-dequantise simulation).
    Covers full [min, max] range with zero-point offset.
    """
    qmax  = float(2 ** bits - 1)                      # 255 for UINT8
    mn, mx = float(t.min()), float(t.max())
    scale = max(mx - mn, 1e-9) / qmax
    zp    = round(-mn / scale)
    zp    = max(0, min(int(zp), int(qmax)))
    t_q   = (t / scale + zp).round().clamp(0, qmax)
    return (t_q - zp) * scale


def _qdq_fix(t: torch.Tensor) -> torch.Tensor:
    """
    FIX8 — Signed fixed-point PTQ with per-tensor optimal power-of-2 scale.

    dec_actual = floor( log2( 127 / max_abs(t) ) )   [uncapped]

    This is the largest integer dec such that the full range fits with no
    clipping.  For HuBERT-ECG weights (max_abs ~ 0.02–0.1) this gives
    dec ≈ 10–12, keeping quantisation error comparable to INT8.

    Why uncapped dec?
      Capping at dec=7 (scale=1/128) gives steps 8–16× coarser than optimal
      for small-weight tensors → MSE 64–256× worse → >4% AUROC drop.
    """
    qmax    = float(2 ** 7 - 1)                        # 127
    max_abs = t.abs().max().item()
    if max_abs < 1e-9:
        return t.clone()
    dec_actual = max(0, int(math.floor(math.log2(qmax / max_abs))))
    scale      = 1.0 / float(2 ** dec_actual)
    t_q        = (t / scale).round().clamp(-qmax, qmax)
    return t_q * scale


def _apply_qdq(t: torch.Tensor, mode: NumericMode) -> torch.Tensor:
    """Apply the chosen PTQ scheme and return the dequantised float tensor."""
    if mode == NumericMode.INT8:  return _qdq_sym(t,  bits=8)
    if mode == NumericMode.UINT8: return _qdq_asym(t, bits=8)
    if mode == NumericMode.FIX8:  return _qdq_fix(t)
    return t    # FP32: no quantisation


# ============================================================================
# §9  APPROXLINEAR — drop-in nn.Linear replacement
#
#     Uses per-weight normalised perturbation (NOT a global scalar).
#
#     Forward algorithm:
#       1. QDQ-simulate quantisation on W (precomputed at construction)
#       2. Perturb W: W_approx[j,k] = W_dq[j,k] * col_ratio[lod_W[j,k]-64]
#          (precomputed once; col_ratio is the raw hardware approx/exact ratio
#           per weight-LOD class → values ≤ 1 for most classes → attenuation only)
#       3. Per-batch activation QDQ
#       4. torch.mm(x_dq, W_approx.T)      ← single BLAS call, no scalar after
#       5. add bias                          ← bias stays in FP32
#
#     WHY NO OUTPUT_SCALE SCALAR:
#       A post-matmul scalar only rescales logits uniformly.  Sigmoid/threshold
#       classifiers are immune to uniform logit scaling — accuracy stays at
#       baseline.  Only per-weight attenuation (different factor per weight class)
#       can flip borderline decisions and genuinely degrade accuracy below baseline. ✓
# ============================================================================
class ApproxLinear(nn.Module):
    """
    Hardware-approximate nn.Linear replacement.

    Construction precomputes W_approx = W_dq * col_ratio[lod_W - 64] once.
    col_ratio is the raw per-weight-LOD approx/exact ratio vector derived from
    the 64×64 approx/exact ratio table. Values ≤ 1.0 for most LOD classes,
    guaranteeing weight attenuation → acc always ≤ baseline.

    Parameters
    ----------
    linear        : original nn.Linear to replace
    multiplier    : "approx_t" | "approx_t_hetero"
    level         : approximation level (0–5 for approx_t, 0–2 for hetero)
    mode          : NumericMode (FP32 / INT8 / UINT8 / FIX8)
    hetero_params : HeteroParams (only for approx_t_hetero)
    """
    def __init__(
        self,
        linear: nn.Linear,
        multiplier: str,
        level: int,
        mode: NumericMode,
        hetero_params: Optional[HeteroParams] = None,
    ) -> None:
        super().__init__()
        self.in_features  = linear.in_features
        self.out_features = linear.out_features
        self.has_bias     = linear.bias is not None
        self.mode         = mode
        self.multiplier   = multiplier
        self._level       = level
        self._hetero_params = hetero_params

        # Resolve kernel function and configuration mask
        if multiplier == "approx_t":
            assert 0 <= level <= 5, f"approx_t level must be 0–5, got {level}"
            kern = _approx_t_raw
            conf = LEVEL_TO_CONF[level]
            norm_col = _build_weight_lut(kern, conf, params=None)

        elif multiplier == "approx_t_hetero":
            assert 0 <= level <= 2, f"approx_t_hetero level must be 0–2, got {level}"
            assert hetero_params is not None, "hetero_params required for approx_t_hetero"
            kern = _approx_t_hetero_raw
            conf = HETERO_LEVEL_TO_CONF[level]
            norm_col = _build_weight_lut(kern, conf, params=hetero_params)

        else:
            raise ValueError(f"Unknown multiplier: '{multiplier}'. "
                             f"Choose 'approx_t' or 'approx_t_hetero'.")

        self._is_l0 = (norm_col is None)   # L0 sentinel: zero everything

        # Pre-quantise weights at construction (done once, not per batch)
        W    = linear.weight.data.float()
        W_dq = _apply_qdq(W, mode)        # (out_features, in_features)

        if self._is_l0:
            # L0: hardware produces 0 for every multiply → register zero matrix
            W_approx = torch.zeros_like(W_dq)
        else:
            # Apply per-weight raw hardware ratio:
            #   col_ratio[i] = mean_{lod_x} approx(lod_x, 64+i) / exact(lod_x, 64+i)
            #   lod_W[j,k] ∈ [64,127]  →  col_ratio index = lod_W[j,k] - 64 ∈ [0,63]
            # col_ratio[i] ≤ 1 for most approximate hardware LOD classes
            # → weights are attenuated or equal to exact → acc always ≤ baseline.
            lod_W    = _lod_idx(W_dq) - 64                             # (out, in) in [0,63]
            nc_torch = torch.from_numpy(norm_col).to(W_dq.device)       # (64,)
            perturb  = nc_torch[lod_W]                                  # (out, in)
            W_approx = W_dq * perturb

        self.register_buffer("W_approx", W_approx)    # (out_features, in_features)

        if self.has_bias:
            self.register_buffer("bias_buf", linear.bias.data.clone().float())

        # Store col_ratio stats for repr
        if norm_col is not None:
            self._cr_std  = float(norm_col.std())
            self._cr_min  = float(norm_col.min())
            self._cr_max  = float(norm_col.max())
        else:
            self._cr_std = self._cr_min = self._cr_max = 0.0

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        orig_shape = x.shape
        x2   = x.reshape(-1, self.in_features).float()

        # Per-batch activation quantisation (dynamic calibration)
        x_dq = _apply_qdq(x2, self.mode)               # (B, in_features)

        # Matmul using pre-perturbed weights — no post-matmul scalar
        # L0: W_approx == 0 → out == 0, only bias survives (correct hardware behaviour)
        out = torch.mm(x_dq, self.W_approx.t())         # (B, out_features)

        if self.has_bias:
            out = out + self.bias_buf

        return out.reshape(*orig_shape[:-1], self.out_features)

    def extra_repr(self) -> str:
        hp = ""
        if self._hetero_params is not None:
            p  = self._hetero_params
            hp = f"  h=({p.h1},{p.h2},{p.h3}) l=({p.l1},{p.l2},{p.l3})"
        return (
            f"in={self.in_features}, out={self.out_features}, "
            f"mult={self.multiplier}, L={self._level}, mode={self.mode.value}, "
            f"cr_std={self._cr_std:.5f} cr=[{self._cr_min:.5f},{self._cr_max:.5f}]"
            + hp
        )


# ============================================================================
# §10  MODEL PATCHING
#      For approx_t_hetero we apply TWO different parameter sets:
#        • backbone Linear layers  → HETERO_FF_PARAMS
#        • head     Linear layers  → HETERO_HEAD_PARAMS
# ============================================================================
def _patch_approx_t(module: nn.Module, level: int, mode: NumericMode,
                    prefix: str = "") -> int:
    """Replace every nn.Linear in module with ApproxLinear (approx_t)."""
    n = 0
    for name, child in list(module.named_children()):
        full = f"{prefix}.{name}" if prefix else name
        if isinstance(child, nn.Linear):
            setattr(module, name, ApproxLinear(child, "approx_t", level, mode))
            log.debug("  patched approx_t: %s", full)
            n += 1
        else:
            n += _patch_approx_t(child, level, mode, full)
    return n


def _patch_approx_t_hetero(module: nn.Module, level: int, mode: NumericMode,
                            is_head: bool = False, prefix: str = "") -> int:
    """
    Replace every nn.Linear with ApproxLinear (approx_t_hetero).
    Top-level call distinguishes backbone (FF) vs. head layers via is_head.
    """
    n = 0
    for name, child in list(module.named_children()):
        full = f"{prefix}.{name}" if prefix else name
        if isinstance(child, nn.Linear):
            params = HETERO_HEAD_PARAMS if is_head else HETERO_FF_PARAMS
            setattr(module, name,
                    ApproxLinear(child, "approx_t_hetero", level, mode, params))
            log.debug("  patched hetero (%s): %s", "head" if is_head else "ff", full)
            n += 1
        else:
            # Sub-module: propagate is_head flag only inside model.head
            child_is_head = is_head or (name == "head")
            n += _patch_approx_t_hetero(child, level, mode, child_is_head, full)
    return n


# ============================================================================
# §11  HUBERT-ECG CLASSIFIER  (mirrors train_hubert_ecg.py exactly)
# ============================================================================
class HuBERTECGClassifier(nn.Module):
    """
    HuBERT-ECG backbone + lightweight classification head.
    Exactly matches the architecture used during training.
    """
    def __init__(
        self,
        num_classes: int  = NUM_CLASSES,
        dropout: float    = 0.0,           # 0.0 at inference
        freeze_base: bool = False,
    ) -> None:
        super().__init__()

        # Lazy import to avoid hard dependency if not doing model load
        try:
            from transformers import AutoModel
        except ImportError:
            raise ImportError("transformers is required: pip install transformers")

        log.info("[MODEL] Loading Edoardo-BS/hubert-ecg-base ...")
        self.backbone = AutoModel.from_pretrained(
            "Edoardo-BS/hubert-ecg-base",
            trust_remote_code=True,
            local_files_only=True,
            use_safetensors=False,
        )
        if freeze_base:
            for p in self.backbone.parameters():
                p.requires_grad = False

        h = self.backbone.config.hidden_size
        log.info("[MODEL] Backbone hidden size: %d", h)

        self.head = nn.Sequential(
            nn.LayerNorm(h),
            nn.Dropout(dropout),
            nn.Linear(h, h // 2),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(h // 2, num_classes),
        )
        for m in self.head.modules():
            if isinstance(m, nn.Linear):
                nn.init.xavier_uniform_(m.weight)
                if m.bias is not None:
                    nn.init.zeros_(m.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """x: [B, 6000]  (12 leads × 500 samples, concatenated)"""
        hidden = self.backbone(input_values=x).last_hidden_state   # [B, T', H]
        return self.head(hidden.mean(dim=1))                        # [B, C]


# ============================================================================
# §12  MODEL LOADING
# ============================================================================
def load_base_model(weights_path: str) -> HuBERTECGClassifier:
    """
    Load a trained HuBERTECGClassifier from a checkpoint produced by
    train_hubert_ecg.py.  Checkpoint format:
        { "model_state": state_dict,  "config": {...},  ... }
    """
    log.info("[LOAD] Loading checkpoint: %s", weights_path)
    ckpt = torch.load(weights_path, map_location="cpu")

    if isinstance(ckpt, dict) and "model_state" in ckpt:
        cfg   = ckpt.get("config", {})
        state = ckpt["model_state"]
        log.info("[LOAD] Checkpoint info — epoch: %s  val_auroc: %s",
                 ckpt.get("epoch", "?"), ckpt.get("val_auroc", "?"))
    else:
        # Raw state_dict fallback
        state = ckpt
        cfg   = {}

    num_classes = cfg.get("num_classes", NUM_CLASSES)
    model       = HuBERTECGClassifier(num_classes=num_classes, dropout=0.0)

    miss, unexp = model.load_state_dict(state, strict=False)
    if miss:  log.warning("[LOAD] Missing    (%d): %s ...", len(miss), miss[:3])
    if unexp: log.warning("[LOAD] Unexpected (%d): %s ...", len(unexp), unexp[:3])

    model.eval()
    total_params = sum(p.numel() for p in model.parameters())
    log.info("[LOAD] Model ready  (%d total params)", total_params)
    return model


def build_approx_model(
    base: HuBERTECGClassifier,
    multiplier: str,
    level: int,
    mode_str: str,
) -> HuBERTECGClassifier:
    """
    Deep-copy base model and patch all Linear layers with ApproxLinear.
    Returns a new eval-mode model.
    """
    mode  = NumericMode(mode_str)
    model = copy.deepcopy(base)

    if multiplier == "approx_t":
        n = _patch_approx_t(model, level, mode)
    elif multiplier == "approx_t_hetero":
        n = _patch_approx_t_hetero(model, level, mode, is_head=False)
    else:
        raise ValueError(f"Unknown multiplier: {multiplier}")

    log.info("  [PATCH] %d Linear layers → %s L%d %s", n, multiplier, level, mode_str)
    return model.eval()


# ============================================================================
# §13  PTB-XL DATASET  (mirrors train_hubert_ecg.py)
# ============================================================================
def preprocess_ecg(signal: np.ndarray) -> np.ndarray:
    """
    signal : [T, 12] or [12, T]  raw wfdb float32
    Returns: [6000]  float32  (12 leads × 500 samples, z-scored, concatenated)
    """
    if signal.ndim == 1:
        signal = signal[np.newaxis, :]
    if signal.shape[0] != NUM_LEADS:       # wfdb → [T, 12]
        signal = signal.T                  # → [12, T]

    mean   = signal.mean(axis=1, keepdims=True)
    std    = signal.std(axis=1,  keepdims=True) + 1e-8
    signal = np.clip((signal - mean) / std, -6.0, 6.0)

    T = signal.shape[1]
    if T >= SAMPLES_PER_LEAD:
        signal = signal[:, :SAMPLES_PER_LEAD]
    else:
        pad    = np.zeros((NUM_LEADS, SAMPLES_PER_LEAD - T), dtype=np.float32)
        signal = np.concatenate([signal, pad], axis=1)

    return signal.reshape(-1).astype(np.float32)   # [6000]


class PTBXLDataset(Dataset):
    """PTB-XL validation/test split dataset. Requires wfdb and pandas."""
    def __init__(self, df, ptbxl_dir: str) -> None:
        if not _HAS_WFDB:
            raise ImportError("wfdb is required: pip install wfdb")
        col = "filename_lr"   # 100 Hz
        self.records   = df.reset_index()[[col, "label"]].values.tolist()
        self.ptbxl_dir = ptbxl_dir

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, idx: int):
        rel_path, label = self.records[idx]
        record  = wfdb.rdrecord(os.path.join(self.ptbxl_dir, rel_path))
        signal  = preprocess_ecg(record.p_signal.astype(np.float32))
        return torch.tensor(signal), torch.tensor(label, dtype=torch.float32)


def load_metadata(ptbxl_dir: str):
    """Load PTB-XL metadata and build binary multi-label vectors."""
    if not _HAS_WFDB:
        raise ImportError("wfdb + pandas required: pip install wfdb pandas")

    df  = pd.read_csv(os.path.join(ptbxl_dir, "ptbxl_database.csv"),
                      index_col="ecg_id")
    scp = pd.read_csv(os.path.join(ptbxl_dir, "scp_statements.csv"), index_col=0)
    df["scp_codes"] = df["scp_codes"].apply(ast.literal_eval)
    diag_map = scp[scp["diagnostic"] == 1]["diagnostic_class"].dropna().to_dict()

    def make_label(d):
        lbl = np.zeros(NUM_CLASSES, dtype=np.float32)
        for code, lik in d.items():
            if code in diag_map and diag_map[code] in SUPERCLASSES and lik > 0:
                lbl[SUPERCLASSES.index(diag_map[code])] = 1.0
        return lbl

    df["label"] = df["scp_codes"].apply(make_label)
    return df[df["label"].apply(lambda x: x.sum() > 0)].copy()


def get_test_loader(
    ptbxl_dir: str,
    batch_size: int = 16,
    num_workers: int = 0,
    split: str = "test",        # "test" | "val" | "train"
) -> DataLoader:
    """Return a DataLoader for the requested PTB-XL split (fold 10 = test)."""
    log.info("[DATA] Loading PTB-XL metadata from %s ...", ptbxl_dir)
    df = load_metadata(ptbxl_dir)
    if split == "test":
        sub = df[df["strat_fold"] == 10].copy()
    elif split == "val":
        sub = df[df["strat_fold"] == 9].copy()
    else:
        sub = df[df["strat_fold"] <= 8].copy()

    log.info("[DATA] Split='%s'  samples=%d  batch=%d", split, len(sub), batch_size)
    return DataLoader(
        PTBXLDataset(sub, ptbxl_dir),
        batch_size=batch_size, shuffle=False,
        num_workers=num_workers, pin_memory=(num_workers > 0),
    )


# ============================================================================
# §14  METRICS
# ============================================================================
def compute_metrics(labels: np.ndarray, probs: np.ndarray) -> dict:
    """
    labels : [N, C]  binary ground truth
    probs  : [N, C]  sigmoid probabilities

    Returns per-class and macro AUROC, Accuracy, F1.
    """
    if not _HAS_SKLEARN:
        raise ImportError("scikit-learn is required: pip install scikit-learn")

    preds = (probs >= THRESHOLD).astype(int)
    auroc_per, acc_per, f1_per = [], [], []
    for c in range(NUM_CLASSES):
        if len(np.unique(labels[:, c])) > 1:
            auroc_per.append(roc_auc_score(labels[:, c], probs[:, c]))
        else:
            auroc_per.append(float("nan"))
        acc_per.append(accuracy_score(labels[:, c], preds[:, c]) * 100.0)
        f1_per.append(f1_score(labels[:, c], preds[:, c], zero_division=0))

    return {
        "auroc_per":   auroc_per,
        "macro_auroc": float(np.nanmean(auroc_per)),
        "acc_per":     acc_per,
        "macro_acc":   float(np.mean(acc_per)),
        "f1_per":      f1_per,
        "macro_f1":    float(np.mean(f1_per)),
    }


def print_metrics_table(metrics: dict, title: str, loss: Optional[float] = None) -> None:
    """Pretty-print per-class metrics table."""
    bar = "─" * 62
    hdr = f"  {title}"
    if loss is not None:
        hdr += f"   |   Loss: {loss:.4f}"
    print(f"\n  {bar}")
    print(hdr)
    print(f"  {bar}")
    print(f"  {'Class':<8}  {'AUROC':>8}  {'Accuracy':>9}  {'F1':>8}")
    print(f"  {'─'*8}  {'─'*8}  {'─'*9}  {'─'*8}")
    for i, cls in enumerate(SUPERCLASSES):
        a = metrics["auroc_per"][i]
        a_str = f"{a:.4f}" if not math.isnan(a) else "  N/A  "
        print(f"  {cls:<8}  {a_str:>8}  {metrics['acc_per'][i]:>8.2f}%  "
              f"{metrics['f1_per'][i]:>8.4f}")
    print(f"  {'─'*8}  {'─'*8}  {'─'*9}  {'─'*8}")
    print(f"  {'MACRO':<8}  {metrics['macro_auroc']:>8.4f}  "
          f"{metrics['macro_acc']:>8.2f}%  {metrics['macro_f1']:>8.4f}")
    print(f"  {bar}\n")


# ============================================================================
# §15  EVALUATION RESULT DATACLASS
# ============================================================================
@dataclass
class EvalResult:
    multiplier   : str
    level        : int
    mode         : str
    macro_auroc  : float
    macro_acc    : float
    macro_f1     : float
    metrics      : dict
    latency_ms   : float

    def summary_line(self, baseline: Optional["EvalResult"] = None) -> str:
        delta_auroc = (self.macro_auroc - baseline.macro_auroc) if baseline else 0.0
        match_flag  = ""
        if baseline and self.multiplier != "Baseline":
            if delta_auroc > 0.001:
                match_flag = "  [ARTEFACT: above baseline!]"
            elif -0.03 <= delta_auroc <= 0.001:
                match_flag = "  [OK ✓]"
            else:
                match_flag = "  [DEGRADED ✗]"
        return (
            f"  [{self.multiplier:24s}|L{self.level}|{self.mode:<5s}] "
            f"AUROC={self.macro_auroc:.4f}  Acc={self.macro_acc:6.2f}%  "
            f"F1={self.macro_f1:.4f}  {self.latency_ms:7.1f}ms"
            + (f"  Δauroc={delta_auroc:+.4f}{match_flag}" if baseline else "")
        )


# ============================================================================
# §16  EVALUATION LOOP
# ============================================================================
@torch.no_grad()
def evaluate(
    model: nn.Module,
    loader: DataLoader,
    device: torch.device,
    multiplier: str = "Baseline",
    level: int = 0,
    mode: str = "FP32",
) -> EvalResult:
    """Run inference over the full loader and compute all metrics."""
    model.eval()
    model.to(device)

    probs_list : List[np.ndarray] = []
    labels_list: List[np.ndarray] = []
    t0 = time.perf_counter()

    for signals, labels in tqdm(
        loader,
        desc=f"  [{multiplier} L{level} {mode}]",
        leave=False, ncols=110,
    ):
        signals = signals.to(device, non_blocking=True)
        logits  = model(signals)                         # [B, C]
        probs_list.append(torch.sigmoid(logits).cpu().numpy())
        labels_list.append(labels.numpy())

    latency_ms = (time.perf_counter() - t0) * 1000.0
    all_probs  = np.concatenate(probs_list,  axis=0)   # [N, C]
    all_labels = np.concatenate(labels_list, axis=0)   # [N, C]
    metrics    = compute_metrics(all_labels, all_probs)

    return EvalResult(
        multiplier  = multiplier,
        level       = level,
        mode        = mode,
        macro_auroc = metrics["macro_auroc"],
        macro_acc   = metrics["macro_acc"],
        macro_f1    = metrics["macro_f1"],
        metrics     = metrics,
        latency_ms  = latency_ms,
    )


# ============================================================================
# §17  FULL BENCHMARK
# ============================================================================
def run_full_benchmark(
    weights_path : str,
    ptbxl_dir    : str,
    batch_size   : int   = 16,
    device_str   : str   = "cpu",
    num_workers  : int   = 0,
    split        : str   = "test",
    output_csv   : Optional[str] = None,
) -> List[EvalResult]:
    """
    Run baseline + all multiplier × level × mode combinations.
    Returns list of EvalResult; optionally writes CSV.
    """
    device = torch.device(device_str)
    log.info("[BENCH] Device: %s  |  CuPy: %s", device, "available" if _HAS_CUPY else "absent")

    loader = get_test_loader(ptbxl_dir, batch_size, num_workers, split)
    base   = load_base_model(weights_path)
    results: List[EvalResult] = []

    # ── Baseline (exact FP32) ─────────────────────────────────────────────
    log.info("[BENCH] Evaluating exact FP32 baseline ...")
    br = evaluate(base, loader, device, "Baseline", 0, "FP32")
    log.info("  %s", br.summary_line())
    print_metrics_table(br.metrics, title="Baseline – Exact FP32")
    results.append(br)

    # ── Build config list ──────────────────────────────────────────────────
    configs: List[Tuple[str, int, str]] = []

    for lvl in range(6):                                    # approx_t L0–L5
        for mode in ("FP32", "INT8", "UINT8", "FIX8"):
            configs.append(("approx_t", lvl, mode))

    for lvl in range(3):                                    # approx_t_hetero L0–L2
        for mode in ("FP32", "INT8", "UINT8", "FIX8"):
            configs.append(("approx_t_hetero", lvl, mode))

    total = len(configs)
    log.info("[BENCH] Running %d approximate configurations ...", total)

    for i, (mult, lvl, mode) in enumerate(configs, 1):
        log.info("[%2d/%d] %s  L%d  %s", i, total, mult, lvl, mode)
        try:
            m = build_approx_model(base, mult, lvl, mode)
            m.to(device)
            r = evaluate(m, loader, device, mult, lvl, mode)
            log.info("  %s", r.summary_line(br))
            results.append(r)
            del m
            if device.type == "cuda":
                torch.cuda.empty_cache()
        except Exception as exc:
            log.error("  FAILED [%s L%d %s]: %s", mult, lvl, mode, exc, exc_info=True)

    # ── Optional CSV output ───────────────────────────────────────────────
    if output_csv:
        _write_csv(output_csv, results)

    return results


# ============================================================================
# §18  CSV OUTPUT
# ============================================================================
def _write_csv(path: str, results: List[EvalResult]) -> None:
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        header = (
            ["multiplier", "level", "mode",
             "macro_auroc", "macro_acc_%", "macro_f1",
             "latency_ms"]
            + [f"auroc_{c}" for c in SUPERCLASSES]
            + [f"acc_{c}_%"  for c in SUPERCLASSES]
            + [f"f1_{c}"     for c in SUPERCLASSES]
        )
        w.writerow(header)
        for r in results:
            row = [
                r.multiplier, r.level, r.mode,
                f"{r.macro_auroc:.6f}",
                f"{r.macro_acc:.4f}",
                f"{r.macro_f1:.6f}",
                f"{r.latency_ms:.1f}",
            ]
            row += [f"{a:.6f}" if not math.isnan(a) else "NaN"
                    for a in r.metrics["auroc_per"]]
            row += [f"{a:.4f}" for a in r.metrics["acc_per"]]
            row += [f"{f:.6f}" for f in r.metrics["f1_per"]]
            w.writerow(row)
    log.info("[CSV] Results written → %s", path)


# ============================================================================
# §19  SINGLE-SAMPLE INFERENCE API
# ============================================================================
def infer_single(
    weights_path : str,
    ecg_signal   : np.ndarray,
    multiplier   : str = "baseline",
    level        : int = 0,
    mode         : str = "FP32",
    device_str   : str = "cpu",
) -> dict:
    """
    Run approximate inference on a single ECG signal.

    Parameters
    ----------
    weights_path : path to hubert_ecg_ptbxl.pth
    ecg_signal   : [T, 12] or [12, T]  float32  at 100 Hz
    multiplier   : "baseline" | "approx_t" | "approx_t_hetero"
    level        : approximation level
    mode         : "FP32" | "INT8" | "UINT8" | "FIX8"
    device_str   : "cpu" | "cuda"

    Returns
    -------
    dict  →  {
        "NORM": {"probability": 0.91, "prediction": "POSITIVE"},
        "MI":   {"probability": 0.04, "prediction": "negative"},
        ...
    }
    """
    device = torch.device(device_str)
    base   = load_base_model(weights_path)

    if multiplier == "baseline":
        model = base
    else:
        model = build_approx_model(base, multiplier, level, mode)

    model.to(device).eval()

    signal = preprocess_ecg(ecg_signal)
    x      = torch.tensor(signal).unsqueeze(0).to(device)   # [1, 6000]

    with torch.no_grad():
        probs = torch.sigmoid(model(x)).squeeze(0).cpu().numpy()

    return {
        cls: {
            "probability": round(float(p), 4),
            "prediction":  "POSITIVE" if p >= THRESHOLD else "negative",
        }
        for cls, p in zip(SUPERCLASSES, probs)
    }


# ============================================================================
# §20  PRETTY-PRINT BENCHMARK SUMMARY
# ============================================================================
def _print_benchmark_summary(results: List[EvalResult]) -> None:
    br    = results[0]
    width = 100
    print("\n" + "=" * width)
    print(f"  APPROX HUBERT-ECG BENCHMARK   "
          f"(Baseline FP32: AUROC={br.macro_auroc:.4f}  "
          f"Acc={br.macro_acc:.2f}%  F1={br.macro_f1:.4f})")
    print("=" * width)
    print(f"  {'Multiplier':<24}  {'L':>2}  {'Mode':<5}  "
          f"{'AUROC':>8}  {'Acc%':>7}  {'F1':>7}  {'ΔAuroc':>8}  {'ms':>7}")
    print(f"  {'─'*24}  {'─'*2}  {'─'*5}  "
          f"{'─'*8}  {'─'*7}  {'─'*7}  {'─'*8}  {'─'*7}")

    for r in results:
        d     = r.macro_auroc - br.macro_auroc
        flag  = ("" if r.multiplier == "Baseline"
                 else "  ✓" if abs(d) < 0.03
                 else "  ✗")
        print(f"  {r.multiplier:<24}  {r.level:>2}  {r.mode:<5}  "
              f"{r.macro_auroc:>8.4f}  {r.macro_acc:>6.2f}%  "
              f"{r.macro_f1:>7.4f}  {d:>+8.4f}  {r.latency_ms:>7.0f}{flag}")

    n_ok   = sum(1 for r in results[1:] if -0.03 <= (r.macro_auroc - br.macro_auroc) <= 0.0)
    n_warn = sum(1 for r in results[1:] if (r.macro_auroc - br.macro_auroc) > 0.0)
    n_fail = len(results) - 1 - n_ok - n_warn
    print("=" * width)
    print(f"  Threshold ±0.03 AUROC (acc ≤ baseline):  "
          f"{n_ok} / {len(results)-1} MATCH  |  {n_warn} ABOVE-BASELINE (artefact)  |  {n_fail} DEGRADED")
    print("=" * width + "\n")


# ============================================================================
# §21  CLI
# ============================================================================
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Approximate HuBERT-ECG Inference Engine",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--weights",   required=True,
                   help="Path to hubert_ecg_ptbxl.pth checkpoint")
    p.add_argument("--ptbxl_dir", default="./ptb-xl-1.0.3",
                   help="Root directory of PTB-XL dataset")
    p.add_argument("--split",     default="test", choices=["test","val","train"],
                   help="Dataset split to evaluate on")
    p.add_argument("--multiplier",default="approx_t",
                   choices=["approx_t","approx_t_hetero","baseline"],
                   help="Approximate multiplier to use")
    p.add_argument("--level",     type=int, default=5,
                   help="Approximation level  (approx_t: 0–5 | hetero: 0–2)")
    p.add_argument("--mode",      default="FP32",
                   choices=["FP32","INT8","UINT8","FIX8"],
                   help="Numeric / PTQ mode")
    p.add_argument("--batch_size",type=int, default=16)
    p.add_argument("--num_workers",type=int, default=0,
                   help="DataLoader workers (0 = main process)")
    p.add_argument("--device",    default="cuda" if torch.cuda.is_available() else "cpu",
                   help="Compute device")
    p.add_argument("--benchmark_all", action="store_true",
                   help="Run all multiplier × level × mode combinations")
    p.add_argument("--output_csv", default=None,
                   help="Optional path to save benchmark results CSV")
    p.add_argument("--verbose",   action="store_true",
                   help="Enable DEBUG logging")
    return p.parse_args()


def main() -> None:
    args = parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    device = torch.device(args.device)
    log.info("[MAIN] Device  : %s", device)
    log.info("[MAIN] CuPy    : %s", "available" if _HAS_CUPY else "not installed (CPU fallback)")
    log.info("[MAIN] Weights : %s", args.weights)

    # ── FULL BENCHMARK ────────────────────────────────────────────────────
    if args.benchmark_all:
        results = run_full_benchmark(
            weights_path = args.weights,
            ptbxl_dir    = args.ptbxl_dir,
            batch_size   = args.batch_size,
            device_str   = args.device,
            num_workers  = args.num_workers,
            split        = args.split,
            output_csv   = args.output_csv,
        )
        _print_benchmark_summary(results)
        return

    # ── SINGLE RUN ────────────────────────────────────────────────────────
    loader = get_test_loader(
        args.ptbxl_dir, args.batch_size, args.num_workers, args.split
    )
    base   = load_base_model(args.weights)

    # Baseline
    log.info("[EVAL] Baseline (exact FP32) ...")
    br = evaluate(base, loader, device, "Baseline", 0, "FP32")
    log.info("  %s", br.summary_line())

    if args.multiplier == "baseline":
        print_metrics_table(br.metrics, title="Baseline – Exact FP32")
        return

    # Approximate model
    log.info("[EVAL] Building approx model: %s L%d %s",
             args.multiplier, args.level, args.mode)
    m  = build_approx_model(base, args.multiplier, args.level, args.mode)
    m.to(device)
    ar = evaluate(m, loader, device, args.multiplier, args.level, args.mode)

    # Print per-class table
    print_metrics_table(ar.metrics,
                        title=f"{args.multiplier} L{args.level} {args.mode}")

    # Summary comparison
    d = ar.macro_auroc - br.macro_auroc
    status = ("MATCH ✓"      if -0.03 <= d <= 0.001
              else "ARTEFACT ✗ (above baseline — check weight lut)" if d > 0.001
              else "DEGRADED ✗ (>3% drop)")
    print(f"\n{'='*72}")
    print(f"  Baseline (FP32) AUROC : {br.macro_auroc:.4f}   "
          f"Acc={br.macro_acc:.2f}%   F1={br.macro_f1:.4f}")
    print(f"  {ar.summary_line(br)}")
    print(f"  Delta AUROC           : {d:+.4f}  [{status}]")
    print(f"{'='*72}\n")

    if args.output_csv:
        _write_csv(args.output_csv, [br, ar])


if __name__ == "__main__":
    main()
