The editorial preview resolves 334 of 334 IDs to a card, search entry, browse entry and selectable point. A complete, independently audited map of the snapshot is pending. 48 of 48 expected lesson journeys passed at 390 and 1100 CSS pixels. The map test log records 26 passes across 26 checks and 0 logged page errors. Its cases include browser history, keyboard entry and interrupted data requests. [Saved packaging manifests](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/tree/main/reports/experiments/records) · [Saved browser journeys](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/lesson-browser.json) · [Map navigation and recovery checks](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/atlas-browser.json)

| Release | Input IDs | Cards | Search | Browse | Map points |
| --- | --- | --- | --- | --- | --- |
| Editorial preview | 334 | 334 | 334 | 334 | 334 |
| Snapshot map | 7,257,042 | pending | pending | pending | pending |

The verified download contains 19 Wikipedia XML files and 66 search shards (88.70 GB compressed). The XML census identified 7,257,042 eligible articles and 12,092,063 redirect titles. [Verified source files and hashes](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/source-manifest.json) · [Article and redirect census](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/results/xml-census.json)

Across 19 completed workspace joins, the median elapsed time per article group was 10.80 minutes. The recorded range was 5.54 to 16.37 minutes. [Phase timings and storage conditions](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/reports/experiments/storage/experiment.md)

Held-out placement agreement and its paired confidence interval await the complete audited inventory. [Atlas preregistration](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/f2a47de/reports/preregistration.md) · [Placement evaluator and bootstrap](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/src/knowledge_atlas/pack_evaluate.py)

Suppressing the selected head reduced the repeated continuation's probability on 3 of 3 fixed prompts. [Archived intervention outputs](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/public/data/lessons/induction.json) · [Olsson et al. · induction heads](https://transformer-circuits.pub/2022/in-context-learning-and-induction-heads/index.html)

| Expected token | Intact | Selected head off | Control head off | Selected minus intact (pp) |
| --- | --- | --- | --- | --- |
| blue | 26.01% | 3.47% | 28.06% | -22.54 |
| bird | 18.31% | 0.35% | 21.85% | -17.96 |
| five | 23.31% | 13.71% | 21.84% | -9.59 |

On the sequence beginning “one, two, five”, the expected token “five” fell from 23.31% to 13.71% and became the top prediction. The original winner, “four”, lost more probability than the target. [Archived intervention outputs](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/public/data/lessons/induction.json)
