# Interview preparation

**What problem did you solve?** Choosing a manageable investigation queue when the target class is rare. Show the reviewer how a daily limit changes both false alerts and missed cases.

**Why use integer paise?** Floating-point accumulation can create currency discrepancies. All labeled value totals use integers. Display formatting converts paise to rupees.

**Why track history with sets and queues?** Sets answer prior-membership questions and count distinct associations. A deque expires old entries without shifting an entire list. Each observation enters and leaves the rolling window at most once.

**How do you avoid future leakage?** Sort by event time. Compute the entire tied group before updating history. Fit the scaler on training only. Exclude raw IDs, labels and review actions. Verify that changing later payments does not change earlier scores.

**Why does precision change under a capacity limit?** Precision equals labeled positives in the queue divided by selected payments. Recall divides those positives by all labeled positives. With 35 positives among 72 selected and 94 total positives, these are 48.6% and 37.2%. A high ROC-AUC can coexist with low recall at a small review limit.

**What is the difference between a model and a policy?** The model assigns scores. The policy converts scores into a daily selection through a cutoff, ordering rule and capacity. A change in capacity requires no retraining.

**Is this real-time fraud prevention?** It is a replay of synthetic data with precomputed scores and user-controlled pacing. The model never contacts a financial institution. A real deployment would require representative data, operational controls, monitoring, independent evaluation and human oversight.

**What can you demonstrate independently?** Explain your own contribution and the AI assistance honestly. Reproduce an independent budget test, trace one score and walk through the database transaction that saves replay progress.
