#!/usr/bin/env python3
"""Relieve de una entidad para ARKCHIVE: PMTiles «terrarium» de 512 px, WebP sin pérdida.
Uso: python3 relieve.py 17 estados.json salida.pmtiles 15 cem.tif     (Continuo de Elevaciones Mexicano 4.0 del INEGI, 15 m)
     python3 relieve.py 17 estados.json salida.pmtiles 30             (Copernicus GLO-30)
Fuera de la entidad, y donde el CEM no tiene dato, completa con Copernicus."""
import io, json, math, os, re, sys
from multiprocessing import Pool
import numpy as np, rasterio, cv2
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
from rasterio.transform import from_bounds as transform_from_bounds
import shapely.geometry as G
from shapely.prepared import prep
from PIL import Image
from pmtiles.writer import Writer
from pmtiles.tile import zxy_to_tileid, TileType, Compression

os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif', GDAL_HTTP_MAX_RETRY='6', GDAL_HTTP_RETRY_DELAY='3', VSI_CACHE='TRUE', AWS_NO_SIGN_REQUEST='YES')
cve, est, sal, res = sys.argv[1:5]; cem = sys.argv[5] if len(sys.argv) > 5 else None
ZM, Z0, N = (12 if res == '15' else 11), 6, 512; C = 2 * math.pi * 6378137
E = next(e for e in json.load(open(est, encoding='utf-8')) if e['c'] == cve); zona = G.MultiPolygon([G.Polygon(p) for p in E['g']]).buffer(.03); pz = prep(zona)
A = {}; COP = os.environ.get('COP', '/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com')


def abre(p):
    if p not in A:
        try: A[p] = rasterio.open(p)
        except rasterio.errors.RasterioIOError as e:
            if not re.search('does not exist|404|No such file', str(e)): raise
            A[p] = None      # mar: Copernicus no tiene archivo
    return A[p]


def lee(p, b):
    s = abre(p)
    if s is None: return None
    with WarpedVRT(s, crs='EPSG:3857', transform=transform_from_bounds(*b, N, N), width=N, height=N, resampling=Resampling.bilinear, src_nodata=s.nodata if s.nodata is not None else -32768, nodata=-32768) as v: return v.read(1).astype('float32')


def lonlat(z, x, y):
    n = 2 ** z; f = lambda q: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * q / n)))); return x / n * 360 - 180, f(y + 1), (x + 1) / n * 360 - 180, f(y)


def hoja(t):
    z, x, y = t; k = C / 2 ** z; b = (x * k - C / 2, C / 2 - (y + 1) * k, (x + 1) * k - C / 2, C / 2 - y * k); h = lee(cem, b) if cem else None
    if h is None: h = np.full((N, N), -32768, 'float32')
    if (h < -500).any():
        w, s, e, n = lonlat(*t)
        for la in range(math.floor(s), math.floor(n) + 1):
            for lo in range(math.floor(w), math.floor(e) + 1):
                p = f'Copernicus_DSM_COG_10_N{la:02d}_00_W{-lo:03d}_00_DEM'; g = lee(f'{COP}/{p}/{p}.tif', b)
                if g is not None: m = (h < -500) & (g > -500); h[m] = g[m]
    h[h < -500] = 0
    if not h.any(): return t, None, None
    return t, cod(h, 1), cv2.resize(h, (N // 2, N // 2), interpolation=cv2.INTER_AREA)


def cod(h, q):
    v = (np.rint(h / q) * q + 32768).astype('uint16'); im = np.zeros((N, N, 3), 'uint8'); im[..., 0] = v >> 8; im[..., 1] = v & 255
    b = io.BytesIO(); Image.fromarray(im).save(b, 'WEBP', lossless=True, quality=60, method=4, exact=True); return b.getvalue()


def junta(a):
    t, H = a; m = np.zeros((N, N), 'float32')
    for (i, j), h in H.items(): m[j * 256:j * 256 + 256, i * 256:i * 256 + 256] = h
    return t, cod(m, 2), cv2.resize(m, (N // 2, N // 2), interpolation=cv2.INTER_AREA)


if __name__ == '__main__':
    a, b, c, d = zona.bounds; n = 2 ** ZM; Y = lambda l: int((1 - math.asinh(math.tan(math.radians(l))) / math.pi) / 2 * n)
    T = [(ZM, x, y) for x in range(int((a + 180) / 360 * n), int((c + 180) / 360 * n) + 1) for y in range(Y(d), Y(b) + 1) if pz.intersects(G.box(*lonlat(ZM, x, y)))]
    B, H = {}, {}
    with Pool(os.cpu_count()) as p:
        for i, (t, q, h) in enumerate(p.imap_unordered(hoja, T, 2)):
            if q: B[t] = q; H[t] = h
            if i % 400 == 0: print(i, 'de', len(T), flush=True)
        for z in range(ZM - 1, Z0 - 1, -1):
            U = {}
            for (_, x, y), h in H.items(): U.setdefault((z, x >> 1, y >> 1), {})[x & 1, y & 1] = h
            H = {}
            for t, q, h in p.imap_unordered(junta, U.items(), 4): B[t] = q; H[t] = h
    L = [lonlat(*t) for t in B if t[0] == ZM]; bb = [min(q[0] for q in L), min(q[1] for q in L), max(q[2] for q in L), max(q[3] for q in L)]
    at = ('INEGI, Continuo de Elevaciones Mexicano 4.0 (15 m). Complemento: ' if cem else '') + '© DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, Copernicus, Unión Europea y ESA'
    with open(sal, 'wb') as f:
        w = Writer(f)
        for t in sorted(B, key=lambda t: zxy_to_tileid(*t)): w.write_tile(zxy_to_tileid(*t), B[t])
        w.finalize({'tile_type': TileType.WEBP, 'tile_compression': Compression.NONE, 'min_zoom': Z0, 'max_zoom': ZM, 'min_lon_e7': int(bb[0] * 1e7), 'min_lat_e7': int(bb[1] * 1e7), 'max_lon_e7': int(bb[2] * 1e7), 'max_lat_e7': int(bb[3] * 1e7), 'center_zoom': 9, 'center_lon_e7': int((bb[0] + bb[2]) * 5e6), 'center_lat_e7': int((bb[1] + bb[3]) * 5e6)},
                   {'name': f"ARKCHIVE elevación {E['n']} {res} m", 'type': 'baselayer', 'ark': 'elevacion', 'encoding': 'terrarium', 'tileSize': 512, 'format': 'webp', 'version': '1', 'attribution': at})
    print(sal, len(B), 'teselas,', round(os.path.getsize(sal) / 1e6, 1), 'MB')
