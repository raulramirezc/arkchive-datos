#!/usr/bin/env python3
"""Índice de lugares para buscar sin internet en ARKCHIVE: localidades, colonias, códigos postales, calles y establecimientos útiles.
Fuente: INEGI, Directorio Estadístico Nacional de Unidades Económicas (DENUE), descarga masiva en CSV por entidad.
Uso: python3 scripts/lugares.py carpeta_con_zip salida_calles.tsv.gz salida_sitios.tsv.gz
Los zip se bajan de https://www.inegi.org.mx/contenidos/masiva/denue/denue_<entidad>_csv.zip
La ubicación de una calle en una colonia es la mediana de sus establecimientos: una calle sin establecimientos no aparece."""
import csv, collections, glob, gzip, io, re, statistics, sys, zipfile

EST = dict(zip([f'{i:02d}' for i in range(1, 33)], 'Ags.|BC|BCS|Camp.|Coah.|Col.|Chis.|Chih.|CDMX|Dgo.|Gto.|Gro.|Hgo.|Jal.|Méx.|Mich.|Mor.|Nay.|NL|Oax.|Pue.|Qro.|Q. Roo|SLP|Sin.|Son.|Tab.|Tamps.|Tlax.|Ver.|Yuc.|Zac.'.split('|')))
MIN = {'de', 'del', 'la', 'las', 'los', 'el', 'y', 'e', 'en', 'a', 'al'}
ROM = re.compile(r'^(I{1,3}|IV|VI{0,3}|IX|XI{0,3}|XIV|XVI{0,3}|XIX|XX)$')
SIN = {'', 'NINGUNO', 'SIN NOMBRE', 'SN', 'S/N', 'INNOMINADA', 'NO ESPECIFICADO', 'SIN REFERENCIA', 'DOMICILIO CONOCIDO'}
TIPO = {'AVENIDA': 'Av.', 'BOULEVARD': 'Blvd.', 'CALZADA': 'Calz.', 'CARRETERA': 'Carr.', 'PRIVADA': 'Priv.', 'CERRADA': 'Cda.', 'CALLEJON': 'Cjón.', 'PROLONGACION': 'Prol.', 'CIRCUITO': 'Cto.', 'PERIFERICO': 'Periférico', 'EJE VIAL': 'Eje', 'ANDADOR': 'And.', 'CAMINO': 'Camino', 'CALLE': 'Calle', 'RETORNO': 'Ret.', 'DIAGONAL': 'Diag.', 'AUTOPISTA': 'Autopista', 'PASAJE': 'Pasaje', 'VIADUCTO': 'Viaducto', 'TERRACERIA': 'Terracería', 'VEREDA': 'Vereda', 'PEATONAL': 'Peatonal', 'AMPLIACION': 'Ampl.', 'CORREDOR': 'Corredor'}
# clase del sitio por inicio del código SCIAN: H hospital, S consulta y clínica, F farmacia, G gasolinera, A agua, V víveres, T herramienta, D dormir, M mecánica, E escuela, P seguridad y protección civil
SITIO = [('62422', 'R'), ('6221', 'H'), ('6222', 'H'), ('6223', 'H'), ('6211', 'S'), ('6214', 'S'), ('6215', 'S'), ('6219', 'S'), ('46411', 'F'), ('46841', 'G'), ('46842', 'G'), ('312112', 'A'), ('2221', 'A'), ('462', 'V'), ('46711', 'T'), ('46721', 'T'), ('7211', 'D'), ('72121', 'D'), ('81111', 'M'), ('6111', 'E'), ('6113', 'E')]
SEG = re.compile(r'BOMBERO|PROTECCION CIVIL|CRUZ ROJA|AMBULANCIA|PARAMEDIC|POLICIA|SEGURIDAD PUBLICA|COMANDANCIA|GUARDIA NACIONAL|ALBERGUE|REFUGIO TEMPORAL')


def nombre(t):
    t = re.sub(r'\s+', ' ', t.replace('\t', ' ').strip())
    if not t: return ''
    if t.upper() != t: return t
    p = []
    for i, w in enumerate(t.split(' ')):
        b = w.lower()
        p.append(b if i and b in MIN else w if ROM.match(w) or re.match(r'^[A-Z]\.?$', w) and len(w) == 1 else w[:1] + b[1:])
    return ' '.join(p)


def filas(ruta):
    for z in sorted(glob.glob(ruta + '/*.zip')):
        Z = zipfile.ZipFile(z)
        for n in Z.namelist():
            if 'conjunto_de_datos/' in n and n.endswith('.csv'):
                yield from csv.DictReader(io.TextIOWrapper(Z.open(n), 'latin1', newline=''))


def main(ent, s1, s2):
    mun = {}; loc = collections.defaultdict(list); col = collections.defaultdict(list); cp = collections.defaultdict(list); cal = collections.defaultdict(list); sit = collections.defaultdict(list); n = 0
    for r in filas(ent):
        try: la, lo = float(r['LATITUD']), float(r['LONGITUD'])
        except ValueError: continue
        n += 1; m = r['CVE_ENT'].strip() + r['CVE_MUN'].strip(); mun.setdefault(m, nombre(r['MUNICIPIO']))
        l = nombre(r['LOCALIDAD']); a = r['NOMB_ASENT'].strip().upper(); c = r['COD_POSTAL'].strip(); v = r['NOM_VIAL'].strip().upper(); t = r['TIPO_VIAL'].strip().upper()
        a = '' if a in SIN or re.search(r'[BCDFGHJKLMNÑPQRSTVWXZ]{6,}', a) else nombre(a); c = c if re.match(r'^\d{5}$', c) and c != '00000' else ''
        v = re.sub(r'^(AV\.?|AVENIDA|CALLE|C\.|BLVD\.?|BOULEVARD|CALZ\.?|CALZADA|CARR\.?|CARRETERA|PRIV\.?|PRIVADA|CDA\.?|CERRADA|PROL\.?|PROLONGACION)\s+(?=\S)', '', v) if TIPO.get(t) else v
        v = '' if v in SIN else ((TIPO.get(t, '') + ' ') if TIPO.get(t) else '') + nombre(v)
        num = re.match(r'^\d+', r['NUMERO_EXT'].strip()); num = int(num.group()) if num else 0
        if l: loc[m, l].append((la, lo))
        if a: col[m, a].append((la, lo, c))
        if c: cp[m, c].append((la, lo))
        if v: cal[m, v, a or l, c].append((la, lo, num if num < 60000 else 0))
        k = next((q for p, q in SITIO if r['CODIGO_ACT'].startswith(p)), None)
        if r['CODIGO_ACT'][:3] in ('931', '624', '621', '561') and SEG.search(r['NOM_ESTAB'].upper()) and not re.search(r'SINDICATO|DEPORTIV', r['NOM_ESTAB'].upper()): k = k if k == 'R' else 'P'
        if k: sit[m].append((k, nombre(r['NOM_ESTAB']), (v + (' ' + str(num) if num else '')).strip(), a, la, lo))
    md = statistics.median
    def por(D):                                    # por municipio, una sola pasada
        o = collections.defaultdict(list)
        for k in sorted(D): o[k[0]].append((k, D[k]))
        return o
    loc_, cp_, col_, cal_ = por(loc), por(cp), por(col), por(cal)
    mx = collections.Counter()
    for (m, c), L in cp.items(): mx[c] = max(mx[c], len(L))   # un CP mal escrito aparece en municipios ajenos: solo se conserva donde pesa
    A, B, nc = [], [], 0
    for m in sorted(mun):
        P = [p for k, L in loc_[m] for p in L]
        y0, x0 = round(md([p[0] for p in P]) * 1e5), round(md([p[1] for p in P]) * 1e5)
        d = lambda la, lo: f'{round(la * 1e5) - y0}\t{round(lo * 1e5) - x0}'
        cab = f'#\t{mun[m]}, {EST[m[:2]]}\t{y0}\t{x0}'
        A.append(cab)
        for (q, l), L in loc_[m]:
            A.append(f'L\t{l}\t' + d(md([p[0] for p in L]), md([p[1] for p in L])))
        for (q, c), L in cp_[m]:
            if len(L) * 5 < mx[c]: continue
            A.append(f'P\t{c}\t' + d(md([p[0] for p in L]), md([p[1] for p in L])))
        for (q, a), L in sorted(col_[m], key=lambda e: -len(e[1])):   # primero las que más pesan; con menos de 3 registros suelen ser errores de captura
            if len(L) < 3: continue
            nc += 1
            A.append(f'A\t{a}\t' + d(md([p[0] for p in L]), md([p[1] for p in L])) + '\t' + collections.Counter(p[2] for p in L).most_common(1)[0][0])
        for (q, v, a, c), L in cal_[m]:
            N = sorted(p for p in ((p[2], p[0], p[1]) for p in L) if p[0]); y = d(md([p[0] for p in L]), md([p[1] for p in L]))
            e = ''
            if len(N) > 1 and N[-1][0] > N[0][0]: e = f'\t{N[0][0]}\t{d(N[0][1], N[0][2])}\t{N[-1][0]}\t{d(N[-1][1], N[-1][2])}'
            A.append(f'C\t{v}\t{y}\t{a}\t{c}{e}')
        if sit[m]:
            B.append(cab)
            for k, nm, v, a, la, lo in sorted(sit[m]): B.append(f'{k}\t{nm}\t{d(la, lo)}\t{v}\t{a}')
    for s, L in ((s1, A), (s2, B)):
        with open(s, 'wb') as f:
            with gzip.GzipFile(fileobj=f, mode='wb', compresslevel=9, mtime=0, filename='') as g: g.write('\n'.join(L).encode())
    print(n, 'establecimientos', len(mun), 'municipios', len(loc), 'localidades', nc, 'colonias', len({k[1] for k in cp}), 'CP', len(cal), 'tramos de calle', sum(map(len, sit.values())), 'sitios')


if __name__ == '__main__': main(*sys.argv[1:4])
