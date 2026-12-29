#!/usr/bin/env python3
"""Módulo de caminos para calcular rutas sin internet, hecho con la Red Nacional de Caminos (INEGI, SICT, IMT).
Uso: python3 scripts/caminos.py rnc2026.gpkg app/src/main/assets/app/datos/caminos.bin [lon0 lon1 lat0 lat1]
     python3 scripts/caminos.py rnc2026.gpkg caminos_17.bin --entidad estados.geojson 17     (la entidad y 15 km alrededor)
     python3 scripts/caminos.py rnc2026.gpkg caminos_mx.bin --principal                      (red principal de todo el país)

Formato «ARKCAM1» (números en little-endian):
  8 bytes 'ARKCAM1\\n' · uint32 largo del índice · índice JSON · bloques comprimidos con gzip, en el orden del índice.
Bloques (N nodos, E tramos):
  nlat, nlon  varint zigzag, diferencias en 1e-5 grados (los nodos van ordenados por celda)
  u           varint, diferencia del nodo inicial con el tramo anterior (ordenados por u)
  v           varint zigzag, nodo final menos nodo inicial
  len         varint, metros × 2 · vel uint8 km/h · tipo uint8 · ban uint8 (bits abajo) · nom varint, índice del nombre
  geo         por tramo: 2n en zigzag (n puntos intermedios) y n pares de diferencias zigzag en 1e-5 grados desde el nodo u
  man         varint por giro prohibido: tramo×2+sentido de entrada y de salida
  mal         varint por maniobra prohibida de tres a seis tramos: cuántos son y tramo×2+sentido de cada uno
  txt         nombres separados por salto de línea · cas JSON de plazas de cobro
ban: 1 se recorre de u a v · 2 se recorre de v a u · 4 cuota · 8 sin pavimento · 16 red principal en auto · 32 red principal a pie · 64 cerrado a vehículos"""
import array, collections, gzip, json, math, sqlite3, struct, sys, time
import numpy as np

TIPO = {'Calle': 0, 'Carretera': 1, 'Camino': 2, 'Enlace': 3, 'Glorieta': 4, 'Retorno': 5, 'Retorno U': 5, 'Andador': 6, 'Peatonal': 6, 'Vereda': 7}
AVE = {'Avenida', 'Boulevard', 'Calzada', 'Eje vial', 'Periférico', 'Viaducto', 'Circuito', 'Diagonal'}
AB = {'Avenida': 'Av.', 'Boulevard': 'Blvd.', 'Calzada': 'Calz.', 'Privada': 'Priv.', 'Cerrada': 'Cda.', 'Prolongación': 'Prol.', 'Callejón': 'Cjón.', 'Circuito': 'Cto.', 'Eje vial': 'Eje', 'Periférico': 'Periférico', 'Viaducto': 'Viaducto', 'Diagonal': 'Diag.', 'Carretera': '', 'Camino': 'Camino', 'Vereda': 'Vereda', 'Enlace': '', 'Glorieta': 'Glorieta', 'Retorno': '', 'Retorno U': '', 'Ampliación': 'Ampl.', 'Otro': '', 'Andador': 'And.', 'Peatonal': '', 'Calle': 'Calle'}
SIN = {'N/A', 'N/D', 'NINGUNO', 'SIN NOMBRE', '', 'NULL'}


def linea(b):
    """Coordenadas de una LINESTRING de GeoPackage."""
    e = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(b[3] >> 1) & 7]; o = 8 + e; t, n = struct.unpack_from('<II', b, o + 1)
    d = 2 if t < 1000 and not t & 0xE0000000 else 3
    return np.frombuffer(b, '<f8', n * d, o + 9).reshape(n, d)[:, :2]


def simplifica(p, m=4.0):
    if len(p) <= 2: return p
    k = math.cos(math.radians(p[0][1])) * 111320; q = p * (k, 110574); s = np.zeros(len(p), bool); s[0] = s[-1] = True; pila = [(0, len(p) - 1)]
    while pila:
        i, j = pila.pop()
        if j - i < 2: continue
        a, b = q[i], q[j]; ab = b - a; L = float(ab @ ab) or 1e-9; w = q[i + 1:j] - a; t = np.clip(w @ ab / L, 0, 1); r = w - t[:, None] * ab; d = (r * r).sum(1); x = int(d.argmax())
        if d[x] > m * m: s[i + 1 + x] = True; pila += [(i, i + 1 + x), (i + 1 + x, j)]
    return p[s]


def nombre(t, n, c, pe, ad):
    n = '' if n is None or n.strip().upper() in SIN else ' '.join(n.split()); c = '' if c is None or c.strip().upper() in SIN else c.strip()
    if t in ('Carretera', 'Enlace') and c: r = ('MEX ' if ad == 'Federal' or pe else '') + c + ('D' if pe and not c.endswith('D') else ''); return r + (' ' + n if n else '')
    p = AB.get(t, '')
    if n and p and n.lower().startswith(p.lower().rstrip('.')): p = ''
    return (p + ' ' + n).strip() if n else ('' if t in ('Calle', 'Enlace', 'Retorno', 'Retorno U', 'Otro', 'Carretera', 'Peatonal', 'Andador', 'Privada', 'Cerrada') else p if t in ('Camino', 'Vereda', 'Glorieta') else '')


def var(a, z=False):
    """Enteros a varint; z: con signo."""
    a = np.asarray(a, np.int64)
    if z: a = np.where(a < 0, -2 * a - 1, 2 * a)
    a = a.astype(np.uint64); o = np.zeros((len(a), 5), np.uint8); n = np.ones(len(a), int); r = a.copy()
    for i in range(5):
        o[:, i] = (r & np.uint64(127)).astype(np.uint8); r >>= np.uint64(7); m = r > 0; o[m, i] |= 128; n += m
    return o[np.arange(5) < n[:, None]].tobytes()


def main(src, dst, x0=-100.75, x1=-96.65, y0=17.75, y1=21.45, zona=None, principal=False):
    t0 = time.time(); c = sqlite3.connect(f'file:{src}?mode=ro', uri=True)
    ids, U, V, G, Vel, Tip, Ban, Nom, Len = [], [], [], [], [], [], [], [], []; txt = {'': 0}
    q = '''select ID_RED,UNION_INI,UNION_FIN,geom,TIPO_VIAL,NOMBRE,CODIGO,COND_PAV,PEAJE,ADMINISTRA,CIRCULA,VELOCIDAD,LONGITUD,ESTATUS,CONDICION from red_vial
           where fid in (select id from rtree_red_vial_geom where minx<? and maxx>? and miny<? and maxy>?)'''
    if principal:      # carreteras y vías mayores, más las calles que las unen dentro de las ciudades (troncal.py)
        from troncal import troncal
        c.execute('create temp table tr(id text primary key)'); c.executemany('insert or ignore into tr values (?)', ((str(i),) for i in troncal(src)))
        q += " and (TIPO_VIAL in ('Carretera','Enlace') or cast(ESCALA_VIS as int)<=%d or cast(ID_RED as text) in (select id from tr))" % PRINC
    for i, u, v, g, t, n, cod, pav, pe, ad, ci, ve, lo, es, co in c.execute(q, (x1, x0, y1, y0)):
        if ci == 'N/A' or es != 'Habilitado' or co == 'En construcción - cerrado': continue
        if zona is not None and not zona(linea(g)): continue
        pe = pe == 'Si'; b = {'Dos sentidos': 3, 'Un sentido': 1}.get(ci, 64) | (4 if pe else 0) | (8 if pav == 'Sin pavimento' else 0)
        ids.append(i); U.append(u); V.append(v); G.append(simplifica(linea(g))); Vel.append(int(ve)); Ban.append(b); Len.append(lo)
        Tip.append(8 if t in AVE else TIPO.get(t, 0)); Nom.append(txt.setdefault(nombre(t, n, cod, pe, ad), len(txt)))
    print(len(ids), 'tramos leídos,', len(txt), 'nombres,', round(time.time() - t0), 's', flush=True)
    U, V, Vel, Tip, Ban, Nom = (np.array(a, np.int64) for a in (U, V, Vel, Tip, Ban, Nom)); Len = np.array(Len)
    nod, inv = np.unique(np.concatenate([U, V]), return_inverse=True); U, V = inv[:len(U)], inv[len(U):]; N = len(nod)
    pos = {i: k for k, i in enumerate(ids)}
    # giros prohibidos de dos tramos y maniobras de tres a seis (por ejemplo, el retorno por un cruce corto de camellón)
    man, mal = [], []; fijo = np.zeros(N, bool); ex = (U.copy(), V.copy())
    for un, *s in c.execute('select ID_UNION,ID_RED1,ID_RED2,ID_RED3,ID_RED4,ID_RED5,ID_RED6 from maniobra_prohibida'):
        s = [pos.get(int(a)) for a in s if a != 'N/A']; k = np.searchsorted(nod, un)
        if len(s) < 2 or None in s or k >= N or nod[k] != un: continue
        if len(s) == 2: fijo[k] = True; man.append((*s, k)); continue
        K = [int(k)]      # uniones por las que pasa la maniobra; deben encadenar
        for e in s[1:-1]:
            p, q_ = int(ex[0][e]), int(ex[1][e]); K.append(q_ if K[-1] == p else p if K[-1] == q_ else -1)
            if K[-1] < 0 or p == q_: break
        if len(K) == len(s) - 1 and K[-1] >= 0: fijo[K] = True; mal.append((s, K))
    # une los tramos seguidos del mismo camino
    gr = np.bincount(U, minlength=N) + np.bincount(V, minlength=N); ady = collections.defaultdict(list)
    for e in np.nonzero((gr[U] == 2) & ~fijo[U])[0]: ady[U[e]].append(int(e))
    for e in np.nonzero((gr[V] == 2) & ~fijo[V])[0]: ady[V[e]].append(int(e))
    cl = np.stack([Vel, Tip, Ban, Nom], 1); viva = np.ones(len(U), bool); dest = np.arange(len(U)); U, V = U.copy(), V.copy(); unidos = 0
    for n, L in ady.items():
        if len(L) != 2 or L[0] == L[1]: continue
        a, b = L; 
        while dest[a] != a: a = int(dest[a])
        while dest[b] != b: b = int(dest[b])
        if a == b or not (cl[a] == cl[b]).all(): continue
        una = cl[a][2] & 3 == 1
        if una:
            if V[a] != n: a, b = b, a
            if V[a] != n or U[b] != n: continue
        else:
            if V[a] != n: U[a], V[a] = V[a], U[a]; G[a] = G[a][::-1]
            if U[b] != n: U[b], V[b] = V[b], U[b]; G[b] = G[b][::-1]
            if V[a] != n or U[b] != n: continue
        if U[a] == V[b]: continue
        G[a] = np.concatenate([G[a], G[b][1:]]); V[a] = V[b]; Len[a] += Len[b]; viva[b] = False; dest[b] = a; G[b] = None; unidos += 1
    print(unidos, 'uniones,', int(viva.sum()), 'tramos,', round(time.time() - t0), 's', flush=True)
    E = np.nonzero(viva)[0]
    # componentes: en auto, la mayor fuertemente conexa; a pie, la mayor sin sentido
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    u, v, b = U[E], V[E], Ban[E]; f, r = b & 1 > 0, b & 2 > 0
    _, k = connected_components(coo_matrix((np.ones(f.sum() + r.sum(), np.int8), (np.r_[u[f], v[r]], np.r_[v[f], u[r]])), (N, N)), directed=True, connection='strong')
    g = np.bincount(k).argmax(); auto = (k[u] == g) & (k[v] == g) & (b & 3 > 0)
    _, k = connected_components(coo_matrix((np.ones(len(u), np.int8), (u, v)), (N, N)), directed=False); g = np.bincount(k).argmax(); pie = k[u] == g
    b = b | np.where(auto, 16, 0) | np.where(pie, 32, 0); q = auto | pie; E, u, v, b = E[q], u[q], v[q], b[q]
    print(int(auto.sum()), 'en la red de auto,', int(pie.sum()), 'a pie,', len(E), 'quedan', flush=True)
    # nodos en orden de celda (curva Z) para comprimir
    xy = np.zeros((N, 2)); 
    for e in E: xy[U[e]] = G[e][0]; xy[V[e]] = G[e][-1]
    us = np.unique(np.r_[u, v]); X = np.round(xy[us, 0] * 1e5).astype(np.int64); Y = np.round(xy[us, 1] * 1e5).astype(np.int64)
    def z(a): 
        a = (a >> 8).astype(np.uint64)
        for s, m in ((8, 0x00FF00FF), (4, 0x0F0F0F0F), (2, 0x33333333), (1, 0x55555555)): a = (a | (a << np.uint64(s))) & np.uint64(m)
        return a
    o = np.lexsort((X, z(X - X.min()) | (z(Y - Y.min()) << np.uint64(1)))); us, X, Y = us[o], X[o], Y[o]; nuevo = np.full(N, -1); nuevo[us] = np.arange(len(us))
    u, v = nuevo[u], nuevo[v]; o = np.lexsort((v, u)); E, u, v, b = E[o], u[o], v[o], b[o]
    ix = np.full(len(U), -1); ix[E] = np.arange(len(E))
    # geometría
    geo = array.array('q'); 
    for e, a in zip(E, u):
        p = np.round(G[e] * 1e5).astype(np.int64); m = p[1:-1]
        if len(m): m = m[np.r_[True, (np.diff(m, axis=0) != 0).any(1)]]
        geo.append(2 * len(m)); d = np.diff(np.vstack([[X[a], Y[a]], m]), axis=0).ravel() if len(m) else ()
        geo.extend(d.tolist() if len(m) else ())
    geo = np.frombuffer(geo, np.int64); 
    us_ = np.unique(Nom[E]); T = [''] * len(us_); inv_t = {i: s for s, i in txt.items()}; fr = np.bincount(Nom[E])
    orden = sorted(us_.tolist(), key=lambda i: -fr[i]); nn = np.zeros(max(us_) + 1, np.int64)
    for k, i in enumerate(orden): nn[i] = k; T[k] = inv_t[i]
    M = []
    for a, bb, n in man:
        while dest[a] != a: a = int(dest[a])
        while dest[bb] != bb: bb = int(dest[bb])
        ia, ib, k = ix[a], ix[bb], nuevo[n]
        if ia < 0 or ib < 0 or k < 0: continue
        if v[ia] == k and u[ia] != k: sa = 0
        elif u[ia] == k and v[ia] != k: sa = 1
        else: continue
        if u[ib] == k and v[ib] != k: sb = 0
        elif v[ib] == k and u[ib] != k: sb = 1
        else: continue
        M += [ia * 2 + sa, ib * 2 + sb]
    ML, nl = [], 0
    for s, K in mal:
        o_ = []
        for j, a in enumerate(s):
            while dest[a] != a: a = int(dest[a])
            i, k = ix[a], nuevo[K[min(j, len(K) - 1)]]
            if i < 0 or k < 0 or u[i] == v[i]: break
            sale = j == len(K)      # el último tramo sale de la unión; los demás llegan a ella
            if (u[i] if sale else v[i]) == k: o_.append(i * 2)
            elif (v[i] if sale else u[i]) == k: o_.append(i * 2 + 1)
            else: break
        if len(o_) == len(s): ML += [len(s), *o_]; nl += 1
    tar = {}
    for p, q_, s, au in c.execute('select ID_PLAZA,ID_PLAZA_E,NOMBRE_ENT,T_AUTO from tarifas'): tar.setdefault(p, []).append([q_, au])
    cas = [[i, round(y * 1e5), round(x * 1e5), n, s, m_, fu, tar.get(i, [])] for i, x, y, n, s, m_, fu in ((i, *struct.unpack_from('<dd', g_, len(g_) - 16), n, s, m_, fu) for i, g_, n, s, m_, fu in c.execute('select ID_PLAZA,geom,NOMBRE,SECCION,MODALIDAD,FUNCIONAL from plaza_cobro')) if x0 < x < x1 and y0 < y < y1]
    B = [('nlat', var(np.diff(Y, prepend=0), True)), ('nlon', var(np.diff(X, prepend=0), True)), ('u', var(np.diff(u, prepend=0))), ('v', var(v - u, True)), ('len', var(np.maximum(1, np.round(Len[E] * 2)))),
         ('vel', Vel[E].astype(np.uint8).tobytes()), ('tipo', Tip[E].astype(np.uint8).tobytes()), ('ban', b.astype(np.uint8).tobytes()), ('nom', var(nn[Nom[E]])), ('geo', var(geo, True)), ('man', var(np.array(M, np.int64))), ('mal', var(np.array(ML, np.int64))),
         ('txt', '\n'.join(T).encode()), ('cas', json.dumps(cas, ensure_ascii=False, separators=(',', ':')).encode())]
    Z = [(k, gzip.compress(d, 9, mtime=0), len(d)) for k, d in B]
    ind = json.dumps({'v': 1, 'fuente': 'INEGI, SICT, IMT. Red Nacional de Caminos 2026', 'N': len(us), 'E': len(E), 'caja': [x0, y0, x1, y1], 'b': [[k, len(z_), n] for k, z_, n in Z]}, ensure_ascii=False, separators=(',', ':')).encode()
    with open(dst, 'wb') as f:
        f.write(b'ARKCAM1\n' + struct.pack('<I', len(ind)) + ind)
        for _, z_, _ in Z: f.write(z_)
    print(len(us), 'nodos', len(E), 'tramos', len(T), 'nombres', len(M) // 2, 'giros prohibidos', nl, 'maniobras largas de', len(mal), len(cas), 'plazas', {k: len(z_) for k, z_, _ in Z}, round(sum(len(z_) for _, z_, _ in Z) / 1e6, 1), 'MB', round(time.time() - t0), 's')


PRINC = 2


def entidad(ruta, cve, margen=.14):
    """Filtro: ¿el tramo toca la entidad o su orilla de unos 15 km?"""
    import shapely.geometry as G
    from shapely.prepared import prep
    f = next(f for f in json.load(open(ruta, encoding='utf-8'))['features'] if f['properties'].get('cve_ent', f['properties'].get('c')) == cve)
    z = G.shape(f['geometry']).simplify(.003).buffer(margen); p = prep(z); b = z.bounds
    return (b[0], b[2], b[1], b[3]), lambda l: p.contains(G.Point(l[0])) or p.contains(G.Point(l[-1]))


if __name__ == '__main__':
    a = sys.argv
    if '--entidad' in a: i = a.index('--entidad'); c, z = entidad(a[i + 1], a[i + 2]); main(a[1], a[2], *c, zona=z)
    elif '--principal' in a: main(a[1], a[2], -118.7, -86.5, 14.3, 32.9, principal=True)
    else: main(a[1], a[2], *map(float, a[3:7]))
