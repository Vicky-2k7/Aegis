# Architecture

```mermaid
flowchart TD
  A[Seed] --> B[Chronological payments]
  B --> C[Prior activity and rolling windows]
  C --> D[Training period]
  C --> E[Validation period]
  C --> F[Replay period]
  D --> G[Four scoring methods]
  G --> H[Policy comparison]
  E --> H
  H --> I[Freeze and checkpoint]
  F --> J[Replay cursor]
  I --> J
  J --> K[Rank by day]
  K --> L[Analyst reviews]
  K --> M[End-of-day evaluation]
  L --> N[Local report]
  M --> N
```

- transactions.py groups equal timestamps. It reads prior state for the entire group before applying any updates. A bounded deque holds 21 recent sender amounts. Another deque expires entries older than an hour. Sets track distinct associations. Link-map queries inspect only earlier timestamps.
- analysis.py trains on CPU and precomputes scores once per scenario. Daily selection sorts by descending score then ascending payment ID. For the capacity chart, each rank contributes to that limit and every larger limit. Cumulative totals avoid repeatedly fitting models or sorting 100 times.
- workspace.py persists frozen policy settings, a replay cursor, a reproducibility fingerprint, preferences and review state. A conditional SQL update rejects a stale checkpoint. A score fingerprint includes synthetic records, features and predictions rounded to ten decimal places. Reopen in the original environment if model versions cause mismatches.
- app.py owns Tk widgets, database operations and scheduled replay ticks. A single worker builds new scenarios. Cancellation is cooperative between computation stages. Navigation pauses playback. Restoring a trusted snapshot checks its structure and active experiment before replacement.
- Reports contain a timestamped CSV, Markdown summary and JSON metrics. CSV notes with spreadsheet formula prefixes receive a leading apostrophe. Export is available only after the final labels are revealed.

This is a single-user simulator. The local cursor is an educational boundary. A user with source and database access can read the generated labels directly. The app does not enforce production access control.
