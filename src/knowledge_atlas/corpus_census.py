"""Independently replay the source census from the verified Wikipedia XML staging tables.

The parser records an ID digest while walking the publisher's XML. This check
recomputes each digest and both row counts from SQLite, then verifies each ID
range against the publisher's disjoint filename bounds.
"""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import struct
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus import part_name, part_number, result_dir, stage_dir
from knowledge_atlas.corpus_fetch import DEFAULT_ROOT, atomic_json, now

MAX_RAM_FILE = 512 * 1024**2
BLOCK_BYTES = 4 * 1024**2
REVISION_FLAG = struct.Struct(">QQB")


def read_ids(db: sqlite3.Connection, navigation_output=None) -> tuple[int, int | None, int | None, str]:
    """Keyset batches release the read cursor between concurrent editorial-flag updates."""
    digest = hashlib.sha256()
    count, first, last = 0, None, -1
    columns = "id,rev,disamb" if navigation_output is not None else "id"
    while True:
        rows = db.execute(f"SELECT {columns} FROM source WHERE id > ? ORDER BY id LIMIT 32768", (last,)).fetchall()
        if not rows:
            return count, first, last if count else None, digest.hexdigest()
        if first is None:
            first = rows[0][0]
        last = rows[-1][0]
        count += len(rows)
        digest.update("".join(f"{row[0]}\n" for row in rows).encode("ascii"))
        if navigation_output is not None:
            navigation_output.write(b"".join(REVISION_FLAG.pack(pid, rev, flag) for pid, rev, flag in rows))


def measure_database(database: Path, *, navigation_temp: Path | None = None) -> dict:
    """Read one bounded file sequentially, then run the identical census queries in RAM.

    A shared SQLite read transaction prevents changes to the main file in rollback
    journal modes. A WAL or unsupported mode uses SQLite's native backup API.
    https://www.sqlite.org/lockingv3.html and https://www.sqlite.org/backup.html
    """
    started = time.perf_counter()
    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=90)) as disk, closing(sqlite3.connect(":memory:")) as memory:
        disk.execute("BEGIN")
        disk.execute("SELECT rootpage FROM sqlite_schema LIMIT 1").fetchone()
        size = database.stat().st_size
        journal = disk.execute("PRAGMA journal_mode").fetchone()[0]
        source_hash = None
        if size > MAX_RAM_FILE or not hasattr(memory, "deserialize"):
            mode, view = "direct_sqlite", disk
        elif journal in {"delete", "truncate", "persist"}:
            mode, view = "sequential_ram", memory
            image = bytearray(size)
            position = 0
            with database.open("rb", buffering=0) as source:
                while position < size:
                    got = source.readinto(memoryview(image)[position:position + BLOCK_BYTES])
                    if not got:
                        raise EOFError(f"Incomplete locked SQLite image: {database.name}")
                    position += got
            disk.rollback()
            source_hash = hashlib.sha256(image).hexdigest()
            memory.deserialize(image)
            del image
        else:
            mode, view = "sqlite_backup_ram", memory
            disk.backup(memory, pages=4096)
            disk.rollback()
        ready = time.perf_counter()
        columns = {row[1] for row in view.execute("PRAGMA table_info(source)")}
        compact = {}
        if navigation_temp is not None and {"id", "rev", "disamb"} <= columns:
            with navigation_temp.open("wb") as stream:
                count, first, last, digest = read_ids(view, stream)
            with navigation_temp.open("rb") as stream:
                compact = {"navigation_stream_sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
                           "navigation_stream_bytes": navigation_temp.stat().st_size,
                           "source_sqlite_file_id": [database.stat().st_dev, database.stat().st_ino]}
        else:
            count, first, last, digest = read_ids(view)
        aliases = view.execute("SELECT COUNT(*) FROM redirects").fetchone()[0]
    return {"canonical_ids": count, "redirects": aliases, "observed_canonical_range_inclusive": [first, last],
            "staged_sql_id_sha256": digest, "source_sqlite_sha256": source_hash, "source_sqlite_bytes": size,
            "io_mode": mode, "prepare_seconds": ready - started, "sql_seconds": time.perf_counter() - ready, **compact}


def verified_navigation_stream(root: Path, source: Path) -> bytes | None:
    """Accept only a compact stream bound to the intact XML identity and exact SQLite image."""
    checkpoints = stage_dir(root) / "census"
    try:
        check = json.loads((checkpoints / source.with_suffix(".json").name).read_text(encoding="utf-8"))
        raw = json.loads(source.with_suffix(".json").read_text(encoding="utf-8"))
        ledger = json.loads((result_dir(root) / "source-manifest.json").read_text(encoding="utf-8"))
        xml = next(r for r in ledger["inputs"] if r["kind"] == "xml" and r["file"] == raw["input"])
        identity, measured, stat = check["identity"], check["measurement"], source.stat()
        if (identity["file"] != raw["input"] or identity["publisher_sha256"] != xml["publisher_sha256"]
                or xml["sha256"] != xml["publisher_sha256"] or identity["source_id_sha256"] != raw["source_id_sha256"]
                or measured["staged_sql_id_sha256"] != raw["source_id_sha256"] or measured["canonical_ids"] != raw["articles"]
                or identity["sqlite_bytes"] != stat.st_size or identity["sqlite_mtime_ns"] != stat.st_mtime_ns
                or measured["source_sqlite_file_id"] != [stat.st_dev, stat.st_ino]
                or measured["navigation_stream_bytes"] != raw["articles"] * REVISION_FLAG.size
                or not measured["source_sqlite_sha256"]):
            return None
        data = (checkpoints / source.with_suffix(".revision-flags").name).read_bytes()
        if len(data) == measured["navigation_stream_bytes"] and hashlib.sha256(data).hexdigest() == measured["navigation_stream_sha256"]:
            return data
    except (OSError, KeyError, TypeError, ValueError, StopIteration):
        # The verifier can always fall back to the authoritative XML-staged SQL rows.
        pass
    return None


def source_fingerprint(item: dict, source: dict, stat: os.stat_result) -> dict:
    return dict(file=item["file"], publisher_sha256=item["publisher_sha256"], source_id_sha256=source["source_id_sha256"],
                sqlite_bytes=stat.st_size, sqlite_mtime_ns=stat.st_mtime_ns)


def validate_measurement(name: str, source: dict, measured: dict) -> None:
    count, aliases, digest = measured["canonical_ids"], measured["redirects"], measured["staged_sql_id_sha256"]
    if source["input"] != name or (count, aliases, digest) != (source["articles"], source["redirects"], source["source_id_sha256"]):
        raise ValueError(f"Staged SQL identity differs from authoritative XML enumeration: {name}")
    if count + aliases != source["namespace_zero"] or source["future_revisions"]:
        raise ValueError(f"XML eligibility or revision cutoff discrepancy: {name}")


def checkpoint_verified_copy(root: Path, number: int, copied_sqlite: Path, source_stat: os.stat_result, source_hash: str) -> dict | None:
    """Use a verified workspace snapshot without copying its source from the bulk disk again.

    The caller supplies the original file's stat captured before SQLite-consistent
    copying and the verified hash of the complete copy. A live WAL leaves this
    range to the authoritative direct-census path.
    """
    original = stage_dir(root) / "xml" / part_name(number)
    def same_source():
        current = original.stat()
        return (current.st_dev,current.st_ino,current.st_size,current.st_mtime_ns) == (source_stat.st_dev,source_stat.st_ino,source_stat.st_size,source_stat.st_mtime_ns)
    if not same_source():
        raise ValueError(f"Authoritative SQLite file changed before workspace census: {original.name}")
    if original.with_name(original.name+"-wal").exists():
        return None
    ledger = json.loads((result_dir(root)/"source-manifest.json").read_text(encoding="utf-8"))
    source = json.loads(original.with_suffix(".json").read_text(encoding="utf-8"))
    item = next(r for r in ledger["inputs"] if r["kind"]=="xml" and r["file"]==source["input"])
    bounds = re.search(r"-p(\d+)p(\d+)\.xml\.bz2$",item["file"])
    if not bounds or int(bounds.group(1))!=number or item["sha256"]!=item["publisher_sha256"]:
        raise ValueError(f"Invalid publisher evidence: {source['input']}")
    if copied_sqlite.stat().st_size!=source_stat.st_size or not re.fullmatch(r"[0-9a-f]{64}",source_hash):
        raise ValueError(f"Invalid workspace snapshot signature: {original.name}")
    directory = stage_dir(root)/"census"
    directory.mkdir(parents=True,exist_ok=True)
    checkpoint = directory/original.with_suffix(".json").name
    identity = source_fingerprint(item,source,source_stat)
    prior_measurement = None
    if checkpoint.is_file():
        old = json.loads(checkpoint.read_text(encoding="utf-8"))
        if old.get("identity")==identity and old.get("measurement",{}).get("source_sqlite_sha256")==source_hash:
            prior_measurement = old["measurement"]
            if prior_measurement.get("navigation_stream_sha256"):
                return prior_measurement
    temp = checkpoint.with_suffix(f".workspace-{os.getpid()}.building")
    try:
        measured = measure_database(copied_sqlite,navigation_temp=temp)
        if measured["source_sqlite_sha256"] is None:
            with copied_sqlite.open("rb") as stream:
                measured["source_sqlite_sha256"] = hashlib.file_digest(stream,"sha256").hexdigest()
        if measured["source_sqlite_sha256"]!=source_hash or not same_source():
            raise ValueError(f"Workspace snapshot differs from verified source identity: {original.name}")
        validate_measurement(item["file"],source,measured)
        first,last = measured["observed_canonical_range_inclusive"]
        if measured["canonical_ids"] and not (number<=first<=last<=int(bounds.group(2))):
            raise ValueError(f"Workspace IDs exceed publisher range: {original.name}")
        measured.update(io_mode="verified_workspace_snapshot",source_sqlite_file_id=[source_stat.st_dev,source_stat.st_ino])
        if measured.get("navigation_stream_sha256"):
            # A pre-stream census already proves the IDs. Add only the three
            # new stream fields from the verified SSD copy and retain its timings.
            if prior_measurement is not None:
                stream_fields = ("navigation_stream_sha256", "navigation_stream_bytes", "source_sqlite_file_id")
                measured = dict(prior_measurement, **{key: measured[key] for key in stream_fields},
                                navigation_stream_io_mode="verified_workspace_snapshot")
            os.replace(temp,checkpoint.with_suffix(".revision-flags"))
        atomic_json(checkpoint,{"identity":identity,"measurement":measured})
        return measured
    finally:
        temp.unlink(missing_ok=True)


def census(root: Path, *, refresh: bool = False, progress: bool = False) -> dict:
    """Reconcile source-ordered XML identity, SQLite identity and publisher ranges."""
    ledger_path = result_dir(root) / "source-manifest.json"
    ledger_bytes = ledger_path.read_bytes()
    ledger = json.loads(ledger_bytes)
    inputs = sorted((r for r in ledger["inputs"] if r["kind"] == "xml"), key=lambda r: part_number(r["file"]))
    if not inputs:
        raise ValueError("The source ledger has no XML inputs")
    checkpoints = stage_dir(root) / "census"
    checkpoints.mkdir(parents=True, exist_ok=True)
    if progress:
        (root / "logs").mkdir(exist_ok=True)
    parts = []
    previous_bound, previous_id = -1, -1
    for item in inputs:
        name = item["file"]
        match = re.search(r"-p(\d+)p(\d+)\.xml\.bz2$", name)
        if not match or item["sha256"] != item["publisher_sha256"]:
            raise ValueError(f"Invalid XML source evidence: {name}")
        low, high = map(int, match.groups())
        if low <= previous_bound or high < low:
            raise ValueError(f"Overlapping publisher ranges: {name}")
        database = stage_dir(root) / "xml" / part_name(low)
        source = json.loads(database.with_suffix(".json").read_text(encoding="utf-8"))
        file_stat = database.stat()
        checkpoint = checkpoints / database.with_suffix(".json").name
        fingerprint = source_fingerprint(item,source,file_stat)
        previous = json.loads(checkpoint.read_text(encoding="utf-8")) if checkpoint.exists() and not refresh else {}
        checked = previous.get("measurement") if previous.get("identity") == fingerprint else None
        fresh_stream = checkpoint.with_suffix(f".{os.getpid()}.building")
        freshly_measured = checked is None
        if freshly_measured:
            checked = measure_database(database, navigation_temp=fresh_stream)
        count, aliases, digest = checked["canonical_ids"], checked["redirects"], checked["staged_sql_id_sha256"]
        first, last = checked["observed_canonical_range_inclusive"]
        validate_measurement(name,source,checked)
        if count and not (previous_id < first and low <= first <= last <= high):
            raise ValueError(f"Observed IDs overlap or exceed the publisher range: {name}")
        previous_bound = high
        if count:
            previous_id = last
        if freshly_measured and checked.get("navigation_stream_sha256") and fresh_stream.is_file():
            os.replace(fresh_stream, checkpoint.with_suffix(".revision-flags"))
        atomic_json(checkpoint, {"identity": fingerprint, "measurement": checked})
        if progress:
            line = json.dumps(dict(at=now(), partition=database.name, checked=len(parts)+1, total=len(inputs),
                                   canonical_ids=count, prepare_seconds=checked["prepare_seconds"], sql_seconds=checked["sql_seconds"]))
            with (root / "logs/corpus-census.jsonl").open("a",encoding="utf-8") as report:
                report.write(line + "\n")
            print(line, flush=True)
        parts.append({"source_file": name, "source_url": item["url"], "publisher_sha256": item["publisher_sha256"],
                      "publisher_range_inclusive": [low, high], "observed_canonical_range_inclusive": [first, last],
                      "canonical_ids": count, "redirects": aliases, "future_revisions": source["future_revisions"],
                      "source_id_sha256": source["source_id_sha256"], "staged_sql_id_sha256": digest,
                      "source_sqlite_bytes": checked["source_sqlite_bytes"], "source_sqlite_sha256": checked["source_sqlite_sha256"]})
    canonical = sum(r["canonical_ids"] for r in parts)
    aliases = sum(r["redirects"] for r in parts)
    return {"snapshot": ledger["snapshot"], "cutoff_utc": ledger["cutoff_utc"], "checked_utc": now(),
            "scope": "English Wikipedia namespace 0. Canonical IDs include disambiguation and other navigation pages. Redirects are counted separately.",
            "canonical_ids": canonical, "redirects": aliases, "namespace_zero": canonical + aliases,
            "future_revisions": sum(r["future_revisions"] for r in parts), "partition_count": len(parts),
            "source_id_digest_format": "SHA-256 over the ascending decimal canonical page IDs, with one ASCII newline after each ID.",
            "disjoint_ranges_verified": True, "all_source_and_sql_digests_match": True,
            "xml_checksum_manifest_url": ledger["xml_manifest"], "source_manifest_sha256": hashlib.sha256(ledger_bytes).hexdigest(),
            "reproduce": "uv run python src/knowledge_atlas/corpus_census.py --root <corpus-data-directory>", "parts": parts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--output", type=Path, default=Path("results/xml-census.json"))
    parser.add_argument("--refresh", action="store_true", help="Independently reread partitions that already have verified checkpoints")
    args = parser.parse_args()
    receipt = census(args.root, refresh=args.refresh, progress=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(args.output, receipt)
    print(json.dumps({key: receipt[key] for key in ("partition_count", "canonical_ids", "redirects", "future_revisions", "disjoint_ranges_verified")}))
