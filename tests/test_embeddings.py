"""Embedding contracts independently checked without downloading model weights."""

from pathlib import Path
import hashlib
import importlib.util
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from knowledge_atlas.embeddings import embedding_input, identity_hash, write_block, inspect_block
from knowledge_atlas.embeddings_runtime import DIM, reference_pool, verify_vectors


class EmbeddingTests(unittest.TestCase):
    def test_masked_mean_ignores_padded_tokens_and_normalizes(self):
        hidden = np.array([[[2.,0.],[0.,2.],[900.,800.]]], dtype=np.float32)
        vector = reference_pool(hidden, np.array([[1,1,0]]))
        np.testing.assert_allclose(vector, [[1/np.sqrt(2),1/np.sqrt(2)]], rtol=1e-6)

    def test_nonfinite_and_unnormalized_vectors_fail(self):
        healthy = np.zeros((1,DIM), dtype=np.float16)
        healthy[0,0] = 1
        self.assertEqual(verify_vectors(healthy, 1), 0)
        for invalid in (0, np.inf, np.nan):
            corrupted = healthy.copy()
            corrupted[0,0] = invalid
            with self.assertRaises(ValueError):
                verify_vectors(corrupted, 1)

    def test_input_identity(self):
        record = embedding_input(4, 5, "Test", "  Example\n  text.")
        self.assertEqual(record[3], "Test\nExample text.")
        self.assertEqual(record[4], hashlib.sha256(b"Test\nExample text.").digest())
        self.assertNotEqual(identity_hash([record]), identity_hash([embedding_input(4,6,"Test","Example text.")]))

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "Install the optional embedding runtime to test Parquet.")
    def test_parquet_roundtrip_checks_all_identities(self):
        rows = [embedding_input(3,12,"Optics","Study of light."), embedding_input(98,22,"Poetry","A literary art.")]
        vec = np.zeros((len(rows), DIM), dtype=np.float16)
        vec[:,2] = 1
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"vectors.parquet"
            write_block(path, rows, vec)
            self.assertEqual(inspect_block(path, rows)["count"], 2)
            with self.assertRaises(ValueError):
                inspect_block(path, rows[::-1])


if __name__ == "__main__":
    unittest.main()
