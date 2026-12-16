"""Exporta uma grade 22 x 13 de cicatrizes mensais do MapBiomas Fogo para o header.

Uso:    python3 scripts/export_fire_grid.py      (requer earthengine-api autenticado)
Saída:  assets/fire_grid.json  -> scripts/build.py passa a usar dados reais

Agregação inteira no servidor (reduceResolution + reproject numa grade fixa);
uma única chamada getInfo() traz ~286 células x 6 bandas.
"""

import json
from pathlib import Path

import ee

# --- Configuração -----------------------------------------------------------
PROJECT = "SEU-PROJETO-GCP"
YEAR = 2024
MONTHS = [6, 7, 8, 9, 10]                   # estação seca exibida no header
LON0, LAT0 = -47.90, -10.20                  # canto superior esquerdo (ex.: Jalapão, TO)
CELL_DEG = 0.0135                            # ~1,5 km por célula
REGION_LABEL = "JALAPÃO · TO"
MIN_FRAC = 0.3                               # fração mínima queimada para marcar a célula

# Conferir os IDs na coleção vigente (catálogo MapBiomas no GEE)
FIRE_MONTHLY = ("projects/mapbiomas-public/assets/brazil/fire/collection4/"
                "mapbiomas_fire_collection4_monthly_burned_v1")       # banda burned_monthly_{ano}, valor = mês
LULC = ("projects/mapbiomas-public/assets/brazil/lulc/collection9/"
        "mapbiomas_collection90_integration_v1")                     # banda classification_{ano}
# ----------------------------------------------------------------------------

COLS, ROWS = 22, 13
# Legenda MapBiomas -> classes do header (build.py: FOREST, SAVANNA, GRASS, PASTURE, WATER, FARM)
MB2HEADER = {3: 0, 5: 0, 6: 0, 4: 1, 11: 2, 12: 2, 15: 3, 33: 4, 26: 4}
DEFAULT_CLASS = 5  # agricultura, silvicultura, área não vegetada etc.

ee.Initialize(project=PROJECT)

# Grade fixa: cada pixel da saída é uma célula do header
transform = [CELL_DEG, 0, LON0, 0, -CELL_DEG, LAT0]
region = ee.Geometry.Rectangle([LON0, LAT0 - ROWS * CELL_DEG, LON0 + COLS * CELL_DEG, LAT0], None, False)

fire = ee.Image(FIRE_MONTHLY).select(f"burned_monthly_{YEAR}").unmask(0)
# Uma banda por mês com a fração de pixels de 30 m queimados naquele mês
frac = ee.Image.cat([fire.eq(m).rename(f"m{m}") for m in MONTHS]) \
    .reduceResolution(ee.Reducer.mean(), maxPixels=65535) \
    .reproject(crs="EPSG:4326", crsTransform=transform)

# Classe dominante (moda) de cobertura em cada célula
cover = ee.Image(LULC).select(f"classification_{YEAR}").rename("cover") \
    .reduceResolution(ee.Reducer.mode(), maxPixels=65535) \
    .reproject(crs="EPSG:4326", crsTransform=transform)

props = frac.addBands(cover).sampleRectangle(region=region, defaultValue=0).getInfo()["properties"]


def fit(a):
    """Garante ROWS x COLS (sampleRectangle pode devolver ±1 na borda)."""
    a = [row[:COLS] + [row[-1]] * (COLS - len(row)) for row in a[:ROWS]]
    return a + [a[-1]] * (ROWS - len(a))


cover_grid = [[MB2HEADER.get(int(v), DEFAULT_CLASS) for v in row] for row in fit(props["cover"])]
fr = {m: fit(props[f"m{m}"]) for m in MONTHS}
month_grid = []
for r in range(ROWS):
    row = []
    for c in range(COLS):
        best = max(MONTHS, key=lambda m: fr[m][r][c])
        # célula marcada no mês de maior fração, se a área acumulada superar o limiar
        row.append(best if sum(fr[m][r][c] for m in MONTHS) >= MIN_FRAC else -1)
    month_grid.append(row)

out = Path(__file__).resolve().parent.parent / "assets" / "fire_grid.json"
out.write_text(json.dumps(dict(
    label=f"MAPBIOMAS FIRE · {REGION_LABEL} · {YEAR}",
    months=MONTHS, cover=cover_grid, month=month_grid,
)))
print("ok:", out, sum(v != -1 for row in month_grid for v in row), "células queimadas")
