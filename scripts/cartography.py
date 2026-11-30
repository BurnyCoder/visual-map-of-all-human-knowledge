"""Produce the reproducible fictional geography used by both the map and the tile packer.

Layout coordinates are editorial. The canvas is linear in Web Mercator so polygon
geometry and point placement agree at every zoom. Area has no quantitative meaning.
https://maplibre.org/maplibre-gl-js/docs/API/classes/MercatorCoordinate/
"""
import hashlib
import json
import math
from pathlib import Path

from shapely import MultiPoint, Polygon, voronoi_polygons
from shapely.geometry import mapping
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public" / "data"
TERRITORIES = {
    "reference": ("General reference", "Reference", 883, 568, "#c4bb9b", "#625a3d"),
    "culture": ("Culture and the arts", "Arts & Culture", 271, 365, "#e0a181", "#844329"),
    "geography": ("Geography and places", "Geography", 563, 86, "#acd0b2", "#346650"),
    "health": ("Health and fitness", "Health", 751, 357, "#a4cbbf", "#31695f"),
    "history": ("History and events", "History", 222, 165, "#eac78c", "#815a24"),
    "human-activities": ("Human activities", "Human Activities", 519, 552, "#cdb48c", "#70542f"),
    "mathematics": ("Mathematics and logic", "Mathematics", 765, 169, "#b2b4dc", "#515784"),
    "nature": ("Natural and physical sciences", "Natural Sciences", 942, 334, "#9abea1", "#345d41"),
    "people": ("People and self", "People", 135, 297, "#edb7a3", "#884d40"),
    "philosophy": ("Philosophy and thinking", "Philosophy", 487, 345, "#cbb1d2", "#73507b"),
    "religion": ("Religion and belief systems", "Religion", 234, 541, "#d8b6ba", "#814c56"),
    "society": ("Society and social sciences", "Society", 413, 188, "#dfbba3", "#7c5541"),
    "technology": ("Technology and applied sciences", "Technology", 984, 183, "#9ebdce", "#3b6279"),
    "uncertain": ("Uncertain placement", "Unplaced", 1080, 516, "#c9c7b8", "#676959"),
}

# Cartographic control points describe coastlines, not real-world land.
LANDS = [
    (["history","people","society","culture","philosophy"], [(62,212),(93,162),(148,155),(166,113),(239,108),(263,81),(307,108),(331,131),(381,100),(435,102),(471,139),(516,153),(509,192),(563,218),(545,246),(575,272),(561,314),(591,340),(551,366),(550,402),(500,426),(465,455),(411,421),(379,435),(354,403),(310,452),(277,430),(250,463),(199,431),(176,381),(141,359),(93,354),(97,324),(53,303),(74,273),(45,247)]),
    (["mathematics","technology","nature","health"], [(662,133),(692,113),(746,117),(782,87),(824,119),(859,106),(903,129),(935,103),(988,101),(1003,78),(1031,100),(1049,134),(1106,148),(1095,183),(1140,203),(1112,235),(1132,261),(1098,290),(1115,315),(1071,340),(1058,389),(1011,397),(981,442),(942,418),(910,450),(877,423),(848,439),(813,399),(792,422),(754,405),(724,426),(700,388),(666,375),(652,338),(622,321),(637,289),(613,257),(655,223),(638,186)]),
    (["geography"], [(480,75),(513,64),(530,41),(568,50),(595,36),(625,57),(661,62),(643,88),(619,96),(621,116),(578,120),(552,136),(528,113),(495,117),(500,93)]),
    (["religion"], [(137,531),(158,508),(187,504),(213,483),(244,492),(262,480),(282,503),(315,506),(324,531),(303,549),(315,567),(282,581),(251,580),(219,605),(192,584),(164,584),(168,559)]),
    (["human-activities"], [(390,545),(421,519),(454,518),(467,491),(507,500),(547,478),(574,503),(600,498),(610,523),(647,539),(628,564),(651,581),(612,594),(587,623),(557,609),(521,622),(509,604),(462,618),(440,590),(405,581)]),
    (["reference"], [(785,569),(800,541),(836,538),(860,511),(883,519),(915,505),(939,532),(975,538),(965,564),(983,586),(946,599),(922,628),(888,608),(854,618),(837,598),(802,598)]),
    (["uncertain"], [(1055,515),(1067,499),(1085,502),(1098,495),(1114,515),(1104,538),(1083,542),(1062,532)]),
]


def project(x, y):
    """Place the illustrated plane inside a single Web Mercator world."""
    longitude = (x - 600) * 0.25
    latitude = math.degrees(math.atan(math.sinh(math.radians((330 - y) * 0.25))))
    return [round(longitude, 6), round(latitude, 6)]


def coast(points, seed):
    """Subdivide segments with stable perpendicular variation to give the coastline detail."""
    for level in range(3):
        refined = []
        for i, a in enumerate(points):
            b = points[(i + 1) % len(points)]
            noise = int.from_bytes(hashlib.blake2s(f"{seed}.{level}.{i}".encode()).digest()[:4]) / 2**32 - 0.5
            dx, dy = b[0] - a[0], b[1] - a[1]
            refined.extend([a, ((a[0]+b[0])/2 - dy*noise*0.52, (a[1]+b[1])/2 + dx*noise*0.52)])
        points = refined
    return Polygon(points).buffer(0)


def warp(x, y):
    """Continuous distortion shared by adjacent boundaries keeps territories watertight."""
    return (x + 3.8*math.sin(y/17+x/33) + 2.1*math.sin(y/8), y + 3.3*math.sin(x/19-y/28))


def coords(shape):
    line = list(shape.exterior.coords)
    return [project(*warp(x, y)) for x, y in line]


def build():
    features, land = [], []
    for i, (keys, points) in enumerate(LANDS):
        shape = coast(points, i)
        cells = list(voronoi_polygons(MultiPoint([TERRITORIES[k][2:4] for k in keys]), extend_to=shape.envelope, ordered=True).geoms) if len(keys)>1 else [shape]
        for key, cell in zip(keys,cells):
            region = cell.intersection(shape).segmentize(5)
            name, short, x, y, color, ink = TERRITORIES[key]
            properties = dict(id=key,title=name,label=short,center=project(*warp(x,y)),color=color,ink=ink)
            polygon = orient(Polygon(coords(region)), sign=1)
            features.append(dict(type="Feature",id=len(features)+1,properties=properties,geometry=mapping(polygon)))
        land.append(dict(type="Feature",properties={},geometry=mapping(orient(Polygon(coords(shape.segmentize(5))),sign=1))))
    OUT.mkdir(parents=True,exist_ok=True)
    for name, items in (("territories",features),("land",land)):
        (OUT/f"{name}.json").write_text(json.dumps(dict(type="FeatureCollection",features=items),separators=(",",":")),encoding="utf-8")


if __name__ == "__main__":
    build()
