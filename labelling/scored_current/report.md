# Labelling results (current system, split=test)

Comments in scope: 224; annotators: A, B, C
Labels filled in: A 224, B 224, C 224

## Agreement between annotators
| Pair | Comments compared | Cohen's kappa | Meaning |
|---|---|---|---|
| A–B | 220 | 0.638 | substantial |
| A–C | 221 | 0.762 | substantial |
| B–C | 217 | 0.787 | substantial |

Fleiss' kappa (all three, 217 comments): **0.718** (substantial)

Gold labels (majority of annotators): 223; without a majority (excluded): 1
Gold distribution: positive 165, neutral 39, negative 19

## System sentiment accuracy
All languages (223 comments): accuracy **83.4%**, macro-F1 **0.718**

| Class | Precision | Recall | F1 | Comments |
|---|---|---|---|---|
| positive | 0.905 | 0.921 | 0.913 | 165 |
| neutral | 0.621 | 0.462 | 0.529 | 39 |
| negative | 0.615 | 0.842 | 0.711 | 19 |

| Language group | Comments | Accuracy | Macro-F1 |
|---|---|---|---|
| am | 99 | 86.9% | 0.753 |
| am-latn | 25 | 72.0% | 0.350 |
| en | 54 | 87.0% | 0.718 |
| other | 45 | 77.8% | 0.511 |

## Language detection
Agreed human language labels: 215; system correct: 176 (81.9%)
Human language labels: am 94, en 57, am-latn 28, emoji-only 19, om 8, mixed 5, other 4
