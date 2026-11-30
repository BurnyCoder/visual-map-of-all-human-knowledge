# Atlas of Human Knowledge

2026-12-01 · Results for the 2026-11-01 English Wikipedia edition.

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

## Intervention evidence

Layer 1, head 6 had the highest mean attention to the earlier follower (0.61249). Head 1 had the lowest (0.00031). The calibration uses 16 repeated sequences of length 24 before repetition, with seed 1847. [Published intervention implementation](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/389dc35/scripts/lesson_assets_induction.py) · [Archived intervention outputs](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/public/data/lessons/induction.json)

## Placement study

The frozen extraction contains 10,009 source entries from 11 subject lists, with 21 unparsed numbered lines. The final comparison first resolves pages, deduplicates identities and excludes layout seeds. [Frozen field crosswalk](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/docs/vital-crosswalk.json) · [Wikipedia contributors · Vital Articles](https://en.wikipedia.org/wiki/Wikipedia:Vital_articles/Level/4)

The seeded audit sampled 30 of 533,588 low-link pages, 30 of 3,484,073 multi-domain pages. Across stratum-specific reviews, 8 placements were judged misplaced, 3 relationships lacked support and 0 sources were missing. Pages appearing in both strata retain one judgment per stratum.

## Data delivery

The published probe on 2026-11-30 matched 25 of 25 queried titles in their archived map tiles. 154 of 154 recorded byte-range requests returned HTTP 206. The probed release version is `5380871823399a0671b8`. The probe checked 8 reverse links against their source revisions and canonical targets. With Twill withheld from the bundled catalog, 2 of 2 browser viewports opened its card from a rendered tile. In 2 of 2 overlapping-pin tests the reader opened an article beneath the top pin. [Public range and tile checks](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/release-http.json)

[Technical paper](paper.pdf) · [Experiment ledger](experiments/experiments.md) · [Methods review](reviews/methods.md) · [Reproduction](../docs/reproduction.md)
