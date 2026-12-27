# Sets up a daily encrypted backup of the PRODUCTION database on this Windows computer.
#   powershell -ExecutionPolicy Bypass -File scripts\schedule-backup.ps1
# It only reads the database. Everything it makes is outside the project:
#   %LOCALAPPDATA%\JeevanQR   its own Python packages, the key and the log
#   -Folder                   the encrypted backups
# Remove it again with:  Unregister-ScheduledTask -TaskName "JeevanQR backup"
param(
    [string]$Folder = "$env:USERPROFILE\JeevanQR-backups",
    [string]$At = "13:00",
    [int]$KeepDays = 30,
    [string]$Tools = "C:\Program Files\PostgreSQL\18\bin",
    [switch]$TestRun   # also run once, about two minutes from now
)
$ErrorActionPreference = "Stop"
$project = Split-Path $PSScriptRoot -Parent
$own = "$env:LOCALAPPDATA\JeevanQR"
$key = "$own\backup.key"
$secrets = "$project\.env.local"
if (-not (Test-Path $secrets)) { throw "$secrets was not found: it holds the address of the production database" }
if (-not (Test-Path "$Tools\pg_dump.exe")) { throw "pg_dump was not found in $Tools" }

New-Item -ItemType Directory -Force $own, $Folder | Out-Null
if (-not (Test-Path "$own\venv")) { python -m venv "$own\venv" }
& "$own\venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r "$project\backend\requirements-backup.txt"
if ($LASTEXITCODE) { throw "The packages could not be installed" }
if (-not (Test-Path $key)) {
    Push-Location "$project\backend"
    & "$own\venv\Scripts\python.exe" -B manage.py backup-key $key
    Pop-Location
    if (-not (Test-Path $key)) { throw "The key could not be made" }
}

# -B: write no compiled files into the project
$arguments = "-B manage.py backup --folder `"$Folder`" --key-file `"$key`" --keep-days $KeepDays --env-file `"$secrets`" --tools `"$Tools`" --log `"$own\backup.log`""
$action = New-ScheduledTaskAction -Execute "$own\venv\Scripts\pythonw.exe" -Argument $arguments -WorkingDirectory "$project\backend"
$triggers = @(New-ScheduledTaskTrigger -Daily -At $At)
if ($TestRun) { $triggers += New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(100) }
# A run that was missed because the computer was off starts as soon as it is on again
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName "JeevanQR backup" -Action $action -Trigger $triggers -Settings $settings -Description "Daily encrypted backup of the JeevanQR production database" -Force | Out-Null
"Scheduled daily at $At. Backups: $Folder. Log: $own\backup.log"
"Keep a second copy of $key somewhere else. Without it no backup can be read."
