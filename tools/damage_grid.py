#!/usr/bin/env python3
"""Look at the three damage controls (scan, paper, ink), one at a time, on the same pages.

  python tools/damage_grid.py --count 3            # generates runs/abl_dg_<family><level>/ and writes runs/ablation/damage_grid_<page>.jpg
  python tools/damage_grid.py --combos             # also the three families all at 3 and a mixed page

Rows = the three families, columns = strength 0 (none) to 3. Every picture is the same page (same seed), so what changes is only that one control.
"""
import argparse, copy, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ablation import ROOT, OUT, load, generate
from PIL import Image, ImageDraw


def cfg_for(levels):
    c = load("config/hindi_sale_deed_v4_dense.yaml"); c = copy.deepcopy(c)
    c["dense"].update(p=0.0, tables_p=0.0); c["page_style"] = {"printed": 1.0, "hybrid": 0.0, "handwritten": 0.0}
    c["skip_assets"] = list(c.get("skip_assets") or []) + ["paper_01", "paper_cream_foxed_dots", "paper_cream_light", "paper_heavily_worn_foxed", "paper_water_stained_cracked",
                                                            "paper_yellow_brown_aged", "paper_yellow_brown_dark_edges", "paper_yellow_ring_stains_card", "paper_yellow_stained_border"]    # one clean sheet, so strength 0 really is fresh paper
    c["degrade"]["families"] = {"enabled": True, "levels": levels}
    return c


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--count", type=int, default=3); ap.add_argument("--workers", type=int, default=2); ap.add_argument("--combos", action="store_true")
    a = ap.parse_args()
    runs = {("clean", 0): generate("dg_000", cfg_for({"scan": 0, "paper": 0, "ink": 0}), a.count, a.workers)}
    for fam in ("scan", "paper", "ink"):
        for k in (1, 2, 3): runs[(fam, k)] = generate(f"dg_{fam}{k}", cfg_for({"scan": 0, "paper": 0, "ink": 0, fam: k}), a.count, a.workers)
    if a.combos:
        runs[("all", 3)] = generate("dg_all3", cfg_for({"scan": 3, "paper": 3, "ink": 3}), a.count, a.workers)
        runs[("mix", 0)] = generate("dg_mix", cfg_for({"scan": 1, "paper": 3, "ink": 2}), a.count, a.workers)
    cw, ch = 520, 680
    for i in range(a.count):
        pid = f"doc_{i:07d}"
        im = lambda key: Image.open(runs[key] / "pages" / pid / "05_degraded.png").convert("RGB").resize((cw, ch))
        sheet = Image.new("RGB", (cw * 4 + 150, ch * 3 + 40), "white"); d = ImageDraw.Draw(sheet)
        for r, fam in enumerate(("scan", "paper", "ink")):
            d.text((8, 40 + r * ch + ch // 2), fam.upper(), fill="black")
            for c in range(4):
                sheet.paste(im(("clean", 0) if c == 0 else (fam, c)), (150 + c * cw, 40 + r * ch)); d.text((150 + c * cw + 6, 14), f"strength {c}", fill="black")
        OUT.mkdir(parents=True, exist_ok=True); sheet.save(OUT / f"damage_grid_{pid}.jpg", quality=88); print("wrote", OUT / f"damage_grid_{pid}.jpg")


if __name__ == "__main__":
    main()
