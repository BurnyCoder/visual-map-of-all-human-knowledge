"""Exercise the public pack format from a pinned, synthetic two-part fixture."""

import gzip
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from knowledge_atlas.pack import build_release
from knowledge_atlas.pack_geometry import TerritoryMap
from knowledge_atlas.pack_store import normalized_key


def square(key, west):
    ring = [[west, -2], [west + 4, -2], [west + 4, 2], [west, 2], [west, -2]]
    return {"type": "Feature", "properties": {"id": key, "title": key},
            "geometry": {"type": "Polygon", "coordinates": [ring]}}


class PackTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        root = Path(self.scratch.name)
        self.addCleanup(self.scratch.cleanup)
        self.corpus = root / "corpus"
        self.corpus.mkdir()
        self.territories = root / "territories.json"
        self.territories.write_text(json.dumps({"type": "FeatureCollection",
            "features": [square("culture", 10), square("uncertain", 20)]}))
        parts = []
        for index, articles in enumerate(([(2, "Café", "culture"), (4, "𐐀 word", "uncertain")],
                                           [(11, "Weaving", "culture")])):
            name = f"part-{index}.sqlite"
            with closing(sqlite3.connect(self.corpus / name)) as db, db:
                db.executescript("""CREATE TABLE articles(id INTEGER PRIMARY KEY,rev,title,
                  lead,sections,links,topics,domain,why);
                  CREATE TABLE redirects(title TEXT PRIMARY KEY,target TEXT);""")
                db.executemany("INSERT INTO articles VALUES(?,?,?,?,?,?,?,?,?)",
                    [(i, 100 + i, title, "A cited introduction.", '["Examples"]',
                      '["Culture"]', '[]', domain, "Fixture outline.") for i, title, domain in articles])
                if index == 0:
                    db.executemany("INSERT INTO redirects VALUES(?,?)", [
                        ("Chain", "Alias"), ("Alias", "Weaving#Method"), ("Dangling", "Missing"),
                        ("Cycle one", "Cycle two"), ("Cycle two", "Cycle one")])
            digest = hashlib.sha256("".join(f"{i}\n" for i, _, _ in articles).encode()).hexdigest()
            parts.append({"file": name, "articles": len(articles), "source_audit_pass": True,
                          "source_id_sha256": digest, "sql_id_sha256": digest})
        (self.corpus / "corpus-manifest.json").write_text(json.dumps(
            {"complete": False, "snapshot": "2026-11-01", "parts": parts}))
        self.out = root / "release"
        self.work = root / "build"

    def test_range_packs_tiles_and_audit_agree(self):
        manifest = build_release(self.corpus, self.territories, self.out, self.work, max_zoom=5)
        self.assertFalse(manifest["complete"])
        self.assertEqual(manifest["counts"]["articles"], 3)
        self.assertEqual(manifest["counts"]["aliasesResolved"], 2)
        self.assertEqual(manifest["counts"]["aliasesUnresolved"], 3)
        self.assertTrue(manifest["coverage"]["artifactPass"])
        self.assertEqual(manifest["coverage"]["allFourDestinations"], 3)
        self.assertEqual(manifest["counts"]["articles"], manifest["coverage"]["tile"])
        # Recover real card and search records with the same offsets consumed by the browser.
        base = self.out / manifest["dataRoot"]
        def records(kind, key):
            index = json.loads((base / "index" / kind / (key + ".json")).read_bytes())
            result = []
            for _, _, serial, start, length, count in index["pages"]:
                with (base / "packs" / f"{kind}-{serial:04}.bin").open("rb") as f:
                    f.seek(start)
                    page = json.loads(gzip.decompress(f.read(length)))
                    self.assertEqual(count, len(page))
                    result.extend(page)
            return result
        self.assertEqual(records("search", "63")[1], ["chain", "Chain", 11, "Weaving", "culture"])
        card = next(c for c in records("cards", "0") if c["id"] == 2)
        self.assertEqual(card["rev"], 102)
        self.assertTrue(10 < card["lon"] < 14)
        self.assertTrue(-2 < card["lat"] < 2)
        self.assertEqual(records("browse", "culture"), [["Café", 2], ["Weaving", 11]])
        self.assertEqual(build_release(self.corpus, self.territories, self.out, self.work, max_zoom=5), manifest)

    def test_source_mismatch_blocks_complete_flag(self):
        source = self.corpus / "corpus-manifest.json"
        manifest = json.loads(source.read_text())
        manifest["complete"] = True
        manifest["parts"][0]["source_id_sha256"] = "wrong"
        source.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "digest"):
            build_release(self.corpus, self.territories, self.out, self.work, max_zoom=5)
        self.assertFalse((self.out / "manifest.json").exists())

    def test_placement_is_repeatable_and_inside_holes(self):
        mask = square("culture", 10)
        mask["geometry"]["coordinates"].append([[11,-1],[11,1],[13,1],[13,-1],[11,-1]])
        self.territories.write_text(json.dumps({"type": "FeatureCollection",
            "features": [mask, square("uncertain", 20)]}))
        atlas = TerritoryMap(self.territories)
        first = [atlas.locate(i, "culture", "Art") for i in range(150)]
        self.assertEqual(first, [atlas.locate(i, "culture", "Art") for i in range(150)])
        for lon, lat in first:
            self.assertFalse(11 < lon < 13 and -1 < lat < 1)

    def test_normalization(self):
        self.assertEqual(normalized_key("  Crème__BRÛLÉE "), "creme brulee")
        self.assertEqual(normalized_key("𐐀 script"), "𐐨 script")
