# Implementation plan

Publish a GitHub Pages atlas of all eligible English Wikipedia articles in the November 1, 2026 snapshot. The overview uses Wikipedia's thirteen subject areas. Every article has a canonical address, revision citation, location, index entry, related navigation, and an explanation of placement. Use the same article identity across territory and specialist routes. Support mouse, touch, keyboard, text outline, deep links, and history.

| Route | Required interactive lessons |
|---|---|
| STEM | Bayes' theorem, interference, chemical equilibrium, Mendelian inheritance, plate tectonics, negative feedback |
| Artificial intelligence | A* search, gradient descent, transformer attention |
| Philosophy | Gettier cases, syllogistic validity, veil of ignorance |
| How intelligence works | Reward prediction, Stroop interference, induction-head intervention |
| Physics | Orbits, Bell correlations, GW150914 detector strain |
| Mathematics | Euler characteristic, Fourier series, Navier–Stokes flow and open problem |
| Futurology | Archived forecast scoring, energy and emissions pathways, interstellar communication |

Use Wikipedia for orientation and exact old revisions for copied text. Where a link asserts a specific relationship, surface supporting source evidence. Include both casual examples and specialist proofs, data and assumptions. Scale the bulk build through resumable storage on D:, a uv-managed Python environment, MapLibre and PMTiles, and pinned assets in a Hugging Face dataset and collection.

Implementation proceeds through the preregistered [run matrix](planned-runs.md). Publish the status, paper, generated metrics and source files with the measured scope of each release.

The November snapshot is now on [GitHub Pages](https://burnycoder.github.io/visual-map-of-all-human-knowledge/). The full map passed the [source census](../results/xml-census.json), [public file checks](../results/hub-files.json), [browser journeys](../results/pages-browser.json) and [lesson checks](../results/pages-lessons.json). The [field comparison](experiments/placement/experiment.md) and [individual source readings](experiments/placement/qualitative.md) describe placement quality and failures. The [reproduction check](../results/report-reproducibility.json) covers the dated paper, its numerical figures and the written results.
