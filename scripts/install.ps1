# First-run setup for a copied/portable Monster Siren folder.
# Usage (from the extracted folder):
#   powershell -ExecutionPolicy Bypass -File Install.ps1
#   powershell -ExecutionPolicy Bypass -File Install.ps1 -NoLaunch -NoDesktopShortcut

[CmdletBinding()]
param(
    [switch]$NoLaunch,
    [switch]$NoDesktopShortcut
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

function Find-Python {
    foreach ($name in @("python", "py")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
    }
    throw "Python 3.10 or newer was not found. Install it from https://www.python.org/downloads/ and tick 'Add python.exe to PATH'."
}

$python = Find-Python
$version = & $python -c "import sys; print('%d.%d' % sys.version_info[:2])"
if ([version]$version -lt [version]"3.10") {
    throw "Python $version was found, but Monster Siren needs Python 3.10 or newer."
}

Write-Host "Installing Python packages with $python ..."
& $python -m pip install --disable-pip-version-check -r (Join-Path $root "requirements.txt")
if ($LASTEXITCODE -ne 0) {
    throw "pip install failed. Check your internet connection and the Python installation."
}

$webviewKeys = @(
    "HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}",
    "HKLM:\SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}",
    "HKCU:\SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
)
$hasWebView = $false
foreach ($key in $webviewKeys) {
    if (Test-Path $key) { $hasWebView = $true }
}
if (-not $hasWebView) {
    Write-Warning "The Microsoft Edge WebView2 Runtime was not detected. Install it from https://developer.microsoft.com/microsoft-edge/webview2/ before starting the app."
}

if (-not (Get-Command ffmpeg.exe -ErrorAction SilentlyContinue) -and
    -not (Test-Path (Join-Path $root "tools\ffmpeg\bin\ffmpeg.exe"))) {
    Write-Warning "ffmpeg was not found. Browsing and the seven streaming singles still work, but FLAC downloads need ffmpeg on PATH or at tools\ffmpeg\bin\ffmpeg.exe."
}

if (-not $NoDesktopShortcut) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root "scripts\make_shortcut.ps1") -Desktop
}

if (-not $NoLaunch) {
    $pythonw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
    if (-not $pythonw) { $pythonw = $python }
    Start-Process -FilePath $pythonw -ArgumentList ('"' + (Join-Path $root "MonsterSiren.pyw") + '"') -WorkingDirectory $root
}

Write-Host ""
if ($NoDesktopShortcut -and $NoLaunch) {
    Write-Host "Monster Siren is ready. Start it with MonsterSiren.pyw when you want to use it."
} elseif ($NoDesktopShortcut) {
    Write-Host "Monster Siren is starting. Later, launch it with MonsterSiren.pyw."
} elseif ($NoLaunch) {
    Write-Host "Monster Siren is ready. Double-click the 'Monster Siren' shortcut on the Desktop."
} else {
    Write-Host "Monster Siren is starting. A 'Monster Siren' shortcut was added to the Desktop."
}
