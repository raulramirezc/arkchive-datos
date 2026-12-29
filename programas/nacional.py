#!/usr/bin/env python3
"""Catálogos nacionales pequeños que van dentro de la app: salud, buscador, puentes y salidas, combustible, repetidores y límites.
Uso: python3 scripts/nacional.py salud    ESTABLECIMIENTO_SALUD_AAAAMM.xlsx salida.tsv.gz
     python3 scripts/nacional.py buscador rnc.gpkg carpeta_con_calles_gz salida.tsv.gz
     python3 scripts/nacional.py via      rnc.gpkg salida.tsv.gz
     python3 scripts/nacional.py gas      places.xml prices.xml salida.tsv.gz
     python3 scripts/nacional.py rep      repeaters.json salida.tsv
     python3 scripts/nacional.py emergencia carpeta_con_zip_del_denue salida.tsv.gz
     python3 scripts/nacional.py estados  mgee.geojson salida.json
Fuentes: DGIS (CLUES), INEGI-SICT-IMT (Red Nacional de Caminos), INEGI (DENUE y Marco Geoestadístico), CNE (precios de combustible) y hearham.com."""
import collections, glob, gzip, json, math, os, re, sqlite3, struct, sys


def gz(p, L):
    with gzip.GzipFile(p, 'wb', 9, mtime=0) as f: f.write(('\n'.join(L) + '\n').encode())
    print(p, len(L), 'renglones,', round(os.path.getsize(p) / 1e6, 2), 'MB')


def punto(b):
    e = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(b[3] >> 1) & 7]; return struct.unpack_from('<dd', b, 8 + e + 5)


MIN = {'de', 'del', 'la', 'las', 'los', 'el', 'y', 'e', 'en', 'con', 'para', 'a', 'al'}
FIJO = {'IMSS', 'ISSSTE', 'UNEME', 'CAAPS', 'SMI', 'CEAPS', 'CESSA', 'UMF', 'HGZ', 'HGR', 'PEMEX', 'SEDENA', 'SEMAR', 'DIF', 'CP', 'SA', 'CV'}


def tit(s):
    s = re.sub(r'\s+', ' ', str(s or '').replace('\t', ' ')).strip()
    if s.upper() != s: return s
    r = []
    for i, w in enumerate(s.split(' ')):
        b = w.lower(); r.append(b if i and b in MIN else w if re.match(r'^([IVX]+|[A-Z]|([A-Z]\.)+)$', w) or w in FIJO else w[:1] + b[1:])
    return ' '.join(r)


# Mismas reglas que ArkClues.java: así, comparar una edición hecha en el teléfono con otra de aquí no inventa cambios
INST = {'IMB': 'IMSS-BIENESTAR', 'IMO': 'IMSS-BIENESTAR', 'IMS': 'IMSS', 'IST': 'ISSSTE', 'SSA': 'SSA', 'CRO': 'Cruz Roja', 'PMX': 'PEMEX', 'PEM': 'PEMEX', 'SDN': 'SEDENA', 'SMA': 'SEMAR', 'SMP': 'Privado', 'HUN': 'Universitario', 'SME': 'Estatal', 'SMM': 'Municipal', 'HIN': 'SSA', 'CIJ': 'SSA'}
CLA = {'IMO': 'IMB', 'PEM': 'PMX', 'HIN': 'SSA', 'CIJ': 'SSA'}; CLS = set('IMB IMS IST SSA CRO PMX SDN SMA SMP HUN SME SMM DIF'.split())


def ti(s, mx):
    o = []
    for p in s.replace('\t', ' ').strip().split():
        m = p.lower()
        o.append(m if m == 's/n' or o and m in ('de', 'del', 'la', 'las', 'los', 'el', 'y', 'e', 'en', 'con', 'para', 'a') else p if re.fullmatch(r'[IVX]+|IMSS|ISSSTE|UNEME|UMF|HGZ|HGR|SSA|S\.?A\.?|C\.?V\.?|NO\.?', p) else m[:1].upper() + m[1:])
    r = ' '.join(o); return r[:mx].strip() if len(r) > mx else r


def tel(s):
    d = re.sub(r'\D', '', s)[-10:]; return '' if len(d) < 7 or len(set(d)) < 3 else d


def salud(x, s):
    from python_calamine import CalamineWorkbook
    R = CalamineWorkbook.from_path(x).get_sheet_by_index(0).to_python(); H = {str(c).strip(): i for i, c in enumerate(R[0])}; L = []; ci = collections.Counter()
    for r in R[1:]:
        def g(k):
            v = r[H[k]]; return '' if v is None else str(int(v)) if isinstance(v, float) and v.is_integer() else str(v).strip()
        if g('ESTATUS DE OPERACION') and not g('ESTATUS DE OPERACION').upper().startswith('EN OPERACI'): continue
        try: la, lo = float(r[H['LATITUD']]), float(r[H['LONGITUD']])
        except ValueError: continue
        if la < 14 or la > 33.5 or lo > -86 or lo < -119: continue
        t, te, co = g('NOMBRE DE TIPOLOGIA').upper(), g('NOMBRE TIPO ESTABLECIMIENTO').upper(), g('NOMBRE COMERCIAL'); no = (g('NOMBRE DE LA UNIDAD') if len(co) < 4 else co).upper(); nv = g('CLAVE NIVEL ATENCION')
        if 'APOYO' in te or 'ASISTENCIA SOCIAL' in te or re.search('MÓVIL|MOVIL|ALMACEN|OFICINA|LABORATORIO', t): continue
        h = 'HOSPITALIZACI' in te
        c = 'P' if 'PSIQUI' in t else 'I' if 'INTEGRAL' in t or 'CON HOSPITALIZACI' in t or 'COMUNITARIO' in no and h else 'E' if h and ('ESPECIALIZAD' in t or re.search('INSTITUTO NACIONAL|ESPECIALIDADES|CARDIO|ONCOL|ORTOPED|NIÑO|INFANTIL|PEDI[AÁ]TR|MUJER|MATERN|PERINAT', no)) else 'H' if h else 'U' if 'ESPECIALIDADES' in t or 'UNEME' in t or nv in '23' and nv else 'C'
        u, ex = tel(g('TELEFONO 1 DEL ESTABLECIMIENTO')), g('EXTENSION TELEFONICA 1 DEL ESTABLECIMIENTO'); u = (u + (' ext. ' + ex if re.fullmatch(r'\d{1,6}', ex) else '')) if u else tel(g('TELEFONO 2 DEL ESTABLECIMIENTO'))
        k = g('CLAVE DE LA INSTITUCION'); n = g('NUMERO EXTERIOR'); q = CLA.get(k, k if k in CLS else 'OTR'); ci[q] += 1; cp = g('CODIGO POSTAL'); a, b = math.floor(la * 1e5 + .5), math.floor(lo * 1e5 + .5)
        L.append((a, b, '\t'.join([c, ti(no, 70), INST.get(k) or ti(g('NOMBRE DE LA INSTITUCION'), 28), nv if nv in ('1', '2', '3') else '', str(a), str(b), ti(g('VIALIDAD') + (' ' + n if re.search(r'\d', n) else ' s/n'), 46), ti(g('ASENTAMIENTO'), 34) + (', CP ' + cp if cp else ''), u, g('CLUES'), q, g('CLAVE DE LA ENTIDAD').zfill(2), ti(g('MUNICIPIO'), 40)])))
    L.sort(); gz(s, [a[2] for a in L]); print(dict(ci))


def buscador(g, car, s):
    """Municipios, localidades, colonias y códigos postales de todo el país. Las calles van aparte, por entidad."""
    D = {}; cab = {}
    for p in sorted(glob.glob(car + '/c[0-9].gz') + glob.glob(car + '/calles_*.gz')):
        m = None
        for l in gzip.open(p, 'rt', encoding='utf-8'):
            k = l[:1]
            if k == '#': q = l.rstrip('\n').split('\t'); m = q[1]; cab.setdefault(m, (int(q[2]), int(q[3]))); D.setdefault(m, {}); dy, dx = int(q[2]) - cab[m][0], int(q[3]) - cab[m][1]; continue
            if k in 'LPA': q = l.rstrip('\n').split('\t'); D[m].setdefault((k, q[1]), [k, q[1], int(q[2]) + dy, int(q[3]) + dx])
    # localidades de la Red Nacional de Caminos que el DENUE no tiene; el municipio se reconoce por las localidades que sí comparten
    c = sqlite3.connect(f'file:{g}?mode=ro', uri=True); muni = {}; n = 0; ya = {}
    for b, no, cv in c.execute('select geom,NOMBRE,CVEGEO from localidad'):
        if not b or not no or no.upper() in ('N/A', 'N/D', 'NINGUNO') or re.match(r'^\d', no): continue
        lo, la = punto(b); muni.setdefault(cv[:5], []).append((no, round(la * 1e5), round(lo * 1e5)))
    for m, d in D.items():
        y0, x0 = cab[m]
        for (k, no), q in d.items():
            if k == 'L': ya.setdefault(no.lower(), []).append((y0 + q[2], x0 + q[3], m))
    for cv, L in muni.items():
        vo = collections.Counter()
        for no, y, x in L:
            for a, b, m in ya.get(no.lower(), ()):
                if abs(a - y) < 2500 and abs(b - x) < 2500: vo[m] += 1
        if not vo: continue
        m = vo.most_common(1)[0][0]; y0, x0 = cab[m]; d = D[m]
        for no, y, x in L:
            if ('L', no) in d: continue
            d['L', no] = ['L', no, y - y0, x - x0]; n += 1
    S = []
    for m in sorted(D): S.append(f'#\t{m}\t{cab[m][0]}\t{cab[m][1]}'); S += ['\t'.join(map(str, D[m][k])) for k in sorted(D[m])]
    print(len(D), 'municipios,', n, 'localidades agregadas'); gz(s, S)


def via(g, s):
    """U puente, A aeropuerto, I pista, P puerto, B central de autobuses, C caseta con tarifas (moto, auto, autobús, camión de 2, 3 y 5 ejes)."""
    c = sqlite3.connect(f'file:{g}?mode=ro', uri=True); L = []; T = {}
    for b, n, t in c.execute('select geom,NOMBRE,TIPO from puente'):
        lo, la = punto(b); L.append(f"U\t{'' if n in ('N/D', 'N/A') else n}\t{round(la * 1e5)}\t{round(lo * 1e5)}\t{ {'C': 'c', 'M': 'm', 'G': 'g'}.get((t or '?')[:1], '')}")
    for b, k, sk, n in c.execute("select geom,CLASE,SUBCLASE,NOMBRE from sitio_de_interes where CLASE in ('Aeropuerto','Pista Aérea','Puerto','Central Camionera')"):
        lo, la = punto(b); q = {'Aeropuerto': 'A', 'Pista Aérea': 'I', 'Puerto': 'P', 'Central Camionera': 'B'}[k]; L.append(f"{q}\t{n}\t{round(la * 1e5)}\t{round(lo * 1e5)}\t{'' if sk == 'N/A' else sk}")
    for i, e, *t in c.execute('select ID_PLAZA,ID_PLAZA_E,T_MOTO,T_AUTO,T_AUTOBUS2,T_CAMION2,T_CAMION3,T_CAMION5 from tarifas'):
        def v(x):
            try: return round(float(x))
            except (TypeError, ValueError): return 0
        T.setdefault(i, {})[e] = [v(x) for x in t]
    for b, n, i in c.execute('select geom,NOMBRE,ID_PLAZA from plaza_cobro'):
        lo, la = punto(b); t = T.get(i, {}); w = t.get(i) or t.get(0) or t.get('N/A') or (max(t.values()) if t else None); L.append(f"C\t{n}\t{round(la * 1e5)}\t{round(lo * 1e5)}\t{','.join(map(str, w)) if w else ''}\t{i}")
    gz(s, sorted(L)); print(collections.Counter(l[0] for l in L), sum(1 for l in L if l[0] == 'C' and l.split('\t')[4]), 'casetas con tarifa')


def emergencia(car, s):
    """Del DENUE: F bomberos, P policía, C protección civil, X Cruz Roja y ambulancias, R refugios y albergues, A agua purificada. Con teléfono."""
    import csv, io, zipfile
    L = []; R = [('F', r'BOMBERO'), ('C', r'PROTECCI[OÓ]N CIVIL'), ('X', r'CRUZ ROJA|CRUZ [AÁ]MBAR|AMBULANCIA|PARAM[EÉ]DIC|RESCATE'), ('R', r'ALBERGUE|REFUGIO'), ('P', r'POLIC[IÍ]A|SEGURIDAD P[UÚ]BLICA|COMANDANCIA|GUARDIA NACIONAL|SEGURIDAD CIUDADANA|TR[AÁ]NSITO MUNICIPAL')]
    for z in sorted(glob.glob(car + '/*.zip')):
        Z = zipfile.ZipFile(z)
        for n in Z.namelist():
            if 'conjunto_de_datos/' not in n or not n.endswith('.csv'): continue
            for r in csv.DictReader(io.TextIOWrapper(Z.open(n), 'latin1', newline='')):
                k = r['CODIGO_ACT']; no = r['NOM_ESTAB'].upper(); q = ''
                if k.startswith('62422'): q = 'R'
                elif k.startswith('62191'): q = 'X'
                elif k[:3] in ('931', '624', '621', '922') and not re.search(r'SINDICATO|DEPORTIV|ACADEMIA|COLEGIO|JUBILAD|ANIMAL|CANIN|PERRO|MASCOTA|GAT', no): q = next((a for a, b in R if re.search(b, no)), '')
                if not q or q == 'R' and re.search(r'ANIMAL|CANIN|PERR|MASCOTA|GAT', no): continue
                try: la, lo = round(float(r['LATITUD']) * 1e5), round(float(r['LONGITUD']) * 1e5)
                except ValueError: continue
                t = re.sub(r'\D', '', r.get('TELEFONO') or ''); L.append((la, lo, '\t'.join([q, tit(r['NOM_ESTAB']), str(la), str(lo), (tit(r['NOM_VIAL']) + ' ' + re.sub(r'\.0$', '', r['NUMERO_EXT'].strip())).strip()[:46], tit(r['MUNICIPIO']), t if len(t) == 10 else '', r['CVE_ENT'].strip()])))
    L = sorted(set(L)); gz(s, [l[2] for l in L]); print(collections.Counter(l[2][0] for l in L), sum(1 for l in L if l[2].split('\t')[6]), 'con teléfono')


def gas(a, b, s):
    x = open(a, encoding='utf-8-sig').read(); y = open(b, encoding='utf-8-sig').read(); P = collections.defaultdict(dict); L = []
    for i, q in re.findall(r'<place place_id="(\d+)">(.*?)</place>', y, re.S):
        for k, v in re.findall(r'<gas_price type="(\w+)">([\d.]+)<', q): P[i][k[0]] = v
    for i, q in re.findall(r'<place place_id="(\d+)">(.*?)</place>', x, re.S):
        n = re.search(r'<name>(.*?)</name>', q, re.S); lo = re.search(r'<x>([-\d.]+)<', q); la = re.search(r'<y>([-\d.]+)<', q)
        if not lo or not la or not (14 < float(la[1]) < 33 and -119 < float(lo[1]) < -86): continue
        p = P[i]; nn = re.sub(r'[,\s]*(S\.? ?A\.?,? ?(P\.? ?I\.?)?|S\.? ?DE ?R\.? ?L\.?) ?DE ?C\.? ?V\.?.*$', '', n[1].replace('&amp;', '&'), flags=re.I) if n else ''; L.append((round(float(la[1]) * 1e5), round(float(lo[1]) * 1e5), tit(nn), p.get('r', ''), p.get('p', ''), p.get('d', '')))
    L.sort(); gz(s, ['\t'.join(map(str, l)) for l in L])


def rep(j, s):
    L = []
    for x in json.load(open(j)):
        la, lo = float(x.get('latitude') or 0), float(x.get('longitude') or 0); cs = str(x.get('callsign', '')).upper()
        if not re.match(r'^(X[EF]|4[ABC]|6[DEFGHIJ])\d', cs) or not (14 < la < 33 and -119 < lo < -86): continue
        L.append('\t'.join(map(str, [cs, round(la * 1e5), round(lo * 1e5), round(x['frequency'] / 1000), round((x.get('offset') or 0) / 1000), x.get('encode') or '', x.get('mode') or '', re.sub(r',+', ',', re.sub(r',? Mexico$', '', re.sub(r'\s+', ' ', x.get('city') or ''))).strip(', '), 1 if x.get('operational') else 0])))
    open(s, 'w', encoding='utf-8').write('\n'.join(sorted(L)) + '\n'); print(len(L), 'repetidores')


def estados(g, s):
    import shapely.geometry as G
    F = []
    for f in json.load(open(g, encoding='utf-8'))['features']:
        z = G.shape(f['geometry']).simplify(.02); Z = list(z.geoms) if hasattr(z, 'geoms') else [z]; P = [p for p in Z if p.area > .002] or [max(Z, key=lambda p: p.area)]
        a = f['properties']; b = z.bounds; F.append({'c': a['cve_ent'], 'n': re.sub(' de (Zaragoza|Ocampo|Ignacio de la Llave)$', '', a['nomgeo']), 'b': [round(v, 3) for v in b], 'g': [[[round(x, 3), round(y, 3)] for x, y in p.exterior.coords] for p in P]})
    F.sort(key=lambda f: f['c']); json.dump(F, open(s, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); print(len(F), sum(len(p) for f in F for p in f['g']), 'puntos', os.path.getsize(s) // 1000, 'KB')


if __name__ == '__main__': globals()[sys.argv[1]](*sys.argv[2:])
