# Existing systems and reusable components

| Source | Reusable component | Scope and decision |
|---|---|---|
| [Cartograph](https://brenthecht.com/publications/iui_cartograph.pdf) | Stable geography, semantic zoom, details on demand | Explain individual relationships and account for pages outside popular neighborhoods. |
| [Map of Wiki](https://github.com/HalilB84/Map-of-Wiki) | GPU drawing and link-based exploration of Wikipedia | The published viewer offers bounded article samples. Placement can reflect incidental links. |
| [Wikipedia Contents](https://en.wikipedia.org/wiki/Wikipedia:Contents/Outlines) | Human-readable overview and nested subject outlines | Shared articles require multiple navigation paths. |
| [Wikimedia content exports](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports) | Monthly immutable article content and checksums | Defines the population, canonical page IDs and cited revisions. |
| [Structured Wikipedia](https://huggingface.co/datasets/wikimedia/structured-wikipedia) | Pre-extracted sections and abstracts | Its publisher documents coverage and duplication caveats. Matching source revisions matter for reuse. |
| [Historical Kaggle extract](https://www.kaggle.com/datasets/jkkphys/english-wikipedia-articles-20170820-sqlite) | Local relational access to an earlier snapshot | Useful as a packaging precedent. The date differs from this release. |
| [MapLibre](https://maplibre.org/maplibre-gl-js/docs/) and [PMTiles](https://docs.protomaps.com/pmtiles/maplibre) | Browser vector map and range-addressable tile archives | Serve a compact interface from Pages with large release artifacts stored separately. |

The intended contribution is an inspectable combination of complete dated inventory, curated routes and source-linked experiments. A claim about better placement requires the comparison specified in the preregistration. A claim about improved human learning would require a separate user study.
