import sqlite3, csv, json
from pathlib import Path
from contextlib import closing
from datetime import datetime
from analysis import METHODS, rank
from transactions import NOTICE, require, money, when, configuration

STATES = ["Open", "Investigating", "Cleared", "Escalated"]


class Workspace:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.executescript("""
        create table if not exists runs(seed integer primary key,fingerprint text,method text,cut integer,capacity integer,cursor integer,size integer,created default current_timestamp);
        create table if not exists reviews(seed integer,idx integer,state text,note text,primary key(seed,idx));
        create table if not exists prefs(k text primary key,v text);
        """)

    def pref(self, k, default):
        r = self.db.execute("select v from prefs where k=?", (k,)).fetchone()
        return r[0] if r else default

    def set(self, k, v):
        with self.db:
            self.db.execute("insert or replace into prefs values(?,?)", (k, str(v)))

    def history(self):
        return self.db.execute(
            "select seed,method,cut,capacity,cursor,size,created from runs order by created desc"
        ).fetchall()

    def backup(self, path):
        p = Path(path)
        require(p.suffix == ".db", "Choose a new .db file.")
        p.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(p)) as target:
            self.db.backup(target)
            require(
                target.execute("pragma integrity_check").fetchone()[0] == "ok",
                "Backup check failed.",
            )

    def restore(self, path, build):
        p = Path(path).resolve()
        require(p != self.path.resolve(), "Choose a separate trusted snapshot.")
        with closing(sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)) as src:
            require(
                src.execute("pragma integrity_check").fetchone()[0] == "ok",
                "Damaged snapshot.",
            )
            for table in ["runs", "prefs", "reviews"]:
                q = f"pragma table_info({table})"
                require(
                    src.execute(q).fetchall() == self.db.execute(q).fetchall(),
                    "Wrong backup format.",
                )
            for seed, key, k, c, b, pos, size in src.execute(
                "select seed,fingerprint,method,cut,capacity,cursor,size from runs"
            ):
                configuration(seed)
                require(
                    k in METHODS
                    and 1 <= c <= 100
                    and 1 <= b <= 100
                    and 0 <= pos <= size
                    and len(key) == 64,
                    "Invalid run.",
                )
            row = src.execute("select v from prefs where k='seed'").fetchone()
            exp = build(int(row[0]) if row else 42)
            entry = src.execute(
                "select fingerprint,size from runs where seed=?", (exp.seed,)
            ).fetchone()
            require(
                not entry or entry == (exp.key, exp.size),
                "Cannot reproduce the saved model.",
            )
            dst = self.path.with_name(
                datetime.now().strftime("pre-restore-%Y%m%d-%H%M%S-%f.db")
            )
            self.backup(dst)
            try:
                src.backup(self.db)
                return Session(self, exp), dst
            except Exception:
                with closing(sqlite3.connect(dst)) as old:
                    old.backup(self.db)
                raise


class Session:
    def __init__(self, workspace, exp):
        self.store = workspace
        self.db = workspace.db
        self.e = exp
        row = self.db.execute(
            "select fingerprint,method,cut,capacity,cursor,size from runs where seed=?",
            (exp.seed,),
        ).fetchone()
        self.locked = bool(row)
        if row:
            key, self.method, self.cut, self.cap, self.pos, size = row
            require(
                key == exp.key and size == exp.size,
                "Results differ from the original run. Reopen in the original environment.",
            )
        else:
            self.method, self.cut, self.cap, self.pos = "Logistic", 50, 12, 0
        self.notes = {
            i: (state, note)
            for i, state, note in self.db.execute(
                "select idx,state,note from reviews where seed=?", (exp.seed,)
            )
        }
        workspace.set("seed", exp.seed)

    @property
    def done(self):
        return self.pos == self.e.size

    @property
    def end(self):
        return self.e.start + self.pos

    def configure(self, method, cut, cap):
        require(not self.locked, "This policy is frozen. Use a new seed.")
        require(
            method in METHODS
            and all(type(n) is int and 1 <= n <= 100 for n in (cut, cap)),
            "Select a model and use integers from 1 to 100.",
        )
        self.method, self.cut, self.cap = method, cut, cap

    def freeze(self):
        self.configure(self.method, self.cut, self.cap)
        with self.db:
            self.db.execute(
                "insert into runs(seed,fingerprint,method,cut,capacity,cursor,size) values(?,?,?,?,?,?,?)",
                (
                    self.e.seed,
                    self.e.key,
                    self.method,
                    self.cut,
                    self.cap,
                    0,
                    self.e.size,
                ),
            )
        self.locked = True

    def advance(self, count):
        require(
            self.locked and type(count) is int and count > 0, "Freeze a policy first."
        )
        target = min(self.e.size, self.pos + count)
        while (
            target < self.e.size
            and self.e.rows[self.e.start + target].time
            == self.e.rows[self.e.start + target - 1].time
        ):
            target += 1
        with self.db:
            change = self.db.execute(
                "update runs set cursor=? where seed=? and cursor=?",
                (target, self.e.seed, self.pos),
            )
            require(change.rowcount == 1, "Another window updated this run. Reopen it.")
        self.pos = target

    def day_end(self):
        if self.done:
            return
        start = self.end
        day = self.e.rows[start].day
        while start < len(self.e.rows) and self.e.rows[start].day == day:
            start += 1
        self.advance(start - self.end)

    def queue(self):
        return rank(
            range(self.e.start, self.end),
            self.e.scores[self.method],
            self.e.days,
            self.cut / 100,
            self.cap,
        )

    def result(self):
        require(self.done, "Complete replay before revealing labels.")
        return self.e.stats(self.method, self.cut / 100, self.cap, True)

    def review(self, i, state, note):
        require(
            self.e.start <= i < self.end and state in STATES and len(note) <= 1500,
            "Select a visible payment and limit notes to 1,500 characters.",
        )
        with self.db:
            self.db.execute(
                "insert or replace into reviews values(?,?,?,?)",
                (self.e.seed, i, state, note),
            )
        self.notes[i] = (state, note)


def export(session, folder):
    s = session
    e = s.e
    m = s.result()
    q = set(s.queue()[0])
    d = Path(folder) / datetime.now().strftime("AEGIS-%Y%m%d-%H%M%S-%f")
    d.mkdir()
    report = dict(
        notice=NOTICE,
        seed=e.seed,
        method=s.method,
        cutoff_percent=s.cut,
        daily_limit=s.cap,
        metrics=m,
        versions=e.versions,
        fingerprint=e.key,
    )
    (d / "analysis.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8"
    )
    with (d / "payments.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "notice",
                "id",
                "time_IST",
                "sender",
                "recipient",
                "city",
                "amount_paise",
                "score",
                "selected",
                "label",
                "review",
                "note",
            ]
        )
        for i in range(e.start, s.end):
            p = e.rows[i]
            state, note = s.notes.get(i, ("Open", ""))
            if note.lstrip().startswith(("+", "-", "@", "=")):
                note = "'" + note
            w.writerow(
                [
                    NOTICE,
                    i,
                    when(p.time),
                    p.sender,
                    p.recipient,
                    p.city,
                    p.amount,
                    e.scores[s.method][i],
                    int(i in q),
                    p.label,
                    state,
                    note,
                ]
            )
    (d / "review.md").write_text(
        f"""# AEGIS review

{NOTICE}

Seed {e.seed} · {s.method} · cutoff {s.cut}% · {s.cap} places per day

{m['selected']} of {m['flags']} eligible payments entered the end-of-day queues.
They contained {m['tp']} of {m['positive']} labeled cases. {m['fn']} were missed.

- Labeled value inside queues  {money(m['reviewed_paise'])}
- Labeled value outside queues  {money(m['missed_paise'])}

Queue membership does not establish review, loss, prevention or recovery. The simulated labels are independent of analyst notes.
""",
        encoding="utf8",
    )
    return d
