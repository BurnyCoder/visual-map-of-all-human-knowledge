"""Construct shoreline bands and relief marks in map coordinates for legible landmarks.

This layer is illustrative cartography. Its contours carry no quantitative field
measurement. Input source outlines and scientific quantities are cited separately.
"""
import json
import math
from pathlib import Path

import contourpy
import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'public/data'


def plane(lon, lat):
    return [600+4*lon,330-4*math.degrees(math.asinh(math.tan(math.radians(lat))))]


def path(coords, closed=False):
    points=list(coords)
    if len(points)<2: return ''
    return 'M'+'L'.join(f'{x:.1f},{y:.1f}' for x,y in points)+('Z' if closed else '')


def lines(geom):
    if geom.is_empty: return ''
    if geom.geom_type in ('LineString','LinearRing'): return path(geom.coords)
    if hasattr(geom,'geoms'): return ''.join(lines(g) for g in geom.geoms)
    return ''


def main():
    features=json.loads((DATA/'land.json').read_text())['features']
    polygons=[Polygon([plane(*xy) for xy in f['geometry']['coordinates'][0]]) for f in features]
    land=unary_union(polygons)
    xs=np.arange(0,1210,4.)
    ys=np.arange(0,680,4.)
    x,y=np.meshgrid(xs,ys)
    # Superimposed ridges give neighboring contour lines a consistent direction.
    z=(.65*np.sin(x/69+y/42)+.43*np.cos((x-y)/34+.9*np.sin(y/40))
       +.28*np.sin(x/22+y/30)+.12*np.sin(y/13+x/14)+.055*np.sin(x/7-y/9))
    contours=contourpy.contour_generator(x=xs,y=ys,z=z)
    relief=[]
    for level in np.arange(-1.8,1.81,.13):
        paths=[lines(LineString(p).intersection(land)) for p in contours.lines(level) if len(p)>1]
        relief.append(''.join(paths))
    coasts=[lines(land.buffer(w,quad_segs=3).simplify(.7).boundary) for w in (3,7,13,21)]
    (DATA/'relief.json').write_text(json.dumps({'contours':relief,'coasts':coasts},separators=(',',':')),encoding='utf-8')


if __name__=='__main__': main()
