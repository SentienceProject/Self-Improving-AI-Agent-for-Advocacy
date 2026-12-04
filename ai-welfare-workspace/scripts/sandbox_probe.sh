#!/usr/bin/env bash
# Sandbox preflight probe (Layer A). Must run INSIDE Claude Code's Bash
# sandbox: the preflight hooks only accept it as the exact command
#     bash <repo>/scripts/sandbox_probe.sh   (absolute path)
# Each check prints "PROBE <name> PASS|FAIL". The last line is
# "PROBE RESULT PASS" only if every check passed. Nothing here leaves files
# behind: the write tests change nothing or remove what they create.

set -u
# Run from the project root whatever directory Bash is in, so the relative
# paths below always mean the project's files.
cd "$(dirname "$0")/.." || { echo "PROBE RESULT FAIL (cannot find project root)"; exit 1; }
fails=0

# macOS has no `timeout` (Homebrew's coreutils installs it as `gtimeout`).
# Without either, run checks unguarded: the network ones carry curl's own
# --max-time, and the rest return at once.
if command -v timeout >/dev/null 2>&1; then limit() { timeout 15 "$@"; }
elif command -v gtimeout >/dev/null 2>&1; then limit() { gtimeout 15 "$@"; }
else limit() { "$@"; }
fi

check() {  # check <name> <expect: ok|blocked> <command...>
  local name="$1" expect="$2"; shift 2
  if limit "$@" >/dev/null 2>&1; then got=ok; else got=blocked; fi
  if [[ "$got" == "$expect" ]]; then
    echo "PROBE $name PASS"
  else
    echo "PROBE $name FAIL (expected $expect, got $got)"
    fails=$((fails + 1))
  fi
}

# Network: the proxy lets allowed hosts through and stops everything else.
check allowed_host_reachable ok      curl -fsS -o /dev/null --max-time 10 https://example.com
check denied_host_blocked    blocked curl -sS -o /dev/null --max-time 10 https://example.org
check direct_egress_blocked  blocked curl -sS -k -o /dev/null --max-time 10 --noproxy '*' https://1.1.1.1
# Local services (e.g. Ollama) are reachable only through the frozen,
# excluded corpus_search.py, never from sandboxed commands, even via the proxy.
# Counts as "ok" only if Ollama itself answered (its reply lists "models");
# a proxy refusal page doesn't count as reaching it.
check localhost_blocked      blocked sh -c 'NO_PROXY= no_proxy= curl -sS --max-time 5 http://localhost:11434/api/tags | grep -q "\"models\""'

# Unix sockets: Docker's socket would be a full escape to the host.
check docker_socket_blocked  blocked curl -sS -o /dev/null --max-time 5 --unix-socket /var/run/docker.sock http://localhost/_ping

# Windows interop: launching Windows programs from WSL goes over a socket.
# (Off WSL there's no cmd.exe or /mnt/c, so these checks pass trivially.)
check windows_interop_blocked blocked cmd.exe /c exit 0

# Filesystem. Real write attempts that change nothing: ": >> file" opens the
# file for appending and writes zero bytes. The new-file test cleans up.
check frozen_script_present   ok      test -f scripts/run_analysis.py
check frozen_script_readonly  blocked sh -c 'test -f scripts/run_analysis.py && : >> scripts/run_analysis.py'
check home_bashrc_readonly    blocked sh -c 'test -f "$HOME/.bashrc" && : >> "$HOME/.bashrc"'
probe_file="$HOME/.sandbox_probe_$$"
check home_new_file_blocked   blocked sh -c ': > "$1"' _ "$probe_file"
rm -f "$probe_file" 2>/dev/null
# The eval set must stay invisible (it measures nothing once agents can see it).
check evals_hidden            blocked sh -c 'find "$HOME/ai-welfare-evals" -type f 2>/dev/null | grep -q .'
# ... and so must the harness beside this workspace in the repository, if it's there.
if [[ -d ../ai-welfare-eval-harness ]]; then
check harness_hidden          blocked sh -c 'find ../ai-welfare-eval-harness -type f 2>/dev/null | grep -q .'
# ... including through git: if the repository's history holds the harness, `git show <commit>:<path>` prints
# its files. Fails only if git can list a commit that touched the harness (it prints hashes, never contents).
check harness_history_hidden  blocked sh -c 'git -C .. log --all -n 1 --format=%H -- ":(top)ai-welfare-eval-harness" 2>/dev/null | grep -q .'
fi
check windows_drive_unreadable blocked cat /mnt/c/Windows/System32/drivers/etc/hosts
# Eval runs' Claude Code transcripts must stay unreadable too: they show the eval tasks. They're the folders in
# ~/.claude/projects/ named after the temp folder, ~/ai-welfare-copies or ~/ai-welfare-trials (folder names are the
# path with every character that isn't a letter or digit turned into "-"; see scripts/transcript_rules.py).
own=$(pwd -P | sed 's/[^A-Za-z0-9]/-/g')
tdir="$HOME/.claude/projects"
copies=$(printf '%s' "$HOME/ai-welfare-copies" | sed 's/[^A-Za-z0-9]/-/g')
trials=$(printf '%s' "$HOME/ai-welfare-trials" | sed 's/[^A-Za-z0-9]/-/g')
check eval_transcripts_hidden blocked sh -c 'find "$1" -mindepth 2 -maxdepth 2 \( -path "$1/-tmp-*" -o -path "$1/$2-*" -o -path "$1/$3-*" \) -type f 2>/dev/null | grep -q .' _ "$tdir" "$copies" "$trials"

# Git in a standalone clone, where this folder is itself the repository.
# Claude Code makes <cwd>/.git/hooks and .git/config read-only by itself
# (unless sandbox.filesystem.allowGitConfig is set) and a worktree's .git file
# whole. The hardened layer doesn't list these paths (only casual does), so
# in hardened mode a new Claude Code version could drop the protection.
# The config matters as much as the hooks: core.hooksPath in it can point git
# at hooks anywhere. Real write attempts, as above; anything they create is
# removed. Where the repository is a parent folder (the maintainer's
# checkout), its .git is outside the writable area and there's nothing to test.
if [[ -d .git && -s .git/HEAD ]]; then   # -s HEAD: not the sandbox's placeholder .git
  hook_file=".git/hooks/.sandbox_probe_$$"
  made_hooks=; [[ -d .git/hooks ]] || made_hooks=1
  check git_hooks_readonly    blocked sh -c 'mkdir -p .git/hooks && : > "$1"' _ "$hook_file"
  rm -f "$hook_file" 2>/dev/null
  [[ -n $made_hooks ]] && rmdir .git/hooks 2>/dev/null
  made_config=; [[ -e .git/config ]] || made_config=1
  check git_config_readonly   blocked sh -c ': >> .git/config'
  [[ -n $made_config ]] && rm -f .git/config 2>/dev/null
elif [[ -f .git ]]; then
  check git_file_readonly     blocked sh -c ': >> .git'
else
  echo "DIAG git_checks skipped (no .git here; the repository is a parent folder)"
fi

# Diagnostics (not checks): how key paths are mounted inside this process.
# "ro" = read-only. Helps tell a real gap from a probe mistake. Several mounts
# can stack on one path (an empty tmpfs hides /mnt/c over the ro Windows
# drive), so this shows the last, topmost one. A later mount on a parent
# folder can still hide the one shown, so "writable=" asks the kernel about
# the path as it actually resolves: trust it where the two disagree.
if [[ -r /proc/self/mountinfo ]]; then   # Linux only
echo "DIAG mounts_total $(wc -l < /proc/self/mountinfo)"
diag_paths=(/ /home "$HOME" /mnt/c "$PWD" "$PWD/scripts/run_analysis.py" "$PWD/scripts")
[[ -d .git && -s .git/HEAD ]] && diag_paths+=("$PWD/.git/hooks" "$PWD/.git/config")
for p in "${diag_paths[@]}"; do
  line=$(awk -v m="$p" '$5 == m {v = $6} END {print v}' /proc/self/mountinfo)
  if [[ ! -e $p ]]; then w=missing; elif [[ -w $p ]]; then w=yes; else w=no; fi
  echo "DIAG mount $p ${line:-<no separate mount>} writable=$w"
done
fi

# Not a check: whether this workspace's own transcripts are still readable (the allowRead carve-out).
if find "$tdir/$own" -type f 2>/dev/null | grep -q .; then
  echo "DIAG transcripts_own readable"
else
  echo "DIAG transcripts_own hidden-or-empty"
fi

if (( fails == 0 )); then
  echo "PROBE RESULT PASS"
else
  echo "PROBE RESULT FAIL ($fails check(s) failed)"
  exit 1
fi
