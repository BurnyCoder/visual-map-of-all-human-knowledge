"""Verify disambiguation labels against the search snapshot's editorial category.

Specialized navigation templates have many local names. English Wikipedia's
Disambiguator system groups the resulting pages into "All disambiguation pages".
A match only enriches the precise page and revision carrying that category.
https://en.wikipedia.org/wiki/Category:All_disambiguation_pages
"""

from __future__ import annotations

import argparse
import bz2
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import struct
import sys
import time

if __package__ in (None,""):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus import part_name, part_number, result_dir, stage_dir, source_provenance
from knowledge_atlas.corpus_fetch import DEFAULT_ROOT, atomic_json, now


TAG="All disambiguation pages"
PAIR=struct.Struct(">QQ")


def write_category_pairs(stream, target, name: str) -> None:
    """Use the same publisher-category projection for archived and verified HTTP streams."""
    while action:=stream.readline():
        if not action.strip():
            continue
        line=stream.readline()
        if not line:
            raise ValueError(f"Incomplete search record in {name}")
        if b'"All disambiguation pages"' not in line:
            continue
        row=json.loads(line)
        if row.get("namespace")==0 and row.get("page_type")!="redirect" and TAG in row.get("category",[]):
            target.write(PAIR.pack(int(row["page_id"]),int(row["version"])))


def collect(path: Path, directory: Path) -> Path:
    """Keep publisher (page ID, revision ID) pairs; skip parsing other large JSON rows."""
    directory.mkdir(parents=True,exist_ok=True)
    output=directory/(path.name+".ids")
    if output.exists():
        return output
    temp=output.with_suffix(f".{os.getpid()}.building")
    with bz2.open(path,"rb") as stream, temp.open("wb") as target:
        write_category_pairs(stream,target,path.name)
    os.replace(temp,output)
    return output


def annotate_partial(db_file: Path, records: list[tuple[int,int]]) -> int:
    """Update private stage metadata, preserving source IDs, titles, text, and ordering."""
    with closing(sqlite3.connect(db_file,timeout=90)) as conn:
        conn.executemany("UPDATE source SET disamb=1 WHERE id=? AND rev=? AND disamb=0",records)
        changed=conn.total_changes
        conn.commit()
    return changed


def certify_part(root: Path, number: int) -> bool:
    """Publish a checked per-part stamp after the last late category correction."""
    dest=result_dir(root)/part_name(number)
    stamp=dest.with_suffix(".json")
    if not stamp.is_file():
        return False
    part=json.loads(stamp.read_text())
    if part.get("publisher_navigation_checked"):
        return True
    state=stage_dir(root)/"navigation"/"applied.json"
    if not state.is_file():
        return False
    seen=set(json.loads(state.read_text()))
    inputs=json.loads((root/"sources.json").read_text())["files"]
    if not all(f"{r['name']}/{number}" in seen for r in inputs if r["kind"]=="cirrus"):
        return False
    source=stage_dir(root)/"xml"/dest.name
    with closing(sqlite3.connect(dest,timeout=90)) as conn:
        conn.execute("ATTACH DATABASE ? AS raw",(str(source),))
        conn.execute("""UPDATE articles SET why='Disambiguation page. '||why
                        WHERE why NOT LIKE 'Disambiguation page.%'
                        AND id IN (SELECT id FROM raw.source WHERE disamb=1)""")
        count=conn.execute("SELECT count(*) FROM raw.source WHERE disamb=1").fetchone()[0]
        conn.commit()
    part.update(disambiguations=count,publisher_navigation_checked=True)
    atomic_json(stamp,part)
    return True


def certify(root: Path) -> bool:
    """Refresh the global manifest from the immutable, checked per-part records."""
    manifest=result_dir(root)/"corpus-manifest.json"
    if not manifest.exists():
        return False
    doc=json.loads(manifest.read_text())
    if not doc.get("complete"):
        return False
    parts=[json.loads((result_dir(root)/p["file"]).with_suffix(".json").read_text()) for p in doc["parts"]]
    if not all(p.get("publisher_navigation_checked") for p in parts):
        return False
    source_provenance(root)
    doc.update(publisher_navigation_checked=True,parts=parts,source_provenance="source-manifest.json")
    atomic_json(manifest,doc)
    return True


def run(root: Path, workers: int, interval: int, watch: bool) -> None:
    from bisect import bisect_right
    directory=stage_dir(root)/"navigation"
    directory.mkdir(parents=True,exist_ok=True)
    state_file=directory/"applied.json"
    done=set(json.loads(state_file.read_text()) if state_file.exists() else [])
    docs=json.loads((root/"sources.json").read_text())["files"]
    bounds=sorted(part_number(r["name"]) for r in docs if r["kind"]=="xml")
    cirrus=[r["name"] for r in docs if r["kind"]=="cirrus"]
    def broadcast(event,**fields):
        line=json.dumps(dict(at=now(),event=event,**fields),separators=(",",":"))
        with (root/"logs"/"corpus-navigation.jsonl").open("a",encoding="utf-8") as fp:
            fp.write(line+"\n")
        print(line,flush=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        while True:
            valid=[name for name in cirrus if (root/"raw"/"cirrus"/(name+".sha256.json")).exists()]
            jobs={pool.submit(collect,root/"raw"/"cirrus"/n,directory):n for n in valid if not (directory/(n+".ids")).exists()}
            for job in as_completed(jobs):
                output=job.result()
                broadcast("verified_input_navigation",file=jobs[job],marked=output.stat().st_size//PAIR.size)
            staged={n for n in bounds if (stage_dir(root)/"xml"/part_name(n)).with_suffix(".json").exists()}
            for name in valid:
                missing={n for n in staged if f"{name}/{n}" not in done}
                if not missing:
                    continue
                groups={n:[] for n in missing}
                for pid,rev in PAIR.iter_unpack((directory/(name+".ids")).read_bytes()):
                    i=bisect_right(bounds,pid)-1
                    if i>=0 and bounds[i] in groups:
                        groups[bounds[i]].append((pid,rev))
                changed=0
                for n,pairs in groups.items():
                    changed+=annotate_partial(stage_dir(root)/"xml"/part_name(n),pairs)
                    done.add(f"{name}/{n}")
                atomic_json(state_file,sorted(done))
                if changed:
                    broadcast("navigation_recovered",file=name,newly_recognized=changed)
            for n in staged:
                if all(f"{name}/{n}" in done for name in cirrus):
                    certify_part(root,n)
            if len(done)==len(bounds)*len(cirrus) and certify(root):
                broadcast("navigation_certified",partitions=len(bounds),source_files=len(cirrus))
                return
            if not watch:
                return
            time.sleep(interval)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=DEFAULT_ROOT)
    parser.add_argument("--watch",action="store_true")
    parser.add_argument("--workers",type=int,default=2)
    args=parser.parse_args()
    run(args.root,args.workers,30,args.watch)
