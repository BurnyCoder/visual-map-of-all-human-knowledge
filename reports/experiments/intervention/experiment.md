# Transformer copying intervention

2026-11-30

Layer 1, head 6 had the highest mean attention to the earlier follower (0.61249). Head 1 had the lowest (0.00031). The calibration uses 16 repeated sequences of length 24 before repetition, with seed 1847. [Olsson et al. · induction heads](https://transformer-circuits.pub/2022/in-context-learning-and-induction-heads/index.html) · [Nanda · fixed model weights](https://huggingface.co/NeelNanda/Attn_Only_2L512W_C4_Code/tree/4fb5f8490562081b69a0139e0469f36e88fdb160) · [Published intervention implementation](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/389dc35/scripts/lesson_assets_induction.py)

| Expected token | Intact | Selected head off | Control head off | Selected minus intact (pp) |
| --- | --- | --- | --- | --- |
| blue | 26.01% | 3.47% | 28.06% | -22.54 |
| bird | 18.31% | 0.35% | 21.85% | -17.96 |
| five | 23.31% | 13.71% | 21.84% | -9.59 |

Suppressing the selected head reduced the repeated continuation's probability on 3 of 3 fixed prompts. On the sequence beginning “one, two, five”, the expected token “five” fell from 23.31% to 13.71% and became the top prediction. The original winner, “four”, lost more probability than the target. [Archived intervention outputs](https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/public/data/lessons/induction.json)
