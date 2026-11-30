"""Read the emitted artifacts independently and compare their exact numeric ID sets."""

from __future__ import annotations

import gzip
import hashlib
import mmap
from collections import Counter

from mapbox_vector_tile.Mapbox.vector_tile_pb2 import tile as VectorTile
from pmtiles.reader import all_tiles

from .pack_catalog import is_disambiguation
from .pack_geometry import world_pixel
from .pack_store import read_blocks

FLAGS = {"expected": 1, "card": 2, "search": 4, "browse": 8, "tile": 16}
MASK = (1 << 128) - 1
NAVIGATION = ("","general-reference","outline","landmark")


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
    introductions = dict.fromkeys(("excerpt", "description", "reference"), 0)
    cards_with_sections = section_links = cards_with_topics = related_links = 0
    expected_navigation, card_navigation = Counter(), Counter()
    expected_revs, card_revs, navigation_revs, navigation_card_revs = (hashlib.sha256() for _ in range(4))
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
    source_rows = pages.execute("SELECT id,rev,title,domain,wx,wy,navigation FROM pages ORDER BY id")
    for page_id, rev, title, domain, wx, wy, navigation in source_rows:
        mark("expected", page_id, title, domain)
        pair = f"{page_id}\t{rev}\n".encode("ascii")
        expected_revs.update(pair)
        if navigation:
            # The existing coverage byte has spare high bits. Keep the source ID's navigation
            # type there so card readback checks membership per ID using bounded memory.
            bits[page_id] |= NAVIGATION.index(navigation)<<5
            expected_navigation[navigation] += 1
            navigation_revs.update(pair)
        geometry["expected"] = (geometry["expected"] + coordinate_id(page_id, wx >> shift, wy >> shift)) & MASK
    # Compare source and artifact in numeric page order, including nonconsecutive ID buckets.
    ordered_cards = dict(sorted(buckets["cards"].items(),key=lambda entry:int(entry[0])))
    for _, block in read_blocks(base, "cards", ordered_cards):
        for record in block:
            kind = record["introKind"]
            if kind not in introductions:
                raise ValueError(f"Unknown introduction type on article {record['id']}")
            introductions[kind] += 1
            headings, links = record["sections"], record["links"]
            cards_with_sections += bool(headings)
            section_links += len(headings)
            cards_with_topics += bool(links)
            related_links += len(links)
            if (record["rev"] < 1 or not record["lead"] or not record["why"]
                or record["source"] != f"https://en.wikipedia.org/w/index.php?oldid={record['rev']}"):
                raise ValueError(f"Incomplete revision-cited article card {record['id']}")
            alternate = record["alternateDomains"]
            fields = {item["domain"] for item in alternate}
            if len(fields) != len(alternate) or record["domain"] in fields:
                raise ValueError(f"Duplicate or primary field among alternates for {record['id']}")
            mark("card", record["id"], record["title"], record["domain"])
            pair = f"{record['id']}\t{record['rev']}\n".encode("ascii")
            card_revs.update(pair)
            basis = NAVIGATION[bits[record["id"]]>>5]
            if bool(record.get("disambiguation")) != bool(basis) or record.get("navigationPlacement","") != basis:
                raise ValueError(f"Disambiguation status differs from its source at page {record['id']}")
            if basis:
                if (record["topics"] or any(item["basis"]!="outline" for item in alternate)
                    or not is_disambiguation(record["why"]) or (basis=="general-reference" and record["domain"]!="reference")):
                    raise ValueError(f"Unsupported topic evidence on disambiguation page {record['id']}")
                card_navigation[basis] += 1
                navigation_card_revs.update(pair)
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
    covered = (sum(bits.count(expected_mask | code<<5) for code in range(len(NAVIGATION))) if dense
               else sum((v & expected_mask) == expected_mask for v in bits.values()))
    revision_match = expected_revs.digest()==card_revs.digest()
    navigation_match = expected_navigation==card_navigation and navigation_revs.digest()==navigation_card_revs.digest()
    passed = (covered == count and not errors and all(counts[key] == count for key in FLAGS)
              and navigation_match and revision_match
              and len(set(checksums.values())) == 1 and len(set(geometry.values())) == 1)
    summary = {**counts, "allFourDestinations": covered, "artifactPass": passed,
               "content": {"introductions": introductions, "cardsWithSections": cards_with_sections,
                           "sectionLinks": section_links, "cardsWithRelatedTopics": cards_with_topics,
                           "retainedArticleLinks": related_links},
               "identityFingerprint": {k: f"{v:032x}" for k,v in checksums.items()},
               "coordinateFingerprint": {k: f"{v:032x}" for k,v in geometry.items()},
               "duplicateOrUnexpectedExamples": errors,
               "revisionPairs":{"verified":revision_match,"sourceSha256":expected_revs.hexdigest(),
                   "cardSha256":card_revs.hexdigest(),"navigationSourceSha256":navigation_revs.hexdigest(),
                   "navigationCardSha256":navigation_card_revs.hexdigest()},
               "disambiguation":{"verified":navigation_match,"expected":expected_navigation.total(),
                   "cards":card_navigation.total(),"generalReference":card_navigation["general-reference"],
                   "outline":card_navigation["outline"],"landmark":card_navigation["landmark"]}}
    return summary
