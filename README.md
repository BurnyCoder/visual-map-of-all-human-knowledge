# Atlas of Human Knowledge

Start in Arts & Culture, open Textile arts, follow Weaving to Twill, and see the Wikipedia revision that explains the diagonal pattern. The atlas gives every public article in the November 1, 2026 English Wikipedia snapshot a stable place on a colorful, zoomable map. Search by title or redirect, explore a topic family, or follow a cited connection into a worked experiment. [Open the map](https://burnycoder.github.io/visual-map-of-all-human-knowledge/) · [Explore the outline](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/outline) · [Coverage and evaluation](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/evaluation)

[![World map and specialist field guide](docs/figures/atlas-world.png)](https://burnycoder.github.io/visual-map-of-all-human-knowledge/)

[Watch the captioned atlas tour](https://burnycoder.github.io/visual-map-of-all-human-knowledge/media/atlas-tour.mp4)

The geography follows Wikipedia’s thirteen subject outlines. A separate island holds articles whose available evidence leaves their home uncertain. Readers can follow alternate memberships to another field and return to the same article ID. The atlas combines source-linked article locations with interactive experiments, archival forecasts, and charts built from published measurements. The shapes and distances are design choices. [Wikipedia outlines](https://en.wikipedia.org/wiki/Wikipedia:Contents/Outlines) · [Cartograph](https://brenthecht.com/publications/iui_cartograph.pdf) · [Project plan](reports/plan.md)

Every specialist and subject family can also lead into articles that link back to its members. In the Weaving family, for example, Tapestry links to Weaving from its own revision. Each result identifies the linking article, its revision, the exact target wording and any resolved redirect. [Explore the Weaving links](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/linked/subject/culture/Textile%20arts/Weaving/1)

## Explore

| Specialist route | Examples to try |
|---|---|
| [STEM](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/route/stem) | Update a belief after one observation, change an equilibrium, or vary the gain of a feedback controller. |
| [Artificial intelligence](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/route/ai) | Trace the next node A* expands, tune gradient descent, or change an attention query and inspect its output. |
| [Philosophy](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/route/philosophy) | Intervene on the facts of a Gettier case, test an argument, or examine Rawls’s veil of ignorance. |
| [How intelligence works](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/route/intelligence) | Compare model prediction errors with a recorded neural response, try the Stroop task, or ablate a transformer attention head. |
| [Physics](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/route/physics) | Vary an orbit or Bell-test angle. Inspect the two detector records behind GW150914. |
| [Mathematics](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/route/mathematics) | Count cells on a torus, add Fourier terms, or inspect a fluid solution alongside the open problem. |
| [Futurology](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/route/futurology) | Score a dated probability, compare published energy scenarios, or vary interstellar communication distance. |

Drag or pinch the map, use the zoom buttons, or focus it and press the arrow keys, `+`, `−`, or `Home`. Press `/` to find a title or redirect. The text outline, browser Back and shareable article links work across desktop and phone layouts. On phones the field notes open above the lower edge of the map. [Lesson library](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/lessons) · [A cited connection from Fourier analysis to LIGO](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/connection/fourier-ligo) · [Phone view](docs/figures/atlas-phone.png)

## Measured results

<!-- atlas-results:start -->

The editorial preview resolves 334 of 334 IDs to a card, search entry, browse entry and selectable point. The audited snapshot map covers 7,257,042 canonical page IDs. Search resolves 12,060,612 redirect titles. 31,451 redirects have no eligible destination. 48 of 48 expected lesson journeys passed at 390 and 1100 CSS pixels. The map test log records 30 passes across 30 checks and 0 logged page errors. Its cases include browser history, keyboard entry and interrupted data requests. [Saved packaging manifests](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/tree/main/reports/experiments/records) · [Saved browser journeys](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/lesson-browser.json) · [Map navigation and recovery checks](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/atlas-browser.json)

| Release | Input IDs | Cards | Search | Browse | Map points |
| --- | --- | --- | --- | --- | --- |
| Editorial preview | 334 | 334 | 334 | 334 | 334 |
| Snapshot map | 7,257,042 | 7,257,042 | 7,257,042 | 7,257,042 | 7,257,042 |

The verified download contains 19 Wikipedia XML files and 66 search shards (88.70 GB compressed). The XML census identified 7,257,042 eligible articles and 12,092,063 redirect titles. [Verified source files and hashes](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/source-manifest.json) · [Article and redirect census](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/xml-census.json)

Across 19 completed workspace joins, the median elapsed time per article group was 10.80 minutes. The recorded range was 5.54 to 16.37 minutes. [Phase timings and storage conditions](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/reports/experiments/storage/experiment.md)

Across 5,503 eligible pages, the combined method differs from topic-only placement by +6.32 percentage points (paired 95% interval +5.31 to +7.35). The preregistered decision is supported. [Atlas preregistration](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/f2a47de/reports/preregistration.md) · [Placement evaluator and bootstrap](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/src/knowledge_atlas/pack_evaluate.py)

| Placement method | Mean across fields (95% interval) | Mean across pages |
| --- | --- | --- |
| Outlines, links and topics | 61.17% [59.8%, 62.6%] | 61.88% |
| Wikimedia topics only | 54.86% [53.6%, 56.2%] | 58.75% |
| Permuted domain control | 11.43% [10.7%, 12.3%] | 15.10% |

The combined method had higher observed agreement in 8 of 11 fields. Agreement fell in Everyday life (-2.96 pp), Geography (-0.92 pp), People (-3.54 pp). These are descriptive field comparisons. [Placement evaluator and bootstrap](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/src/knowledge_atlas/pack_evaluate.py)

![Held-out agreement across fields with bootstrap confidence intervals](https://raw.githubusercontent.com/BurnyCoder/visual-map-of-all-human-knowledge/main/docs/figures/placement.svg)

The seeded audit sampled 30 of 533,588 low-link pages, 30 of 3,484,073 multi-domain pages. Across stratum-specific reviews, 8 placements were judged misplaced, 3 relationships lacked support and 0 sources were missing. Pages appearing in both strata retain one judgment per stratum. [Individual readings and citations](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/reports/experiments/placement/qualitative.md)

Suppressing the selected head reduced the repeated continuation's probability on 3 of 3 fixed prompts. [Archived intervention outputs](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/public/data/lessons/induction.json) · [Olsson et al. · induction heads](https://transformer-circuits.pub/2022/in-context-learning-and-induction-heads/index.html)

| Expected token | Intact | Selected head off | Control head off | Selected minus intact (pp) |
| --- | --- | --- | --- | --- |
| blue | 26.01% | 3.47% | 28.06% | -22.54 |
| bird | 18.31% | 0.35% | 21.85% | -17.96 |
| five | 23.31% | 13.71% | 21.84% | -9.59 |

On the sequence beginning “one, two, five”, the expected token “five” fell from 23.31% to 13.71% and became the top prediction. The original winner, “four”, lost more probability than the target. [Archived intervention outputs](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/public/data/lessons/induction.json)

<!-- atlas-results:end -->

The preregistered question asks whether combining outlines, links and topic scores improves held-out field agreement. The comparison uses a Wikimedia-topic-only baseline and a shuffled-label control, with exclusions and a paired within-field interval. The tests also check coverage by ID and inspect both sparse and multidisciplinary pages. [Preregistration](reports/preregistration.md) · [Planned runs](reports/planned-runs.md) · [Literature](reports/literature-review.md) · [Comparable systems](reports/state-of-the-art-review.md)

## How it works

[![A closer view of the Textile arts field with Weaving and Fiber crafts labeled](docs/figures/atlas-textiles.png)](https://burnycoder.github.io/visual-map-of-all-human-knowledge/#/subject/culture/Textile%20arts)

```mermaid
flowchart LR
  XML[Checksummed Wikipedia export] --> ID[Page and revision inventory]
  C[CirrusSearch topics and extracts] --> J[Revision-matched enrichment]
  ID --> J
  O[Wikipedia outlines and article links] --> P[Placement and cited reasoning]
  J --> P
  P --> B[Cards, title index and PMTiles]
  B --> H[Hugging Face release]
  H --> V[GitHub Pages map and text outline]
  S[Original experiments and datasets] --> L[Worked lessons]
  L --> V
  B --> E[Exact coverage and held-out agreement]
  E --> R[Dashboard, figures and paper]
```

The resumable Python pipeline enumerates nonredirect pages in namespace zero, preserves lists and disambiguation pages, and resolves redirect chains into alternative search titles. The reader retrieves small compressed byte ranges from one versioned dataset. An article card links its introduction and headings to the source revision. MapLibre renders article tiles at detailed scales. The locally bundled field guide and lessons also work during a data-host interruption. [Wikimedia export](https://dumps.wikimedia.org/other/mediawiki_content_current/enwiki/2026-11-01/xml/bzip2/SHA256SUMS) · [CirrusSearch schema](https://www.mediawiki.org/wiki/Extension:CirrusSearch/Schema) · [Wikimedia topic model](https://meta.wikimedia.org/wiki/Machine_learning_models/Production/Language_agnostic_link-based_article_topic) · [Tile and record format](docs/data-format.md)

## Run the reader

Use Python 3.12 or later with uv and Node.js 24 with npm. The checked-in browser data is sufficient to explore the atlas and use the published index. From the repository directory run

```sh
uv sync --locked
npm ci
npm run dev
```

Open the address printed by Vite. Run `npm run build` for the deployable `dist/` directory. Run `npm test` and `uv run pytest` for the model, evidence and pipeline checks. For browser acceptance against a running reader use `npx playwright install chromium`, then `node scripts/check-browser.mjs http://127.0.0.1:5173/`. Set `ATLAS_CHROMIUM` to select a locally installed Chromium browser. The browser suite checks the mouse wheel, a two-finger touch gesture, keyboard controls, and recovery after a data-host interruption. [Public dataset](https://huggingface.co/datasets/BurnyCoder/visual-map-of-all-human-knowledge) · [Hugging Face collection](https://huggingface.co/collections/BurnyCoder/atlas-of-human-knowledge-6b0d3bf26e3219e3f3671419)

## Reproduce the snapshot and paper

The default bulk directory is `D:/AI/knowledge-atlas-20261101`. The downloader and parser can run in separate terminals and resume after interruption. Specify `--root` on another volume. Each XML shard has an upstream SHA-256. The search export has published file sizes and locally recorded SHA-256 hashes. The complete source receipt lists the URL, size and digest of every input. [Verified November inputs](results/source-manifest.json)

```powershell
uv run python -m knowledge_atlas.corpus_fetch
uv run python -m knowledge_atlas.corpus
uv run python -m knowledge_atlas.pack_reference
uv run python -m knowledge_atlas.pack --wait-complete
uv run python -m knowledge_atlas.pack_evaluate
uv run python scripts/qualitative_sources.py
uv run python -m knowledge_atlas.pack_review
uv run python scripts/report_atlas.py --sync-readme --date 2026-12-01
```

For the live local dashboard, first build the reader with `npm run build`, then run `uv run python -m knowledge_atlas.monitor --serve` and open its printed address. It refreshes transfer, verification and inclusion counts from the local manifests. GitHub Pages displays the timestamp of its most recently published checkpoint. [Reproduction details](docs/reproduction.md) · [Progress](reports/progress.md) · [Experiment ledger](reports/experiments/experiments.md)

## Release work

The dated release tracks the complete source inventory, coverage equality across the search, map, outline and cards, a held-out field comparison, and individual reviews of obscure and cross-field pages. Current completion and open work are recorded in the progress log. Article text credits Wikipedia contributors at each revision. Evidence from research archives has its own source and licensing information in the lesson. [Release status](reports/progress.md) · [Technical paper](reports/paper.pdf) · [Research summary](reports/summary.md) · [Wikipedia reuse terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use/en#7._Licensing_of_Content)

### Research follow-up

- [ ] Ask independent readers to assess the sampled placements and measure disagreement between reviewers.
- [ ] Test changes to biography and regional placement against a fresh reference set, retaining this edition as the baseline.
- [ ] Measure whether readers can find an unfamiliar topic and explain the evidence behind a cross-field connection.
