"""Encode one complete selectable MVT point layer in a range-readable PMTiles v3 archive."""

from __future__ import annotations

import gzip
import itertools
import sqlite3
import tempfile
from contextlib import closing

from mapbox_vector_tile.Mapbox.vector_tile_pb2 import tile as VectorTile
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

TILE_INDEX_SQL = "CREATE INDEX tile_order ON entries(tile,id,title,domain,x,y)"
TILE_ROWS_SQL = "SELECT tile,id,title,domain,x,y FROM entries ORDER BY tile,id"


def _mvt(rows):
    """Serialize point commands with the library's generated vector-tile protobuf schema.

    MVT 2.1 specifies MoveTo=1, repeat count in the high bits, and zigzag deltas from (0,0):
    https://mapbox.github.io/vector-tile-spec/#encoding-geometry .
    Every input coordinate is nonnegative and already in the tile's 4096-unit grid.
    """
    tile = VectorTile()
    layer = tile.layers.add(name="articles", version=2, extent=4096)
    layer.keys.extend(("id", "title", "domain"))
    domains = {}
    for _, page_id, title, domain, x, y in rows:
        if domain not in domains:
            domains[domain] = len(layer.values)
            layer.values.add(string_value=domain)
        id_value = len(layer.values)
        layer.values.add(uint_value=page_id)
        title_value = len(layer.values)
        layer.values.add(string_value=title)
        feature = layer.features.add(id=page_id, type=1)
        feature.tags.extend([0, id_value, 1, title_value, 2, domains[domain]])
        feature.geometry.extend([9, x << 1, y << 1])
    return gzip.compress(tile.SerializeToString(), compresslevel=3, mtime=0)


def write_tiles(pages, output, scratch, max_zoom, log):
    """External-sort tile members on the bulk drive, then write in PMTiles Hilbert order."""
    tiles_db = scratch / "tile-order.sqlite"
    if tiles_db.exists():
        tiles_db.unlink()
    with closing(sqlite3.connect(tiles_db)) as db:
        db.executescript("""PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=FILE;
                            PRAGMA cache_size=-131072; PRAGMA temp.cache_size=-65536;
                            CREATE TABLE entries(tile INTEGER,id INTEGER,title TEXT,domain TEXT,x INTEGER,y INTEGER);""")
        cursor = pages.execute("SELECT id,title,domain,wx,wy,minzoom FROM pages")
        while batch := cursor.fetchmany(4096):
            members = []
            for page_id, title, domain, wx, wy, min_zoom in batch:
                for z in range(min_zoom, max_zoom+1):
                    tile_id = zxy_to_tileid(z, wx >> (31-z), wy >> (31-z))
                    shift = 31-z-12
                    members.append((tile_id, page_id, title, domain, (wx >> shift) & 4095, (wy >> shift) & 4095))
            db.executemany("INSERT INTO entries VALUES(?,?,?,?,?,?)", members)
        db.commit()
        # A covering index supplies each point's payload while scanning in Hilbert order.
        # The unordered scratch table can stay out of the encoder's read path.
        db.execute(TILE_INDEX_SQL)
        log("Sorted tile membership; encoding gzip-compressed MVT points")
        staging = output.with_suffix(".building")
        # The upstream PMTiles writer uses TemporaryFile; keep this potentially large file on D:.
        previous_temp = tempfile.tempdir
        tempfile.tempdir = str(scratch)
        try:
            with staging.open("wb") as file:
                writer = Writer(file)
                member_rows = db.execute(TILE_ROWS_SQL)
                for tile_id, group in itertools.groupby(member_rows, key=lambda row: row[0]):
                    writer.write_tile(tile_id, _mvt(group))
                writer.finalize({"tile_type": TileType.MVT, "tile_compression": Compression.GZIP},
                                {"name": "Atlas of Human Knowledge", "attribution": "Wikipedia contributors",
                                 "vector_layers": [{"id": "articles", "fields": {
                                     "id": "Number", "title": "String", "domain": "String"},
                                     "minzoom": min(3, max_zoom), "maxzoom": max_zoom}]})
        finally:
            tempfile.tempdir = previous_temp
        staging.replace(output)
    tiles_db.unlink()
