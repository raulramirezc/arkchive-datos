#!/usr/bin/env python3
"""Agua y refugios de OpenStreetMap para todo el país.
Uso: osmium tags-filter mexico-latest.osm.pbf nwr/natural=spring,hot_spring … -o f.osm.pbf; python3 osm.py f.osm.pbf agua.tsv.gz refugios.tsv.gz"""
import collections, gzip, sys
import osmium

T = {('natural', 'spring'): 'M', ('natural', 'hot_spring'): 'T', ('amenity', 'drinking_water'): 'B', ('amenity', 'water_point'): 'B', ('man_made', 'water_tap'): 'B', ('man_made', 'water_well'): 'P', ('man_made', 'water_tank'): 'D', ('man_made', 'storage_tank'): 'D', ('man_made', 'reservoir_covered'): 'D', ('man_made', 'water_tower'): 'D', ('man_made', 'water_works'): 'W', ('landuse', 'reservoir'): 'R', ('water', 'reservoir'): 'R', ('waterway', 'dam'): 'R', ('water', 'pond'): 'J', ('water', 'cenote'): 'M', ('natural', 'sinkhole'): '', ('waterway', 'waterfall'): 'C'}
A, S, n = [], [], collections.Counter(); fab = osmium.geom.WKBFactory()


def centro(o):
    if o.is_node(): return o.location.lat, o.location.lon
    L = [(m.lat, m.lon) for m in (o.nodes if o.is_way() else []) if m.location.valid()] if o.is_way() else []
    if o.is_area(): L = [(m.lat, m.lon) for r in o.outer_rings() for m in r if m.location.valid()]
    return (sum(a for a, _ in L) / len(L), sum(b for _, b in L) / len(L)) if L else None


def limpia(s): return ' '.join((s or '').replace('\t', ' ').split())[:60]


for o in osmium.FileProcessor(sys.argv[1]).with_locations().with_areas():
    if o.is_way() and o.is_closed() or o.is_relation(): continue      # el área cerrada llega como «area»
    t = o.tags; k = next((v for (a, b), v in T.items() if t.get(a) == b and v), '')
    if k == 'D' and t.get('content', 'water') not in ('water', 'drinking_water', 'agua'): k = ''
    sh = t.get('amenity') == 'shelter' and t.get('shelter_type') not in ('public_transport', 'picnic_shelter', 'gazebo', 'sun_shelter') or t.get('social_facility') == 'shelter' or t.get('emergency') in ('assembly_point', 'disaster_help_point') or t.get('tourism') in ('alpine_hut', 'wilderness_hut')
    if not k and not sh: continue
    c = centro(o)
    if not c or not (14 < c[0] < 33 and -119 < c[1] < -86): continue
    la, lo = round(c[0] * 1e5), round(c[1] * 1e5); no = limpia(t.get('name'))
    if k and not (k in 'RJ' and not no):
        p = t.get('drinking_water', ''); p = 's' if p == 'yes' or k == 'B' else 'n' if p == 'no' else ''; A.append(f"{k}\t{no}\t{la}\t{lo}\t{p}\t{'i' if t.get('intermittent') == 'yes' or t.get('seasonal', 'no') not in ('no', '') else ''}"); n[k] += 1
    if sh: S.append(f"{'P' if t.get('emergency') else 'M' if t.get('tourism') or t.get('shelter_type') else 'S'}\t{no}\t{la}\t{lo}\t{limpia(t.get('capacity'))}\t{limpia(t.get('phone') or t.get('contact:phone'))}"); n['ref'] += 1
for p, L in ((sys.argv[2], A), (sys.argv[3], S)):
    with gzip.GzipFile(p, 'wb', 9, mtime=0) as f: f.write(('\n'.join(sorted(set(L))) + '\n').encode())
print(dict(n))
