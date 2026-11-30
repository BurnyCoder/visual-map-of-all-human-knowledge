# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["numpy==2.5.5", "onnx==1.23.2", "pyarrow==26.0.1", "tokenizers==0.23.3", "onnxruntime-directml==1.24.4; sys_platform == 'win32'", "onnxruntime==1.24.4; sys_platform != 'win32'"]
# ///
"""Build resumable article embeddings, retaining exact source and input identities."""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import itertools
import json
import os
from pathlib import Path
import sqlite3
import struct
import sys
import time

import numpy as np

if __package__ in (None,""):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus_fetch import DEFAULT_ROOT, SNAPSHOT, atomic_json
from knowledge_atlas.corpus_text import REFERENCE_LEAD, SENSITIVE
from knowledge_atlas.embeddings_runtime import DIM, MAX_TOKENS, MODEL, MODEL_SHA, REVISION, TOKENIZER_SHA, Encoder, hash_file, verify_vectors


REPO = Path(__file__).resolve().parents[2]
SHARD_ROWS = 32768


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def embedding_input(page_id: int, rev: int, title: str, lead: str, sensitive: bool = False):
    """Record the complete UTF-8 input, including a title on its own line."""
    lead = lead or ""
    if sensitive or SENSITIVE.search(title) or SENSITIVE.search(lead):
        lead = REFERENCE_LEAD
    lead = " ".join(lead.split())
    text = title+"\n"+lead if lead else title
    return int(page_id),int(rev),title,text,hashlib.sha256(text.encode("utf-8")).digest()


def identity_hash(rows) -> str:
    """Page ID, revision ID and exact text hash distinguish a reusable vector."""
    digest = hashlib.sha256()
    for page_id,rev,_,_,text_hash in rows:
        digest.update(struct.pack(">QQ",page_id,rev)+text_hash)
    return digest.hexdigest()


def write_block(path: Path, rows: list, vectors: np.ndarray) -> None:
    """Use a fixed-size float16 list so readers can verify dimension and dtype."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    verify_vectors(vectors,len(rows))
    values = pa.FixedSizeListArray.from_arrays(pa.array(vectors.reshape(-1),type=pa.float16()),DIM)
    table = pa.table({
        "page_id":pa.array([r[0] for r in rows],type=pa.int64()), "revision_id":pa.array([r[1] for r in rows],type=pa.int64()),
        "title":pa.array([r[2] for r in rows]), "input_text":pa.array([r[3] for r in rows]),
        "input_sha256":pa.array([r[4] for r in rows],type=pa.binary(32)), "embedding":values,
    }).replace_schema_metadata({b"model":MODEL.encode(),b"model_revision":REVISION.encode(),b"snapshot":SNAPSHOT.encode(),b"maximum_wordpieces":str(MAX_TOKENS).encode()})
    # Random-access row groups keep local verification and Hub downloads bounded.
    pq.write_table(table,path,compression="zstd",compression_level=1,use_dictionary=["title"],row_group_size=2048)


def inspect_block(path: Path, expected: list) -> dict:
    """Independently read the stored coordinates and check every record against input."""
    import pyarrow.parquet as pq
    table = pq.read_table(path)
    ids = table["page_id"].to_pylist()
    revs = table["revision_id"].to_pylist()
    titles = table["title"].to_pylist()
    hashes = table["input_sha256"].to_pylist()
    texts = table["input_text"].to_pylist()
    if len(ids) != len(expected) or len(set(ids)) != len(ids):
        raise ValueError("Duplicate or missing output page IDs")
    for i,row in enumerate(expected):
        if (ids[i],revs[i],titles[i],texts[i],hashes[i]) != row or hashlib.sha256(texts[i].encode()).digest() != hashes[i]:
            raise ValueError(f"Output identity mismatch at row {i}")
    values = table["embedding"].combine_chunks().values.to_numpy(zero_copy_only=False).reshape(-1,DIM)
    return dict(count=len(ids),first_id=ids[0],last_id=ids[-1],identity_sha256=identity_hash(expected),
                file_sha256=hash_file(path),max_unit_norm_error=verify_vectors(values,len(ids)))


def read_preview(path: Path):
    """The catalog is immutable input for its preview split, including every region."""
    items = json.loads(path.read_text(encoding="utf-8"))["articles"]
    for row in sorted(items,key=lambda r:int(r["id"])):
        yield embedding_input(row["id"],row["rev"],row["title"],row.get("lead",""))


def preview_cache(path: Path) -> dict:
    """Reuse a preview row only when the page, revision and encoded text match."""
    import pyarrow.parquet as pq
    if not path.exists():
        return {}
    table=pq.read_table(path,columns=["page_id","revision_id","input_sha256","embedding"])
    vectors=table["embedding"].combine_chunks().values.to_numpy(zero_copy_only=False).reshape(-1,DIM)
    verify_vectors(vectors,len(table))
    return dict(zip(zip(table["page_id"].to_pylist(),table["revision_id"].to_pylist(),table["input_sha256"].to_pylist()),vectors))


def partition_rows(db: Path):
    """Use the plain wikitext-derived lead in the authoritative completed XML shard."""
    with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
        for pid,revision,title,lead,sensitive in conn.execute("SELECT id,rev,title,lead,sensitive FROM source ORDER BY id"):
            yield embedding_input(pid,revision,title,lead,bool(sensitive))


def emit(root: Path, event: str, **fields) -> None:
    line=json.dumps(dict(at=timestamp(),event=event,**fields),separators=(",",":"))
    log=root/"logs"/"embeddings.jsonl"
    log.parent.mkdir(parents=True,exist_ok=True)
    with log.open("a",encoding="utf-8") as handle:
        handle.write(line+"\n")
    print(line,flush=True)


def process_source(root: Path, release: Path, encoder: Encoder, split: str, name: str, rows, cache: dict, source_count: int, source_hash: str | None) -> dict:
    """Publish checked blocks transactionally, then certify the complete source partition."""
    directory=release/split
    progress=release/"manifests"/split
    directory.mkdir(parents=True,exist_ok=True)
    progress.mkdir(parents=True,exist_ok=True)
    ids=hashlib.sha256()
    files=[]
    total=0
    previous=0
    iterator=iter(rows)
    for index in itertools.count():
        block=list(itertools.islice(iterator,SHARD_ROWS))
        if not block:
            break
        for r in block:
            if r[0]<=previous:
                raise ValueError(f"Unsorted or duplicate page ID in {name}")
            previous=r[0]
            ids.update(str(r[0]).encode("ascii")+b"\n")
        basename=f"{name}-{index:04d}"
        path=directory/(basename+".parquet")
        mark=progress/(basename+".json")
        doc=json.loads(mark.read_text()) if mark.exists() else {}
        if doc.get("identity_sha256")==identity_hash(block) and path.is_file() and hash_file(path)==doc["file_sha256"]:
            files.append(doc)
            total+=len(block)
            continue
        start=time.monotonic()
        vectors=np.empty((len(block),DIM),np.float16)
        need=[]
        for i,row in enumerate(block):
            existing=cache.get((row[0],row[1],row[4]))
            if existing is None:
                need.append(i)
            else:
                vectors[i]=existing
        # Tokenization and GPU batches cover at most 2,048 articles at a time.
        for pos in range(0,len(need),2048):
            selected=need[pos:pos+2048]
            vectors[selected]=encoder.encode([block[i][3] for i in selected])
        tmp=path.with_suffix(".building")
        write_block(tmp,block,vectors)
        doc=inspect_block(tmp,block)
        os.replace(tmp,path)
        seconds=round(time.monotonic()-start,3)
        doc.update(file=f"{split}/{path.name}",reused=len(block)-len(need),seconds=seconds)
        atomic_json(mark,doc)
        files.append(doc)
        total+=len(block)
        emit(root,"embedding_shard",split=split,source=name,count=len(block),source_total=total,rows_per_second=round(len(block)/max(seconds,.001),2))
    if total!=source_count or (source_hash and ids.hexdigest()!=source_hash):
        raise ValueError(f"Source and output ID counts/digests disagree for {name}")
    manifest=dict(source=name,count=total,source_id_sha256=ids.hexdigest(),runtime=encoder.identity,files=files)
    atomic_json(progress/(name+".source.json"),manifest)
    return manifest


def publish_manifest(release: Path, full_sources: int, encoder: Encoder) -> None:
    """Keep preview and bulk as distinct splits; totals count canonical full rows once."""
    groups={}
    for split in ("preview","articles"):
        infos=[json.loads(p.read_text()) for p in sorted((release/"manifests"/split).glob("*.source.json"))]
        previous=0
        for source in infos:
            for block in source["files"]:
                if block["first_id"] <= previous:
                    raise ValueError(f"Overlapping page ID ranges across {split} blocks")
                previous=block["last_id"]
        groups[split]=dict(count=sum(m["count"] for m in infos),sources=len(infos),source_files=[m["source"] for m in infos])
    output=dict(snapshot=SNAPSHOT,model=MODEL,model_revision=REVISION,model_onnx_sha256=MODEL_SHA,tokenizer_sha256=TOKENIZER_SHA,
                dimension=DIM,vector_dtype="float16",maximum_wordpieces=MAX_TOKENS,created=timestamp(),
                normalized=True,pooling="attention-mask mean, then L2",runtime=encoder.identity,splits=groups,
                expected_article_partitions=full_sources,full_complete=full_sources>0 and groups["articles"]["sources"]==full_sources)
    atomic_json(release/"embeddings-manifest.json",output)


def run(args) -> None:
    root=args.root.resolve()
    release=args.release or root/"embeddings-release"
    release.mkdir(parents=True,exist_ok=True)
    encoder=Encoder(args.model_dir or root/"embedding-tools"/"minilm",args.device,args.batch)
    audit=encoder.reference_check()
    validation="model-validation.json" if args.phase=="preview" else "model-validation-articles.json"
    atomic_json(release/validation,dict(model=MODEL,revision=REVISION,runtime=encoder.identity,**audit))
    emit(root,"embedding_model_validated",**encoder.identity,**audit)
    inventory=json.loads((root/"sources.json").read_text()) if (root/"sources.json").exists() else {"files":[]}
    expected=sum(f["kind"]=="xml" for f in inventory["files"])
    if args.phase=="preview":
        catalog=list(read_preview(args.catalog))
        process_source(root,release,encoder,"preview","catalog",catalog,{},len(catalog),None)
        publish_manifest(release,expected,encoder)
        return
    if not expected:
        raise ValueError("Full embeddings require the pinned source inventory")
    cache=preview_cache(release/"preview"/"catalog-0000.parquet")
    processed=set()
    while True:
        for stamp in sorted((root/"stage"/"xml").glob("part-*.json")):
            if stamp.stem in processed:
                continue
            meta=json.loads(stamp.read_text())
            db=stamp.with_suffix(".sqlite")
            process_source(root,release,encoder,"articles",stamp.stem,partition_rows(db),cache,meta["articles"],meta["source_id_sha256"])
            processed.add(stamp.stem)
            publish_manifest(release,expected,encoder)
        if len(processed)==expected or not args.watch:
            publish_manifest(release,expected,encoder)
            return
        time.sleep(30)


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=["preview","articles"])
    parser.add_argument("--root",type=Path,default=DEFAULT_ROOT)
    parser.add_argument("--release",type=Path)
    parser.add_argument("--catalog",type=Path,default=REPO/"public"/"data"/"catalog.json")
    parser.add_argument("--model-dir",type=Path)
    parser.add_argument("--device",choices=["dml","cuda","cpu"],default="dml" if os.name=="nt" else "cpu")
    parser.add_argument("--batch",type=int,default=128)
    parser.add_argument("--watch",action="store_true")
    args=parser.parse_args()
    if args.batch<1:
        parser.error("Batch size must be positive")
    run(args)


if __name__=="__main__":
    main()
