#!/usr/bin/env python3
"""Render the compact profile's SVGs (dark + light) from data.json, languages.json, live.json
(all written by fetch.py) and copy.json (the strings), then refresh the numbers in README.md.

Writes assets/<name>-dark.svg and assets/<name>-light.svg:
  name      the name, and the calendar's count under it (left half of the first row)
  cal       a small isometric contribution calendar from the real data (right half of the first row)
  made      what the code is made of: languages by code size, one line
  shipped   what shipped: releases, installer downloads, stars, one line

The first row and the stats row are each two images that sit side by side on a desktop and
stack on a phone, so the text never shrinks below its drawn size there.
Monochrome frame, one green accent. Pure standard library; no external fonts, images or scripts.

README.md numbers sit between markers, e.g. <!--n:stars:horosa-skill-->615<!--/n-->; the four
header images get fresh alt text and widths.
usage: python3 src/render.py
"""
import datetime as dt, json, math, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "assets"
README = HERE.parent / "README.md"
PROSE = {"MDX", "Markdown"}  # article text (AI Wiki), not code: left out of the codebase bar
ROW_H = 262            # height of both halves of the first row

SANS = ('-apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, "PingFang SC", '
        '"Noto Sans CJK SC", "Microsoft YaHei", sans-serif')
MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace'

THEMES = {
    "dark": dict(
        text="#E6EDF3", muted="#8D96A0", faint="#6E7681", line="#30363D", accent="#3FB950", bg="#0D1117",
        # calendar: neutral tiles rising into green
        ramp=["#1C2229", "#1D3A28", "#1A5A33", "#1F7D3F", "#2EA04B", "#4CC46A", "#A6EDB8"],
        plinth=("#161B22", "#11161C", "#0B0F14"), rim="#3D444D", shade=(.70, .50), glow="#3FB950",
        lang=["#C9D1D9", "#8D96A0", None, "#5C6570", "#444C56", "#363D46", "#2B3139", "#22272E"],
    ),
    "light": dict(
        text="#1F2328", muted="#59636E", faint="#8C959F", line="#D1D9E0", accent="#1A7F37", bg="#FFFFFF",
        ramp=["#E6EAEE", "#CDEBD5", "#9AD7AB", "#5CBB79", "#2E9A4E", "#1A7F37", "#0F5A27"],
        plinth=("#F3F5F7", "#E2E7EB", "#D0D7DE"), rim="#B4BEC8", shade=(.86, .72), glow="#2EA043",
        lang=["#1F2328", "#59636E", None, "#8C959F", "#AEB6BE", "#C6CCD2", "#D6DBE0", "#E4E8EC"],
    ),
}
THRESH = [0, 1, 3, 6, 11, 21, 41]  # contribution count -> ramp level


def f1(v):
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def shade(hex_, k):
    """Multiply an #rrggbb colour by k (k<1 darker, k>1 lighter, clamped)."""
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    if k <= 1:
        r, g, b = (round(c * k) for c in (r, g, b))
    else:
        r, g, b = (round(c + (255 - c) * (k - 1)) for c in (r, g, b))
    return "#%02X%02X%02X" % (min(r, 255), min(g, 255), min(b, 255))


def svg(w, h, body, t, title, extra_css=""):
    css = (f"<style>text{{font-family:{SANS};}}.mono{{font-family:{MONO};}}"
           f".tx{{fill:{t['text']};}}.mu{{fill:{t['muted']};}}.fa{{fill:{t['faint']};}}.ac{{fill:{t['accent']};}}"
           f"{extra_css}@media (prefers-reduced-motion: reduce){{*{{animation:none!important;}}}}</style>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{esc(title)}"><title>{esc(title)}</title>{css}{body}</svg>\n')


def text_w(s, size, mono=False, bold=False):
    """Rough advance width; errs wide so lines keep ~10% slack across platforms."""
    if mono:
        return len(s) * size * .62
    narrow = sum(c in "il.,:;'|!·ftjrI1 " for c in s)
    wide = sum(c in "MWmw@%" or ord(c) > 0x2E80 for c in s)
    per = .56 if bold else .53
    return size * (per * (len(s) - narrow - wide) + .32 * narrow + .88 * wide)


# ---------------------------------------------------------------- isometric calendar

def load_days():
    """The calendar through yesterday: today is still being counted, so it is left out."""
    cal = json.loads((HERE / "data.json").read_text())["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    last = max(d["date"] for wk in cal["weeks"] for d in wk["contributionDays"])
    weeks = []
    for wk in cal["weeks"]:
        days = [d for d in wk["contributionDays"] if d["date"] < last]
        if days:
            weeks.append(days)
    return weeks


def cal_facts(weeks):
    days = [d for w in weeks for d in w]
    first, last = (dt.date.fromisoformat(days[i]["date"]) for i in (0, -1))
    return {"total": f'{sum(d["contributionCount"] for d in days):,}', "date": last.isoformat(),
            "from": first.strftime("%b %Y").upper(), "to": last.strftime("%b %Y").upper()}


def k1(n):
    return str(n) if n < 1000 else f"{n / 1000:.1f}k"


def totals():
    return {"releases": f'{LIVE["releases_total"]:,}', "downloads": f'{LIVE["downloads_total"] // 1000}k+',
            "stars": k1(LIVE["stars_total"])}


def level(c):
    return max(i for i, th in enumerate(THRESH) if c >= th)


def height(c, k):
    return 0 if c == 0 else min(2 + 4.4 * math.sqrt(c) * k, 58 * k)


def iso_calendar(t, weeks, ox, oy, s, animate=True):
    cx, cy = s * 2 / math.sqrt(5), s / math.sqrt(5)  # 2:1 dimetric, pixel-art isometric
    hk = s / 8.5

    def P(a, b, z=0.0):
        return ox + (a - b) * cx, oy + (a + b) * cy - z

    def poly(pts, fill, extra=""):
        return f'<polygon points="{" ".join(f"{f1(x)},{f1(y)}" for x, y in pts)}" fill="{fill}"{extra}/>'

    W, m, thick = len(weeks), 0.55, 9
    ramp = t["ramp"]
    dark = t is THEMES["dark"]
    defs = []
    for L, c in enumerate(ramp):
        lft, rgt = shade(c, t['shade'][0]), shade(c, t['shade'][1])
        defs.append(f'<linearGradient id="gl{L}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{lft}"/>'
                    f'<stop offset="1" stop-color="{shade(lft, .78)}"/></linearGradient>')
        defs.append(f'<linearGradient id="gr{L}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{rgt}"/>'
                    f'<stop offset="1" stop-color="{shade(rgt, .76)}"/></linearGradient>')
    defs.append('<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="5"/></filter>')
    out = []

    # plinth: top face, the two visible sides, a thin rim on the front edges
    p0, p1, p2, p3 = P(-m, -m), P(W + m, -m), P(W + m, 7 + m), P(-m, 7 + m)
    out.append(poly([p0, p1, p2, p3], t["plinth"][0]))
    out.append(poly([p3, p2, (p2[0], p2[1] + thick), (p3[0], p3[1] + thick)], t["plinth"][1]))
    out.append(poly([p2, p1, (p1[0], p1[1] + thick), (p2[0], p2[1] + thick)], t["plinth"][2]))
    out.append(f'<path d="M{f1(p3[0])} {f1(p3[1])}L{f1(p2[0])} {f1(p2[1])}L{f1(p1[0])} {f1(p1[1])}" fill="none" '
               f'stroke="{t["rim"]}" stroke-opacity=".6" stroke-width=".8"/>')

    # month initials on the front face of the plinth
    a, b = cx / s, cy / s
    prev = dt.date.fromisoformat(weeks[0][0]["date"]).month
    for w, days in enumerate(weeks[1:], 1):
        d0 = dt.date.fromisoformat(days[0]["date"])
        if d0.month != prev:
            x, y = P(w + .1, 7 + m)
            out.append(f'<text transform="matrix({a:.4f} {b:.4f} 0 1 {f1(x)} {f1(y + 7.4)})" class="mono" '
                       f'font-size="6.6" letter-spacing=".5" fill="{t["muted"]}">{d0.strftime("%b").upper()}</text>')
        prev = d0.month

    # a soft green pool under the busiest days (dark theme only)
    if dark:
        glows = []
        for w, days in enumerate(weeks):
            for d, day in enumerate(days):
                c = day["contributionCount"]
                if c >= 21:
                    gx, gy = P(w + .5, d + .5)
                    r = 6 + 1.1 * math.sqrt(c)
                    glows.append(f'<ellipse cx="{f1(gx)}" cy="{f1(gy)}" rx="{f1(r * 1.6)}" ry="{f1(r * .8)}" '
                                 f'fill="{t["glow"]}" fill-opacity=".28"/>')
        out.append(f'<g filter="url(#blur)">{"".join(glows)}</g>')

    # columns, back to front
    cells = [(w, d, day["contributionCount"]) for w, days in enumerate(weeks) for d, day in enumerate(days)]
    cells.sort(key=lambda c: (c[0] + c[1], c[0]))
    k = .41
    for w, d, c in cells:
        L, h = level(c), height(c, hk)
        if c == 0:
            h = 1.1
        ca, cb = w + .5, d + .5
        A, B, C, D = P(ca - k, cb - k), P(ca + k, cb - k), P(ca + k, cb + k), P(ca - k, cb + k)
        up = lambda p: (p[0], p[1] - h)
        parts = [poly([D, C, up(C), up(D)], f"url(#gl{L})"), poly([C, B, up(B), up(C)], f"url(#gr{L})"),
                 poly([up(A), up(B), up(C), up(D)], ramp[L])]
        if L >= 5 and dark:  # a bright edge on the top face of the tallest columns
            parts.append(f'<path d="M{f1(up(D)[0])} {f1(up(D)[1])}L{f1(up(A)[0])} {f1(up(A)[1])}L{f1(up(B)[0])} {f1(up(B)[1])}" '
                         f'fill="none" stroke="#E6FFED" stroke-opacity=".5" stroke-width=".6"/>')
        delay = f' style="animation-delay:{(w * 16 + d * 8) / 1000:.3f}s"' if animate and c else ""
        out.append(f'<g class="{"col" if c and animate else "z"}"{delay}>{"".join(parts)}</g>')
    return "<defs>" + "".join(defs) + "</defs>" + "".join(out)


CAL_W, NAME_W = 508, 312   # side by side: 312 + 508 + a space fits the 846px README column


def cal_svg(t, weeks):
    body = [iso_calendar(t, weeks, 72, 12, 8.8)]
    css = """
.col{transform-box:fill-box;transform-origin:50% 100%;animation:rise .8s cubic-bezier(.2,.75,.25,1) both;}
@keyframes rise{from{transform:scaleY(.02);opacity:0;}to{transform:none;opacity:1;}}"""
    return svg(CAL_W, ROW_H, "".join(body), t, ALT["cal"], css)


# ---------------------------------------------------------------- name, and the calendar's count under it

def mini_ramp(t, x0, y0):
    """The calendar's colour levels as six small iso columns: the key, without words."""
    o = []
    q = 4.6
    for L, c in enumerate(t["ramp"][1:], 1):
        h = [0, 3, 5, 7.5, 10.5, 14, 18][L]
        x = x0 + (L - 1) * 11.5
        A, B, C, D = (x + q, y0 - q / 2), (x + 2 * q, y0), (x + q, y0 + q / 2), (x, y0)
        up = lambda p: (p[0], p[1] - h)
        pts = lambda ps: " ".join(f"{f1(a)},{f1(b)}" for a, b in ps)
        o.append(f'<polygon points="{pts([D, C, up(C), up(D)])}" fill="{shade(c, t["shade"][0])}"/>'
                 f'<polygon points="{pts([C, B, up(B), up(C)])}" fill="{shade(c, t["shade"][1])}"/>'
                 f'<polygon points="{pts([up(A), up(B), up(C), up(D)])}" fill="{c}"/>')
    return "".join(o)


NAME_H = 196  # shorter than the calendar; the README pins it to the top of the row (align="top"), so a phone shows no gap


def name_svg(t):
    W, H = NAME_W, NAME_H
    h, c = COPY["header"], COPY["calendar"]
    number = CAL["total"]
    o = [f'<text x="0" y="62" class="tx" font-size="46" font-weight="700" letter-spacing="-1.1">{esc(h["name"])}</text>',
         f'<rect x="2" y="79" width="26" height="3" rx="1.5" class="ac"/>']
    num_w = text_w(number, 28, mono=True)
    o.append(f'<text x="0" y="{H - 46}" class="mono tx" font-size="28" font-weight="700" letter-spacing="-.6">{esc(number)}</text>')
    o.append(mini_ramp(t, num_w + 12, H - 50))
    o.append(f'<text x="1" y="{H - 25}" class="mu" font-size="13">{esc(c["label"])}</text>')
    o.append(f'<text x="1" y="{H - 8}" class="mono fa" font-size="10.5">{esc(c["date"].format(**CAL))}</text>')
    return svg(W, H, "".join(o), t, ALT["name"])


# ---------------------------------------------------------------- stats, one line in two halves

def lang_parts(n_named=7):
    """Code languages by share of bytes: the top n_named, then the rest as "other"."""
    data = {k: v for k, v in json.loads((HERE / "languages.json").read_text())["bytes"].items() if k not in PROSE}
    total = sum(data.values())
    ranked = sorted(data.items(), key=lambda kv: -kv[1])
    named = [(n, b / total) for n, b in ranked[:n_named]]
    return named + [("other", 1 - sum(p for _, p in named))]


def lang_label(n):
    return "Lean 4" if n == "Lean" else n


def lang_shown():
    """The top three, plus Lean 4 if it is not among them (it is the accent colour)."""
    parts = [p for p in lang_parts() if p[0] != "other"]
    shown = parts[:3] + [p for p in parts[3:] if p[0] == "Lean"]
    return [(lang_label(n), f"{round(100 * p)}%") for n, p in shown]


def lean_note():
    order = [n for n, _ in lang_parts() if n != "other"]
    if "Lean" not in order:
        return ""
    i = order.index("Lean")
    ordinal = ["", "second", "third", "fourth", "fifth", "sixth", "seventh"][i] if i < 7 else ""
    return "Lean 4 · largest by code size" if i == 0 else f"Lean 4 · {ordinal} by code size"


STAT_H = 58


def made_svg(t):
    s = COPY["stats"]
    o = [f'<text x="0" y="13" class="mono mu" font-size="10.5" letter-spacing="1.6">{esc(s["made_title"].upper())}</text>']
    bx, bw, by = 0, 92, 27
    x = bx
    greys = [c for c in t["lang"] if c]
    j = 0
    for n, p in lang_parts():
        if n == "Lean":
            col = t["accent"]
        else:
            col, j = greys[min(j, len(greys) - 1)], j + 1
        w = bw * p
        o.append(f'<rect x="{f1(x)}" y="{by}" width="{f1(max(w - 1.2, .6))}" height="10" fill="{col}"/>')
        x += w
    tx = bx + bw + 12
    base = by + 9.5
    shown = lang_shown()
    for i, (lab, pct) in enumerate(shown):
        lean = lab.startswith("Lean")
        cls = "ac" if lean else "tx"
        fw = ' font-weight="600"' if lean else ""
        o.append(f'<text x="{f1(tx)}" y="{base}" class="{cls}" font-size="13"{fw}>{esc(lab)}</text>')
        tx += text_w(lab, 13, bold=lean) + 6
        o.append(f'<text x="{f1(tx)}" y="{base}" class="mono mu" font-size="11.5">{esc(pct)}</text>')
        tx += text_w(pct, 11.5, mono=True)
        if i < len(shown) - 1:
            o.append(f'<text x="{f1(tx + 6)}" y="{base}" class="fa" font-size="13">·</text>')
            tx += 17
    if lean_note():
        o.append(f'<text x="{bx}" y="{STAT_H - 4}" class="ac" font-size="10.5">{esc(lean_note())}</text>')
    W = round(tx + 8)
    return svg(W, STAT_H, "".join(o), t, ALT["made"]), W


def shipped_svg(t):
    s = COPY["stats"]
    pad = 22
    o = [f'<line x1=".5" y1="4" x2=".5" y2="{STAT_H - 4}" stroke="{t["line"]}"/>',
         f'<text x="{pad}" y="13" class="mono mu" font-size="10.5" letter-spacing="1.6">{esc(s["shipped_title"].upper())}</text>']
    tt = totals()
    nums = [tt["releases"], tt["downloads"], tt["stars"]]
    x, y = pad, 37
    for i, (num, item) in enumerate(zip(nums, s["shipped"])):
        lab = item[0]
        o.append(f'<text x="{f1(x)}" y="{y}" class="mono tx" font-size="18" font-weight="700" letter-spacing="-.3">{esc(num)}</text>')
        nx = x
        x += text_w(num, 18, mono=True) + 5
        o.append(f'<text x="{f1(x)}" y="{y}" class="mu" font-size="13">{esc(lab)}</text>')
        if len(item) > 1:
            o.append(f'<text x="{f1(nx)}" y="{STAT_H - 4}" class="fa" font-size="10.5">{esc(item[1])}</text>')
        x += text_w(lab, 13) + 20
    W = round(x - 12)
    return svg(W, STAT_H, "".join(o), t, ALT["shipped"]), W


# ---------------------------------------------------------------- alt text, and the numbers in README.md

def alts():
    s, tt = COPY["stats"], totals()
    made = ", ".join(f"{lab} {pct}" for lab, pct in lang_shown())
    note = f" {lean_note()}." if lean_note() else ""
    shipped = (f'{s["shipped_title"]}: {tt["releases"]} {s["shipped"][0][0]}, {tt["downloads"]} '
               f'{s["shipped"][1][0]} {s["shipped"][1][1]}, {tt["stars"]} {s["shipped"][2][0]}.')
    return {"name": f'{COPY["header"]["name"]}. {CAL["total"]} {COPY["calendar"]["label"]}, '
                    f'{COPY["calendar"]["date"].format(**CAL)}.',
            "cal": f'Contribution calendar by day, {CAL["from"]} to {CAL["to"]}.',
            "made": f'{s["made_title"]}: {made}.{note}', "shipped": shipped}


def number(key):
    kind, _, arg = key.partition(":")
    repos = arg.split("+")
    if kind == "stars":
        return f'{sum(LIVE["stars"][r] for r in repos):,}'
    if kind == "dl":
        return k1(sum(LIVE["downloads"][r] for r in repos))
    if kind == "rel":
        return f'{sum(LIVE["releases"][r] for r in repos):,}'
    if kind == "ver":
        return "v" + LIVE["versions"][arg]
    if kind == "aiwiki":
        return f'{LIVE["ai_wiki_topics"]:,}'
    raise KeyError(key)


def patch_readme(widths):
    md = README.read_text()
    md = re.sub(r"<!--n:([^>]+)-->.*?<!--/n-->", lambda m: f"<!--n:{m[1]}-->{number(m[1])}<!--/n-->", md)
    for k in ("name", "cal", "made", "shipped"):
        img = re.compile(r'(<img src="\./assets/%s-light\.svg"(?: width="\d+")?(?: align="top")?) alt="[^"]*"' % k)
        md, n = img.subn(lambda m: f'{m[1]} alt="{esc(ALT[k])}"', md)
        assert n == 1, k
        if k in widths:
            md = re.sub(r'(<img src="\./assets/%s-light\.svg") width="\d+"' % k, rf'\1 width="{widths[k]}"', md)
    README.write_text(md)


LIVE = json.loads((HERE / "live.json").read_text())
COPY = json.loads((HERE / "copy.json").read_text())
CAL, ALT = {}, {}


def main():
    OUT.mkdir(exist_ok=True)
    weeks = load_days()
    CAL.update(cal_facts(weeks))
    ALT.update(alts())
    widths = {}
    for name, t in THEMES.items():
        (made, widths["made"]), (shipped, widths["shipped"]) = made_svg(t), shipped_svg(t)
        files = {"name": name_svg(t), "cal": cal_svg(t, weeks), "made": made, "shipped": shipped}
        for k, v in files.items():
            (OUT / f"{k}-{name}.svg").write_text(v)
    patch_readme(widths)
    print(f"rendered {len(files) * 2} SVGs and README numbers; calendar {len(weeks)} weeks, "
          f"{CAL['total']} contributions through {CAL['date']}; widths {widths}")


if __name__ == "__main__":
    main()
