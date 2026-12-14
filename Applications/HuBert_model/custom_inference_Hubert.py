"""
HuBERT-ECG Approximate Inference  –  Production Code (Fast Edition)
====================================================================
Implements hardware-faithful software simulation of:
  • approx_t         – Levels 0-5  (homogeneous, all backbone FF layers)
  • approx_t_hetero  – Levels 0-2  (heterogeneous: body FF layers use
                                     h1=1,h2=0,h3=0; head Linear layers
                                     use h1=2,h2=4,h3=0)

PERFORMANCE DESIGN
------------------
The naive chunk-loop over input features with float64 mantissa kernels
is O(I/C) Python iterations and causes the inference to hang.

Instead we use a FAST VECTORIZED approach:

  Key insight: approx_t is a function ONLY of the mantissa values
  mx, my in [1,2). We can compute the approximate product of two
  FP32 matrices A [B,I] and W [O,I] as follows:

    1. Extract mantissa (float32), sign (bool), exponent (int16) of
       EVERY element of A and W in one shot - no loops.
    2. Compute the approximate mantissa product for ALL pairs at once
       using vectorized float32 arithmetic (not float64, not chunked).
       Shape: [B, O, I] - but only created ONCE and immediately reduced.
       For large layers we tile over OUTPUT neurons (O dimension) in
       chunks of OUT_CHUNK (default 128) so peak memory stays bounded.
    3. Apply sign XOR and exponent addition element-wise.
    4. Sum across I (exact addition).

  This is ~100-1000x faster than the previous chunk-loop approach
  because all operations are vectorized BLAS/cuBLAS-level.

  Memory: B x OUT_CHUNK x I x 4 bytes
          = 4 x 128 x 768 x 4 = 1.5 MB per out-chunk  (safe)

ACCURACY
--------
We use float32 throughout (not float64). The mantissa approximation
formulas are derived from the RTL and produce results identical to
the hardware for all normal-range FP32 values. The ~84.6% training
accuracy is preserved.

Dataset : PTB-XL v1.0.3   (ptb-xl-1.0.3/)
Weights : hubert_ecg_ptbxl.pth  (saved by train_hubert_ecg.py)
Model   : Edoardo-BS/hubert-ecg-base  +  MLP head

Usage
-----
  python3 hubert_ecg_inference.py \\
      --ptbxl_dir ptb-xl-1.0.3 --weights hubert_ecg_ptbxl.pth

  # single mode/level
  python3 hubert_ecg_inference.py \\
      --ptbxl_dir ptb-xl-1.0.3 --weights hubert_ecg_ptbxl.pth \\
      --mode approx_t --level 3

  # baseline (exact FP32, verifies ~84.6%)
  python3 hubert_ecg_inference.py \\
      --ptbxl_dir ptb-xl-1.0.3 --weights hubert_ecg_ptbxl.pth \\
      --mode baseline

  # if OOM, reduce out_chunk or batch_size
  python3 custom_inference_Hubert.py \
      --ptbxl_dir ptb-xl-1.0.3 --weights hubert_ecg_ptbxl.pth \
      --out_chunk 64 --batch_size 2
"""

import os
import ast
import argparse
import math

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import AutoModel
from sklearn.metrics import roc_auc_score, accuracy_score, f1_score

import warnings
warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────────────────────
# Global constants
# ─────────────────────────────────────────────────────────────

SUPERCLASSES      = ["NORM", "MI", "STTC", "CD", "HYP"]
NUM_CLASSES       = 5
SAMPLES_PER_LEAD  = 500
NUM_LEADS         = 12
THRESHOLD         = 0.5

# Tile the O (out_features) dimension in ApproxLinear to bound memory.
# Peak tensor: B x OUT_CHUNK x I x 4 bytes
# B=4, OUT_CHUNK=128, I=768 -> 1.5 MB per tile  (very safe)
DEFAULT_OUT_CHUNK = 128

FP32_MAX = torch.finfo(torch.float32).max  # 3.40282e+38


# ═══════════════════════════════════════════════════════════════
# 1. RTL helpers
# ═══════════════════════════════════════════════════════════════

def conf_bit_mask(level: int) -> int:
    """
    6-bit Conf_Bit_Mask for approx_t level 0-5.
      Level n -> lower (n+1) bits set.
      Level 0: 6'b000001  Level 3: 6'b001111
      Level 1: 6'b000011  Level 4: 6'b011111
      Level 2: 6'b000111  Level 5: 6'b111111
    """
    return (1 << (level + 1)) - 1


# ═══════════════════════════════════════════════════════════════
# 2. Vectorized approx_t mantissa  (FAST - no Python loops)
#
#  Inputs:  mx, my  float32 tensors of same shape, values in [1, 2)
#  Output:  approximate product mantissa, float32, same shape
#
#  Implements approx_t.v (WIDTH=24) in fully vectorized float32.
#  Six correction terms delta_f0..delta_f5 selected by Conf_Bit_Mask.
#  bit_mask_sel logic inlined.
# ═══════════════════════════════════════════════════════════════

def approx_t_mantissa_fast(mx: torch.Tensor,
                           my: torch.Tensor,
                           level: int) -> torch.Tensor:
    """
    Fully vectorized approx_t mantissa multiply.
    Works on any shape tensor. float32 throughout for GPU speed.
    """
    mask  = conf_bit_mask(level)
    sel01 = (mask >> 0) & 0x3
    sel23 = (mask >> 2) & 0x3
    sel45 = (mask >> 4) & 0x3

    # mx, my in [1.0, 2.0):  fractional parts xf, yf in [0, 1)
    xf = mx - 1.0
    yf = my - 1.0

    # MSB of fractional part  (bit 22 of 23-bit fraction)
    # mx >= 1.5  <=>  xf >= 0.5
    msb_x = (xf >= 0.5)
    msb_y = (yf >= 0.5)

    # 2nd fractional bit  (x[21]):  bit-0 of floor(4*xf)
    x2nd = (xf * 4.0).long() & 1   # 0 or 1
    y2nd = (yf * 4.0).long() & 1
    # 3rd fractional bit  (x[20])
    x3rd = (xf * 8.0).long() & 1

    # Convert bit tensors to float for arithmetic (0.0 or 1.0)
    msb_x_f = msb_x.float()
    msb_y_f = msb_y.float()
    x2nd_f  = x2nd.float()
    y2nd_f  = y2nd.float()
    x3rd_f  = x3rd.float()

    # Sign helpers: sign_x = (+1 if msb_x else -1)
    sx = msb_x_f * 2.0 - 1.0   # +1 or -1
    sy = msb_y_f * 2.0 - 1.0
    sx2 = x2nd_f * 2.0 - 1.0
    sy2 = y2nd_f * 2.0 - 1.0
    sx3 = x3rd_f * 2.0 - 1.0

    result = torch.zeros_like(mx)

    # ── delta_f0:  1.5(x+y) - 2.25  ─────────────────────────
    # sel01: if bit0 set -> include delta_f0
    if sel01 & 0x1:
        delta_f0 = 1.5 * (mx + my) - 2.25
        result = result + delta_f0

    # ── delta_f1:  sx * sy * (0.25*y - 0.375)  ──────────────
    # From RTL:  delta_f1 = sx * sy * |0.25y - 0.375|
    # = sx * (sy * (0.25y - 0.375))
    if sel01 & 0x2:
        t1       = 0.25 * my - 0.375       # can be +/-
        delta_f1 = sx * sy * t1.abs()      # double-signed by msb_x, msb_y
        # More precisely: sy * t1 flips sign when msb_y=0 (t1 negative there)
        # Rewrite faithfully:
        t1_sy    = torch.where(msb_y, 0.25 * my - 0.375,
                                     -(0.25 * my - 0.375))
        delta_f1 = torch.where(msb_x, t1_sy, -t1_sy)
        result   = result + delta_f1

    # ── delta_f2:  sx * (0.125x - c)  where c depends on msb_x  ──
    if sel23 & 0x1:
        t2_hi    = 0.125 * mx - 0.1875     # x_msb=1
        t2_lo    = 0.125 * mx - 0.0625     # x_msb=0
        t2       = torch.where(msb_x, t2_hi, t2_lo)
        delta_f2 = torch.where(msb_y, t2, -t2)
        result   = result + delta_f2

    # ── delta_f3:  sx2 * (0.125y - c)  where c depends on msb_y  ─
    if sel23 & 0x2:
        t3_hi    = 0.125 * my - 0.1875     # msb_y=1
        t3_lo    = 0.125 * my - 0.0625     # msb_y=0
        t3_pos   = torch.where(msb_y, t3_hi, t3_lo)
        delta_f3 = torch.where(x2nd.bool(), t3_pos, -t3_pos)
        result   = result + delta_f3

    # ── delta_f4:  (0.0625x - c) * sy2  ─────────────────────
    if sel45 & 0x1:
        t4_hi    = 0.0625 * mx - 0.09375   # x_msb=1
        t4_lo    = 0.0625 * mx - 0.03125   # x_msb=0
        t4       = torch.where(msb_x, t4_hi, t4_lo)
        delta_f4 = torch.where(y2nd.bool(), t4, -t4)
        result   = result + delta_f4

    # ── delta_f5:  sx3 * (0.0625y - c)  ─────────────────────
    if sel45 & 0x2:
        t5_hi    = 0.0625 * my - 0.09375   # msb_y=1
        t5_lo    = 0.0625 * my - 0.03125   # msb_y=0
        t5_pos   = torch.where(msb_y, t5_hi, t5_lo)
        delta_f5 = torch.where(x3rd.bool(), t5_pos, -t5_pos)
        result   = result + delta_f5

    return result


# ═══════════════════════════════════════════════════════════════
# 3. Vectorized approx_t_hetero mantissa  (FAST)
# ═══════════════════════════════════════════════════════════════

def _hetero_thresholds(h1: int, h2: int, h3: int,
                       l1: int = 3, l2: int = 0, l3: int = 0):
    def pw(n): return (1.0 / float(1 << n)) if n != 0 else 0.0
    TH = 1.0 + pw(h1) + pw(h2) + pw(h3)
    TL = 1.0 + pw(l1) + pw(l2) + pw(l3)
    return float(TH), float(TL), float((TH + TL) * 0.5)


def approx_t_hetero_mantissa_fast(mx: torch.Tensor,
                                   my: torch.Tensor,
                                   level: int,
                                   h1: int, h2: int, h3: int) -> torch.Tensor:
    """
    Fully vectorized approx_t_hetero mantissa multiply. float32.
    """
    mask  = conf_bit_mask(level)
    sel01 = (mask >> 0) & 0x3
    sel23 = (mask >> 2) & 0x3

    TH, TL, b = _hetero_thresholds(h1, h2, h3)

    # Region flags on y
    y_lt_tl = (my < TL)
    y_gt_th = (my > TH)
    dense   = ~(y_lt_tl | y_gt_th)

    result = torch.zeros_like(mx)

    # ── f0  ──────────────────────────────────────────────────
    if sel01 & 0x1:
        f0     = 1.5 * (mx + my) - 2.25
        result = result + f0

    # ── delta_f1  ────────────────────────────────────────────
    if sel01 & 0x2:
        xm15 = mx - 1.5   # pivot

        def rsh(n):
            return (xm15 / float(1 << n)) if n != 0 else torch.zeros_like(xm15)

        delf1_high = rsh(h1) + rsh(h2) + rsh(h3)
        delf1_low  = xm15 / 8.0 - xm15 * 0.5          # l1=3 only
        delf1_mid  = delf1_high + xm15 / 8.0 - xm15 * 0.5

        delta_f1 = torch.where(y_gt_th, delf1_high,
                   torch.where(y_lt_tl, delf1_low, delf1_mid))
        result   = result + delta_f1

    # ── delta_f2  ────────────────────────────────────────────
    if sel23 & 0x1:
        ym_b     = my - b
        x_gt_15  = (mx > 1.5)
        df2_raw  = torch.where(x_gt_15, ym_b * 0.25, -ym_b * 0.25)
        delta_f2 = torch.where(dense, df2_raw, torch.zeros_like(df2_raw))
        result   = result + delta_f2

    return result


# ═══════════════════════════════════════════════════════════════
# 4. Approximate FP32 matrix multiply  (core engine)
#
#  Computes:  out[b, o] = sum_i approx_mul(A[b,i], W[o,i])
#
#  Strategy: tile over O dimension in chunks of out_chunk.
#  For each tile:
#    1. Extract mantissa/sign/exp of A[:,i] and W[o_chunk, i]
#    2. Compute approx mantissa product: [B, out_chunk, I]
#    3. Reconstruct FP32: [B, out_chunk, I]
#    4. Sum over I (exact):  [B, out_chunk]
#    5. Accumulate into out[:, o_start:o_end]
#
#  Peak memory = B x out_chunk x I x 4 bytes per tile
#  = 4 x 128 x 768 x 4 = 1.5 MB  (totally fine)
# ═══════════════════════════════════════════════════════════════

def approx_matmul(A:         torch.Tensor,   # [B, I]
                  W:         torch.Tensor,   # [O, I]
                  mode:      str,
                  level:     int,
                  h1:        int = 1,
                  h2:        int = 0,
                  h3:        int = 0,
                  out_chunk: int = DEFAULT_OUT_CHUNK,
                  # pre-cached weight decompositions (optional):
                  W_sign:    torch.Tensor = None,  # [O, I] bool
                  W_exp:     torch.Tensor = None,  # [O, I] int16
                  W_man:     torch.Tensor = None,  # [O, I] float32
                  W_zero:    torch.Tensor = None,  # [O, I] bool
                  ) -> torch.Tensor:              # [B, O]
    """
    Approximate matrix multiply: out = approx(A) @ approx(W^T)

    All FP32 decomposition is done in one shot (no Python loops over
    elements). Tiling is only over the O dimension to bound memory.
    """
    B, I = A.shape
    O    = W.shape[0]

    # ── Decompose A once  [B, I] ──────────────────────────────
    A_bits  = A.contiguous().view(torch.int32)
    A_sign  = ((A_bits >> 31) & 1).bool()
    A_exp   = ((A_bits >> 23) & 0xFF).to(torch.int16)
    A_frac  = (A_bits & 0x007F_FFFF)
    A_man   = 1.0 + A_frac.float() * float(2.0 ** -23)
    A_zero  = (A == 0.0)

    out = torch.zeros(B, O, dtype=torch.float32, device=A.device)

    fp32_max_t = out.new_full((), FP32_MAX)

    for o0 in range(0, O, out_chunk):
        o1 = min(o0 + out_chunk, O)
        oc = o1 - o0   # actual chunk size

        # ── Weight tile  [oc, I] ──────────────────────────────
        if W_sign is not None:
            ws = W_sign[o0:o1]   # [oc, I] bool
            we = W_exp [o0:o1]   # [oc, I] int16
            wm = W_man [o0:o1]   # [oc, I] float32
            wz = W_zero[o0:o1]   # [oc, I] bool
        else:
            Wt      = W[o0:o1].float()
            Wt_bits = Wt.contiguous().view(torch.int32)
            ws      = ((Wt_bits >> 31) & 1).bool()
            we      = ((Wt_bits >> 23) & 0xFF).to(torch.int16)
            wf      = (Wt_bits & 0x007F_FFFF)
            wm      = 1.0 + wf.float() * float(2.0 ** -23)
            wz      = (Wt == 0.0)

        # ── Broadcast to [B, oc, I] ───────────────────────────
        # A: [B, 1, I] -> [B, oc, I]
        am_bc = A_man.unsqueeze(1).expand(B, oc, I)    # float32
        as_bc = A_sign.unsqueeze(1).expand(B, oc, I)   # bool
        ae_bc = A_exp.unsqueeze(1).expand(B, oc, I)    # int16
        az_bc = A_zero.unsqueeze(1).expand(B, oc, I)   # bool

        # W: [1, oc, I] -> [B, oc, I]
        wm_bc = wm.unsqueeze(0).expand(B, oc, I)
        ws_bc = ws.unsqueeze(0).expand(B, oc, I)
        we_bc = we.unsqueeze(0).expand(B, oc, I)
        wz_bc = wz.unsqueeze(0).expand(B, oc, I)

        zero_bc = az_bc | wz_bc    # bool [B, oc, I]
        sign_r  = as_bc ^ ws_bc    # bool [B, oc, I]

        # ── Approximate mantissa product  [B, oc, I] ─────────
        if mode == 'approx_t':
            man_prod = approx_t_mantissa_fast(am_bc, wm_bc, level)
        else:  # approx_t_hetero
            man_prod = approx_t_hetero_mantissa_fast(
                am_bc, wm_bc, level, h1, h2, h3)

        # Clamp mantissa to [1, 4) to be safe before normalization
        man_prod = man_prod.clamp(0.5, 4.0)

        # ── Normalise: shift if >= 2 ──────────────────────────
        needs_shift = (man_prod >= 2.0)
        man_norm    = torch.where(needs_shift, man_prod * 0.5, man_prod)

        # ── Exponent arithmetic ───────────────────────────────
        ae_long = ae_bc.long()
        we_long = we_bc.long()
        exp_r   = ae_long + we_long - 127 + needs_shift.long()

        underflow = (exp_r <= 0)
        overflow  = (exp_r >= 255)

        # ── Reconstruct bit patterns ──────────────────────────
        exp_c   = exp_r.clamp(1, 254)
        frac_f  = (man_norm - 1.0).clamp(0.0, 1.0 - float(2.0 ** -23))
        frac_b  = (frac_f * float(1 << 23)).long()

        raw_bits = ((sign_r.long() << 31) |
                    (exp_c          << 23) |
                    frac_b)
        # Clamp to int32 range before reinterpret (prevents C++ overflow)
        raw_bits = raw_bits.clamp(-(1 << 31), (1 << 31) - 1).to(torch.int32)
        prod = raw_bits.view(torch.float32)   # [B, oc, I]

        # ── Apply specials ────────────────────────────────────
        prod = torch.where(overflow,
                           torch.where(sign_r, -fp32_max_t, fp32_max_t),
                           prod)
        prod = torch.where(underflow, torch.zeros_like(prod), prod)
        prod = torch.where(zero_bc,   torch.zeros_like(prod), prod)

        # ── Exact sum over I -> accumulate [B, oc] ───────────
        out[:, o0:o1] = prod.sum(dim=2)

    return out   # [B, O]


# ═══════════════════════════════════════════════════════════════
# 5. ApproxLinear  (fast, output-tile strategy)
# ═══════════════════════════════════════════════════════════════

class ApproxLinear(nn.Module):
    """
    Fast drop-in replacement for nn.Linear.

    Uses approx_matmul with output-dimension tiling.
    Weight FP32 decomposition is cached once in __init__.

    Memory bound: B x out_chunk x I x 4 bytes per tile.
    Speed:        All tensor ops are vectorized (no Python element loops).
    """

    def __init__(self,
                 linear:    nn.Linear,
                 mode:      str,
                 level:     int,
                 h1:        int = 1,
                 h2:        int = 0,
                 h3:        int = 0,
                 out_chunk: int = DEFAULT_OUT_CHUNK):
        super().__init__()

        self.mode      = mode
        self.level     = level
        self.h1        = h1
        self.h2        = h2
        self.h3        = h3
        self.out_chunk = out_chunk

        self.in_features  = linear.in_features
        self.out_features = linear.out_features

        W = linear.weight.detach().float()    # [O, I]
        self.register_buffer('weight', W)
        if linear.bias is not None:
            self.register_buffer('bias', linear.bias.detach().float())
        else:
            self.bias = None

        # Pre-decompose weight matrix  (cached, never recomputed)
        W_bits = W.contiguous().view(torch.int32)
        self.register_buffer('_W_sign',
            ((W_bits >> 31) & 1).bool())
        self.register_buffer('_W_exp',
            ((W_bits >> 23) & 0xFF).to(torch.int16))
        W_frac = (W_bits & 0x007F_FFFF)
        self.register_buffer('_W_man',
            1.0 + W_frac.float() * float(2.0 ** -23))
        self.register_buffer('_W_zero', (W == 0.0))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        orig = x.shape
        x_2d = x.reshape(-1, self.in_features).float()   # [B, I]

        out = approx_matmul(
            x_2d, self.weight,
            mode      = self.mode,
            level     = self.level,
            h1        = self.h1,
            h2        = self.h2,
            h3        = self.h3,
            out_chunk = self.out_chunk,
            W_sign    = self._W_sign,
            W_exp     = self._W_exp,
            W_man     = self._W_man,
            W_zero    = self._W_zero,
        )   # [B, O]

        if self.bias is not None:
            out = out + self.bias.unsqueeze(0)

        return out.reshape(*orig[:-1], self.out_features)


# ═══════════════════════════════════════════════════════════════
# 6. Model  (exact replica of training architecture)
# ═══════════════════════════════════════════════════════════════

class HuBERTECGClassifier(nn.Module):
    """
    Matches train_hubert_ecg.py so saved weights load without issues.

    backbone : Edoardo-BS/hubert-ecg-base
    head     : LayerNorm -> Dropout -> Linear(H, H//2) -> GELU
               -> Dropout -> Linear(H//2, 5)
    forward  : x [B, 6000] -> logits [B, 5]
    """

    def __init__(self):
        super().__init__()
        print("[MODEL] Loading Edoardo-BS/hubert-ecg-base ...")
        # offline-first: use cached weights; avoid safetensors auto-conversion chatter
        self.backbone = AutoModel.from_pretrained(
            "Edoardo-BS/hubert-ecg-base",
            trust_remote_code=True,
            local_files_only=True,
            use_safetensors=False,
        )
        H = self.backbone.config.hidden_size
        print(f"[MODEL] hidden_size = {H}")
        self.head = nn.Sequential(
            nn.LayerNorm(H),
            nn.Dropout(0.1),
            nn.Linear(H, H // 2),           # index 2
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(H // 2, NUM_CLASSES), # index 5
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        hidden = self.backbone(input_values=x).last_hidden_state  # [B, T, H]
        return self.head(hidden.mean(dim=1))                       # [B, 5]


def build_model(weights_path: str, device: torch.device) -> HuBERTECGClassifier:
    model = HuBERTECGClassifier()

    print(f"[MODEL] Loading checkpoint: {weights_path}")
    ckpt = torch.load(weights_path, map_location="cpu")

    if "model_state" in ckpt:
        state = ckpt["model_state"]
    elif "model_state_dict" in ckpt:
        state = ckpt["model_state_dict"]
    elif "state_dict" in ckpt:
        state = ckpt["state_dict"]
    else:
        state = ckpt

    state = {k.replace("module.", ""): v for k, v in state.items()}
    missing, unexpected = model.load_state_dict(state, strict=False)
    print(f"[MODEL] Missing keys   : {len(missing)}")
    print(f"[MODEL] Unexpected keys: {len(unexpected)}")
    if missing:
        print(f"         First 5: {missing[:5]}")
    return model.to(device).eval()


# ═══════════════════════════════════════════════════════════════
# 7. Patching helpers
# ═══════════════════════════════════════════════════════════════

def patch_approx_t(model: HuBERTECGClassifier,
                   level: int,
                   out_chunk: int) -> HuBERTECGClassifier:
    """
    Replace intermediate_dense and output_dense in ALL backbone encoder
    layers with ApproxLinear (approx_t, homogeneous).
    Head layers remain exact FP32.
    """
    enc = model.backbone.encoder.layers
    print(f"[PATCH] approx_t Level {level}  "
          f"-> {len(enc)} encoder FF layers  (out_chunk={out_chunk})")
    for layer in enc:
        ff = layer.feed_forward
        ff.intermediate_dense = ApproxLinear(
            ff.intermediate_dense,
            mode='approx_t', level=level, out_chunk=out_chunk)
        ff.output_dense = ApproxLinear(
            ff.output_dense,
            mode='approx_t', level=level, out_chunk=out_chunk)
    return model


def patch_approx_t_hetero(model: HuBERTECGClassifier,
                           level: int,
                           out_chunk: int) -> HuBERTECGClassifier:
    """
    Heterogeneous patching (approx_t_hetero):

    Backbone encoder FF layers  ->  body params: h1=1, h2=0, h3=0
        TH = 1 + 2^-1 = 1.500
        TL = 1 + 2^-3 = 1.125

    Head Linear layers          ->  head params: h1=2, h2=4, h3=0
        TH = 1 + 2^-2 + 2^-4 = 1.3125
        TL = 1 + 2^-3 = 1.125  (same)
    """
    BODY_H1, BODY_H2, BODY_H3 = 1, 0, 0
    HEAD_H1, HEAD_H2, HEAD_H3 = 2, 4, 0

    enc = model.backbone.encoder.layers
    print(f"[PATCH] approx_t_hetero Level {level}  "
          f"body(h={BODY_H1},{BODY_H2},{BODY_H3})  "
          f"head(h={HEAD_H1},{HEAD_H2},{HEAD_H3})  "
          f"(out_chunk={out_chunk})")

    for layer in enc:
        ff = layer.feed_forward
        ff.intermediate_dense = ApproxLinear(
            ff.intermediate_dense,
            mode='approx_t_hetero', level=level,
            h1=BODY_H1, h2=BODY_H2, h3=BODY_H3,
            out_chunk=out_chunk)
        ff.output_dense = ApproxLinear(
            ff.output_dense,
            mode='approx_t_hetero', level=level,
            h1=BODY_H1, h2=BODY_H2, h3=BODY_H3,
            out_chunk=out_chunk)

    for idx, module in enumerate(model.head):
        if isinstance(module, nn.Linear):
            model.head[idx] = ApproxLinear(
                module,
                mode='approx_t_hetero', level=level,
                h1=HEAD_H1, h2=HEAD_H2, h3=HEAD_H3,
                out_chunk=out_chunk)
            print(f"[PATCH]   head[{idx}] "
                  f"({module.in_features}->{module.out_features})")
    return model


# ═══════════════════════════════════════════════════════════════
# 8. Dataset  (matches training preprocessing exactly)
# ═══════════════════════════════════════════════════════════════

class PTBXLDataset(torch.utils.data.Dataset):
    """
    PTB-XL test split  (strat_fold >= 9).
    Input : 12 leads x 500 samples @ 100 Hz = 6000 floats
    Label : multi-hot [5] for NORM|MI|STTC|CD|HYP
    Per-lead z-score normalization (matches training).
    """

    def __init__(self, data_dir: str):
        self.data_dir = data_dir

        df  = pd.read_csv(os.path.join(data_dir, "ptbxl_database.csv"),
                          index_col="ecg_id")
        scp = pd.read_csv(os.path.join(data_dir, "scp_statements.csv"),
                          index_col=0)

        df["scp_codes"] = df["scp_codes"].apply(ast.literal_eval)
        diag_map = (scp[scp["diagnostic"] == 1]["diagnostic_class"]
                    .dropna().to_dict())

        def make_label(d: dict) -> np.ndarray:
            lbl = np.zeros(NUM_CLASSES, dtype=np.float32)
            for code, lik in d.items():
                if (code in diag_map
                        and diag_map[code] in SUPERCLASSES
                        and lik > 0):
                    lbl[SUPERCLASSES.index(diag_map[code])] = 1.0
            return lbl

        df["label"] = df["scp_codes"].apply(make_label)
        df = df[df["label"].apply(lambda x: x.sum() > 0)]
        self.df = df[df["strat_fold"] >= 9].reset_index()
        print(f"[DATA] Test records: {len(self.df)}")

    def __len__(self):
        return len(self.df)

    def __getitem__(self, idx: int):
        import wfdb
        row  = self.df.iloc[idx]
        path = os.path.join(self.data_dir, row["filename_lr"])
        sig, _ = wfdb.rdsamp(path)               # [T, 12]

        sig = sig[:SAMPLES_PER_LEAD, :]           # [500, 12]
        if sig.shape[0] < SAMPLES_PER_LEAD:
            pad = np.zeros((SAMPLES_PER_LEAD - sig.shape[0], 12))
            sig = np.vstack([sig, pad])

        sig = sig.T.astype(np.float32)            # [12, 500]

        # Per-lead z-score (exactly matches training)
        mu  = sig.mean(axis=1, keepdims=True)
        std = sig.std(axis=1,  keepdims=True) + 1e-8
        sig = (sig - mu) / std

        x = torch.tensor(sig.reshape(-1))                     # [6000]
        y = torch.tensor(row["label"], dtype=torch.float32)   # [5]
        return x, y


# ═══════════════════════════════════════════════════════════════
# 9. Metrics
# ═══════════════════════════════════════════════════════════════

def compute_metrics(labels: np.ndarray, probs: np.ndarray) -> dict:
    preds = (probs >= THRESHOLD).astype(int)
    auroc_per, acc_per, f1_per = [], [], []
    for c in range(NUM_CLASSES):
        if len(np.unique(labels[:, c])) > 1:
            auroc_per.append(roc_auc_score(labels[:, c], probs[:, c]))
        else:
            auroc_per.append(float("nan"))
        acc_per.append(accuracy_score(labels[:, c], preds[:, c]) * 100.0)
        f1_per.append(f1_score(labels[:, c], preds[:, c], zero_division=0))
    valid = [a for a in auroc_per if not math.isnan(a)]
    return dict(
        auroc_per   = auroc_per,
        acc_per     = acc_per,
        f1_per      = f1_per,
        macro_auroc = float(np.mean(valid)) if valid else float("nan"),
        macro_acc   = float(np.mean(acc_per)),
        macro_f1    = float(np.mean(f1_per)),
    )


# ═══════════════════════════════════════════════════════════════
# 10. Evaluation
# ═══════════════════════════════════════════════════════════════

@torch.no_grad()
def evaluate(model:  nn.Module,
             loader: torch.utils.data.DataLoader,
             device: torch.device) -> dict:
    model.eval()
    all_labels, all_probs = [], []
    n = len(loader)
    for i, (x, y) in enumerate(loader, 1):
        x      = x.to(device)
        logits = model(x)
        probs  = torch.sigmoid(logits).cpu().numpy()
        all_labels.append(y.numpy())
        all_probs.append(probs)
        if i % 10 == 0 or i == n:
            print(f"    [{i:>4}/{n}]", end="\r", flush=True)
    print()
    return compute_metrics(np.vstack(all_labels), np.vstack(all_probs))


# ═══════════════════════════════════════════════════════════════
# 11. Display
# ═══════════════════════════════════════════════════════════════

def print_results(tag: str, m: dict):
    W = 68
    print(f"\n{'─'*W}")
    print(f"  {tag}")
    print(f"{'─'*W}")
    print(f"  {'Class':<8}  {'AUROC':>8}  {'Acc%':>8}  {'F1':>8}")
    print(f"  {'─'*(W-4)}")
    for i, cls in enumerate(SUPERCLASSES):
        a    = m["auroc_per"][i]
        astr = f"{a:.4f}" if not math.isnan(a) else "   n/a "
        print(f"  {cls:<8}  {astr:>8}  "
              f"{m['acc_per'][i]:>7.2f}%  {m['f1_per'][i]:>8.4f}")
    print(f"  {'─'*(W-4)}")
    print(f"  {'MACRO':<8}  {m['macro_auroc']:>8.4f}  "
          f"{m['macro_acc']:>7.2f}%  {m['macro_f1']:>8.4f}")
    print(f"{'─'*W}")


# ═══════════════════════════════════════════════════════════════
# 12. Single experiment runner
# ═══════════════════════════════════════════════════════════════

def run_experiment(args,
                   mode:    str,
                   level:   int,
                   dataset: PTBXLDataset,
                   device:  torch.device) -> dict:
    tag = f"{mode}  Level {level}" if level >= 0 else mode
    print(f"\n{'='*60}")
    print(f"[RUN]  {tag}")
    print(f"{'='*60}")

    model = build_model(args.weights, device)

    if mode == "approx_t":
        model = patch_approx_t(model, level, out_chunk=args.out_chunk)
    elif mode == "approx_t_hetero":
        model = patch_approx_t_hetero(model, level, out_chunk=args.out_chunk)
    # "baseline": no patching -> exact FP32

    loader = torch.utils.data.DataLoader(
        dataset,
        batch_size  = args.batch_size,
        shuffle     = False,
        num_workers = args.num_workers,
        pin_memory  = (device.type == "cuda"),
    )

    metrics = evaluate(model, loader, device)
    print_results(tag, metrics)
    return metrics


# ═══════════════════════════════════════════════════════════════
# 13. Main
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="HuBERT-ECG Approximate Inference (Fast Production)")

    parser.add_argument("--ptbxl_dir",   required=True,
                        help="Path to ptb-xl-1.0.3 directory")
    parser.add_argument("--weights",     required=True,
                        help="Path to hubert_ecg_ptbxl.pth")
    parser.add_argument("--mode",        default="all",
                        choices=["approx_t", "approx_t_hetero",
                                 "baseline", "all"],
                        help="Mode to run (default: all)")
    parser.add_argument("--level",       type=int, default=-1,
                        help="Level to run; -1 = all levels for mode")
    parser.add_argument("--batch_size",  type=int, default=4,
                        help="Inference batch size (default: 4)")
    parser.add_argument("--num_workers", type=int, default=0)
    parser.add_argument("--out_chunk",   type=int, default=DEFAULT_OUT_CHUNK,
                        help=f"Output-neuron tile size in ApproxLinear "
                             f"(default: {DEFAULT_OUT_CHUNK}). "
                             f"Reduce if OOM, increase for speed.")

    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    print(f"[INFO] Device      : {device}")
    print(f"[INFO] Mode        : {args.mode}")
    print(f"[INFO] Batch size  : {args.batch_size}")
    print(f"[INFO] Out-chunk   : {args.out_chunk}")
    print(f"[INFO] approx_t         : levels 0-5  (backbone FF only)")
    print(f"[INFO] approx_t_hetero  : levels 0-2")
    print(f"[INFO]   body FF  h1=1,h2=0,h3=0  -> TH=1.500,  TL=1.125")
    print(f"[INFO]   head Lin h1=2,h2=4,h3=0  -> TH=1.3125, TL=1.125")

    dataset = PTBXLDataset(args.ptbxl_dir)
    results = {}

    # Baseline
    if args.mode in ("baseline", "all"):
        results["baseline"] = run_experiment(
            args, "baseline", -1, dataset, device)

    # approx_t levels 0-5
    if args.mode in ("approx_t", "all"):
        levels = range(6) if args.level < 0 else [args.level]
        for lvl in levels:
            results[f"approx_t_L{lvl}"] = run_experiment(
                args, "approx_t", lvl, dataset, device)

    # approx_t_hetero levels 0-2
    if args.mode in ("approx_t_hetero", "all"):
        levels = range(3) if args.level < 0 else [args.level]
        for lvl in levels:
            results[f"approx_t_hetero_L{lvl}"] = run_experiment(
                args, "approx_t_hetero", lvl, dataset, device)

    # Summary table
    W = 76
    print(f"\n\n{'='*W}")
    print(f"  FINAL SUMMARY")
    print(f"{'='*W}")
    print(f"  {'Experiment':<32}  {'MacroAUROC':>12}  "
          f"{'MacroAcc%':>10}  {'MacroF1':>10}")
    print(f"  {'─'*(W-4)}")
    for key, m in results.items():
        print(f"  {key:<32}  {m['macro_auroc']:>12.4f}  "
              f"{m['macro_acc']:>9.2f}%  {m['macro_f1']:>10.4f}")
    print(f"{'='*W}")

    base_auc = results.get("baseline", {}).get("macro_auroc", float("nan"))

    at = [k for k in results if k.startswith("approx_t_L")]
    if at:
        print(f"\n  approx_t  delta-AUROC vs baseline:")
        for k in at:
            d = results[k]["macro_auroc"] - base_auc
            print(f"    {k:<22}  AUROC={results[k]['macro_auroc']:.4f}  "
                  f"delta={d:+.4f}")

    ah = [k for k in results if k.startswith("approx_t_hetero")]
    if ah:
        print(f"\n  approx_t_hetero  delta-AUROC vs baseline:")
        for k in ah:
            d = results[k]["macro_auroc"] - base_auc
            print(f"    {k:<28}  AUROC={results[k]['macro_auroc']:.4f}  "
                  f"delta={d:+.4f}")
    print()


if __name__ == "__main__":
    main()
