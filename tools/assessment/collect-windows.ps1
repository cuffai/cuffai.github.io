# Cuff AI: AI agent risk assessment, one-time scan (Windows).
# Run through your remote-management tool AS THE SIGNED-IN USER (agents live in the user's profile).
# It reads only; it changes nothing. Output: one JSON file per computer, also printed so your tool captures it.
# No file contents, full keys or passwords are collected.
param([string]$Company = "CLIENT NAME", [string]$Out = "$env:ProgramData\CuffAssessment")
$ErrorActionPreference = "Stop"
$cuff = (Get-Command cuff -ErrorAction SilentlyContinue).Source
if (-not $cuff) {
    # Setup.exe installs per user; the .msi installs for the whole computer. The engine sits in cuff-core\ in both.
    $cuff = @($env:LOCALAPPDATA, $env:ProgramFiles) | ForEach-Object { Join-Path $_ "Cuff AI\cuff-core\cuff-core.exe" } |
        Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $cuff) { Write-Error "Cuff isn't installed on this computer. Install Cuff first (scan-only is fine)."; exit 2 }
New-Item -ItemType Directory -Force -Path $Out | Out-Null
# Check the user's profile folder for AI keys in plain files and hidden instructions (names and masked keys only).
$line = & $cuff assess collect --out $Out --company $Company --folder $env:USERPROFILE | Select-Object -First 1
$path = ($line -replace '^Assessment scan saved: ', '').Trim()
Get-Content -Raw $path
