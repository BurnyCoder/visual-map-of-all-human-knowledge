"""The release dashboard must distinguish verified publication from local ingestion."""
import json
from pathlib import Path

from knowledge_atlas.monitor import snapshot


def write(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_local_transfer_and_remote_release_count_separately(tmp_path):
    data, results = tmp_path/"bulk", tmp_path/"results"
    write(data/"sources.json", {"files": [
        {"kind": "xml", "name": "one.bz2", "size": 16},
        {"kind": "cirrus", "name": "search.bz2", "size": 9},
    ]})
    partial = data/"raw/xml/one.bz2.partial"
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b"1234")
    write(results/"release-http.json", {"inventory": 3, "complete": False, "version": "example"})
    sample = snapshot(data, results)
    assert sample["corpus"]["acquired_bytes"] == 4
    assert sample["corpus"]["source_canonical_ids"] == 0
    assert sample["published"]["articles"] == 3
    assert sample["evaluation"] is None
    assert (sample["corpus"]["xml_files"], sample["corpus"]["cirrus_files"]) == (1, 1)
    write(data/"stage/xml/part-000000001.json", {"articles": 7, "redirects": 12})
    updated = snapshot(data, results)
    assert updated["corpus"]["staged_xml"] == 1 and updated["corpus"]["staged_cirrus"] == 0
    assert updated["corpus"]["source_canonical_ids"] == 7 and updated["corpus"]["source_redirects"] == 12
    assert updated["published"]["articles"] == 3


def test_absent_inputs_are_explicit(tmp_path):
    sample = snapshot(tmp_path, tmp_path)
    assert sample["corpus"] is None and sample["published"] is None
    assert sample["checks"] == {}
