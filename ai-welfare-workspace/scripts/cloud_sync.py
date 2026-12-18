#!/usr/bin/env python3
"""Use the workspace on your own computer AND from claude.ai/code: keep my/ and workspace/ the same in both places.

Your private cloud copy on GitHub (README, "Using it from claude.ai") keeps cloud sessions' work. This script, run
on your computer, brings that work into your local my/ and workspace/, and sends local changes up to the cloud copy,
so a session in either place starts with everything.

    python3 scripts/cloud_sync.py init <your private copy's GitHub URL>    once
    python3 scripts/cloud_sync.py                  sync now
    python3 scripts/cloud_sync.py --dry-run        say what a sync would do, change nothing
    python3 scripts/cloud_sync.py schedule on|off  sync every hour (cron, launchd or Task Scheduler)
    python3 scripts/cloud_sync.py status           the copy, the last sync, and whether it's scheduled

How it decides: it remembers each file as it was at the last sync. A file changed on one side only is copied to the
other. Changed on both sides differently: your local file stays where it is, the cloud's version is put beside it
as "<name>.cloud-<date>.<ext>", and both go up to the cloud copy; the sync says so. Removed on one side and unchanged
on the other: removed on the other side too, but a file removed locally because of the cloud is moved to the sync
folder's removed/ (never deleted), and the cloud copy's history keeps every version. If phone notifications are on
(scripts/notify.py), a file changed in both places sends one.

What's synced: my/ and workspace/, skipping the same things a cloud save skips (caches, .env files, links, nested
git repositories such as workspace/repos/, files over 50 MB), plus workspace/index/ and workspace/repos/ (rebuilt or downloaded again on each computer),
my/.setup-state.json and other per-computer state, and any glob you list in my/cloud-sync-skip.txt.

Safety: it only reads and writes inside my/ and workspace/ here and in its own folder (~/.local/share/
advocacy-cloud-sync/, or $ADVOCACY_CLOUD_SYNC_HOME), and it refuses a repository GitHub reports as public. Nothing
else in this workspace is touched, so the workspace works the same whether or not you sync, and a failed sync
changes nothing here. Each sync is one commit "Sync from <computer>" in the cloud copy (an empty one every couple of
hours when nothing changed). Its "Runs here: followups" line, when follow-ups are scheduled on this computer, tells
the cloud's scheduled follow-up job to skip while this computer is on (scripts/cloud.py), so briefs aren't written
twice; without that line the cloud job runs.

Line endings: the sync folder's clone stores files byte for byte (no CRLF/LF conversion), so a file copied down is
the same file the cloud copy holds, on Windows too.
"""
import fnmatch
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAVED = ("my", "workspace")
SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "venv"}
SKIP_PATHS = ["workspace/index/*", "workspace/repos/*", "my/.setup-state.json", "my/.cloud-update-check.json", "my/cloud-sync.json",
              "my/.techwatch-*", "workspace/tasks/.lock", "workspace/tasks/*.tmp", "*.pyc", ".env", ".env.*", "*/.env",
              "*/.env.*", "*/.DS_Store"]
TOO_BIG = 50 * 2**20
ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS": ""}
SYNC_MSG = "Sync from "
HEARTBEAT = 2 * 3600   # an empty "Sync from" commit this often when nothing changed: well inside cloud.py's
                       # COMPUTER_ON_HOURS (4), as the hourly check can add an hour


def _cloud():
    spec = importlib.util.spec_from_file_location("cloud", ROOT / "scripts" / "cloud.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Sync:
    def __init__(self, root=ROOT, home=None):
        self.root = Path(root)
        self.home = Path(home or os.environ.get("ADVOCACY_CLOUD_SYNC_HOME")
                         or Path.home() / ".local" / "share" / "advocacy-cloud-sync")
        self.config_file = self.root / "my" / "cloud-sync.json"

    # --- set-up -------------------------------------------------------------------------------------------------
    def config(self):
        try:
            return json.loads(self.config_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    @property
    def clone(self):
        url = self.config().get("repo", "")
        name = "-".join(url.rstrip("/").removesuffix(".git").split("/")[-2:]) or "copy"
        return self.home / name

    @property
    def base_file(self):
        return self.home / (self.clone.name + ".base.json")

    def git(self, *args, timeout=300, check=False):
        r = subprocess.run(["git", "-C", str(self.clone), *args], capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="surrogateescape",
                           env=ENV, stdin=subprocess.DEVNULL)
        if check and r.returncode:
            raise RuntimeError(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()[-400:]}")
        return r

    def init(self, url, check_public=True):
        if check_public:
            c = _cloud()
            tail = url.split("github.com", 1)[-1].lstrip(":/").removesuffix(".git")
            slug = "/".join(tail.split("/")[-2:]).lower()
            if slug in c.PUBLIC or c.is_public(slug) is not False:
                sys.exit(f"Not set up: {slug} is public (or GitHub couldn't say it's private). Syncing would "
                         "publish your profile, drafts and memory. Use your own PRIVATE copy.")
        self.config_file.parent.mkdir(exist_ok=True)
        self.config_file.write_text(json.dumps({"repo": url}, indent=2) + "\n", encoding="utf-8")
        if not (self.clone / ".git").exists():
            self.home.mkdir(parents=True, exist_ok=True)
            r = subprocess.run(["git", "clone", "--quiet", "--no-checkout", url, str(self.clone)],
                               capture_output=True, text=True, encoding="utf-8", errors="surrogateescape", env=ENV,
                               timeout=1800)
            if r.returncode:
                self.config_file.unlink()
                sys.exit("Couldn't clone it: " + r.stderr.strip()[-400:])
            self.git("sparse-checkout", "set", "--no-cone", "/my/", "/workspace/", check=True)
            self.raw_bytes()
            self.git("checkout", "--quiet", check=True)
        print(f"Set up: syncing with {url} (local folder {self.clone}). Run `python3 scripts/cloud_sync.py` to "
              "sync now.")

    def raw_bytes(self):
        """No line-ending conversion in the clone: what's checked out is what the cloud copy holds, and what's added is
        the local file as it is, so the hashes on both sides compare (Windows' core.autocrlf would differ)."""
        self.git("config", "core.autocrlf", "false")
        self.git("config", "core.eol", "lf")
        info = self.clone / ".git" / "info"
        info.mkdir(parents=True, exist_ok=True)
        (info / "attributes").write_text("* -text\n", encoding="utf-8")

    # --- reading both sides ---------------------------------------------------------------------------------------
    def skip_globs(self):
        extra = []
        try:
            for ln in (self.root / "my" / "cloud-sync-skip.txt").read_text(encoding="utf-8").splitlines():
                ln = ln.split("#", 1)[0].strip()
                if ln:
                    extra.append(ln)
        except OSError:
            pass
        return SKIP_PATHS + extra

    def skipped(self, rel, globs):
        name = rel.rsplit("/", 1)[-1]
        return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(name, g) for g in globs)

    def public_files(self):
        """Files under my/ and workspace/ that the public repository itself ships (my/README.md, .gitkeep files):
        updates bring those, not syncs."""
        r = subprocess.run(["git", "-C", str(self.root), "ls-files", "-z", "--", *SAVED], capture_output=True,
                           text=True, encoding="utf-8", errors="surrogateescape", timeout=60)
        return {p for p in r.stdout.split("\0") if p} | {"my/README.md"}

    def local_files(self, globs, too_big=None):
        """{relative path: Path} of the local files to sync. too_big: a set to collect files left out for size."""
        out = {}
        for top in SAVED:
            for d, dirs, names in os.walk(self.root / top):
                dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not (Path(d) / x / ".git").exists()
                           and not (Path(d) / x).is_symlink()]
                for n in names:
                    p = Path(d) / n
                    rel = p.relative_to(self.root).as_posix()
                    if p.is_symlink() or self.skipped(rel, globs):
                        continue
                    if p.stat().st_size > TOO_BIG:
                        if too_big is not None:
                            too_big.add(rel)
                        continue
                    out[rel] = p
        return out

    def cloud_files(self, globs):
        """{relative path: blob id} in the clone's HEAD."""
        r = self.git("ls-tree", "-r", "-z", "HEAD", "--", *SAVED)
        out = {}
        for entry in r.stdout.split("\0"):
            if not entry:
                continue
            meta, path = entry.split("\t", 1)
            mode, kind, blob = meta.split()
            if kind == "blob" and mode != "120000" and not self.skipped(path, globs) \
                    and not any(part in SKIP_DIRS for part in path.split("/")):
                out[path] = blob
        return out

    def hashes(self, files, base):
        """{rel: blob id} for local files, re-hashing only files whose size or mtime changed since the last sync."""
        out, todo = {}, []
        for rel, p in files.items():
            st = p.stat()
            b = base.get(rel)
            if b and b.get("size") == st.st_size and b.get("mtime") == st.st_mtime_ns and b.get("local"):
                out[rel] = b["local"]
            else:
                todo.append(rel)
        if todo:   # absolute paths: inside a repository, git reads relative ones from its top folder
            r = subprocess.run(["git", "hash-object", "--no-filters", "--stdin-paths"], cwd=self.root,
                               input="\n".join(str(files[rel].resolve()) for rel in todo) + "\n",
                               capture_output=True, text=True, encoding="utf-8", errors="surrogateescape",
                               timeout=1800)
            got = r.stdout.split()
            if r.returncode or len(got) != len(todo):
                # never guess: a file that can't be read must not look removed
                raise RuntimeError("couldn't read the local files: " + r.stderr.strip()[-300:])
            out.update(zip(todo, got))
        return out

    def load_base(self):
        try:
            return json.loads(self.base_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    # --- the sync ------------------------------------------------------------------------------------------------
    def plan(self):
        globs = self.skip_globs()
        base = self.load_base()
        big = set()
        files = self.local_files(globs, big)
        local = self.hashes(files, base)
        cloud = self.cloud_files(globs)
        self.cloud_blobs = cloud
        leave = big | self.public_files()
        acts = []
        for rel in sorted((set(local) | set(cloud) | set(base)) - leave):
            L, C, B = local.get(rel), cloud.get(rel), (base.get(rel) or {}).get("blob")
            if L == C:
                continue
            if L == B:                        # only the cloud changed it
                acts.append(("down", rel) if C else ("remove_local", rel))
            elif C == B:                      # only this computer changed it
                acts.append(("up", rel) if L else ("remove_cloud", rel))
            elif L is None:                   # removed here, changed in the cloud: keep the cloud's version
                acts.append(("down", rel))
            elif C is None:                   # changed here, removed in the cloud: keep this one
                acts.append(("up", rel))
            else:
                acts.append(("conflict", rel))
        return acts

    def conflict_name(self, rel):
        p = Path(rel)
        stamp = time.strftime("%Y%m%d-%H%M")
        return (p.parent / f"{p.stem}.cloud-{stamp}{p.suffix}").as_posix()

    def apply(self, acts):
        removed = self.home / "removed" / time.strftime("%Y-%m-%d-%H%M%S")
        staged = []
        for kind, rel in acts:
            here, there = self.root / rel, self.clone / rel
            if kind == "down":
                here.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(there, here)
            elif kind == "remove_local":
                (removed / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(here), str(removed / rel))
            elif kind == "up":
                there.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(here, there)
                staged.append(rel)
            elif kind == "remove_cloud":
                self.git("rm", "-q", "--cached", "--ignore-unmatch", "--", rel)
                there.unlink(missing_ok=True)
            elif kind == "conflict":
                other = self.conflict_name(rel)
                shutil.copy2(there, self.root / other)
                shutil.copy2(there, self.clone / other)
                shutil.copy2(here, there)
                staged += [rel, other]
        if staged:
            subprocess.run(["git", "-C", str(self.clone), "add", "-f", "--pathspec-from-file=-",
                            "--pathspec-file-nul"], input="\0".join(staged), text=True, encoding="utf-8",
                           errors="surrogateescape", capture_output=True,
                           env=ENV, timeout=600)

    def save_base(self):
        globs = self.skip_globs()
        files = self.local_files(globs)
        old = self.load_base()
        local = self.hashes(files, old)
        cloud = self.cloud_files(globs)
        base = {}
        for rel, blob in cloud.items():
            entry = {"blob": blob}
            if rel in files and local.get(rel) == blob:
                st = files[rel].stat()
                entry.update(local=blob, size=st.st_size, mtime=st.st_mtime_ns)
            base[rel] = entry
        tmp = self.base_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(base), encoding="utf-8")
        tmp.replace(self.base_file)

    def remember(self, acts):
        """Before a retry: record what this pass already brought here, so the retry compares against it (otherwise a
        file that came down, then changed again in the cloud, would look changed in both places)."""
        base = self.load_base()
        for kind, rel in acts:
            if kind in ("down", "conflict") and rel in getattr(self, "cloud_blobs", {}):
                base[rel] = {"blob": self.cloud_blobs[rel]}
            elif kind == "remove_local":
                base.pop(rel, None)
        tmp = self.base_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(base), encoding="utf-8")
        tmp.replace(self.base_file)

    def pull(self):
        self.raw_bytes()        # also for a clone made before this setting existed
        self.git("fetch", "--quiet", "origin", "main", check=True)
        self.git("reset", "--quiet", "--hard", "origin/main", check=True)

    def run(self, dry_run=False, tries=2):
        if not (self.clone / ".git").exists():
            sys.exit("Not set up yet: python3 scripts/cloud_sync.py init <your private copy's GitHub URL>")
        self.pull()
        acts = self.plan()
        counts = {}
        for kind, _ in acts:
            counts[kind] = counts.get(kind, 0) + 1
        if dry_run:
            for kind, rel in acts:
                print(f"  {kind:13} {rel}")
            print(summary(counts) or "Nothing to sync.")
            return counts
        self.apply(acts)
        if self.git("diff", "--cached", "--quiet").returncode:
            self.git("commit", "--quiet", "-m", self.message(summary(counts) or "no changes"), check=True)
        elif time.time() - self.last_sync() > HEARTBEAT:
            # nothing changed, but an empty commit now and then records that this computer is on (cloud sessions
            # read its time)
            self.git("commit", "--quiet", "--allow-empty", "-m", self.message("no changes"), check=True)
        else:
            self.save_base()
            print("Nothing to sync.")
            return counts
        push = self.git("push", "--quiet", "origin", "HEAD:main")
        if push.returncode:
            if tries > 1:   # a cloud session saved meanwhile: start again from its version
                self.remember(acts)
                return self.run(dry_run, tries - 1)
            raise RuntimeError("push failed: " + push.stderr.strip()[-400:])
        self.save_base()
        print(summary(counts) or "Nothing to sync; recorded that this computer is on.")
        if counts.get("conflict"):
            names = ", ".join(rel for kind, rel in acts if kind == "conflict")[:300]
            print("Changed in both places: the cloud's versions are beside your files as *.cloud-<date>.*")
            notify_phone(self.root, f"Changed both here and in the cloud: {names}. Your version stayed; the cloud's is "
                         "beside it as *.cloud-<date>.*")
        return counts

    def message(self, what):
        jobs = runs_here(self.root)
        return f"{SYNC_MSG}{socket.gethostname()}: {what}" + (f"\n\nRuns here: {', '.join(jobs)}" if jobs else "")

    def last_sync(self):
        """Unix time of this computer's newest "Sync from" commit in the cloud copy (0 if none). Another computer's
        syncs don't count: each one records that it is on, and what it runs."""
        t = self.git("log", "-1", "--format=%ct", "--fixed-strings", "--grep", f"{SYNC_MSG}{socket.gethostname()}:"
                     ).stdout.strip()
        return int(t) if t.isdigit() else 0

    def status(self):
        cfg = self.config()
        if not cfg:
            print("Not set up (python3 scripts/cloud_sync.py init <URL>).")
            return
        print(f"Cloud copy: {cfg.get('repo')}\nLocal folder: {self.clone}")
        last = self.git("log", "-1", "--format=%cr (%s)", "--grep", "^" + SYNC_MSG).stdout.strip()
        print(f"Last sync: {last or 'never'}")


def runs_here(root):
    """The scheduled jobs this computer runs itself (only follow-ups for now): the cloud's copies of them skip."""
    script = Path(root) / "scripts" / "followups.py"
    try:
        r = subprocess.run([sys.executable, str(script), "schedule", "status"], capture_output=True, text=True,
                           timeout=60, stdin=subprocess.DEVNULL, cwd=root)
        out = r.stdout.strip().lower()
        if r.returncode or "scheduled" not in out or "not scheduled" in out:
            return []
        # scheduled, but can it write a brief here (the `claude` command, phone notifications)? If not, the cloud
        # job should write it
        ok = subprocess.run([sys.executable, str(script), "can-run"], capture_output=True, text=True, timeout=60,
                            stdin=subprocess.DEVNULL, cwd=root)
    except (OSError, subprocess.SubprocessError):
        return []
    return ["followups"] if ok.returncode == 0 else []


def notify_phone(root, msg):
    script = Path(root) / "scripts" / "notify.py"
    if not script.exists():
        return
    try:
        subprocess.run([sys.executable, str(script), "Cloud sync", msg], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass


def summary(counts):
    words = {"down": "from the cloud", "up": "to the cloud", "remove_local": "removed here",
             "remove_cloud": "removed in the cloud", "conflict": "changed in both places"}
    return ", ".join(f"{n} {words[k]}" for k, n in counts.items() if n)


def schedule(action):
    sys.path.insert(0, str(ROOT / "scripts"))
    from scheduler import hourly
    home = Sync().home
    return hourly(action, "cloud-sync", ["scripts/cloud_sync.py", "--scheduled"], home / "sync.log", minute=11,
                  label="Cloud sync")


def main(a):
    s = Sync()
    if a and a[0] == "init":
        if len(a) < 2:
            sys.exit(__doc__)
        return s.init(a[1])
    if a and a[0] == "status":
        s.status()
        return schedule("status")
    if a and a[0] == "schedule" and len(a) > 1 and a[1] in ("on", "off", "status"):
        if a[1] == "on" and not s.config():
            sys.exit("Set it up first: python3 scripts/cloud_sync.py init <your private copy's GitHub URL>")
        return schedule(a[1])
    if a and a[0] not in ("--dry-run", "run", "--scheduled"):
        sys.exit(__doc__)
    if "--scheduled" in a:
        print(time.strftime("[%Y-%m-%d %H:%M] "), end="", flush=True)
    try:
        s.run(dry_run="--dry-run" in a)
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        sys.exit(f"Sync failed, nothing changed in your local files beyond what's listed above: {e}")


if __name__ == "__main__":
    main(sys.argv[1:])
