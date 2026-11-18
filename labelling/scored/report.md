# Labelling results (system at export time)

Comments in scope: 1500; annotators: A, B, C
Labels filled in: A 1500, B 1500, C 1500

## Agreement between annotators
| Pair | Comments compared | Cohen's kappa | Meaning |
|---|---|---|---|
| A–B | 1461 | 0.740 | substantial |
| A–C | 1470 | 0.772 | substantial |
| B–C | 1451 | 0.827 | almost perfect |

Fleiss' kappa (all three, 1451 comments): **0.776** (substantial)

Gold labels (majority of annotators): 1472; without a majority (excluded): 13
Gold distribution: positive 1130, neutral 247, negative 95

## System sentiment accuracy
All languages (1472 comments): accuracy **64.6%**, macro-F1 **0.569**

| Class | Precision | Recall | F1 | Comments |
|---|---|---|---|---|
| positive | 0.950 | 0.618 | 0.749 | 1130 |
| neutral | 0.320 | 0.842 | 0.464 | 247 |
| negative | 0.517 | 0.474 | 0.495 | 95 |

| Language group | Comments | Accuracy | Macro-F1 |
|---|---|---|---|
| am | 657 | 72.6% | 0.616 |
| am-latn | 170 | 41.8% | 0.343 |
| en | 366 | 85.5% | 0.760 |
| other | 279 | 32.3% | 0.202 |

## Language detection
Agreed human language labels: 1468; system correct: 1152 (78.5%)
Human language labels: am 614, en 389, am-latn 209, emoji-only 114, mixed 55, other 46, om 36, ti 5
