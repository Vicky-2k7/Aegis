import json, sqlite3, threading, csv
from dataclasses import replace
from collections import Counter
import pytest
import analysis
from analysis import Experiment, rank, assess, np, CancelledError
from transactions import Payment, features, generate, load_seed, configuration, NOTICE
from workspace import Workspace, Session, export


@pytest.fixture(scope="module")
def exp():
    return Experiment(42)


@pytest.fixture
def run(exp, tmp_path):
    db = Workspace(tmp_path / "work.db")
    yield Session(db, exp)
    db.db.close()


def pay(i, t):
    return Payment(i, t, "a", "b", "c", "city", 500, 0)


def test_ties_and_order():
    rows = [pay(1, 0), pay(2, 0), pay(3, 3600), pay(4, 3601)]
    x, m = features(rows[::-1])
    assert x["Prior hour"].tolist() == [0, 0, 2, 1]
    assert m == [None, None, 500, 500]
    assert x["Device users"].tolist() == [0, 0, 1, 1]
    assert x["Cold start"].tolist() == [1, 1, 0, 0]


def test_reject():
    with pytest.raises(ValueError):
        features([pay(1, 0)] * 2)
    with pytest.raises(ValueError):
        features([replace(pay(1, 0), amount=-1)])


@pytest.mark.parametrize(
    "obj",
    [
        {},
        [1],
        dict(configuration(1), seed=True),
        dict(configuration(1), amount=10),
        dict(configuration(1), seed=-1),
    ],
)
def test_bad_config(obj, tmp_path):
    p = tmp_path / "invalid.json"
    p.write_text(json.dumps(obj))
    with pytest.raises(ValueError):
        load_seed(p)


def test_oversize(tmp_path):
    p = tmp_path / "bad"
    p.write_bytes(b"x" * 513)
    with pytest.raises(ValueError):
        load_seed(p)


def test_reference(exp):
    assert exp.rows == generate(42) and len(exp.rows) > 10000
    assert max(exp.days[exp.training]) + 2 == min(exp.days[exp.validation])
    assert max(exp.days[exp.validation]) + 2 == exp.days[exp.start]
    assert all(type(p.amount) is int for p in exp.rows)
    assert exp.stats("All clear", 0.5, 12)["recall"] == 0


def test_future(exp, monkeypatch):
    copy = exp.rows.copy()
    for i in range(exp.start, len(copy)):
        copy[i] = replace(copy[i], label=1 - copy[i].label)
    copy[-1] = replace(copy[-1], amount=9999999, device="other")
    monkeypatch.setattr(analysis, "generate", lambda _: copy)
    other = Experiment(42)
    for name in analysis.METHODS:
        assert np.allclose(exp.scores[name][:-1], other.scores[name][:-1])


def test_cancel():
    token = threading.Event()
    token.set()
    with pytest.raises(CancelledError):
        Experiment(42, token)


def test_rank():
    scores = np.array([0.5, 0.5, 0.9, 0.7, 0.1])
    days = np.array([0, 0, 0, 1, 1])
    assert rank(range(5), scores, days, 0.5, 2) == ([2, 3, 0], 4)
    m = assess(
        range(5),
        scores,
        days,
        np.array([1, 0, 1, 0, 1]),
        np.array([1, 2, 3, 4, 5]),
        0.5,
        2,
    )
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (2, 1, 1, 1)
    assert (m["reviewed_paise"], m["missed_paise"]) == (4, 5)


def test_zero():
    m = assess([0], np.array([0]), [1], np.array([0]), np.array([9]), 0.5, 1)
    assert m["recall"] == m["precision"] == m["auc"] == m["ap"] == None


def test_flow(run, exp):
    with pytest.raises(ValueError):
        run.advance(1)
    with pytest.raises(ValueError):
        run.configure("No", 50, 5)
    run.configure("Forest", 30, 6)
    run.freeze()
    with pytest.raises(ValueError):
        run.result()
    with pytest.raises(ValueError):
        run.configure("Tree", 50, 10)
    with pytest.raises(ValueError):
        run.review(run.end, "Open", "")
    run.day_end()
    assert exp.days[run.end - 1] == 24 and exp.days[run.end] == 25
    run.advance(exp.size)
    chosen, flags = run.queue()
    assert max(Counter(exp.days[i] for i in chosen).values()) <= 6
    ref = []
    for day in range(24, 30):
        byday = [
            p for p in exp.rows if p.day == day and exp.scores["Forest"][p.id] >= 0.3
        ]
        ref.extend(sorted(byday, key=lambda p: -exp.scores["Forest"][p.id])[:6])
    assert {p.id for p in ref} == set(chosen)
    assert run.result()["reviewed_paise"] == sum(p.amount for p in ref if p.label)


def test_history(exp):
    i = exp.start + 220
    for name, indices in exp.links(i).items():
        assert all(
            exp.rows[j].time < exp.rows[i].time
            and getattr(exp.rows[i], name) == getattr(exp.rows[j], name)
            for j in indices
        )


def test_export(run, exp, tmp_path):
    run.freeze()
    run.advance(exp.size)
    before = run.result()
    run.review(exp.start, "Cleared", "=1+2")
    out = export(run, tmp_path)
    assert before == run.result()
    assert all(NOTICE in file.read_text(encoding="utf-8-sig") for file in out.iterdir())
    with open(out / "payments.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["note"] == "'=1+2"
    assert len(rows) == exp.size
    assert (
        sum(int(r["amount_paise"]) * int(r["selected"]) * int(r["label"]) for r in rows)
        == before["reviewed_paise"]
    )
    with pytest.raises(OSError):
        export(run, out / "payments.csv")


def test_resume(run, exp, tmp_path):
    run.freeze()
    run.advance(10)
    run.review(exp.start, "Escalated", "review")
    second = Workspace(run.store.path)
    other = Session(second, exp)
    assert other.pos == run.pos and other.notes == run.notes
    run.advance(1)
    with pytest.raises(ValueError):
        other.advance(1)
    second.db.close()


def test_backup(run, exp, tmp_path):
    run.freeze()
    run.day_end()
    snap = tmp_path / "copy.db"
    cursor = run.pos
    run.store.backup(snap)
    with pytest.raises(FileExistsError):
        run.store.backup(snap)
    run.advance(exp.size)
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"bad")
    with pytest.raises(sqlite3.DatabaseError):
        run.store.restore(bad, Experiment)
    assert run.done
    other, safety = run.store.restore(snap, Experiment)
    assert safety.exists() and other.pos == cursor


@pytest.mark.parametrize("kind", analysis.METHODS)
def test_curve(exp, kind):
    curve = exp.curve(kind, 0.5)
    for n in [1, 2, 12, 33, 75, 100]:
        reference = exp.stats(kind, 0.5, n)
        for k in ["recall", "precision"]:
            assert curve[n - 1][k] == reference[k]


def test_full_limit_and_equal_time(run, exp):
    run.configure("All clear", 100, 100)
    run.freeze()
    for k in range(6):
        run.day_end()
        assert exp.days[run.end - 1] == k + 24
        assert run.queue() == ([], 0)
    assert run.done and run.result()["fn"] == run.result()["positive"]


def test_safety_copy(run, exp, tmp_path):
    run.freeze()
    snap = tmp_path / "x.db"
    run.store.backup(snap)
    run.advance(exp.size)
    session, saved = run.store.restore(snap, Experiment)
    assert session.pos == 0
    assert session.store.restore(saved, Experiment)[0].done


def test_incompatible_restart(run, exp):
    run.freeze()
    from copy import copy

    incompatible = copy(exp)
    incompatible.key = "x" * 64
    with pytest.raises(ValueError):
        Session(run.store, incompatible)


def test_review_length(run, exp):
    run.freeze()
    run.advance(2)
    with pytest.raises(ValueError):
        run.review(exp.start, "Open", "X" * 1501)
    assert run.notes == {}
