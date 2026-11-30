"""Offline regression cases for corpus identity, source extraction and placement."""

import bz2
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from knowledge_atlas import corpus, corpus_classify as classify, corpus_text as content, corpus_navigation as navigation
from knowledge_atlas.corpus_navigation_observation import measure
from knowledge_atlas.corpus_local_stage import stage_verified
from knowledge_atlas.corpus_census import census, measure_database


class CorpusTests(unittest.TestCase):
    def test_census_replays_xml_ids_redirects_and_partition_bounds(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "stage/xml").mkdir(parents=True)
            (root / "derived/corpus").mkdir(parents=True)
            inputs = []
            for low, high, ids in [(2, 9, [2, 7]), (11, 20, [11])]:
                name = f"enwiki-2026-11-01-p{low}p{high}.xml.bz2"
                inputs.append(dict(kind="xml", file=name, sha256="a" * 64, publisher_sha256="a" * 64, url="https://example.invalid/" + name))
                database = root / "stage/xml" / corpus.part_name(low)
                with closing(sqlite3.connect(database)) as db:
                    db.execute("CREATE TABLE source(id INTEGER PRIMARY KEY)")
                    db.execute("CREATE TABLE redirects(title TEXT PRIMARY KEY)")
                    db.executemany("INSERT INTO source VALUES (?)", ((i,) for i in ids))
                    db.execute("INSERT INTO redirects VALUES ('Alias')")
                    db.commit()
                stamp = dict(input=name, articles=len(ids), redirects=1, namespace_zero=len(ids) + 1, future_revisions=0, source_id_sha256=corpus.id_digest(ids))
                database.with_suffix(".json").write_text(json.dumps(stamp))
            (root / "derived/corpus/source-manifest.json").write_text(json.dumps(dict(inputs=inputs, snapshot="2026-11-01", cutoff_utc=corpus.CUTOFF, xml_manifest="https://example.invalid/SHA256SUMS")))
            receipt = census(root)
            self.assertEqual((receipt["canonical_ids"], receipt["redirects"], receipt["namespace_zero"]), (3, 2, 5))
            self.assertEqual(receipt["parts"][0]["observed_canonical_range_inclusive"], [2, 7])
            (root / "stage/census" / database.with_suffix(".json").name).unlink()
            with patch("knowledge_atlas.corpus_census.measure_database", wraps=measure_database) as measured:
                self.assertEqual(census(root)["canonical_ids"], 3)
                self.assertEqual([call.args[0] for call in measured.call_args_list], [database])
            stamp["source_id_sha256"] = "0" * 64
            database.with_suffix(".json").write_text(json.dumps(stamp))
            with self.assertRaisesRegex(ValueError, "identity differs"):
                census(root)

    def test_census_reads_the_committed_wal_view(self):
        with tempfile.TemporaryDirectory() as scratch:
            database = Path(scratch) / "source.sqlite"
            with closing(sqlite3.connect(database)) as writer:
                writer.execute("PRAGMA journal_mode=WAL")
                writer.execute("CREATE TABLE source(id INTEGER PRIMARY KEY)")
                writer.execute("CREATE TABLE redirects(title TEXT PRIMARY KEY)")
                writer.execute("INSERT INTO source VALUES (9)")
                writer.commit()
                result = measure_database(database)
            self.assertEqual(result["io_mode"], "sqlite_backup_ram")
            self.assertEqual(result["staged_sql_id_sha256"], hashlib.sha256(b"9\n").hexdigest())

    @unittest.skipUnless(os.name == "nt", "The live edition uses Windows' no-overwrite directory rename")
    def test_local_stage_adopts_complete_output_once_and_preserves_existing_owner(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "stage/cirrus").mkdir(parents=True)
            (root / "stage/navigation").mkdir()
            (root / "raw/cirrus").mkdir(parents=True)
            name = "enwiki_content-20261101-00000.json.bz2"
            raw = root / "raw/cirrus" / name
            row = dict(namespace=0, page_type="primary", page_id=7, version=23, category=[navigation.TAG])
            raw.write_bytes(bz2.compress(("{}\n" + json.dumps(row) + "\n").encode()))
            checksum = hashlib.sha256(raw.read_bytes()).hexdigest()
            raw.with_suffix(".bz2.sha256.json").write_text(json.dumps({"sha256": checksum}))
            files = [dict(kind="xml", name="enwiki-2026-11-01-p2p15.xml.bz2"), dict(kind="cirrus", name=name, size=raw.stat().st_size)]
            (root / "sources.json").write_text(json.dumps({"files": files}))
            result = stage_verified(root, root / "scratch", name, reserve_bytes=0)
            self.assertEqual((result["outcome"], result["records"], result["navigation_pairs"]), ("adopted", 1, 1))
            self.assertEqual(json.loads((root / "stage/cirrus" / name / "meta.json").read_text())["primary"], 1)
            self.assertEqual(stage_verified(root, root / "scratch", name, reserve_bytes=0)["outcome"], "owned_by_primary_importer")

    def test_exploratory_counts_use_exact_search_fields_and_verify_compressed_input(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            directory = root / "raw" / "cirrus"
            directory.mkdir(parents=True)
            source = directory / "part-00000.json.bz2"
            tagged = dict(namespace=0, category=[navigation.TAG], weighted_tags=[corpus.TOPIC_PREFIX + "test|900"])
            rows = [tagged, dict(tagged, weighted_tags=[]), dict(tagged, category=[navigation.TAG + " extra"]),
                    dict(tagged, namespace=1), dict(tagged, redirect_target="target")]
            source.write_bytes(bz2.compress("".join("{}\n" + json.dumps(row) + "\n" for row in rows).encode()))
            proof = source.with_suffix(".bz2.sha256.json")
            proof.write_text(json.dumps({"sha256": hashlib.sha256(source.read_bytes()).hexdigest()}))
            item = dict(name=source.name, kind="cirrus", size=source.stat().st_size, sha256=None, url="https://example.invalid/input")
            (root / "sources.json").write_text(json.dumps({"files": [item]}))
            counts = measure(root)["counts"]
            self.assertEqual(counts["publisher_disambiguation_category"], {"records": 2, "records_with_article_topic_tag": 1})
            self.assertEqual(counts["other_eligible_records"], {"records": 1, "records_with_article_topic_tag": 1})
            proof.write_text(json.dumps({"sha256": "0" * 64}))
            with self.assertRaisesRegex(ValueError, "acquisition receipt"):
                measure(root)

    def test_source_provenance_distinguishes_publisher_from_local_hashes(self):
        with tempfile.TemporaryDirectory() as scratch:
            root=Path(scratch)
            (root/"derived"/"corpus").mkdir(parents=True)
            inventory=[]
            for kind in ("xml","cirrus"):
                directory=root/"raw"/kind
                directory.mkdir(parents=True)
                sha="a"*64
                row=dict(kind=kind,name="input.bz2",url="https://example.invalid/input",size=42,sha256=sha if kind=="xml" else None)
                inventory.append(row)
                (directory/"input.bz2.sha256.json").write_text(json.dumps(dict(bytes=42,sha256=sha)))
            (root/"sources.json").write_text(json.dumps(dict(files=inventory,xml_manifest="hashes",cirrus_marker="done")))
            result=json.loads(corpus.source_provenance(root).read_text())
            self.assertEqual(result["inputs"][0]["publisher_sha256"],"a"*64)
            self.assertIsNone(result["inputs"][1]["publisher_sha256"])
            self.assertEqual(result["inputs"][1]["sha256"],"a"*64)

    def test_raw_lead_ignores_templates_and_protects_links(self):
        raw = "{{Short description|test}}\n{{Infobox|a={{nested|1}}}}\n'''Optics''' is the study of [[light]]. It has many applications.\n== Geometrical optics ==\nSee [[lens (optics)|lens]].\n== References ==\n* [[Example source]]"
        lead, sections, links = content.wiki_fields(raw)
        self.assertEqual(lead, "Optics is the study of light. It has many applications.")
        self.assertEqual(sections, ["Geometrical optics","References"])
        self.assertEqual(links, ["Light", "Lens (optics)"])

    def test_repeated_sections_survive_for_mediawiki_anchor_suffixes(self):
        _, sections, _ = content.wiki_fields("An overview is available.\n== History ==\n== Geography ==\n=== History ===")
        self.assertEqual(sections, ["History", "Geography", "History"])

    def test_disambiguation_category_is_revision_specific(self):
        with tempfile.TemporaryDirectory() as scratch:
            directory=Path(scratch)
            path=directory/"search.bz2"
            rows=[{"page_id":7,"version":23,"namespace":0,"page_type":"primary","category":[navigation.TAG]}, {"page_id":9,"version":24,"namespace":0,"page_type":"primary","category":[],"text":navigation.TAG}]
            data="".join("{}\n"+json.dumps(row)+"\n" for row in rows)
            path.write_bytes(bz2.compress(data.encode()))
            pairs=list(navigation.PAIR.iter_unpack(navigation.collect(path,directory).read_bytes()))
            self.assertEqual(pairs,[(7,23)])
            db=directory/"x.sqlite"
            with closing(sqlite3.connect(db)) as conn:
                conn.execute("CREATE TABLE source(id INTEGER,rev INTEGER,disamb INTEGER)")
                conn.executemany("INSERT INTO source VALUES (?,?,0)",[(7,22),(9,24)])
                conn.commit()
            self.assertEqual(navigation.annotate_partial(db,pairs),0)

    def test_operational_topics_keep_safe_identity_and_citation(self):
        lead, sections, links = content.display_fields("Improvised explosive device", "A device.", ["Construction"], ["Example"], [])
        self.assertIn("reference", lead.lower())
        self.assertEqual((sections, links), ([], []))

    def test_classifier_is_distinct_from_neighbor_evidence(self):
        topics = ["STEM.Physics|700", "Geography.Regions.Europe.Western Europe|300"]
        self.assertEqual(classify.classifier_domain(topics), "nature")
        evidence = {"Logic": {"philosophy": ["Outline_of_philosophy", 101]}, "Ethics": {"philosophy": ["Outline_of_philosophy", 101]}}
        self.assertEqual(classify.place("Example", [], ["Logic", "Ethics"], evidence)[0], "philosophy")
        self.assertEqual(classify.place("Example", [], ["Logic"], evidence)[0], "uncertain")

    def test_root_and_outline_membership(self):
        source = [("Wikipedia:Contents/Outlines", 100, "== Philosophy and thinking ==\n* [[Outline of philosophy|Philosophy]]"), ("Outline of philosophy", 101, "== Branches ==\n* [[Epistemology]]\n== References ==\n[[Book]]")]
        anchors = classify.build_anchors(source)
        self.assertEqual(anchors["Epistemology"]["philosophy"], ["Outline of philosophy", 101])
        self.assertNotIn("Book", anchors)
        self.assertEqual(classify.place("Epistemology", [], [], anchors)[0], "philosophy")

    def test_snapshot_duplicate_protection_redirect_and_coverage(self):
        xml = """<mediawiki xmlns="urn:test"><page><title>Optics</title><ns>0</ns><id>2</id><revision><id>81</id><timestamp>2026-10-20T00:00:00Z</timestamp><text>Optics studies [[light]].</text></revision></page>
        <page><title>Optical science</title><ns>0</ns><id>3</id><redirect title="Optics"/><revision><id>82</id><timestamp>2026-10-10T00:00:00Z</timestamp><text>#REDIRECT [[Optics]]</text></revision></page>
        <page><title>Talk:Optics</title><ns>1</ns><id>4</id><revision><id>83</id></revision></page></mediawiki>"""
        records = [{"index": {"_id": "2"}}, {"page_id": 2, "version": 80, "namespace": 0, "page_type": "primary", "opening_text": "Other revision."}]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            xml_file = base / "enwiki-2026-11-01-p2p4.xml.bz2"
            xml_file.write_bytes(bz2.compress(xml.encode()))
            ci = base / "enwiki_content-20261101-00000.json.bz2"
            ci.write_bytes(bz2.compress(("\n".join(json.dumps(r) for r in records)+"\n").encode()))
            corpus.stage_xml(str(xml_file), str(base))
            corpus.stage_cirrus(str(ci), str(base), [2])
            res = corpus.finish_part(2, str(base), {}, [ci.name])
            self.assertEqual(res["articles"], 1)
            self.assertEqual(res["redirects"], 1)
            self.assertEqual(res["source_id_sha256"], hashlib.sha256(b"2\n").hexdigest())
            self.assertTrue(res["source_audit_pass"])
            with closing(sqlite3.connect(base / "derived" / "corpus" / res["file"])) as dbc:
                self.assertEqual(dbc.execute("SELECT id,rev,title,lead FROM articles").fetchone(), (2,81,"Optics","Optics studies light."))
                self.assertEqual(dbc.execute("SELECT title,target FROM redirects").fetchone(), ("Optical science","Optics"))


if __name__ == "__main__":
    unittest.main()
