# Packing and verifying a bounded source slice

2026-11-30

The sample took the first 15,000 source articles by ID from `part-048234153.sqlite`, added 334 editorial landmarks, and included 8,201 redirect titles. Both trials verified the same 15,334 article IDs in cards, search, browse and maximum-zoom map tiles at level 10. The first run finished before the benchmark code was pushed. The second repeated the published procedure under the same host workload policy. [Published slice and timing procedure](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/bcd871c/src/knowledge_atlas/pack_benchmark.py) · [First SSD packing run](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/pack-mechanical-slice-prepublication.json) · [Repeated SSD packing run](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/pack-mechanical-slice.json)

| Phase | First wall (s) | First process CPU (s) | Repeat wall (s) | Repeat process CPU (s) |
| --- | --- | --- | --- | --- |
| Verify source | 0.016 | 0.016 | 0.017 | 0.016 |
| Place articles and resolve redirects | 0.789 | 0.781 | 0.762 | 0.750 |
| Write cards, search and browse | 1.569 | 1.469 | 1.543 | 1.516 |
| Draw map tiles | 0.825 | 0.781 | 0.838 | 0.812 |
| Read back and verify every article | 2.557 | 1.312 | 1.525 | 1.219 |
| Build and verify family links | 1.811 | 0.484 | 0.801 | 0.594 |
| Complete packing run | 7.683 | 4.953 | 5.574 | 4.969 |
