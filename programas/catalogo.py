#!/usr/bin/env python3
"""Ficha de cada paquete y catálogo que lee el teléfono.
Uso: python3 catalogo.py ficha carpeta_de_fichas edicion archivo…     (una ficha JSON por archivo: tamaño, huella y edición)
     python3 catalogo.py junta carpeta_de_fichas catalogo.json [catalogo_anterior.json]"""
import datetime, glob, hashlib, json, os, re, sys


def ficha(car, ed, *L):
    os.makedirs(car, exist_ok=True)
    for p in L:
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
        n = os.path.basename(p); m = re.match(r'([a-z]+\d*?)(?:_(\d\d|mx))?\.', n); t, e = m[1], m[2] or 'mx'
        json.dump({'id': n.split('.')[0], 't': t, 'e': e, 'ed': ed, 'f': n, 'b': os.path.getsize(p), 's': h.hexdigest(), 'u': datetime.date.today().isoformat()}, open(f'{car}/{n}.json', 'w'))


def junta(car, sal, ant=None):
    D = {}
    if ant and os.path.exists(ant): D = {x['f']: x for x in json.load(open(ant))['l']}
    for p in glob.glob(car + '/**/*.json', recursive=True): x = json.load(open(p)); D[x['f']] = x
    L = sorted(D.values(), key=lambda x: (x['t'], x['e'])); json.dump({'v': 1, 'u': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'l': L}, open(sal, 'w'), ensure_ascii=False, separators=(',', ':')); print(len(L), 'paquetes,', round(sum(x['b'] for x in L) / 1e6), 'MB')


if __name__ == '__main__': globals()[sys.argv[1]](*sys.argv[2:])
