# Register (or update) a silent Windows Scheduled Task to check CN/EN Arknights updates.
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\register_update_task.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\register_update_task.ps1 -Unregister

[CmdletBinding()]
param(
    [switch]$Unregister
)

$ErrorActionPreference = "Stop"
$TaskName = "ZOOT_Update_Check"
$Root = Split-Path -Parent $PSScriptRoot
$Pythonw = Join-Path $Root ".venv\Scripts\pythonw.exe"
$Script = Join-Path $Root "scripts\check_updates_task.py"

if ($Unregister) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task: $TaskName"
    exit 0
}

if (-not (Test-Path $Pythonw)) {
    throw "Missing pythonw.exe at $Pythonw"
}
if (-not (Test-Path $Script)) {
    throw "Missing script at $Script"
}

$Action = New-ScheduledTaskAction -Execute $Pythonw -Argument "`"$Script`"" -WorkingDirectory $Root
$CurrentUser = "$env:USERDOMAIN\$env:USERNAME"
$TriggerLogon = New-ScheduledTaskTrigger -AtLogOn -User $CurrentUser
$TriggerDaily = New-ScheduledTaskTrigger -Daily -At "18:30"
$Principal = New-ScheduledTaskPrincipal -UserId $CurrentUser -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 2)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger @($TriggerLogon, $TriggerDaily) `
    -Principal $Principal `
    -Settings $Settings `
    -Description "Checks Arknights CN CDN and Global EN gamedata for updates and notifies via Windows Toast." `
    -Force | Out-Null

Write-Host "Registered Windows Scheduled Task '$TaskName' (runs at logon + daily at 18:30)."
