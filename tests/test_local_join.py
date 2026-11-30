"""Compare a workspace-assisted partition with the normal November importer."""
import gzip
import hashlib
import json
from contextlib import closing
import shutil
import sqlite3

import pytest

from knowledge_atlas import corpus
from knowledge_atlas.corpus_fetch import atomic_json
from knowledge_atlas.corpus_local_join import assist_partition


def staged_partition(root):
    name = 'enwiki-2026-11-01-p10p19.xml.bz2'
    shard = 'search-example.bz2'
    xml = root/'stage/xml'/corpus.part_name(10)
    xml.parent.mkdir(parents=True)
    with closing(sqlite3.connect(xml)) as db, db:
        db.execute('CREATE TABLE source(id INTEGER PRIMARY KEY,rev,title,lead,sections,links,disamb,sensitive)')
        db.execute(corpus.REDIRECT_DDL)
        db.executemany('INSERT INTO source VALUES(?,?,?,?,?,?,0,0)', [
            (10,110,'Optics','Light from XML.','["History"]','["Light"]'),
            (13,113,'Weaving','Threads from XML.','[]','[]')])
        db.execute("INSERT INTO redirects VALUES('Woven','Weaving')")
    stamp = dict(input=name,number=10,articles=2,redirects=1,namespace_zero=3,future_revisions=0,
                 source_id_sha256=hashlib.sha256(b'10\n13\n').hexdigest())
    atomic_json(xml.with_suffix('.json'),stamp)
    directory = root/'stage/cirrus'/shard
    directory.mkdir(parents=True)
    atomic_json(directory/'meta.json',{'input':shard})
    with gzip.open(directory/'p10.gz','wt',encoding='utf-8') as stream:
        for row in ([10,110,'Rendered light.',['STEM.Physics|900'],0],[13,999,'Wrong revision.',[],0]):
            stream.write(json.dumps(row)+'\n')
    bulk = corpus.result_dir(root)
    bulk.mkdir(parents=True)
    atomic_json(bulk/'outline-anchors.json',{'anchors':{}})
    atomic_json(bulk/'source-manifest.json',{'inputs':[dict(kind='xml',file=name,sha256='a'*64,publisher_sha256='a'*64)]})
    atomic_json(root/'sources.json',{'files':[{'name':name,'kind':'xml'},{'name':shard,'kind':'cirrus'}]})
    return shard


def test_assisted_join_matches_normal_rows_and_preserves_existing_outputs(tmp_path):
    root, normal, scratch = (tmp_path/name for name in ('bulk','normal','scratch'))
    shard = staged_partition(root)
    shutil.copytree(root,normal)
    expected = corpus.finish_part(10,str(normal),{},[shard])
    receipt = assist_partition(root,scratch,10,reserve_bytes=0)
    assert receipt['outcome']=='adopted'
    path = corpus.result_dir(root)/corpus.part_name(10)
    assert json.loads(path.with_suffix('.json').read_bytes())==expected
    with closing(sqlite3.connect(path)) as actual, closing(sqlite3.connect(corpus.result_dir(normal)/path.name)) as standard:
        for table in ('articles','redirects'):
            assert actual.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()==standard.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()
    assert receipt['source_id_sha256']==expected['sql_id_sha256']
    assert receipt['census_verified']
    assert assist_partition(root,scratch,10,reserve_bytes=0)['outcome']=='owned'


def test_active_or_failed_partition_cannot_publish(tmp_path):
    root, scratch = tmp_path/'bulk', tmp_path/'scratch'
    staged_partition(root)
    target = corpus.result_dir(root)/corpus.part_name(10)
    busy = target.with_suffix('.building')
    busy.write_bytes(b'active primary writer')
    assert assist_partition(root,scratch,10,reserve_bytes=0)['outcome']=='owned'
    assert busy.read_bytes()==b'active primary writer'
    busy.unlink()
    stamp = root/'stage/xml'/target.with_suffix('.json').name
    atomic_json(stamp,{**json.loads(stamp.read_bytes()),'source_id_sha256':'wrong'})
    with pytest.raises(ValueError,match='Inventory discrepancy'):
        assist_partition(root,scratch,10,reserve_bytes=0)
    assert not target.exists() and not target.with_suffix('.json').exists()


def test_workspace_coordinator_recovers_private_output_and_reuses_complete_receipt(tmp_path,monkeypatch):
    from functools import partial
    from knowledge_atlas import corpus_local_join
    # This two-row recovery fixture needs only its actual input and output capacity.
    monkeypatch.setattr(corpus_local_join,'assist_partition',partial(assist_partition,reserve_bytes=0))
    root, scratch = tmp_path/'bulk', tmp_path/'workspace'
    staged_partition(root)
    target = corpus.result_dir(root)/corpus.part_name(10)
    target.with_suffix('.building').write_bytes(b'interrupted private SQL output')
    completed = list(corpus.workspace_outputs(root,scratch,[10]))
    assert [item['articles'] for item in completed] == [2]
    archived = list((root/'stage/join-recovery').glob('*/*.building'))
    assert len(archived) == 1 and archived[0].read_bytes() == b'interrupted private SQL output'
    assert list(corpus.workspace_outputs(root,scratch,[10])) == completed


def test_competing_workspace_helper_keeps_its_inflight_output(tmp_path):
    from knowledge_atlas.corpus_local_join import partition_lease
    root, scratch = tmp_path/'bulk', tmp_path/'workspace'
    staged_partition(root)
    target = corpus.result_dir(root)/corpus.part_name(10)
    with partition_lease(root,10) as held:
        assert held
        target.with_suffix('.building').write_bytes(b'active')
        assert assist_partition(root,scratch,10,recover_incomplete=True)['outcome']=='busy'
    assert target.with_suffix('.building').read_bytes() == b'active'
