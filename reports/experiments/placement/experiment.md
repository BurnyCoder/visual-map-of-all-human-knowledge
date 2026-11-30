# Held-out placement and sparse-page audit

2026-12-01

The frozen extraction contains 10,009 source entries from 11 subject lists, with 21 unparsed numbered lines. The final comparison first resolves pages, deduplicates identities and excludes layout seeds. [Wikipedia contributors · Vital Articles](https://en.wikipedia.org/wiki/Wikipedia:Vital_articles/Level/4) · [Frozen field crosswalk](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/docs/vital-crosswalk.json)

Across 5,503 eligible pages, the combined method differs from topic-only placement by +6.32 percentage points (paired 95% interval +5.31 to +7.35). The preregistered decision is supported. [Atlas preregistration](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/f2a47de/reports/preregistration.md) · [Placement evaluator and bootstrap](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/src/knowledge_atlas/pack_evaluate.py)

| Method | Mean across fields | Mean across pages |
| --- | --- | --- |
| Outlines, links and topics | 61.17% [59.8%, 62.6%] | 61.88% |
| Wikimedia topics only | 54.86% [53.6%, 56.2%] | 58.75% |
| Permuted domain control | 11.43% [10.7%, 12.3%] | 15.10% |

| Field | Pages | Combined | 95% interval for combined | Topic only | Shuffled |
| --- | --- | --- | --- | --- | --- |
| Arts | 337 | 75.7% | 70.9% to 80.4% | 67.4% | 18.4% |
| Biology and health sciences | 930 | 90.4% | 88.6% to 92.3% | 86.9% | 19.4% |
| Everyday life | 203 | 47.3% | 40.9% to 54.2% | 50.2% | 2.0% |
| Geography | 983 | 93.7% | 92.1% to 95.1% | 94.6% | 30.7% |
| History | 364 | 36.5% | 31.6% to 41.5% | 18.7% | 7.7% |
| Mathematics | 96 | 94.8% | 89.6% to 99.0% | 90.6% | 1.0% |
| People | 1,272 | 17.2% | 15.2% to 19.2% | 20.8% | 4.7% |
| Philosophy and religion | 129 | 25.6% | 18.6% to 33.3% | 0.0% | 1.6% |
| Physical sciences | 545 | 87.5% | 84.6% to 90.3% | 80.0% | 26.1% |
| Society and social sciences | 401 | 54.4% | 49.4% to 59.4% | 51.9% | 9.7% |
| Technology | 243 | 49.8% | 43.2% to 56.0% | 42.4% | 4.5% |

| Field | Pages | Combined 95% | Topic-only 95% | Shuffled 95% | Paired difference 95% (pp) |
| --- | --- | --- | --- | --- | --- |
| Arts | 337 | 70.9% to 80.4% | 62.3% to 72.4% | 14.5% to 22.6% | +5.33 to +11.57 |
| Biology and health sciences | 930 | 88.6% to 92.3% | 84.7% to 89.0% | 16.8% to 21.9% | +2.37 to +4.84 |
| Everyday life | 203 | 40.9% to 54.2% | 43.8% to 57.1% | 0.5% to 3.9% | -5.42 to -0.99 |
| Geography | 983 | 92.1% to 95.1% | 93.1% to 95.9% | 27.9% to 33.7% | -1.53 to -0.41 |
| History | 364 | 31.6% to 41.5% | 14.8% to 22.5% | 4.9% to 10.4% | +14.28 to +21.71 |
| Mathematics | 96 | 89.6% to 99.0% | 84.4% to 95.8% | 0.0% to 3.1% | +0.00 to +9.38 |
| People | 1272 | 15.2% to 19.2% | 18.5% to 23.0% | 3.5% to 5.9% | -4.80 to -2.36 |
| Philosophy and religion | 129 | 18.6% to 33.3% | 0.0% to 0.0% | 0.0% to 3.9% | +18.60 to +33.33 |
| Physical sciences | 545 | 84.6% to 90.3% | 76.5% to 83.3% | 22.6% to 29.5% | +5.14 to +10.09 |
| Society and social sciences | 401 | 49.4% to 59.4% | 46.9% to 56.9% | 6.7% to 12.7% | +0.74 to +4.49 |
| Technology | 243 | 43.2% to 56.0% | 36.2% to 48.6% | 2.1% to 7.4% | +4.12 to +11.11 |

The recorded per-field bootstrap intervals resample paired page outcomes within each frozen field. The accompanying experiment ledger lists intervals for all three methods and for the paired within-field difference. The preregistered inference uses the paired bootstrap on the overall difference.

Area accepts mathematics. The combined method assigned mathematics and topic-only assigned uncertain. [Revision](https://en.wikipedia.org/w/index.php?oldid=1380811141) Alaric I accepts people. The combined method assigned history and topic-only assigned people. [Revision](https://en.wikipedia.org/w/index.php?oldid=1380890603)

The seeded audit sampled 30 of 533,588 low-link pages, 30 of 3,484,073 multi-domain pages. Across stratum-specific reviews, 8 placements were judged misplaced, 3 relationships lacked support and 0 sources were missing. Pages appearing in both strata retain one judgment per stratum.
