"""Exercise the public pack format from a pinned, synthetic two-part fixture."""

import gzip
import hashlib
import json
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from knowledge_atlas.pack import build_release, source_inventory
from knowledge_atlas.corpus_text import REFERENCE_LEAD
from knowledge_atlas.pack_audit import audit as audit_artifacts
from knowledge_atlas.pack_catalog import readonly
from knowledge_atlas.pack_geometry import TerritoryMap
from knowledge_atlas.pack_evaluate import add_topic_baseline, audit_sample, calculate, evaluate
from knowledge_atlas.pack_reference import parse_entries
from knowledge_atlas.pack_serve import server
from knowledge_atlas.pack_store import normalized_key, read_blocks


def square(key, west):
    ring = [[west, -2], [west + 4, -2], [west + 4, 2], [west, 2], [west, -2]]
    return {"type": "Feature", "properties": {"id": key, "title": key},
            "geometry": {"type": "Polygon", "coordinates": [ring]}}


def certify_navigation(state, pairs=None):
    """An embedded independent-reference receipt; tests require no separately named sidecar."""
    state.update(publisher_navigation_checked=True,navigation_exact_set_verified=True)
    for i,part in enumerate(state["parts"]):
        rows = (pairs or {}).get(i,[])
        digest = hashlib.sha256("".join(f"{pid}\t{rev}\n" for pid,rev in sorted(rows)).encode("ascii")).hexdigest()
        part.update(publisher_navigation_checked=True,navigation_exact_set_verified=True,
                    navigation_expected_count=len(rows),navigation_emitted_count=len(rows),
                    navigation_expected_pairs_sha256=digest,navigation_emitted_pairs_sha256=digest)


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
                          "source_id_sha256": digest, "sql_id_sha256": digest,
                          "revision_matched":1,"rendered_leads":1,"missing_leads":0,"disambiguations":0})
        (self.corpus / "corpus-manifest.json").write_text(json.dumps(
            {"complete": False, "snapshot": "2026-11-01", "parts": parts}))
        self.out = root / "release"
        self.work = root / "build"
        self.catalog = root/"editorial.json"
        textile = ["subjects","culture","Textile arts"]
        science = ["routes","stem","Materials"]
        self.catalog.write_text(json.dumps({
            "subjects":{"culture":{"fields":{"Textile arts":{"Weaving":["Weaving"],"Fiber crafts":["Café"]}}}},
            "routes":{"stem":{"fields":{"Materials":{"Cloth":["Weaving"]}}}},
            "articles":[{"id":2,"rev":102,"title":"Café","paths":[[*textile,"Fiber crafts","culture"]]},
                        {"id":11,"rev":111,"title":"Weaving","paths":[[*textile,"Weaving","culture"],[*science,"Cloth","culture"]]}]}))

    def test_range_packs_tiles_and_audit_agree(self):
        manifest = build_release(self.corpus, self.territories, self.out, self.work, max_zoom=5)
        progress = json.loads((self.work / 'build-progress.json').read_bytes())
        self.assertFalse(progress['sourceComplete'])
        self.assertEqual(progress['version'],manifest['version'])
        self.assertEqual([event['stage'] for event in progress['events']],
                         ['inputs','catalog','indexes','tiles','audit','families','ready'])
        self.assertTrue(all(event['at'] for event in progress['events']))
        self.assertFalse(manifest["complete"])
        self.assertEqual(manifest["counts"]["articles"], 3)
        self.assertEqual(manifest["counts"]["aliasesResolved"], 2)
        self.assertEqual(manifest["counts"]["aliasesUnresolved"], 3)
        self.assertEqual(manifest["counts"]["revisionMatches"],2)
        self.assertEqual(manifest["counts"]["xmlIntroductions"],1)
        self.assertEqual(manifest["counts"]["uncertainPlacements"],1)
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

    def test_count_visible_introductions_and_sections_from_the_packed_cards(self):
        with closing(sqlite3.connect(self.corpus/"part-0.sqlite")) as db, db:
            db.execute("UPDATE articles SET lead=?,sections='[]',links='[]' WHERE id=2",(REFERENCE_LEAD,))
            db.execute("UPDATE articles SET lead='' WHERE id=4")
        manifest = build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        self.assertEqual(manifest["coverage"]["content"], {
            "introductions": {"excerpt":1,"description":1,"reference":1},
            "cardsWithSections":2,"sectionLinks":2,"cardsWithRelatedTopics":2,"retainedArticleLinks":2})

    def test_source_mismatch_blocks_complete_flag(self):
        source = self.corpus / "corpus-manifest.json"
        manifest = json.loads(source.read_text())
        manifest.update(complete=True,expected_parts=2,publisher_navigation_checked=True)
        certify_navigation(manifest)
        (self.corpus/"outline-anchors.json").write_text('{"anchors":{}}')
        manifest["parts"][0]["source_id_sha256"] = "wrong"
        source.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "digest"):
            build_release(self.corpus, self.territories, self.out, self.work, max_zoom=5)
        self.assertFalse((self.out / "manifest.json").exists())

    def test_bulk_alias_title_index_preserves_global_case_sensitive_uniqueness(self):
        part = self.corpus/"part-1.sqlite"
        with closing(sqlite3.connect(part)) as db, db:
            db.execute("INSERT INTO redirects VALUES('alias','Weaving')")
        initial = build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        with closing(readonly(self.work/initial["version"]/"catalog.sqlite")) as db:
            titles = [row[0] for row in db.execute("SELECT title FROM aliases WHERE id=11 ORDER BY title")]
            indexes = [tuple(row) for row in db.execute(
                "SELECT name,origin FROM pragma_index_list('aliases') WHERE [unique]=1")]
        self.assertEqual(titles,["Alias","Chain","alias"])
        self.assertEqual(indexes,[("alias_title","c")])
        with closing(sqlite3.connect(part)) as db, db:
            db.execute("INSERT INTO redirects VALUES('Alias','Weaving')")
        with self.assertRaises(sqlite3.IntegrityError):
            build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        self.assertEqual(json.loads((self.out/"manifest.json").read_bytes())["version"],initial["version"])

    def test_bulk_search_and_tile_streams_use_covering_indexes(self):
        from knowledge_atlas.pack import ALIAS_SEARCH_SQL, CANONICAL_SEARCH_SQL
        from knowledge_atlas.pack_tiles import TILE_INDEX_SQL, TILE_ROWS_SQL
        built = build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        def plan(db, query):
            return [row[-1] for row in db.execute("EXPLAIN QUERY PLAN "+query)]
        with closing(readonly(self.work/built["version"]/"catalog.sqlite")) as db:
            simple = """SELECT a.key,a.title,p.id,p.title,p.domain FROM aliases a
                        JOIN pages p ON p.id=a.id ORDER BY a.key,a.title"""
            self.assertEqual(list(db.execute(ALIAS_SEARCH_SQL)),list(db.execute(simple)))
            self.assertTrue(any("COVERING INDEX canonical_key" in step for step in plan(db,CANONICAL_SEARCH_SQL)))
            aliases = plan(db,ALIAS_SEARCH_SQL)
            self.assertIn("SCAN p",aliases)
            self.assertTrue(any("COVERING INDEX alias_resolved" in step for step in aliases))
            self.assertTrue(any("TEMP B-TREE FOR ORDER BY" in step for step in aliases))
            self.assertFalse(any("SEARCH p " in step for step in aliases))
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE entries(tile INTEGER,id INTEGER,title TEXT,domain TEXT,x INTEGER,y INTEGER)")
            db.execute(TILE_INDEX_SQL)
            self.assertTrue(any("COVERING INDEX tile_order" in step for step in plan(db,TILE_ROWS_SQL)))

    def test_redirect_residuals_resolve_before_one_final_copy_to_the_catalog(self):
        from knowledge_atlas.pack_catalog import resolve_redirect_chains
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("CREATE TABLE aliases(title TEXT NOT NULL,target TEXT,id INTEGER);"
                             "CREATE UNIQUE INDEX alias_title ON aliases(title)")
            db.executemany("INSERT INTO aliases VALUES(?,?,?)",[
                ("A","B",None),("B","C",None),("C","D",None),("D","Landmark",11),
                ("Distant","Missing",None),("Loop A","Loop B",None),("Loop B","Loop A",None)])
            resolve_redirect_chains(db)
            self.assertEqual(dict(db.execute("SELECT title,id FROM aliases")),
                             {"A":11,"B":11,"C":11,"D":11,"Distant":None,"Loop A":None,"Loop B":None})
            self.assertFalse(db.execute("SELECT name FROM sqlite_temp_master WHERE name='residual_aliases'").fetchall())

    def test_navigation_count_must_match_independent_source_receipt(self):
        source = self.corpus/"corpus-manifest.json"
        state = json.loads(source.read_bytes())
        state["parts"][0]["disambiguations"] = 1
        source.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError,"Disambiguation count"):
            build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        self.assertFalse((self.out/"manifest.json").exists())

    def test_full_release_waits_for_published_navigation_check(self):
        source = self.corpus/"corpus-manifest.json"
        state = json.loads(source.read_bytes())
        state.update(complete=True,expected_parts=2)
        source.write_text(json.dumps(state))
        (self.corpus/"outline-anchors.json").write_text('{"anchors":{}}')
        with self.assertRaisesRegex(ValueError,"navigation"):
            build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        state["publisher_navigation_checked"] = True
        source.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError,"navigation"):
            build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        certify_navigation(state)
        source.write_text(json.dumps(state))
        full = build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        self.assertTrue(full["complete"])
        self.assertTrue(full["publisherNavigationChecked"])
        self.assertTrue(full["navigationExactSetVerified"])
        self.assertTrue(all(part["navigationExactSetVerified"] for part in full["parts"]))

    def test_verified_read_cache_preserves_release_identity_and_falls_back_per_source(self):
        from knowledge_atlas.pack_cache import verified_inputs
        source = self.corpus/"corpus-manifest.json"
        state = json.loads(source.read_bytes())
        state.update(complete=True,expected_parts=2)
        certify_navigation(state)
        source.write_text(json.dumps(state))
        (self.corpus/"outline-anchors.json").write_text('{"anchors":{}}')
        first = build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        cache = self.work/"ssd"
        mirrored = build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5,
                                 read_cache=cache,cache_reserve=0)
        self.assertEqual(first,mirrored)
        _,parts = source_inventory(self.corpus)
        receipts = self.work/"input-checksums.json"
        reads, hashes, _ = verified_inputs(parts,receipts,cache,0,log=lambda _:None)
        for (original,_),(copy,_) in zip(parts,reads):
            self.assertTrue(copy.is_relative_to(cache))
            self.assertEqual(copy.name,original.name)
            self.assertEqual(copy.read_bytes(),original.read_bytes())
        # Corrupt an otherwise plausible mirror while the reserve prevents a replacement.
        damaged = reads[0][0]
        payload = damaged.read_bytes()
        damaged.write_bytes(b"!"+payload[1:])
        with patch("knowledge_atlas.pack_cache.shutil.disk_usage",return_value=SimpleNamespace(free=0)):
            selected,_,_ = verified_inputs(parts,receipts,cache,1,expected=hashes,log=lambda _:None)
        self.assertEqual(selected[0][0],parts[0][0])
        self.assertEqual(selected[1][0],reads[1][0])
        restored,_,_ = verified_inputs(parts,receipts,cache,0,expected=hashes,log=lambda _:None)
        self.assertEqual(restored[0][0].read_bytes(),payload)
        reference, crosswalk = self.work/"fixture-reference.gz", self.work/"fixture-crosswalk.json"
        crosswalk.write_text(json.dumps({"lists":{"Fixture":{}}}))
        reference.write_bytes(gzip.compress(json.dumps({
            "crosswalk_sha256":hashlib.sha256(crosswalk.read_bytes()).hexdigest(),"sources":[],"unparsed":[],
            "records":[{"title":"Café","field":"Fixture","section":"Culture","accepted":["culture"],"revision":99}]
        }).encode()))
        with (patch("knowledge_atlas.pack_evaluate.add_topic_baseline",wraps=add_topic_baseline) as baseline,
              patch("knowledge_atlas.pack_evaluate.audit_sample",wraps=audit_sample) as sample):
            result=evaluate(self.corpus,self.out,self.work,reference,self.work/"results",crosswalk,read_cache=cache)
            self.assertEqual(result["n"],1)
            self.assertTrue(all(p.is_relative_to(cache) for p,_ in baseline.call_args.args[1]))
            self.assertTrue(all(p.is_relative_to(cache) for p,_ in sample.call_args.args[0]))
        changed = [(p,{**entry,"navigation_exact_set_verified":False}) for p,entry in parts]
        ignored,_,_ = verified_inputs(changed,receipts,cache,0,log=lambda _:None)
        self.assertEqual([p for p,_ in ignored],[p for p,_ in parts])

    def test_source_cache_preserves_the_reserve_during_a_copy(self):
        from knowledge_atlas.pack_cache import read_original
        self.work.mkdir()
        source=self.work/"original.sqlite"
        source.write_bytes(b"abcdefghijk")
        target=self.work/"ssd"
        target.mkdir()
        room=[SimpleNamespace(free=n) for n in (1000,1000,0)]
        with (patch("knowledge_atlas.pack_cache.CHUNK",4),
              patch("knowledge_atlas.pack_cache.shutil.disk_usage",side_effect=room)):
            digest,read=read_original(source,target,100,None,source.stat().st_size)
        self.assertEqual(read,source)
        self.assertEqual(digest,hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual(list(target.iterdir()),[])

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

    def test_family_postings_retain_only_literal_evidence_and_cross_family_pages(self):
        with closing(sqlite3.connect(self.corpus/"part-0.sqlite")) as db, db:
            db.executemany("UPDATE articles SET links=? WHERE id=?",[
                (json.dumps(["Alias","Weaving"]),2),(json.dumps(["Chain","Alias"]),4)])
        with closing(sqlite3.connect(self.corpus/"part-1.sqlite")) as db, db:
            db.execute("UPDATE articles SET links=? WHERE id=11",(json.dumps(["Alias"]),))
        manifest = build_release(self.corpus,self.territories,self.out,self.work,catalog=self.catalog,max_zoom=5)
        paths = {tuple(item["path"]):item for item in manifest["linkedFamilies"]}
        weaving = paths[("subject","culture","Textile arts","Weaving")]
        self.assertEqual(weaving["count"],2)
        self.assertEqual(paths[("subject","culture","Textile arts","Fiber crafts")]["count"],0)
        self.assertEqual(paths[("route","stem","Materials","Cloth")]["count"],2)
        base = self.out/manifest["dataRoot"]
        records = [row for _,block in read_blocks(base,"families",{weaving["bucket"]:2}) for row in block]
        self.assertEqual(records,[[2,"Café",102,"Alias",11,"Weaving"],[4,"𐐀 word",104,"Chain",11,"Weaving"]])
        self.assertEqual(manifest["coverage"]["familyLinks"],{"verified":True,"postings":4,"families":3})
        with closing(readonly(self.work/manifest["version"]/"family-postings.sqlite")) as stage:
            self.assertEqual(stage.execute("SELECT wr FROM pragma_table_list WHERE name='posts'").fetchone()[0],1)
            long_query="SELECT bucket,key,id,title,rev,matched,member FROM posts ORDER BY bucket,key,title,id"
            self.assertEqual([step[-1] for step in stage.execute("EXPLAIN QUERY PLAN "+long_query)],["SCAN posts"])
        for page_id, title, rev, literal, _, _ in records:
            card = next(r for _, block in read_blocks(base,"cards",manifest["buckets"]["cards"])
                        for r in block if r["id"]==page_id)
            self.assertEqual((card["rev"],card["title"]),(rev,title))
            self.assertIn(literal,card["links"])
        # A broken supplementary pack must repair from the source-derived staging table.
        file = base/"packs"/"families-0000.bin"
        before = file.read_bytes()
        file.write_bytes(before[:5])
        rebuilt = build_release(self.corpus,self.territories,self.out,self.work,catalog=self.catalog,max_zoom=5)
        self.assertEqual(rebuilt["coverage"]["familyLinks"],manifest["coverage"]["familyLinks"])
        self.assertEqual(file.read_bytes(),before)

    def test_normalization(self):
        self.assertEqual(normalized_key("  Crème__BRÛLÉE "), "creme brulee")
        self.assertEqual(normalized_key("𐐀 script"), "𐐨 script")

    def test_disambiguation_preserves_senses_and_excludes_model_at_all_publication_boundaries(self):
        regions = json.loads(self.territories.read_bytes())
        regions["features"].extend([square("reference",-20),square("nature",-10),square("technology",0)])
        self.territories.write_text(json.dumps(regions))
        anchors = {"Café":{"nature":["Outline of physics",221],"culture":["Outline of art",222]},
                   "Weaving":{"nature":["Outline of physics",221]}}
        (self.corpus/"outline-anchors.json").write_text(json.dumps({"anchors":anchors}))
        records = json.loads(self.catalog.read_bytes())
        records["articles"][1].update(domain="culture",lon=12,lat=0.3,why="On the weaving route.")
        self.catalog.write_text(json.dumps(records))
        raw_scores = json.dumps(["STEM.Physics|900","STEM.Engineering|800"])
        manifest = json.loads((self.corpus/"corpus-manifest.json").read_bytes())
        for index, info in enumerate(manifest["parts"]):
            with closing(sqlite3.connect(self.corpus/info["file"])) as db, db:
                db.execute("UPDATE articles SET why='Disambiguation page. Inferred from topics.',topics=?,domain='nature'",
                           (raw_scores,))
                info["disambiguations"] = info["articles"]
                if index==1:
                    db.execute("INSERT INTO articles VALUES(12,112,'Ordinary','Introduction','[]','[]',?,'nature','Fixture')",
                               (raw_scores,))
                    digest = hashlib.sha256(b"11\n12\n").hexdigest()
                    info.update(articles=2,source_id_sha256=digest,sql_id_sha256=digest)
        (self.corpus/"corpus-manifest.json").write_text(json.dumps(manifest))
        release = build_release(self.corpus,self.territories,self.out,self.work,catalog=self.catalog,max_zoom=5)
        base = self.out/release["dataRoot"]
        cards = {r["id"]:r for _,block in read_blocks(base,"cards",release["buckets"]["cards"]) for r in block}
        self.assertEqual(release["counts"]["modelExcludedDisambiguations"],3)
        self.assertEqual(release["counts"]["disambiguationsWithStoredTopics"],3)
        self.assertEqual(release["coverage"]["disambiguation"],{"verified":True,"expected":3,"cards":3,
                                                                "generalReference":1,"outline":1,"landmark":1})
        self.assertEqual((cards[4]["domain"],cards[4]["navigationPlacement"]),("reference","general-reference"))
        self.assertEqual((cards[2]["domain"],cards[2]["navigationPlacement"]),("culture","outline"))
        self.assertEqual((cards[11]["domain"],cards[11]["navigationPlacement"]),("culture","landmark"))
        self.assertEqual((cards[11]["lon"],cards[11]["lat"]),(12,0.3))
        atlas = TerritoryMap(self.territories)
        self.assertEqual((cards[2]["lon"],cards[2]["lat"]),atlas.locate(2,"culture"))
        self.assertEqual((cards[4]["lon"],cards[4]["lat"]),atlas.locate(4,"reference"))
        for page_id in (2,4,11):
            card = cards[page_id]
            self.assertIs(card["disambiguation"],True)
            self.assertEqual((card["topics"],card["links"],card["sections"]),([],["Culture"],["Examples"]))
            self.assertTrue(all(item["basis"]=="outline" for item in card["alternateDomains"]))
        self.assertEqual([v["domain"] for v in cards[2]["alternateDomains"]],["nature"])
        self.assertEqual(cards[12]["topics"],json.loads(raw_scores))
        _,parts = source_inventory(self.corpus)
        cases = {page_id:{} for page_id in cards}
        add_topic_baseline(cases,parts)
        self.assertEqual([cases[i]["topicOnly"] for i in (2,4,11,12)],["uncertain"]*3+["nature"])
        with closing(readonly(self.work/release["version"]/"catalog.sqlite")) as db:
            audit = audit_sample(parts,db,anchors)
        self.assertEqual([row["id"] for row in audit["multiDomain"]["cases"]],[12])
        self.assertEqual(audit["lowLink"]["eligible"],4)
        self.assertTrue(all(not row["evidenceDomains"] for row in audit["lowLink"]["cases"] if row["id"]!=12))
        # The altered public card is internally self-consistent but cites the wrong
        # source revision for the correct ID. Preserve valid gzip and directory lengths.
        index_path = base/"index"/"cards"/"0.json"
        directory = json.loads(index_path.read_bytes())
        block_path = base/"packs"/"cards-0000.bin"
        published = json.loads(gzip.decompress(block_path.read_bytes()))
        published[0].update(rev=1002,source="https://en.wikipedia.org/w/index.php?oldid=1002")
        altered = gzip.compress(json.dumps(published).encode(),mtime=0)
        block_path.write_bytes(altered)
        directory["pages"][0][4] = len(altered)
        index_path.write_text(json.dumps(directory))
        with closing(readonly(self.work/release["version"]/"catalog.sqlite")) as db:
            corrupted = audit_artifacts(db,base,release["buckets"],5,lambda _:None)
        self.assertFalse(corrupted["revisionPairs"]["verified"])
        self.assertFalse(corrupted["disambiguation"]["verified"])
        self.assertFalse(corrupted["artifactPass"])
        # Counts and expected/emitted digests agree, but one recorded revision is wrong.
        # The independent pack readback must detect this without relying on either summary flag.
        certify_navigation(manifest,{0:[(2,1002),(4,104)],1:[(11,111)]})
        (self.corpus/"corpus-manifest.json").write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError,"navigation.*digest"):
            build_release(self.corpus,self.territories,self.out,self.work,catalog=self.catalog,max_zoom=5)

    def test_alternate_domains_preserve_evidence_and_change_release_identity(self):
        with closing(sqlite3.connect(self.corpus/"part-1.sqlite")) as db, db:
            topics = ["Culture.Visual arts|1000", "STEM.Physics|800",
                      "STEM.Chemistry|900", "STEM.Engineering|799", "STEM.Mathematics|400"]
            db.execute("UPDATE articles SET topics=? WHERE id=11", (json.dumps(topics),))
        anchors = self.corpus/"outline-anchors.json"
        anchors.write_text(json.dumps({"anchors":{"Weaving":{"culture":["Outline of art",214],
                                   "nature":["Outline of physics",333]}}}))
        first = build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        base = self.out/first["dataRoot"]
        card = next(row for _, page in read_blocks(base,"cards",first["buckets"]["cards"])
                    for row in page if row["id"]==11)
        self.assertEqual([item["domain"] for item in card["alternateDomains"]],["nature","technology"])
        self.assertEqual(card["alternateDomains"][0],{"domain":"nature","basis":"outline",
            "label":"Outline of physics","source":"https://en.wikipedia.org/w/index.php?oldid=333"})
        model = card["alternateDomains"][1]
        self.assertEqual((model["basis"],model["label"],model["score"]),("topic","STEM.Engineering",0.799))
        self.assertEqual(model["source"],"https://meta.wikimedia.org/w/index.php?oldid=30923401")
        anchors.write_text(json.dumps({"anchors":{}}))
        second = build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        self.assertNotEqual(first["version"],second["version"])
        repaired = next(row for _, page in read_blocks(self.out/second["dataRoot"],"cards",second["buckets"]["cards"])
                        for row in page if row["id"]==11)
        self.assertEqual(repaired["alternateDomains"][0]["label"],"STEM.Chemistry")

    def test_browser_lookup_ranges_and_interruption(self):
        # A second canonical spelling gets identical normalized search bytes.
        # Each exact spelling must still be retrievable with only one result requested.
        with closing(sqlite3.connect(self.corpus/"part-0.sqlite")) as db, db:
            db.execute("INSERT INTO articles VALUES(3,103,'Cafe','Introduction','[]','[]','[]','culture','Fixture')")
            db.execute("INSERT INTO articles VALUES(7,107,'CAFE','Introduction','[]','[]','[]','culture','Fixture')")
            db.execute("UPDATE articles SET links=? WHERE id=7",(json.dumps(["Alias"]),))
        source = self.corpus/"corpus-manifest.json"
        input_manifest = json.loads(source.read_bytes())
        digest=hashlib.sha256(b"2\n3\n4\n7\n").hexdigest()
        input_manifest["parts"][0].update(articles=4,sql_id_sha256=digest,source_id_sha256=digest)
        source.write_text(json.dumps(input_manifest))
        build_release(self.corpus, self.territories, self.out, self.work, max_zoom=5,catalog=self.catalog)
        client = (Path(__file__).resolve().parents[1]/"public"/"atlas-data.js").as_uri()
        script = """
            import assert from 'node:assert/strict';
            const {openAtlas} = await import(process.argv[2]);
            const real = globalThis.fetch;
            let rejectRange = true, ranged = 0;
            globalThis.fetch = async (url, opts={}) => {
              if (opts.headers?.Range && rejectRange) {
                rejectRange = false;
                throw Error('simulated interruption');
              }
              const response = await real(url,opts);
              if (opts.headers?.Range) { assert.equal(response.status,206); ranged++; }
              return response;
            };
            const atlas = await openAtlas(process.argv[1]);
            await assert.rejects(atlas.search('cha'),/interruption/);
            assert.deepEqual(await atlas.search('cha'),[{id:11,title:'Weaving',matched:'Chain',domain:'culture'}]);
            assert.equal((await atlas.search('cafe',{limit:1}))[0].id,3);
            assert.equal((await atlas.search('Cafe',{limit:1}))[0].id,3);
            assert.equal((await atlas.search('CAFE',{limit:1}))[0].id,7);
            assert.equal((await atlas.search('café',{limit:1}))[0].id,2);
            assert.equal((await atlas.search('𐐨'))[0].id,4);
            assert.equal((await atlas.article(11)).rev,111);
            assert.equal(await atlas.article(7000),null);
            assert.equal((await atlas.browse('culture')).total,4);
            assert.equal((await atlas.browse('culture',{page:999})).items.length,0);
            const entry=atlas.manifest.linkedFamilies.find(f=>f.path[3]==='Weaving');
            assert.equal((await atlas.family(entry.bucket)).total,1);
            assert.deepEqual((await atlas.family(entry.bucket)).items[0],{
              id:7,title:'CAFE',rev:107,matched:'Alias',memberId:11,member:'Weaving'});
            assert.equal((await atlas.family('unknown')).items.length,0);
            assert.ok(ranged>=4);
        """
        with server(self.out,0) as httpd:
            worker=threading.Thread(target=httpd.serve_forever,daemon=True)
            worker.start()
            try:
                subprocess.run(["node","--input-type=module","--eval",script,
                                f"http://127.0.0.1:{httpd.server_port}/",client],
                               check=True, capture_output=True, timeout=15)
            finally:
                httpd.shutdown()
                worker.join()

    def test_restart_repairs_incomplete_range_pack(self):
        built=build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        stored=self.out/built["dataRoot"]/"packs"/"cards-0000.bin"
        original=stored.read_bytes()
        stored.write_bytes(original[:10])
        repaired=build_release(self.corpus,self.territories,self.out,self.work,max_zoom=5)
        self.assertTrue(repaired["coverage"]["artifactPass"])
        self.assertEqual(stored.read_bytes(),original)

    def test_reference_and_paired_scoring(self):
        rule = {"default":["philosophy","religion"],"sections":{"Religion":["religion"]},"revision":1}
        rows, skipped = parse_entries("==Religion==\n# {{Icon|B}} [[Faith]]\n# bare name",
                                      "Philosophy and religion", rule)
        self.assertEqual(rows[0]["accepted"],["religion"])
        self.assertEqual(len(skipped),1)
        cases=[{"id":i,"field":"F","accepted":["nature"],"combined":"nature","topicOnly":"uncertain"}
               for i in range(1,5)]
        scored=calculate(cases,["F","Empty"])
        self.assertEqual(scored["pairedDifference95"],[1.0,1.0])
        self.assertEqual(scored["macro95"]["combined"],[1.0,1.0])
        self.assertEqual(scored["perField"]["F"]["agreement95"]["topicOnly"],[0.0,0.0])
        self.assertEqual(scored["perField"]["Empty"]["n"],0)

    def test_disagreement_examples_keep_the_lowest_id_in_each_direction_and_field(self):
        from knowledge_atlas.pack_evaluate import disagreement_examples
        rows=[]
        for page_id,field,combined,topic in [(9,'A',True,False),(5,'A',False,True),(3,'A',True,False),(1,'B',True,True),(7,'B',False,True)]:
            rows.append(dict(id=page_id,title=f'Example {page_id}',rev=page_id+50,field=field,
                             accepted=['nature'],combined='nature' if combined else 'history',
                             topicOnly='nature' if topic else 'history',references=[[20,'Heading']],
                             correct={'combined':combined,'topicOnly':topic}))
        selected=disagreement_examples(rows)
        self.assertEqual(selected['overall']['combined']['count'],2)
        self.assertEqual(selected['overall']['combined']['article']['id'],3)
        self.assertEqual(selected['overall']['topicOnly']['article']['id'],5)
        self.assertEqual(selected['perField']['B']['topicOnly']['article']['references'],[[20,'Heading']])
        self.assertNotIn('combined',selected['perField']['B'])

    def test_qualitative_review_requires_all_sampled_memberships(self):
        from knowledge_atlas.pack_review import compile_review
        page = {"id":42,"title":"Synthetic member","revision":92,"domain":"culture",
                "source":"https://en.wikipedia.org/w/index.php?oldid=92","placementSources":[]}
        sample = {field:{"eligible":3,"cases":[page]} for field in ("lowLink","multiDomain")}
        first = {"id":42,"stratum":"lowLink","judgment":"plausible","alternateHome":"history",
                 "evidence":"Fixture verifies schema only.","unsupportedRelation":None,"missingSource":False}
        authored = {"version":"v","sampleSHA256":"digest","reviewer":"Fixture",
                    "checkedAt":"2026-11-30T12:00:00+00:00","cases":[first]}
        with self.assertRaisesRegex(ValueError,"sample"):
            compile_review(sample,authored,"v","digest")
        authored["cases"].append({**first,"stratum":"multiDomain","judgment":"supported","alternateHome":None})
        complete = compile_review(sample,authored,"v","digest")
        self.assertEqual(complete["strata"]["lowLink"]["judgments"]["plausible"],1)
        self.assertEqual(complete["strata"]["multiDomain"]["judgments"]["supported"],1)
        self.assertEqual(complete["cases"][0]["source"],page["source"])
