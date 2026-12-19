# AEGIS model card

**Synthetic payments · Education only**

The task is to select a small daily review queue from generated payments. It is a ranking exercise with a simulated outcome. Scores are uncalibrated and have no interpretation as a verified probability or decision about any person.

## Timing and features

Days 1–16 train the estimators. Day 17 simulates a delay in receiving labels. Days 18–23 are the validation period used to select a policy. Day 24 is another gap. Days 25–30 are replayed with the chosen policy. This estimates future behaviour for a mix of known and new accounts. It does not measure generalization solely to unseen accounts.

At payment time the model can see the current amount, device, sender, recipient and city. It receives transformed inputs only. These include log rupee amount, ratio to the median of up to 21 prior sender payments (capped at 25, neutral on first use), prior sender count in the preceding hour including the left boundary, unfamiliar device and city, prior distinct senders for this device and recipient, unfamiliar recipient, time before 06:00 IST and cold-start status. Raw IDs, labels and notes are excluded. A marker for an unfamiliar value requires some history.

## Comparison

- All clear assigns zero. Its high accuracy on rare outcomes illustrates a misleading benchmark.
- Signals is an additive illustrative score capped at one. See risk() for its weights. The score has no external validation.
- Logistic uses a training-only standard scaler and balanced class weights.
- Forest uses 56 balanced trees, depth eight, and a minimum of five samples per leaf.

Candidate settings are fixed. Compare the methods on validation before freezing. At each day end, select up to the configured limit of payments scoring at least the cutoff. A tie goes to the earlier sequence number. The active day is provisional. Previous review notes remain even if a later payment displaces an entry.

Precision, recall, F1 and accuracy use the capped queue as the predicted positive set. ROC-AUC and average precision use the raw rankings. Undefined rates appear as a dash. A missed case is any labeled positive outside the final daily queue. Value coverage counts labeled paise in the queue, independent of human decisions. No prevented-loss estimate is calculated.

## Reference validation

Seed 42 at a cutoff of 50% and 12 places per day yields 94 labeled positives. The all-clear baseline gets 96.3% accuracy with zero recall. Logistic selects 72 payments containing 35 positives. Its precision is 48.6%, recall 37.2%, and ROC-AUC approximately 0.907. These are validation results from the simulation. Try a different limit before choosing your replay.

Case explanations reset one feature at a time to its training median and report the largest absolute score change. Sensitivity can involve unrealistic combinations of related features. A link or score alone cannot prove misconduct.
