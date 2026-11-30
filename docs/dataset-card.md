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

The public preview contains **334 searchable, mapped articles**. [Manifest for this verified edition](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/resolve/3721fd3d6907c4ecddb5cd1c23d51c57a1b09f20/atlas/manifest.json)

The November XML inventory contains 7,257,042 eligible articles and 12,092,063 redirect titles. [XML census](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/xml-census.json) · [Checksummed source files](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/source-manifest.json)

<!-- atlas-edition:end -->

The public reader looks up article titles and redirect aliases in a prefix index. The territory placement uses subject outlines, Wikipedia links and available Wikimedia topic probabilities. Open the manifest to inspect the published coverage and the checks that produced it. [Release manifest](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/atlas/manifest.json) · [Data format](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/docs/data-format.md) · [Interactive atlas](https://burnycoder.github.io/visual-map-of-all-human-knowledge/)

The vector tiles store the points and labels that draw the map. A separate pilot computed article embeddings locally. This dataset includes the pilot code and protocol. Its output vectors are stored only on the project data drive. [Tile specification](https://mapbox.github.io/vector-tile-spec/) · [Pilot code](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/code/knowledge_atlas/embeddings.py) · [Pilot disposition](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/reports/embedding-extension.md)

Disambiguation pages list several topics that share a name. The snapshot protocol gives them a cited editorial home where one exists and otherwise files them under General reference. Wikimedia excluded these pages from its topic model's training corpus. [Wikipedia disambiguation guideline](https://en.wikipedia.org/w/index.php?oldid=1378586404) · [Wikimedia model card](https://meta.wikimedia.org/w/index.php?oldid=30923401) · [Pre-scoring amendment](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/157dae7/reports/preregistration-disambiguation.md)

The field guide stores brief section passages by Wikipedia revision ID, heading and occurrence. The lesson records contain the observed or simulated quantities plotted in the reader, source URLs, and applicable credits. The accompanying paper and summary state the measured inventory of each edition. [Section passages](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/reader/section-notes.json) · [Lesson datasets and provenance](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/tree/main/reader/lessons) · [Research paper](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/paper.pdf)
