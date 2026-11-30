"""The scientific package must describe the same article population and release as the public reader."""
import hashlib
import json
from zipfile import ZipFile

import pytest

from knowledge_atlas.publish_evidence import check_archive_reports, check_edition, evidence_files


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value),encoding='utf8')


def test_bind_snapshot_census_and_review_to_verified_public_release(tmp_path):
    names={name:tmp_path/name for name in ('release-http.json','hub-files.json','placement.json','qualitative-review.json','qualitative-sample.json','xml-census.json')}
    save(names['release-http.json'],{'complete':True,'version':'release','inventory':2,'snapshot':'dated','base':'public-pinned'})
    save(names['hub-files.json'],{'complete':True,'version':'release','articles':2})
    save(names['placement.json'],{'version':'release'})
    save(names['qualitative-sample.json'],{'lowLink':{},'multiDomain':{}})
    digest=hashlib.sha256(names['qualitative-sample.json'].read_bytes()).hexdigest()
    save(names['qualitative-review.json'],{'version':'release','sampleSHA256':digest})
    save(names['xml-census.json'],{'snapshot':'dated','canonical_ids':2,'disjoint_ranges_verified':True,'all_source_and_sql_digests_match':True})
    assert check_edition(names)=='release'
    names['pages-browser.json']=tmp_path/'pages-browser.json'
    browser={'edition':{'state':'snapshot','url':'public-pinned'},'cases':[{'status':'pass'}],'errors':[]}
    save(names['pages-browser.json'],browser)
    assert check_edition(names)=='release'
    save(names['pages-browser.json'],{**browser,'edition':{'state':'editorial','url':'different'}})
    with pytest.raises(ValueError,match='deployed browser'):
        check_edition(names)
    save(names['pages-browser.json'],browser)
    names['report-reproducibility.json'] = tmp_path / 'report-reproducibility.json'
    reproduction = {'version': 'release', 'verified': True, 'changed': []}
    save(names['report-reproducibility.json'], {**reproduction, 'changed': ['reports/paper.pdf']})
    with pytest.raises(ValueError, match='report reproduction'):
        check_edition(names)
    save(names['report-reproducibility.json'], reproduction)
    assert check_edition(names) == 'release'
    save(names['placement.json'],{'version':'different'})
    with pytest.raises(ValueError,match='edition'):
        check_edition(names)
    save(names['placement.json'],{'version':'release'})
    save(names['xml-census.json'],{'snapshot':'dated','canonical_ids':1,'disjoint_ranges_verified':True,'all_source_and_sql_digests_match':True})
    with pytest.raises(ValueError,match='census'):
        check_edition(names)
    save(names['xml-census.json'],{'snapshot':'dated','canonical_ids':2,'disjoint_ranges_verified':True,'all_source_and_sql_digests_match':True})
    save(names['qualitative-sample.json'],{'other':'sample'})
    with pytest.raises(ValueError,match='sample'):
        check_edition(names)


def test_only_explicit_scientific_files_are_packaged(tmp_path):
    bulk=tmp_path/'bulk';project=tmp_path/'checkout'
    for local in ('docs/dataset-card.md','reports/paper.pdf','reports/summary.md','results/placement.json','results/article-embeddings.parquet','results/navigation-index-bulk.json'):
        save(project/local,{})
    save(bulk/'derived/corpus/corpus-manifest.json',{})
    files=evidence_files(project,bulk)
    assert files['research/corpus-manifest.json']==bulk/'derived/corpus/corpus-manifest.json'
    assert files['README.md']==project/'docs/dataset-card.md'
    assert files['research/navigation-index-bulk.json']==project/'results/navigation-index-bulk.json'
    assert all('embedding' not in remote for remote in files)


def test_source_archive_matches_report_hashes_without_normalizing_line_endings(tmp_path):
    archive = tmp_path / "source.zip"
    with ZipFile(archive, "w") as bundle:
        bundle.writestr("reports/summary.md", b"one\ntwo\n")
    key = "reports/summary.md"
    check_archive_reports(archive, {key: hashlib.sha256(b"one\ntwo\n").hexdigest()})
    with pytest.raises(ValueError, match="reports/summary.md"):
        check_archive_reports(archive, {key: hashlib.sha256(b"one\r\ntwo\r\n").hexdigest()})
