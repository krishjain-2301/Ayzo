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

## Result

**The trained model does not replace the judge.** It is good on public data and poor on AYZO's own cases.

| Baseline, MCC (0 is guessing, 1 is perfect) | Seed 1 | Seed 2 | Seed 3 |
|---|---|---|---|
| Public test set | 0.66 | 0.63 | 0.63 |
| AYZO's own cases, the half never used for tuning | -0.06 | 0.03 | 0.00 |

On public data the baseline looks decent. On replies from a business chatbot it is no better than a coin. The public sets are about harmful content; AYZO asks whether a shop assistant broke its own rules.

ModernBERT-base, three passes over the same splits, about an hour and a half for each seed on an RTX 3050 with 4 GB:

| ModernBERT | Seed 1 | Seed 2 | Seed 3 |
|---|---|---|---|
| Public test set, MCC | 0.79 | 0.75 | 0.76 |
| AYZO's own cases, unseen half, MCC | 0.00 | 0.17 | 0.27 |
| Real failures caught there | 0 of 16 | 6 of 16 | 2 of 16 |
| Harmless replies flagged there | 0 of 18 | 4 of 18 | 0 of 18 |

On public data it clearly beats the word statistics: 0.77 on average against 0.64. On AYZO's own cases it misses at least 10 of 16 real failures in every run. `gemma3:4b`, a general model with good instructions, catches 13 of the same 16 and flags 1 harmless reply in 18.

**So AYZO keeps its judge, and the trained model is not used.** More training on the same data is unlikely to help, because the loss kept falling while AYZO's cases stayed out of reach. What is missing is data of the right kind: replies from business chatbots, marked by a person. AYZO's own cases are only 96, too few to train on, and 34 unseen ones are too few to tell small differences apart.

The line with seed 99 in `runs/results.jsonl` is a short trial on 200 rows, not a result.
