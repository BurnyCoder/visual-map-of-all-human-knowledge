"""Bounded, independently decompressible JSON pages in HTTP byte-range files.

The index records byte offsets in the stored representation, as required by RFC 9110
§14. See https://www.rfc-editor.org/rfc/rfc9110.html#name-range-requests .
"""

from __future__ import annotations

import gzip
import json
import os
import unicodedata
from pathlib import Path


def encoded(value) -> bytes:
    """Use compact, unescaped Unicode JSON and reject non-finite numeric inputs."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def write_json(path: Path, value) -> None:
    """Expose an index or manifest only after its complete contents have been written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = path.with_suffix(path.suffix + ".tmp")
    staging.write_bytes(encoded(value))
    os.replace(staging, path)


def normalized_key(title: str) -> str:
    """Mirror the browser's NFKD, accent-insensitive prefix key in Unicode codepoint order."""
    decomposed = unicodedata.normalize("NFKD", title.replace("_", " ")).lower()
    unaccented = "".join(c for c in decomposed if not unicodedata.category(c).startswith("M"))
    return " ".join(unaccented.split()) or " ".join(decomposed.split())


def search_bucket(key: str) -> str:
    """Route by the first UTF-8 byte, preventing a global title directory download."""
    return f"{key.encode('utf-8')[0]:02x}" if key else "00"


class PackWriter:
    """Consume sorted rows and retain one block and one bucket directory in RAM."""

    def __init__(self, base: Path, kind: str, max_rows: int, block_limit=256 << 10, file_limit=32 << 20):
        self.base, self.kind, self.max_rows = base, kind, max_rows
        self.block_limit, self.file_limit = block_limit, file_limit
        self.bucket = None
        self.buckets = {}
        self.pages = []
        self.rows = []
        self.size = 0
        self.total = 0
        self.first = self.last = None
        self.serial = -1
        self.file = None
        (base / "packs").mkdir(parents=True, exist_ok=True)

    def _flush_page(self):
        if not self.rows:
            return
        # Each member is self-contained, so a browser can inflate exactly one response.
        stored = gzip.compress(b"[" + b",".join(self.rows) + b"]", compresslevel=3, mtime=0)
        if self.file is None or self.file.tell() + len(stored) > self.file_limit:
            if self.file:
                self._seal_file()
            self.serial += 1
            self.file = (self.base / "packs" / f"{self.kind}-{self.serial:04}.building").open("wb")
        offset = self.file.tell()
        self.file.write(stored)
        self.pages.append([self.first, self.last, self.serial, offset, len(stored), len(self.rows)])
        self.total += len(self.rows)
        self.rows.clear()
        self.size = 0

    def _seal_file(self):
        path = Path(self.file.name)
        self.file.close()
        path.replace(path.with_suffix(".bin"))
        self.file = None

    def _finish_bucket(self):
        if self.bucket is None:
            return
        self._flush_page()
        write_json(self.base / "index" / self.kind / f"{self.bucket}.json",
                   {"total": self.total, "pages": self.pages})
        self.buckets[self.bucket] = self.total
        self.total, self.pages = 0, []

    def add(self, bucket: str, key, row):
        if bucket != self.bucket:
            self._finish_bucket()
            if bucket in self.buckets:
                raise ValueError(f"Noncontiguous index bucket {self.kind}/{bucket}")
            self.bucket = bucket
        raw = encoded(row)
        if len(self.rows) >= self.max_rows or self.size + len(raw) + 1 > self.block_limit:
            self._flush_page()
        if not self.rows:
            self.first = key
        self.last = key
        self.rows.append(raw)
        self.size += len(raw) + 1

    def finish(self):
        try:
            self._finish_bucket()
        except BaseException:
            if self.file:
                self.file.close()
            raise
        else:
            if self.file:
                self._seal_file()
        return self.buckets


def read_blocks(base: Path, kind: str, buckets):
    """Read the actual packed bytes back for audit, checking every directory range."""
    current_file = None
    current_serial = -1
    try:
        for bucket in buckets:
            index = json.loads((base / "index" / kind / f"{bucket}.json").read_bytes())
            counted = 0
            for _, _, serial, offset, length, count in index["pages"]:
                if serial != current_serial:
                    if current_file:
                        current_file.close()
                    current_file = (base / "packs" / f"{kind}-{serial:04}.bin").open("rb")
                    current_serial = serial
                current_file.seek(offset)
                block = json.loads(gzip.decompress(current_file.read(length)))
                if len(block) != count:
                    raise ValueError(f"Incorrect block count in {kind}/{bucket}")
                counted += count
                yield bucket, block
            if counted != index["total"] or counted != buckets[bucket]:
                raise ValueError(f"Incorrect directory count in {kind}/{bucket}")
    finally:
        if current_file:
            current_file.close()
