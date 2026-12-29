"""Tramos que faltan a la red principal para ir de cualquier cabecera municipal a cualquier otra.
Calcula en la red completa los caminos más rápidos, con y sin cuota, desde cabeceras repartidas en los 32 estados, y junta los tramos que usan.
Así las calles que unen dos carreteras dentro de una ciudad quedan en la red del país."""
import sqlite3, time, sys, numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

VELA = [5, 10, 20, 36, 54, 61, 65, 71, 72, 73, 85, 93]      # las mismas velocidades efectivas que usa la app

def troncal(src, por_estado=4):
    t0 = time.time(); c = sqlite3.connect(f'file:{src}?mode=ro', uri=True)
    q = "select ID_RED,UNION_INI,UNION_FIN,CIRCULA,PEAJE,VELOCIDAD,LONGITUD,COND_PAV from red_vial where CIRCULA<>'N/A' and ESTATUS='Habilitado' and CONDICION<>'En construcción - cerrado'"
    I, U, V, S, W = [], [], [], [], []
    for i, u, v, ci, pe, ve, lo, pav in c.execute(q):
        if ci not in ('Dos sentidos', 'Un sentido'): continue
        ve = int(ve); k = VELA[min(11, round(ve / 10))] * (.7 if pav == 'Sin pavimento' and ve <= 40 else 1); I.append(i); U.append(u); V.append(v); S.append((ci[0] == 'D') + 2 * (pe == 'Si')); W.append(lo / (k / 3.6))
    I, U, V, S, W = (np.array(a) for a in (I, U, V, S, W)); nod, inv = np.unique(np.concatenate([U, V]), return_inverse=True); u, v = inv[:len(U)], inv[len(U):]; N = len(nod)
    d = S & 1 > 0; A, B, P, T = np.r_[u, v[d]], np.r_[v, u[d]], np.r_[W, W[d]], np.r_[S > 1, (S > 1)[d]]; J = np.r_[np.arange(len(u)), np.nonzero(d)[0]]
    print(N, 'uniones,', len(A), 'arcos,', round(time.time() - t0), 's', flush=True)
    # cabeceras: la unión de un tramo que toca la localidad 0001 de cada municipio
    pos = dict(zip(I.tolist(), range(len(I)))); cab = {}
    for g, r in c.execute("select l.CVEGEO,t.ID_RED from localidad l join tred_localidad t on t.ID_LOC=l.ID_LOC where substr(l.CVEGEO,6,4)='0001'"):
        if r in pos and g not in cab: cab[g] = int(u[pos[r]])
    print(len(cab), 'cabeceras', flush=True); K = sorted(cab); des = np.array(sorted(set(cab.values())))
    sal = []
    for e in range(1, 33):
        x = [k for k in K if k[:2] == '%02d' % e]; sal += [cab[x[int(i * (len(x) - 1) / max(1, por_estado - 1))]] for i in range(min(por_estado, len(x)))]
    usa = np.zeros(len(u), bool)
    for modo in (1, 40):
        w = P * np.where(T, modo, 1); o = np.lexsort((w, B, A)); a, b = A[o], B[o]; pri = np.r_[True, (a[1:] != a[:-1]) | (b[1:] != b[:-1])]; o = o[pri]; a, b, w, j = A[o], B[o], w[o], J[o]
        M = csr_matrix((np.maximum(w, 1e-3), (a, b)), (N, N)); clave = a.astype(np.int64) * N + b      # ya ordenada
        for n, s in enumerate(sorted(set(sal))):
            dis, pre = dijkstra(M, indices=s, return_predecessors=True); y = des[np.isfinite(dis[des])]; visto = np.zeros(N, bool)
            while len(y):
                visto[y] = True; p = pre[y]; ok = p >= 0; e = j[np.searchsorted(clave, p[ok].astype(np.int64) * N + y[ok])]; usa[e] = True; y = np.unique(p[ok]); y = y[~visto[y]]
            if n % 20 == 0: print(modo, n, int(np.isfinite(dis[des]).sum()), int(usa.sum()), round(time.time() - t0), 's', flush=True)
    return set(I[usa].tolist())

if __name__ == "__main__":
    r = troncal(sys.argv[1], int(sys.argv[2])); import json; json.dump(sorted(int(x) for x in r), open(sys.argv[3], 'w')); print(len(r))
