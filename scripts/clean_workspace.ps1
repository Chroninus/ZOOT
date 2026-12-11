# Safely clean temporary build artifacts and unused caches in ZOOT.
# Preserves: source code, .venv, data/, dist/ZOOT-win64.zip, arknights_config.json,
#            Monster Siren data/cache, and active ZOOT art/music/gamedata caches.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\clean_workspace.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\clean_workspace.ps1 -CleanCaches
#   powershell -ExecutionPolicy Bypass -File scripts\clean_workspace.ps1 -CleanDist

[CmdletBinding()]
param(
    [switch]$CleanCaches,
    [switch]$CleanDist
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$freed = 0L

function Remove-Safe([string]$target) {
    if (-not (Test-Path -LiteralPath $target)) { return }
    $size = 0L
    if (Test-Path -LiteralPath $target -PathType Container) {
        $measure = Get-ChildItem -LiteralPath $target -Recurse -File -Force -ErrorAction SilentlyContinue |
            Measure-Object -Property Length -Sum
        if ($measure.Sum) { $size = [long]$measure.Sum }
    } else {
        $size = (Get-Item -LiteralPath $target -Force).Length
    }
    Remove-Item -LiteralPath $target -Recurse -Force -ErrorAction SilentlyContinue
    $script:freed += $size
    $mb = [math]::Round($size / 1MB, 2)
    Write-Host ("  Removed: {0} ({1} MB)" -f $target, $mb) -ForegroundColor DarkGray
}

Write-Host "Cleaning temporary build & unused cache files in $root ..." -ForegroundColor Cyan

# 1. PyInstaller temporary build directory
Remove-Safe (Join-Path $root "build")

# 2. Unused Spine / Live2D cache (feature removed)
Remove-Safe (Join-Path $root "cache\arknights\spine")

# 3. Temp directories & leftover .part/.tmp files
Remove-Safe (Join-Path $root "cache\arknights\art\tmp")
Remove-Safe (Join-Path $root "cache\arknights\music\tmp")

Get-ChildItem -LiteralPath $root -Recurse -Directory -Filter "__pycache__" -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notlike "*\.venv\*" } |
    ForEach-Object { Remove-Safe $_.FullName }

Get-ChildItem -LiteralPath (Join-Path $root "cache") -Recurse -File -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Extension -in @(".part", ".tmp") } |
    ForEach-Object { Remove-Safe $_.FullName }

# 4. Optional: regenerable art/music caches
if ($CleanCaches) {
    Remove-Safe (Join-Path $root "cache\arknights\art\thumbs")
    Remove-Safe (Join-Path $root "cache\arknights\art\full")
    Remove-Safe (Join-Path $root "cache\arknights\art\cg")
    Remove-Safe (Join-Path $root "cache\arknights\music")
}

# 5. Optional: dist output (only when explicitly requested)
if ($CleanDist) {
    Remove-Safe (Join-Path $root "dist")
}

$totalMb = [math]::Round($freed / 1MB, 2)
Write-Host ("Done! Freed {0} MB." -f $totalMb) -ForegroundColor Green
