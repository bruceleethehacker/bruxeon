# BRUXEON installer for Windows (PowerShell).
#
# You never create or activate a virtual environment: pipx installs BRUXEON into
# its own hidden environment and puts `bruxeon` on your PATH.
#
#   .\install.ps1          # CLI only
#   .\install.ps1 -Gui     # CLI + desktop app

param([switch]$Gui)

$ErrorActionPreference = "Stop"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.11 or newer is required (https://www.python.org/downloads/)."
}

if (-not (Get-Command pipx -ErrorAction SilentlyContinue)) {
    Write-Host "Installing pipx (one-time setup)..."
    python -m pip install --user --quiet pipx
    python -m pipx ensurepath | Out-Null
    $env:Path += ";$env:USERPROFILE\.local\bin"
}

$spec = if ($Gui) { ".[gui]" } else { "." }
Write-Host "Installing BRUXEON..."
pipx install --force $spec

Write-Host ""
Write-Host "Done. Open a NEW terminal and run:  bruxeon --help"
if ($Gui) { Write-Host "Desktop app:                        bruxeon-gui" }
