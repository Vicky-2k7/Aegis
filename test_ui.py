import pytest, time
from app import *


def walk(p):
    for w in p.winfo_children():
        yield w
        yield from walk(w)


@pytest.mark.parametrize("size", ["1000x700", "1280x850"])
def test_workflow(tmp_path, monkeypatch, size):
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("Needs a display")
    errors = []
    monkeypatch.setattr(mb, "showerror", lambda *args, **kw: errors.append(args))
    monkeypatch.setattr(mb, "askyesno", lambda *args, **kw: True)
    path = tmp_path / "main.db"
    a = App(r, path)
    r.geometry(size)
    r.update()

    def wait():
        deadline = time.time() + 30
        while a.busy and time.time() < deadline:
            r.update()
            time.sleep(0.02)
        assert not a.busy and not errors, errors

    def click(name):
        b = next(
            w
            for w in walk(r)
            if isinstance(w, tk.Button) and w["text"].strip().endswith(name)
        )
        assert b.winfo_ismapped(), name
        b.invoke()
        r.update()
        assert not errors, errors

    def widget(cls):
        return next(w for w in walk(a.body) if type(w) is cls)

    try:
        wait()
        click("History")
        click("Generate")
        click("Cancel")
        wait()
        assert a.s.e.seed == 42
        click("Policy lab")
        widget(ttk.Combobox).set("Forest")
        canvas = widget(tk.Canvas)
        canvas.event_generate("<Button-1>", x=111, y=53)
        r.update()
        assert a.s.method == "Forest" and 1 <= a.s.cap <= 25
        widget(ttk.Combobox).set("Logistic")
        fields = [w for w in walk(a.body) if type(w) is tk.Entry]
        fields[1].delete(0, "end")
        fields[1].insert(0, "12")
        click("Compare")
        click("Freeze & replay")
        click("Step")
        assert a.s.pos >= 1
        click("Run")
        click("Pause")
        click("Day end")
        click("Review queue")
        t = widget(ttk.Treeview)
        iid = t.get_children()[0]
        t.selection_set(iid)
        t.focus_force()
        r.update()
        t.event_generate("<Return>")
        r.update()
        assert a.current == int(iid)
        widget(tk.Text).insert("end", "Review test")
        widget(ttk.Combobox).set("Investigating")
        click("Save review")
        assert a.s.notes[int(iid)] == ("Investigating", "Review test")
        click("Link map")
        t = widget(ttk.Treeview)
        other = t.get_children()[0]
        t.selection_set(other)
        t.focus_force()
        r.update()
        t.event_generate("<Return>")
        r.update()
        assert a.current == int(other)
        click("Back")
        assert a.current == int(iid)
        click("Replay")
        click("Finish")
        assert a.s.done
        click("Inspect misses")
        assert len(widget(ttk.Treeview).get_children()) == a.s.result()["fn"]
        click("Reset")
        widget(tk.Entry).insert(0, "unknown999")
        click("Search")
        assert not widget(ttk.Treeview).get_children()
        click("Results")
        click("Reports")
        monkeypatch.setattr(fd, "askdirectory", lambda: str(tmp_path))
        click("Export results")
        assert list(tmp_path.glob("*/payments.csv"))
        p = tmp_path / "save.db"
        monkeypatch.setattr(fd, "asksaveasfilename", lambda **kw: str(p))
        monkeypatch.setattr(fd, "askopenfilename", lambda **kw: str(p))
        click("Back up")
        click("Restore")
        click("Light theme")
        click("Dark theme")
        r.focus_force()
        r.update()
        r.event_generate("<Alt-KeyPress-7>")
        r.update()
        assert a.page == 6
        seed = tmp_path / "scenario.json"
        monkeypatch.setattr(fd, "asksaveasfilename", lambda **kw: str(seed))
        monkeypatch.setattr(fd, "askopenfilename", lambda **kw: str(seed))
        click("Save current seed")
        click("Import seed")
        wait()
        assert a.s.done and a.s.e.seed == 42
        click("New scenario")
        click("Generate")
        wait()
        assert a.s.e.seed == 43 and not a.s.locked
        click("History")
        h = widget(ttk.Treeview)
        h.selection_set("42")
        h.focus_force()
        r.update()
        h.event_generate("<Return>")
        r.update()
        wait()
        assert a.s.e.seed == 42 and a.s.done
        for i, b in enumerate(a.nav):
            for event in ["<Enter>", "<ButtonPress-1>", "<ButtonRelease-1>"]:
                b.event_generate(event, x=18, y=10)
                r.update()
            assert a.page == i
        assert not errors
    finally:
        a.close()
    r = tk.Tk()
    a = App(r, path)
    try:
        wait()
        assert a.s.done and a.page == 5 and a.s.notes[int(iid)][1] == "Review test"
    finally:
        a.close()
