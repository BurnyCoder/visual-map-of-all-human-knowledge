# Interactive lessons

Open a specialist route in the atlas and select a lesson. Its controls update an explanatory figure and a plain-language readout. **How it works** gives the equation, argument, measurement procedure, and scope of the example. The first source opens the article revision at the atlas cutoff. The lesson interface records Stroop responses in memory for the current session.

## Delivery and reproduction

The browser loads controls and calculations from the lesson modules. Empirical lessons request their corresponding local JSON only when opened. The public site serves these records anonymously. It also serves the mouse recording figure under the license indicated in its caption.

Run these commands from the repository root to regenerate empirical inputs and the fixed-checkpoint replay.

```powershell
uv run --no-project --python 3.12 scripts/lesson_assets.py
uv run --no-project --python 3.12 scripts/lesson_assets_induction.py
node --test tests/lessons.test.mjs
```

The extraction script keeps immutable upstream files and downloaded-input checksums. It defaults to the project's `D:\AI` cache on Windows and `.cache/atlas-lessons` elsewhere. Set `ATLAS_LESSON_CACHE` to select a different cache. On Windows the checkpoint script defaults its Hugging Face cache to the same project-specific bulk storage. It writes the replay and timestamped prompt/output logs. Each script declares its own Python dependencies using uv's inline metadata.

To exercise the actual UI, start the project development server, then run the browser check against its origin. Select an installed Chrome or Edge channel as needed.

```powershell
npm run dev -- --port 4198
uv run --no-project --python 3.12 scripts/lesson_assets_browsercheck.py http://127.0.0.1:4198 --channel chrome
```

The CLI accepts an optional `--result` path for a machine-readable record. By default it opens each lesson through the atlas library and returns through the lesson's navigation. The optional `--isolated` mode imports the same production entry point in a transient host. Both modes exercise controls, citation links, empirical assets, and viewport widths.

## Evidence records

| Lesson | What the figure shows | Source and interpretation |
|---|---|---|
| Gravitational waves | Public Hanford and Livingston strain at matching GPS times. The extractor selects the 32-second, 4096 Hz text releases, checks length and finiteness, applies a fourth-order Butterworth 35–250 Hz bandpass in both time directions, resamples to 1024 Hz, and retains the second centered on the event. | The display preserves relative time and polarity. Filtering and the finite display interval affect visual appearance. Discovery significance comes from the published detection analyses. [GWOSC strain releases](https://gwosc.org/eventapi/html/GWTC-1-confident/GW150914/v3/) · [Discovery paper](https://doi.org/10.1103/PhysRevLett.116.061102) |
| Reward prediction | A simulation produces signed errors for expected, late, and omitted reward. An independently displayed source figure contains actual mouse dopamine-axon fluorescence and licking measurements for odor–reward learning. The original figure compares predicted and unpredicted delivery across training days in two striatal regions. | The mouse measurement is axonal calcium fluorescence. Differences in species, task, measurement, and kinetics limit quantitative comparisons to a discrete error signal. Figure 3 is reproduced at reduced resolution with attribution to Menegas et al. [Original figure](https://doi.org/10.7554/eLife.21886.013) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [TD account](https://www.gatsby.ucl.ac.uk/~dayan/papers/sdm97.html) |
| Induction | A frozen, two-layer attention-only transformer receives fixed repeated-token prompts. A separate random-token calibration selects the final-block head whose attention most strongly targets the predicted follower, with the weakest-scoring head supplying a control intervention. The replay shows the intact, selected-ablation, and control-ablation probabilities and winning tokens. | The intervention zeros the head's vector at the final query position. A changed probability identifies a causal effect at this point on the tested prompt. The control tests component specificity under this selection rule. It does not match every property of the heads. [Checkpoint](https://huggingface.co/NeelNanda/Attn_Only_2L512W_C4_Code/tree/4fb5f8490562081b69a0139e0469f36e88fdb160) · [Induction-head study](https://transformer-circuits.pub/2022/in-context-learning-and-induction-heads/index.html) |
| Forecast replay | Three binary Good Judgment Project questions display the latest forecast per participant on the first recorded day on or after the official question start and before suspension. The archive aggregate is an unweighted mean. Each case retains its original wording, resolution rule, issue date, archived closure date, outcome, and sample size. | The binary Brier convention here is `(p − y)²`. The individual lessons illustrate scoring. The chosen historical cases do not support a general claim about forecaster skill. Raw participant IDs stay out of the browser dataset. [Good Judgment Project V1, CC0](https://doi.org/10.7910/DVN/BPCDH5) · [Brier score](https://en.wikipedia.org/wiki/Brier_score) |
| Scenario explorer | World primary energy and CO₂ emissions for three named REMIND-MAgPIE runs in the AR6 Scenarios Database. Each series carries the run ID, version, original model and scenario labels, original unit, and reported year/value pairs. | The archive query selects one model and multiple policy/budget assumptions. Components are directly comparable in the displayed units. These scenarios carry no sampling weights or event probabilities. [AR6 Scenarios Database](https://doi.org/10.5281/zenodo.7197970) · [IIASA explorer](https://data.ece.iiasa.ac.at/ar6/) |
| Stroop | A locally randomized session balances ink color across congruent and incongruent words. Correct-trial median time and accuracy are reported separately. | The browser timing includes motor input and device latency. The session is a personal demonstration. [Stroop's original paper](https://psychclassics.yorku.ca/Stroop/) |

## Model replay provenance

The calibration vocabulary excludes every token used in the held-out sequences. The first run halted when its overlap guard found an animal-name token in the calibration candidate pool. The corrected deterministic sampling procedure removes the protected IDs before drawing calibration sequences. The source was published before the rerun. Each replay contains the seed, checkpoint hash, tokenizer hash, selected head, control head, scores, input tokens, and responses. The third prompt illustrates an important distinction in reading the results. The expected continuation's probability can decrease even when its ranking improves because competing probabilities also change. The browser reads both probability and top-token identity from the archived numerical records.
