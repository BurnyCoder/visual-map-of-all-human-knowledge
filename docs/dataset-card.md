---
license: cc-by-sa-4.0
language:
  - en
tags:
  - wikipedia
  - knowledge-graph
  - cartography
---
# Atlas of Human Knowledge

This dataset holds versioned public data for the interactive [Atlas of Human Knowledge](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge). The target population is the public article namespace of the November 1, 2026 English Wikipedia snapshot. Inventory, placement, revision metadata and release checks are part of the distribution. A release manifest states available counts and the coverage status of each published build. [Wikimedia snapshot](https://dumps.wikimedia.org/other/mediawiki_content_current/enwiki/2026-11-01/xml/bzip2/SHA256SUMS)

Article introductions are adapted or shortened from the linked revisions by Wikipedia contributors under the article's applicable reuse terms. Editorial choices, open problems, probabilistic predictions and source observations have different evidential meanings. The geographic layout is an editorial aid to navigation. Source pages and license links are available in the records and reader. [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [Wikimedia licensing](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use/en#7._Licensing_of_Content)

The preregistration and run matrix precede evaluation. See the [source repository](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge) for reproduction and results.

## Explore the release

<!-- atlas-edition:start -->

The public snapshot contains **7,257,042 searchable, mapped articles**. [Manifest for this verified edition](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/resolve/74776c7a2f9190dd4405fa812486c9b17758956c/atlas/manifest.json)

The November XML inventory contains 7,257,042 eligible articles and 12,092,063 redirect titles. [XML census](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/xml-census.json) · [Checksummed source files](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/source-manifest.json)

The title index resolves 12,060,612 redirects. 31,451 have no eligible destination in the snapshot.

The released cards contain 7,164,339 source excerpts, 10,535 atlas descriptions and 82,168 overview-only reference notes. 6,896,618 cards provide 39,832,752 section links. 7,234,229 articles matched a search-export revision. 61,804 have uncertain placement.

Across 5,503 eligible pages, the combined method differs from topic-only placement by +6.32 percentage points (paired 95% interval +5.31 to +7.35). The preregistered decision is supported. [Placement results](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/placement.json)

The seeded audit sampled 30 of 533,588 low-link pages, 30 of 3,484,073 multi-domain pages. Across stratum-specific reviews, 8 placements were judged misplaced, 3 relationships lacked support and 0 sources were missing. Pages appearing in both strata retain one judgment per stratum. [Case-level source readings](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/qualitative-review.json)

<!-- atlas-edition:end -->

The public reader looks up article titles and redirect aliases in a prefix index. The territory placement uses subject outlines, Wikipedia links and available Wikimedia topic probabilities. Open the manifest to inspect the published coverage and the checks that produced it. [Release manifest](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/atlas/manifest.json) · [Data format](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/docs/data-format.md) · [Interactive atlas](https://burnycoder.github.io/visual-map-of-all-human-knowledge/)

The vector tiles store the points and labels that draw the map. A separate pilot computed article embeddings locally. This dataset includes the pilot code and protocol. Its output vectors are stored only on the project data drive. [Tile specification](https://mapbox.github.io/vector-tile-spec/) · [Pilot code](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/code/knowledge_atlas/embeddings.py) · [Pilot disposition](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/reports/embedding-extension.md)

Disambiguation pages list several topics that share a name. The snapshot protocol gives them a cited editorial home where one exists and otherwise files them under General reference. Wikimedia excluded these pages from its topic model's training corpus. [Wikipedia disambiguation guideline](https://en.wikipedia.org/w/index.php?oldid=1378586404) · [Wikimedia model card](https://meta.wikimedia.org/w/index.php?oldid=30923401) · [Pre-scoring amendment](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/157dae7/reports/preregistration-disambiguation.md)

The field guide stores brief section passages by Wikipedia revision ID, heading and occurrence. The lesson records contain the observed or simulated quantities plotted in the reader, source URLs, and applicable credits. The accompanying paper and summary state the measured inventory of each edition. [Section passages](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/reader/section-notes.json) · [Lesson datasets and provenance](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/tree/main/reader/lessons) · [Research paper](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/paper.pdf)
