# Atlas of Human Knowledge

A navigable map of the English Wikipedia snapshot dated November 1, 2026. Readers start with thirteen territories, follow cited relationships, and zoom to individual articles. Seven specialist routes connect STEM, artificial intelligence, philosophy, the mechanisms of intelligence, physics, mathematics, and futures studies. The release design uses static vector tiles, a title and redirect index, and revision-linked article cards. [Wikipedia subject outlines](https://en.wikipedia.org/wiki/Wikipedia:Contents/Outlines) · [Wikimedia exports](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports)

## Research question

Can a map anchored in subject outlines improve agreement with independently held-out editorial groupings while preserving a location for every eligible article? The study also checks which regions and sparse articles receive uncertain assignments. The preregistration precedes atlas evaluation. [Protocol](reports/preregistration.md) · [Run matrix](reports/planned-runs.md)

## Reading the atlas

Subject colors identify regions. Selecting a territory opens its fields. An article's sources and placement explanation travel with it when readers enter from search, a specialist route, or another field. A lesson links an adjustable example to its assumptions, calculation, and underlying evidence. [Product plan](reports/plan.md)

## Reproduction

The application targets a static GitHub Pages project site with bulk artifacts in a versioned Hugging Face dataset. The data build uses Python managed by uv and checkpointed storage on D:. Repository source, reference data, and generated evaluation outputs are versioned separately. Consult the run matrix for build order and the progress log for available artifacts. [Run matrix](reports/planned-runs.md) · [Progress](reports/progress.md)

## Prior work and release outputs

Cartograph provides a precedent for thematic geography. Wikimedia outlines and the article-topic classifier supply editorial and inferred evidence for placements. The dataset coverage claim is the eligible page inventory in the pinned export. [Literature review](reports/literature-review.md) · [System comparison](reports/state-of-the-art-review.md) · [Snapshot checksums](https://dumps.wikimedia.org/other/mediawiki_content_current/enwiki/2026-11-01/xml/bzip2/SHA256SUMS)

The planned outputs are the public atlas, machine-readable dataset, evaluation records, technical paper, and replication instructions. Measured results will be generated from the saved run data.
