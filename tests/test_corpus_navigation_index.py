"""Check the proposed SQL access path against exact case-sensitive article markers."""

from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from knowledge_atlas.corpus_navigation_exact import pair_hash
from knowledge_atlas.corpus_navigation_index import benchmark


class NavigationIndexTests(unittest.TestCase):
    def test_private_index_preserves_membership_and_source_after_update_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"part.sqlite"
            with closing(sqlite3.connect(source)) as db:
                db.execute("CREATE TABLE articles(id INTEGER PRIMARY KEY,rev INTEGER,why TEXT)")
                db.executemany("INSERT INTO articles VALUES (?,?,?)",[(1,9,"Disambiguation page."),
                    (2,8,"disambiguation page. lowercase"),(3,7,"Disambiguation pages. differs"),
                    (4,6,"Disambiguation page. Exact")])
                db.commit()
            sha=hashlib.sha256(source.read_bytes()).hexdigest()
            report=benchmark(source,{"file":source.name,"sha256":sha,"source_audit_pass":True,"articles":4},root,reserve_bytes=0)
            self.assertEqual(report["pair_sha256"],pair_hash({(1,9),(4,6)}))
            self.assertEqual(report["pairs"],2)
            self.assertTrue(report["temporary_update_and_rollback_verified"])
            self.assertEqual({row["method"] for row in report["runs"]},{"table_scan","partial_index"})
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),sha)

