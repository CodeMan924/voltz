#Requires -Version 5.1
<#
.SYNOPSIS
    Remove the per-user Voltz installation and its PATH entry.
#>
$ErrorActionPreference = "Stop"

$root = Join-Path $env:LOCALAPPDATA "Voltz"
$bin = Join-Path $root "bin"

$aliasDir = Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps"
foreach ($name in @("voltz.cmd", "voltz-shell.cmd")) {
    $alias = Join-Path $aliasDir $name
    if (Test-Path $alias) {
        $content = Get-Content $alias -Raw
        if ($content -and $content.Contains((Join-Path $bin "voltz.exe"))) {
            Remove-Item $alias -Force
        }
    }
}

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$entries = @(
    $userPath -split ';' |
        Where-Object { $_ -and ($_.TrimEnd('\') -ne $bin.TrimEnd('\')) }
)
[Environment]::SetEnvironmentVariable("Path", ($entries -join ';'), "User")

if (Test-Path $root) {
    Remove-Item $root -Recurse -Force
}

Write-Host "Voltz removed from $root" -ForegroundColor Green
Write-Host "Open a new terminal for the PATH change to take effect." -ForegroundColor Cyan
