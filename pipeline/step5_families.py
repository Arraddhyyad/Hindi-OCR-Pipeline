"""Damage as three independent controls (optional; the staged ladder in step5_degrade.py is untouched).

A real page is hurt in three different ways, and each one has its own look:
  scan   HOW IT WAS CAPTURED   0 none | 1 flatbed scan (tilt, grain, specks, light blur)  | 2 poor scan or photocopy (more blur, low resolution, uneven light)
                                | 3 phone photo (perspective, bent page, shadow, low resolution)
  paper  THE SHEET ITSELF      0 none | 1 yellowed with age and darker edges | 2 + stains, a fold, a torn edge | 3 + brown spots, tape, heavier tears
  ink    THE WRITING           0 none | 1 ink thinned or thickened, soft fading | 2 + patchy ink, blots | 3 + streaks, writing from the back showing through
Each family has its own strength 0..3 and they combine freely, so a clean page, a stained but sharp page and a sharp-but-faded page all exist.
What each level contains is fixed (not a coin flip), so a level always looks like its name. Only the details (where, how big) are random, drawn from
private per-op streams that do not depend on the other families, so changing one family leaves the other families' marks in the same places.
"""
import random

import cv2
import numpy as np
from PIL import Image

from . import step5_degrade as D
from .step5_degrade import State, _rect

FAMILIES = ("scan", "paper", "ink")
STRENGTH = {"scan": {0: 0.0, 1: 0.8, 2: 1.2, 3: 1.7}, "paper": {0: 0.0, 1: 0.6, 2: 1.0, 3: 1.6}, "ink": {0: 0.0, 1: 0.8, 2: 1.15, 3: 1.45}}     # passed to the ops as `sev` (each family has its own scale)
NAMES = {"scan": {0: "no capture damage", 1: "flatbed scan", 2: "poor scan or photocopy", 3: "phone photo"},
         "paper": {0: "fresh paper", 1: "yellowed", 2: "stained, folded, torn", 3: "badly aged"},
         "ink": {0: "crisp ink", 1: "thin or faded ink", 2: "patchy ink and blots", 3: "streaked ink, show-through"}}


def op_paper_age(st, rng, nrng, sev):
    """Yellow-brown paper with darker edges and (stronger levels) brown spots. Colour change only: it does not move or hide any word."""
    a = st.img; H, W = a.shape[:2]; s = min(1.0, sev / 1.6)
    tint = np.array([1.0, 1 - 0.14 * s - 0.05, 1 - 0.40 * s - 0.08], np.float32)             # level 1 is already clearly cream; level 3 is brown-yellow
    out = a * (1 - (1 - tint)[None, None, :] * 1.0)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.minimum.reduce([xx / W, 1 - xx / W, yy / H, 1 - yy / H]) / 0.5                      # 0 at the edge, 1 in the middle
    ragged = D._noise_field(nrng, H, W, 60) * 0.06
    edge = np.clip(1 - (d + ragged) / (0.22 + 0.08 * s), 0, 1) ** 1.5
    if getattr(st, "soft_edges", False):                                                        # wear is patchy: some stretches of the border darken, others hardly at all
        patch = 0.35 + 0.65 * np.clip(D._noise_field(nrng, H, W, 220) * 0.5 + 0.5, 0, 1)
        edge = edge * patch
    out = out * (1 - 0.30 * s * edge[..., None] * np.array([0.35, 0.60, 1.0], np.float32)[None, None, :])
    n = int(rng.uniform(25, 45) * s) if s > 0.9 else 0                                         # brown spots (foxing) only at level 3
    for _ in range(n):
        cx, cy, r = rng.randint(0, W - 1), rng.randint(0, H - 1), rng.uniform(1.5, 5.0) * (W / 1240.0)
        col = (0.55 + rng.uniform(-.05, .05), 0.40 + rng.uniform(-.05, .05), 0.22)
        m = np.zeros((H, W), np.float32); cv2.circle(m, (cx, cy), max(1, int(r)), 1.0, -1); m = cv2.GaussianBlur(m, (0, 0), 1.2)
        out = out * (1 - m[..., None] * 0.55) + np.array(col, np.float32)[None, None, :] * m[..., None] * 0.55
    st.img = np.clip(out, 0, 1).astype(np.float32); st.log.append({"op": "paper_age", "level_strength": round(s, 2)})


def op_scanner_tone(st, sev):
    """The flat, slightly grey look of a scanner: colours pulled toward grey, contrast stretched a little."""
    a = st.img; g = a.mean(axis=2, keepdims=True); k = min(0.55, 0.22 * sev)
    out = a * (1 - k) + g * k; out = np.clip((out - 0.5) * (1 + 0.12 * sev) + 0.5 - 0.02 * sev, 0, 1)
    st.img = out.astype(np.float32); st.log.append({"op": "scanner_tone"})


def degrade_page_families(composed: Image.Image, rec: dict, lib, cfg: dict, key: str, levels: dict, paired: bool = True):
    """Same return shape as degrade_page_staged. `levels` = {"scan": 0..3, "paper": 0..3, "ink": 0..3}."""
    lv = {f: int(levels.get(f, 0)) for f in FAMILIES}
    dcfg = cfg.get("degrade", {}); rl = dcfg.get("realism") or {}
    R = lambda name: random.Random(f"{key}|{name}")
    N = lambda name: np.random.default_rng(R(name + "|np").randrange(2**31))
    seed_of = lambda op: R(op + "|seed").randrange(2**31)
    img = np.asarray(composed.convert("RGB")).astype(np.float32) / 255.0
    items = []
    for k_ in ("words_all", "elements", "lines"):
        for it in rec.get(k_, []):
            it.setdefault("poly", _rect(it["bbox"])); items.append(it)
    st = State(img, img.copy() if paired else None, items)
    v = R("scan_bg").choice([0.04, 0.96, 0.5]); st.scan_bg = (v, v, v)
    st.cap_tear = bool(rl.get("cap_tear", False))
    st.irregular_tear = bool(rl.get("irregular_tear", False)); st.organic_marks = bool(rl.get("organic_marks", False)); st.soft_edges = bool(rl.get("soft_edges", False))
    use_aug = dcfg.get("use_augraphy", True)
    s_scan, s_paper, s_ink = (STRENGTH[f][lv[f]] for f in FAMILIES)

    # ---- INK: the writing itself (before the paper is aged, so stains lie on top of faded ink)
    if lv["ink"] >= 1:
        from . import hard_effects
        st.img = cv2.dilate(st.img, np.ones((2, 2), np.uint8), iterations=1); st.log.append({"op": "ink_thinned"})      # dark strokes get thinner
        hard_effects.ink_fade(st, R("hard_fade"), N("hard_fade"), s_ink)
    if lv["ink"] >= 2:
        if use_aug: D._aug(st, "InkMottling", seed=seed_of("ink_mottling"))
        D.op_blots(st, R("blots"), N("blots"), s_ink, lib)
    if lv["ink"] >= 3:
        from . import hard_effects
        if use_aug:
            D._aug(st, "LowInkRandomLines", seed=seed_of("low_ink_lines")); D._aug(st, "BleedThrough", seed=seed_of("bleed_through"))
        hard_effects.show_through(st, R("hard_st"), s_ink)

    # ---- PAPER: the sheet
    if lv["paper"] >= 1:
        op_paper_age(st, R("paper_age"), N("paper_age"), s_paper)
    if lv["paper"] >= 2:
        D.op_stain(st, R("stain"), N("stain"), s_paper)
        if rl.get("stain_assets"):
            from . import realism; realism.op_stain_assets(st, R("stain_asset"), N("stain_asset"), s_paper, lib)
        D.op_folds(st, R("folds"), N("folds"), s_paper, lib)
        D.op_tear(st, R("tear"), N("tear"), s_paper, lib)
    if lv["paper"] >= 3 and rl.get("tape"):
        from . import realism; realism.op_tape(st, R("tape"), N("tape"), s_paper, lib)

    # ---- SCAN / PHOTO: how it was captured (geometry last, so every word box moves with the page)
    if lv["scan"] >= 1:
        op_scanner_tone(st, s_scan)
        D.op_rotate(st, R("rotate"), N("rotate"), s_scan)
        if lv["scan"] >= 3:
            D.op_perspective(st, R("perspective"), N("perspective"), s_scan); D.op_bend(st, R("bend"), N("bend"), s_scan)
            D.op_shadow(st, R("shadow"), N("shadow"), s_scan)
        D.op_lighting(st, R("lighting"), N("lighting"), s_scan)
        D.op_specks(st, R("specks"), N("specks"), s_scan)
        if lv["scan"] >= 2:
            D.op_contrast(st, R("contrast"), N("contrast"), s_scan)
            D.op_resample(st, R("resample"), N("resample"), s_scan)
        D.op_blur(st, R("blur"), N("blur"), s_scan * (0.5 if lv["scan"] == 1 else 1.0))
        D.op_noise(st, R("noise"), N("noise"), s_scan)
        if use_aug and lv["scan"] >= 2: D._aug(st, "SubtleNoise", seed=seed_of("subtle_noise"))
        q = D.op_jpeg(st, R("jpeg"), N("jpeg"), s_scan)
        if lv["scan"] >= 2 and (rl.get("scan_of_scan") or rl.get("low_dpi")):
            from . import realism
            variant = None
            if rl.get("scan_of_scan"):
                pick = rl.get("scan_variant")
                if not pick and lv["scan"] == 2: pick = "flatbed_rescan"                       # level 2: a second flatbed pass
                if not pick:                                                                     # level 3: a harsher second copy; photocopy and fax only with ink at 2 or below
                    pool = ["phone_photo", "flatbed_rescan"] + (["photocopy"] if lv["ink"] <= 2 else [])
                    pick = R("scan_variant").choice(pool)
                variant = realism.op_scan_of_scan(st, R("scan_of_scan"), N("scan_of_scan"), s_scan, pick)
            if rl.get("low_dpi") and lv["scan"] >= 3 and variant not in ("photocopy", "fax", "halftone"):   # black and white copies already lose the fine detail
                dpi = rl.get("dpi")
                if not dpi and rl.get("min_final_px"):                                          # keep the smallest text readable after the shrink
                    small = float(rec["page"].get("font_size") or 20) * 0.84; need = 150.0 * rl["min_final_px"] / small
                    ok = [d for d in (72, 100, 120) if d >= need]
                    dpi = R("dpi_pick").choice(ok) if ok else (int(-(-need // 5) * 5) if need <= 140 else None)
                if dpi or not rl.get("min_final_px"):
                    realism.op_low_dpi(st, R("low_dpi"), N("low_dpi"), s_scan, dpi)
            q = D.op_jpeg(st, R("jpeg2"), N("jpeg2"), s_scan)
    else:
        q = 95                                                      # no capture damage: the page is saved as it is

    W, H = st.size
    for it in st.items:
        b = it["bbox"]; area = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
        iw = max(0, min(b[2], W) - max(b[0], 0)); ih = max(0, min(b[3], H) - max(b[1], 0))
        it["visible"] = round(min(1.0, iw * ih / area) * it.get("torn_visible", 1.0), 2)
    occ = [e for e in st.items if str(e.get("type", "")).startswith(D.OCCLUDERS)]
    for it in st.items:
        if it.get("kind") in ("body", "table", "title", "sig_label", "header_text", "footer_text", "correction", "page_number", "photo_label", "plan_label") and it.get("scored"):
            b = it["bbox"]; area = max(1e-6, (b[2] - b[0]) * (b[3] - b[1])); mx = 0.0
            for e in occ:
                e_b = e["bbox"]; ix = max(0, min(b[2], e_b[2]) - max(b[0], e_b[0])); iy = max(0, min(b[3], e_b[3]) - max(b[1], e_b[1]))
                mx = max(mx, ix * iy / area)
            it["occluded"] = round(min(1.0, mx), 2)
    out = Image.fromarray((np.clip(st.img, 0, 1) * 255).astype(np.uint8))
    target = Image.fromarray((np.clip(st.clean, 0, 1) * 255).astype(np.uint8)) if st.clean is not None else None
    meas = D.measure(np.asarray(out), np.asarray(target) if target is not None else None, st.items)
    total = sum(lv.values()); stage = 1 + round(4 * total / 9)                  # a 1..5 number kept for older readers of the label
    meta = {"severity": "light" if total <= 3 else ("medium" if total <= 6 else "heavy"), "stage": stage,
            "stage_name": " / ".join(f"{f} {lv[f]}" for f in FAMILIES), "families": lv, "ops": st.log, "final_size": [W, H],
            "jpeg_quality": q, "scan_background": round(st.scan_bg[0], 2), "measure": meas}
    return out, target, st.items, st.elements, meta
