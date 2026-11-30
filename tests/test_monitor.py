"""The release dashboard must distinguish verified publication from local ingestion."""
import json
from pathlib import Path

from knowledge_atlas.monitor import snapshot


def write(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_only_the_dated_full_map_build_appears_as_local_progress(tmp_path):
    data, results = tmp_path / 'bulk', tmp_path / 'results'
    write(data / 'sources.json', {'files': []})
    checkpoint = data / 'pack-work/build-progress.json'
    record = {'snapshot':'2026-11-01','sourceComplete':True,'version':None,
              'events':[{'stage':'inputs','at':'2026-11-30T17:00:00+00:00'}]}
    write(checkpoint,dict(record,sourceComplete=False))
    assert snapshot(data,results)['packing'] is None
    write(checkpoint,dict(record,snapshot='2026-10-01'))
    assert snapshot(data,results)['packing'] is None
    write(checkpoint,record)
    observed = snapshot(data,results)
    assert observed['packing'] == record
    assert observed['published'] is None


def test_individual_source_assessments_belong_to_the_evaluated_edition(tmp_path):
    data,results=tmp_path/'bulk',tmp_path/'results'
    write(results/'placement.json',{'version':'evaluated'})
    review={'version':'evaluated','strata':{},'cases':[]}
    write(results/'qualitative-review.json',dict(review,version='previous'))
    assert snapshot(data,results)['review'] is None
    write(results/'qualitative-review.json',review)
    assert snapshot(data,results)['review']==review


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


def test_joined_ids_appear_before_publication_and_stale_parts_are_ignored(tmp_path):
    bulk, results = tmp_path/"bulk", tmp_path/"results"
    write(bulk/"sources.json", {"files": [{"kind":"xml", "name":"shard.xml.bz2", "size":10}]})
    name = "part-000000010"
    expected = {"input":"shard.xml.bz2", "number":10, "articles":7, "redirects":3, "source_id_sha256":"expected"}
    write(bulk/"stage/xml"/f"{name}.json", expected)
    ready = bulk/"derived/corpus"/f"{name}.json"
    receipt = {**expected, "file":f"{name}.sqlite", "source_audit_pass":True, "sql_id_sha256":"expected"}
    write(ready, receipt)
    assert snapshot(bulk,results)["corpus"]["joined_articles"] == 0
    ready.with_suffix(".sqlite").touch()
    observed = snapshot(bulk,results)
    assert observed["corpus"]["joined_parts"] == 1 and observed["corpus"]["joined_articles"] == 7
    assert observed["corpus"]["navigation_parts"] == 0 and observed["published"] is None
    write(ready, {**receipt, "publisher_navigation_checked":True, "navigation_exact_set_verified":True})
    assert snapshot(bulk,results)["corpus"]["navigation_parts"] == 1
    write(ready, {**receipt, "sql_id_sha256":"different"})
    assert snapshot(bulk,results)["corpus"]["joined_articles"] == 0
