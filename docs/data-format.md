# Atlas data release format

The browser reads a small release manifest first. The immutable directory it identifies contains the complete set of artifacts for that build. A release made from the editorial sample or a subset of source partitions carries `complete: false`. The full gate requires audited input partitions as well as exact agreement among downloadable article IDs.

## Browser interface

```js
import {openAtlas} from "./atlas-data.js";
const atlas = await openAtlas("https://example.org/path/to/release/");
const choices = await atlas.search("weav", {limit: 10});
const card = await atlas.article(choices[0].id);
const firstPage = await atlas.browse("culture", {page: 0});
const weave = atlas.manifest.linkedFamilies?.find(f => f.path.join("/") === "subject/culture/Textile arts/Weaving");
if (weave) console.log(await atlas.family(weave.bucket, {page: 0}));
const tileURL = atlas.url(atlas.manifest.tiles);
```

These methods accept an optional AbortSignal through `{signal}`. Search returns `{id, title, matched, domain}` records. The matched text can be a redirect title. Prefix matching uses Unicode normalization, accepts accents and underscores, and preserves each canonical ID once in a results list. `article()` returns null for an unknown ID. `browse()` returns `{items,page,pages,total}`, with complete alphabetical pagination by territory. Each article contains the exact `id` and `rev`, title, plain introduction, section headings, outgoing article titles, available Wikimedia topic labels, home territory, placement explanation, longitude, latitude, and fixed-revision Wikipedia source URL. Render source strings as text. [MediaWiki revision links](https://www.mediawiki.org/wiki/Help:PermanentLink)

The archive contains a Web Mercator MVT source layer named `articles`. Every highest-zoom point carries the canonical page ID both as the numeric feature ID and as the `id` property, alongside `title` and `domain`. Earlier zooms are reproducible samples. The selection handler can use the same page-ID URL from search, outline, or map. [PMTiles for MapLibre](https://docs.protomaps.com/pmtiles/maplibre) · [MVT geometry](https://mapbox.github.io/vector-tile-spec/)

Full-corpus cards expose `alternateDomains`, an array of `{domain,basis,label,source,score?}` objects. A directly listed article gets the cited Wikipedia outline revision, its title and the basis `outline`. A secondary field inferred from Wikimedia's classifier gets the basis `topic`, the strongest eligible source label in that field and its score on a 0–1 scale. The atlas includes scores of at least 0.5. An explicit outline takes precedence when both forms of evidence support the same alternate. The label and score apply to the underlying source revision. Each alternate leads to the existing territory, and all paths use the article's original ID and coordinates. Early editorial releases can omit this field. [Wikimedia article-topic scores](https://meta.wikimedia.org/wiki/Machine_learning_models/Production/Language_agnostic_link-based_article_topic) · [Wikipedia subject outlines](https://en.wikipedia.org/wiki/Wikipedia:Contents/Outlines)

## Range packs

- The root `manifest.json` gives the immutable `dataRoot`, tile file, zoom limits, counts, snapshot date, source completeness, coverage audit and bucket population. It is the last file promoted locally. Publish remote clients against an immutable dataset commit.
- `index/{kind}/{bucket}.json` gives the total and a sorted list of block descriptors. Each descriptor is `[firstKey,lastKey,packNumber,startByte,byteCount,recordCount]`.
- Read the inclusive range `startByte..startByte+byteCount-1` from `packs/{kind}-{packNumber padded to four digits}.bin`, then decompress that one gzip member. The payload is a UTF-8 JSON array. Cards are partitioned by `floor(id / 1048576)`, search by the two-digit hex value of a normalized key's first UTF-8 byte, and browse by domain name. [HTTP byte ranges](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Range_requests)
- A canonical search record is `[normalizedTitle, displayTitle, id, null, domain]`. An alias uses the canonical title as its fourth field. Browse records are `[title,id]`. Unresolved redirect chains, missing targets, and cycles are counted in the manifest.
- `linkedFamilies` gives one `{path,bucket,count}` entry for every authored topic family. The path is `["subject"|"route",key,field,family]`. A family posting is `[id,title,rev,matched,memberId,member]`. The first three values identify the linking article. The fourth is its exact retained outgoing link, and the last two identify the canonical landmark that it names or reaches through a snapshot redirect. `api.family(bucket,{page,signal})` returns ordinary named fields in `{items,page,pages,total}`. Older releases return an empty listing.
- A host for bulk files must serve cross-origin HTTP 206 single-range requests. The default block target is 256 KiB before gzip, with a one-record exception for large source articles. Adjacent blocks share packs up to 32 MiB. Local preview packs smaller than 4 MiB can also be read from basic servers returning HTTP 200.

Listings run alphabetically by the linking article. Each eligible source article appears once per family. If several retained links point to family members, the first source link supplies the evidence. The family's own members remain in its authored landmark list. Members of a different family can appear through a literal cross-field link. The relationship establishes that the source revision links to this member. The pipeline examines the bounded outgoing links kept on each public card and therefore covers a subset of Wikipedia's complete backlinks. The supplemental index uses a disk-backed sorting table and compares every decoded posting, including its revision and literal evidence, with the source-derived row before publication. `coverage.familyLinks` records the verified posting and family counts. [MediaWiki links](https://www.mediawiki.org/wiki/Help:Links) · [What links here](https://www.mediawiki.org/wiki/Help:What_links_here)

## Rebuild and verify

After the full version has passed its local coverage checks, run `uv run python -m knowledge_atlas.publish`. It uploads the files used by the reader to one versioned Hugging Face dataset, verifies the size and content identity of every remote file, runs remote search-to-tile probes and writes an immutable website pointer. To audit an existing publication without changing it, use `--release PATH --audit-commit COMMIT`. The check reads Hub object metadata and the local release package. [Hugging Face uploads](https://huggingface.co/docs/huggingface_hub/guides/upload) · [Git object identity](https://git-scm.com/book/en/v2/Git-Internals-Git-Objects)

```powershell
uv sync
uv run python -m knowledge_atlas.pack_preview
uv run python -m knowledge_atlas.pack_reference
uv run python -m knowledge_atlas.pack
uv run python -m knowledge_atlas.pack_evaluate
```

The default bulk source is `D:\AI\knowledge-atlas-20261101\derived\corpus`. The independently checksummed input manifest lists each committed SQLite partition. Override paths with `--corpus`, `--territories`, `--catalog`, `--work`, and `--out`. Canonical names and revision-matched editorial anchors are resolved before redirect chains. A deterministic triangle sampler places other articles inside their actual territory polygons, including polygons with holes. Geography within a field is an editorial arrangement, and each card explains its field assignment.

The versioned scratch area records completed catalogue and index stages. Publication compares independent XML/SQL ID digests with each partition, reads the emitted card, search, and browse blocks, and decodes every highest-zoom vector tile. Coverage requires exact ID membership without duplicates, title and domain agreement, and card-to-tile coordinate agreement at the encoding precision. Build provenance records input and software hashes. The expected ID set for an editorial preview covers its listed seed articles only. [Wikimedia content exports](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports) · [Wikimedia reuse terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use/en#7._Licensing_of_Content)

When source receipts provide the measurements, public counts identify revision-matched Cirrus records, introductions recovered from Cirrus, introductions recovered from the XML, source introductions unavailable to either extractor, and disambiguation pages. These are `revisionMatches`, `renderedIntroductions`, `xmlIntroductions`, `missingSourceIntroductions`, and `disambiguations`. An unavailable source introduction can still result in a descriptive navigation card. `fallbackIntroductions` counts the writer's final empty-string fallback and `uncertainPlacements` counts published homes in the uncertain region.

Disambiguation cards carry `disambiguation: true` and one of three `navigationPlacement` values. A revision-matched landmark keeps its authored position (`landmark`). Directly listed pages take the alphabetically first outline territory and retain all other direct listings (`outline`). General reference holds other pages that distinguish several senses of the same title (`general-reference`). Their coordinates and membership decisions use editorial evidence. Their topic-only comparison abstains, and the multidisciplinary sampling rule uses only in-scope topic evidence. The original links and headings stay available on the card. The producer's disambiguation count is checked per shard, then the readback audit matches every tagged ID and placement type against its published card. `counts.modelExcludedDisambiguations` reports the number treated this way. `counts.disambiguationsWithStoredTopics` counts the subset with raw Cirrus topic tags. Find the separate public readback counts under `coverage.disambiguation`. [Frozen amendment](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/157dae7/reports/preregistration-disambiguation.md) · [Wikimedia model card](https://meta.wikimedia.org/w/index.php?oldid=30923401) · [Wikipedia disambiguation guideline](https://en.wikipedia.org/w/index.php?oldid=1378586404)

For local range testing, run `uv run python -m knowledge_atlas.pack_serve --root D:\AI\knowledge-atlas-20261101\preview-release` and open the returned base URL with `openAtlas`. This service binds to loopback. The full-run evaluation matches the frozen subject crosswalk to the published canonical IDs, writes row-level cases and exclusions to `results/`, and samples the two preregistered audit strata. Synthetic fixtures exercise the entire client and archive code path and use their own temporary databases.

Use `uv run python -m knowledge_atlas.pack --wait-complete` to start packaging once the official corpus has its complete inventory and every partition has certified its navigation membership. For each flagged article, the packer hashes the ASCII page ID, a tab, the revision ID and a newline in ascending page-ID order. It compares its own count and SHA-256 with both expected and emitted values embedded in the source manifest. The public manifest records `publisherNavigationChecked`, `navigationExactSetVerified`, and each partition's three pair digests. Earlier previews remain readable.

The artifact audit repeats this SHA-256 comparison over the decoded public cards for every canonical article and separately for the disambiguation subset. `coverage.revisionPairs` reports the source and published digests. A valid citation URL paired with an incorrect revision fails this gate.

`coverage.content` counts what readers can open in the decoded cards. `introductions.excerpt` counts shortened source text, `description` counts descriptions supplied by the atlas, and `reference` counts overview-only notes. It also reports how many cards have section or related-topic links and the total number of each link type. These measurements distinguish a selectable article from an article with extractable prose or headings. [Card encoder](../src/knowledge_atlas/pack.py) · [Readback](../src/knowledge_atlas/pack_audit.py)

### Reading the qualitative cases

The descriptive audit uses two fixed samples from the full release. Its low-link criterion counts the published links and serves as a proxy for sparse coverage. Reviewers examine the pinned article and placement evidence for each case. A supported home has direct article evidence. A plausible home is defensible alongside a meaningful alternate. A misplaced home conflicts with the available evidence. Abstained indicates that the atlas assigned its uncertain region. Insufficient evidence records a named home whose available material leaves the judgment unresolved. Each reading can identify an alternate home, a specific unsupported relationship, or missing supporting evidence. Measuring agreement among human readers would require independent reviewers.

After reading all sampled articles, save their explicit judgments in `results/qualitative-assessments.json`. Run `uv run python -m knowledge_atlas.pack_review` to validate their release version and sample checksum, join the original revision URLs and recompute all counts into `results/qualitative-review.json`. It accepts exactly one assessment per selected article within each stratum.
