# One time, as administrator: adds the /d application (its own app pool) to the qrhtml site and locks its data folder.
# Changes no other site. Run deploy.ps1 afterwards, then set the password (see ../README.md).
# Undo: Remove-WebApplication -Site qrhtml -Name d; Remove-WebAppPool qrhtml-designs
param(
    [string]$Root = 'E:\Projects\qrhtml',
    [string]$Site = 'qrhtml',
    [string]$Pool = 'qrhtml-designs'
)
$ErrorActionPreference = 'Stop'
Import-Module WebAdministration

$app = Join-Path $Root 'designs-app'
$data = Join-Path $Root 'data'
New-Item -ItemType Directory -Force $app, $data | Out-Null

if (-not (Test-Path "IIS:\AppPools\$Pool")) {
    New-WebAppPool -Name $Pool | Out-Null
    # "No Managed Code": .NET runs inside the worker through the ASP.NET Core module
    Set-ItemProperty "IIS:\AppPools\$Pool" -Name managedRuntimeVersion -Value ''
    # stay loaded, so the first scan after a quiet hour is not slow
    Set-ItemProperty "IIS:\AppPools\$Pool" -Name processModel.idleTimeout -Value ([TimeSpan]::Zero)
}

# The data folder holds the password hash and the cookie keys: admins, the person deploying and the app only.
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
icacls $data /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' "${me}:(OI)(CI)F" "IIS AppPool\${Pool}:(OI)(CI)M" | Out-Null
if ($LASTEXITCODE) { throw "icacls failed on $data" }

if (-not (Get-WebApplication -Site $Site -Name d)) {
    New-WebApplication -Site $Site -Name d -PhysicalPath $app -ApplicationPool $Pool | Out-Null
}
"$Site/d serves $app, data in $data"
