#!/usr/bin/env python3
"""Zonas de riesgo, puntos de inundación, pozos y plantas potabilizadoras del Atlas Nacional de Riesgos (CENAPRED), por su servicio público de mapas.
Uso: python3 riesgo.py riesgo.json.gz | agua agua_c.tsv ref_c.tsv | junta catalogo.tsv.gz mas.tsv…
Sale un GeoJSON con k: I inundación, L ladera, T tsunami, V volcán, S sismo, R ruta de evacuación, Z ceniza, A volcán activo, D falla; g: 1 muy bajo … 5 muy alto; n: nombre.
En los municipios (k I con c, su clave), p trae un dígito por peligro: inundación, ciclón, sequía, tormenta eléctrica, granizo, nevada, frío, calor, tornado y hundimiento."""
import gzip, json, math, sys, time, urllib.parse, urllib.request

B = 'https://rmgir.proyectomesoamerica.org/server/rest/services/ANR/'
G, H, X = B + 'Fenomenos_Geologicos/MapServer/', B + 'Fenomenos_Hidrometeorologicos/MapServer/', B + 'Sistema_Expuesto/MapServer/'


def pide(u, **q):
    d = urllib.parse.urlencode(dict({'f': 'json', 'where': '1=1', 'outSR': 4326}, **q)).encode()
    for i in range(5):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(u + '/query', d, {'User-Agent': 'arkchive-datos'}), timeout=180).read())
            if 'error' in r: raise (ValueError if r['error'].get('code') == 400 else OSError)(r['error'])
            return r
        except Exception as e:
            if i == 4: raise
            time.sleep(4 * 2 ** i)


def todo(u, tol, campos='*'):
    ids = pide(u, returnIdsOnly='true').get('objectIds') or []; ids.sort(); r = []
    for i in range(0, len(ids), 60 if tol else 500):
        L = ids[i:i + (60 if tol else 500)]; q = {'where': '', 'objectIds': ','.join(map(str, L)), 'outFields': campos, 'geometryPrecision': 4}
        if tol: q['maxAllowableOffset'] = tol
        r += pide(u, **q).get('features', [])
    return r


def area(p): return abs(sum(p[i][0] * p[i - 1][1] - p[i - 1][0] * p[i][1] for i in range(len(p)))) / 2


def pon(S, f, k, g, n, chico=0):
    m = f.get('geometry') or {}
    if 'rings' in m:
        P = []
        for a in m['rings']:
            if len(a) < 4 or area(a) < chico: continue
            s = sum(a[i][0] * a[i - 1][1] - a[i - 1][0] * a[i][1] for i in range(len(a)))      # Esri: exterior en sentido del reloj
            if s > 0 or not P: P.append([a])
            else: P[-1].append(a)
        if P: S.append({'type': 'Feature', 'properties': {'k': k, 'g': g, 'n': n}, 'geometry': {'type': 'MultiPolygon', 'coordinates': P}})
    elif 'paths' in m: S.append({'type': 'Feature', 'properties': {'k': k, 'g': g, 'n': n}, 'geometry': {'type': 'MultiLineString', 'coordinates': m['paths']}})
    elif 'x' in m and m['x'] not in (None, 'NaN'): S.append({'type': 'Feature', 'properties': {'k': k, 'g': g, 'n': n}, 'geometry': {'type': 'Point', 'coordinates': [round(m['x'], 5), round(m['y'], 5)]}})


def junta(gz, *mas):
    """Agrega renglones a un catálogo sin repetir lo que ya está a menos de 60 m con el mismo tipo."""
    L = [l for l in gzip.open(gz, 'rt', encoding='utf-8').read().split('\n') if l]; ya = {}
    for l in L: v = l.split('\t'); ya.setdefault((v[0], int(v[2]) // 100, int(v[3]) // 100), []).append((int(v[2]), int(v[3])))
    n = 0
    for m in mas:
        for l in open(m, encoding='utf-8').read().split('\n'):
            v = l.split('\t')
            if len(v) < 4: continue
            y, x = int(v[2]), int(v[3])
            if any(math.hypot(y - p, (x - q) * .94) < 55 for i in (-1, 0, 1) for j in (-1, 0, 1) for p, q in ya.get((v[0], y // 100 + i, x // 100 + j), [])): continue
            ya.setdefault((v[0], y // 100, x // 100), []).append((y, x)); L.append(l); n += 1
    with gzip.open(gz, 'wt', 9, encoding='utf-8') as w: w.write('\n'.join(sorted(L)) + '\n')
    print(gz, len(L), 'renglones,', n, 'nuevos')

def limpio(t): t = ' '.join(str(t or '').replace('\t', ' ').split()); return '' if any(ord(c) > 0x24f or c in '‹«»¨' for c in t) or t.upper() in ('NI', 'NINGUNA', 'S/N', '0', 'SN') else t[:60]
def titulo(t): return ' '.join(w if w.lower() in ('de', 'del', 'la', 'las', 'los', 'el', 'y', 'en') and i else w.capitalize() for i, w in enumerate(limpio(t).lower().split()))
def linea(k, n, m, *c): return '\t'.join([k, n, str(round(m['y'] * 1e5)), str(round(m['x'] * 1e5)), *c])


if __name__ == '__main__':
    if sys.argv[1] == 'ver':
        for u in sys.argv[2:]:
            u = {'G': G, 'H': H, 'X': X}[u[0]] + u[1:]; 
            try: n = (pide(u, returnCountOnly='true') or {}).get('count')
            except Exception as e: print(u.split('/')[-1], 'sin respuesta', e, flush=True); continue
            try: r = pide(u, returnGeometry='false', outFields='*', objectIds=str((pide(u, returnIdsOnly='true').get('objectIds') or [1])[0]), where='')
            except Exception as e: r = {}
            print(u.split('/')[-1], n, json.dumps((r.get('features') or [{}])[0].get('attributes'), ensure_ascii=False)[:330], flush=True)
    elif sys.argv[1] == 'capas':      # índice completo del Atlas: servicio, número, grupo, nombre, tipo y cuántos elementos
        def lee(u):
            for i in range(4):
                try: return json.loads(urllib.request.urlopen(urllib.request.Request(u + '?f=json', headers={'User-Agent': 'arkchive-datos'}), timeout=90).read())
                except Exception as e: time.sleep(3 * 2 ** i)
            return {}
        for sv in lee(B.rstrip('/')).get('services', []):
            L = lee(B.replace('ANR/', '') + sv['name'] + '/MapServer').get('layers', []); N = {l['id']: l for l in L}
            for l in L:
                if l.get('subLayerIds'): continue
                r, q = [], l
                while q.get('parentLayerId', -1) in N: q = N[q['parentLayerId']]; r.insert(0, q['name'])
                print('\t'.join([sv['name'].split('/')[-1], str(l['id']), ' > '.join(r), l['name'], str(l.get('type', '')), str(l.get('geometryType', '')).replace('esriGeometry', '')]), flush=True)
    elif sys.argv[1].endswith('.gz'):
        S = []; N5 = {'MUY BAJO': 1, 'BAJO': 2, 'MEDIO': 3, 'ALTO': 4, 'MUY ALTO': 5}
        # un dígito por peligro en cada municipio, en este orden: inundación, ciclón, sequía, tormenta eléctrica, granizo, nevada, frío, calor, tornado, hundimiento (0 sin dato)
        M = {}
        def munis(i, n, cl, va, si=0):
            try:
                u = H + n if n != 'h' else G + '374'; ids = sorted(pide(u, returnIdsOnly='true').get('objectIds') or []); F = []
                for k in range(0, len(ids), 400): F += pide(u, where='', objectIds=','.join(map(str, ids[k:k + 400])), returnGeometry='false', outFields=cl + ',' + va)['features']
            except Exception as e: print('municipios', n, e); return
            for f in F:
                a = f['attributes']; c = str(a[cl] or '').strip().zfill(5); v = a[va]; g = (4 if n == 'h' or float(v or 0) > 0 else 1) if si else N5.get(str(v).strip().upper(), 0); M.setdefault(c, ['0'] * 10)[i] = str(g)
            print('municipios', n, len(F), flush=True)
        for i, (n, cl, va, si) in enumerate((('52', 'CLV', 'PELIGRO_IN', 0), ('69', 'CLAVETXT', 'GPCT', 0), ('5', 'CLAVESHP', 'CLA_SEQ', 0), ('23', 'CLAVESHP', 'CLA_TORELE', 0), ('32', 'CLAVESHP', 'CLA_GRA', 0), ('40', 'CLAVESHP', 'CLA_NEV', 0), ('56', 'CLAVESHP', 'CLA_BAJTEM', 0), ('62', 'CLAVESHP', 'F17_GP_OC_1', 0), ('111', 'CLAVESHP', 'TOR_MUN', 1), ('h', 'CLAVE', 'NOM_MUN', 1))): munis(i, n, cl, va, si)
        for f in todo(H + '52', .006, 'NOM_MUN,PELIGRO_IN,CLV'):
            a = f['attributes']; n = len(S); pon(S, f, 'I', N5.get(str(a['PELIGRO_IN']).strip().upper(), 0), a['NOM_MUN'], 2e-5); c = str(a['CLV'] or '').strip().zfill(5)
            for x in S[n:]: x['properties'].update(c=c, p=''.join(M.get(c, ['0'] * 10)))
        for f in todo(H + '49', 0, 'CUERPO_AGU,LOCALIDAD,MUNICIPIO'): a = f['attributes']; pon(S, f, 'I', 5, 'Punto crítico: ' + (a['CUERPO_AGU'] or 'sin nombre') + ', ' + (a['LOCALIDAD'] or a['MUNICIPIO'] or ''))
        for f in todo(G + '380', .004): pon(S, f, 'L', 4, 'Región con deslaves potenciales', 2e-6)
        for f in todo(G + '379', 0): a = f['attributes']; pon(S, f, 'L', 5, 'Deslave registrado: ' + str(a.get('UBICACIÓN') or a.get('MUNICIPIO')))
        for f in todo(G + '377', .004): pon(S, f, 'T', 4 if f['attributes']['AREA_RECEP'].startswith('Loc') else 3, 'Costa que recibe tsunamis ' + f['attributes']['AREA_RECEP'].lower(), 2e-6)
        Z = {'MUY BAJA': 1, 'BAJA': 2, 'MODERADA': 3, 'INTERMEDIA': 3, 'MEDIA': 3, 'ALTA': 4, 'MUY ALTA': 5}
        for f in todo(G + '467', .02): a = f['attributes']; pon(S, f, 'S', Z.get(str(a['ZON2015']).strip().upper(), 0), 'Sismicidad ' + str(a['ZON2015']).strip().lower() + ', ' + str(a['NAME']).strip(), 1e-4)
        for i, (q, g) in {471: ('Suelo firme', 2), 472: ('Suelo de transición', 3), 473: ('Suelo de lago, zona III a', 4), 474: ('Suelo de lago, zona III b', 5), 475: ('Suelo de lago, zona III c', 5), 476: ('Suelo de lago, zona III d', 5)}.items():
            try:
                for f in todo(G + str(i), .0008): pon(S, f, 'S', g, 'Ciudad de México: ' + q, 1e-7)
            except Exception as e: print(i, e)
        P, C, O, T = 'Popocatépetl: ', 'Volcán de Colima: ', 'Pico de Orizaba: ', 'Nevado de Toluca: '
        for i, n, g in ((308, P + 'avalancha', 2), (312, P + 'proyectiles, poco probable', 2), (311, P + 'proyectiles, probable', 3), (310, P + 'proyectiles, muy probable', 5), (337, P + 'lodo (lahar), probable', 3), (336, P + 'lodo (lahar), muy probable', 5), (342, P + 'lava, poco probable', 2), (341, P + 'lava, probable', 3), (340, P + 'lava, muy probable', 5), (160, C + 'lodo e inundación', 4), (161, C + 'flujo de ceniza ardiente', 5), (162, C + 'proyectiles', 5), (102, O + 'lodo e inundación', 4), (101, O + 'material volcánico', 3), (233, T + 'lodo (lahar)', 3), (236, T + 'bloques y ceniza', 4)):
            try:
                for f in todo(G + str(i), .0004): pon(S, f, 'V', g, n, 2e-7)
            except Exception as e: print(i, e)
        B2, X2, J2, N2, M2, Y2, W2 = 'Ceboruco: ', 'El Chichón: ', 'Jocotitlán: ', 'San Martín Tuxtla: ', 'La Malinche: ', 'Tacaná: ', 'Tres Vírgenes: '
        for i, n, g, ch in ((330, P + 'nube ardiente, probable', 4, 0), (333, P + 'nube ardiente, poco probable', 3, 0), (338, P + 'lodo (lahar), poco probable', 2, 2e-6), (76, B2 + 'nube ardiente', 4, 0), (72, B2 + 'lodo (lahar)', 3, 1e-6), (113, O + 'nube ardiente', 4, 0), (109, O + 'lodo (lahar) grande', 3, 2e-6), (155, X2 + 'nube ardiente', 5, 0), (156, X2 + 'oleada ardiente', 4, 0), (154, X2 + 'lodo (lahar)', 4, 0), (164, C + 'avalancha', 2, 0), (202, J2 + 'lodo (lahar)', 3, 0), (216, M2 + 'nube ardiente', 3, 0), (221, M2 + 'lodo (lahar)', 3, 2e-6), (347, N2 + 'nube ardiente', 3, 0), (352, N2 + 'lodo (lahar)', 3, 2e-6), (361, Y2 + 'nube ardiente', 4, 0), (358, Y2 + 'lodo (lahar)', 4, 1e-6), (366, W2 + 'nube ardiente', 3, 0), (371, W2 + 'lodo (lahar)', 3, 2e-6)):
            try:
                for f in todo(G + str(i), .0006): pon(S, f, 'V', g, n, ch or 2e-7)
            except Exception as e: print(i, e, flush=True)
        # ceniza: hasta dónde y cuánta
        for i, n, g in ((318, P + 'rastros de ceniza, muy probable', 2), (316, P + 'ceniza de 1 mm, muy probable', 3), (315, P + 'ceniza de 1 cm, muy probable', 5), (322, P + 'ceniza de 1 mm, probable', 2), (321, P + 'ceniza de 1 cm, probable', 3), (320, P + 'ceniza de 10 cm, probable', 4), (163, C + 'ceniza', 3), (229, T + 'ceniza de 10 cm', 2), (230, T + 'ceniza de 10 cm', 2), (140, X2 + 'ceniza de 3 cm, como en 1982', 4), (141, X2 + 'ceniza de 30 cm, hace 550 años', 3), (211, J2 + 'ceniza y pómez de 10 cm', 2)):
            try:
                for f in todo(G + str(i), .004): pon(S, f, 'Z', g, n, 2e-6)
            except Exception as e: print(i, e, flush=True)
        try:
            for f in todo(G + '100', .004): a = f['attributes']; t = str(a.get('OBSER') or '').lower(); pon(S, f, 'Z', 4 if 'mayor' in t else 3 if 'moder' in t or 'medi' in t else 2, O + 'ceniza y pómez', 2e-6)
        except Exception as e: print(100, e, flush=True)
        for f in todo(G + '2', 0): a = f['attributes']; pon(S, f, 'A', 1, ' '.join(str(a['NOMB']).split())); S[-1]['properties'].update(h=a.get('ELEV') or 0, t=str(a.get('ACTIV') or '').strip().lower(), d=str(a.get('TIPO') or '').strip().lower())
        for i in (510, 511, 512):
            try:
                for f in todo(G + str(i), .001): pon(S, f, 'D', 1, 'Falla ' + str(f['attributes'].get('NOM_FALLA') or 'sin nombre').strip())
            except Exception as e: print(i, e, flush=True)
        for f in todo(G + '242', .0004): pon(S, f, 'R', 1, 'Ruta de evacuación del Popocatépetl')
        def red(c): return [round(c[0], 4), round(c[1], 4)] if isinstance(c[0], (int, float)) else [red(x) for x in c]
        for f in S: f['geometry']['coordinates'] = red(f['geometry']['coordinates'])
        with gzip.open(sys.argv[1], 'wt', 9, encoding='utf-8') as w: json.dump({'type': 'FeatureCollection', 'features': S}, w, ensure_ascii=False, separators=(',', ':'))
        import collections; print(collections.Counter(f['properties']['k'] for f in S))
    elif sys.argv[1] == 'junta': junta(*sys.argv[2:])
    elif sys.argv[1] == 'agua':      # pozos, manantiales y potabilizadoras de CONAGUA en operación y para uso de la población
        R = []
        for f in todo(X + '24', 0, 'DENOMAPROV,MUPIO,USO,OPERANDO,ELAPROVES,TIPOAPROV'):
            a = f['attributes']; m = f.get('geometry') or {}
            if not m.get('x') or not (14 < m['y'] < 33 and -119 < m['x'] < -86) or not str(a['OPERANDO']).upper().startswith('SI') or a['USO'] not in ('PUBLICO URBANO', 'DOMESTICO', 'MULTIPLE', 'SERVICIOS'): continue
            k = 'M' if a['ELAPROVES'] == 'MANANTIAL' else 'P' if a['ELAPROVES'] in ('POZO PROFUNDO', 'NORIA') else ''
            if k: n = titulo(a['DENOMAPROV']); R.append(linea(k, (n if len(n) > 3 else 'Manantial' if k == 'M' else 'Pozo') + ', ' + titulo(a['MUPIO']), m, '', '', 'c'))
        for f in todo(X + '25', 0, 'PPOTNOM,LOCNOM,MUNNOM,STATTIPO'):
            a = f['attributes']; m = f.get('geometry') or {}
            if m.get('x') and a['STATTIPO'] == 'Activa' and 14 < m['y'] < 33: R.append(linea('W', 'Potabilizadora ' + (titulo(a['PPOTNOM']) or titulo(a['LOCNOM']) or titulo(a['MUNNOM'])), m, 's', '', 'c'))
        open(sys.argv[2], 'w', encoding='utf-8').write('\n'.join(R) + '\n'); print(len(R), 'puntos de CONAGUA')
        R = []
        for f in todo(B.replace('ANR/', '') + 'Refugios_Temporales/MapServer/0', 0, 'NOMSERV,TIPO,GEOGRAFICO,F23mun_NOM'):
            a = f['attributes']; m = f.get('geometry') or {}; n = titulo(a['NOMSERV']) or titulo(a['GEOGRAFICO'])
            if m.get('x') and n: R.append(linea('S', n + (', ' + titulo(a['F23mun_NOM']) if limpio(a['F23mun_NOM']) else ''), m, '', '', 'c'))
        open(sys.argv[3], 'w', encoding='utf-8').write('\n'.join(R) + '\n'); print(len(R), 'refugios temporales')
