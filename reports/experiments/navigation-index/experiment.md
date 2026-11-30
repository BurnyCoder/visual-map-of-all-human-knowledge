# Finding navigation pages in an article partition

2026-11-30

## Input and protocol

The private SSD image contained 378,411 articles and 712,986 redirects. Its SHA-256 was `c41386f75b4d1266108a4fbd7fc1487250d76c097283704be02ee07d80100ad8`. The source audit had already matched its canonical article IDs to the XML enumeration. [Workspace measurements](../../../results/navigation-index-benchmark.json)

Both query plans selected the same page IDs and revision IDs through the case-sensitive marker at the start of the article’s placement explanation. The control forced a table scan. The candidate let SQLite choose a partial index containing the page ID and revision ID of each marked row. The two query orders alternated on the same warmed image. Each duration includes reading the matching pairs into a Python set. [SQLite partial indexes](https://www.sqlite.org/partialindex.html) · [SQLite query plans](https://www.sqlite.org/eqp.html)

| Access path | Timed reads | Median seconds | Minimum seconds | Maximum seconds |
| --- | ---: | ---: | ---: | ---: |
| Table scan | 4 | 0.5260 | 0.4547 | 0.5417 |
| Partial index | 4 | 0.0167 | 0.0156 | 0.0178 |

Every query returned the same 13,640 page–revision pairs, with SHA-256 `81c0a095b521dc950574f61f83e24f16da0e6b56a052d058e09d048eadbec110`. A temporary marker appeared under both plans. Rolling back restored the original indexed result. The index added 266,240 bytes and took 0.887 seconds to construct. [Workspace measurements](../../../results/navigation-index-benchmark.json) · [SQLite savepoints](https://www.sqlite.org/lang_savepoint.html)

## Model of the break-even point

For construction cost *B*, table-scan time *S*, indexed-read time *I*, and *k* reads, the indexed route costs *B + kI* and the scan costs *kS*. The measured construction cost divided by the difference in median read times is 1.74 reads. Under those assumptions, 2 complete lookups pay for construction. This calculation holds per-read timing constant. File transfer, concurrent disk access, corrections and durable commits have separate costs. [Workspace measurements](../../../results/navigation-index-benchmark.json)

## Production verification on the bulk drive

The production verifier derives expected pairs from the source and compares them with the SQL result. It adds any missing markers transactionally, checks exact set equality and saves both hashes. The packer independently reads navigation status from every emitted card. The earlier table-scan observations cover different parts and workloads. [Earlier direct-verification intervals](../../../results/navigation-direct-first-wave.json) · [Exact verification](../../../src/knowledge_atlas/corpus_navigation_exact.py)

| First page ID | Articles | Access path | Corrected markers | Verified pairs | Initial SQL read (s) | Updates (s) | Final SQL read (s) | Complete verification (s) |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 7,952,928 | 459,195 | Partial index | 1,287 | 25,486 | 0.019 | 115.032 | 0.026 | 325.653 |
| 13,004,135 | 462,395 | Partial index | 1,950 | 26,967 | 0.025 | 245.353 | 0.039 | 320.241 |
| 18,449,444 | 494,631 | Partial index | 1,419 | 27,589 | 0.026 | 0.192 | 0.028 | 1.538 |
| 23,662,497 | 434,571 | Partial index | 1,599 | 22,259 | 0.026 | 0.126 | 0.027 | 1.236 |
| 28,635,111 | 404,386 | Partial index | 948 | 20,157 | 0.018 | 0.139 | 0.025 | 1.203 |
| 33,726,593 | 421,191 | Partial index | 907 | 23,201 | 0.025 | 0.264 | 0.032 | 1.399 |
| 38,775,513 | 416,439 | Partial index | 860 | 19,922 | 0.018 | 0.154 | 0.021 | 311.286 |

Complete time covers source selection, access to the final bulk-drive database, corrections, readback, durable commit and proof publication. These are field observations under concurrent load. A matched bulk-drive comparison would be needed to estimate the causal change in release time. [Bulk-drive receipts and pair digests](../../../results/navigation-index-bulk.json)

A future clean build could apply independently verified publisher category matches to the private workspace database before its first transfer. A separate read of the final bulk-drive SQL would still have to reproduce all expected page–revision pairs. This is a proposed test of write and commit costs. [Revision-matched category check](../../../src/knowledge_atlas/corpus_navigation_exact.py)
