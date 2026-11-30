"""Place articles inside the atlas's published territory polygons, reproducibly."""

from __future__ import annotations

import bisect
import hashlib
import json
import math
import random
from functools import lru_cache
from itertools import accumulate

import shapely
from shapely.geometry import shape
from shapely.ops import triangulate

WORLD = 1 << 31
LIMIT_LAT = math.degrees(math.atan(math.sinh(math.pi)))


def world_pixel(lon, lat):
    """Project longitude/latitude to fixed-point Web Mercator, increasing southward.

    Equations: https://wiki.openstreetmap.org/wiki/Slippy_map_tilenames#Derivation_of_tile_names
    """
    latitude = math.radians(max(-LIMIT_LAT, min(LIMIT_LAT, lat)))
    x = (lon + 180) / 360
    y = (1 - math.asinh(math.tan(latitude)) / math.pi) / 2
    return max(0, min(WORLD-1, int(x*WORLD))), max(0, min(WORLD-1, int(y*WORLD)))


def earliest_zoom(page_id, maximum, minimum):
    """A deterministic quarter sample per coarser level keeps label density bounded."""
    raw = hashlib.blake2b(str(page_id).encode(), digest_size=8, person=b"atlas-zoom").digest()
    leading = 64 - int.from_bytes(raw, "big").bit_length()
    return max(minimum, maximum - leading // 2)


class Territory:
    """Use area-weighted triangles to sample even thin or concave regions with holes."""

    def __init__(self, geometry):
        self.geometry = shape(geometry)
        if self.geometry.is_empty or not self.geometry.is_valid:
            raise ValueError("An atlas territory is empty or invalid")
        # Shapely documents constrained triangles at https://shapely.readthedocs.io/en/stable/reference/shapely.constrained_delaunay_triangles.html .
        if hasattr(shapely, "constrained_delaunay_triangles"):
            triangles = list(shapely.constrained_delaunay_triangles(self.geometry).geoms)
        else:
            triangles = [tile for tile in triangulate(self.geometry) if self.geometry.covers(tile)]
        good = [t for t in triangles if t.area > 0]
        if not good:
            raise ValueError("Cannot sample territory with zero triangle area")
        self.triangles = [list(t.exterior.coords)[:3] for t in good]
        self.weights = list(accumulate(t.area for t in good))

    def sample(self, randomizer):
        index = bisect.bisect_left(self.weights, randomizer.random() * self.weights[-1])
        a, b, c = self.triangles[index]
        u, v = randomizer.random(), randomizer.random()
        if u + v > 1:
            u, v = 1-u, 1-v
        return (a[0]+u*(b[0]-a[0])+v*(c[0]-a[0]), a[1]+u*(b[1]-a[1])+v*(c[1]-a[1]))


class TerritoryMap:
    """Keep the field assignment recognisable; a topic gives a weak neighbourhood preference."""

    def __init__(self, pathname):
        features = json.loads(pathname.read_bytes())["features"]
        self.regions = {f["properties"]["id"]: Territory(f["geometry"]) for f in features}
        if "uncertain" not in self.regions:
            raise ValueError("The territory layout needs a selectable uncertain region")

    @lru_cache(maxsize=4096)
    def family_anchor(self, domain, family):
        return self.regions[domain].sample(random.Random(f"atlas-family/1/{domain}/{family}"))

    def locate(self, page_id, domain, family=""):
        region = self.regions[domain]
        randomizer = random.Random(page_id)
        position = region.sample(randomizer)
        if family:
            anchor = self.family_anchor(domain, family)
            samples = (position, region.sample(randomizer), region.sample(randomizer))
            position = min(samples, key=lambda p: (p[0]-anchor[0])**2 + (p[1]-anchor[1])**2)
        return position
