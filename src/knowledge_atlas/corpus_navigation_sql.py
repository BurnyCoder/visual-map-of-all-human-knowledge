"""One exact SQL predicate for navigation lookup on indexed and legacy partitions."""

import sqlite3

# SQLite can use a partial index when the query implies its literal predicate.
# https://www.sqlite.org/partialindex.html
PREFIX = "Disambiguation page."
PREDICATE = f"substr(why,1,{len(PREFIX)})='{PREFIX}'"
INDEX = "atlas_navigation_pairs"
EMITTED_QUERY = f"SELECT id,rev FROM articles WHERE {PREDICATE}"


def install_index(db: sqlite3.Connection) -> None:
    """Build the small set of flagged pairs before the private SSD file is transferred."""
    db.execute(f"CREATE INDEX {INDEX} ON articles(id,rev) WHERE {PREDICATE}")


def emitted_set(db: sqlite3.Connection) -> set:
    """SQLite scans the article table when a legacy file has no matching index."""
    return set(db.execute(EMITTED_QUERY))
