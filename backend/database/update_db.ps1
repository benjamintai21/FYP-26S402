param(
    [string]$MySqlUser = "root"
)

$ErrorActionPreference = "Stop"
$DbDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Applying non-destructive schema updates (migrate_all.sql) as '$MySqlUser'..." -ForegroundColor Cyan
Get-Content -Raw (Join-Path $DbDir "migrate_all.sql") | mysql --user=$MySqlUser --password healthy360_db

if ($LASTEXITCODE -ne 0) {
    throw "MySQL migration failed with exit code $LASTEXITCODE."
}

Write-Host "Database updated without dropping existing data." -ForegroundColor Green
