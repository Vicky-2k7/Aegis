"""Fictional transactions and causal feature construction."""

from collections import defaultdict, deque
from dataclasses import dataclass
from itertools import groupby
from datetime import datetime, timedelta
from pathlib import Path
import json, random, math, statistics
import pandas as pd

NOTICE = "Synthetic payments · Education only"
DAY = 86400
ORIGIN = datetime(2025, 7, 1)
CITIES = [
    "Chennai",
    "Hyderabad",
    "Pune",
    "Kochi",
    "Delhi",
    "Mumbai",
    "Jaipur",
    "Kolkata",
]
NAMES = [
    "Log amount",
    "Spend ratio",
    "Prior hour",
    "New device",
    "New city",
    "Device users",
    "Recipient reach",
    "New recipient",
    "Night",
    "Cold start",
]


def require(test, msg):
    if not test:
        raise ValueError(msg)


def configuration(seed):
    require(
        type(seed) is int and 0 <= seed <= 999999,
        "Enter a whole seed between 0 and 999999.",
    )
    return {"format": "AEGIS-1", "seed": seed, "notice": NOTICE}


def load_seed(path):
    p = Path(path)
    require(p.stat().st_size <= 512, "Only small AEGIS seed files are supported.")

    def pairs(items):
        require(len(items) == len(dict(items)), "Repeated JSON key.")
        return dict(items)

    obj = json.loads(p.read_text(encoding="utf8"), object_pairs_hook=pairs)
    require(
        type(obj) is dict and obj == configuration(obj.get("seed")),
        "Choose an exported AEGIS-1 scenario. No bank records.",
    )
    return obj["seed"]


def when(sec):
    return (ORIGIN + timedelta(seconds=int(sec))).strftime("%d %b  %H:%M:%S")


def money(paise):
    return f"INR {int(paise)//100:,}.{int(paise)%100:02d}"


@dataclass(frozen=True)
class Payment:
    id: int
    time: int
    sender: str
    recipient: str
    device: str
    city: str
    amount: int
    label: int

    @property
    def day(self):
        return self.time // DAY


def generate(seed):
    configuration(seed)
    r = random.Random(seed)
    people = [
        (r.choice(CITIES), r.uniform(5.4, 8.1), r.randrange(180)) for _ in range(500)
    ]
    rows = []
    for day in range(30):
        for _ in range(r.randint(380, 490)):
            u = r.randrange(300 + day * 6)
            home, typical, usual = people[u]
            fraud = r.random() < 0.036
            unusual = fraud or r.random() < 0.06
            hour = (
                r.randrange(24)
                if r.random() < (0.68 if fraud else 0.22)
                else r.randrange(7, 23)
            )
            sec = day * DAY + hour * 3600 + r.randrange(3600)
            city = (
                r.choice(CITIES) if r.random() < (0.64 if unusual else 0.055) else home
            )
            device = (
                r.randrange(500, 520)
                if r.random() < (0.44 if fraud else 0.018)
                else (
                    r.randrange(500) if r.random() < (0.55 if unusual else 0.05) else u
                )
            )
            payee = (
                r.randrange(180, 200)
                if r.random() < (0.40 if fraud else 0.026)
                else (r.randrange(260) if r.random() < 0.43 else usual)
            )
            amount = max(
                100,
                int(100 * math.exp(r.gauss(typical + (0.95 if unusual else 0), 0.86))),
            )
            rows.append(
                (
                    sec,
                    f"A{u:03}",
                    f"R{payee:03}",
                    f"D{device:03}",
                    city,
                    amount,
                    int(fraud),
                )
            )
    return [
        Payment(i, *row) for i, row in enumerate(sorted(rows, key=lambda row: row[0]))
    ]


def features(rows):
    rows = sorted(rows, key=lambda x: (x.time, x.id))
    require(len(rows) == len({x.id for x in rows}), "Duplicate payment ID.")
    users = defaultdict(lambda: (deque(maxlen=21), deque(), set(), set(), set()))
    device_users = defaultdict(set)
    recipients = defaultdict(set)
    data = []
    medians = []
    for sec, group in groupby(rows, key=lambda x: x.time):
        batch = list(group)
        for x in batch:
            require(
                type(x.amount) is int and x.amount > 0, "Positive whole paise required."
            )
            amounts, recent, devices, cities, known = users[x.sender]
            while recent and recent[0] < sec - 3600:
                recent.popleft()
            base = statistics.median(amounts) if amounts else None
            medians.append(base)
            data.append(
                [
                    math.log1p(x.amount / 100),
                    min(25, x.amount / base) if base else 1,
                    len(recent),
                    int(bool(devices) and x.device not in devices),
                    int(bool(cities) and x.city not in cities),
                    len(device_users[x.device]),
                    len(recipients[x.recipient]),
                    int(bool(known) and x.recipient not in known),
                    int(sec % DAY < 21600),
                    int(not amounts),
                ]
            )
        for x in batch:
            amounts, recent, devices, cities, known = users[x.sender]
            amounts.append(x.amount)
            recent.append(sec)
            devices.add(x.device)
            cities.add(x.city)
            known.add(x.recipient)
            device_users[x.device].add(x.sender)
            recipients[x.recipient].add(x.sender)
    return pd.DataFrame(data, index=[p.id for p in rows], columns=NAMES), medians
