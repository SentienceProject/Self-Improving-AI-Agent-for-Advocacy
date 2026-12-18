#!/usr/bin/env python3
"""Your task list: what Claude has left for you to do, in one place you can read and edit.

    python3 scripts/tasks.py list                     open tasks, deadlines first
    python3 scripts/tasks.py add "Title" [--do "..."] [--why "..."] [--due YYYY-MM-DD] [--source "..."] [--by "..."]
                                                      add a task (an open one with the same title isn't added twice)
    python3 scripts/tasks.py update <id> [--status open|half|waiting] [--note "..."] [--due YYYY-MM-DD|none]
    python3 scripts/tasks.py done <id> [--note "what happened"]
    python3 scripts/tasks.py drop <id> [--note "why"]
    python3 scripts/tasks.py tidy                     move ticked tasks to done.md and number new ones

<id> is a task's number (T12 or 12) or a few words of its title.

The list is workspace/tasks/current.md; finished and dropped tasks move to workspace/tasks/done.md with what
happened. Both are private (workspace/ is never published). Sessions add a task whenever they leave something for
you (anything an action table would mark ❗️) and mark it when you say you've done it. You can also edit the files
yourself: tick a box ([x] done, [-] dropped, [~] half done, […] waiting on someone else), add notes anywhere in a
task, or write a new task as a "## [ ] Title" heading; the next command tidies up (numbers it, moves ticked ones).

--dir <folder> keeps the two files somewhere else (a maintainer copy, say), and --prefix MT numbers its tasks MT1,
MT2... so they can't be mixed up with yours. The follow-up brief
(scripts/followups.py) can be built from this list alone; setup.py asks.
"""
import argparse
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DEFAULT_DIR = HERE / "workspace" / "tasks"

MARKS = {" ": "open", "~": "half", "…": "waiting", "x": "done", "-": "dropped"}
MARK_OF = {v: k for k, v in MARKS.items()}
MARK_OF["waiting"] = "…"
ALIASES = {"open": "open", "todo": "open", "half": "half", "half done": "half", "partly": "half", "~": "half",
           "waiting": "waiting", "blocked": "waiting", "done": "done", "x": "done", "dropped": "dropped",
           "drop": "dropped", "-": "dropped"}
# A task's number is read only with the " · " that this script writes, so a title like "COP30 - briefing" or
# "Q4: report" written by hand keeps its words.
HEAD = re.compile(r"^## \[(.?)\]\s*(?:([A-Z]{1,3}\d+)\s*·\s*)?(.*?)\s*$")
DUE = re.compile(r"^Due:\s*(.*?)\s*$", re.I | re.M)
ISO = re.compile(r"\d{4}-\d{2}-\d{2}")

CURRENT_TOP = """# Your tasks

What Claude has left for you to do. Sessions add to this list and mark things off when you tell them; you can
edit it too. Tick a box to change a task: [x] done, [-] dropped, [~] half done, […] waiting on someone else. Add
notes anywhere in a task (a "What happened:" line is a good place). A new task is a "## [ ] Title" heading. Ticked
tasks move to done.md the next time `python3 scripts/tasks.py` runs.
"""
DONE_TOP = """# Done and dropped tasks

Moved here from current.md, newest first, with what happened.
"""


class Task:
    def __init__(self, mark, tid, title, body):
        self.mark, self.id, self.title, self.body = mark if mark in MARKS else " ", tid, title, body

    @property
    def status(self):
        return MARKS[self.mark]

    def due(self):
        """The deadline as a date, or None (no Due line, or one in words like "soon")."""
        m = DUE.search(self.body)
        d = ISO.search(m.group(1)) if m else None
        try:
            return date.fromisoformat(d.group(0)) if d else None
        except ValueError:
            return None

    def text(self):
        return f"## [{self.mark}] {self.id + ' · ' if self.id else ''}{self.title}\n" + self.body.rstrip("\n") + "\n"


def parse(text):
    """(text before the first task, [Task])."""
    top, tasks, cur, body = [], [], None, []
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            if cur:
                tasks.append(Task(*cur, "\n".join(body)))
            cur, body = ((m.group(1) or " ").replace("X", "x"), m.group(2), m.group(3)), []
        elif cur:
            body.append(line)
        else:
            top.append(line)
    if cur:
        tasks.append(Task(*cur, "\n".join(body)))
    return "\n".join(top).strip() + "\n", tasks


def render(top, tasks):
    return top.rstrip("\n") + "\n\n" + "\n".join(t.text() for t in tasks)


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


class Lock:
    """A lock file, so two sessions writing at once don't lose each other's tasks. A lock older than a minute is
    taken over (its session died)."""

    def __init__(self, d):
        self.path = d / ".lock"

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(200):
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > 60:
                        self.path.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                time.sleep(0.05)
        raise SystemExit(f"The task list is locked ({self.path}); try again, or delete that file if no session is "
                         "using it.")

    def __exit__(self, *a):
        self.path.unlink(missing_ok=True)


class Lists:
    def __init__(self, d, prefix="T"):
        self.dir, self.prefix = Path(d), prefix
        self.cur, self.done_f = self.dir / "current.md", self.dir / "done.md"

    def read(self, f, top):
        try:
            return parse(f.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return top, []

    def write(self, f, top, tasks):
        tmp = f.with_name(f.name + ".tmp")
        tmp.write_text(render(top, tasks), encoding="utf-8")
        os.replace(tmp, f)

    def load(self):
        self.ctop, self.open = self.read(self.cur, CURRENT_TOP)
        self.dtop, self.closed = self.read(self.done_f, DONE_TOP)

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        self.write(self.cur, self.ctop, self.open)
        self.write(self.done_f, self.dtop, self.closed)

    def tidy(self):
        """Number new tasks and move ticked ones to done.md. Returns the tasks moved."""
        n = self.last_number()
        for t in self.open:
            if not t.id:
                n += 1
                t.id = f"{self.prefix}{n}"
        moved = [t for t in self.open if t.status in ("done", "dropped")]
        for t in moved:
            if not re.search(r"^(Done|Dropped):", t.body, re.M):
                t.body = t.body.rstrip("\n") + f"\n{'Done' if t.status == 'done' else 'Dropped'}: {date.today()}"
        self.open = [t for t in self.open if t not in moved]
        self.closed = moved[::-1] + self.closed
        return moved

    def last_number(self):
        nums = [int(t.id[len(self.prefix):]) for t in self.open + self.closed
                if t.id and re.fullmatch(rf"{self.prefix}\d+", t.id)]
        return max(nums, default=0)

    def find(self, key):
        key = str(key).strip()
        m = re.fullmatch(rf"(?:{self.prefix})?(\d+)", key, re.I)
        if m:
            hits = [t for t in self.open if t.id == f"{self.prefix}{m.group(1)}"]
        else:
            k = norm(key)
            hits = [t for t in self.open if k and k in norm(t.title)]
        if len(hits) == 1:
            return hits[0]
        if not hits:
            closed = [t for t in self.closed if (m and t.id == f"{self.prefix}{m.group(1)}")]
            raise SystemExit(f"{key}: already {closed[0].status} (in done.md)" if closed else
                             f"No open task matches {key!r}. See: python3 scripts/tasks.py list")
        raise SystemExit(f"{key!r} matches several tasks: " + ", ".join(f"{t.id} {t.title}" for t in hits))


def set_line(body, key, value):
    """Replace a "Key: ..." line, or add one at the end."""
    pat = re.compile(rf"^{key}:.*$", re.M)
    if value is None:
        return pat.sub("", body).replace("\n\n\n", "\n\n")
    return pat.sub(f"{key}: {value}", body, count=1) if pat.search(body) else body.rstrip("\n") + f"\n{key}: {value}"


def add_note(body, note):
    """Append a dated note to the task's "What happened:" line."""
    stamp = f"({date.today():%d %b}) {note.strip()}"
    m = re.search(r"^What happened:(.*)$", body, re.M)
    if m:
        old = m.group(1).strip()
        return body[:m.start()] + f"What happened: {old + ' ' if old else ''}{stamp}" + body[m.end():]
    return body.rstrip("\n") + f"\nWhat happened: {stamp}"


def check_due(s):
    if s is None or s.lower() in ("none", "no", ""):
        return None
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        raise SystemExit(f"--due takes a date like 2026-12-31 (or 'none'), not {s!r}")


def ordered(tasks):
    """Deadlines first (soonest first), then the rest in list order."""
    return sorted(tasks, key=lambda t: (t.due() is None, t.due() or date.max))


def summary_line(t, today=None):
    today = today or date.today()
    d, bits = t.due(), []
    if d:
        days = (d - today).days
        bits.append("OVERDUE " + d.strftime("%d %b") if days < 0 else "due today" if days == 0 else
                    "due tomorrow" if days == 1 else f"due {d:%a %d %b}")
    if t.status in ("half", "waiting"):
        bits.append("half done" if t.status == "half" else "waiting on someone")
    # a task written by hand has no number until the next tasks.py command gives it one
    return f"{t.id + ' ' if t.id else ''}{t.title}" + (f" ({', '.join(bits)})" if bits else "")


def counts(d, today=None):
    """(open, due within 7 days or overdue) for another folder's list (the follow-up brief's extra lists)."""
    today = today or date.today()
    _, tasks = Lists(d).read(Path(d) / "current.md", "")
    tasks = [t for t in tasks if t.status not in ("done", "dropped")]
    return len(tasks), [t for t in tasks if t.due() and t.due() <= today + timedelta(days=7)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=os.environ.get("TASKS_DIR") or str(DEFAULT_DIR))
    ap.add_argument("--prefix", default="T", help="letters before task numbers (T12); another list can use its own")
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("add")
    a.add_argument("title")
    for f in ("do", "why", "due", "source", "by"):
        a.add_argument(f"--{f}")
    u = sub.add_parser("update")
    u.add_argument("id")
    u.add_argument("--status")
    u.add_argument("--note")
    u.add_argument("--due")
    for name in ("done", "drop"):
        p = sub.add_parser(name)
        p.add_argument("id")
        p.add_argument("--note")
    sub.add_parser("list")
    sub.add_parser("tidy")
    args = ap.parse_args(argv)
    if not args.cmd:
        print(__doc__)
        return 0
    if not re.fullmatch(r"[A-Z]{1,3}", args.prefix):
        raise SystemExit("--prefix takes one to three capital letters, like T or MT")
    L = Lists(args.dir, args.prefix)
    with Lock(L.dir):
        L.load()
        moved = L.tidy()
        if args.cmd == "add":
            title = " ".join(args.title.split())
            if not title:
                raise SystemExit("A task needs a title.")
            same = [t for t in L.open if norm(t.title) == norm(title)]
            if same:
                print(f"Already on the list: {same[0].id} {same[0].title}")
            else:
                n = L.last_number() + 1
                due = check_due(args.due)
                lines = ([f"Due: {due}"] if due else []) + [f"Added: {date.today()}" + (f" by {args.by}" if args.by else "")]
                for key, val in (("Why", args.why), ("Do", args.do), ("Source", args.source)):
                    if val:
                        lines.append(f"{key}: {' '.join(val.split())}")
                t = Task(" ", f"{L.prefix}{n}", title, "\n".join(lines))
                L.open.append(t)
                print(f"Added {t.id}: {title}")
        elif args.cmd == "update":
            t = L.find(args.id)
            if args.status:
                st = ALIASES.get(args.status.lower())
                if not st:
                    raise SystemExit(f"--status takes open, half or waiting (or use done/drop), not {args.status!r}")
                t.mark = MARK_OF[st]
            if args.due is not None:
                t.body = set_line(t.body, "Due", check_due(args.due))
            if args.note:
                t.body = add_note(t.body, args.note)
            moved += L.tidy()
            print(f"Updated {t.id}: {t.title} ({t.status})")
        elif args.cmd in ("done", "drop"):
            t = L.find(args.id)
            t.mark = "x" if args.cmd == "done" else "-"
            if args.note:
                t.body = add_note(t.body, args.note)
            moved += L.tidy()
            print(f"{'Done' if args.cmd == 'done' else 'Dropped'}: {t.id} {t.title} (moved to done.md)")
        elif args.cmd == "list":
            if not L.open:
                print("No open tasks.")
            for t in ordered(L.open):
                print("- " + summary_line(t))
        if args.cmd != "list" or moved or not L.cur.exists():
            L.save()
        if args.cmd in ("tidy", "list") and moved:
            print(f"Moved {len(moved)} ticked task(s) to done.md: " + ", ".join(t.id for t in moved))
    return 0


if __name__ == "__main__":
    sys.exit(main())
