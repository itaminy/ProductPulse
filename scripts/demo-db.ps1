param(
    [Parameter(Mandatory)]
    [ValidateSet('init', 'start', 'stop', 'status')]
    [string]$Action,
    [string]$PgBin = (Join-Path $env:ProgramFiles 'PostgreSQL/18/bin'),
    [ValidateRange(1024, 65535)]
    [int]$Port = 55451
)

$ErrorActionPreference = 'Stop'
$Project = (Resolve-Path -LiteralPath (Split-Path -Parent $PSScriptRoot)).Path
$Runtime = Join-Path $Project '.demo-runtime'
if (Test-Path -LiteralPath $Runtime) {
    if ((Get-Item -LiteralPath $Runtime).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'The demo directory must not be a link or junction.'
    }
}
$Data = Join-Path $Runtime 'pg'
if ((Test-Path -LiteralPath $Data) -and
    ((Get-Item -LiteralPath $Data).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'The demo cluster must not be a link or junction.'
}
$Version = Join-Path $Data 'PG_VERSION'
$Marker = Join-Path $Runtime 'productpulse-cluster'
$Control = Join-Path $PgBin 'pg_ctl.exe'

if ($Action -eq 'init') {
    if ((Test-Path -LiteralPath $Version) -or (Test-Path -LiteralPath $Data)) {
        throw 'An existing demo data directory was found. Use start or inspect the directory.'
    }
    New-Item -ItemType Directory -Path $Runtime -Force | Out-Null
    & (Join-Path $PgBin 'initdb.exe') -D $Data -U productpulse --auth=scram-sha-256 --pwprompt --encoding=UTF8 --no-locale
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Set-Content -LiteralPath $Marker -Value 'ProductPulse isolated demo' -Encoding ASCII
    return
}
if (-not (Test-Path -LiteralPath $Version) -or -not (Test-Path -LiteralPath $Marker)) {
    throw 'Initialize the ProductPulse demo cluster first.'
}
switch ($Action) {
    'start' { & $Control -D $Data -l (Join-Path $Runtime 'postgres.log') -o "-h 127.0.0.1 -p $Port" -w start }
    'stop' { & $Control -D $Data -m fast -w stop }
    'status' { & $Control -D $Data status }
}
exit $LASTEXITCODE
