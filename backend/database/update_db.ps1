param(
    [string]$MySqlUser = "root"
)

$ErrorActionPreference = "Stop"
$DbDir = Split-Path -Parent $MyInvocation.MyCommand.Path

$MySqlCmd = Get-Command mysql -ErrorAction SilentlyContinue
$MySqlExe = if ($MySqlCmd) {
    $MySqlCmd.Source
} else {
    $Found = Get-ChildItem "C:\Program Files\MySQL\MySQL Server *\bin\mysql.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $Found) {
        throw "mysql.exe not found. Install MySQL 8 or add its bin folder (e.g. 'C:\Program Files\MySQL\MySQL Server 8.0\bin') to your Windows PATH."
    }
    $Found.FullName
}

Write-Host "Applying non-destructive schema updates (migrate_all.sql) as '$MySqlUser'..." -ForegroundColor Cyan
Get-Content -Raw (Join-Path $DbDir "migrate_all.sql") | & $MySqlExe --user=$MySqlUser --password healthy360_db

if ($LASTEXITCODE -ne 0) {
    throw "MySQL migration failed with exit code $LASTEXITCODE."
}

Write-Host "Database updated without dropping existing data." -ForegroundColor Green
