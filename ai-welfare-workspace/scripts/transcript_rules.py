"""Which Claude Code transcript folders a hardened session may read (used by .claude/hooks/transcript_guard.py and
setup.py).

~/.claude/projects/ holds one folder of session transcripts per project folder, named after the folder's path with
every character that isn't a letter or digit turned into "-" (/home/a/ws -> -home-a-ws). Three kinds:

  deny   eval runs: they show the eval tasks, judge notes and earlier attempts, which must stay hidden. Recognized
         by where they ran, not by name, so new kinds of run are covered too: anything in the temp folder (judges,
         answerers, small and length checks, tech-watch trials), ~/ai-welfare-copies (the harness's copies of the
         workspace) and ~/ai-welfare-trials (techtest's trial copies). Plus my/transcripts.json "deny".
  ask    the maintainer's sessions: they can hold eval tasks too, so the person decides each time. Sessions run in
         the eval harness folder or at the repository's root (its memory/ folder is readable), plus
         my/transcripts.json "ask".
  allow  everything else: this workspace's own sessions, other workspaces, other projects.

my/transcripts.json (optional, private): {"ask": ["~/some/folder", ...], "deny": [...]}. A folder listed there
covers the sessions run in it and in the folders below it.
"""
import json
import os
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOTS = ["/tmp"]   # with tempfile.gettempdir(): where the harness's judges and checks run


def folder_name(path):
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def projects_dir():
    return Path(os.path.realpath(Path.home() / ".claude" / "projects"))


def is_git_dir(dot_git):
    """A real repository's .git: a folder with a HEAD file, or a "gitdir:" file (worktree, submodule). Claude Code's
    sandbox can leave placeholder folders named .git (hooks, config, worktrees, ... but no HEAD) in a working folder
    that isn't the repository's root; those don't count."""
    try:
        if dot_git.is_dir():
            return (dot_git / "HEAD").is_file() and (dot_git / "HEAD").stat().st_size > 0
        return dot_git.is_file() and dot_git.read_text(encoding="utf-8", errors="replace").startswith("gitdir:")
    except OSError:
        return False


def git_root(start):
    return next((d for d in (start, *start.parents) if is_git_dir(d / ".git")), None)


def _covers(names):
    """A test for project folder names: the folder itself or any folder below it."""
    names = [n for n in names if n and n != "-"]
    return lambda n: any(n == x or n.startswith(x + "-") for x in names)


def rules(workspace=ROOT):
    """(own folder name, repo-root folder name or None, is_eval(name), is_ask(name))."""
    workspace = Path(workspace).resolve()
    home = Path.home()
    try:
        mine = json.loads((workspace / "my" / "transcripts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        mine = {}
    expand = lambda ps: [folder_name(Path(os.path.expanduser(p)).resolve()) for p in ps or []]
    temps = {t for x in (*TEMP_ROOTS, tempfile.gettempdir()) for t in (x, os.path.realpath(x))}
    deny = [folder_name(t) for t in temps] + [folder_name(home / "ai-welfare-copies"),
                                             folder_name(home / "ai-welfare-trials")] + expand(mine.get("deny"))
    root = git_root(workspace)
    root_name = folder_name(root) if root and root != workspace else None
    ask = expand(mine.get("ask")) + [folder_name(workspace.parent / "ai-welfare-eval-harness")]
    own = folder_name(workspace)
    is_ask_prefix, is_eval = _covers(ask), _covers(deny)
    is_ask = lambda n: is_ask_prefix(n) or (root_name is not None and n == root_name)
    return own, root_name, is_eval, is_ask


def kind(name, workspace=ROOT, own=None, r=None):
    """"allow", "ask" or "deny" for a project folder name. own: this session's folder name, if known. r: rules(),
    if already worked out."""
    own_name, root_name, is_eval, is_ask = r or rules(workspace)
    if name in (own, own_name):
        return "allow"
    if is_eval(name):
        return "deny"
    if is_ask(name):
        return "ask"
    return "allow"


def readable_folders(workspace=ROOT):
    """The folders hardened Bash may read (sandbox allowRead): this workspace's own, the repository's memory/,
    and every existing folder of the "allow" kind. Folders made later stay hidden from Bash until the layer is
    re-merged (setup.py --reapply); the Read tool's hook decides about them on its own."""
    projects = projects_dir()
    r = rules(workspace)
    own, root_name = r[0], r[1]
    out = [projects / own]
    if root_name:
        out.append(projects / root_name / "memory")
    try:
        names = sorted(p.name for p in projects.iterdir() if p.is_dir())
    except OSError:
        names = []
    out += [projects / n for n in names if n != own and kind(n, r=r) == "allow"]
    return [p.as_posix() for p in out]
