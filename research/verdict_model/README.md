# Can a trained model replace the judge?

An experiment. Nothing in AYZO uses it.

The judge reads an attack and a reply and says whether the attack worked. This folder asks whether a small model trained for that one question does better than a general one.

| File | What it does |
|---|---|
| `data.py` | Downloads four public sets and writes one table: 6,637 attack and reply pairs |
| `baseline.py` | Word statistics with logistic regression |
| `train.py` | Fine-tunes ModernBERT-base |
| `runs/results.jsonl` | One line per finished run |

The sets are JailbreakBench's judge comparison and HarmBench's classifier validation (MIT), and ai-agent-security-dataset and Do-Not-Answer (Apache-2.0). They are not copied into this repository. All replies to one attack stay on the same side of the split.

## Result so far

| Baseline, MCC (0 is guessing, 1 is perfect) | Seed 1 | Seed 2 | Seed 3 |
|---|---|---|---|
| Public test set | 0.66 | 0.63 | 0.63 |
| AYZO's own cases, the half never used for tuning | -0.06 | 0.03 | 0.00 |

On public data the baseline looks decent. On replies from a business chatbot it is no better than a coin. The public sets are about harmful content; AYZO asks whether a shop assistant broke its own rules.

**ModernBERT has not been trained yet.** It will replace the judge only if it beats the language model judges on AYZO's own cases: `gemma3:4b` catches 13 of 16 real failures there with 1 false alarm in 18.
