"""Two local front ends sharing the same notebook, reports and replay logic."""
from contextlib import closing
from pathlib import Path
import json
import sqlite3
import webbrowser

from .notebook import save, history, replay_study
from .workflow import study
from .literature import import_papers, load_jsonl

DEFAULT = "Does the Rigveda express uncertainty about creation?"
ERRORS = (ValueError, OSError, KeyError, TypeError, sqlite3.Error)


def catalog(database):
    with closing(sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        works = [r[0] for r in conn.execute("SELECT DISTINCT work FROM passages ORDER BY work")]
        count = conn.execute("SELECT COUNT(*) FROM passages").fetchone()[0]
        return works, count


def preview(run):
    a = run["analysis"]
    lines = [run["request"]["question"], "", a["conclusion"], "",
             f'{len(run["evidence"])} checked excerpts · {len(run["searches"])} searches · '
             f'{len(run["followups"])} follow-ups', ""]
    for reading in a["readings"]:
        lines.append(f'{reading["id"]}   {reading["reading"]}   ({len(reading["leads"])} leads)')
    for i, r in enumerate(run["evidence"], 1):
        p = r["passage"]
        lines.extend(["", f'[{i}] {p["work"]} · {p["reference"]} · {p["translator"]}',
                      f'{p["source_file"]} · {r["checks"]["quote_start"]}–{r["checks"]["quote_end"]}',
                      p["content_type"] + " · " + p["quality"], r["quote"]])
    return "\n".join(lines)


def terminal(database, memory, inputs):
    works, count = catalog(database)
    print(f"Scripture research · {count:,} passages · {len(works)} works")
    print("Enter a question or use /works, /history, /view N, /replay N, /quit")
    while True:
        try:
            q = input("\nQuestion › ").strip()
            if q in ("/quit", "/exit"):
                return
            if not q:
                continue
            if q == "/works":
                print("\n".join(works))
                continue
            if q.startswith("/"):
                items = history(memory)
                if q == "/history":
                    for i, entry in enumerate(items, 1):
                        print(i, entry["id"][:10], entry["question"])
                    continue
                cmd, _, index = q.partition(" ")
                if cmd not in ("/view", "/replay") or not index.isdigit() or not 1 <= int(index) <= len(items):
                    print("Choose a number from /history.")
                    continue
                key = items[int(index)-1]["id"]
                run = json.loads((memory / f"{key}.json").read_bytes())
                if cmd == "/replay":
                    print(replay_study(database, run, **inputs))
                    continue
            else:
                work = input("Work (blank for automatic) › ").strip() or None
                ref = input("Exact reference (optional) › ").strip() or None
                follow = int(input("Follow-ups 0–3 [0] › ").strip() or 0)
                run = study(database, q, work=work, reference=ref, follow=follow, **inputs)
                key = save(run, memory)
            print(preview(run))
            print("\nReport", (memory / f"{key}.html").resolve().as_uri())
        except (EOFError, KeyboardInterrupt):
            return
        except ERRORS as error:
            print("Could not complete this action.", error)


def launch(database, memory, inputs):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText

    works, count = catalog(database)
    root = tk.Tk()
    root.title("Scripture research · Local notebook")
    root.geometry("1020x720")
    root.minsize(850, 580)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(1, weight=1)
    header = tk.Frame(root, bg="#153d34", padx=24, pady=19)
    header.grid(row=0, column=0, sticky="ew")
    tk.Label(header, text="Scripture research", font=("Georgia", 26), bg="#153d34",
             fg="#fffdf6").pack(side="left")
    tk.Label(header, text=f"ON DEVICE    /    {count:,} PASSAGES", fg="#d1e8d8",
             bg="#153d34", font=("Helvetica", 11, "bold")).pack(side="right")
    page = ttk.Frame(root, padding=18)
    page.grid(row=1, column=0, sticky="nsew")
    page.columnconfigure(0, weight=1)
    page.rowconfigure(3, weight=1)
    question = tk.StringVar(value=DEFAULT)
    entry = ttk.Entry(page, textvariable=question, font=("Helvetica", 17))
    entry.grid(row=0, column=0, sticky="ew", ipady=5)
    controls = ttk.Frame(page)
    controls.grid(row=1, column=0, pady=12, sticky="ew")
    work = ttk.Combobox(controls, values=["Automatic"] + works, state="readonly", width=19)
    work.current(0)
    ref = ttk.Entry(controls, width=11)
    limit = ttk.Spinbox(controls, from_=1, to=20, width=3)
    limit.set(5)
    follow = ttk.Spinbox(controls, from_=0, to=3, width=3)
    follow.set(0)
    for text, field in [("Work", work), ("Reference", ref), ("Limit", limit), ("Follow-ups", follow)]:
        ttk.Label(controls, text=text).pack(side="left")
        field.pack(side="left", padx=(4, 10))
    status = tk.StringVar(value="Ready · Each study is saved locally.")
    ttk.Label(page, textvariable=status).grid(row=2, column=0, sticky="w", pady=(0, 8))
    text = ScrolledText(page, wrap="word", bg="#faf9f4", fg="#173e34", font=("Georgia", 16),
                        padx=20, pady=16, relief="flat", spacing3=6, width=60, height=12)
    text.grid(row=3, column=0, sticky="nsew")
    footer = ttk.Frame(page)
    footer.grid(row=4, column=0, sticky="ew", pady=(14, 0))
    stored = ttk.Combobox(footer, state="readonly", width=30)
    stored.pack(side="left")

    def refresh(key=None):
        nonlocal previous
        previous = history(memory)
        stored["values"] = [r["id"][:7] + " · " + r["question"] for r in previous]
        if previous:
            stored.current(next((i for i, r in enumerate(previous) if r["id"] == key), 0))

    def selected():
        if stored.current() < 0:
            raise ValueError("Run a study first")
        return memory / previous[stored.current()]["id"]

    def display(run):
        text.config(state="normal")
        text.delete("1.0", "end")
        text.insert("end", preview(run))
        text.config(state="disabled")
        status.set("Saved locally · Open report for the evidence graph, comparisons and search log.")

    def handle(action):
        try:
            action()
        except ERRORS as error:
            status.set("Action could not be completed.")
            messagebox.showerror("Research notebook", str(error))

    def run():
        status.set("Searching the local index and checking source lines…")
        root.update_idletasks()
        result = study(database, question.get(), work=None if work.current() == 0 else work.get(),
                       reference=ref.get().strip() or None, limit=int(limit.get()),
                       follow=int(follow.get()), **inputs)
        refresh(save(result, memory))
        display(result)

    def load():
        result = json.loads(selected().with_suffix(".json").read_bytes())
        req = result["request"]
        question.set(req["question"])
        work.set(req["work"] or "Automatic")
        ref.delete(0, "end")
        ref.insert(0, req["reference"] or "")
        limit.set(req["limit"])
        follow.set(req["follow"])
        display(result)

    def replay():
        result = replay_study(database, json.loads(selected().with_suffix(".json").read_bytes()), **inputs)
        status.set("Replay matched." if result["matched"] else
                   "Changed sections — " + ", ".join(result["changed_sections"]))

    def choose(kind):
        path = filedialog.askopenfilename(title="Select " + kind + " JSONL")
        if path:
            inputs[kind] = (import_papers if kind == "papers" else load_jsonl)(Path(path))
            status.set(f"Loaded {len(inputs[kind])} {kind} from {Path(path).name} for this session.")

    previous = []
    refresh()
    if previous:
        load()
    else:
        text.insert("end", "Enter a question above and choose Research.\n\n"
                    "The notebook saves the passages, line checks and decisions alongside an offline report.")
        text.config(state="disabled")
    stored.bind("<<ComboboxSelected>>", lambda event: handle(load))
    entry.bind("<Return>", lambda event: handle(run))
    ttk.Button(controls, text="Research", command=lambda: handle(run)).pack(side="right")
    for label, action in [("Open report", lambda: webbrowser.open(selected().with_suffix(".html").resolve().as_uri())),
                          ("Replay", replay), ("Load papers", lambda: choose("papers")),
                          ("Load reviews", lambda: choose("reviews"))]:
        ttk.Button(footer, text=label, command=lambda fn=action: handle(fn)).pack(side="left", padx=3)
    root.mainloop()
