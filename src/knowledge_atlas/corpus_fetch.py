"""Download the November 2026 public English Wikipedia inputs with resumable I/O.

Wikimedia publishes an XML SHA-256 manifest and a CirrusSearch success marker.
The latter index supplies object lengths, so its local manifest also records a
fresh SHA-256 for every validated download, ready for subsequent reproducibility.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import itertools
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone


SNAPSHOT = "2026-11-01"
DEFAULT_ROOT = Path(os.environ.get("ATLAS_DATA_DIR","D:/AI/knowledge-atlas-20261101"))
XML_URL = "https://dumps.wikimedia.org/other/mediawiki_content_current/enwiki/2026-11-01/xml/bzip2/"
CIRRUS_URL = "https://dumps.wikimedia.org/other/cirrus_search_index/20261101/index_name%3Denwiki_content/"
USER_AGENT = "HumanKnowledgeAtlas/1.0 (English Wikipedia research atlas; public Wikimedia dumps)"
LOCK = threading.Lock()


def now() -> str:
    """UTC timestamps make download and processing events comparable across hosts."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_json(path: Path, document: object) -> None:
    """A reader always sees an entire manifest, including after interruption."""
    temp = path.with_suffix(path.suffix + f".{os.getpid()}.{threading.get_ident()}.partial")
    temp.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def log(root: Path, event: str, **fields: object) -> None:
    """Append a JSON-lines audit trail while echoing the same event to the console."""
    line = json.dumps(dict(at=now(), event=event, **fields), ensure_ascii=True)
    with LOCK:
        with (root / "logs" / "fetch.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
        print(line, flush=True)


def request(url: str, start: int = 0, end: int | None = None):
    """RFC 9110 range requests allow an interrupted shard to resume safely."""
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
    if start or end is not None:
        headers["Range"] = f"bytes={start}-{end if end is not None else ''}"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=90)


def fetch_text(url: str) -> str:
    """Read only small publisher manifests and directory listings into memory."""
    with request(url) as response:
        return response.read().decode()


def listing(url: str) -> dict[str, int]:
    """The numeric last column of the public Wikimedia listing gives byte length."""
    doc = fetch_text(url)
    rows = re.findall(r'href="([^"/]+\.bz2)">[^<]+</a>[^\r\n]*?\s(\d+)\s*$', doc, re.MULTILINE)
    if not rows:
        raise ValueError(f"No compressed objects in {url}")
    return {name: int(size) for name, size in rows}


def source_plan(root: Path) -> list[dict]:
    """Pin both upstream inventories before transferring corpus bytes."""
    path = root / "sources.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))["files"]
    # Wikimedia's current-content documentation defines this file as the completion marker.
    # https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports
    raw = fetch_text(XML_URL + "SHA256SUMS")
    xml_hashes = {Path(name.lstrip("*")).name: digest for digest, name in (r.split(maxsplit=1) for r in raw.splitlines() if r.strip())}
    xml_sizes = listing(XML_URL)
    if xml_hashes.keys() != xml_sizes.keys():
        raise ValueError("Incomplete XML index or checksum manifest")
    fetch_text(CIRRUS_URL + "_SUCCESS")
    cirrus_sizes = listing(CIRRUS_URL)
    xml = [dict(kind="xml", name=n, url=XML_URL+n, size=xml_sizes[n], sha256=xml_hashes[n]) for n in sorted(xml_sizes, key=lambda s: int(re.search(r"-p(\d+)", s)[1]))]
    cirrus = [dict(kind="cirrus", name=n, url=CIRRUS_URL+n, size=cirrus_sizes[n], sha256=None) for n in sorted(cirrus_sizes)]
    files = [f for pair in itertools.zip_longest(xml, cirrus) for f in pair if f]
    atomic_json(path, dict(snapshot=SNAPSHOT, created=now(), xml_manifest=XML_URL+"SHA256SUMS", cirrus_marker=CIRRUS_URL+"_SUCCESS", files=files))
    (root / "xml-SHA256SUMS").write_text(raw, encoding="utf-8")
    return files


def digest(path: Path) -> str:
    """Hash an existing shard or incomplete prefix without materializing it."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(root: Path, record: dict, mirror: str, assist: bool = False) -> None:
    """Publish each validated shard and its metadata independently for restartability."""
    path = root / "raw" / record["kind"] / record["name"]
    path.parent.mkdir(parents=True, exist_ok=True)
    primary_partial = path.with_suffix(path.suffix + ".partial")
    partial = path.with_suffix(path.suffix + ".assistant.partial") if assist else primary_partial
    stamp = path.with_suffix(path.suffix + ".sha256.json")
    size = record["size"]
    url = record["url"].replace("https://dumps.wikimedia.org", mirror.rstrip("/"), 1)
    if path.is_file() and path.stat().st_size == size and stamp.is_file():
        return
    if assist and primary_partial.exists():
        return
    for attempt in range(1, 10):
        try:
            # A validated-length file can survive a crash between the file and checksum renames.
            if path.is_file() and path.stat().st_size == size:
                actual = digest(path)
            else:
                offset = partial.stat().st_size if partial.exists() else 0
                if offset > size:
                    raise ValueError("oversized partial download")
                tick = time.monotonic()
                with partial.open("ab" if offset else "wb") as out:
                    while offset < size:
                        end = min(offset + 32 * 2**20, size) - 1
                        # A foreground worker may reach an assisted shard during a slow
                        # transfer. Retire the private copy at the next range boundary.
                        if assist and (primary_partial.exists() or stamp.exists()):
                            return
                        with request(url, offset, end) as response:
                            if response.status != 206 or response.headers.get("Content-Range") != f"bytes {offset}-{end}/{size}":
                                raise OSError("remote returned the wrong download range")
                            while block := response.read(2**20):
                                out.write(block)
                        offset = out.tell()
                        if offset != end + 1:
                            raise OSError("interrupted transfer")
                        if time.monotonic() - tick > 90:
                            log(root, "transfer", file=path.name, bytes=offset, total=size)
                            tick = time.monotonic()
                if partial.stat().st_size != size:
                    raise OSError(f"partial transfer {partial.stat().st_size}/{size}")
                actual = digest(partial)
            if record["sha256"] and actual != record["sha256"]:
                raise ValueError(f"publisher checksum mismatch for {path.name}")
            if partial.is_file():
                os.replace(partial, path)
            atomic_json(stamp, dict(bytes=size, sha256=actual, publisher_sha256=record["sha256"], completed=now(), url=record["url"], fetched_from=url))
            log(root, "verified", file=path.name, bytes=size, sha256=actual)
            return
        except (OSError, ValueError, urllib.error.URLError) as exc:
            # A size/hash/range mismatch requires starting this shard again from zero.
            if isinstance(exc, ValueError):
                if partial.exists():
                    partial.unlink()
                if path.exists() and path.stat().st_size == size and not stamp.exists():
                    path.unlink()
            log(root, "retry", file=path.name, attempt=attempt, error=str(exc))
            if attempt == 9:
                raise
            time.sleep(min(60, 2**attempt))


def main() -> None:
    """Download both source snapshots concurrently with a bounded number of requests."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--jobs", type=int, default=3, choices=(1,2,3), help="Concurrent transfers per independently operated public mirror.")
    parser.add_argument("--mirror", action="append", help="Repeat for Wikimedia-listed mirrors. Inventories and XML hashes always come from the publisher.")
    parser.add_argument("--assist", action="store_true", help="Fill untouched shards from the tail using separate partial files, alongside a live forward transfer.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of source entries to consider in this invocation.")
    args = parser.parse_args()
    (args.root / "logs").mkdir(parents=True, exist_ok=True)
    files = source_plan(args.root)
    mirrors = tuple(dict.fromkeys(args.mirror or ["https://mirror.accum.se/mirror/wikimedia.org", "https://dumps.wikimedia.your.org"]))
    if args.assist:
        files = list(reversed(files))
    if args.limit is not None:
        files = files[:args.limit]
    log(args.root, "inventory", files=len(files), bytes=sum(f["size"] for f in files), per_mirror=args.jobs, mirrors=mirrors, assist=args.assist)
    queue = Queue()
    for record in files:
        queue.put(record)
    def consume(mirror: str) -> None:
        while True:
            try:
                record = queue.get_nowait()
            except Empty:
                return
            download(args.root, record, mirror, args.assist)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs*len(mirrors)) as pool:
        pending = [pool.submit(consume, mirror) for _ in range(args.jobs) for mirror in mirrors]
        for result in concurrent.futures.as_completed(pending):
            result.result()
    log(args.root, "complete", files=len(files))


if __name__ == "__main__":
    main()
