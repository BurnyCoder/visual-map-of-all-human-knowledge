"""Reproduce an exploratory count of topic predictions on disambiguation pages.

Wikimedia documents the production predictor and its training exclusions at
https://meta.wikimedia.org/wiki/Machine_learning_models/Production/Language_agnostic_link-based_article_topic
and the search-index integration at https://wikitech.wikimedia.org/wiki/Search/articletopic.
"""

from __future__ import annotations

import argparse
import bz2
import hashlib
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus import TOPIC_PREFIX
from knowledge_atlas.corpus_fetch import DEFAULT_ROOT, SNAPSHOT, atomic_json, now
from knowledge_atlas.corpus_navigation import TAG


def measure(root: Path) -> dict:
    """Read the original first search shard, independently of the atlas SQLite tables."""
    inventory = json.loads((root / "sources.json").read_text(encoding="utf-8"))
    first = min((item for item in inventory["files"] if item["kind"] == "cirrus"), key=lambda item: item["name"])
    source = root / "raw" / "cirrus" / first["name"]
    receipt = json.loads(source.with_suffix(source.suffix + ".sha256.json").read_text(encoding="utf-8"))
    with source.open("rb") as compressed:
        checksum = hashlib.file_digest(compressed, "sha256").hexdigest()
    if checksum != receipt["sha256"] or source.stat().st_size != first["size"]:
        raise ValueError(f"Search shard differs from the acquisition receipt: {source.name}")

    counts = {group: {"records": 0, "records_with_article_topic_tag": 0}
              for group in ("publisher_disambiguation_category", "other_eligible_records")}
    # The published bulk export alternates index-action lines and document lines.
    with bz2.open(source, "rb") as stream:
        for action in stream:
            if not action.strip():
                continue
            data = stream.readline()
            if not data:
                raise ValueError(f"Unpaired index action in {source.name}")
            row = json.loads(data)
            if row.get("namespace") != 0 or row.get("page_type") == "redirect" or row.get("redirect_target"):
                continue
            group = "publisher_disambiguation_category" if TAG in row.get("category", []) else "other_eligible_records"
            counts[group]["records"] += 1
            counts[group]["records_with_article_topic_tag"] += any(
                isinstance(tag, str) and tag.startswith(TOPIC_PREFIX) for tag in row.get("weighted_tags", [])
            )

    return {
        "analysis": "Exploratory descriptive count on the lexicographically first English Wikipedia content-search shard.",
        "snapshot": SNAPSHOT,
        "measured_at_utc": now(),
        "source": {"file": source.name, "url": first["url"], "bytes": source.stat().st_size,
                   "sha256": checksum, "publisher_sha256": first["sha256"]},
        "criteria": {"eligible_search_record": "namespace == 0, page_type != 'redirect', and redirect_target is empty or absent",
                     "publisher_disambiguation_category": f"Exact membership of {TAG!r} in the source category array",
                     "article_topic_tag": f"At least one weighted_tags string begins with {TOPIC_PREFIX!r}"},
        "counts": counts,
        "interpretation": "These counts describe prediction availability in one shard. Accuracy requires independently labeled outcomes. Corpus-wide prevalence requires a full count or a representative sample.",
        "model_card": "https://meta.wikimedia.org/wiki/Machine_learning_models/Production/Language_agnostic_link-based_article_topic",
        "search_documentation": "https://wikitech.wikimedia.org/wiki/Search/articletopic",
        "reproduce": "uv run python src/knowledge_atlas/corpus_navigation_observation.py --root <corpus-data-directory>",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--output", type=Path, default=Path("results/exploratory-cirrus-disambiguation-topics.json"))
    args = parser.parse_args()
    observation = measure(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(args.output, observation)
    print(json.dumps(observation["counts"]), flush=True)
