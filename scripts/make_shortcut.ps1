# Create double-clickable shortcuts for Monster Siren and ZOOT.
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\make_shortcut.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\make_shortcut.ps1 -Desktop

[CmdletBinding()]
param(
    [switch]$Desktop
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$venvPythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
if (Test-Path $venvPythonw) {
    $pythonw = $venvPythonw
} else {
    $pythonw = (Get-Command pythonw.exe -ErrorAction Stop).Source
}

function New-AppShortcut([string]$path, [string]$entryFile, [string]$iconRel, [string]$desc) {
    $entry = Join-Path $root $entryFile
    if (-not (Test-Path $entry)) {
        throw "Missing entry point: $entry"
    }
    $icon = Join-Path $root $iconRel
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($path)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = '"' + $entry + '"'
    $shortcut.WorkingDirectory = $root
    $shortcut.WindowStyle = 1
    $shortcut.Description = $desc
    if (Test-Path $icon) {
        $shortcut.IconLocation = "$icon,0"
    }
    $shortcut.Save()
    Write-Host "Created $path -> $entry"
}

New-AppShortcut (Join-Path $root "Monster Siren.lnk") "MonsterSiren.pyw" "site\images\favicon.ico" "Monster Siren - local FLAC archive"
New-AppShortcut (Join-Path $root "ZOOT.lnk") "ZOOT.pyw" "assets\zoot.ico" "ZOOT - Arknights Asset & Data Viewer"

if ($Desktop) {
    $desktopDir = [Environment]::GetFolderPath("Desktop")
    New-AppShortcut (Join-Path $desktopDir "Monster Siren.lnk") "MonsterSiren.pyw" "site\images\favicon.ico" "Monster Siren - local FLAC archive"
    New-AppShortcut (Join-Path $desktopDir "ZOOT.lnk") "ZOOT.pyw" "assets\zoot.ico" "ZOOT - Arknights Asset & Data Viewer"
}
