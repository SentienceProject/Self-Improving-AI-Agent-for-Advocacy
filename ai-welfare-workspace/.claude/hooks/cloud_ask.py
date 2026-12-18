#!/usr/bin/env python3
"""PreToolUse (cloud sessions only): make the workspace's ask-first rules ask in claude.ai/code too.

Cloud sessions run in auto mode, and there the permission rules' "ask" list didn't prompt in testing (a pip install
went through), while a hook's "ask" does prompt. So in a cloud session (CLAUDE_CODE_REMOTE=true) this hook reads the
same ask rules (.claude/settings.local.json, which scripts/cloud.py re-applies each session, and settings.json) and
answers "ask" for a tool call that matches one. On your own computer it does nothing: the rules work there as they
are. With --dangerously-skip-permissions (bypassPermissions) it stays quiet too: that was your choice.

Rules it understands: a bare tool name or glob (mcp__*send*); Bash(<command glob>) and PowerShell(<command glob>),
checked against each command of a compound command, also inside $(...), backticks, ( ... ), bash -c '...' and
eval, after setting aside env/command/exec/nohup/time wrappers, git's own options (git -C x push) and the program's
folder, with "python3 -m pip" read as "pip" too; Edit(<path glob>) (also Write, MultiEdit, NotebookEdit, under any
of those four names); and Read(<path glob>), which covers Grep and Glob too: they ask when the folder they search is
under a Read rule, or when Grep's file filter or Glob's pattern names such a file (.env, .ssh ...). Paths: "//x" is
the absolute path /x, "/x" is relative to the workspace, "~/x" is in the home folder, others match anywhere.

It errs toward asking: a command that only mentions a risky one in a subshell or a quoted script asks too.
"""
import fnmatch
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}
SEARCH_TOOLS = {"Grep", "Glob"}
SPLIT = re.compile(r"\|\||&&|\$\(|[;|\n&`(){}]")
ASSIGN = r"\w+=(?:'[^']*'|\"[^\"]*\"|\S*)"
ENV_PREFIX = re.compile(rf"^(?:{ASSIGN}\s+)+")
# words that run the command after them: set them (and their options) aside to see the real command
WRAPPER = re.compile(rf"^(?:(?:env(?:\s+-\S+)*(?:\s+{ASSIGN})*|(?:sudo|doas|run0|pkexec)(?:\s+-\S+)*|command|builtin|exec|nohup|time|nice(?:\s+-n\s*\S+)?|"
                     r"timeout(?:\s+-\S+)*\s+\S+|stdbuf(?:\s+-\S+)*|then|do|else|elif|if|while|until|!)\s+)+")
GIT_OPTS = re.compile(r"^git((?:\s+(?:-[Cc]\s+(?:'[^']*'|\"[^\"]*\"|\S+)|--(?:git-dir|work-tree|namespace|exec-path)(?:=|\s+)\S+|"
                      r"--no-pager|-P|--bare|--no-replace-objects|--literal-pathspecs|--paginate|-p))+)(?=\s|$)")
PY_PIP = re.compile(r"^(?:python[\d.]*|py)(?:\s+-(?!m\b)\S+)*\s+-m\s+pip\b")     # python3 -I -m pip, py -3 -m pip
INNER = re.compile(r"""(?:\b(?:ba|z|da|k)?sh\s+(?:-\w+\s+)*-\w*c\w*|\beval|\bpowershell(?:\.exe)?(?:\s+-\w+)*\s+-c(?:ommand)?|"""
                   r"""\bpwsh(?:\s+-\w+)*\s+-c(?:ommand)?)\s+('([^']*)'|"((?:[^"\\]|\\.)*)")""", re.I)


def ask_rules(root=ROOT):
    rules = []
    for name in ("settings.json", "settings.local.json"):
        try:
            d = json.loads((root / ".claude" / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rules += [r for r in (d.get("permissions") or {}).get("ask", []) if isinstance(r, str)]
    return rules


def expand(pattern, root=ROOT):
    """A rule's path pattern as an absolute glob ("*/x" for one that matches anywhere)."""
    if pattern.startswith("//"):
        return pattern[1:]
    if pattern.startswith("~/"):
        return str(Path.home()) + pattern[1:]
    if pattern.startswith("/"):
        return str(root) + pattern
    return "*/" + pattern.removeprefix("**/")


def path_matches(pattern, path, root=ROOT):
    pattern = expand(pattern, root)
    if fnmatch.fnmatchcase(path, pattern):
        return True
    return pattern.endswith("/**") and path == pattern[:-3]          # the folder itself


def command_forms(part):
    """The ways one simple command can be read: as written, and with wrappers, git's options and the program's
    folder set aside (python3 -m pip also as pip)."""
    part = ENV_PREFIX.sub("", part.strip())
    forms = {part}
    bare = part
    for _ in range(5):
        before = bare
        bare = ENV_PREFIX.sub("", WRAPPER.sub("", bare))
        if bare == before:
            break
    first, _, rest = bare.partition(" ")
    if "/" in first or "\\" in first:                          # /usr/bin/git, ./venv/bin/pip
        bare = re.split(r"[/\\]", first)[-1] + (" " + rest if rest else "")
    bare = re.sub(r"^(\w+)\.exe\b", r"\1", bare, flags=re.I)
    bare = GIT_OPTS.sub("git", bare)
    bare = re.sub(r"(?<=\s)\.[/\\](?=\S)", "", bare)                 # python3 ./setup.py: as setup.py
    bare = re.sub(r"(?<=[/\\])\.[/\\]", "", bare)                     # /ws/./setup.py: as /ws/setup.py
    forms.add(bare)
    if PY_PIP.match(bare):
        forms.add(PY_PIP.sub("pip", bare))
    return {f for f in forms if f}


def command_parts(command, depth=0):
    """Each simple command in a compound one, including those inside bash -c '...' and eval strings."""
    parts = [p for p in SPLIT.split(command) if p.strip()]
    if depth < 3:
        for m in INNER.finditer(command):
            inner = m.group(2) if m.group(2) is not None else m.group(3)
            parts += command_parts(inner, depth + 1)
    return parts


def bash_matches(pattern, command, fold=False):
    pattern = pattern.replace(":*", " *").strip()
    if fold:                                                     # PowerShell: names are case-insensitive
        pattern, command = pattern.lower(), command.lower()
    for part in command_parts(command):
        for form in command_forms(part):
            if fnmatch.fnmatchcase(form, pattern):
                return True
            if pattern.endswith(" *") and form == pattern[:-2]:   # "git push" for "git push *"
                return True
    return False


def search_matches(spec, tool, inp, cwd, root=ROOT):
    """Grep/Glob against a Read(...) rule: the folder searched is under the rule, or the file filter names a file
    the rule covers."""
    raw = inp.get("path") or cwd
    p = Path(raw).expanduser()
    base = os.path.normpath(str(p if p.is_absolute() else Path(cwd) / p))
    if path_matches(spec, base, root):
        return True
    filt = inp.get("pattern") if tool == "Glob" else inp.get("glob")
    if not filt:
        return False
    filt = os.path.expanduser(filt)
    if filt.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", filt):
        joined = filt
    else:
        joined = os.path.join(base, filt)
    if path_matches(spec, os.path.normpath(joined), root):
        return True
    # the names the rule protects (".env", ".ssh"...) below the folder searched: does the filter name one?
    if spec.startswith(("/", "~")):
        literal = re.split(r"[*?\[]", expand(spec, root))[0]
        top = base.rstrip("/\\") + "/"
        if not literal.startswith(top):
            return False                       # the protected place isn't inside the folder searched
        names = [c for c in literal[len(top):].split("/") if c]
    else:
        names = [c for c in spec.removeprefix("**/").split("/") if c and c != "**"]
    last = re.split(r"[/\\]", filt)[-1]
    for name in names:
        lit = re.split(r"[*?\[]", name)[0].rstrip(".")
        if lit.startswith(".") and len(lit) > 1 and lit in filt:
            return True
        if not any(ch in name for ch in "*?[") and last not in ("*", "**", "*.*") and fnmatch.fnmatchcase(name, last):
            return True
    return False


def matching_rule(tool, inp, rules, cwd, root=ROOT):
    for rule in rules:
        m = re.fullmatch(r"(\w+)\((.*)\)", rule, re.S)
        if not m:
            if fnmatch.fnmatchcase(tool, rule):
                return rule
            continue
        kind, spec = m.groups()
        if kind in SHELL_TOOLS and tool == kind:
            if bash_matches(spec, inp.get("command") or "", fold=kind == "PowerShell"):
                return rule
        elif kind == "Read" and tool in SEARCH_TOOLS:
            if search_matches(spec, tool, inp, cwd, root):
                return rule
        elif (kind in EDIT_TOOLS and tool in EDIT_TOOLS) or (kind == "Read" and tool == "Read"):
            raw = inp.get("file_path") or inp.get("notebook_path") or ""
            if raw:
                p = Path(raw).expanduser()
                p = p if p.is_absolute() else Path(cwd) / p
                if path_matches(spec, os.path.normpath(str(p)), root):
                    return rule
    return None


def decide(data, root=ROOT):
    if os.environ.get("CLAUDE_CODE_REMOTE") != "true" or data.get("permission_mode") == "bypassPermissions":
        return None
    rule = matching_rule(data.get("tool_name") or "", data.get("tool_input") or {}, ask_rules(root),
                         data.get("cwd") or str(root), root)
    if not rule:
        return None
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason": f"The workspace asks first for this ({rule}); in a cloud session this hook "
                                    "asks in place of the rule."}}


if __name__ == "__main__":
    try:
        out = decide(json.load(sys.stdin))
    except Exception as e:     # fail closed in the cloud: ask rather than let a call through unchecked
        out = None if os.environ.get("CLAUDE_CODE_REMOTE") != "true" else {"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "ask",
            "permissionDecisionReason": f"The workspace's ask-first check failed ({e!r}), so it asks to be safe."}}
    if out:
        print(json.dumps(out))
