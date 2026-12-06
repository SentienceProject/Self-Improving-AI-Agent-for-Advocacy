#!/usr/bin/env bash
# One-step install of the Self-Improving AI Agent for Advocacy, for macOS, Linux and WSL2.
#
#   curl -fsSL https://raw.githubusercontent.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy/main/install.sh | bash
#
# What it does, asking before anything that needs your password:
#   1. checks for git and Python 3.10 or newer, and installs what's missing (apt, dnf or Homebrew; on a Mac without
#      Homebrew it opens Apple's installer for git and tells you where to get Python);
#   2. on Linux and WSL2, also installs bubblewrap and socat, which Claude Code's sandbox needs;
#   3. installs Claude Code with Anthropic's own installer (https://claude.ai/install.sh) if it isn't there;
#   4. downloads the workspace to ~/Self-Improving-AI-Agent-for-Advocacy (or leaves it alone if it's already there);
#   5. runs the workspace's setup (three short questions about your work), then offers to start Claude.
# Safe to run again: it skips whatever is already done.
#
#   bash install.sh --dry-run     say what it would do, change nothing
# ADVOCACY_DIR and ADVOCACY_REPO (environment variables) change where it installs and what it downloads.

main() {
  set -u
  local repo="${ADVOCACY_REPO:-https://github.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy.git}"
  local dir="${ADVOCACY_DIR:-$HOME/Self-Improving-AI-Agent-for-Advocacy}"
  DRY=0
  [ "${1:-}" = "--dry-run" ] && DRY=1

  if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[0m'; else B=; G=; Y=; R=; fi
  say()  { printf '%s\n' "$*"; }
  ok()   { printf '%s\n' "  ${G}✓${R} $*"; }
  warn() { printf '%s\n' "  ${Y}!${R} $*"; }
  run()  {   # run a command, or only show it in a dry run
    if [ "$DRY" = 1 ]; then say "  (dry run) would run: $*"; return 0; fi
    "$@"
  }
  ask()  {   # ask a yes/no question on the terminal (works when this script is piped into bash); default yes
    local a=""
    if [ "$DRY" = 1 ] || ! { : </dev/tty; } 2>/dev/null; then return 0; fi
    printf '%s' "  $1 [Y/n] " >/dev/tty
    read -r a </dev/tty || true
    case "$a" in [nN]*) return 1 ;; *) return 0 ;; esac
  }
  have() { command -v "$1" >/dev/null 2>&1; }
  py_ok() { have python3 && python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; }
  git_ok() { git --version >/dev/null 2>&1; }   # not just `have git`: a Mac has a stand-in git until its tools are installed

  local os pm=""
  case "$(uname -s)" in
    Darwin) os=mac ;;
    Linux) os=linux; grep -qi microsoft /proc/version 2>/dev/null && os=wsl ;;
    *) say "This installer is for macOS, Linux and WSL2. On Windows, use install.ps1 (see the README)."; return 1 ;;
  esac
  if [ "$os" = mac ]; then have brew && pm=brew
  elif have apt-get; then pm=apt
  elif have dnf; then pm=dnf
  fi

  say "${B}Installing the Self-Improving AI Agent for Advocacy${R} ($os)."
  [ "$DRY" = 1 ] && say "Dry run: nothing will be changed."

  # 1-2. git, Python, and (Linux) the sandbox's tools
  local need=()
  git_ok || need+=(git)
  py_ok || need+=(python3)
  if [ "$os" != mac ]; then
    have bwrap || need+=(bubblewrap)
    have socat || need+=(socat)
  fi
  if [ "${#need[@]}" -eq 0 ]; then
    ok "git and Python are ready"
  else
    say "Needed first: ${need[*]}."
    case "$pm" in
      apt)
        if ask "Install them with apt? (asks for your computer password)"; then
          run sudo apt-get update -qq && run sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${need[@]}"
        fi ;;
      dnf)
        if ask "Install them with dnf? (asks for your computer password)"; then run sudo dnf install -y "${need[@]}"; fi ;;
      brew)
        local b=()
        for n in "${need[@]}"; do [ "$n" = python3 ] && b+=(python) || b+=("$n"); done
        if ask "Install them with Homebrew?"; then run brew install "${b[@]}"; fi ;;
      *)
        if [ "$os" = mac ] && ! git_ok; then
          say "  macOS will now offer to install its developer tools, which include git. Click Install, wait for it"
          say "  to finish, then run this installer again."
          run xcode-select --install
          return 1
        fi ;;
    esac
    if [ "$DRY" = 0 ]; then
      git_ok || { warn "git is still missing: install it from https://git-scm.com/downloads, then run this again."; return 1; }
      if ! py_ok; then
        warn "Python 3.10 or newer is still missing: install it from https://www.python.org/downloads/ (on a Mac,"
        warn "the macOS installer there), open a new terminal, and run this again."
        return 1
      fi
      ok "git and Python are ready"
      if [ "$os" != mac ] && ! { have bwrap && have socat; }; then
        warn "The sandbox's tools (bubblewrap and socat) are still missing, so Claude Code can't use its sandbox and"
        warn "will ask before every command. Install both with your system's package manager when you can."
      fi
    fi
  fi

  # 3. Claude Code
  export PATH="$HOME/.local/bin:$PATH"   # where Anthropic's installer puts `claude`
  if have claude; then
    ok "Claude Code is installed ($(claude --version 2>/dev/null | head -1))"
  else
    say "Installing Claude Code with Anthropic's installer (https://claude.ai/install.sh)..."
    if [ "$DRY" = 1 ]; then say "  (dry run) would run: curl -fsSL https://claude.ai/install.sh | bash"
    else curl -fsSL https://claude.ai/install.sh | bash || { warn "Claude Code didn't install. See https://code.claude.com/docs/en/setup, then run this again."; return 1; }
    fi
  fi

  # 4. the workspace
  if [ -d "$dir/ai-welfare-workspace" ]; then
    ok "The workspace is already at $dir (to update it later: python3 scripts/update.py in ai-welfare-workspace)"
  elif [ -e "$dir" ] && [ -n "$(ls -A "$dir" 2>/dev/null)" ]; then
    warn "$dir already exists and isn't the workspace, so nothing was downloaded. Move or rename it, or choose"
    warn "another folder by running this same command with ADVOCACY_DIR=<folder> just before bash, for example:"
    warn "  curl -fsSL https://raw.githubusercontent.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy/main/install.sh | ADVOCACY_DIR=~/Documents/Advocacy bash"
    return 1
  else
    say "Downloading the workspace to $dir ..."
    run git clone --quiet "$repo" "$dir" || { warn "The download failed. Check your internet connection and run this again."; return 1; }
    [ "$DRY" = 1 ] || ok "Downloaded"
  fi

  # 5. setup, then Claude
  local ws="$dir/ai-welfare-workspace" done="All set."
  if [ "$DRY" = 1 ]; then
    say "  (dry run) would run: python3 setup.py, in $ws"
  elif { : </dev/tty; } 2>/dev/null; then
    (cd "$ws" && python3 setup.py </dev/tty) || done="Almost: setup stopped early (Claude finishes it in your first session)."
  else
    (cd "$ws" && python3 setup.py </dev/null) || done="Almost: setup stopped early (Claude finishes it in your first session)."
  fi
  say ""
  say "${B}${done}${R} The workspace is in: $ws"
  say "Next time, open that folder in the Claude app (the </> button, then Open a folder), or in a terminal type:"
  say "    cd \"$ws\" && claude"
  if [ "$DRY" = 0 ] && { : </dev/tty; } 2>/dev/null && ask "Start Claude now? (the first time, it asks you to sign in to your Claude account)"; then
    cd "$ws" && exec claude </dev/tty
  fi
}

main "$@"
