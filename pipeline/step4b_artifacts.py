"""STEP 4b - page artifacts a real deed has besides running text, drawn after the text is placed. Switched on by a `page_content` block in the config.
 * photo block   : a passport-photo frame (grey silhouette, never a real face) and two thumb boxes per party, in space reserved by the layout step
 * site plan     : a hand-sketched plot outline with the four neighbours, sizes and a north arrow, built from the deed's own facts, in reserved space
 * page number   : "पृष्ठ २ / ७" in the bottom margin, with small initials
 * registrar seal: a round seal with the office name set around the ring, usually beside the endorsement
Every readable label is a scored word with its own kind (photo_label, plan_label, page_number), so a reader can be scored on it separately.
All random draws come from their own stream (seeded by the page seed): a config without `page_content` produces exactly the same pages as before.
"""
import random
from .step3_layout import wrap_words
from .imaging import place
from .assets import tint
from .step4_compose import INK, _hex, _rgb_from_hex
from .hindi_numbers import to_devanagari_digits

PC_DEFAULTS = {"photo_p": 0.30, "plan_p": 0.20, "photo_h": 230, "plan_h": 330, "page_number_p": 0.85, "initials_p": 0.6,
               "seal_p_endorsed": 0.7, "seal_p_other": 0.15}


def layout_choice(pc, seed):
    """Which reserved block the layout makes room for on this page: none, photos or plan. Own stream, same seed in layout and compose."""
    rng = random.Random(f"pc_block|{seed}"); r = rng.random()
    if r < pc["photo_p"]: return "photos"
    if r < pc["photo_p"] + pc["plan_p"]: return "plan"
    return "none"


def _size(c, hi): return max(15.0, min(c.fs * 0.85, hi))


def _silhouette(w, h, tone):
    return (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="#d4d6d8"/><stop offset="1" stop-color="#9ea2a6"/></linearGradient></defs>'
            f'<rect width="{w}" height="{h}" fill="url(#g)"/><circle cx="{w/2}" cy="{h*0.38}" r="{w*0.2}" fill="{tone}"/>'
            f'<path d="M{w*0.1},{h} C{w*0.12},{h*0.68} {w*0.32},{h*0.6} {w/2},{h*0.6} C{w*0.68},{h*0.6} {w*0.88},{h*0.68} {w*0.9},{h} Z" fill="{tone}"/></svg>')


def add_photo_block(c, rng, zone):
    zx0, zy0, zx1, zy1 = zone; zw = zx1 - zx0
    col = c.ink; size = _size(c, 20)
    for k, (label, fx) in enumerate((("विक्रेता", 0.27), ("क्रेता", 0.73))):
        pw, ph = 118, 148; bw = 84
        tone = rng.choice(["#4a4d52", "#55585d", "#3f4247"])
        inner = (f'<div style="position:relative;width:{pw + 18 + bw}px;height:{ph + 40}px">'
                 f'<div style="position:absolute;left:0;top:0;width:{pw}px;height:{ph}px;border:1.5px solid {col};overflow:hidden">{_silhouette(pw, ph, tone)}</div>'
                 f'<div style="position:absolute;left:0;top:{ph + 6}px;width:{pw}px;text-align:center"><span class="w">{label}</span></div>')
        for j, cap in enumerate((["बायाँ", "अंगूठा"], ["दायाँ", "अंगूठा"])):
            top = j * 92
            inner += (f'<div style="position:absolute;left:{pw + 18}px;top:{top}px;width:{bw}px;height:70px;border:1.5px solid {col}"></div>'
                      f'<div style="position:absolute;left:{pw + 18}px;top:{top + 72}px;width:{bw}px;text-align:center;font-size:0.8em">'
                      + " ".join(f'<span class="w">{w}</span>' for w in cap) + "</div>")
        inner += "</div>"
        cx = zx0 + zw * fx + rng.uniform(-14, 14); cy = (zy0 + zy1) / 2 + rng.uniform(-6, 6)
        im, ws, poly = c.snippet_place(inner, size, _rgb_from_hex(col), cx, cy, angle=rng.uniform(-0.8, 0.8), opacity=rng.uniform(0.85, 1.0),
                                       kind="photo_label", scored=True, width=pw + 18 + bw + 4)
        ox, oy = cx - im.width / 2, cy - im.height / 2
        for j in range(2):                                  # a thumb print inside the boxes, sometimes
            if rng.random() < (0.8 if j == 0 else 0.5):
                a = c.lib.pick("thumbprints", rng)
                if a:
                    img = tint(a.load(), INK[rng.choice(["blueblack", "purple", "black"])])
                    pp = place(c.base, img, ox + 8 + pw + 18 + bw / 2 + rng.uniform(-6, 6), oy + 8 + j * 92 + 35 + rng.uniform(-5, 5), width=rng.uniform(46, 58),
                               angle=rng.uniform(-25, 25), opacity=rng.uniform(0.75, 0.95))
                    c.add("thumbprint", pp, False, asset=a.name, slot="box")
    return "photos"


def add_site_plan(c, rng, zone):
    zx0, zy0, zx1, zy1 = zone; zw, zh = zx1 - zx0, zy1 - zy0
    g = c.rec["entities"]; b = g.get("boundaries") or {}
    Wd, Hd = int(min(zw, 860)), int(zh - 18); col = c.ink; size = _size(c, 22)
    l, r_, t, bt = 170, Wd - 170, 70, Hd - 62
    j = lambda: rng.uniform(-9, 9)
    pts = [(l + j(), t + j()), (r_ + j(), t + j()), (r_ + j(), bt + j()), (l + j(), bt + j())]
    path = " ".join(f"{x:.0f},{y:.0f}" for x, y in pts)
    road = rng.choice(["उत्तर", "दक्षिण", "पूर्व", "पश्चिम"])
    svg = f'<svg width="{Wd}" height="{Hd}" style="position:absolute;left:0;top:0"><polygon points="{path}" fill="none" stroke="{col}" stroke-width="2.4" stroke-linejoin="round"/>'
    if road == "दक्षिण": svg += f'<line x1="{l-60}" y1="{bt+22}" x2="{r_+60}" y2="{bt+22}" stroke="{col}" stroke-width="1.4"/><line x1="{l-60}" y1="{bt+34}" x2="{r_+60}" y2="{bt+34}" stroke="{col}" stroke-width="1.4"/>'
    elif road == "उत्तर": svg += f'<line x1="{l-60}" y1="{t-22}" x2="{r_+60}" y2="{t-22}" stroke="{col}" stroke-width="1.4"/><line x1="{l-60}" y1="{t-34}" x2="{r_+60}" y2="{t-34}" stroke="{col}" stroke-width="1.4"/>'
    na_x, na_y = Wd - 60, 34                                  # north arrow
    svg += f'<line x1="{na_x}" y1="{na_y+30}" x2="{na_x}" y2="{na_y-10}" stroke="{col}" stroke-width="2"/><polygon points="{na_x-7},{na_y} {na_x},{na_y-14} {na_x+7},{na_y}" fill="{col}"/></svg>'
    def lab(txt, x, y, w, extra=""):
        return (f'<div style="position:absolute;left:{x:.0f}px;top:{y:.0f}px;width:{w}px;{extra}">' + " ".join(f'<span class="w">{q}</span>' for q in txt.split()) + "</div>")
    h = lab("भूखंड का नक्शा", 4, 2, 260, "font-weight:700")
    cx_ = (l + r_) / 2
    h += lab(f"उत्तर: {b.get('उत्तर', '')}", cx_ - 200, t - 52, 400, "text-align:center") if road != "उत्तर" else ""
    h += lab(f"दक्षिण: {b.get('दक्षिण', '')}", cx_ - 200, bt + 14, 400, "text-align:center") if road != "दक्षिण" else ""
    h += lab(f"पश्चिम: {b.get('पश्चिम', '')}", 2, (t + bt) / 2 - 24, l - 14, "text-align:right")
    h += lab(f"पूर्व: {b.get('पूर्व', '')}", r_ + 14, (t + bt) / 2 - 24, Wd - r_ - 20)
    if road in ("उत्तर", "दक्षिण"):
        h += lab("सड़क", cx_ - 30, (t - 30) if road == "उत्तर" else (bt + 36), 80, "text-align:center")
    h += lab(f"{g.get('property_label', '')}", cx_ - 150, (t + bt) / 2 - 40, 300, "text-align:center;font-weight:700")
    h += lab(f"क्षेत्रफल {g.get('area', '')}", cx_ - 150, (t + bt) / 2 + 2, 300, "text-align:center")
    ln, wd = rng.randint(30, 90), rng.randint(20, 60)
    fmt = (lambda n: to_devanagari_digits(n)) if g.get("numerals") == "devanagari" else str
    h += lab(f"{fmt(ln)} फीट", cx_ - 40, (t if road != "उत्तर" else t) + 8, 90, "text-align:center;font-size:0.85em")
    h += lab(f"{fmt(wd)} फीट", l + 8, (t + bt) / 2 + 40, 100, "font-size:0.85em")
    inner = f'<div style="position:relative;width:{Wd}px;height:{Hd}px">{svg}{h}</div>'
    cx = (zx0 + zx1) / 2 + rng.uniform(-8, 8); cy = (zy0 + zy1) / 2 + rng.uniform(-4, 4)
    c.snippet_place(inner, size, _rgb_from_hex(col), cx, cy, angle=rng.uniform(-0.8, 0.8), opacity=rng.uniform(0.85, 1.0), kind="plan_label", scored=True, width=Wd + 4)
    return "plan"


def add_page_number(c, rng, pc):
    g = c.rec["entities"]; n = rng.randint(2, 9); k = rng.randint(1, n)
    fmt = (lambda v: to_devanagari_digits(v)) if g.get("numerals") == "devanagari" else str
    text = f"पृष्ठ {fmt(k)} / {fmt(n)}" if rng.random() < 0.7 else f"{fmt(k)} / {fmt(n)}"
    mb = c.H - c.rec["slots"]["footer"][3]                    # bottom margin below the footer zone
    if mb < 36: return None
    y = c.H - min(mb * 0.5, 44); x = rng.choice([c.cx1 - 70, (c.cx0 + c.cx1) / 2, c.cx1 - 70]) + rng.uniform(-10, 10)
    c.snippet_place(" ".join(f'<span class="w">{q}</span>' for q in text.split(" ")), min(c.fs * 0.8, 22), _rgb_from_hex(c.ink), x, y,
                    angle=rng.uniform(-0.8, 0.8), opacity=rng.uniform(0.8, 0.95), kind="page_number", scored=True)
    if rng.random() < pc["initials_p"]:
        a = c.lib.pick("signatures", rng)
        if a:
            im = tint(a.load(), INK[rng.choice(["black", "blueblack", "blue"])])
            ix = x - rng.uniform(110, 150) if x > (c.cx0 + c.cx1) / 2 else x + rng.uniform(110, 150)
            poly = place(c.base, im, ix, y + rng.uniform(-4, 4), width=rng.uniform(46, 66), angle=rng.uniform(-15, 15), opacity=rng.uniform(0.8, 1.0))
            c.add("initials", poly, False, asset=a.name)
    return text


def add_seal(c, rng, endorsed):
    g = c.rec["entities"]; col = rng.choice(["blueblack", "purple", "red", "blue"]); k = INK[col]; kx = _hex(k); S = 230
    yr = g.get("registration", {}).get("year", "")
    ring = f"उप-निबंधक कार्यालय  •  {g.get('district', '')}  •"
    svg = (f'<svg width="{S}" height="{S}" viewBox="0 0 {S} {S}"><circle cx="115" cy="115" r="108" fill="none" stroke="{kx}" stroke-width="4"/>'
           f'<circle cx="115" cy="115" r="101" fill="none" stroke="{kx}" stroke-width="1.5"/><circle cx="115" cy="115" r="58" fill="none" stroke="{kx}" stroke-width="2.5"/>'
           f'<defs><path id="rg" d="M115,115 m-80,0 a80,80 0 1,1 160,0 a80,80 0 1,1 -160,0"/></defs>'
           f'<text font-size="16" font-weight="700" fill="{kx}" font-family="{c.face}"><textPath href="#rg" startOffset="0">{ring}</textPath></text>'
           f'<text x="115" y="112" text-anchor="middle" font-size="22" font-weight="700" fill="{kx}" font-family="{c.face}">पंजीकृत</text>'
           f'<text x="115" y="138" text-anchor="middle" font-size="18" fill="{kx}" font-family="{c.face}">{yr}</text></svg>')
    f = c.rec["slots"]["footer"]
    x = c.cx1 - rng.uniform(40, 110) if endorsed else rng.uniform(c.cx0 + 100, c.cx1 - 100)
    y = f[3] - rng.uniform(60, 120)
    im, ws, poly = c.snippet_place(svg, 18, k, x, y, angle=rng.uniform(-20, 20), opacity=rng.uniform(0.7, 0.92), kind="reg_seal", scored=False, width=S + 4)
    return col


def add_artifacts(c, orig_cfg):
    pc = {**PC_DEFAULTS, **orig_cfg["page_content"]}
    rng = random.Random(f"pc2|{c.rec['seed']}"); out = {}
    zone = c.rec["slots"].get("photo_zone")
    if zone:
        ext = (c.rec.get("page") or {}).get("ext") or {}
        out["block"] = add_photo_block(c, rng, zone) if ext.get("pc_block") == "photos" else add_site_plan(c, rng, zone)
    if rng.random() < pc["page_number_p"]: out["page_number"] = add_page_number(c, rng, pc)
    endorsed = bool(c.rec.get("composition_footer_mode") == "endorsement")
    out["seal"] = add_seal(c, rng, endorsed) if rng.random() < (pc["seal_p_endorsed"] if endorsed else pc["seal_p_other"]) else None
    return out
