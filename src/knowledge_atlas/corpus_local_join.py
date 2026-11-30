"""Finish one verified ID partition with SSD working files while bulk data stays on D:."""
import argparse
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time

from .corpus import finish_part, join_receipt, part_name, part_number, result_dir, stage_dir
from .corpus_census import checkpoint_verified_copy
from .corpus_fetch import DEFAULT_ROOT, atomic_json, now
from .corpus_local_stage import digest

GIB = 1024**3


def observe(root, event, number, **fields):
    record = dict(at=now(), event=event, partition=number, **fields)
    directory = root/'logs'
    directory.mkdir(parents=True,exist_ok=True)
    text = json.dumps(record,separators=(',',':'))
    with (directory/'corpus-local-join.jsonl').open('a',encoding='utf-8') as log:
        log.write(text+'\n')
    print(text,flush=True)
    return record


def copy_and_hash(source, destination):
    """Read large contiguous blocks and hash the bytes that actually crossed volumes."""
    hasher = hashlib.sha256()
    with source.open('rb') as reader, destination.open('xb') as writer:
        while block := reader.read(4 << 20):
            hasher.update(block)
            writer.write(block)
    return hasher.hexdigest()


def copy_database(source, destination):
    """Hold a SQLite snapshot while copying the source. WAL databases need the backup API.

    https://www.sqlite.org/lockingv3.html and https://www.sqlite.org/backup.html
    """
    with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True,timeout=90)) as db:
        db.execute('BEGIN')
        db.execute('SELECT rootpage FROM sqlite_schema LIMIT 1').fetchone()
        if db.execute('PRAGMA journal_mode').fetchone()[0] in ('delete','persist','truncate'):
            checksum = copy_and_hash(source,destination)
            if digest(destination) != checksum:
                raise ValueError('Workspace source database differs from its copied bytes')
            return checksum
        with closing(sqlite3.connect(destination)) as local:
            db.backup(local,pages=4096)
    return digest(destination)


def owned(target):
    return any(path.exists() for path in (target,target.with_suffix('.json'),target.with_suffix('.building')))


@contextmanager
def partition_lease(root, number):
    """Release the exclusive writer lock automatically on exit or process interruption."""
    directory = stage_dir(root)/'join-locks'
    directory.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory/part_name(number),timeout=0)) as lock:
        try:
            lock.execute('BEGIN IMMEDIATE')
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            yield False
        else:
            yield True


def assist_partition(root, scratch, number, *, reserve_bytes=4*GIB, recover_incomplete=False):
    """Offer a verified output. Only the source coordinator may archive an interrupted earlier join."""
    with partition_lease(root, number) as held:
        if not held:
            return dict(outcome='busy', partition=number)
        target = result_dir(root)/part_name(number)
        if recover_incomplete and owned(target):
            source = json.loads((stage_dir(root)/'xml'/target.name).with_suffix('.json').read_bytes())
            if not join_receipt(root,source):
                recovery = stage_dir(root)/'join-recovery'
                recovery.mkdir(parents=True,exist_ok=True)
                saved = Path(tempfile.mkdtemp(prefix=f'part-{number}-',dir=recovery))
                for path in (target, target.with_suffix('.json'), target.with_suffix('.building')):
                    if path.exists():
                        path.rename(saved/path.name)
                observe(root,'preserved_interrupted_output',number,recovery=str(saved.relative_to(root)))
        return finish_on_workspace(root,scratch,number,reserve_bytes)


def finish_on_workspace(root, scratch, number, reserve_bytes):
    """Use the standard source join in bounded scratch space before a verified no-clobber transfer."""
    target = result_dir(root)/part_name(number)
    if owned(target):
        return observe(root,'finished',number,outcome='owned')
    started = time.perf_counter()
    files = json.loads((root/'sources.json').read_bytes())['files']
    source = stage_dir(root)/'xml'/target.name
    source_stat = source.stat()
    stamp = json.loads(source.with_suffix('.json').read_bytes())
    if stamp['number'] != number or not any(item['kind']=='xml' and item['name']==stamp['input'] for item in files):
        raise ValueError('Unrecognized XML source partition')
    search = [item['name'] for item in files if item['kind']=='cirrus']
    pieces = []
    for name in search:
        directory = stage_dir(root)/'cirrus'/name
        if json.loads((directory/'meta.json').read_bytes())['input'] != name:
            raise ValueError(f'Unverified search stage {name}')
        piece = directory/f'p{number}.gz'
        if piece.is_file():
            pieces.append(piece)
    compressed = sum(path.stat().st_size for path in pieces)
    scratch.mkdir(parents=True,exist_ok=True)
    free = shutil.disk_usage(scratch).free
    if free < reserve_bytes + source_stat.st_size*4 + 2*compressed:
        raise OSError(f'Insufficient workspace space for bounded partition {number}: {free:,} bytes available')
    anchors = json.loads((result_dir(root)/'outline-anchors.json').read_bytes())['anchors']
    observe(root,'copying_inputs',number,source_bytes=source_stat.st_size,compressed_search_bytes=compressed,free_bytes=free)
    with tempfile.TemporaryDirectory(dir=scratch,prefix=f'join-{number}-') as work_name:
        work = Path(work_name)
        xml = stage_dir(work)/'xml'/target.name
        xml.parent.mkdir(parents=True)
        source_hash = copy_database(source,xml)
        atomic_json(xml.with_suffix('.json'),stamp)
        for piece in pieces:
            local = stage_dir(work)/'cirrus'/piece.parent.name/piece.name
            local.parent.mkdir(parents=True)
            shutil.copyfile(piece,local)
        copied = time.perf_counter()
        observe(root,'joining_on_workspace',number,input_seconds=copied-started,source_sqlite_sha256=source_hash)
        result = finish_part(number,str(work),anchors,search,memory_join=True)
        joined = time.perf_counter()
        # The same verified copy can discharge the independent XML census before
        # its temporary directory is freed, avoiding a second bulk-disk read.
        measurement = checkpoint_verified_copy(root,number,xml,source_stat,source_hash)
        verified = time.perf_counter()
        new_stat = source.stat()
        if (new_stat.st_size,new_stat.st_mtime_ns) != (source_stat.st_size,source_stat.st_mtime_ns):
            raise ValueError('The staged XML database changed during the assisted join')
        if owned(target):
            return observe(root,'finished',number,outcome='owned',elapsed_seconds=joined-started)
        built = result_dir(work)/target.name
        transfer_root = stage_dir(root)/'join-transfer'
        transfer_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=transfer_root,prefix=f'ready-{number}-') as packet_name:
            ready = Path(packet_name)/target.name
            output_hash = copy_and_hash(built,ready)
            if digest(ready) != output_hash:
                raise ValueError('Transferred partition differs from the audited workspace output')
            if owned(target):
                return observe(root,'finished',number,outcome='owned',elapsed_seconds=time.perf_counter()-started)
            try:
                # Windows rename and POSIX link both fail if a primary output already exists.
                if os.name=='nt':
                    ready.rename(target)
                else:
                    os.link(ready,target)
            except FileExistsError:
                return observe(root,'finished',number,outcome='owned',elapsed_seconds=time.perf_counter()-started)
            atomic_json(target.with_suffix('.json'),result)
        return observe(root,'finished',number,outcome='adopted',articles=result['articles'],redirects=result['redirects'],
                       source_id_sha256=result['source_id_sha256'],source_sqlite_sha256=source_hash,output_sha256=output_hash,
                       output_bytes=built.stat().st_size,input_seconds=copied-started,join_seconds=joined-copied,
                       census_seconds=verified-joined,census_verified=measurement is not None,
                       transfer_seconds=time.perf_counter()-verified,elapsed_seconds=time.perf_counter()-started)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--part',type=int,help='Inclusive lower ID bound in an official XML filename')
    mode.add_argument('--tail',action='store_true',help='Offer unclaimed partitions from the end of the primary queue')
    parser.add_argument('--root',type=Path,default=DEFAULT_ROOT)
    parser.add_argument('--scratch',type=Path,default=Path('tmp/corpus-local-join'))
    args=parser.parse_args()
    if args.part is not None:
        assist_partition(args.root,args.scratch,args.part)
        return
    files=json.loads((args.root/'sources.json').read_bytes())['files']
    for number in sorted((part_number(r['name']) for r in files if r['kind']=='xml'),reverse=True):
        if not owned(result_dir(args.root)/part_name(number)):
            assist_partition(args.root,args.scratch,number)


if __name__=='__main__':
    main()
