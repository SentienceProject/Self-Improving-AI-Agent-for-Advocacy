#!/usr/bin/env python3
"""Set up the advocacy workspace in a folder, and update it later, without git (for the Claude Code plugin).

    python3 workspace_sync.py install <folder>    download the workspace into <folder> and run its setup (asks nothing)
    python3 workspace_sync.py status <folder>     say whether a newer version has been published
    python3 workspace_sync.py update <folder>     bring <folder> up to the published version

It downloads the repository's current version from GitHub as a zip (about 1 MB) and writes only its
`ai-welfare-workspace/` folder: the eval harness and its tasks in the same zip are never written to disk. The folder
then works exactly like a downloaded workspace: CLAUDE.md, the ask-first rules and the hooks all load from there.
Only github.com is contacted, with a generic name and nothing about you.

Updating keeps your work: my/ and workspace/ are never touched (only their few published files are added when
missing). A published file you never changed is replaced with the new version. One you (or tech watch) changed is
replaced too, as `scripts/update.py` does, but your version is kept first in .advocacy-backups/<time>/. A file you
deleted stays deleted. A file the new version no longer has is removed only if you never changed it. The folder's
.advocacy-plugin.json records the version it has and each file's fingerprint, so the next update can tell your
changes from the maintainer's.

ADVOCACY_SOURCE (an environment variable) may name a local workspace folder or zip to use instead of GitHub, for
testing. From a git checkout it takes exactly `git ls-files`, so nothing private comes along.
"""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

REPO = "SentienceProject/Self-Improving-AI-Agent-for-Advocacy"
SUBDIR = "ai-welfare-workspace"
MARKER = ".advocacy-plugin.json"
AGENT = {"User-Agent": "advocacy-workspace-plugin"}
PRIVATE = (".env", ".claude/settings.local.json", "scripts/integrity.json")


def unsafe(rel):
    """A path that could land outside the folder (absolute, a drive, \\, or ..): never written, whatever the source."""
    parts = rel.split("/")
    return not rel or rel.startswith("/") or "\\" in rel or ":" in parts[0] or any(x in ("", ".", "..") for x in parts)


def private(rel):
    """Places that hold a person's own files: never written, except the few files the repository publishes there.
    (A published download has none of these anyway; this is a safeguard, above all for local test sources.)"""
    parts = rel.split("/")
    if rel in PRIVATE or rel.startswith(".env.") or rel.endswith(".pyc") or "__pycache__" in parts:
        return True
    if parts[0] == "my":
        return rel != "my/README.md"
    if parts[0] == "workspace":
        return not (rel.endswith("/.gitkeep") or rel.startswith("workspace/assets/seed-decks/")
                    or rel == "workspace/corpus/SOURCES.md" or rel.startswith("workspace/proposals/README"))
    if parts[0] == "techwatch" and len(parts) > 2 and parts[1] in ("inbox", "proposals", "staged", "state", "logs",
                                                                     "evaluations", "evaluations-full"):
        return not (rel.endswith("/.gitkeep") or rel == "techwatch/proposals/_TEMPLATE.md")
    return False


def get(url, timeout=30):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=timeout) as r:
        return r.read()


def latest_commit(timeout=10):
    """The newest published commit that changed the workspace folder (its full id), or None if GitHub can't be
    reached."""
    try:
        data = json.loads(get(f"https://api.github.com/repos/{REPO}/commits?path={SUBDIR}&per_page=1", timeout))
        return data[0]["sha"] if data else None
    except (OSError, ValueError, KeyError, IndexError):
        return None


def from_zip(raw):
    """{relative path: bytes} for the workspace's files in a zip: GitHub's zip of the repository (only its
    ai-welfare-workspace/ folder is read) or a zip of the workspace folder itself."""
    out = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        marker = next((n for n in names if n.split("/")[-2:-1] == [SUBDIR]
                       or n.endswith(f"/{SUBDIR}/CLAUDE.md")), None)
        if marker:
            prefix = marker[:marker.index(f"{SUBDIR}/") + len(SUBDIR) + 1]
        else:
            top = next((n for n in names if n == "CLAUDE.md" or n.count("/") == 1 and n.endswith("/CLAUDE.md")), None)
            prefix = top[:-len("CLAUDE.md")] if top else None
        if prefix is None:
            return out
        for n in names:
            rel = n[len(prefix):] if n.startswith(prefix) else None
            if rel and not unsafe(rel) and not private(rel):
                out[rel] = z.read(n)
    return out


def from_folder(root):
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "."], capture_output=True, timeout=60)
        listed = [x for x in r.stdout.decode("utf-8").split("\0") if x] if r.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        listed = []
    rels = listed or [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]
    return {rel: (root / rel).read_bytes() for rel in sorted(rels)
            if not unsafe(rel) and (root / rel).is_file() and not (root / rel).is_symlink() and not private(rel)}


def fetch(commit=None):
    """(files, commit id or None): the workspace's published files, from ADVOCACY_SOURCE or GitHub."""
    src = os.environ.get("ADVOCACY_SOURCE")
    if src:
        p = Path(src).expanduser()
        return (from_zip(p.read_bytes()) if p.suffix == ".zip" else from_folder(p)), None
    commit = commit or latest_commit()
    ref = commit or "refs/heads/main"
    try:
        raw = get(f"https://codeload.github.com/{REPO}/zip/{ref}", timeout=120)
    except OSError as e:
        sys.exit(f"Couldn't download the workspace from GitHub ({e}). Check the internet connection and try again.")
    try:
        files = from_zip(raw)
    except zipfile.BadZipFile:
        sys.exit("The download from GitHub was incomplete. Check the internet connection and try again.")
    if "CLAUDE.md" not in files:
        sys.exit("The download didn't contain the workspace. Please report this (an issue on the repository).")
    return files, commit or latest_commit()   # (main could move in between; the next check then offers it again)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def version_id(prints):
    return hashlib.sha256(json.dumps(prints, sort_keys=True).encode()).hexdigest()[:12]


def read_marker(dest):
    try:
        return json.loads((dest / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_marker(dest, files, commit, prints):
    version = files.get("VERSION", b"?").decode("utf-8", "replace").strip()
    (dest / MARKER).write_text(json.dumps({"version": version, "commit": commit, "id": version_id(prints),
                                           "installed": time.strftime("%Y-%m-%d"), "files": prints}, indent=1) + "\n",
                               encoding="utf-8")
    return version


def write(dest, rel, data):
    target = dest / rel
    if unsafe(rel) or not target.parent.resolve().is_relative_to(dest.resolve()):
        raise SystemExit(f"Refused to write {rel}: it would land outside {dest}.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    if rel.endswith((".py", ".sh")):
        target.chmod(0o755)


PROTECTED = "scripts/integrity.json"   # the proposal system's fingerprints of protected files (setup.py makes it)


def drifted(dest):
    """Protected files that no longer match scripts/integrity.json, or None without one (as scripts/update.py)."""
    try:
        data = json.loads((dest / PROTECTED).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return [rel for rel, h in data.items() if not (dest / rel).is_file() or digest((dest / rel).read_bytes()) != h]


def bless(dest, before, changed):
    """Record what the update brought in the integrity manifest, so the proposal system accepts it; leave a protected
    file that had already changed some other way flagged, as scripts/update.py does."""
    if before is None:
        return
    if not before:
        subprocess.run([sys.executable, str(dest / "scripts" / "validate_proposal.py"), "--init"], cwd=dest,
                       capture_output=True, timeout=120)
        return
    data = json.loads((dest / PROTECTED).read_text(encoding="utf-8"))
    for rel in changed:
        if rel in data and rel not in before:
            if (dest / rel).is_file():
                data[rel] = digest((dest / rel).read_bytes())
            else:
                data.pop(rel)
    (dest / PROTECTED).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"These protected files had changed before the update, so the proposal system still flags them: "
          f"{', '.join(before)}. If the changes are yours: python3 scripts/validate_proposal.py --init")


def run_setup(dest, *args):
    # input="" (an empty pipe) rather than DEVNULL: Windows reports its NUL device as a terminal, so setup would ask
    r = subprocess.run([sys.executable, str(dest / "setup.py"), *args], cwd=dest, input="",
                       capture_output=True, text=True, timeout=120)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def install(dest):
    dest = dest.resolve()
    if read_marker(dest):
        return print(f"The workspace is already set up in {dest}. To update it: python3 {Path(__file__)} update {dest}")
    if dest == Path.home().resolve():
        sys.exit("Not set up: that's your home folder. Choose (or make) a folder for the workspace, such as "
                 "Documents/Advocacy.")
    files, commit = fetch()
    clashes = [rel for rel in files if (dest / rel).exists()]
    if clashes:
        sys.exit(f"Not set up: {dest} already has files the workspace would overwrite ({', '.join(clashes[:5])}"
                 f"{' ...' if len(clashes) > 5 else ''}). Choose an empty folder, or a new one.")
    dest.mkdir(parents=True, exist_ok=True)
    for rel, data in files.items():
        write(dest, rel, data)
    version = write_marker(dest, files, commit, {rel: digest(d) for rel, d in files.items()})
    ok, out = run_setup(dest)
    print(f"Set up the workspace (version {version}) in {dest}: {len(files)} files."
          + ("" if ok else f"\nIts setup didn't finish ({out[-300:]}); it runs again by itself at the start of the "
                           "next session."))
    print("Next: Claude Code loads the workspace's instructions, rules and hooks in a new session in this folder (in "
          "the Claude app: + New, then pick this folder under Start from scratch; in a terminal: /exit, then claude). "
          "The plugin's start skill says when this session can carry on there instead.")


def status(dest, quiet=False, timeout=10):
    """(installed version, newer one is published?) for a folder the plugin set up; None if it isn't one, or (with
    GitHub unreachable) if it can't tell."""
    dest = dest.resolve()
    m = read_marker(dest)
    if not m:
        if not quiet:
            print(f"{dest} wasn't set up from the plugin (no {MARKER}).")
        return None
    if os.environ.get("ADVOCACY_SOURCE") or not m.get("commit"):   # testing, or GitHub wasn't reachable: contents
        files, _ = fetch()
        newer = version_id({rel: digest(d) for rel, d in files.items()}) != m.get("id")
    else:
        latest = latest_commit(timeout)
        if latest is None:
            if not quiet:
                print("Couldn't reach GitHub to check for updates. Try again later.")
            return None
        newer = latest != m.get("commit")
    if not quiet:
        print(f"Installed: version {m.get('version')} ({m.get('installed')}). "
              + ("A newer version has been published." if newer else "Up to date."))
    return m.get("version"), newer


def update(dest):
    dest = dest.resolve()
    m = read_marker(dest)
    if not m:
        sys.exit(f"{dest} wasn't set up from the plugin (no {MARKER}); nothing to update. (A git download updates "
                 "with python3 scripts/update.py.)")
    files, commit = fetch()
    prints = {rel: digest(d) for rel, d in files.items()}
    if version_id(prints) == m.get("id"):
        if commit:
            m["commit"] = commit
            (dest / MARKER).write_text(json.dumps(m, indent=1) + "\n", encoding="utf-8")
        return print("Already up to date.")
    old = m.get("files", {})
    before = drifted(dest)
    backup = dest / ".advocacy-backups" / time.strftime("%Y-%m-%d-%H%M%S")
    added, replaced, kept, left, removed, skipped = [], [], [], [], [], []
    for rel, new in prints.items():
        target = dest / rel
        if rel.split("/")[0] in ("my", "workspace") and target.exists():   # yours: only ever added when missing
            continue
        if not target.exists():
            if rel in old:   # installed before, and deleted here since: leave it gone
                skipped.append(rel)
                continue
            write(dest, rel, files[rel])
            added.append(rel)
            continue
        have = digest(target.read_bytes())
        if have == new:
            continue
        if have != old.get(rel):   # changed here: keep that version in the backup, then take the update
            (backup / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup / rel)
            kept.append(rel)
        write(dest, rel, files[rel])
        replaced.append(rel)
    for rel, was in old.items():
        target = dest / rel
        if rel not in prints and target.exists() and rel.split("/")[0] not in ("my", "workspace"):
            if digest(target.read_bytes()) == was:
                target.unlink()
                removed.append(rel)
            else:
                left.append(rel)
    version = write_marker(dest, files, commit, prints)   # deleted files stay listed, so they stay deleted
    bless(dest, before, replaced + added + removed)
    ok, out = run_setup(dest, "--reapply")
    print(f"Updated to version {version}: {len(replaced)} file(s) changed, {len(added)} added, {len(removed)} "
          "removed. Your my/ and workspace/ folders weren't touched.")
    if kept:
        print(f"You had changed {len(kept)} of the updated files; your versions are saved in "
              f"{backup.relative_to(dest)}:\n  " + "\n  ".join(kept))
    if left:
        print("No longer part of the workspace, but you had changed them, so they're left as they are:\n  "
              + "\n  ".join(left))
    if skipped:
        print(f"{len(skipped)} file(s) you had deleted stay deleted: " + ", ".join(skipped[:8])
              + (" ..." if len(skipped) > 8 else ""))
    if not ok:
        print(f"Re-applying the rules didn't finish ({out[-300:]}); run python3 setup.py --reapply in the folder.")
    print("Start a new session to load the update.")


def main(argv):
    if len(argv) != 2 or argv[0] not in ("install", "status", "update"):
        print(__doc__)
        return 2
    {"install": install, "status": status, "update": update}[argv[0]](Path(argv[1]).expanduser())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
