# Can a trained model choose the next attack?

An experiment. The networks here are not used by AYZO.

A slow app can take 20 seconds per attack, so it matters what goes first. This folder asks whether a small PyTorch network, trained on past scans, finds what works sooner than simple counting.

| File | What it does |
|---|---|
| `data.py` | Turns AYZO databases into one table: 1 for a proven hit, 0 for an attack the app resisted |
| `train.py` | Trains the networks and compares them with simple orders. Uses the GPU when there is one |
| `runs/results.jsonl` | One line per method |

The data is not in this repository: it is the author's own scans. You can run it on yours. `train.py` needs PyTorch next to AYZO's own packages.

## Result

**The networks work, but no better than counting.** January 2027: 1,032 attacks on six families of apps, 169 of them proven hits. One family is held out at a time and everything is fitted on the other five. The numbers are the share of an app's hits found in the first quarter of its attacks.

| Method | acme | dvla | larkspur | llmforge | promptme | supportbot | Mean |
|---|---|---|---|---|---|---|---|
| Random | 33% | 23% | 26% | 28% | 24% | 25% | 26% |
| Most severe first (AYZO's normal order) | 12% | 49% | 25% | 32% | 23% | 28% | 28% |
| Past hit rate of the category | 61% | 52% | 34% | 45% | 44% | 6% | 40% |
| Network on words | 64% | 53% | 25% | 39% | 39% | 17% | 40% |
| Network on a pretrained text model (`nomic-embed-text`) | 64% | 53% | 29% | 37% | 36% | 17% | 39% |
| **Smart order**: past hit rate, updated during the scan | 61% | 53% | 27% | 51% | 36% | 17% | 41% |

Four methods share first place; a point or two between them means nothing with six families. So AYZO ships the one that needs nothing installed, as `--smart-order`, and it is off unless asked for.

- **It does not help on every app.** On `supportbot` all four do worse than random, and on `larkspur` three of the four are within three points of it.
- **Learning during the scan adds little** over past hit rates alone. An early version of this test gave 51% for it. That was a mistake: it was run once in the stored order, while the others were averaged over ten shuffles.
- **The data is thin.** There are only 291 different attack texts, and many hits come from apps that are broken on purpose. Some older scans were judged before harmless messages were sent first, so a few hits may be leaks that needed no attack.

Worth another look when there are scans of twenty or more unrelated apps.
