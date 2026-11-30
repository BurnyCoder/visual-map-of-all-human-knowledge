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
from pathlib import Path
import re
import sqlite3
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus import part_name, part_number, result_dir, stage_dir
from knowledge_atlas.corpus_fetch import DEFAULT_ROOT, atomic_json, now


def read_ids(db: sqlite3.Connection) -> tuple[int, int | None, int | None, str]:
    """Keyset batches release the read cursor between concurrent editorial-flag updates."""
    digest = hashlib.sha256()
    count, first, last = 0, None, -1
    while True:
        rows = db.execute("SELECT id FROM source WHERE id > ? ORDER BY id LIMIT 32768", (last,)).fetchall()
        if not rows:
            return count, first, last if count else None, digest.hexdigest()
        if first is None:
            first = rows[0][0]
        last = rows[-1][0]
        count += len(rows)
        digest.update("".join(f"{row[0]}\n" for row in rows).encode("ascii"))


def census(root: Path) -> dict:
    """Reconcile source-ordered XML identity, SQLite identity and publisher ranges."""
    ledger_path = result_dir(root) / "source-manifest.json"
    ledger_bytes = ledger_path.read_bytes()
    ledger = json.loads(ledger_bytes)
    inputs = sorted((r for r in ledger["inputs"] if r["kind"] == "xml"), key=lambda r: part_number(r["file"]))
    if not inputs:
        raise ValueError("The source ledger has no XML inputs")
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
        with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=90)) as db:
            count, first, last, digest = read_ids(db)
            aliases = db.execute("SELECT COUNT(*) FROM redirects").fetchone()[0]
        if source["input"] != name or (count, aliases, digest) != (source["articles"], source["redirects"], source["source_id_sha256"]):
            raise ValueError(f"Staged SQL identity differs from authoritative XML enumeration: {name}")
        if count + aliases != source["namespace_zero"] or source["future_revisions"]:
            raise ValueError(f"XML eligibility or revision cutoff discrepancy: {name}")
        if count and not (previous_id < first and low <= first <= last <= high):
            raise ValueError(f"Observed IDs overlap or exceed the publisher range: {name}")
        previous_bound = high
        if count:
            previous_id = last
        parts.append({"source_file": name, "source_url": item["url"], "publisher_sha256": item["publisher_sha256"],
                      "publisher_range_inclusive": [low, high], "observed_canonical_range_inclusive": [first, last],
                      "canonical_ids": count, "redirects": aliases, "future_revisions": source["future_revisions"],
                      "source_id_sha256": source["source_id_sha256"], "staged_sql_id_sha256": digest})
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
    args = parser.parse_args()
    receipt = census(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(args.output, receipt)
    print(json.dumps({key: receipt[key] for key in ("partition_count", "canonical_ids", "redirects", "future_revisions", "disjoint_ranges_verified")}))
