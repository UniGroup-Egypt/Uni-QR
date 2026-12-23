# Build the upload service from this checkout and put it live. Run on the server; safe to repeat.
# Only the /d application restarts (a few seconds). Published designs and the password are not touched.
# powershell -NoProfile -ExecutionPolicy Bypass -File E:\Projects\qrhtml\repo\services\designs\deploy\deploy.ps1
param([string]$Root = 'E:\Projects\qrhtml')
$ErrorActionPreference = 'Stop'

$dotnet = 'E:\Projects\_tools\dotnet10\dotnet.exe'
$project = Join-Path (Split-Path $PSScriptRoot) 'Designs.csproj'
$build = Join-Path $Root 'build'
$output = Join-Path $build 'publish'
$app = Join-Path $Root 'designs-app'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:DOTNET_NOLOGO = '1'

if (Test-Path $output) { Remove-Item $output -Recurse -Force }
& $dotnet publish $project -c Release -o $output --artifacts-path (Join-Path $build 'artifacts') --disable-build-servers -v quiet
if ($LASTEXITCODE) { throw "dotnet publish failed with $LASTEXITCODE" }

New-Item -ItemType Directory -Force $app | Out-Null
$offline = Join-Path $app 'app_offline.htm'   # IIS stops the app while this file exists, releasing the dll
Set-Content $offline 'Updating, back in a few seconds.'
try {
    Start-Sleep -Seconds 3
    robocopy $output $app /MIR /XF app_offline.htm /R:15 /W:2 /NJH /NJS /NP /NDL /NFL | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed with $LASTEXITCODE" }
} finally {
    Remove-Item $offline -Force
}
"deployed the designs service to $app"
exit 0
