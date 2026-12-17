"""Make a fixed, stratified review set of pages (default 100) and a manifest, contact sheet and zip for someone to go through by eye.

  python tools/make_review_set.py --run-id review100 [--count 100] [--workers 2]

Mix (for 100): 10 clean | 27 one dial | 24 two dials | 24 all three medium | 15 all three heavy.
Damage levels are assigned per page through degrade.families.schedule; layouts follow the config's own mix.
Photograph frames are off (page_content.photo_p = 0)."""
import argparse, csv, json, random, subprocess, sys, zipfile
from itertools import product
from pathlib import Path
import yaml
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "config" / "hindi_sale_deed_v7_readable.yaml"


def build_schedule():
    rows = []
    add = lambda g, s, p, i: rows.append((g, {"scan": s, "paper": p, "ink": i}))
    for _ in range(10): add("clean", 0, 0, 0)
    for d in range(3):                                           # one dial: levels 1,2,3 x 3 pages
        for lv in (1, 2, 3):
            for _ in range(3): add("one dial", *[lv if k == d else 0 for k in range(3)])
    for a, b in ((0, 1), (0, 2), (1, 2)):                        # two dials: mostly 1-2, a few 3
        for la, lb in ((1, 1), (1, 2), (2, 1), (2, 2), (1, 1), (2, 2), (3, 1), (1, 3)):
            v = [0, 0, 0]; v[a], v[b] = la, lb; add("two dials", *v)
    for _ in range(3):
        for v in product((1, 2), repeat=3): add("three dials, medium", *v)
    heavy = [v for v in product((1, 2, 3), repeat=3) if max(v) == 3 and not (v[0] == 3 and v[2] == 3)]    # never scan 3 with ink 3 (the text disappears)
    heavy.remove((1, 1, 3))                                      # 16 combinations, keep 15
    for v in heavy: add("three dials, heavy", *v)
    random.Random(7).shuffle(rows)
    return rows


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run-id", default="review100"); ap.add_argument("--count", type=int, default=100); ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    cfg = yaml.safe_load(BASE.read_text()); rows = build_schedule()
    assert a.count <= len(rows), "the schedule has 100 pages"
    cfg["page_content"]["photo_p"] = 0.0
    cfg["degrade"]["families"] = {"enabled": True, "schedule": [r[1] for r in rows]}
    tmp = ROOT / "config" / f"_{a.run_id}.yaml"; tmp.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    try:
        subprocess.run([sys.executable, "main.py", "generate", "--config", str(tmp), "--run-id", a.run_id, "--count", str(a.count), "--workers", str(a.workers), "--verify"], cwd=ROOT, check=True)
    finally:
        tmp.unlink(missing_ok=True)
    run = ROOT / "runs" / a.run_id; out = run / "review"; (out / "images").mkdir(parents=True, exist_ok=True)
    man = []; thumbs = []
    for n in range(a.count):
        pid = f"doc_{n:07d}"; pg = run / "pages" / pid
        lab = json.loads((pg / "06_label.json").read_text()); comp = json.loads((pg / "04_composed.json").read_text())
        lay = json.loads((pg / "03_layout.json").read_text()); ext = lay["page"].get("ext") or {}
        art = (comp.get("composition") or {}).get("artifacts") or {}; dg = lab.get("difficulty") or {}
        fam = (json.loads((pg / "05_degraded.json").read_text())["degradation"].get("families")) or {}
        ver = json.loads((pg / "07_verify.json").read_text()) if (pg / "07_verify.json").exists() else {}
        failed = [k for k, v in (ver.get("checks") or {}).items() if isinstance(v, dict) and v.get("pass") is False]
        img = Image.open(pg / "05_degraded.png").convert("RGB"); img.save(out / "images" / f"{pid}.jpg", quality=90)
        t = img.copy(); t.thumbnail((300, 420)); thumbs.append((pid, t))
        man.append({"id": pid, "group": rows[n][0], "scan": fam.get("scan"), "paper": fam.get("paper"), "ink": fam.get("ink"),
                    "tables": bool(ext.get("tables")), "dense": bool(ext.get("dense")), "box": bool(ext.get("box")),
                    "words": len(lab["words"]), "font_size": lab["style"].get("font_size"), "size": "x".join(map(str, lab["size"])),
                    "site_plan": art.get("block") == "plan", "seal": bool(art.get("seal")), "page_number": art.get("page_number") or "",
                    "difficulty": dg.get("score"), "band": dg.get("class"), "failed_checks": ";".join(failed)})
    with open(out / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(man[0])); w.writeheader(); w.writerows(man)
    cols = 6; cw, ch = 300, 450; rws = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw, rws * ch), "white"); d = ImageDraw.Draw(sheet)
    for i, (pid, t) in enumerate(thumbs):
        x, y = (i % cols) * cw, (i // cols) * ch; sheet.paste(t, (x + 4, y + 20)); d.text((x + 6, y + 4), pid[-3:] + "  " + "/".join(str(man[i][k]) for k in ("scan", "paper", "ink")), fill="black")
    sheet.save(out / "contact_sheet.jpg", quality=85)
    z = run / f"{a.run_id}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(out.rglob("*")):
            if p.is_file(): zf.write(p, p.relative_to(out))
    print("wrote", z, "failed pages:", [m["id"] for m in man if m["failed_checks"]])


if __name__ == "__main__":
    main()
