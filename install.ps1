# One-step install of the Self-Improving AI Agent for Advocacy, for Windows (PowerShell).
#
#   irm https://raw.githubusercontent.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy/main/install.ps1 | iex
#
# What it does, asking first:
#   1. installs Git for Windows and Python if they're missing (with winget, which comes with Windows 10 and 11), and
#      makes sure the `python3` command works, since the workspace's hooks use it;
#   2. installs Claude Code with Anthropic's own installer (https://claude.ai/install.ps1) if it isn't there;
#   3. downloads the workspace to your user folder (Self-Improving-AI-Agent-for-Advocacy), or leaves it alone if
#      it's already there;
#   4. runs the workspace's setup (three short questions about your work), then offers to start Claude.
# Safe to run again: it skips whatever is already done. Git's installer may ask for administrator permission.
#
# To only see what it would do:  $env:ADVOCACY_DRY_RUN = "1"  before running it.
# ADVOCACY_DIR and ADVOCACY_REPO (environment variables) change where it installs and what it downloads.

function Install-AdvocacyWorkspace {
    $ErrorActionPreference = "Stop"
    $repo = if ($env:ADVOCACY_REPO) { $env:ADVOCACY_REPO } else { "https://github.com/SentienceProject/Self-Improving-AI-Agent-for-Advocacy.git" }
    $dir = if ($env:ADVOCACY_DIR) { $env:ADVOCACY_DIR } else { Join-Path $HOME "Self-Improving-AI-Agent-for-Advocacy" }
    $dry = $env:ADVOCACY_DRY_RUN -eq "1"

    function Say($t) { Write-Host $t }
    function Ok($t) { Write-Host "  + $t" -ForegroundColor Green }
    function Warn($t) { Write-Host "  ! $t" -ForegroundColor Yellow }
    function Ask($q) {   # yes/no, default yes
        if ($dry) { return $true }
        $a = Read-Host "  $q [Y/n]"
        return -not ($a -match '^[nN]')
    }
    function Have($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }
    function Refresh-Path {   # pick up what installers just added, without opening a new window
        $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
        $user = [Environment]::GetEnvironmentVariable("Path", "User")
        $env:Path = "$user;$machine;$HOME\.local\bin"
    }
    function Real-Python {   # a real Python 3.10+ (not the Microsoft Store stand-in), as the path to python.exe
        foreach ($c in @("python3", "python", "py")) {
            $cmd = Get-Command $c -ErrorAction SilentlyContinue
            if (-not $cmd -or $cmd.Source -like "*\WindowsApps\*") { continue }
            try {
                $exe = & $cmd.Source -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2>$null
                if ($LASTEXITCODE -eq 0 -and $exe) { return ($exe | Select-Object -First 1).Trim() }
            } catch { }
        }
        $found = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($found) { return $found.FullName }
        return $null
    }
    function Winget-Install($id, $what) {
        if (-not (Have winget)) {
            Warn "winget isn't available on this computer, so $what can't be installed for you."
            return $false
        }
        if ($dry) { Say "  (dry run) would run: winget install --id $id -e --scope user"; return $true }
        winget install --id $id -e --scope user --accept-package-agreements --accept-source-agreements --silent
        if ($LASTEXITCODE -ne 0) {   # some packages have no per-user installer
            winget install --id $id -e --accept-package-agreements --accept-source-agreements --silent
        }
        Refresh-Path
        return $true
    }

    Say "Installing the Self-Improving AI Agent for Advocacy (Windows)."
    if ($dry) { Say "Dry run: nothing will be changed." }

    # 1. Git and Python
    if (Have git) { Ok "Git is installed" }
    else {
        Say "Git is needed (to download the workspace and its updates)."
        if (Ask "Install Git for Windows now?") { [void](Winget-Install "Git.Git" "Git") }
        if (-not $dry -and -not (Have git)) {
            Warn "Git is still missing. Install it from https://git-scm.com/downloads, then run this again."
            return
        }
    }
    $py = Real-Python
    if ($py) { Ok "Python is installed ($py)" }
    else {
        Say "Python 3.10 or newer is needed (the workspace's helper scripts use it)."
        if (Ask "Install Python now?") { [void](Winget-Install "Python.Python.3.13" "Python") }
        $py = Real-Python
        if (-not $dry -and -not $py) {
            Warn "Python is still missing. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to"
            Warn "PATH'), then run this again."
            return
        }
    }
    if ($py) {
        # The hooks run `python3`. Python's Windows installer only makes `python`, and Windows' own `python3` opens
        # the Microsoft Store, so add a python3.exe next to python.exe and put that folder first on your PATH.
        $pydir = Split-Path $py
        $py3 = Join-Path $pydir "python3.exe"
        if (-not (Test-Path $py3)) {
            if ($dry) { Say "  (dry run) would copy $py to $py3" }
            else {
                try { Copy-Item $py $py3 -ErrorAction Stop; Ok "added the python3 command" }
                catch {
                    # Python installed for all users (Program Files): adding python3.exe there needs administrator
                    # rights, so offer a copy of Python just for this user, where it can be added.
                    Warn "Your Python is installed for all users ($pydir), where the python3 command can't be added"
                    Warn "without administrator rights."
                    $mine = $null
                    if (Ask "Install a copy of Python just for you (no administrator rights needed)?") {
                        [void](Winget-Install "Python.Python.3.13" "Python")
                        $mine = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
                            Sort-Object FullName -Descending | Select-Object -First 1
                    }
                    if (-not $mine) {
                        Warn "The workspace's helpers need the python3 command. Either run this again in a PowerShell"
                        Warn "opened with 'Run as administrator', or install Python from https://www.python.org/downloads/"
                        Warn "choosing 'Install Now' (it installs just for you), then run this again."
                        return
                    }
                    $py = $mine.FullName
                    $pydir = Split-Path $py
                    $py3 = Join-Path $pydir "python3.exe"
                    if (-not (Test-Path $py3)) { Copy-Item $py $py3 }
                    Ok "added the python3 command ($py3)"
                }
            }
        }
        $user = [Environment]::GetEnvironmentVariable("Path", "User")
        if (-not (($user -split ";") -contains $pydir)) {
            if ($dry) { Say "  (dry run) would put $pydir first on your PATH" }
            else {
                [Environment]::SetEnvironmentVariable("Path", "$pydir;$pydir\Scripts;$user", "User")
                Ok "put Python on your PATH"
            }
        }
        if (-not $dry) { Refresh-Path }
    }

    # 2. Claude Code
    Refresh-Path
    if (Have claude) { Ok "Claude Code is installed" }
    else {
        Say "Installing Claude Code with Anthropic's installer (https://claude.ai/install.ps1)..."
        if ($dry) { Say "  (dry run) would run: irm https://claude.ai/install.ps1 | iex" }
        else {
            try { & ([scriptblock]::Create((Invoke-RestMethod https://claude.ai/install.ps1))) } catch {
                Warn "Claude Code didn't install: $_"
                Warn "See https://code.claude.com/docs/en/setup, then run this again."
                return
            }
            Refresh-Path
        }
    }

    # 3. The workspace
    if (Test-Path (Join-Path $dir "ai-welfare-workspace")) {
        Ok "The workspace is already at $dir (to update it later: python3 scripts/update.py in ai-welfare-workspace)"
    } elseif ((Test-Path $dir) -and (Get-ChildItem -Force $dir -ErrorAction SilentlyContinue | Select-Object -First 1)) {
        Warn "$dir already exists and isn't the workspace, so nothing was downloaded. Move or rename it, or choose"
        Warn "another folder: run `$env:ADVOCACY_DIR = `"`$HOME\Documents\Advocacy`"` first, then this same command."
        return
    } else {
        Say "Downloading the workspace to $dir ..."
        if ($dry) { Say "  (dry run) would run: git clone $repo $dir" }
        else {
            git clone --quiet $repo $dir
            if ($LASTEXITCODE -ne 0) { Warn "The download failed. Check your internet connection and run this again."; return }
            Ok "Downloaded"
        }
    }

    # 4. Setup, then Claude
    $ws = Join-Path $dir "ai-welfare-workspace"
    $done = "All set."
    if ($dry) { Say "  (dry run) would run: python3 setup.py, in $ws" }
    else {
        Push-Location $ws
        try { & python3 setup.py; if ($LASTEXITCODE -ne 0) { $done = "Almost: setup stopped early (Claude finishes it in your first session)." } }
        finally { Pop-Location }
    }
    Say ""
    Say "$done The workspace is in: $ws"
    Say "Next time, open that folder in the Claude app (the </> button, then Open a folder), or in PowerShell type:"
    Say "    cd `"$ws`"; claude"
    if (-not $dry -and (Ask "Start Claude now? (the first time, it asks you to sign in to your Claude account)")) {
        Set-Location $ws
        claude
    }
}

Install-AdvocacyWorkspace
