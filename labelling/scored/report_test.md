# Labelling results (system at export time, split=test)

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
All languages (223 comments): accuracy **65.5%**, macro-F1 **0.587**

| Class | Precision | Recall | F1 | Comments |
|---|---|---|---|---|
| positive | 0.946 | 0.642 | 0.765 | 165 |
| neutral | 0.323 | 0.769 | 0.455 | 39 |
| negative | 0.556 | 0.526 | 0.541 | 19 |

| Language group | Comments | Accuracy | Macro-F1 |
|---|---|---|---|
| am | 99 | 67.7% | 0.550 |
| am-latn | 25 | 40.0% | 0.272 |
| en | 55 | 90.9% | 0.830 |
| other | 44 | 43.2% | 0.252 |

## Language detection
Agreed human language labels: 215; system correct: 177 (82.3%)
Human language labels: am 94, en 57, am-latn 28, emoji-only 19, om 8, mixed 5, other 4
