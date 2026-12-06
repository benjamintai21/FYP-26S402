param(
    [string]$MySqlUser = "root",
    [switch]$SkipSeed
)

$ErrorActionPreference = "Stop"
$DbDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Split-Path -Parent $DbDir
$VenvPython = Join-Path $BackendDir "venv\Scripts\python.exe"

Write-Host "Dropping and recreating healthy360_db as '$MySqlUser'..." -ForegroundColor Yellow
$SchemaSql = Get-Content -Raw (Join-Path $DbDir "schema.sql")
"DROP DATABASE IF EXISTS healthy360_db;`n$SchemaSql" | mysql --user=$MySqlUser --password

if ($LASTEXITCODE -ne 0) {
    throw "MySQL schema reset failed with exit code $LASTEXITCODE."
}

if (-not $SkipSeed) {
    $PyExe = if (Test-Path $VenvPython) { $VenvPython } else { "python" }
    Write-Host "Seeding baseline plans, products, and demo accounts..." -ForegroundColor Cyan
    Push-Location $BackendDir
    & $PyExe seed_demo.py
    $SeedExit = $LASTEXITCODE
    Pop-Location
    if ($SeedExit -ne 0) {
        throw "seed_demo.py failed with exit code $SeedExit."
    }
}

Write-Host "Fresh database reset complete." -ForegroundColor Green
