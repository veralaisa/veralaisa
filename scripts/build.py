"""Gera os SVGs do README do perfil (versões clara e escura).

Uso:    python3 scripts/build.py
Saída:  assets/*.svg  (as estatísticas vêm de scripts/stats.py)

Se existir assets/fire_grid.json (gerado por scripts/export_fire_grid.py a partir
do MapBiomas Fogo), o header usa dados reais; senão, usa uma paisagem simulada
e o rótulo do header diz SIMULATED.
"""

import json
import math
import random
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"

# ---------------------------------------------------------------------------
# Conteúdo editável
# ---------------------------------------------------------------------------

PROFILE = dict(
    name="Vera Arruda",
    kicker="TECHNICAL COORDINATOR · MAPBIOMAS FIRE · IPAM",
    bio=["Forest engineer and PhD in Geography (UnB), mapping",
         "fire scars across Brazilian biomes from space."],
    tagline="REMOTE SENSING · EARTH ENGINE · DEEP LEARNING",
)

CARDS = [
    dict(
        key="fire",
        title="MapBiomas Fire",
        lines=["Annual and monthly burned-area maps of Brazil,",
               "Landsat 30 m, from 1985 to the present."],
        tags=["LANDSAT 30 M", "EARTH ENGINE", "1985–PRESENT"],
    ),
    dict(
        key="dl",
        title="Burned-area mapping with deep learning",
        lines=["Fire scar detection from Landsat and Sentinel-2",
               "time series in the Cerrado and the Amazon."],
        tags=["DEEP LEARNING", "SENTINEL-2", "TIME SERIES"],
    ),
]

STACK = [
    ("DATA", ["Landsat", "Sentinel-2", "MapBiomas", "Earth Engine catalog"]),
    ("METHODS", ["Random Forest", "Deep Learning", "Time series", "Accuracy assessment"]),
    ("TOOLS", ["Earth Engine", "Python", "JavaScript", "QGIS"]),
]

FOOTER = "Cerrado: where fire is part of the landscape"

# ---------------------------------------------------------------------------
# Estilo
# ---------------------------------------------------------------------------

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

THEMES = {
    "dark": dict(text="#e6edf3", muted="#8b949e", faint="#30363d", accent="#ff8a3d",
                 panel="#0d1117", chip="#161b22", art="#0b0f14"),
    "light": dict(text="#1f2328", muted="#59636e", faint="#d1d9e0", accent="#c2410c",
                  panel="#ffffff", chip="#f6f8fa", art="#f6f8fa"),
}

# Classes de cobertura (cores da legenda MapBiomas, levemente ajustadas)
FOREST, SAVANNA, GRASS, PASTURE, WATER, FARM = range(6)
COVER = {FOREST: "#1f8d49", SAVANNA: "#7dc975", GRASS: "#d6bc74",
         PASTURE: "#edde8e", WATER: "#4d8fe0", FARM: "#e974ed"}
COVER_LABEL = {FOREST: "forest", SAVANNA: "savanna", GRASS: "grassland",
               PASTURE: "pasture", WATER: "water", FARM: "farming"}

FRESH, HOT, SCAR = "#ff9f1c", "#ffd166", "#a33a1f"
MONTH_NAMES = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

# Frequência de fogo (amarelo -> vermelho -> vinho)
FREQ = ["#f8d71f", "#e8a317", "#cf6a12", "#b03a0c", "#8a1606", "#5e0a12"]


def svg(w, h, body, title, style=""):
    st = f"<style>{style}</style>" if style else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">'
            f"<title>{esc(title)}</title>{st}{body}</svg>\n")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text_w(s, size, mono=False):
    """Largura aproximada do texto (sem medir a fonte)."""
    return len(s) * size * (0.61 if mono else 0.55)


# ---------------------------------------------------------------------------
# Paisagem de Cerrado e temporada de fogo simulada
# ---------------------------------------------------------------------------

COLS, ROWS = 22, 13
SIM_MONTHS = [6, 7, 8, 9, 10]  # jun–out, estação seca


def sim_cover(cols=COLS, rows=ROWS, seed=4):
    rnd = random.Random(seed)
    river = set()
    for r in range(rows):
        c = round(15 - r * 0.35 + 1.6 * math.sin(r / 1.9))
        river |= {(r, c), (r, c + (1 if r % 3 == 0 else 0))}
    g = {}
    for r in range(rows):
        for c in range(cols):
            n = rnd.random()
            if (r, c) in river:
                cls = WATER
            elif any((r + dr, c + dc) in river for dr in (-1, 0, 1) for dc in (-1, 0, 1)):
                cls = FOREST  # mata de galeria
            elif r >= rows - 4 and c <= 5 - (rows - 1 - r) // 2:
                cls = PASTURE
            elif (r - 3) ** 2 / 9 + (c - 6) ** 2 / 20 < 1 + 0.4 * n or (r < 3 and c > 18):
                cls = GRASS  # campo limpo em chapada
            else:
                cls = SAVANNA if n > 0.06 else FOREST
            g[(r, c)] = cls
    return g


def spread(cover, burned, start, size, month, rnd):
    """Fogo cresce a partir de uma ignição; água barra, mata de galeria raramente queima."""
    if cover.get(start) in (WATER, None) or start in burned:
        return
    q, n = deque([start]), 0
    while q and n < size:
        i = rnd.randrange(len(q))
        q.rotate(-i)
        cell = q.popleft()
        if cell in burned:
            continue
        burned[cell] = month
        n += 1
        r, c = cell
        for nb in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            cls = cover.get(nb)
            if cls is None or cls == WATER or nb in burned:
                continue
            if cls == FOREST and rnd.random() > 0.08:
                continue
            if cls == PASTURE and rnd.random() > 0.5:
                continue
            q.append(nb)


def sim_season(cover, seed=9):
    rnd = random.Random(seed)
    burned = {}
    ignitions = [  # (mês, linha, coluna, tamanho)
        (6, 1, 3, 6), (6, 11, 9, 4), (7, 4, 8, 14), (7, 9, 2, 5),
        (8, 1, 11, 24), (8, 8, 5, 12), (8, 11, 18, 10),
        (9, 6, 10, 38), (9, 2, 19, 20), (10, 10, 12, 16), (10, 5, 20, 8),
    ]
    for m, r, c, s in ignitions:
        spread(cover, burned, (r, c), s, m, rnd)
    return burned


def load_scene():
    """Dados reais (fire_grid.json) ou simulação."""
    f = OUT / "fire_grid.json"
    if f.exists():
        d = json.loads(f.read_text())
        cover = {(r, c): d["cover"][r][c] for r in range(ROWS) for c in range(COLS)}
        burned = {(r, c): d["month"][r][c] for r in range(ROWS) for c in range(COLS)
                  if d["month"][r][c] in d["months"]}
        return cover, burned, d["months"], d["label"]
    cover = sim_cover()
    return cover, sim_season(cover), SIM_MONTHS, "FIRE SEASON · CERRADO · SIMULATED"


# ---------------------------------------------------------------------------
# Header animado (CSS; com prefers-reduced-motion mostra o estado final)
# ---------------------------------------------------------------------------

def header(theme):
    t = THEMES[theme]
    W, H = 1200, 420
    cell, gap = 18, 4
    gx, gy = 668, 66
    gw, gh = COLS * (cell + gap) - gap, ROWS * (cell + gap) - gap
    cover, burned, months, label = load_scene()

    T = 16.0
    step = 2.4
    t0 = [1.2 + k * step for k in range(len(months))]
    pct = lambda s: f"{100 * s / T:.2f}%"
    end = 15.0

    css = [f".a{{animation-duration:{T}s;animation-iteration-count:infinite;animation-timing-function:linear}}"]
    for k, s in enumerate(t0):
        css.append(
            f".b{k}{{opacity:0;animation-name:b{k}}}"
            f"@keyframes b{k}{{0%,{pct(s)}{{opacity:0;fill:{HOT}}}{pct(s + 0.25)}{{opacity:1;fill:{HOT}}}"
            f"{pct(s + 0.9)}{{opacity:1;fill:{FRESH}}}{pct(s + step + 0.6)},{pct(end)}{{opacity:1;fill:{SCAR}}}"
            f"{pct(end + 0.6)},100%{{opacity:0;fill:{SCAR}}}}}"
            f".s{k}{{opacity:0;animation-name:s{k}}}"
            f"@keyframes s{k}{{0%,{pct(s - 0.05)}{{opacity:0;transform:translateY(0)}}{pct(s)}{{opacity:1;transform:translateY(0)}}"
            f"{pct(s + 1.1)}{{opacity:1;transform:translateY({gh}px)}}{pct(s + 1.15)},100%{{opacity:0;transform:translateY({gh}px)}}}}"
        )
        nxt = t0[k + 1] if k + 1 < len(t0) else end + 0.6
        css.append(
            f".l{k}{{opacity:0;animation-name:l{k}}}"
            f"@keyframes l{k}{{0%,{pct(s - 0.01)}{{opacity:0}}{pct(s)},{pct(nxt - 0.01)}{{opacity:1}}{pct(nxt)},100%{{opacity:0}}}}"
        )
    css.append(
        ".rm{opacity:0}"
        "@media (prefers-reduced-motion: reduce){.a{animation:none!important}"
        f"[class*=' b'],[class^='b']{{opacity:1;fill:{SCAR}}}.lb{{display:none}}.rm{{opacity:1}}"
        ".scan{display:none}.pulse{animation:none}}"
        ".pulse{animation:pulse 2.4s ease-in-out infinite}@keyframes pulse{50%{opacity:.25}}"
    )

    p = []
    # Texto à esquerda
    p.append(f'<circle class="pulse" cx="86" cy="104" r="4" fill="{t["accent"]}"/>'
             f'<text x="100" y="109" font-family="{MONO}" font-size="13" letter-spacing="1.5" '
             f'fill="{t["muted"]}">{esc(PROFILE["kicker"])}</text>')
    p.append(f'<text x="80" y="188" font-family="{SANS}" font-size="68" font-weight="700" '
             f'letter-spacing="-2.5" fill="{t["text"]}">{esc(PROFILE["name"])}</text>')
    for i, ln in enumerate(PROFILE["bio"]):
        p.append(f'<text x="82" y="{234 + i * 29}" font-family="{SANS}" font-size="21" '
                 f'fill="{t["muted"]}">{esc(ln)}</text>')
    p.append(f'<rect x="82" y="296" width="44" height="3" rx="1.5" fill="{t["accent"]}"/>')
    p.append(f'<text x="82" y="330" font-family="{MONO}" font-size="13" letter-spacing="1.2" '
             f'fill="{t["muted"]}">{esc(PROFILE["tagline"])}</text>')

    # Grade: cobertura + cicatrizes por mês
    base, fire = [], []
    for (r, c), cls in cover.items():
        x, y = gx + c * (cell + gap), gy + r * (cell + gap)
        base.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="4" fill="{COVER[cls]}"/>')
        if (r, c) in burned:
            k = months.index(burned[(r, c)])
            fire.append(f'<rect class="a b{k}" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="4"/>')
    p.append(f'<g opacity="0.9">{"".join(base)}</g><g>{"".join(fire)}</g>')

    # Linha de varredura (uma passagem por mês)
    p.append(f'<defs><linearGradient id="scan" x1="0" y1="0" x2="0" y2="1">'
             f'<stop offset="0" stop-color="{FRESH}" stop-opacity="0"/>'
             f'<stop offset="1" stop-color="{FRESH}" stop-opacity="0.55"/></linearGradient></defs>')
    for k in range(len(months)):
        p.append(f'<rect class="a scan s{k}" x="{gx - 6}" y="{gy - 40}" width="{gw + 12}" height="40" fill="url(#scan)"/>')

    # Rótulos: mês corrente e área queimada acumulada
    total = len(cover)
    lx = gx + gw
    p.append(f'<text x="{gx}" y="{gy - 22}" font-family="{MONO}" font-size="13" letter-spacing="1.5" '
             f'fill="{t["muted"]}">{esc(label)}</text>')
    for k, m in enumerate(months):
        cum = sum(1 for v in burned.values() if months.index(v) <= k)
        p.append(f'<g class="a lb l{k}" font-family="{MONO}" font-size="13" letter-spacing="1.5">'
                 f'<text x="{lx}" y="{gy - 22}" text-anchor="end" fill="{t["text"]}">{MONTH_NAMES[m - 1]}</text>'
                 f'<text x="{lx}" y="{gy + gh + 30}" text-anchor="end" fill="{t["muted"]}">'
                 f'{100 * cum / total:.0f}% BURNED</text></g>')
    span = f"{MONTH_NAMES[months[0] - 1]}–{MONTH_NAMES[months[-1] - 1]}"
    p.append(f'<g class="rm" font-family="{MONO}" font-size="13" letter-spacing="1.5">'
             f'<text x="{lx}" y="{gy - 22}" text-anchor="end" fill="{t["text"]}">{span}</text>'
             f'<text x="{lx}" y="{gy + gh + 30}" text-anchor="end" fill="{t["muted"]}">'
             f'{100 * len(burned) / total:.0f}% BURNED</text></g>')

    # Legenda
    present = [cls for cls in COVER_LABEL if cls in cover.values()]
    items = [(COVER[c], COVER_LABEL[c]) for c in present] + [(FRESH, "new scar"), (SCAR, "older scar")]
    for i, (col, lab) in enumerate(items):
        x = gx + (i % 4) * 92
        y = gy + gh + 30 + (i // 4) * 22
        p.append(f'<rect x="{x}" y="{y - 9}" width="10" height="10" rx="2.5" fill="{col}"/>'
                 f'<text x="{x + 16}" y="{y}" font-family="{MONO}" font-size="11" fill="{t["muted"]}">{lab}</text>')

    return svg(W, H, "".join(p), f'{PROFILE["name"]}: fire scars spreading over a Cerrado landscape, month by month',
               "".join(css))


# ---------------------------------------------------------------------------
# Divisor de seção
# ---------------------------------------------------------------------------

def divider(theme, num, label):
    t = THEMES[theme]
    W, H = 1200, 60
    lw = 40 + text_w(label, 13, True) + 2 * len(label) + 20
    body = (f'<text x="2" y="36" font-family="{MONO}" font-size="13" letter-spacing="2" fill="{t["accent"]}">{num}</text>'
            f'<text x="40" y="36" font-family="{MONO}" font-size="13" letter-spacing="2" fill="{t["text"]}">{label}</text>'
            f'<line x1="{lw:.0f}" y1="31.5" x2="{W - 2}" y2="31.5" stroke="{t["faint"]}"/>')
    return svg(W, H, body, label.title())


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------

AX, AY, AW, AH = 16, 16, 568, 212  # área da ilustração


def card(theme, c, art):
    t = THEMES[theme]
    W, H = 600, 400
    p = [f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="14" fill="{t["panel"]}" stroke="{t["faint"]}"/>',
         f'<clipPath id="art"><rect x="{AX}" y="{AY}" width="{AW}" height="{AH}" rx="9"/></clipPath>',
         f'<g clip-path="url(#art)">{art}</g>',
         f'<text x="28" y="272" font-family="{SANS}" font-size="22" font-weight="650" fill="{t["text"]}">{esc(c["title"])}</text>']
    for i, ln in enumerate(c["lines"]):
        p.append(f'<text x="28" y="{302 + i * 21}" font-family="{SANS}" font-size="14.5" fill="{t["muted"]}">{esc(ln)}</text>')
    x = 28
    for tag in c["tags"]:
        w = text_w(tag, 11.5, True) + 20
        p.append(f'<rect x="{x}" y="356" width="{w:.0f}" height="24" rx="12" fill="{t["chip"]}" stroke="{t["faint"]}"/>'
                 f'<text x="{x + w / 2:.0f}" y="372" text-anchor="middle" font-family="{MONO}" font-size="11.5" fill="{t["muted"]}">{tag}</text>')
        x += w + 8
    return svg(W, H, "".join(p), c["title"])


def note(theme, x, y, s):
    return (f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="9.5" letter-spacing="1.2" '
            f'fill="{THEMES[theme]["muted"]}">{s}</text>')


def fire_frequency_art(theme):
    """Frequência de fogo em vários anos simulados (ilustrativo)."""
    t = THEMES[theme]
    cols, rows, cs, g = 36, 11, 13, 2
    cover = sim_cover(cols, rows, seed=12)
    count = {k: 0 for k in cover}
    for yr in range(12):
        rnd = random.Random(100 + yr)
        burned = {}
        for _ in range(3):
            spread(cover, burned, (rnd.randrange(rows), rnd.randrange(cols)), rnd.randint(6, 24), 0, rnd)
        for k in burned:
            count[k] += 1
    p = [f'<rect x="{AX}" y="{AY}" width="{AW}" height="{AH}" fill="{t["art"]}"/>']
    ox, oy = AX + (AW - cols * (cs + g) + g) / 2, AY + 34
    for (r, c), cls in cover.items():
        n = count[(r, c)]
        col = FREQ[min(n, len(FREQ)) - 1] if n else COVER[cls]
        op = 1 if n else 0.35
        p.append(f'<rect x="{ox + c * (cs + g)}" y="{oy + r * (cs + g)}" width="{cs}" height="{cs}" rx="2.5" fill="{col}" opacity="{op}"/>')
    p.append(note(theme, ox, AY + 20, "FIRE FREQUENCY · ILLUSTRATIVE"))
    lx = ox + cols * (cs + g) - len(FREQ) * 14 - 90
    p.append(note(theme, lx - 40, AY + 20, "1×"))
    for i, col in enumerate(FREQ):
        p.append(f'<rect x="{lx + i * 14 - 18}" y="{AY + 11}" width="11" height="11" rx="2" fill="{col}"/>')
    p.append(note(theme, lx + len(FREQ) * 14 - 12, AY + 20, "6×+"))
    return "".join(p)


def dl_art(theme):
    """Composição falsa-cor (SWIR2/NIR/Red) -> modelo -> máscara de área queimada."""
    t = THEMES[theme]
    cols, rows, cs = 22, 15, 10
    cover = sim_cover(cols, rows, seed=21)
    burned = {}
    rnd = random.Random(5)
    for r, c, s in [(3, 4, 40), (10, 14, 30), (6, 18, 14), (12, 3, 8)]:
        spread(cover, burned, (r, c), s, 1, rnd)
    fc = {FOREST: (30, 110, 40), SAVANNA: (95, 150, 60), GRASS: (170, 160, 110),
          PASTURE: (190, 175, 130), WATER: (20, 30, 70), FARM: (200, 120, 170)}
    rnd = random.Random(8)
    p = [f'<rect x="{AX}" y="{AY}" width="{AW}" height="{AH}" fill="{t["art"]}"/>']
    ox, oy = AX + 22, AY + 32
    mx = AX + AW - 22 - cols * cs
    for (r, c), cls in cover.items():
        rr, gg, bb = (75, 25, 55) if (r, c) in burned else fc[cls]
        j = rnd.randint(-14, 14)
        col = f"#{max(0, min(255, rr + j)):02x}{max(0, min(255, gg + j)):02x}{max(0, min(255, bb + j)):02x}"
        p.append(f'<rect x="{ox + c * cs}" y="{oy + r * cs}" width="{cs}" height="{cs}" fill="{col}"/>')
        m = FRESH if (r, c) in burned else ("#1c232b" if theme == "dark" else "#dfe4e9")
        p.append(f'<rect x="{mx + c * cs}" y="{oy + r * cs}" width="{cs - 1}" height="{cs - 1}" rx="1.5" fill="{m}"/>')
    p.append(note(theme, ox, AY + 22, "LANDSAT · SWIR2 / NIR / RED"))
    p.append(note(theme, mx, AY + 22, "BURNED-AREA MASK"))
    # seta com o modelo
    cx, cy = (ox + cols * cs + mx) / 2, oy + rows * cs / 2
    p.append(f'<g stroke="{t["muted"]}" fill="none" stroke-width="1.5">'
             f'<line x1="{cx - 40}" y1="{cy + 14}" x2="{cx + 40}" y2="{cy + 14}"/>'
             f'<polyline points="{cx + 34},{cy + 9} {cx + 40},{cy + 14} {cx + 34},{cy + 19}"/></g>')
    for i, h in enumerate([34, 22, 12, 22, 34]):  # silhueta encoder-decoder
        p.append(f'<rect x="{cx - 30 + i * 13}" y="{cy - 8 - h / 2}" width="8" height="{h}" rx="2" fill="{t["accent"]}" opacity="0.8"/>')
    return "".join(p)


# ---------------------------------------------------------------------------
# Toolkit
# ---------------------------------------------------------------------------

def stack(theme):
    t = THEMES[theme]
    W = 1200
    p, y = [], 22
    for label, items in STACK:
        p.append(f'<text x="2" y="{y + 16}" font-family="{MONO}" font-size="11.5" letter-spacing="1.6" fill="{t["muted"]}">{label}</text>')
        x = 150
        for it in items:
            w = text_w(it, 14) + 28
            p.append(f'<rect x="{x}" y="{y}" width="{w:.0f}" height="30" rx="15" fill="{t["chip"]}" stroke="{t["faint"]}"/>'
                     f'<text x="{x + w / 2:.0f}" y="{y + 20}" text-anchor="middle" font-family="{SANS}" font-size="14" fill="{t["text"]}">{esc(it)}</text>')
            x += w + 10
        y += 44
    return svg(W, y + 6, "".join(p), "Toolkit: " + ", ".join(i for _, its in STACK for i in its))


def footer(theme):
    t = THEMES[theme]
    W, H = 1200, 70
    dots = "".join(f'<rect x="{2 + i * 9}" y="30" width="6" height="6" rx="1.5" fill="{FREQ[i % len(FREQ)]}" opacity="{0.35 + 0.65 * (i % 3 == 0)}"/>'
                   for i in range(12))
    body = (f'<line x1="2" y1="12" x2="{W - 2}" y2="12" stroke="{t["faint"]}"/>{dots}'
            f'<text x="{W - 2}" y="37" text-anchor="end" font-family="{MONO}" font-size="12" letter-spacing="1.4" '
            f'fill="{t["muted"]}">{esc(FOOTER.upper())}</text>')
    return svg(W, H, body, FOOTER)


def main():
    for theme in THEMES:
        files = {
            "header": header(theme),
            "section-featured": divider(theme, "01", "FEATURED"),
            "section-toolkit": divider(theme, "02", "TOOLKIT"),
            "section-github": divider(theme, "03", "ON GITHUB"),
            "card-fire": card(theme, CARDS[0], fire_frequency_art(theme)),
            "card-dl": card(theme, CARDS[1], dl_art(theme)),
            "stack": stack(theme),
            "footer": footer(theme),
        }
        for name, content in files.items():
            (OUT / f"{name}-{theme}.svg").write_text(content, encoding="utf-8")
    print("ok:", sorted(p.name for p in OUT.glob("*.svg")))


if __name__ == "__main__":
    main()
