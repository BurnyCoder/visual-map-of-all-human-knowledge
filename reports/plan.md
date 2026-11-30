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
