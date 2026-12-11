# Build standalone Windows executables for ZOOT (no Python required on target PC).
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\build_zoot_exe.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\build_zoot_exe.ps1 -NoZip
#
# Output:
#   dist\ZOOT\ZOOT.exe               - Main desktop GUI app (WebView2 + FastAPI)
#   dist\ZOOT\ZOOT-HotUpdate.exe     - Console CLI for APK unpack & CDN hot-update
#   dist\ZOOT-win64.zip              - Shareable archive ready for GitHub Releases

[CmdletBinding()]
param(
    [switch]$NoZip
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$venvPy = Join-Path $root ".venv\Scripts\python.exe"
$python = if (Test-Path $venvPy) { $venvPy } else { "python" }

Write-Host "[1/4] Checking PyInstaller in $python ..." -ForegroundColor Cyan
& $python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('PyInstaller') else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing PyInstaller..." -ForegroundColor Yellow
    & $python -m pip install --upgrade pyinstaller
    if ($LASTEXITCODE -ne 0) { throw "Failed to install PyInstaller" }
}

$buildRoot = Join-Path $root "build\pyinstaller"
$distRoot = Join-Path $root "dist"
$outDir = Join-Path $distRoot "ZOOT"

if (Test-Path $outDir) {
    Remove-Item -LiteralPath $outDir -Recurse -Force
}

$addDataArgs = @(
    "--add-data", "$(Join-Path $root 'web\arknights');web\arknights"
)
foreach ($df in @(
    "data\arknights_cg_events.json",
    "data\arknights_event_dates.json",
    "data\music_initial_props.json",
    "data\nea_mapping.json"
)) {
    $full = Join-Path $root $df
    if (Test-Path $full) {
        $addDataArgs += @("--add-data", "$full;data")
    }
}
$msAlbums = Join-Path $root "data\ms_albums"
if (Test-Path $msAlbums) {
    $addDataArgs += @("--add-data", "$msAlbums;data\ms_albums")
}

$commonHidden = @(
    "--hidden-import", "uvicorn.logging",
    "--hidden-import", "uvicorn.loops.auto",
    "--hidden-import", "uvicorn.protocols.http.auto",
    "--hidden-import", "uvicorn.protocols.websockets.auto",
    "--hidden-import", "uvicorn.lifespan.on",
    "--hidden-import", "arknights_app",
    "--hidden-import", "arknights_lib",
    "--hidden-import", "arknights_hotupdate",
    "--hidden-import", "zoot_paths",
    "--hidden-import", "PIL._tkinter_finder",
    "--collect-all", "UnityPy",
    "--collect-all", "fmod_toolkit",
    "--collect-submodules", "webview"
)

Write-Host "[2/4] Building ZOOT.exe (GUI desktop app) ..." -ForegroundColor Cyan
$guiArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onedir",
    "--windowed",
    "--name", "ZOOT",
    "--distpath", $distRoot,
    "--workpath", (Join-Path $buildRoot "gui"),
    "--specpath", $buildRoot
) + $addDataArgs + $commonHidden + @((Join-Path $root "arknights_native.py"))

& $python @guiArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed while building ZOOT.exe" }

Write-Host "[3/4] Building ZOOT-HotUpdate.exe (CLI hot-update tool) ..." -ForegroundColor Cyan
$cliDist = Join-Path $buildRoot "cli_dist"
$cliArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--console",
    "--name", "ZOOT-HotUpdate",
    "--distpath", $cliDist,
    "--workpath", (Join-Path $buildRoot "cli"),
    "--specpath", $buildRoot,
    "--hidden-import", "zoot_paths",
    (Join-Path $root "arknights_hotupdate.py")
)
& $python @cliArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed while building ZOOT-HotUpdate.exe" }

Copy-Item -LiteralPath (Join-Path $cliDist "ZOOT-HotUpdate.exe") -Destination $outDir -Force

# Copy helper docs, example config, and optional portable ffmpeg
foreach ($extra in @("README_ZOOT.md", "arknights_config.example.json", "LICENSE")) {
    $src = Join-Path $root $extra
    if (Test-Path $src) {
        Copy-Item -LiteralPath $src -Destination $outDir -Force
    }
}

$ffmpegDir = Join-Path $root "tools\ffmpeg"
if (Test-Path $ffmpegDir) {
    Write-Host "Bundling portable tools\ffmpeg ..." -ForegroundColor DarkGray
    Copy-Item -LiteralPath $ffmpegDir -Destination (Join-Path $outDir "tools\ffmpeg") -Recurse -Force
}

if (-not $NoZip) {
    $zipPath = Join-Path $distRoot "ZOOT-win64.zip"
    if (Test-Path $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    Write-Host "[4/4] Creating $zipPath ..." -ForegroundColor Cyan
    Compress-Archive -Path $outDir -DestinationPath $zipPath -CompressionLevel Optimal
    Write-Host "Done! Release archive ready: $zipPath" -ForegroundColor Green
} else {
    Write-Host "[4/4] Done! Output folder ready: $outDir" -ForegroundColor Green
}
