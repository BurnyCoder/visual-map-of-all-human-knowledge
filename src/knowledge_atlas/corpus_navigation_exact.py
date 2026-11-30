"""Certify the full set of navigation page/revision pairs in every released partition.

The frozen rule is the XML flag or exact revision membership in the publisher's
`All disambiguation pages` category. Earlier certified additions to the XML flag
are a subset of that same category, so they preserve this union. The real SQL
output supplies the separately measured emitted set.
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing, contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus import part_name, part_number, result_dir, source_provenance, stage_dir
from knowledge_atlas.corpus_census import REVISION_FLAG, verified_navigation_stream
from knowledge_atlas.corpus_fetch import DEFAULT_ROOT, atomic_json, now
from knowledge_atlas.corpus_navigation import PAIR, TAG, collect
from knowledge_atlas.corpus_navigation_sql import EMITTED_QUERY, INDEX, PREFIX, emitted_set

PAIR_FORMAT = "Ascending page ID, ASCII decimal page ID, TAB, decimal revision ID, LF after every pair."


def pair_hash(pairs) -> str:
    return hashlib.sha256("".join(f"{pid}\t{rev}\n" for pid, rev in sorted(pairs)).encode("ascii")).hexdigest()


def record(root: Path, event: str, **fields) -> None:
    message = json.dumps(dict(at=now(), event=event, **fields), separators=(",", ":"))
    with (root / "logs/corpus-navigation-exact.jsonl").open("a", encoding="utf-8") as report:
        report.write(message + "\n")
    print(message, flush=True)


def category_catalog(root: Path, workers: int) -> tuple[dict, dict]:
    """Read every complete category cache and bind each hash to its verified search input."""
    ledger = json.loads((result_dir(root) / "source-manifest.json").read_text(encoding="utf-8"))
    search = sorted((r for r in ledger["inputs"] if r["kind"] == "cirrus"), key=lambda r: r["file"])
    bounds = sorted(part_number(r["file"]) for r in ledger["inputs"] if r["kind"] == "xml")
    if not bounds or not search or len({r["file"] for r in search}) != len(search) or len(set(bounds)) != len(bounds):
        raise ValueError("Incomplete or duplicate source inventory")
    navigation = stage_dir(root) / "navigation"
    navigation.mkdir(parents=True, exist_ok=True)
    by_number = {number: set() for number in bounds}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {}
        for item in search:
            name = item["file"]
            raw = root / "raw/cirrus" / name
            acquisition = json.loads(raw.with_suffix(raw.suffix + ".sha256.json").read_text(encoding="utf-8"))
            if acquisition["sha256"] != item["sha256"] or acquisition["bytes"] != item["bytes"]:
                raise ValueError(f"Search acquisition receipt mismatch: {name}")
            if not (navigation / (name + ".ids")).is_file():
                pending[pool.submit(collect, raw, navigation)] = name
        for task in as_completed(pending):
            task.result()
            record(root, "category_cache_completed", source=pending[task])
    records = []
    for source in search:
        cache = (navigation / (source["file"] + ".ids")).read_bytes()
        if len(cache) % PAIR.size:
            raise ValueError(f"Partial page/revision pair in {source['file']}")
        for pid, rev in PAIR.iter_unpack(cache):
            bucket = bisect_right(bounds, pid) - 1
            if bucket >= 0:
                by_number[bounds[bucket]].add((pid, rev))
        records.append(dict(file=source["file"], url=source["url"], source_sha256=source["sha256"],
                            cache_sha256=hashlib.sha256(cache).hexdigest(), pairs=len(cache) // PAIR.size))
    fingerprint = hashlib.sha256(json.dumps(records, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return {"category": TAG, "inputs": records, "sha256": fingerprint}, by_number


def matching_rows(rows, candidates: set) -> tuple[set, int, int]:
    """Only publisher pairs matching the canonical XML page revision can contribute."""
    expected = set()
    xml_or_previous, publisher_matches = 0, 0
    for pid, rev, flag in rows:
        matched = (pid, rev) in candidates
        xml_or_previous += bool(flag)
        publisher_matches += matched
        if flag or matched:
            expected.add((pid, rev))
    return expected, xml_or_previous, publisher_matches


def expected_set(root: Path, source: Path, candidates: set) -> tuple[set, int, int, str]:
    compact = verified_navigation_stream(root, source)
    if compact is not None:
        return (*matching_rows(REVISION_FLAG.iter_unpack(compact), candidates), "verified_census_rows")
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=90)) as db:
        return (*matching_rows(db.execute("SELECT id,rev,disamb FROM source ORDER BY id"), candidates), "authoritative_sqlite")


def acknowledged_partition(folder: Path, target: Path, number: int, source_digest: str) -> bool:
    """Only the primary coordinator may acknowledge ownership of a finished range."""
    manifest = folder / "corpus-manifest.json"
    if target.with_suffix(".building").exists() or not manifest.is_file():
        return False
    published = json.loads(manifest.read_text(encoding="utf-8"))["parts"]
    return any(item["number"] == number and item["file"] == target.name and item.get("source_audit_pass")
               and item.get("source_id_sha256") == source_digest for item in published)


def certify_part(root: Path, number: int, candidates: set, cache_hash: str) -> dict | None:
    """Commit only exact navigation membership, then publish a resumable independent proof."""
    folder = result_dir(root)
    target = folder / part_name(number)
    part_path = target.with_suffix(".json")
    if not part_path.is_file() or not target.is_file():
        return None
    part = json.loads(part_path.read_text(encoding="utf-8"))
    if not part.get("source_audit_pass") or part["number"] != number:
        raise ValueError(f"Unverified source partition: {target.name}")
    if not acknowledged_partition(folder, target, number, part["source_id_sha256"]):
        return None
    proof_dir = folder / "navigation-exact"
    proof_dir.mkdir(exist_ok=True)
    proof_path = proof_dir / part_path.name
    status = target.stat()
    if proof_path.is_file() and part.get("navigation_exact_set_verified"):
        proof = json.loads(proof_path.read_text(encoding="utf-8"))
        keys = ("navigation_expected_count", "navigation_emitted_count", "navigation_expected_pairs_sha256", "navigation_emitted_pairs_sha256")
        if (proof["cache_set_sha256"] == cache_hash and proof["source_id_sha256"] == part["source_id_sha256"]
                and proof["database_bytes"] == status.st_size and proof["database_mtime_ns"] == status.st_mtime_ns
                and part.get("publisher_navigation_checked") and part.get("disambiguations") == proof["navigation_expected_count"]
                and all(part.get(key) == proof.get(key) for key in keys)
                and proof["navigation_expected_count"] == proof["navigation_emitted_count"]
                and proof["navigation_expected_pairs_sha256"] == proof["navigation_emitted_pairs_sha256"]):
            return proof
    started = time.perf_counter()
    expected, prior, matched, evidence = expected_set(root, stage_dir(root) / "xml" / target.name, candidates)
    source_ready = time.perf_counter()
    if not acknowledged_partition(folder, target, number, part["source_id_sha256"]):
        return None
    with closing(sqlite3.connect(target, timeout=90)) as db:
        # SQLite rolls back an interrupted update. A restart before the atomic proof
        # or stamp write re-reads the actual database and safely verifies it again.
        with db:
            db.execute("BEGIN IMMEDIATE")
            plan = [entry[3] for entry in db.execute("EXPLAIN QUERY PLAN " + EMITTED_QUERY)]
            has_index = db.execute("SELECT 1 FROM sqlite_schema WHERE type='index' AND name=?", (INDEX,)).fetchone() is not None
            opened = time.perf_counter()
            emitted = emitted_set(db)
            initial_read = time.perf_counter()
            missing = expected - emitted
            updates_done = initial_read
            if emitted - expected:
                raise ValueError(f"Unexpected navigation identity in {target.name}: {len(emitted - expected)}")
            if missing:
                db.executemany("UPDATE articles SET why = ? || why WHERE id=? AND rev=?",
                               ((PREFIX + " ", pid, rev) for pid, rev in sorted(missing)))
                updates_done = time.perf_counter()
                emitted = emitted_set(db)
            final_read = time.perf_counter()
            if expected != emitted:
                raise ValueError(f"Navigation identity mismatch in {target.name}: {len(expected - emitted)} missing")
    closed = time.perf_counter()
    status = target.stat()
    fields = dict(navigation_exact_set_verified=True, navigation_expected_count=len(expected), navigation_emitted_count=len(emitted),
                  navigation_expected_pairs_sha256=pair_hash(expected), navigation_emitted_pairs_sha256=pair_hash(emitted))
    proof = dict(part=target.name, source_id_sha256=part["source_id_sha256"], cache_set_sha256=cache_hash,
                 database_bytes=status.st_size, database_mtime_ns=status.st_mtime_ns,
                 source_flags_including_previously_matched_categories=prior, matching_publisher_pairs=matched,
                 publisher_candidate_pairs=len(candidates), source_rows_read_from=evidence, navigation_index_present=has_index,
                 sql_query_plan=plan, corrected_markers=len(missing),
                 seconds=dict(expected_source=source_ready-started, open_transaction=opened-source_ready,
                              initial_sql_read=initial_read-opened, updates=updates_done-initial_read,
                              final_readback=final_read-updates_done if missing else 0.0,
                              compare_commit_and_close=closed-final_read), **fields)
    atomic_json(proof_path, proof)
    part.update(disambiguations=len(expected), publisher_navigation_checked=True, **fields)
    atomic_json(part_path, part)
    return proof


def publish_global(root: Path, catalog: dict, by_number: dict, proofs: dict) -> bool:
    """The public readiness flag can be raised only when all official partitions compare exactly."""
    folder = result_dir(root)
    manifest = folder / "corpus-manifest.json"
    if set(proofs) != set(by_number) or not manifest.is_file():
        return False
    doc = json.loads(manifest.read_text(encoding="utf-8"))
    if not doc.get("complete") or doc["expected_parts"] != len(by_number):
        return False
    if sorted(p["number"] for p in doc["parts"]) != sorted(by_number):
        raise ValueError("The published partition directory differs from the official XML inventory")
    parts = [json.loads((folder / part_name(n)).with_suffix(".json").read_text(encoding="utf-8")) for n in sorted(by_number)]
    if not all(p.get("publisher_navigation_checked") and p.get("navigation_exact_set_verified") for p in parts):
        return False
    for part in parts:
        proof = proofs[part["number"]]
        target = folder / part["file"]
        if target.with_suffix(".building").exists():
            return False
        actual = target.stat()
        counts = (part["disambiguations"], part["navigation_expected_count"], part["navigation_emitted_count"],
                  proof["navigation_expected_count"], proof["navigation_emitted_count"])
        digests = (part["navigation_expected_pairs_sha256"], part["navigation_emitted_pairs_sha256"],
                   proof["navigation_expected_pairs_sha256"], proof["navigation_emitted_pairs_sha256"])
        if (len(set(counts)) != 1 or len(set(digests)) != 1 or proof["cache_set_sha256"] != catalog["sha256"]
                or actual.st_size != proof["database_bytes"] or actual.st_mtime_ns != proof["database_mtime_ns"]
                or part["source_id_sha256"] != proof["source_id_sha256"] or not part["source_audit_pass"]):
            raise ValueError(f"Final partition differs from its exact navigation proof: {part['file']}")
    audit_name = "navigation-exact-manifest.json"
    existing_path = folder / audit_name
    content = dict(snapshot=doc["snapshot"], exact_set_verified=True, pair_digest_format=PAIR_FORMAT,
                   category_sources=catalog, partitions=[proofs[n] for n in sorted(proofs)],
                   flagged_articles=sum(p["navigation_expected_count"] for p in parts))
    if doc.get("navigation_exact_set_verified") and doc.get("publisher_navigation_checked") and existing_path.is_file():
        existing = json.loads(existing_path.read_bytes())
        if (doc.get("navigation_exact_audit") == audit_name and doc.get("parts") == parts
                and doc.get("navigation_exact_verified_at") and doc.get("source_provenance") == "source-manifest.json"
                and existing == dict(content, checked_utc=doc["navigation_exact_verified_at"])):
            return True
    audit = dict(content, checked_utc=now())
    atomic_json(folder / audit_name, audit)
    doc.update(parts=parts, publisher_navigation_checked=True, navigation_exact_set_verified=True, navigation_exact_verified_at=audit["checked_utc"],
               navigation_exact_audit=audit_name, source_provenance="source-manifest.json")
    atomic_json(manifest, doc)
    return True


@contextmanager
def verification_owner(root: Path):
    """Serialize the source coordinator and watcher, including after an abrupt exit.

    SQLite releases an unfinished transaction when the process closes. Waiting
    readers do not touch canonical databases until they acquire ownership.
    https://www.sqlite.org/lockingv3.html
    """
    stage = stage_dir(root)
    stage.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(stage / "navigation-verifier.sqlite", timeout=30)) as lock:
        while True:
            try:
                lock.execute("BEGIN IMMEDIATE")
                break
            except sqlite3.OperationalError as error:
                if error.sqlite_errorcode not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise
        yield


def verify(root: Path, workers: int = 2, watch: bool = False) -> bool:
    """Both entry points share one crash-released lease for all SQL and proof writes."""
    with verification_owner(root):
        return _verify_owned(root, workers, watch)


def _verify_owned(root: Path, workers: int, watch: bool) -> bool:
    """Certify acknowledged partitions and publish the final complete edition."""
    (root / "logs").mkdir(parents=True, exist_ok=True)
    if not (result_dir(root) / "source-manifest.json").is_file():
        source_provenance(root)
    catalog, by_number = category_catalog(root, workers)
    record(root, "all_category_caches_checked", sources=len(catalog["inputs"]), cache_set_sha256=catalog["sha256"])
    proofs = {}
    while True:
        for number, candidates in by_number.items():
            if number in proofs:
                continue
            started = time.perf_counter()
            proof = certify_part(root, number, candidates, catalog["sha256"])
            if proof:
                proofs[number] = proof
                record(root, "partition_exactly_verified", part=proof["part"], pairs=proof["navigation_expected_count"],
                       sha256=proof["navigation_expected_pairs_sha256"], elapsed_seconds=time.perf_counter()-started,
                       navigation_index_present=proof.get("navigation_index_present"))
        if publish_global(root, catalog, by_number, proofs):
            record(root, "edition_exactly_verified", parts=len(proofs), sources=len(catalog["inputs"]))
            return True
        if not watch:
            return False
        time.sleep(15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--workers", type=int, default=2, help="Concurrent reads of missing category caches")
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    if not verify(args.root, args.workers, args.watch):
        raise SystemExit("Awaiting completed canonical partitions")
