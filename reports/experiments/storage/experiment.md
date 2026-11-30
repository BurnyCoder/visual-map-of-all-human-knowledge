# Building and verifying article partitions

2026-11-30

The worker copied the XML database and the matching search extracts to the SSD, joined exact article revisions, and copied the result back to the bulk drive. It compared the source and output ID digests and reread the transferred bytes for a checksum. Durations are elapsed minutes. An em dash marks an unrecorded phase. [Raw partition timings and hashes](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/join-assist.jsonl) · [Verified workspace join](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/src/knowledge_atlas/corpus_local_join.py)

![Observed phase durations in minutes](../../../docs/figures/source-joins.svg)

| First page ID | Articles | Copy source inputs (min) | Join article revisions (min) | Independent XML census (min) | Transfer and verify (min) | Complete join (min) |
| --- | --- | --- | --- | --- | --- | --- |
| 80,168,734 | 288,031 | 4.20 | 1.30 | — | 5.37 | 10.86 |
| 75,691,485 | 279,165 | 4.39 | 1.35 | 0.05 | 0.29 | 6.08 |
| 71,248,854 | 274,317 | 4.20 | 1.40 | 0.08 | 0.23 | 5.91 |
| 67,100,833 | 293,847 | 3.84 | 1.47 | 0.03 | 0.21 | 5.54 |
| 62,793,778 | 302,833 | 4.13 | 1.46 | 2.34 | 2.40 | 10.33 |
| 58,091,703 | 332,911 | 4.59 | 1.68 | 0.02 | 0.08 | 6.36 |
| 10 | 346,381 | 9.63 | 2.61 | 2.19 | 1.94 | 16.37 |
| 53,377,744 | 367,346 | 4.64 | 1.77 | 2.16 | 3.28 | 11.85 |
| 1,108,872 | 482,500 | 7.22 | 3.15 | 1.70 | 0.51 | 12.59 |
| 48,234,153 | 378,411 | 5.10 | 1.90 | 2.96 | 1.29 | 11.26 |
| 3,856,168 | 468,159 | 6.05 | 2.83 | 0.13 | 1.57 | 10.58 |
| 43,447,717 | 350,333 | 4.45 | 1.75 | 0.02 | 0.08 | 6.30 |
| 38,775,513 | 416,439 | 4.94 | 2.01 | 3.47 | 1.92 | 12.34 |
| 7,952,928 | 459,195 | 6.20 | 2.64 | 0.15 | 2.27 | 11.27 |
| 33,726,593 | 421,191 | 5.05 | 2.10 | 2.03 | 1.56 | 10.74 |
| 13,004,135 | 462,395 | 5.67 | 2.48 | 0.01 | 2.74 | 10.90 |
| 28,635,111 | 404,386 | 5.20 | 2.11 | 2.98 | 0.51 | 10.80 |
| 18,449,444 | 494,631 | 5.54 | 2.51 | 2.41 | 0.53 | 11.00 |
| 23,662,497 | 434,571 | 5.40 | 2.25 | 0.02 | 0.10 | 7.76 |
