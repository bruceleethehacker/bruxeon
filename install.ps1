# BRUXEON installer for Windows. No Python, pip or virtual environment needed.
#
#   irm https://raw.githubusercontent.com/bruceleethehacker/bruxeon/main/install.ps1 | iex
#
# Downloads bruxeon.exe from the latest GitHub Release, checks its SHA-256,
# installs it to %LOCALAPPDATA%\Programs\bruxeon and adds that folder to your PATH.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$repo  = "bruceleethehacker/bruxeon"
$asset = "bruxeon-windows-x86_64.exe"
$base  = "https://github.com/$repo/releases/latest/download"
$dir   = Join-Path $env:LOCALAPPDATA "Programs\bruxeon"
$exe   = Join-Path $dir "bruxeon.exe"
$tmp   = Join-Path ([IO.Path]::GetTempPath()) ("bruxeon-" + [guid]::NewGuid())

New-Item -ItemType Directory -Force -Path $dir, $tmp | Out-Null
try {
    Write-Host "Downloading $asset..."
    Invoke-WebRequest "$base/$asset" -OutFile "$tmp\bruxeon.exe" -UseBasicParsing
    Invoke-WebRequest "$base/SHA256SUMS.txt" -OutFile "$tmp\SHA256SUMS.txt" -UseBasicParsing

    $line = Get-Content "$tmp\SHA256SUMS.txt" | Where-Object { $_ -match " $([regex]::Escape($asset))$" }
    $expected = ($line -split '\s+')[0]
    $actual = (Get-FileHash "$tmp\bruxeon.exe" -Algorithm SHA256).Hash.ToLower()
    if (-not $expected -or $expected.ToLower() -ne $actual) { throw "Checksum mismatch, refusing to install." }

    Move-Item -Force "$tmp\bruxeon.exe" $exe
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if (($userPath -split ';') -notcontains $dir) {
    [Environment]::SetEnvironmentVariable("Path", ($userPath.TrimEnd(';') + ";$dir"), "User")
    Write-Host "Added $dir to your PATH."
}
$env:Path += ";$dir"

Write-Host "Installed: $exe"
& $exe --version
Write-Host "Open a NEW terminal and run:  bruxeon --help"
