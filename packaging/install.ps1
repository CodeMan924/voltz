#Requires -Version 5.1
<#
.SYNOPSIS
    Install Voltz for the current user and put `voltz` on PATH.

.DESCRIPTION
    Copies voltz.exe to %LOCALAPPDATA%\Voltz\bin, copies the examples, addons
    and docs to %LOCALAPPDATA%\Voltz\share, and prepends the bin folder to the
    user PATH.
    No administrator rights are needed.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1
#>
[CmdletBinding()]
param(
    [switch]$NoPath
)

$ErrorActionPreference = "Stop"

$source = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe = Join-Path $source "voltz.exe"
if (-not (Test-Path $exe)) {
    throw "voltz.exe was not found next to install.ps1. Extract the whole release zip first."
}

$root = Join-Path $env:LOCALAPPDATA "Voltz"
$bin = Join-Path $root "bin"
$share = Join-Path $root "share"
New-Item -ItemType Directory -Force -Path $bin, $share | Out-Null

Copy-Item $exe (Join-Path $bin "voltz.exe") -Force

# WindowsApps is on PATH for every user by default.  A tiny shim there means
# `voltz` works immediately, even in terminals opened before this install.
$aliasDir = Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps"
$alias = Join-Path $aliasDir "voltz.cmd"
try {
    New-Item -ItemType Directory -Force -Path $aliasDir | Out-Null
    $shim = "@echo off`r`n`"$bin\voltz.exe`" %*`r`n"
    Set-Content -Path $alias -Value $shim -Encoding ASCII

    # A dedicated command prompt on Windows: `voltz-shell`.
    $shellAlias = Join-Path $aliasDir "voltz-shell.cmd"
    $shellShim = "@echo off`r`n`"$bin\voltz.exe`" shell %*`r`n"
    Set-Content -Path $shellAlias -Value $shellShim -Encoding ASCII
}
catch {
    Write-Host "Could not create the WindowsApps shortcut: $($_.Exception.Message)" -ForegroundColor Yellow
    Write-Host "Open a new terminal and PATH will find voltz instead." -ForegroundColor Yellow
}

foreach ($item in @("examples", "addons", "docs")) {
    $from = Join-Path $source $item
    if (Test-Path $from) {
        $dest = Join-Path $share $item
        if (Test-Path $dest) {
            Remove-Item $dest -Recurse -Force
        }
        Copy-Item $from $dest -Recurse -Force
    }
}

$readme = Join-Path $source "README.md"
if (Test-Path $readme) {
    Copy-Item $readme (Join-Path $share "README.md") -Force
}

if (-not $NoPath) {
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $entries = @(
        $userPath -split ';' |
            Where-Object { $_ -and ($_.TrimEnd('\') -ne $bin.TrimEnd('\')) }
    )
    $newPath = (@($bin) + $entries) -join ';'
    [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
    $env:Path = "$bin;$env:Path"
}

Write-Host ""
Write-Host "Voltz installed to $bin" -ForegroundColor Green
Write-Host "The 'voltz' command is ready in this terminal and in new ones." -ForegroundColor Green
Write-Host ""
Write-Host "Try:" -ForegroundColor Cyan
Write-Host "  voltz --version"
Write-Host "  voltz shell"
Write-Host "  voltz examples\hello.voltz"
Write-Host "  voltz ide"
Write-Host ""
Write-Host "Inside the REPL, install the bundled addon with:" -ForegroundColor Cyan
Write-Host "  :add_customs text-tools"
Write-Host ""
Write-Host "Uninstall later with uninstall.cmd." -ForegroundColor DarkGray
