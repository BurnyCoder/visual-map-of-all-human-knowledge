"""Deterministic topic-only and outline-plus-links placements for the atlas.

Wikimedia's scores measure confidence in a topic, and multiple topics can apply.
The atlas's single home is an editorial navigation choice, with provenance.
https://meta.wikimedia.org/wiki/Machine_learning_models/Production/Language_agnostic_link-based_article_topic
"""

from __future__ import annotations

from collections import Counter
import re

from knowledge_atlas.corpus_text import HEADING, TRAILING, WIKILINK, article_link, canonical_title, clear_markup, plain


ROOT_OUTLINE = "Wikipedia:Contents/Outlines"
REGIONS = {
    "general reference": "reference", "reference": "reference",
    "culture and the arts": "culture", "geography and places": "geography",
    "health and fitness": "health", "history and events": "history",
    "human activities": "human-activities", "mathematics and logic": "mathematics",
    "natural and physical sciences": "nature", "people and self": "people",
    "philosophy and thinking": "philosophy", "religion and belief systems": "religion",
    "society and social sciences": "society", "technology and applied sciences": "technology",
}


def topic_region(label: str) -> str | None:
    """Translate specific model topics into the atlas's documented thirteen divisions."""
    tag = label.replace("_", " ").replace("*", "").casefold().split(".")
    leaf = tag[-1]
    if tag[0] == "geography":
        return "geography"
    if tag[0] == "stem":
        if leaf == "mathematics":
            return "mathematics"
        if leaf in {"medicine & health", "medicine and health", "medicine", "health"}:
            return "health"
        if leaf in {"computing", "engineering", "technology", "information science"}:
            return "technology"
        if leaf in {"earth and environment", "earth and environment sciences", "biology", "chemistry", "physics", "space", "geology", "libraries & information", "libraries and information"}:
            return "reference" if "libraries" in leaf else "nature"
        return None
    if "biography" in tag:
        return "people"
    if tag[0] == "culture":
        if leaf in {"philosophy", "religion"}:
            return leaf
        if leaf in {"sports", "food and drink", "entertainment"}:
            return "human-activities"
        if "philosophy and religion" in leaf:
            return None
        if leaf == "software":
            return "technology"
        return "culture" if leaf != "culture" else None
    if tag[0] == "history and society":
        if any(w in leaf for w in ("history", "military", "warfare")) and leaf != "history and society":
            return "history"
        if leaf == "transportation":
            return "technology"
        if leaf != "history and society":
            return "society"
    return None


def topic_scores(topics: list[str]) -> dict[str, float]:
    """Keep each region's strongest model signal, above Wikimedia's suggested threshold."""
    result: dict[str, float] = {}
    for token in topics:
        label, separator, raw_score = token.rpartition("|")
        if not separator or not raw_score.isdecimal():
            continue
        score = int(raw_score) / 1000
        region = topic_region(label)
        if region and score >= 0.5:
            result[region] = max(score, result.get(region, 0))
    return result


def winner(scores: dict[str, float]) -> str:
    """A reproducible tie breaks alphabetically for equal region evidence."""
    return min(scores, key=lambda k: (-scores[k], k)) if scores else "uncertain"


def classifier_domain(topics: list[str]) -> str:
    """Baseline for the preregistered placement comparison."""
    return winner(topic_scores(topics))


def outline_links(raw: str):
    """Use the first substantive link of each listed entry, omitting incidental mentions."""
    body = clear_markup(TRAILING.split(raw, maxsplit=1)[0])
    for line in body.splitlines():
        line = line.lstrip()
        if not line.startswith(("*", "#", "'''", "[[")):
            continue
        for match in WIKILINK.finditer(line):
            title = article_link(match[1])
            if title:
                yield title
                break


def build_anchors(outlines: list[tuple[str, int, str]]) -> dict:
    """Parse the Contents subject subpages and one hop into the outlines they list."""
    documents = {title: (rev, raw) for title, rev, raw in outlines}
    anchors: dict[str, dict] = {}
    direct: list[tuple[str, str, int, str]] = []
    # The real root transcludes these project subpages via Wikipedia:Contents/Types layout.
    for name, (rev, raw) in sorted(documents.items()):
        if name.startswith(ROOT_OUTLINE + "/"):
            region = REGIONS.get(name.rsplit("/", 1)[-1].casefold())
            if region:
                direct.append((region, name, rev, raw))
    if ROOT_OUTLINE in documents:
        rev, raw = documents[ROOT_OUTLINE]
        sections = list(HEADING.finditer(raw))
        for i, heading in enumerate(sections):
            region = REGIONS.get(plain(heading[2]).casefold())
            if region:
                end = sections[i+1].start() if i+1 < len(sections) else len(raw)
                direct.append((region, ROOT_OUTLINE, rev, raw[heading.end():end]))
    for region, page, rev, text in direct:
        for linked in outline_links(text):
            anchors.setdefault(linked, {}).setdefault(region, [page, rev])
            if not linked.startswith("Outline of "):
                continue
            subject = canonical_title(re.sub(r"^Outline of (?:the )?", "", linked))
            anchors.setdefault(subject, {}).setdefault(region, [page, rev])
            if linked in documents:
                linked_rev, linked_text = documents[linked]
                for child in outline_links(linked_text):
                    anchors.setdefault(child, {}).setdefault(region, [linked, linked_rev])
    return anchors


def place(title: str, topics: list[str], links: list[str], anchors: dict) -> tuple[str, str]:
    """Use explicit outline entries first, then combine topic scores and article-link votes."""
    scores = topic_scores(topics)
    title = canonical_title(title)
    own = anchors.get(title, {})
    if own:
        # A known cross-listing keeps all assignments in the anchor file. The available
        # topic score selects a navigable home when multiple editors' outlines apply.
        domain = min(own, key=lambda k: (-scores.get(k, 0), k))
        page, rev = own[domain]
        return domain, f"Listed in {page} (Wikipedia revision {rev})."
    votes = Counter()
    examples: dict[str, tuple[str, list]] = {}
    for link in dict.fromkeys(links):
        memberships = anchors.get(link, {})
        if len(memberships) == 1:
            domain, page = next(iter(memberships.items()))
            votes[domain] += 1
            examples.setdefault(domain, (link, page))
    if votes.total() >= 2:
        for domain, count in votes.items():
            # Four matching links reach full link weight; smaller neighborhoods
            # contribute in proportion to the directly observed evidence.
            scores[domain] = scores.get(domain, 0) + 0.65 * count / max(4, votes.total())
    domain = winner(scores)
    if votes.total() >= 2 and domain in examples:
        link, (page, rev) = examples[domain]
        return domain, f"Inferred from article links including {link}, listed in {page} (Wikipedia revision {rev}), and available topic scores."
    if domain != "uncertain":
        return domain, "Inferred from Wikimedia article-topic scores for this revision."
    return domain, "Available topic and outline-link evidence did not establish a single home."
