"""Stage a verified search shard on a second disk while the normal importer runs.

The November edition runs on Windows. Windows os.rename fails if the destination
already exists, making a completed directory safe to offer to that edition's
already-running parser. https://docs.python.org/3/library/os.html#os.rename
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus import part_number, stage_cirrus, stage_dir
from knowledge_atlas.corpus_fetch import DEFAULT_ROOT, now
from knowledge_atlas.corpus_navigation import PAIR


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage_verified(root: Path, scratch: Path, name: str, *, reserve_bytes: int = 12 * 1024**3) -> dict:
    """Re-use the corpus parser and atomically publish only validated, disjoint outputs."""
    if os.name != "nt":
        raise OSError("This live-edition helper uses Windows' no-overwrite directory rename.")
    files = json.loads((root / "sources.json").read_text(encoding="utf-8"))["files"]
    item = next(row for row in files if row["kind"] == "cirrus" and row["name"] == name)
    bounds = sorted(part_number(row["name"]) for row in files if row["kind"] == "xml")
    raw = root / "raw" / "cirrus" / name
    proof = json.loads(raw.with_suffix(raw.suffix + ".sha256.json").read_text(encoding="utf-8"))
    destination = stage_dir(root) / "cirrus" / name
    if destination.exists():
        return {"source": name, "outcome": "owned_by_primary_importer", "at": now()}
    scratch = scratch.resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    before = shutil.disk_usage(scratch).free
    if before < reserve_bytes + 2 * item["size"]:
        raise OSError(f"Workspace SSD needs {reserve_bytes} bytes of reserve plus space for the input and its staged fields.")

    started = time.perf_counter()
    transfer_root = (stage_dir(root) / "local-search-transfer").resolve()
    transfer_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch, prefix="search-") as local, tempfile.TemporaryDirectory(dir=transfer_root, prefix="ready-") as transfer:
        work, packet = Path(local).resolve(), Path(transfer).resolve()
        if work.parent != scratch or packet.parent != transfer_root:
            raise ValueError("Unexpected temporary staging directory")
        local_file = work / name
        shutil.copyfile(raw, local_file)
        if local_file.stat().st_size != item["size"] or digest(local_file) != proof["sha256"]:
            raise ValueError(f"Local copy differs from the source receipt: {name}")
        copied = time.perf_counter()
        metadata = stage_cirrus(str(local_file), str(work), bounds)
        parsed = time.perf_counter()
        local_bytes = sum(f.stat().st_size for f in work.rglob("*") if f.is_file())
        free_after_parse = shutil.disk_usage(scratch).free
        cooked = stage_dir(work) / "cirrus" / name
        ready = packet / "complete"
        shutil.copytree(cooked, ready)
        count = 0
        for field_file in cooked.iterdir():
            deployed = ready / field_file.name
            if digest(field_file) != digest(deployed):
                raise ValueError(f"Staged field checksum mismatch: {field_file.name}")
            if field_file.suffix == ".gz":
                with gzip.open(deployed, "rb") as stream:
                    count += sum(1 for line in stream)
        if count != metadata["primary"]:
            raise ValueError(f"Extracted {count} records, expected {metadata['primary']}")
        flags = stage_dir(work) / "navigation" / (name + ".ids")
        ready_flags = packet / "navigation.ids"
        shutil.copyfile(flags, ready_flags)
        if flags.stat().st_size % PAIR.size or digest(flags) != digest(ready_flags):
            raise ValueError(f"Invalid revision-paired category output: {name}")
        nav = stage_dir(root) / "navigation" / flags.name
        if nav.is_file() and digest(flags) != digest(nav):
            raise ValueError(f"Independent navigation readers disagree: {name}")
        try:
            # A primary worker that got here first keeps exclusive ownership.
            ready.rename(destination)
        except FileExistsError:
            outcome = "primary_importer_won_race"
        else:
            outcome = "adopted"
            try:
                ready_flags.rename(nav)
            except FileExistsError:
                if digest(flags) != digest(nav):
                    raise ValueError(f"Independent navigation readers disagree: {name}")
        return {"at": now(), "source": name, "source_sha256": proof["sha256"], "outcome": outcome,
                "records": count, "navigation_pairs": flags.stat().st_size // PAIR.size,
                "local_working_file_bytes": local_bytes, "ssd_free_before": before,
                "ssd_free_after_parse": free_after_parse, "copy_and_input_hash_seconds": copied - started,
                "parse_seconds": parsed - copied, "total_seconds": time.perf_counter() - started}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Exact verified Cirrus filename from sources.json")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--scratch", type=Path, default=Path("tmp/corpus-local-stage"))
    args = parser.parse_args()
    result = stage_verified(args.root, args.scratch, args.source)
    line = json.dumps(result, separators=(",", ":"))
    with (args.root / "logs" / "corpus-local-stage.jsonl").open("a", encoding="utf-8") as log:
        log.write(line + "\n")
    print(line, flush=True)
