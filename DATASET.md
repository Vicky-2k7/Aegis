# Fictional transaction data

The generator in transactions.py accepts an integer seed from 0 to 999999. All rows are invented locally using a seeded Python random stream. There is no imported customer dataset. Each of 30 days contains 380–490 payments. Activity starts on 1 July 2025 IST and timestamps are whole seconds. The number of possible senders grows across the month.

| Field | Meaning |
|---|---|
| id | Zero-based chronological sequence with a stable order for ties |
| time | Seconds since the start of the simulation in IST |
| sender, recipient, device | Separate fictional namespaces A, R and D |
| city | Simulated transaction location |
| amount | Positive integer paise |
| label | Simulated class, 1 for the target class and 0 otherwise |

The generator draws a rare target class with probability 0.036, then samples overlapping behaviour patterns. Ordinary transactions can have atypical amounts, cities and shared devices. These invented correlations make the exercise learnable. The model may learn artifacts of the simulator.

The seed file has exactly format, seed and notice fields. It is capped at 512 bytes. Unknown keys, duplicate keys, unsupported formats and out-of-range seeds are rejected. No transaction upload is provided. Amounts are aggregated as integers, with conversion to rupees only for display. The median reference for an even-length history can lie between two paise and is rounded for display.

Seed 42 produces 13,149 payments. There are 7,026 training, 2,571 validation and 2,698 replay payments. The remaining 854 payments belong to label-delay gaps. Their observed activity can inform later histories without using their labels to train the model.
