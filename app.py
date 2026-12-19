"""AEGIS, an offline transaction review simulator."""

import gc
import os, sys, json, threading, logging
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, CancelledError
from collections import Counter
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as mb
from analysis import Experiment, METHODS
from workspace import Workspace, Session, STATES, export
from transactions import NOTICE, NAMES, money, when, configuration, load_seed, require

ROOT = Path(os.getenv("AEGIS_HOME", Path.home() / ".aegis"))
FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
PAGES = [
    "Policy lab",
    "Replay",
    "Review queue",
    "Case file",
    "Link map",
    "Results",
    "History",
    "Reports",
]


def pct(v):
    return "—" if v is None else f"{v:.1%}"


def dec(v):
    return "—" if v is None else f"{v:.3f}"


class App:
    def __init__(self, root, path=ROOT / "studio.db"):
        self.root = root
        root.title("AEGIS  /  Transaction review studio")
        root.geometry(
            f"{min(1280,root.winfo_screenwidth()-24)}x{min(850,root.winfo_screenheight()-64)}"
        )
        root.minsize(1000, 700)
        self.db = Workspace(path)
        self.pool = ThreadPoolExecutor(1)
        self.cancel = threading.Event()
        self.page = 0
        self.busy = False
        self.s = None
        self.timer = None
        self.speed = 20
        self.note = ""
        self.trail = []
        root.report_callback_exception = lambda t, e, b: self.error(e)
        root.protocol("WM_DELETE_WINDOW", self.close)
        for i in range(8):
            root.bind(f"<Alt-Key-{i+1}>", lambda e, i=i: self.go(i))
        self.build()
        self.open(int(self.db.pref("seed", 42)))

    def error(self, e):
        logging.warning("Action stopped (%s)", type(e).__name__)
        self.pause()
        mb.showerror("AEGIS", str(e)[:220], parent=self.root)

    def close(self):
        self.pause()
        self.cancel.set()
        self.pool.shutdown(wait=True, cancel_futures=True)
        self.db.db.close()
        self.root.destroy()

    def open(self, seed):
        require(not self.busy, "Wait for the current experiment.")
        configuration(seed)
        self.pause()
        self.busy = True
        self.cancel.clear()
        self.draw()
        # Reclaim discarded Tk objects on the owning thread before allocating a scenario.
        gc.collect()
        future = self.pool.submit(Experiment, seed, self.cancel)

        def poll():
            if not future.done():
                self.root.after(60, poll)
                return
            self.busy = False
            try:
                if self.cancel.is_set():
                    raise CancelledError()
                self.use(Session(self.db, future.result()))
            except CancelledError:
                self.note = "Cancelled. No new run was saved."
            except Exception as e:
                self.error(e)
            self.draw()

        self.root.after(60, poll)

    def use(self, s):
        self.s = s
        self.page = 5 if s.done else 1 if s.locked else 0
        self.current = None
        self.trail = []
        self.filter = "Selected"
        self.query = ""
        self.note = ""

    def box(self, p, side="top", fill="x", expand=False, card=False, **kw):
        a = tk.Frame(p, bg=self.card if card else p["bg"])
        a.pack(side=side, fill=fill, expand=expand, **kw)
        return a

    def label(self, p, s, size=10, color=None, bold=False, side="top", wrap=0, **kw):
        a = tk.Label(
            p,
            text=s,
            bg=p["bg"],
            fg=color or self.fg,
            anchor="w",
            justify="left",
            font=(FONT, size, "bold" if bold else "normal"),
            wraplength=wrap,
            bd=0,
        )
        a.pack(side=side, anchor="w", **kw)
        return a

    def button(self, p, s, cmd, primary=False, side="left", **kw):
        b = tk.Button(
            p,
            text=s,
            command=cmd,
            font=(FONT, 10, "bold"),
            cursor="hand2",
            relief="flat",
            padx=11,
            pady=8,
            bg=self.accent if primary else self.edge,
            fg=self.bg if primary else self.fg,
            activebackground=self.teal,
            activeforeground=self.bg,
            highlightthickness=1,
            highlightcolor=self.accent,
            highlightbackground=p["bg"],
            bd=0,
        )
        b.pack(side=side, **kw)
        return b

    def select(self, p, values, selected, callback, width=15):
        a = ttk.Combobox(p, values=values, width=width, state="readonly")
        a.set(selected)
        a.pack(side="left", padx=(0, 10))
        a.bind("<<ComboboxSelected>>", lambda e: callback(a.get()))
        return a

    def table(self, p, cols, rows, callback=None, height=4):
        box = self.box(p, fill="both", expand=True)
        t = ttk.Treeview(
            box,
            columns=list(range(len(cols))),
            show="headings",
            selectmode="browse",
            height=height,
        )
        sb = ttk.Scrollbar(box, command=t.yview)
        sb.pack(side="right", fill="y")
        t.configure(yscrollcommand=sb.set)
        t.pack(fill="both", expand=True)
        for j, (name, w) in enumerate(cols):
            t.heading(j, text=name, anchor="w")
            t.column(j, width=w, minwidth=36)
        for key, values in rows:
            t.insert("", "end", iid=str(key), values=values)
        if callback:

            def pick(e):
                if t.selection():
                    callback(t.selection()[0])

            t.bind("<Return>", pick)
            t.bind("<Double-Button-1>", pick)
        return t

    def strip(self, items):
        grid = self.box(self.body, pady=(0, 14))
        for i, (title, value, tint) in enumerate(items):
            grid.columnconfigure(i, weight=1, uniform="cards")
            f = tk.Frame(grid, bg=self.card)
            f.grid(
                row=0, column=i, sticky="nsew", padx=(0, 9 if i < len(items) - 1 else 0)
            )
            self.label(f, title, 9, self.dim, True, padx=14, pady=(11, 3))
            self.label(f, value, 19, tint, True, padx=14, pady=(0, 10))

    def build(self):
        for w in self.root.winfo_children():
            w.destroy()
        self.light = self.db.pref("theme", "dark") == "light"
        (
            self.bg,
            self.card,
            self.edge,
            self.fg,
            self.dim,
            self.accent,
            self.teal,
            self.coral,
        ) = (
            (
                "#f1f3f9",
                "#ffffff",
                "#e2e7f2",
                "#182140",
                "#505c78",
                "#396512",
                "#007960",
                "#ab471c",
            )
            if self.light
            else (
                "#0b1215",
                "#132025",
                "#203338",
                "#eaf4ef",
                "#a0b9ba",
                "#b4ed65",
                "#58d7cb",
                "#ffaf78",
            )
        )
        r = self.root
        r.configure(bg=self.bg)
        st = ttk.Style()
        st.theme_use("clam")
        st.configure(
            "Treeview",
            background=self.card,
            foreground=self.fg,
            fieldbackground=self.card,
            borderwidth=0,
            rowheight=30,
            font=(FONT, 10),
        )
        st.configure(
            "Treeview.Heading",
            background=self.edge,
            foreground=self.dim,
            font=(FONT, 9, "bold"),
            relief="flat",
            padding=6,
        )
        st.map(
            "Treeview",
            background=[("selected", self.accent)],
            foreground=[("selected", self.bg)],
        )
        st.configure("TCombobox", padding=6)
        side = self.box(r, "left", "y", card=True)
        side.config(width=188)
        side.pack_propagate(False)
        logo = tk.Canvas(side, height=84, bg=self.card, highlightthickness=0)
        logo.pack(fill="x")
        for j in range(3):
            x = 20 + 10 * j
            y = 49 - 7 * j
            logo.create_polygon(
                x, y, x + 6, y - 4, x + 6, 61 - 5 * j, x, 63 - 5 * j, fill=self.accent
            )
        logo.create_text(
            58, 43, text="A E G I S", anchor="w", fill=self.fg, font=(FONT, 15, "bold")
        )
        self.nav = []
        for i, name in enumerate(PAGES):
            if i in [0, 2, 5]:
                self.label(
                    side,
                    {0: "SIMULATION", 2: "INVESTIGATION", 5: "WORKSPACE"}[i],
                    8,
                    self.dim,
                    True,
                    padx=18,
                    pady=(10, 4),
                )
            b = self.button(
                side,
                f"{i+1}    {name}",
                lambda i=i: self.go(i),
                side="top",
                fill="x",
                padx=8,
                pady=1,
            )
            b.config(anchor="w", pady=10)
            self.nav.append(b)
        self.button(
            side,
            "Dark theme" if self.light else "Light theme",
            self.theme,
            side="bottom",
            pady=15,
        )
        main = self.box(r, fill="both", expand=True, padx=22, pady=16)
        h = self.box(main)
        self.title = self.label(h, "", 21, bold=True, side="left")
        self.button(h, "New scenario", lambda: self.go(6), side="right")
        self.tag = self.label(h, "", 10, self.accent, True, side="right", padx=12)
        foot = self.box(main, side="bottom", pady=(10, 0))
        self.label(foot, NOTICE, 9, self.teal, True, side="right")
        self.msg = self.label(foot, "", 9, self.dim, side="left")
        self.body = self.box(main, fill="both", expand=True, pady=(14, 0))
        self.draw()

    def theme(self):
        self.pause()
        self.db.set("theme", "dark" if self.light else "light")
        self.build()

    def pause(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None

    def go(self, i):
        self.pause()
        self.page = i
        self.note = ""
        self.draw()

    def draw(self):
        for child in self.body.winfo_children():
            child.destroy()
        for i, b in enumerate(self.nav):
            b.config(
                bg=self.edge if i == self.page else self.card,
                fg=self.accent if i == self.page else self.dim,
            )
        self.title.config(text=PAGES[self.page])
        self.msg.config(
            text=self.note[:65] or "Local workspace    /    Alt + 1–8    /    IST"
        )
        s = self.s
        self.tag.config(
            text=f"Seed {s.e.seed}   ·   {s.method}   /   {s.cap} per day" if s else ""
        )
        if self.busy:
            self.label(
                self.body,
                "Building payment histories and fitting models…",
                13,
                self.dim,
                pady=20,
            )
            return self.button(self.body, "Cancel", self.cancel.set)
        if not s and self.page != 6:
            return self.button(self.body, "Choose a scenario", lambda: self.go(6), True)
        if self.page in [1, 2, 3, 4, 5] and not s.locked:
            self.label(
                self.body,
                "Choose a model and freeze your daily review policy first.",
                12,
                self.dim,
                pady=18,
            )
            return self.button(self.body, "Open policy lab", lambda: self.go(0), True)
        [
            self.lab,
            self.replay,
            self.queue,
            self.case,
            self.graph,
            self.results,
            self.history,
            self.reports,
        ][self.page]()

    def lab(self):
        s = self.s
        e = s.e
        stats = {k: e.stats(k, s.cut / 100, s.cap) for k in METHODS}
        m = stats[s.method]
        row = self.box(self.body, pady=(0, 12))
        if not s.locked:
            model = self.select(row, METHODS, s.method, lambda k: None, 11)

            def input_(caption, v):
                self.label(row, caption, 9, self.dim, side="left", padx=4)
                field = tk.Entry(row, width=4, font=(FONT, 11), justify="center")
                field.insert(0, str(v))
                field.pack(side="left", ipady=5)
                return field

            cut = input_("Cutoff %", s.cut)
            cap = input_("Daily limit", s.cap)

            def apply(freeze=False):
                try:
                    c, b = int(cut.get()), int(cap.get())
                except ValueError:
                    raise ValueError(
                        "Cutoff and daily limit must be whole numbers from 1 to 100."
                    )
                s.configure(model.get(), c, b)
                if freeze and mb.askyesno(
                    "Freeze policy",
                    f"{s.method}  ·  cutoff {c}%  ·  {b} places per day. Start a fixed replay for seed {e.seed}?",
                ):
                    s.freeze()
                    self.go(1)
                else:
                    self.draw()

            self.button(row, "Compare", apply, padx=9)
            self.button(row, "Freeze & replay", lambda: apply(True), True, side="right")
        else:
            self.label(
                row,
                f"Frozen   /   {s.method}   ·   {s.cut}% cutoff   ·   {s.cap} reviews per day",
                11,
                self.teal,
                True,
                side="left",
            )
            self.button(
                row,
                "View results" if s.done else "Resume replay",
                lambda: self.go(5 if s.done else 1),
                True,
                side="right",
            )
        self.strip(
            [
                ("VALIDATION", f'{m["n"]:,}', self.fg),
                ("OVER CUTOFF", m["flags"], self.coral),
                ("IN QUEUE", m["selected"], self.accent),
                ("CASES FOUND", f'{m["tp"]} / {m["positive"]}', self.teal),
            ]
        )
        chart = self.box(self.body, card=True, pady=(0, 12))
        line = self.box(chart, padx=14, pady=(11, 4))
        self.label(line, "Review capacity", 12, bold=True, side="left")
        self.label(line, f"{s.method}   /   {s.cut}% cutoff", 9, self.dim, side="right")
        c = tk.Canvas(chart, width=50, height=135, bg=self.card, highlightthickness=0)
        c.pack(fill="x", padx=14, pady=4)
        daily = e.curve(s.method, s.cut / 100)

        def paint(event):
            w = event.width - 58
            c.delete("all")
            for p in [0, 0.5, 1]:
                y = 105 - 90 * p
                c.create_line(39, y, w + 39, y, fill=self.edge)
                c.create_text(
                    31, y, anchor="e", text=f"{p:.0%}", fill=self.dim, font=(FONT, 8)
                )
            for field, color in [("recall", self.accent), ("precision", self.teal)]:
                pts = [
                    (39 + j * w / 99, 105 - 90 * v[field])
                    for j, v in enumerate(daily)
                    if v[field] != None
                ]
                if len(pts) > 1:
                    c.create_line(*[x for pt in pts for x in pt], fill=color, width=2)
            for n in [1, 20, 40, 60, 80, 100]:
                c.create_text(
                    39 + (n - 1) * w / 99, 120, text=n, fill=self.dim, font=(FONT, 9)
                )
            x = 39 + (s.cap - 1) * w / 99
            c.create_line(x, 6, x, 108, fill=self.coral, dash=(3, 2))
            if not s.locked:

                def pick(ev):
                    s.configure(
                        model.get(),
                        int(cut.get()),
                        min(100, max(1, round(1 + (ev.x - 39) * 99 / w))),
                    )
                    self.draw()

                c.bind("<Button-1>", pick)

        c.bind("<Configure>", paint)
        key = self.box(chart, padx=14, pady=(0, 10))
        self.label(key, "●  Recall    ", 9, self.accent, True, side="left")
        self.label(key, "●  Precision   ", 9, self.teal, True, side="left")
        self.label(
            key,
            "Daily review limit   ·   "
            + ("Locked" if s.locked else "Click the plot to change capacity"),
            9,
            self.dim,
            side="left",
        )
        self.label(
            self.body,
            "Validation comparison    /    Same six days and daily capacity    ·    AP = average precision",
            9,
            self.dim,
            pady=(0, 6),
        )
        table = self.table(
            self.body,
            [
                ("Model", 85),
                ("Accuracy", 73),
                ("Precision", 73),
                ("Recall", 64),
                ("F1", 52),
                ("AUC", 52),
                ("AP", 52),
                ("Missed value", 138),
            ],
            [
                (
                    k,
                    (
                        k,
                        pct(v["accuracy"]),
                        pct(v["precision"]),
                        pct(v["recall"]),
                        dec(v["f1"]),
                        dec(v["auc"]),
                        dec(v["ap"]),
                        money(v["missed_paise"]),
                    ),
                )
                for k, v in stats.items()
            ],
        )
        table.selection_set(s.method)
        self.label(
            self.body,
            f"{len(e.training):,} training records   ·   One-day label gaps   ·   {e.size:,} held for replay   ·   — undefined",
            9,
            self.dim,
            pady=8,
        )

    def step(self, n):
        self.pause()
        self.s.advance(n)
        self.draw()

    def run(self):
        if self.timer is not None:
            self.pause()
            self.draw()
            return

        def tick():
            self.timer = None
            if self.page != 1 or self.s.done:
                return
            self.s.advance(self.speed)
            if not self.s.done:
                self.timer = self.root.after(420, tick)
            self.draw()

        tick()

    def finish(self):
        self.pause()
        if mb.askyesno(
            "End replay",
            "Advance through the remaining transfers and reveal the synthetic labels?",
        ):
            self.s.advance(self.s.e.size)
            self.go(5)
        else:
            self.draw()

    def replay(self):
        s = self.s
        e = s.e
        q, flags = s.queue()
        row = self.box(self.body, pady=(0, 10))
        if s.done:
            self.button(row, "See results", lambda: self.go(5), True)
        else:
            self.button(
                row, "Pause" if self.timer is not None else "Run", self.run, True
            )
            self.button(row, "Step", lambda: self.step(1), padx=6)

            def day():
                self.pause()
                s.day_end()
                self.draw()

            self.button(row, "Day end", day, padx=(0, 6))
            if self.timer is None:
                self.select(
                    row,
                    ["1 / tick", "20 / tick", "100 / tick"],
                    str(self.speed) + " / tick",
                    lambda v: setattr(self, "speed", int(v.split()[0])),
                    10,
                )
            self.button(row, "Finish", self.finish, side="right")
        self.label(
            row,
            f"{s.pos:,} / {e.size:,}   ·   "
            + (when(e.rows[s.end - 1].time) if s.pos else "Ready"),
            9,
            self.dim,
            side="right",
            padx=8,
        )
        progress = self.box(self.body, pady=(0, 13))
        progress.config(bg=self.edge, height=5)
        tk.Frame(progress, bg=self.accent).place(relheight=1, relwidth=s.pos / e.size)
        self.strip(
            [
                ("PAYMENTS", s.pos, self.fg),
                ("OVER CUTOFF", flags, self.coral),
                ("SELECTED", len(q), self.accent),
                ("NOTES / REVIEWS", len(s.notes), self.teal),
            ]
        )
        p = self.box(self.body, card=True, pady=(0, 10))
        self.label(
            p,
            "Most recent scores   /   80 payments maximum",
            10,
            self.dim,
            True,
            padx=12,
            pady=9,
        )
        c = tk.Canvas(p, height=103, width=100, highlightthickness=0, bg=self.card)
        c.pack(fill="x", padx=12, pady=(0, 9))

        def paint(ev):
            c.delete("all")
            w = ev.width / 80
            for j, i in enumerate(range(max(e.start, s.end - 80), s.end)):
                score = e.scores[s.method][i]
                c.create_rectangle(
                    j * w,
                    101 - score * 98,
                    (j + 1) * w - 2,
                    102,
                    outline="",
                    fill=(
                        self.accent
                        if i in q
                        else self.coral if score >= s.cut / 100 else self.teal
                    ),
                )
            y = 101 - 0.98 * s.cut
            c.create_line(0, y, ev.width, y, fill=self.dim, dash=(4, 3))
            if not s.pos:
                c.create_text(
                    ev.width / 2,
                    22,
                    text="Step once or run the simulated feed.",
                    fill=self.dim,
                )

        c.bind("<Configure>", paint)
        self.label(
            self.body,
            "Green selected   ·   Orange over budget   ·   Teal below cutoff   /   Current day priorities can change",
            9,
            self.dim,
            pady=(0, 9),
        )
        self.records(range(s.end - 1, max(e.start - 1, s.end - 101), -1), set(q))

    def records(self, ids, q):
        s = self.s
        e = s.e

        def values(i):
            p = e.rows[i]
            return (
                p.id,
                when(p.time),
                p.sender,
                money(p.amount),
                pct(e.scores[s.method][i]),
                "Yes" if i in q else "—",
                s.notes.get(i, ("Open", ""))[0],
            )

        return self.table(
            self.body,
            [
                ("ID", 54),
                ("Time • IST", 126),
                ("From", 58),
                ("Amount", 124),
                ("Score", 64),
                ("Queue", 56),
                ("Review", 103),
            ],
            [(i, values(i)) for i in ids],
            self.inspect,
        )

    def inspect(self, key):
        self.current = int(key)
        self.trail = []
        self.go(3)

    def queue(self):
        s = self.s
        e = s.e
        q = set(s.queue()[0])
        row = self.box(self.body, pady=(0, 10))
        filters = ["Selected", "All", "Open queue", "Reviewed", "Above cutoff"] + (
            ["Missed", "False alerts"] if s.done else []
        )

        def change(v):
            self.filter = v
            self.draw()

        self.select(row, filters, self.filter, change, 14)
        field = tk.Entry(row, width=17, font=(FONT, 10))
        field.insert(0, self.query)
        field.pack(side="left", ipady=6)

        def search(ev=None):
            self.query = field.get().strip().lower()
            self.draw()

        field.bind("<Return>", search)
        self.button(row, "Search", search, padx=5)

        def reset():
            self.query = ""
            self.filter = "All"
            self.draw()

        self.button(row, "Reset", reset)
        matches = []
        for i in range(e.start, s.end):
            p = e.rows[i]
            if (
                self.query
                and self.query
                not in f"{p.id} {p.sender} {p.recipient} {p.city} {p.device}".lower()
            ):
                continue
            if self.filter == "Selected" and i not in q:
                continue
            if self.filter == "Open queue" and (
                i not in q or s.notes.get(i, ("Open", ""))[0] != "Open"
            ):
                continue
            if self.filter == "Reviewed" and i not in s.notes:
                continue
            if self.filter == "Above cutoff" and e.scores[s.method][i] < s.cut / 100:
                continue
            if self.filter == "Missed" and (not p.label or i in q):
                continue
            if self.filter == "False alerts" and (p.label or i not in q):
                continue
            matches.append(i)
        matches.sort(key=lambda i: (-e.scores[s.method][i], i))
        self.label(row, f"{len(matches):,} matches", 10, self.teal, side="right")
        self.label(
            self.body,
            "Search payment ID, account, device or city. Double-click a row or press Enter to investigate.",
            9,
            self.dim,
            pady=(0, 10),
        )
        if not matches:
            self.label(
                self.body,
                "No matching payments. Check the filter or advance replay.",
                11,
                self.coral,
            )
        self.records(matches, q)

    def selected(self):
        if self.current is None and self.s.pos:
            q = self.s.queue()[0]
            self.current = q[0] if q else self.s.end - 1
        if self.current is None:
            self.button(self.body, "Open replay", lambda: self.go(1), True)
            return False
        return True

    def case(self):
        if not self.selected():
            return
        s = self.s
        e = s.e
        i = self.current
        p = e.rows[i]
        top = self.box(self.body, pady=(0, 9))
        self.label(
            top,
            f"#{i}    {p.sender}   →   {p.recipient}     {money(p.amount)}",
            13,
            self.fg,
            True,
            side="left",
        )
        self.button(top, "Link map", lambda: self.go(4), True, side="right")
        subject = (
            "Earlier history"
            if i < e.start
            else ("Selected" if i in s.queue()[0] else "Outside queue")
        )
        if s.done and i >= e.start:
            subject += "   /   " + ("Synthetic fraud" if p.label else "Ordinary")
        self.label(
            self.body,
            f"{when(p.time)} IST    ·    {p.city}    ·    {p.device}    ·    {subject}",
            10,
            self.dim,
            pady=(0, 10),
        )
        a = self.box(self.body, card=True)
        x = e.x[i]
        typical = money(round(e.medians[i])) if e.medians[i] else "First payment"
        self.label(
            a,
            f"{s.method} score   "
            + (pct(e.scores[s.method][i]) if i >= e.start else "—")
            + f"     /     Prior median  {typical}     /     Prior hour  {int(x[2])}",
            11,
            self.accent,
            True,
            padx=12,
            pady=10,
        )
        self.label(
            a,
            "   ·   ".join(f"{NAMES[k]} {int(x[k])}" for k in [3, 4, 5, 6, 7]),
            9,
            self.fg,
            padx=12,
        )
        self.label(
            a,
            (
                e.sensitivity(i, s.method)
                if i >= e.start
                else "Reference record. Reviews are only available on replay payments."
            ),
            9,
            self.dim,
            padx=12,
            pady=10,
            wrap=710,
        )
        if i >= e.start:
            state, note = s.notes.get(i, ("Open", ""))
            bar = self.box(self.body, pady=7)
            sel = self.select(bar, STATES, state, lambda _: None)

            def save():
                s.review(i, sel.get(), box.get("1.0", "end-1c"))
                self.msg.config(text=f"Saved review for #{i}.")

            self.button(bar, "Save review", save, True)
            self.label(
                bar, "  Save notes before changing screens.", 9, self.dim, side="left"
            )
            box = tk.Text(
                self.body,
                height=3,
                font=(FONT, 10),
                wrap="word",
                bg=self.card,
                fg=self.fg,
                insertbackground=self.fg,
                relief="flat",
                padx=10,
                pady=5,
            )
            box.insert("1.0", note)
            box.pack(fill="x")
        self.label(
            self.body,
            "Previous sender activity   /   Last 30 payments",
            10,
            self.dim,
            pady=8,
        )
        self.past(e.links(i)["sender"][:30])

    def past(self, ids):
        def values(i):
            p = self.s.e.rows[i]
            return (
                i,
                when(p.time),
                p.sender,
                p.recipient,
                p.city,
                p.device,
                money(p.amount),
            )

        self.table(
            self.body,
            [
                ("ID", 54),
                ("IST", 115),
                ("Sender", 70),
                ("Recipient", 85),
                ("City", 85),
                ("Device", 64),
                ("Amount", 130),
            ],
            [(i, values(i)) for i in ids],
            self.follow,
        )

    def follow(self, key):
        self.trail.append(self.current)
        self.current = int(key)
        self.go(4)

    def graph(self):
        if not self.selected():
            return
        i = self.current
        e = self.s.e
        p = e.rows[i]
        links = e.links(i)
        top = self.box(self.body, pady=(0, 10))

        def back():
            self.current = self.trail.pop()
            self.draw()

        if self.trail:
            self.button(top, "‹ Back", back)
        self.label(
            top, f"   #{i}   /   Earlier payment links", 12, self.fg, True, side="left"
        )
        self.button(top, "Case file", lambda: self.go(3), True, side="right")
        c = tk.Canvas(
            self.body, height=230, width=100, bg=self.card, highlightthickness=0
        )
        c.pack(fill="x")

        def paint(ev):
            c.delete("all")
            center = ev.width / 2
            for j, (name, col) in enumerate(
                zip(links, [self.accent, self.coral, self.teal])
            ):
                x = ev.width * (1 + 2 * j) / 6
                c.create_line(center, 30, x, 90, fill=col, width=2)
                for k, key in enumerate(links[name][:3]):
                    dx = x + (k - 1) * 72
                    c.create_line(x, 105, dx, 174, fill=col)
                    tag = f"n{j}_{k}"
                    c.create_rectangle(
                        dx - 32,
                        173,
                        dx + 32,
                        204,
                        fill=self.edge,
                        outline=col,
                        tags=tag,
                    )
                    c.create_text(
                        dx, 188, text=f"#{key}", fill=self.fg, font=(FONT, 9), tags=tag
                    )
                    c.tag_bind(tag, "<Button-1>", lambda ev, key=key: self.follow(key))
                c.create_rectangle(
                    x - 101, 78, x + 101, 119, fill=self.card, outline=col, width=2
                )
                c.create_text(
                    x,
                    98,
                    text=f"{name.title()}  {getattr(p,name)}  ({len(links[name])})",
                    fill=col,
                    font=(FONT, 9, "bold"),
                )
            c.create_rectangle(
                center - 60, 10, center + 60, 46, fill=self.fg, outline=""
            )
            c.create_text(
                center, 28, text=f"#{i}", fill=self.bg, font=(FONT, 11, "bold")
            )

        c.bind("<Configure>", paint)
        self.label(
            self.body,
            "Click a linked ID. Three recent links per group, 60 unique payments below. Shared devices alone prove nothing.",
            9,
            self.dim,
            pady=9,
            wrap=705,
        )
        self.past(sorted(set().union(*links.values()), reverse=True)[:60])

    def results(self):
        s = self.s
        if not s.done:
            self.label(
                self.body,
                "Outcomes remain hidden until replay ends.",
                12,
                self.dim,
                pady=12,
            )
            return self.button(self.body, "Return to replay", lambda: self.go(1), True)
        m = s.result()
        self.strip(
            [
                ("REPLAY", m["n"], self.fg),
                ("IN QUEUE", m["selected"], self.accent),
                ("FALSE ALERTS", m["fp"], self.coral),
                ("MISSED CASES", m["fn"], self.coral),
            ]
        )
        a = self.box(self.body, card=True, pady=(0, 12))
        self.label(
            a,
            "Labeled value in the final daily queues",
            12,
            bold=True,
            padx=14,
            pady=12,
        )
        ratio = m["reviewed_paise"] / m["fraud_paise"] if m["fraud_paise"] else 0
        bar = self.box(a, padx=14)
        bar.config(bg=self.coral if m["fraud_paise"] else self.edge, height=16)
        tk.Frame(bar, bg=self.accent).place(relwidth=ratio, relheight=1)
        line = self.box(a, padx=14, pady=10)
        self.label(
            line,
            "Inside   " + money(m["reviewed_paise"]),
            10,
            self.accent,
            True,
            side="left",
        )
        self.label(
            line,
            "Outside   " + money(m["missed_paise"]),
            10,
            self.coral,
            True,
            side="right",
        )
        self.label(
            a,
            "These amounts describe queue coverage. No payment was blocked or recovered.",
            9,
            self.dim,
            padx=14,
            pady=(0, 12),
        )
        self.label(
            self.body,
            f'{s.method}    ·    {s.cut}% cutoff    ·    {s.cap} places per day    ·    {m["flags"]} over cutoff',
            10,
            self.dim,
            pady=6,
        )
        self.table(
            self.body,
            [("Decision", 150), ("Labeled fraud", 120), ("Ordinary", 120)],
            [
                ("yes", ("Selected", m["tp"], m["fp"])),
                ("no", ("Outside queue", m["fn"], m["tn"])),
            ],
            height=2,
        )
        self.label(
            self.body,
            f'Precision  {pct(m["precision"])}     Recall  {pct(m["recall"])}     F1  {dec(m["f1"])}     AUC  {dec(m["auc"])}     AP  {dec(m["ap"])}',
            10,
            self.teal,
            pady=12,
        )

        def show(v):
            self.filter = v
            self.query = ""
            self.go(2)

        bar = self.box(self.body)
        self.button(bar, "Inspect misses", lambda: show("Missed"), True)
        self.button(bar, "False alerts", lambda: show("False alerts"), padx=7)
        self.button(bar, "Reports", lambda: self.go(7), side="right")

    def history(self):
        bar = self.box(self.body, pady=(0, 10))
        self.label(bar, "Seed   ", 10, self.dim, side="left")
        field = tk.Entry(bar, font=(FONT, 11), width=9)
        field.insert(
            0, str(self.s.e.seed + 1 if self.s and self.s.e.seed < 999999 else 42)
        )
        field.pack(side="left", ipady=5)

        def upload():
            p = fd.askopenfilename(filetypes=[("AEGIS scenario", "*.json")])
            if p:
                self.open(load_seed(p))

        def save():
            p = fd.asksaveasfilename(
                defaultextension=".json", initialfile=f"aegis-{self.s.e.seed}.json"
            )
            if p:
                with open(p, "x", encoding="utf8") as f:
                    json.dump(configuration(self.s.e.seed), f, ensure_ascii=False)
                self.msg.config(text="Scenario seed saved.")

        self.button(bar, "Generate", lambda: self.open(int(field.get())), True, padx=8)
        self.button(bar, "Import seed", upload)
        if self.s:
            self.button(bar, "Save current seed", save, padx=6)
        self.label(
            self.body,
            "Each seed has one policy. Reopen by double-clicking a run. Imported files contain only a seed and format.",
            9,
            self.dim,
            wrap=700,
            pady=8,
        )
        rows = [
            (seed, (seed, method, f"{c}%", b, f"{pos} / {size}", created))
            for seed, method, c, b, pos, size, created in self.db.history()
        ]
        if not rows:
            self.label(
                self.body,
                "Freeze a policy to save your first run.",
                11,
                self.teal,
                pady=12,
            )
        self.table(
            self.body,
            [
                ("Seed", 60),
                ("Model", 88),
                ("Cutoff", 60),
                ("Limit", 60),
                ("Progress", 118),
                ("Created UTC", 160),
            ],
            rows,
            lambda k: self.open(int(k)),
        )

    def reports(self):
        def write():
            if not self.s.done:
                return self.msg.config(text="Finish replay before exporting outcomes.")
            p = fd.askdirectory()
            if p:
                self.msg.config(text="Saved " + export(self.s, p).name)

        def backup():
            p = fd.asksaveasfilename(
                defaultextension=".db", initialfile="aegis-copy.db"
            )
            if p:
                self.db.backup(p)
                self.msg.config(text="Snapshot verified.")

        def restore():
            p = fd.askopenfilename(filetypes=[("Trusted snapshot", "*.db")])
            if p and mb.askyesno(
                "Restore workspace",
                "Replace the entire workspace with this trusted snapshot? An automatic safety copy is created first.",
            ):
                session, safety = self.db.restore(p, Experiment)
                self.use(session)
                self.note = "Backup saved as " + safety.name
                self.build()

        for name, t, cmd in [
            (
                "Export results",
                "Export the completed replay, notes and evaluation as CSV, Markdown and JSON.",
                write,
            ),
            (
                "Back up",
                "Save a verified copy of every frozen run, review and checkpoint.",
                backup,
            ),
            (
                "Restore",
                "Restore a trusted workspace snapshot. Existing runs are replaced after a safety copy.",
                restore,
            ),
        ]:
            p = self.box(self.body, card=True, pady=(0, 12))
            self.button(p, name, cmd, True, side="right", padx=14, pady=20)
            self.label(p, t, 10, self.dim, wrap=475, side="left", padx=16)
        self.label(
            self.body,
            "Local workspace   ·   " + str(self.db.path),
            9,
            self.dim,
            wrap=700,
        )


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
