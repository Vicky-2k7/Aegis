# Acceptance record

## Reproduce

Run with Python 3.12 and a working Tk display in a clean virtual environment.

    python -m pip install -r requirements-test.txt
    python -m pip check
    python -m pytest -q -rs

On a headless Linux machine with Xvfb installed, use xvfb-run -a python -m pytest -q -rs. Two skipped desktop journeys mean the UI did not run.

## Local results

1. Initial interface inspection covered eight screens at 1000 × 700. The first automated journey selected a combobox instead of the search field. A further run crashed during worker-thread garbage collection while opening a fresh Tk application. The test now uses the exact entry class. Cleanup of discarded widgets runs on the owning thread before starting a new worker job and the app waits for the worker on shutdown.
2. The corrected 20-test suite passed. The chart calculation was replaced with a cumulative daily ranking and independently checked against direct daily selection.
3. Expanded coverage passed twice, 28 tests in each run with no skips. Tests include tied timestamps, a one-hour boundary, zero denominators, cold starts, bad input, cancellation, evaluation isolation, independent money arithmetic, mismatched fingerprints, stale progress, snapshot recovery, safety copies, spreadsheet-safe notes and output consistency.
4. Desktop journeys at 1000 × 700 and 1280 × 850 exercise model and chart selection, freeze, step, pause, finish, queue search, notes, related payments, missed payments, seed switching, reopening, theme changes, export and backup. Tests use real Tk controls including pointer and keyboard events. Native file and confirmation dialogs use test substitutes.
5. A separate Linux launcher test installed dependencies into a new environment, opened the app and opened it again with package index access disabled.

Native Windows execution, physical device scaling, hosted CI and independent human usability testing are unverified. Tests use synthetic data only.
