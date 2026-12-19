"""Offline training and daily review simulation."""

import os

for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[var] = "1"
from concurrent.futures import CancelledError
import hashlib
import numpy as np
import pandas as pd
import sklearn
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score, average_precision_score
from transactions import DAY, NAMES, features, generate, require

METHODS = ("All clear", "Signals", "Logistic", "Forest")


def risk(x):
    return np.minimum(
        1.0,
        0.23 * x[:, 3]
        + 0.16 * x[:, 4]
        + 0.10 * x[:, 7]
        + 0.08 * x[:, 8]
        + 0.09 * np.minimum(x[:, 2], 2)
        + 0.19 * (x[:, 1] >= 3)
        + 0.18 * (x[:, 5] >= 6),
    )


def rank(ids, scores, days, threshold, budget):
    require(
        0 < threshold <= 1 and type(budget) is int and budget > 0, "Invalid policy."
    )
    chosen = []
    counts = {}
    flags = 0
    for i in sorted(ids, key=lambda j: (-scores[j], j)):
        if scores[i] < threshold:
            break
        flags += 1
        day = int(days[i])
        if counts.get(day, 0) < budget:
            chosen.append(int(i))
            counts[day] = counts.get(day, 0) + 1
    return chosen, flags


def assess(ids, scores, days, y, amounts, threshold, budget):
    ids = np.asarray(ids, dtype=int)
    require(len(ids) > 0, "Evaluation period is empty.")
    q, flags = rank(ids, scores, days, threshold, budget)
    truth = y[ids]
    pos = int(truth.sum())
    tp = int(y[q].sum())
    fp = len(q) - tp
    fn = pos - tp
    tn = len(ids) - pos - fp
    value = int(amounts[ids] @ truth)
    covered = int(amounts[q] @ y[q])
    defined = len(set(truth)) == 2
    return dict(
        n=len(ids),
        positive=pos,
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        flags=flags,
        selected=len(q),
        fraud_paise=value,
        reviewed_paise=covered,
        missed_paise=value - covered,
        accuracy=(tp + tn) / len(ids),
        precision=tp / len(q) if q else None,
        recall=tp / pos if pos else None,
        f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        auc=float(roc_auc_score(truth, scores[ids])) if defined else None,
        ap=float(average_precision_score(truth, scores[ids])) if defined else None,
    )


class Experiment:
    def __init__(self, seed, stop=None):
        def check():
            if stop and stop.is_set():
                raise CancelledError()

        self.seed = seed
        check()
        self.rows = generate(seed)
        check()
        frame, self.medians = features(self.rows)
        self.x = frame.to_numpy()
        self.y = np.array([x.label for x in self.rows], dtype=np.int64)
        self.days = np.array([x.day for x in self.rows])
        self.amounts = np.array([x.amount for x in self.rows], dtype=np.int64)
        self.training = np.flatnonzero(self.days < 16)
        self.validation = np.flatnonzero((self.days >= 17) & (self.days < 23))
        self.start = int(np.searchsorted(self.days, 24))
        self.size = len(self.rows) - self.start
        self.refs = np.median(self.x[self.training], axis=0)
        self.versions = dict(
            sklearn=sklearn.__version__, numpy=np.__version__, pandas=pd.__version__
        )
        self.models = {
            "Logistic": make_pipeline(
                StandardScaler(),
                LogisticRegression(
                    class_weight="balanced", max_iter=600, random_state=42
                ),
            ),
            "Forest": RandomForestClassifier(
                n_estimators=56,
                max_depth=8,
                min_samples_leaf=5,
                class_weight="balanced",
                random_state=42,
            ),
        }
        self.scores = {"All clear": np.zeros(len(self.rows)), "Signals": risk(self.x)}
        for name, model in self.models.items():
            check()
            model.fit(self.x[self.training], self.y[self.training])
            self.scores[name] = model.predict_proba(self.x)[:, 1]
        check()
        self.key = hashlib.sha256(
            repr(self.rows).encode()
            + self.x.tobytes()
            + b"".join(a.round(10).tobytes() for a in self.scores.values())
        ).hexdigest()

    def stats(self, kind, cut, limit, final=False):
        ids = np.arange(self.start, len(self.rows)) if final else self.validation
        return assess(
            ids, self.scores[kind], self.days, self.y, self.amounts, cut, limit
        )

    def curve(self, kind, threshold):
        # Each row enters the queue at its within-day rank.
        ids = self.validation
        scores = self.scores[kind]
        count = np.zeros(100, dtype=int)
        cases = np.zeros(100, dtype=int)
        for day in np.unique(self.days[ids]):
            group = [i for i in ids if self.days[i] == day and scores[i] >= threshold]
            top = sorted(group, key=lambda i: -scores[i])[:100]
            count[: len(top)] += 1
            cases[: len(top)] += self.y[top]
        positive = int(self.y[ids].sum())
        return [
            dict(
                recall=k / positive if positive else None,
                precision=k / n if n else None,
            )
            for k, n in zip(cases.cumsum(), count.cumsum())
        ]

    def sensitivity(self, i, kind):
        if kind == "All clear":
            return "Baseline always assigns zero."
        variants = np.tile(self.x[i], (len(NAMES), 1))
        np.fill_diagonal(variants, self.refs)
        delta = (
            risk(variants)
            if kind == "Signals"
            else self.models[kind].predict_proba(variants)[:, 1]
        ) - self.scores[kind][i]
        k = int(abs(delta).argmax())
        if abs(delta[k]) < 0.0005:
            return "No material change when single inputs are reset to their training medians."
        return f"{NAMES[k]} at training median changes the score by {delta[k]*100:+.1f} points. Sensitivity only."

    def links(self, i):
        x = self.rows[i]
        prior = [p for p in self.rows[:i] if p.time < x.time]
        return {
            name: [
                p.id for p in reversed(prior) if getattr(p, name) == getattr(x, name)
            ]
            for name in ("sender", "device", "recipient")
        }
