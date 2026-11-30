"""Offline release-gate checks for XML, revisioned category evidence and restart safety."""

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from knowledge_atlas import corpus_navigation_exact as exact
from knowledge_atlas.corpus import id_digest, part_name
from knowledge_atlas.corpus_census import REVISION_FLAG, census, checkpoint_verified_copy
from knowledge_atlas.corpus_fetch import atomic_json
from knowledge_atlas.corpus_navigation import PAIR
from knowledge_atlas.corpus_navigation_index_report import capture_bulk
from knowledge_atlas.corpus_navigation_sql import INDEX, install_index


class NavigationExactTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.folder = self.root / "derived/corpus"
        self.folder.mkdir(parents=True)
        source_folder = self.root / "stage/xml"
        source_folder.mkdir(parents=True)
        self.target = self.folder / part_name(10)
        self.stamp = self.target.with_suffix(".json")
        with closing(sqlite3.connect(source_folder / self.target.name)) as db:
            db.execute("CREATE TABLE source(id INTEGER PRIMARY KEY,rev INTEGER,disamb INTEGER)")
            db.executemany("INSERT INTO source VALUES (?,?,?)", [(10,101,1),(11,102,0),(12,104,0),(13,105,1),(14,106,0)])
            db.commit()
        with closing(sqlite3.connect(self.target)) as db:
            db.execute("CREATE TABLE articles(id INTEGER PRIMARY KEY,rev INTEGER,why TEXT)")
            db.executemany("INSERT INTO articles VALUES (?,?,?)", [(10,101,exact.PREFIX+" XML"),(11,102,"Topic"),
                           (12,104,"Topic"),(13,105,exact.PREFIX+" Both"),(14,106,"Topic")])
            db.commit()
        self.part = dict(number=10, file=self.target.name, source_audit_pass=True, source_id_sha256="a"*64)
        atomic_json(self.stamp, self.part)
        atomic_json(self.folder/"corpus-manifest.json",dict(snapshot="2026-11-01",complete=False,expected_parts=1,parts=[self.part]))
        self.candidates = {(11,102),(12,999),(13,105),(99,188)}

    def test_verification_writer_is_exclusive_and_recovers_when_owner_terminates(self):
        script = ("import sys\nfrom pathlib import Path\nsys.path.insert(0,sys.argv[1])\n"
                  "from knowledge_atlas.corpus_navigation_exact import verification_owner\n"
                  "with verification_owner(Path(sys.argv[2])):\n print('locked',flush=True)\n input()\n")
        package_root = Path(exact.__file__).resolve().parents[1]
        with subprocess.Popen([sys.executable,"-u","-c",script,str(package_root),str(self.root)],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as owner:
            try:
                self.assertEqual(owner.stdout.readline().strip(),"locked")
                with closing(sqlite3.connect(self.root/"stage/navigation-verifier.sqlite",timeout=0)) as second:
                    with self.assertRaisesRegex(sqlite3.OperationalError,"locked"):
                        second.execute("BEGIN IMMEDIATE")
            finally:
                owner.kill()
                owner.wait(timeout=10)
        with exact.verification_owner(self.root):
            self.assertTrue((self.root/"stage/navigation-verifier.sqlite").is_file())

    def test_assisted_output_waits_for_primary_acknowledgment_and_active_writer(self):
        manifest = self.folder/"corpus-manifest.json"
        atomic_json(manifest,dict(parts=[]))
        self.assertIsNone(exact.certify_part(self.root,10,self.candidates,"cache"))
        atomic_json(manifest,dict(parts=[self.part]))
        self.target.with_suffix(".building").touch()
        self.assertIsNone(exact.certify_part(self.root,10,self.candidates,"cache"))
        self.target.with_suffix(".building").unlink()
        self.assertTrue(exact.certify_part(self.root,10,self.candidates,"cache")["navigation_exact_set_verified"])

    def test_mixed_sources_mismatched_revisions_and_exact_readback(self):
        proof = exact.certify_part(self.root, 10, self.candidates, "cache")
        expected_hash = hashlib.sha256(b"10\t101\n11\t102\n13\t105\n").hexdigest()
        self.assertEqual((proof["navigation_expected_count"], proof["navigation_emitted_count"]), (3,3))
        self.assertEqual(proof["navigation_expected_pairs_sha256"], expected_hash)
        self.assertEqual(proof["navigation_emitted_pairs_sha256"], expected_hash)
        self.assertEqual(proof["matching_publisher_pairs"], 2)
        self.assertFalse(proof["navigation_index_present"])
        self.assertEqual(exact.certify_part(self.root, 10, self.candidates, "cache"), proof)
        manifest = self.folder / "corpus-manifest.json"
        atomic_json(manifest, dict(snapshot="2026-11-01", complete=True, expected_parts=1, parts=[self.part]))
        catalog = {"sha256":"cache", "inputs":[]}
        self.assertFalse(exact.publish_global(self.root, catalog, {10:set(),20:set()}, {10:proof}))
        self.assertTrue(exact.publish_global(self.root, catalog, {10:set()}, {10:proof}))
        self.assertTrue(json.loads(manifest.read_text())["navigation_exact_set_verified"])
        with patch.object(exact,"atomic_json",side_effect=AssertionError("Unchanged publication was rewritten")):
            self.assertTrue(exact.publish_global(self.root, catalog, {10:set()}, {10:proof}))

    def test_indexed_production_readback_and_rollback_preserve_revision_identity(self):
        with closing(sqlite3.connect(self.target)) as db:
            install_index(db)
            db.commit()
        original = exact.emitted_set
        readings = 0

        def interrupt_second_read(connection):
            nonlocal readings
            readings += 1
            if readings == 2:
                raise InterruptedError("stop before second readback")
            return original(connection)

        with patch.object(exact,"emitted_set",side_effect=interrupt_second_read), self.assertRaises(InterruptedError):
            exact.certify_part(self.root,10,self.candidates,"cache")
        with closing(sqlite3.connect(self.target)) as db:
            self.assertEqual(original(db),{(10,101),(13,105)})
        proof=exact.certify_part(self.root,10,self.candidates,"cache")
        self.assertTrue(proof["navigation_index_present"])
        self.assertTrue(any(INDEX in row for row in proof["sql_query_plan"]))
        self.assertEqual(proof["corrected_markers"],1)
        self.assertEqual(proof["navigation_emitted_pairs_sha256"],exact.pair_hash({(10,101),(11,102),(13,105)}))
        stamp=json.loads(self.stamp.read_bytes())
        atomic_json(self.stamp,dict(stamp,articles=5,sql_id_sha256=proof["source_id_sha256"]))
        (self.root/"logs").mkdir(exist_ok=True)
        (self.root/"results").mkdir()
        event=dict(event="partition_exactly_verified",part=self.target.name,at="recorded",navigation_index_present=True,
                   sha256=proof["navigation_emitted_pairs_sha256"])
        duration=sum(proof["seconds"].values())+1
        log=self.root/"logs/corpus-navigation-exact.jsonl"
        log.write_text("".join(json.dumps(dict(event,elapsed_seconds=t))+"\n" for t in (0,duration))+"{",encoding="utf-8")
        self.assertEqual(capture_bulk(self.root,self.root),1)
        saved=json.loads((self.root/"results/navigation-index-bulk.json").read_bytes())["parts"][0]
        self.assertEqual((saved["elapsed_seconds"],saved["emitted_pair_sha256"]),(duration,proof["navigation_expected_pairs_sha256"]))

    def test_interruption_after_database_commit_before_stamp_is_recoverable(self):
        def interrupt_stamp(path, data):
            if path == self.stamp:
                raise InterruptedError("Simulated interruption before public stamp")
            atomic_json(path, data)
        with patch.object(exact, "atomic_json", side_effect=interrupt_stamp), self.assertRaises(InterruptedError):
            exact.certify_part(self.root, 10, self.candidates, "cache")
        self.assertNotIn("navigation_exact_set_verified", json.loads(self.stamp.read_text()))
        proof = exact.certify_part(self.root, 10, self.candidates, "cache")
        with closing(sqlite3.connect(self.target)) as db:
            why = db.execute("SELECT why FROM articles WHERE id=11").fetchone()[0]
        self.assertEqual(why, "Disambiguation page. Topic")
        self.assertEqual(proof["navigation_expected_count"], 3)

    def test_wrong_emitted_revision_and_unexpected_marker_never_certify(self):
        with closing(sqlite3.connect(self.target)) as db:
            db.execute("UPDATE articles SET rev=111 WHERE id=11")
            db.commit()
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            exact.certify_part(self.root, 10, self.candidates, "cache")
        with closing(sqlite3.connect(self.target)) as db:
            db.execute("UPDATE articles SET why='Disambiguation page. Unsupported' WHERE id=14")
            db.commit()
        with self.assertRaisesRegex(ValueError, "Unexpected navigation identity"):
            exact.certify_part(self.root, 10, self.candidates, "cache")
        self.assertNotIn("navigation_exact_set_verified",json.loads(self.stamp.read_text()))

    def test_complete_category_cache_directory_is_bound_to_every_source_hash(self):
        nav = self.root / "stage/navigation"
        nav.mkdir()
        raw = self.root / "raw/cirrus"
        raw.mkdir(parents=True)
        ledger = [{"file":"enwiki-2026-11-01-p10p20.xml.bz2", "kind":"xml"}]
        for index, pairs in enumerate([[(11,102),(12,999)],[(13,105),(11,102)]]):
            name = f"search-{index}.bz2"
            sha = str(index) * 64
            ledger.append(dict(kind="cirrus",file=name,bytes=9,sha256=sha,url="https://example.invalid/"+name))
            atomic_json(raw/(name+".sha256.json"),dict(bytes=9,sha256=sha))
            (nav/(name+".ids")).write_bytes(b"".join(PAIR.pack(*pair) for pair in pairs))
        atomic_json(self.folder/"source-manifest.json",{"inputs":ledger})
        catalog, grouped = exact.category_catalog(self.root,2)
        self.assertEqual(len(catalog["inputs"]),2)
        self.assertEqual(grouped[10],{(11,102),(12,999),(13,105)})
        with (nav/"search-1.bz2.ids").open("ab") as file:
            file.write(b"x")
        with self.assertRaisesRegex(ValueError,"Partial page/revision"):
            exact.category_catalog(self.root,2)

    def test_compact_source_evidence_matches_sql_and_falls_back_on_missing_corrupt_or_changed_input(self):
        source = self.root / "stage/xml" / self.target.name
        with closing(sqlite3.connect(source)) as db:
            db.execute("CREATE TABLE redirects(title TEXT PRIMARY KEY)")
            db.commit()
        name, sha = "enwiki-2026-11-01-p10p20.xml.bz2", "f"*64
        atomic_json(source.with_suffix(".json"), dict(input=name, articles=5, redirects=0, namespace_zero=5,
                                                      future_revisions=0, source_id_sha256=id_digest(range(10,15))))
        atomic_json(self.folder/"source-manifest.json", dict(snapshot="2026-11-01",cutoff_utc="2026-11-01T00:00:00Z",xml_manifest="publisher",
                    inputs=[dict(kind="xml",file=name,sha256=sha,publisher_sha256=sha,url="https://example.invalid/"+name)]))
        workspace = self.root/"verified-copy.sqlite"
        shutil.copyfile(source,workspace)
        signature = source.stat()
        copy_hash = hashlib.sha256(workspace.read_bytes()).hexdigest()
        measured = checkpoint_verified_copy(self.root,10,workspace,signature,copy_hash)
        self.assertEqual((measured["io_mode"],measured["canonical_ids"]),("verified_workspace_snapshot",5))
        with self.assertRaisesRegex(ValueError,"differs from verified source"):
            checkpoint_verified_copy(self.root,10,workspace,signature,"0"*64)
        census(self.root)
        compact = self.root/"stage/census"/source.with_suffix(".revision-flags").name
        payload = compact.read_bytes()
        self.assertEqual(len(payload),5*REVISION_FLAG.size)
        # Older editions of the census recorded the complete ID proof before
        # compact revision streams were introduced. A later local copy can add one.
        checkpoint = compact.with_suffix(".json")
        legacy = json.loads(checkpoint.read_bytes())
        legacy["measurement"] = {k:v for k,v in legacy["measurement"].items() if not k.startswith("navigation_stream_")}
        legacy["measurement"].update(io_mode="sequential_ram", prepare_seconds=73.0)
        atomic_json(checkpoint,legacy)
        compact.unlink()
        augmented = checkpoint_verified_copy(self.root,10,workspace,signature,copy_hash)
        self.assertEqual(augmented["navigation_stream_io_mode"],"verified_workspace_snapshot")
        self.assertEqual(augmented["prepare_seconds"],73.0)
        self.assertEqual(augmented["io_mode"],"sequential_ram")
        self.assertEqual(compact.read_bytes(),payload)
        cached = exact.expected_set(self.root,source,self.candidates)
        self.assertEqual(cached[-1],"verified_census_rows")
        compact.unlink()
        direct = exact.expected_set(self.root,source,self.candidates)
        self.assertEqual((direct[:3],direct[-1]),(cached[:3],"authoritative_sqlite"))
        compact.write_bytes(payload[:-1]+bytes((payload[-1]^1,)))
        self.assertEqual(exact.expected_set(self.root,source,self.candidates),direct)
        compact.write_bytes(payload)
        stamp = source.stat()
        with closing(sqlite3.connect(source)) as db:
            db.execute("UPDATE source SET disamb=1 WHERE id=14")
            db.commit()
        os.utime(source,ns=(stamp.st_atime_ns,stamp.st_mtime_ns+1_000_000_000))
        changed = exact.expected_set(self.root,source,self.candidates)
        self.assertEqual(changed[-1],"authoritative_sqlite")
        self.assertIn((14,106),changed[0])
        with self.assertRaisesRegex(ValueError,"changed before workspace census"):
            checkpoint_verified_copy(self.root,10,workspace,signature,copy_hash)


if __name__ == "__main__":
    unittest.main()
