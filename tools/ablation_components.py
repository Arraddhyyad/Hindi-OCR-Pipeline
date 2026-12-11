#!/usr/bin/env python3
"""Component ablation: which parts of the pipeline matter to a reader? Same seeds in every arm, one component changed at a time.

  python tools/ablation_components.py --list
  python tools/ablation_components.py --count 40 --backend tesseract --workers 2          # generate + score + summary
  python tools/ablation_components.py --count 40 --no-score                                # only generate the pages (look at them, or score later)
  python tools/ablation_components.py --count 40 --arms c0_full,c2_no_new_realism

Printed-page arms use config/hindi_sale_deed_v4_dense.yaml (c0_full is the reference); handwriting arms use config/hindi_sale_deed_v4_handwriting.yaml (h2 is its reference).
Arms (each = reference + one change):
  c1_no_header_footer_stamps   no header banner, footer, stamps, overlapping text, ticks/marks or margin notes
  c2_no_new_realism            no tape, stain images, scan-of-a-scan, low resolution
  c2b_no_stage8_9              no scan-of-a-scan, no low resolution (tape and stains stay)
  c3a/b/c damage level         every page at damage level 1 / 3 / 5 only
  c4a..d layout                normal pages only / dense small print / small central box / table pages
  h0 / h1 / h2 handwriting     plain handwriting font / per-word tilt, shift, size / plus ink fading and uneven spacing
Output: runs/ablation/ablation_components_<backend>.md and .csv. Pages are generated into runs/abl_<arm>/ (re-runs skip finished arms).
"""
import argparse, copy, csv, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ablation as ab
from ablation import ROOT, OUT, load, generate, score, pooled


def arms():
    base = load("config/hindi_sale_deed_v4_dense.yaml")
    hand = load("config/hindi_sale_deed_v4_handwriting.yaml")
    def with_(b, f):
        c = copy.deepcopy(b); f(c); return c
    def comp(**kw): return lambda c: c["compose"].update(kw)
    def real(**kw): return lambda c: c["degrade"]["realism"].update(kw)
    def stage(k): return lambda c: c["degrade"]["staged"].update(stage_weights={k: 1.0})
    def dense(**kw): return lambda c: c["dense"].update(kw)
    def jit(**kw): return lambda c: c["handwriting"]["jitter"].update(kw)
    zero = dict(angle_deg=0.0, dy_em=0.0, scale=0.0, alpha=[1.0, 1.0], skew_deg=0.0, gap_em=0.0, line_dy_em=0.0, line_angle_deg=0.0)
    def plain(c):
        c["handwriting"]["jitter"] = dict(zero); c["handwriting"]["messy"] = [1.0, 1.0]
    def mild(c):
        c["handwriting"]["jitter"] = dict(angle_deg=1.1, dy_em=0.035, scale=0.05, alpha=[0.82, 1.0], skew_deg=2.5, gap_em=0.14, line_dy_em=0.03, line_angle_deg=0.5)
    hand_only = lambda c: c.update(page_style={"printed": 0.0, "hybrid": 0.0, "handwritten": 1.0})
    def h(f):
        def g(c): hand_only(c); f(c)
        return g
    return {
        "c0_full": base,
        "c1_no_header_footer_stamps": with_(base, comp(header_mode={"none": 1.0}, footer_mode={"none": 1.0}, p_text_stamp=0.0, p_overlap_text=0.0, marks=[0, 0], notes=[0, 0])),
        "c2_no_new_realism": with_(base, real(tape=False, stain_assets=False, scan_of_scan=False, low_dpi=False)),
        "c2b_no_stage8_9": with_(base, real(scan_of_scan=False, low_dpi=False)),
        "c3a_damage_level1": with_(base, stage(1)), "c3b_damage_level3": with_(base, stage(3)), "c3c_damage_level5": with_(base, stage(5)),
        "c4a_layout_normal": with_(base, dense(p=0.0, tables_p=0.0)),
        "c4b_layout_dense": with_(base, dense(p=1.0, box_p=0.0, tables_p_dense=0.0)),
        "c4c_layout_box": with_(base, dense(p=1.0, box_p=1.0, tables_p_dense=0.0)),
        "c4d_layout_tables": with_(base, dense(p=0.0, tables_p=1.0)),
        "h0_plain_font": with_(hand, h(plain)), "h1_jitter": with_(hand, h(mild)), "h2_jitter_ink": with_(hand, hand_only),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=40); ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--backend", default="tesseract"); ap.add_argument("--arms"); ap.add_argument("--list", action="store_true")
    ap.add_argument("--no-score", action="store_true")
    a = ap.parse_args(); A = arms()
    if a.list:
        print("\n".join(A)); return
    names = a.arms.split(",") if a.arms else list(A)
    results = {}; out_root = OUT / ("bench_comp_" + a.backend)
    for n in names:
        run = generate(n, A[n], a.count, a.workers)
        if not a.no_score: results[n] = score(n, run, a.backend, out_root)
    if a.no_score: print("pages generated; scoring skipped"); return
    refs = {"c": "c0_full", "h": "h2_jitter_ink"}
    lines = [f"# Component ablation ({a.backend}, {a.count} pages per arm, same seeds)", "", "CER = letters wrong per 100 (missed + extra). Delta = mean change in page CER against the reference of the group (c0_full for c*, h2_jitter_ink for h*), page by page.", "",
             "| arm | pages | CER | missed | extra | WER | failed (CER>50%) | mean delta page CER |", "|---|---|---|---|---|---|---|---|"]
    csv_rows = []
    for n in names:
        p = pooled(results[n]); ref = results.get(refs[n[0]]); bm = {r["page"]: float(r["CER"]) for r in ref} if ref else {}
        d = [float(r["CER"]) - bm[r["page"]] for r in results[n] if r["page"] in bm]
        dm = f"{sum(d) / len(d) * 100:+.1f} pts" if d and n != refs[n[0]] else "-"
        lines.append(f"| {n} | {p['pages']} | {p['CER']*100:.1f}% | {p['missed']*100:.1f}% | {p['extra']*100:.1f}% | {p['WER']*100:.1f}% | {p['failed']*100:.0f}% | {dm} |")
        csv_rows.append({"arm": n, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in p.items()}, "delta_vs_reference_pts": dm})
    fn = OUT / f"ablation_components_{a.backend}.md"; fn.parent.mkdir(parents=True, exist_ok=True)
    fn.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(OUT / f"ablation_components_{a.backend}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0])); w.writeheader(); w.writerows(csv_rows)
    print("\n".join(lines)); print(f"\nsaved {fn}")


if __name__ == "__main__":
    main()
