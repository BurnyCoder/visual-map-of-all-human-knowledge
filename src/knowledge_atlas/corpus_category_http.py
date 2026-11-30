"""Reproduce a missing editorial category cache from its exact archived HTTP bytes.

Verified compressed bytes flow through a bounded buffer and the shared category
extractor into a small private file. The entire stream must match the already
published acquisition size and SHA-256 before its output can become visible.
"""

from __future__ import annotations

import argparse
import bz2
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import threading
import time
import urllib.request

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus import result_dir, stage_dir
from knowledge_atlas.corpus_fetch import DEFAULT_ROOT, USER_AGENT, now
from knowledge_atlas.corpus_navigation import PAIR, write_category_pairs


class DigestReader(io.RawIOBase):
    """Hash compressed bytes once while BufferedReader supplies the decompressor."""

    def __init__(self, stream):
        super().__init__()
        self.stream = stream
        self.digest = hashlib.sha256()
        self.count = 0

    def readable(self):
        return True

    def readinto(self, buffer):
        size = self.stream.readinto(buffer)
        if size:
            self.digest.update(memoryview(buffer)[:size])
            self.count += size
        return size


def project_stream(stream, cache: Path, item: dict) -> dict:
    """Publish atomically without retaining or replacing a compressed source file."""
    private = cache.with_suffix(f".http-{os.getpid()}-{threading.get_ident()}.building")
    raw = DigestReader(stream)
    try:
        with io.BufferedReader(raw, buffer_size=1024**2) as compressed, private.open("wb") as output:
            with bz2.BZ2File(compressed, mode="rb") as records:
                write_category_pairs(records, output, item["file"])
            while compressed.read(1024**2):
                pass
        actual_hash = raw.digest.hexdigest()
        if raw.count != item["bytes"] or actual_hash != item["sha256"]:
            raise ValueError(f"HTTP bytes differ from the pinned acquisition: {item['file']}")
        content = private.read_bytes()
        if len(content) % PAIR.size:
            raise ValueError(f"Incomplete category pair: {item['file']}")
        try:
            if os.name == "nt":
                private.rename(cache)
            else:
                os.link(private, cache)
            outcome = "published"
        except FileExistsError:
            if cache.read_bytes() != content:
                raise ValueError(f"Independent category outputs disagree: {item['file']}")
            outcome = "existing_identical"
        return dict(outcome=outcome, source_bytes=raw.count, source_sha256=actual_hash,
                    cache_bytes=len(content), cache_sha256=hashlib.sha256(content).hexdigest(), pairs=len(content)//PAIR.size)
    finally:
        private.unlink(missing_ok=True)


def fetch(root: Path, item: dict) -> dict:
    """Use the official URLs in the fixed ledger and retain their full-file elapsed times."""
    directory = stage_dir(root) / "navigation"
    directory.mkdir(parents=True, exist_ok=True)
    cache = directory / (item["file"] + ".ids")
    if cache.exists():
        return dict(at=now(), source=item["file"], outcome="already_complete")
    request = urllib.request.Request(item["url"], headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=120) as response:
        if response.status != 200 or response.headers.get("Content-Encoding", "identity") != "identity":
            raise ValueError(f"Expected a complete, untransformed HTTP response for {item['file']}")
        if response.headers.get("Content-Length") and int(response.headers["Content-Length"]) != item["bytes"]:
            raise ValueError(f"Unexpected HTTP content length for {item['file']}")
        output = project_stream(response, cache, item)
    return dict(at=now(), source=item["file"], url=item["url"], elapsed_seconds=time.perf_counter()-started, **output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", help="Exact search filenames in the verified source manifest")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--workers", type=int, choices=(1,2), default=1)
    args = parser.parse_args()
    inventory = json.loads((result_dir(args.root)/"source-manifest.json").read_text(encoding="utf-8"))["inputs"]
    indexed = {item["file"]: item for item in inventory if item["kind"] == "cirrus"}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = [pool.submit(fetch,args.root,indexed[name]) for name in dict.fromkeys(args.sources)]
        for task in as_completed(jobs):
            data = json.dumps(task.result(),separators=(",",":"))
            with (args.root/"logs/corpus-category-http.jsonl").open("a",encoding="utf-8") as log:
                log.write(data+"\n")
            print(data,flush=True)
