# AEGIS • Transaction review studio

**Synthetic payments · Education only**

Run a simulated payment review desk with limited capacity. Compare four approaches, choose a cutoff and replay six unseen days. Follow a payment through its prior account, device and recipient links. At the end, measure which labeled cases fell outside the queue.

## Launch

Extract the complete ZIP into a writable folder. Install Python 3.12 with Tk and pip. On first launch the starter creates a .venv environment and downloads NumPy, pandas, scikit-learn and their dependencies. Later launches can run offline.

- Windows — double-click **Start-Windows.bat**. If necessary, install Python 3.12 with Tcl/Tk support.
- Fedora — install the matching python3-tkinter package and run `python3.12 start.py` with a Python 3.12 interpreter.
- Manual — in an active virtual environment run `python -m pip install -r requirements.txt` followed by `python app.py`.

Use a window at least 1000 × 700. Alt + 1 through Alt + 8 switch screens. Double-click a row or select it and press Enter to open it.

## First investigation

1. Start with seed 42, Logistic, cutoff 50 and daily limit 12. Compare the accuracy of All clear with its recall. Why does it miss all 94 validation cases?
2. Click the review-capacity plot to try another limit. If editing the input fields, press Compare to update the chart. Choose a policy. Freeze & replay commits your choice for that seed.
3. Step through a payment, run the feed, pause, then advance to Day end. A new payment may displace a lower-scoring payment during the current day. Earlier days keep their final rankings.
4. In Review queue, double-click a payment. Compare its amount with the sender's past activity. Set a review state, write a note and **save it before navigating**. Open Link map and select a linked payment. Back returns to the previous link.
5. Finish advances directly through every remaining payment and reveals synthetic labels. Compare cases and labeled amounts inside and outside the queues. Inspect misses and false alerts.
6. In Reports export the completed experiment or make a local backup. In History generate seed 43 for another attempt, or double-click a saved run to resume. Reopening the same seed recomputes its original scores and checks the fingerprint.

## Scope and storage

All transactions and labels are simulated. No credentials, payment connections, real banking data or model APIs are used. AEGIS never takes action on a payment. It replays precomputed event-time scores. Queue coverage says nothing about money actually saved. The only supported scenario import is an AEGIS seed file.

The local SQLite database defaults to .aegis/studio.db under your home directory. Set AEGIS_HOME to use another folder. Use one instance at a time. Notes, exports and backups are plain text or unencrypted SQLite. Avoid entering sensitive information. Restore only trusted backups you created. Restore replaces the workspace and can rewind progress. A safety copy is made first.

## Project materials

- [Build prompt](AEGIS-build-prompt.md)
- [System design](ARCHITECTURE.md)
- [Synthetic dataset](DATASET.md)
- [Model card](MODEL_CARD.md)
- [Testing evidence](TESTING.md)
- [LevelUp mapping](ROADMAP_MAPPING.md)
- [Independent exercises](LEARNING_GUIDE.md)
- [Interview preparation](INTERVIEW_PREPARATION.md)

An AI-assisted learning project. Results on the included simulation do not establish effectiveness on real payments.
