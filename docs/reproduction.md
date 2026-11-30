# Reproducing the atlas and its evidence

The web reader, data release and scientific report can be rebuilt independently. The article source is the checksummed English Wikipedia export dated November 1, 2026. Each release has its own inventory, coverage audit and immutable version. [Wikimedia content export](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports) · [Atlas data format](data-format.md) · [Study preregistration](../reports/preregistration.md)

During a full build the coverage dashboard shows when the packer began placing articles, writing the search index, drawing tiles and verifying the files. The last local stage appears after the audited map manifest has been written. The public article count comes from a separate anonymous HTTP check after upload. The phase record is `pack-work/build-progress.json` under the bulk data directory. [Packer](../src/knowledge_atlas/pack.py) · [Coverage dashboard](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/evaluation)

## Run the reader

Install Node.js and uv, clone the repository, then run these commands in the checkout. Python dependencies resolve from the committed uv lock and web dependencies resolve from the npm lock. The initial application loads the bundled editorial map and its configured public data release. [uv project workflow](https://docs.astral.sh/uv/guides/projects/) · [npm ci](https://docs.npmjs.com/cli/commands/npm-ci)

```powershell
git clone https://github.com/BurnyCoder/visual-map-of-all-human-knowledge.git
cd visual-map-of-all-human-knowledge
uv sync --locked
npm ci
npm run dev
```

Open the Vite address printed in the terminal. To produce the static site, run `npm run build`. The edition pointer is stored in `public/data/release.json`. The frontend uses Wikipedia permanent links for its article sources and HTTP byte ranges for the larger release. [Data reader](data-format.md) · [MapLibre and PMTiles](https://docs.protomaps.com/pmtiles/maplibre)

To refresh the bundled article and section notes, run `uv run python scripts/catalog.py` followed by `uv run python scripts/section_notes.py`. The latter requests the stored revision IDs and saves brief excerpts by section title and occurrence. Every indexed section also has a shareable atlas address and a direct link to its source revision. [MediaWiki revision API](https://www.mediawiki.org/wiki/API:Revisions) · [Wikimedia permanent links](https://www.mediawiki.org/wiki/Help:PermanentLink)

Use `node scripts/check-tile-click.mjs SITE_URL results/tile-browser.json` to test a real map selection independently of the bundled landmarks. The browser removes Twill from its local field guide, loads the MapLibre worker and a genuine public tile, selects its label, and checks the revision on the resulting card. It also clicks or taps the shared screen position of Dictionary and Atlas and opens the article behind the top pin. The test runs at desktop and phone widths. [MapLibre’s Vite and worker setup](https://maplibre.org/maplibre-gl-js/docs/) · [Saved tile selections](../results/tile-browser.json)

To reproduce the captioned tour, install FFmpeg on the command path, run `npx playwright install chromium ffmpeg`, and then run `node scripts/record-tour.mjs`. The recording follows the live site through the textile arts to Twill and opens the measured gravitational-wave lesson. It writes `public/media/atlas-tour.mp4` with an English caption track.

After a static build, `uv run python -m knowledge_atlas.monitor --serve` serves that reader with live measurements from the local source receipts. Use `uv run python -m knowledge_atlas.monitor --save public/data/build-status.json` to freeze a dated checkpoint for publication. The public article count comes from the independent data-host probe.

During a long build the project publisher runs `uv run python -m knowledge_atlas.monitor --publish --every 1800`. Each successful upload refreshes a small, timestamped [public status record](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/status/build.json). The public dashboard checks this record while it is open and falls back to its bundled checkpoint during outages. The loop ends when the public snapshot, held-out comparison and individual source readings have been recorded.

For each reference field, the dashboard counts articles that matched an accepted home under only one of the two placement methods. Each displayed example has the lowest page ID for its field and direction. The article-level review can be filtered by its original sample and the reviewer's judgment. Each entry links its cited revision and, once the edition is live, its location on the map. [Comparison](../src/knowledge_atlas/pack_evaluate.py) · [Review records](../src/knowledge_atlas/pack_review.py)

The dashboard counts joined articles when the completed database has an ID audit receipt matching its source XML partition. A second counter tracks the subsequent revision-level disambiguation check. The public article count comes from the separate HTTP release test. [Source counters](../src/knowledge_atlas/corpus.py) · [HTTP release test](../scripts/check-data-release.mjs)

## Regenerate the report

The following command regenerates the dated PDF, summary, figures, experiment ledger and internal methods review. It updates the measured results in the README and the public edition described in the Hugging Face dataset card. Node.js imports the same lesson catalog as the reader. The report reads the checked-in observations and can reproduce its tables from the saved manifests when the bulk directory is absent. [Saved manifests](../reports/experiments/records) · [Raw observations](../results) · [Report generator](../scripts/report_atlas.py)

```powershell
uv run python scripts/report_atlas.py --date 2026-12-01 --sync-readme
```

Omit `--date` for an edition dated today. The default bulk location is `D:/AI/knowledge-atlas-20261101`. Pass `--data-root PATH` for another location. The optional `--sync-readme` updates the region between the existing atlas-results markers. Without that flag the section is still written to `reports/generated-results.md`. The generator reads the snapshot and measurements from the inputs, so a newer complete manifest or matching placement result updates the paper and tables. Magnitudes are computed before display rounding.

| Input | Reader-visible quantity |
|---|---|
| `preview-release/manifest.json`, `release/manifest.json` under the bulk directory | Expected article IDs and IDs independently read back from cards, title search, browse entries and PMTiles |
| `evaluation/reference.json.gz` under the bulk directory | Frozen reference-list revisions, extracted entries and skipped numbered lines |
| `results/placement.json`, `placement-cases.json.gz`, `qualitative-sample.json`, `qualitative-review.json` | Combined, topic-only and permuted-control agreement, paired bootstrap interval, disagreement examples and audit status once available |
| `results/lesson-browser.json`, `results/atlas-browser.json`, `results/release-http.json` | Actual lesson journeys, map navigation/recovery checks and requests made against a particular deployed package |
| `results/join-assist.jsonl` | Per-partition durations, source and transfer digests, phase medians and observed ranges in the build appendix |
| `public/data/lessons/` | Trained-model interventions, historical forecast aggregates, detector samples, conditional pathways and source links |

The architecture, model and detector figures are vector outputs in `docs/figures`. The placement figure is emitted when the matching complete map evaluation exists. The PDF contains live citations and the study date. To inspect a regenerated PDF locally, render every page with Poppler. [ReportLab graphics](https://docs.reportlab.com/reportlab/graphics/) · [Poppler tools](https://poppler.freedesktop.org/)

```powershell
$qaDir = 'D:/AI/knowledge-atlas-20261101/report-qa'
New-Item -ItemType Directory -Path $qaDir -Force | Out-Null
pdftoppm -r 120 -png reports/paper.pdf "$qaDir/paper"
```

## Rebuild the release from the snapshot

The complete acquisition and packing commands below use the project data directory on D:. Each committed source partition has a recorded input identity and ID digest. The publisher requires all input partitions, artifact coverage equality and source audit success before setting the complete flag. The held-out evaluator requires the matching complete map. [Coverage procedure and file layout](data-format.md) · [Planned runs](../reports/planned-runs.md)

After XML extraction, `uv run python -m knowledge_atlas.corpus_census` independently reads the staged page IDs and redirect counts, compares each ID digest to the XML parser's own record, and verifies disjoint publisher ranges. The census identifies the exact source ledger by SHA-256. The report checks that hash before using the source count as the denominator for the map audit. [Census implementation](../src/knowledge_atlas/corpus_census.py) · [Source ledger](../results/source-manifest.json)

The importer matches Wikipedia's disambiguation category entries by page and revision, combines them with the XML navigation flags, then compares those pairs with the completed article tables. The packer repeats the comparison on the cards read back from the release. `coverage.revisionPairs` also checks the cited revision for every canonical article. [Navigation audit](../src/knowledge_atlas/corpus_navigation_exact.py) · [Artifact audit](../src/knowledge_atlas/pack_audit.py)

The archived outline lookup lists each cited article title with its subject memberships and the Wikipedia revisions that supplied them. To inspect the placement comparison independently, use the saved Vital Article reference and its frozen subject mapping. The compressed reference records the SHA-256 of that mapping. [Outline lookup](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/0bbc6182a138c5fb76393e27babd16ba52136e61/research/outline-anchors.json) · [Reference rows](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/55d56eaeace497fa4d0a11d6d9d4d2ace0f052fd/research/reference.json.gz) · [Frozen field mapping](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/55d56eaeace497fa4d0a11d6d9d4d2ace0f052fd/research/vital-crosswalk.json)

```powershell
uv run python -m knowledge_atlas.corpus_fetch
uv run python -m knowledge_atlas.corpus
uv run python -m knowledge_atlas.pack_reference
uv run python -m knowledge_atlas.pack --wait-complete
uv run python -m knowledge_atlas.pack_evaluate
uv run python scripts/report_atlas.py --sync-readme
```

For the December edition, run `uv run python scripts/check_report_reproduction.py --date 2026-12-01`. It stages measurements, code and the two authored Markdown templates in an empty directory, then regenerates the paper, figures, tables and experiment summaries. It compares each file’s SHA-256 hash to the edition you started with. Text outputs use the same UTF-8 bytes and line endings as the public Git archive. [Saved reproduction check](../results/report-reproducibility.json)

For the smaller editorial build, run `uv run python scripts/catalog.py` followed by `uv run python -m knowledge_atlas.pack_preview`. The checked-in editorial catalog already contains pinned article metadata. Consult the data-format guide to serve a rebuilt archive locally or to point the reader at its public release. [Release reader and range server](data-format.md) · [Dataset](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge)

On a Windows machine with a second disk, an optional worker can parse an already verified search shard while the main importer reads XML. Run `uv run python -m knowledge_atlas.corpus_local_stage enwiki_content-20261101-00038.json.bz2`, substituting a verified filename from `sources.json`. It rechecks the compressed input on the bulk disk, runs the same parser with the workspace disk holding temporary output, and verifies gzip integrity and row counts before offering the completed directory to the importer. Pass `--copy-input` to reproduce the earlier trial that also copied the compressed input. The log records working bytes and elapsed time for each shard. [Recorded staging runs](../results/staging-assist.jsonl) · [Staging implementation](../src/knowledge_atlas/corpus_local_stage.py)

Use `uv run python -m knowledge_atlas.corpus_local_stage --assist` to process available unclaimed shards one at a time. `--scratch` selects another working volume. In the recorded runs, `ssd_free_before` and `ssd_free_after_parse` measure free space on that selected volume, including the bulk disk when it held the working files. The importer can adopt the completed outputs. The timings describe individual shards under varying concurrent load. [Complete staging log](../results/staging-assist.jsonl)

After search extraction and outline assembly, `uv run python -m knowledge_atlas.corpus_local_join --tail` can finish unclaimed ID partitions on the workspace SSD, one at a time. It copies a consistent XML database and the corresponding compressed search projections, runs the same revision join with a memory-backed lookup, and checks the independent census. Only an audited database whose transfer checksum matches is offered on the bulk drive. `--part` selects a single XML lower bound and `--scratch` selects the temporary workspace. [Partition join](../src/knowledge_atlas/corpus_local_join.py) · [Equivalence and failure tests](../tests/test_local_join.py)

For a rotating bulk disk and an SSD workspace, run `uv run python -m knowledge_atlas.corpus --jobs 2 --join-scratch tmp/corpus-local-join`. The source coordinator immediately acknowledges previously audited partitions and builds each missing join in temporary SSD space. The same command resumes after an interruption. A per-partition SQLite lock protects concurrent helpers. Interrupted, unverified outputs are preserved under `stage/join-recovery` on the bulk drive. [Source coordinator](../src/knowledge_atlas/corpus.py) · [SQLite locking](https://sqlite.org/lockingv3.html)

## Repeat the checks

```powershell
uv run pytest
npm test
node scripts/check-data-release.mjs
npm run build
npm run preview -- --port 4174
```

With the preview server still running, use a second terminal for the browser commands. Playwright's Chromium installation supplies the first check. The second command can select an installed Chrome or Edge channel as documented in the lesson guide. The tests save the results used in the paper. [Navigation checks](../scripts/check-browser.mjs) · [Lesson checks and original data reproduction](lessons.md)

```powershell
npx playwright install chromium
node scripts/check-browser.mjs http://127.0.0.1:4174/
uv run --no-project --python 3.12 scripts/lesson_assets_browsercheck.py http://127.0.0.1:4174/ --channel chrome --result results/lesson-browser.json
uv run python scripts/report_atlas.py --sync-readme
```

The calibrated induction replay uses a pinned trained checkpoint and deterministic prompts. The written probability, winning token and control records can be checked without rerunning inference. The detector extractor uses the source GPS clock. The forecast extractor enforces the issue-date cutoff before exposing results. [Experiment interpretation](../reports/experiments/experiments.md) · [Data extraction and inference commands](lessons.md)

Once the public snapshot and its case-level evaluation are available, the following command publishes the regenerated research package to the same Hugging Face dataset. It checks that the public inventory equals the independent XML census, that the article assessments identify the exact saved sample and that anonymous downloads match the staged report and data bytes. The resulting receipt identifies the immutable Hub commit for replication. [Publisher](../src/knowledge_atlas/publish_evidence.py) · [Hugging Face upload guide](https://huggingface.co/docs/huggingface_hub/guides/upload)

The package includes the source tree, dependency locks, static reader, experiment records and report inputs from a Git commit. The companion provenance record identifies that commit. [Source archive](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/project-source.zip) · [Source commit](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/research/project-source.json)

~~~powershell
uv run python -m knowledge_atlas.publish_evidence --data-root D:/AI/knowledge-atlas-20261101
uv run python scripts/check_hub_contents.py
~~~
