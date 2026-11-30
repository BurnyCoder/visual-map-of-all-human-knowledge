"""The network category path must emit the same pairs and reject incomplete acquisitions."""

import bz2
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from knowledge_atlas.corpus_category_http import project_stream, run
from knowledge_atlas.corpus_navigation import PAIR, TAG, collect


class CategoryStreamTests(unittest.TestCase):
    def test_transient_failure_preserves_sibling_receipts_and_only_retries_the_failure(self):
        attempts = []

        def simulate_transfer(root, item):
            name = item["file"]
            attempts.append(name)
            if name == "truncated" and attempts.count(name) == 1:
                raise EOFError("compressed response ended early")
            return dict(source=name, outcome="published")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir()
            with patch("knowledge_atlas.corpus_category_http.fetch", side_effect=simulate_transfer), \
                    patch("knowledge_atlas.corpus_category_http.time.sleep") as sleep, patch("builtins.print"):
                self.assertTrue(run(root, [{"file":"truncated"}, {"file":"complete"}], 2))
            outcomes = [json.loads(line) for line in (root/"logs/corpus-category-http.jsonl").read_text().splitlines()]
            self.assertCountEqual([(row["attempt"], row["source"], row["outcome"]) for row in outcomes],
                                  [(1,"truncated","failed"), (1,"complete","published"), (2,"truncated","published")])
            self.assertCountEqual(attempts, ["truncated","complete","truncated"])
            sleep.assert_called_once_with(10)

    def test_stream_matches_the_archived_extractor_without_overwrite(self):
        rows = [dict(page_id=7,version=22,namespace=0,page_type="primary",category=[TAG]),
                dict(page_id=8,version=23,namespace=0,page_type="primary",category=[],text=TAG)]
        payload = bz2.compress("".join("{}\n"+json.dumps(row)+"\n" for row in rows).encode())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root/"search.bz2"
            raw.write_bytes(payload)
            expected = collect(raw,root/"disk").read_bytes()
            cache = root/"network.ids"
            item = dict(file=raw.name,bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest())
            result = project_stream(io.BytesIO(payload),cache,item)
            self.assertEqual((result["outcome"],result["pairs"],cache.read_bytes()),("published",1,expected))
            self.assertEqual(expected,PAIR.pack(7,22))
            self.assertEqual(project_stream(io.BytesIO(payload),cache,item)["outcome"],"existing_identical")
            cache.write_bytes(PAIR.pack(8,23))
            with self.assertRaisesRegex(ValueError,"outputs disagree"):
                project_stream(io.BytesIO(payload),cache,item)
            self.assertEqual(cache.read_bytes(),PAIR.pack(8,23))

    def test_invalid_http_hash_or_truncation_cannot_publish(self):
        payload=bz2.compress(b'{}\n{"namespace":0}\n')
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)/"staged.ids"
            item=dict(file="search.bz2",bytes=len(payload),sha256="0"*64)
            with self.assertRaisesRegex(ValueError,"pinned acquisition"):
                project_stream(io.BytesIO(payload),cache,item)
            self.assertFalse(cache.exists())
            with self.assertRaises((EOFError,OSError)):
                project_stream(io.BytesIO(payload[:-4]),cache,item)
            self.assertFalse(cache.exists())
