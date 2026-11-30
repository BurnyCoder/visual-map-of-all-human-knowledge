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

SSD_RESERVE_BYTES = 12 * 1024**3


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def required_space(size: int, reserve_bytes: int, copy_input: bool) -> int:
    """Budget conservatively for local staged fields and an optional raw copy."""
    return reserve_bytes + size * (2 if copy_input else 1)


def stage_verified(root: Path, scratch: Path, name: str, *, reserve_bytes: int = SSD_RESERVE_BYTES, copy_input: bool = False) -> dict:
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
    if before < required_space(item["size"], reserve_bytes, copy_input):
        raise OSError(f"Workspace SSD needs {reserve_bytes} bytes of reserve plus space for temporary data.")

    started = time.perf_counter()
    transfer_root = (stage_dir(root) / "local-search-transfer").resolve()
    transfer_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch, prefix="search-") as local, tempfile.TemporaryDirectory(dir=transfer_root, prefix="ready-") as transfer:
        work, packet = Path(local).resolve(), Path(transfer).resolve()
        if work.parent != scratch or packet.parent != transfer_root:
            raise ValueError("Unexpected temporary staging directory")
        parse_source = raw
        if copy_input:
            parse_source = work / name
            shutil.copyfile(raw, parse_source)
        if parse_source.stat().st_size != item["size"] or digest(parse_source) != proof["sha256"]:
            raise ValueError(f"Input differs from the source receipt: {name}")
        copied = time.perf_counter()
        metadata = stage_cirrus(str(parse_source), str(work), bounds)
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
                "input_location": "workspace_copy" if copy_input else "verified_data_volume",
                "records": count, "navigation_pairs": flags.stat().st_size // PAIR.size,
                "local_working_file_bytes": local_bytes, "ssd_free_before": before,
                "ssd_free_after_parse": free_after_parse, "copy_and_input_hash_seconds": copied - started,
                "parse_seconds": parsed - copied, "total_seconds": time.perf_counter() - started}


def record(root: Path, result: dict) -> None:
    """Keep the measured resource use and identity of each assisted transfer."""
    line = json.dumps(result, separators=(",", ":"))
    with (root / "logs" / "corpus-local-stage.jsonl").open("a", encoding="utf-8") as log:
        log.write(line + "\n")
    print(line, flush=True)


def assist(root: Path, scratch: Path, *, copy_input: bool = False) -> None:
    """Take one already verified tail shard at a time, leaving the primary queue live."""
    inventory = json.loads((root / "sources.json").read_text(encoding="utf-8"))["files"]
    names = sorted((row["name"] for row in inventory if row["kind"] == "cirrus"), reverse=True)
    sizes = {row["name"]: row["size"] for row in inventory}
    scratch.mkdir(parents=True, exist_ok=True)
    while True:
        unclaimed = [name for name in names if not (stage_dir(root) / "cirrus" / name).exists()]
        if not unclaimed:
            record(root, {"at": now(), "outcome": "all_search_shards_staged_or_owned"})
            return
        eligible = [name for name in unclaimed if (root / "raw/cirrus" / (name + ".sha256.json")).is_file()]
        if not eligible or shutil.disk_usage(scratch).free < required_space(sizes[eligible[0]], SSD_RESERVE_BYTES, copy_input):
            time.sleep(30)
            continue
        record(root, stage_verified(root, scratch, eligible[0], copy_input=copy_input))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("source", nargs="?", help="Exact verified Cirrus filename from sources.json")
    mode.add_argument("--assist", action="store_true", help="Process verified, unclaimed tail shards sequentially")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--scratch", type=Path, default=Path("tmp/corpus-local-stage"))
    parser.add_argument("--copy-input", action="store_true", help="Reproduce the exploratory full-input SSD copy")
    args = parser.parse_args()
    if args.assist:
        assist(args.root, args.scratch, copy_input=args.copy_input)
    else:
        record(args.root, stage_verified(args.root, args.scratch, args.source, copy_input=args.copy_input))
