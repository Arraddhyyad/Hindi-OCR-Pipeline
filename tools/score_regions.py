#!/usr/bin/env python3
"""Score a reader per region type (body text, table, header, footer, signature labels ...), using the word boxes and kinds we saved with every page.

  python tools/score_regions.py --run runs/abl_c0_full --lang hin --limit 40 --out runs/ablation/regions_c0
  python tools/score_regions.py --run runs/abl_c0_full --run runs/abl_c4d_layout_tables --lang hin        # several runs, pooled
  python tools/score_regions.py --selftest                                                                  # check the matching logic without a reader

How it works: Tesseract reads the damaged page (05_degraded.png) and returns word boxes. Every scored label word (visible, not covered) is matched with the reader words whose
centre falls inside its box (plus a little margin); the matched text is compared with the label word. Reader words outside every label box are ignored, so this measures
what the reader gets wrong inside each region, not the extra text it invents.
Output: <out>/regions_by_kind.md/.csv (per region kind) and regions_by_layout.md/.csv (page layout x region kind). Letters wrong per 100 = edit distance / label letters.
"""
import argparse, csv, json, random, re, subprocess, sys
from collections import defaultdict
from pathlib import Path

PUNCT = re.compile(r"[\s।॥.,;:!?()\[\]{}\"'“”‘’\-–—/\\|_*]+")
KINDS = ("body", "title", "table", "header_text", "footer_text", "sig_label", "stamp_text", "correction", "page_number", "photo_label", "plan_label")


def norm(s): return PUNCT.sub("", s)


def edit(a, b):
    if a == b: return 0
    if not a: return len(b)
    if not b: return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1): cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def tesseract_words(img, lang, psm=3):
    """[(x0, y0, x1, y1, text)] from Tesseract's TSV output (word level)."""
    r = subprocess.run(["tesseract", str(img), "-", "-l", lang, "--psm", str(psm), "tsv"], capture_output=True, timeout=300)
    if r.returncode != 0: raise RuntimeError(r.stderr.decode("utf-8", "replace")[:300])
    out = []
    for line in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
        p = line.split("\t")
        if len(p) < 12 or p[0] != "5" or not p[11].strip(): continue
        x, y, w, h = map(int, p[6:10]); out.append((x, y, x + w, y + h, p[11].strip()))
    return out


def layout_of(page_dir):
    try: ext = json.load(open(page_dir / "03_layout.json", encoding="utf-8"))["page"].get("ext") or {}
    except Exception: return "normal"
    ps = ext.get("page_style")
    if ps in ("handwritten", "hybrid"): return ps
    if ext.get("box"): return "small box"
    if ext.get("dense"): return "small print"
    if ext.get("tables"): return "with tables"
    return "normal"


def match_page(label_words, reader_words, margin=0.12):
    """Yield (kind, label_text, matched_text) for every clear scored label word."""
    for w in label_words:
        if not w.get("scored") or w.get("kind") not in KINDS: continue
        if w.get("visible", 1) < 0.99 or w.get("occluded", 0) > 0.05: continue
        x0, y0, x1, y1 = w["bbox"]; mx, my = (x1 - x0) * margin, (y1 - y0) * margin
        hit = [(rx0, t) for rx0, ry0, rx1, ry1, t in reader_words if x0 - mx <= (rx0 + rx1) / 2 <= x1 + mx and y0 - my <= (ry0 + ry1) / 2 <= y1 + my]
        yield w["kind"], w["text"], "".join(t for _, t in sorted(hit))


def summarize(rows, key):
    agg = defaultdict(lambda: [0, 0, 0, 0])      # words, exact, letters, wrong letters
    for r in rows:
        a = agg[key(r)]; L = norm(r["label"]); M = norm(r["read"])
        if not L: continue
        a[0] += 1; a[1] += (L == M); a[2] += len(L); a[3] += min(edit(L, M), len(L))
    return {k: dict(words=v[0], exact=v[1] / max(1, v[0]), wrong_per_100=100 * v[3] / max(1, v[2])) for k, v in sorted(agg.items())}


def write(out, name, tab, headers, keyname):
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(headers + ["words", "words read exactly %", "letters wrong per 100"])
        for k, v in tab.items(): w.writerow(list(k if isinstance(k, tuple) else (k,)) + [v["words"], round(100 * v["exact"], 1), round(v["wrong_per_100"], 1)])
    lines = ["| " + " | ".join(headers + ["words", "read exactly", "letters wrong per 100"]) + " |", "|" + "---|" * (len(headers) + 3)]
    for k, v in tab.items(): lines.append("| " + " | ".join(list(k if isinstance(k, tuple) else (k,)) + [str(v["words"]), f"{100 * v['exact']:.0f}%", f"{v['wrong_per_100']:.1f}"]) + " |")
    (out / f"{name}.md").write_text(f"# {keyname}\n\n" + "\n".join(lines) + "\n", encoding="utf-8"); print(f"\n{keyname}\n" + "\n".join(lines))


def selftest():
    rng = random.Random(0); rows = []
    for i in range(300):
        kind = rng.choice(["body", "table", "header_text"]); text = "".join(rng.choice("कखगघचछजझटठडढ") for _ in range(rng.randint(3, 8)))
        w = {"text": text, "bbox": [10, 10, 80, 40], "kind": kind, "scored": True}
        read = text if kind != "table" else "".join(c if rng.random() > 0.3 else "x" for c in text)       # only tables are corrupted (30% of letters)
        rows.append({"kind": kind, "label": text, "read": next(m for _, _, m in match_page([w], [(12, 12, 78, 38, read)]))})
    s = summarize(rows, lambda r: r["kind"]); print({k: round(v["wrong_per_100"], 1) for k, v in s.items()})
    assert s["body"]["wrong_per_100"] == 0 and s["header_text"]["wrong_per_100"] == 0 and 20 < s["table"]["wrong_per_100"] < 40, s
    print("selftest ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="append"); ap.add_argument("--lang", default="hin"); ap.add_argument("--psm", type=int, default=3)
    ap.add_argument("--limit", type=int); ap.add_argument("--out", default="runs/ablation/regions"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest: return selftest()
    rows = []
    for run in a.run or []:
        pages = sorted(p for p in (Path(run) / "pages").glob("doc_*") if (p / "05_degraded.png").exists())[:a.limit]
        for i, p in enumerate(pages, 1):
            words = json.load(open(p / "05_degraded.json", encoding="utf-8"))["words_all"]; lay = layout_of(p)
            for kind, lab, read in match_page(words, tesseract_words(p / "05_degraded.png", a.lang, a.psm)): rows.append({"kind": kind, "label": lab, "read": read, "layout": lay})
            print(f"\r{Path(run).name}: page {i}/{len(pages)}", end="", flush=True)
    out = Path(a.out)
    write(out, "regions_by_kind", summarize(rows, lambda r: r["kind"]), ["region"], "Reader error by region type")
    write(out, "regions_by_layout", summarize(rows, lambda r: (r["layout"], r["kind"])), ["page layout", "region"], "Reader error by page layout and region type")


if __name__ == "__main__":
    main()
