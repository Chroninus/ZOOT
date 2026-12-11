# Build a shareable copy of Monster Siren and zip it.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\package.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\package.ps1 -IncludePlaybackCache
#   powershell -ExecutionPolicy Bypass -File scripts\package.ps1 -Output D:\MonsterSiren.zip -NoZip
#
# The default package keeps the site, metadata, covers and the streaming singles'
# audio cache, but leaves out regenerable FLAC/ZIP caches and the WebView2 profile.

[CmdletBinding()]
param(
    [string]$Output = "",
    [switch]$IncludePlaybackCache,
    [switch]$NoZip
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist"
$stage = Join-Path $dist "MonsterSiren"

if (Test-Path $stage) {
    Remove-Item -LiteralPath $stage -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $stage | Out-Null

foreach ($name in @(
    "app.py",
    "media_lib.py",
    "nea_stream.py",
    "native.py",
    "MonsterSiren.pyw",
    "requirements.txt",
    "README.md"
)) {
    Copy-Item -LiteralPath (Join-Path $root $name) -Destination $stage
}

function Copy-Tree([string]$name, [string[]]$exclude) {
    $src = Join-Path $root $name
    if (-not (Test-Path $src)) { return }
    $dst = Join-Path $stage $name
    $roboArgs = @($src, $dst, "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NP")
    $xd = @()
    foreach ($item in $exclude) {
        if ($item) { $xd += (Join-Path $src $item) }
    }
    if ($xd.Count -gt 0) {
        $roboArgs += "/XD"
        $roboArgs += $xd
    }
    & robocopy @roboArgs | Out-Null
    if ($LASTEXITCODE -ge 8) {
        throw "robocopy failed while copying $name (exit $LASTEXITCODE)"
    }
    $global:LASTEXITCODE = 0
}

$cacheExclude = @("tagged", "zips", "covers", "deezer", "spotify", "meta")
if (-not $IncludePlaybackCache) {
    $cacheExclude += "audio"
}

Copy-Tree "site" @()
Copy-Tree "web" @()
Copy-Tree "data" @("webview", "webview-probe", "native.log")
Copy-Tree "cache" $cacheExclude
Copy-Tree "scripts" @()

Get-ChildItem -Path $stage -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force

Copy-Item -LiteralPath (Join-Path $PSScriptRoot "install.ps1") -Destination (Join-Path $stage "Install.ps1")

$readmeFirst = @"
Monster Siren - portable Windows build
=====================================

1. Install Python 3.10+ (3.12 recommended) from https://www.python.org/downloads/
   Tick "Add python.exe to PATH" during setup.
2. Right-click Install.ps1 and choose "Run with PowerShell", or run:
      powershell -ExecutionPolicy Bypass -File Install.ps1
   This installs the Python packages, creates a Desktop shortcut and starts the app.

Requirements
------------
- Windows 10/11 with the Microsoft Edge WebView2 Runtime.
  Windows 11 already includes it; on Windows 10 install it from
  https://developer.microsoft.com/microsoft-edge/webview2/
- ffmpeg is only needed for FLAC downloads. Put ffmpeg.exe in
  tools\ffmpeg\bin\ffmpeg.exe or install it on PATH.
- yt-dlp is installed by Install.ps1. It is only used to fetch the official
  audio for the seven streaming-only NetEase singles; their audio is already
  cached in cache\nea when that folder is included in this build.

The app opens a borderless native window. There is no console window.
If Windows blocks the script, use the powershell command above instead of
changing the machine-wide execution policy.
"@
Set-Content -LiteralPath (Join-Path $stage "README-FIRST.txt") -Value $readmeFirst -Encoding UTF8

$zip = if ($Output) { $Output } else { Join-Path $dist "MonsterSiren-win64.zip" }
if (-not $NoZip) {
    if (Test-Path $zip) { Remove-Item -LiteralPath $zip -Force }
    $zipDir = Split-Path -Parent $zip
    if ($zipDir) { New-Item -ItemType Directory -Force -Path $zipDir | Out-Null }
    Compress-Archive -Path $stage -DestinationPath $zip -CompressionLevel Optimal
    Write-Host "Wrote $zip"
}

$size = (Get-ChildItem $stage -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("Staged {0} ({1:N0} MB)" -f $stage, $size)
