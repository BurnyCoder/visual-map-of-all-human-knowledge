"""Read the emitted artifacts independently and compare their exact numeric ID sets."""

from __future__ import annotations

import gzip
import hashlib
import mmap
from collections import Counter

from mapbox_vector_tile.Mapbox.vector_tile_pb2 import tile as VectorTile
from pmtiles.reader import all_tiles

from .pack_geometry import world_pixel
from .pack_store import read_blocks

FLAGS = {"expected": 1, "card": 2, "search": 4, "browse": 8, "tile": 16}
MASK = (1 << 128) - 1


def identity(page_id, title, domain):
    """A secondary order-independent checksum checks that each exact ID carries its own title and domain."""
    raw = f"{page_id}\0{domain}\0{title}".encode("utf-8")
    return int.from_bytes(hashlib.blake2b(raw, digest_size=16).digest(), "big")


def coordinate_id(page_id, x, y):
    return int.from_bytes(hashlib.blake2b(f"{page_id}:{x}:{y}".encode(), digest_size=16).digest(), "big")


def audit(pages, base, buckets, maximum, log):
    count, largest = pages.execute("SELECT COUNT(*),MAX(id) FROM pages").fetchone()
    # English Wikipedia's page IDs fit comfortably in a byte per possible ID on the build host.
    # Very sparse input IDs use a dictionary, preventing giant allocations for tiny fixtures.
    dense = largest <= max(1 << 20, 24*count) and largest < (512 << 20)
    bits = bytearray(largest+1) if dense else {}
    counts, checksums, geometry = Counter(), Counter(), Counter()
    errors = []

    def mark(kind, page_id, title, domain):
        flag = FLAGS[kind]
        if not isinstance(page_id, int) or not 0 < page_id <= largest:
            raise ValueError(f"Invalid {kind} page ID {page_id}")
        old = bits[page_id] if dense else bits.get(page_id, 0)
        if old & flag or (kind != "expected" and not old & FLAGS["expected"]):
            if len(errors) < 20:
                errors.append({"kind": kind, "id": page_id, "previous": old})
        bits[page_id] = old | flag
        counts[kind] += 1
        checksums[kind] = (checksums[kind] + identity(page_id, title, domain)) & MASK

    shift = 31-maximum-12
    for page_id, title, domain, wx, wy in pages.execute("SELECT id,title,domain,wx,wy FROM pages"):
        mark("expected", page_id, title, domain)
        geometry["expected"] = (geometry["expected"] + coordinate_id(page_id, wx >> shift, wy >> shift)) & MASK
    for _, block in read_blocks(base, "cards", buckets["cards"]):
        for record in block:
            if (record["rev"] < 1 or not record["lead"] or not record["why"]
                or record["source"] != f"https://en.wikipedia.org/w/index.php?oldid={record['rev']}"):
                raise ValueError(f"Incomplete revision-cited article card {record['id']}")
            alternate = record["alternateDomains"]
            fields = {item["domain"] for item in alternate}
            if len(fields) != len(alternate) or record["domain"] in fields:
                raise ValueError(f"Duplicate or primary field among alternates for {record['id']}")
            mark("card", record["id"], record["title"], record["domain"])
            wx, wy = world_pixel(record["lon"], record["lat"])
            geometry["card"] = (geometry["card"] + coordinate_id(record["id"], wx >> shift, wy >> shift)) & MASK
    for _, block in read_blocks(base, "search", buckets["search"]):
        for _, matched, page_id, canonical, domain in block:
            if canonical is None:
                mark("search", page_id, matched, domain)
    for domain, block in read_blocks(base, "browse", buckets["browse"]):
        for title, page_id in block:
            mark("browse", page_id, title, domain)
    log("Reading maximum-zoom archive features and comparing stored locations")
    with (base / "articles.pmtiles").open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for (zoom, tx, ty), compressed in all_tiles(lambda pos, length: data[pos:pos+length]):
            if zoom != maximum:
                continue
            layers = VectorTile.FromString(gzip.decompress(compressed)).layers
            if len(layers) != 1 or layers[0].name != "articles":
                raise ValueError("Missing PMTiles article layer")
            layer = layers[0]
            for feature in layer.features:
                if feature.type != 1 or len(feature.geometry) != 3 or feature.geometry[0] != 9:
                    raise ValueError(f"Invalid tile point for {feature.id}")
                properties = {layer.keys[k]: layer.values[v] for k,v in zip(feature.tags[::2], feature.tags[1::2])}
                if feature.id != properties["id"].uint_value:
                    raise ValueError(f"Map feature ID differs from its selection ID for {feature.id}")
                mark("tile", feature.id, properties["title"].string_value, properties["domain"].string_value)
                x = tx*4096 + (feature.geometry[1]>>1)
                y = ty*4096 + (feature.geometry[2]>>1)
                geometry["tile"] = (geometry["tile"] + coordinate_id(feature.id,x,y)) & MASK
    expected_mask = sum(FLAGS.values())
    covered = bits.count(expected_mask) if dense else sum(v == expected_mask for v in bits.values())
    passed = (covered == count and not errors and all(counts[key] == count for key in FLAGS)
              and len(set(checksums.values())) == 1 and len(set(geometry.values())) == 1)
    summary = {**counts, "allFourDestinations": covered, "artifactPass": passed,
               "identityFingerprint": {k: f"{v:032x}" for k,v in checksums.items()},
               "coordinateFingerprint": {k: f"{v:032x}" for k,v in geometry.items()},
               "duplicateOrUnexpectedExamples": errors}
    return summary
