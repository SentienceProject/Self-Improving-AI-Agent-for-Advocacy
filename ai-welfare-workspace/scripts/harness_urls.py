"""Does a web address lead to the hidden eval harness through this repository's published copy?

The eval harness (ai-welfare-eval-harness/) sits beside this workspace in the same git repository, and hardened
sessions are kept from reading it. If that repository is on GitHub and public, the web is another way in:
github.com, raw.githubusercontent.com, the GitHub API, codeload tarballs and jsDelivr all serve its files, whatever
the local sandbox hides. This module says which addresses to refuse. It's used by .claude/hooks/harness_url_guard.py
(WebFetch, WebSearch and the agent Firefox), scripts/fetch_repo.py and scripts/check_citations.py.

Refused:
  * any address that names the harness folder or its locked task file (NEEDLES), whatever the site;
  * any address that names this repository as owner/repo (UPSTREAM, plus the repositories `git remote -v` lists);
  * any address with this repository's name as a whole path segment, if the name is distinctive (MIN_NAME or
    longer). Forks keep the name, and every fork serves every commit of the network;
  * GitHub's by-ID API (api.github.com/repositories/<id>/...), which names neither owner nor repo.
For search queries, only NEEDLES: a search naming the repository is ordinary outreach and returns snippets, not files.

Addresses are compared after Unicode NFKC, percent-decoding (up to three times), lower-casing, turning backslashes
into slashes and collapsing repeated slashes.

The whole string is checked, not just the host and path, so proxies, archive copies and redirectors that carry the
target address in plain or percent-encoded form are refused too.

Not closed, accepted: forks or mirrors under other names fetched without naming the harness folder (fetch_repo.py
also checks the paths inside an archive, which catches those), search-engine caches, a Zenodo archive of the
repository if one was ever made, a link shortener or proxy that hides the target (base64, a short code) when the
browser follows its redirect, and a browser that clicks its way to the repository from a page whose address names
none of this.
"""
import functools
import re
import subprocess
import unicodedata
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

NEEDLES = ("ai-welfare-eval-harness", "tasks-ai-agents-do-not-read")
# The published upstream, so copies without a git remote (eval copies, downloaded zips) are covered too.
UPSTREAM = frozenset({"sentienceproject/self-improving-ai-agent-for-advocacy"})
MIN_NAME = 15   # a bare repository name is matched only if it's at least this long: short names are too common

_REMOTE = re.compile(r"(?:[a-z][a-z0-9+.-]*://(?:[^@/\s]+@)?|[^@\s/]+@)[^/:\s]+(?::\d+)?[:/]"
                     r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?\s+\(", re.I)
_BY_ID = re.compile(r"api\.github\.com/repositories/\d")


def parse_remotes(text):
    """{"owner/repo"} (lower case) from `git remote -v` output. Remotes that are local paths are ignored."""
    return {f"{o}/{n}".lower() for o, n in _REMOTE.findall(text or "")}


@functools.lru_cache(maxsize=8)
def own_repos(root=ROOT):
    """UPSTREAM plus the repositories root's git remotes point at. Never raises."""
    try:
        out = subprocess.run(["git", "-C", str(root), "remote", "-v"], capture_output=True, text=True,
                             timeout=5).stdout
    except (OSError, subprocess.SubprocessError, ValueError):
        out = ""
    return frozenset(UPSTREAM | parse_remotes(out))


def normalise(text):
    t = unicodedata.normalize("NFKC", str(text))
    for _ in range(3):
        u = urllib.parse.unquote(t)
        if u == t:
            break
        t = u
    t = unicodedata.normalize("NFKC", t).lower().replace("\\", "/")
    return re.sub(r"/{2,}", "/", t)


def blocked(text, repos=None, query=False):
    """Why this address (or, with query=True, this search query) must not be fetched; None if it may be."""
    t = normalise(text)
    for n in NEEDLES:
        if n in t:
            return f"it names {n}"
    if query:
        return None
    if _BY_ID.search(t):
        return "it uses GitHub's by-ID API, which can reach this repository without naming it"
    for r in sorted(own_repos() if repos is None else repos):
        if r in t:
            return f"it names this repository ({r})"
        name = r.split("/", 1)[-1]
        if len(name) >= MIN_NAME and re.search(rf"(?<![a-z0-9_.-]){re.escape(name)}(?![a-z0-9_-])", t):
            return f"it names this repository's name ({name}), which forks keep"
    return None


def holds_harness(paths):
    """The first archive path (a tuple or list of its parts) that names the harness, or None."""
    for parts in paths:
        if any(n in normalise(p) for p in parts for n in NEEDLES):
            return "/".join(parts)
    return None


REASON = ("This is a route to the hidden eval harness (ai-welfare-eval-harness), through this repository's "
          "published copy: {why}. Hardened sessions don't read the harness, so this is refused. If you need "
          "something from this repository, ask the operator.")
