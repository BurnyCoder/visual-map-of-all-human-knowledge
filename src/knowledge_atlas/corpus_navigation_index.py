"""Measure an optional partial index on a private copy of one audited SQL partition.

The control and candidate use the same case-sensitive prefix predicate. Both
orders alternate on one warmed workspace image. These exploratory timings
cover the query and materialization of matching page/revision pairs. Acquisition,
durable bulk-disk writes and transfer are outside the measured intervals.
"""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time

if __package__ in (None, ""):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus_fetch import atomic_json, now
from knowledge_atlas.corpus_navigation_exact import PREFIX, emitted_set, pair_hash

# SQLite permits deterministic literal predicates in partial indexes and uses
# matching query terms to establish implication. https://www.sqlite.org/partialindex.html
PREDICATE = f"substr(why,1,{len(PREFIX)})='{PREFIX}'"
INDEX = "atlas_navigation_pairs"
QUERIES = {"table_scan": f"SELECT id,rev FROM articles NOT INDEXED WHERE {PREDICATE}",
           "partial_index": f"SELECT id,rev FROM articles WHERE {PREDICATE}"}


def benchmark(source: Path, receipt: dict, scratch: Path, *, reserve_bytes: int = 4*1024**3) -> dict:
    """Compare complete page/revision sets before and after a rolled-back mutation."""
    if source.name != receipt["file"] or receipt.get("source_audit_pass") is not True:
        raise ValueError("Benchmark input lacks an audited partition identity")
    scratch.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(scratch).free < reserve_bytes + 2*source.stat().st_size:
        raise OSError("Insufficient workspace reserve for private index benchmark")
    runs = []
    with tempfile.TemporaryDirectory(dir=scratch,prefix="index-trial-") as directory:
        target = Path(directory)/source.name
        shutil.copyfile(source,target)
        with target.open("rb") as handle:
            if hashlib.file_digest(handle,"sha256").hexdigest() != receipt["sha256"]:
                raise ValueError("Private copy differs from its audited input hash")
        with closing(sqlite3.connect(target)) as db:
            if db.execute("SELECT count(*) FROM articles").fetchone()[0] != receipt["articles"]:
                raise ValueError("Private copy differs from its audited article count")
            original = emitted_set(db)
            page_size = db.execute("PRAGMA page_size").fetchone()[0]
            pages_before = db.execute("PRAGMA page_count").fetchone()[0]
            start = time.perf_counter()
            db.execute(f"CREATE INDEX {INDEX} ON articles(id,rev) WHERE {PREDICATE}")
            db.commit()
            build_seconds = time.perf_counter()-start
            pages_after = db.execute("PRAGMA page_count").fetchone()[0]
            # EXPLAIN is recorded for inspection. Its prose can change by SQLite release.
            # https://www.sqlite.org/eqp.html and https://www.sqlite.org/lang_indexedby.html
            plans = {name:[row[3] for row in db.execute("EXPLAIN QUERY PLAN "+query)] for name,query in QUERIES.items()}
            for order in (("table_scan","partial_index"),("partial_index","table_scan"))*2:
                for name in order:
                    start = time.perf_counter()
                    pairs = set(db.execute(QUERIES[name]))
                    elapsed = time.perf_counter()-start
                    if pairs != original:
                        raise ValueError(f"{name} changed the complete emitted membership")
                    runs.append(dict(method=name,seconds=elapsed))
            # The intervention exercises genuine SQLite index maintenance and rollback.
            # https://www.sqlite.org/lang_savepoint.html
            candidate = db.execute(f"SELECT id,rev FROM articles WHERE NOT ({PREDICATE}) ORDER BY id LIMIT 1").fetchone()
            if candidate is None:
                raise ValueError("Source has no unflagged row for the intervention")
            db.execute("SAVEPOINT marker_trial")
            db.execute("UPDATE articles SET why=? || why WHERE id=? AND rev=?",(PREFIX+" ",*candidate))
            if any(set(db.execute(query)) != original | {candidate} for query in QUERIES.values()):
                raise ValueError("Temporary marker and partial index disagree")
            db.execute("ROLLBACK TO marker_trial")
            db.execute("RELEASE marker_trial")
            if set(db.execute(QUERIES["partial_index"])) != original:
                raise ValueError("Rollback failed to restore original membership")
    return dict(at=now(),sqlite_version=sqlite3.sqlite_version,source=receipt,scope=__doc__.strip(),
                predicate=PREDICATE,plans=plans,added_bytes=(pages_after-pages_before)*page_size,
                construction_seconds=build_seconds,pairs=len(original),pair_sha256=pair_hash(original),
                temporary_update_and_rollback_verified=True,runs=runs)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("--receipt",required=True,type=Path)
    parser.add_argument("--scratch",type=Path,default=Path("tmp/navigation-index-benchmark"))
    parser.add_argument("--output",type=Path,default=Path("results/navigation-index-benchmark.json"))
    args=parser.parse_args()
    result=benchmark(args.source,json.loads(args.receipt.read_bytes()),args.scratch)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    atomic_json(args.output,result)
    print(json.dumps(result),flush=True)
