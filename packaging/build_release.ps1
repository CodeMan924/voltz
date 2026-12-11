#Requires -Version 5.1
<#
.SYNOPSIS
    Build the Voltz release: wheel, source archive, standalone voltz.exe and zip.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\packaging\build_release.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Push-Location $root

try {
    $python = "python"
    $candidate = Get-Command python -ErrorAction SilentlyContinue
    if (-not $candidate -or $candidate.Source -like "*WindowsApps*") {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            $python = (& py -c "import sys; print(sys.executable)").Trim()
        }
    }
    if (-not (Test-Path $python) -and -not (Get-Command $python -ErrorAction SilentlyContinue)) {
        throw "Python 3.10+ was not found. Install it or put python.exe on PATH."
    }

    $version = (& $python -c "import voltz; print(voltz.__version__)").Trim()
    if (-not $version) {
        throw "Could not read the Voltz version."
    }
    Write-Host "Building Voltz $version" -ForegroundColor Cyan

    if (-not $SkipTests) {
        Write-Host "Running tests..." -ForegroundColor DarkGray
        & $python -m unittest discover -s tests
        if ($LASTEXITCODE -ne 0) {
            throw "Tests failed; release not built."
        }
    }

    Remove-Item build, dist, release -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force dist, release | Out-Null

    Write-Host "Building wheel and source archive..." -ForegroundColor DarkGray
    & $python -m build --no-isolation --outdir dist
    if ($LASTEXITCODE -ne 0) {
        throw "python -m build failed."
    }

    Write-Host "Building standalone voltz.exe..." -ForegroundColor DarkGray
    & $python -m PyInstaller `
        --noconfirm `
        --clean `
        --onefile `
        --console `
        --name voltz `
        --icon "$root\assets\logo.ico" `
        --distpath "$root\build\release" `
        --workpath "$root\build\pyinstaller" `
        --specpath "$root\build" `
        --paths "$root" `
        --add-data "$root\examples;examples" `
        --add-data "$root\addons;addons" `
        --add-data "$root\docs;docs" `
        --add-data "$root\README.md;." `
        --hidden-import voltz.ide `
        --hidden-import voltz.ide_app `
        --hidden-import voltz.gui `
        --hidden-import voltz.game `
        --hidden-import voltz.game3d `
        --hidden-import voltz.repl `
        --hidden-import voltz.shell `
        --hidden-import voltz.lexer `
        "$root\packaging\voltz_entry.py"
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed."
    }

    $stage = Join-Path $root "release\Voltz-$version-windows-x64"
    New-Item -ItemType Directory -Force $stage | Out-Null

    Copy-Item "$root\build\release\voltz.exe" $stage
    Copy-Item "$root\examples" $stage -Recurse
    Copy-Item "$root\addons" $stage -Recurse
    Copy-Item "$root\docs" $stage -Recurse
    Copy-Item "$root\assets" $stage -Recurse
    Copy-Item "$root\README.md" $stage
    Copy-Item "$root\LICENSE" $stage
    Copy-Item "$root\packaging\install.ps1" $stage
    Copy-Item "$root\packaging\uninstall.ps1" $stage
    Copy-Item "$root\packaging\install.cmd" $stage
    Copy-Item "$root\packaging\uninstall.cmd" $stage

    Copy-Item "$root\dist\*" "$root\release" -Force

    $zip = Join-Path $root "release\Voltz-$version-windows-x64.zip"
    if (Test-Path $zip) {
        Remove-Item $zip -Force
    }
    Compress-Archive -Path $stage -DestinationPath $zip -CompressionLevel Optimal

    $artifacts = @(
        (Join-Path $root "release\Voltz-$version-windows-x64.zip")
    ) + @(Get-ChildItem "$root\dist" -File | ForEach-Object { $_.FullName })
    $checksums = foreach ($file in $artifacts) {
        $hash = (Get-FileHash -Algorithm SHA256 $file).Hash.ToLower()
        "$hash  $(Split-Path -Leaf $file)"
    }
    $checksums | Set-Content (Join-Path $root "release\SHA256SUMS.txt") -Encoding ASCII

    Write-Host ""
    Write-Host "Release ready in $root\release" -ForegroundColor Green
    Get-ChildItem "$root\release" | Select-Object Name, Length | Format-Table
}
finally {
    Pop-Location
}
