param(
    [string]$MySqlUser = "root",
    [switch]$SkipSeed
)

$ErrorActionPreference = "Stop"
$DbDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Split-Path -Parent $DbDir
$DotVenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$VenvPython = Join-Path $BackendDir "venv\Scripts\python.exe"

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

Write-Host "Dropping and recreating healthy360_db as '$MySqlUser'..." -ForegroundColor Yellow
$SchemaSql = Get-Content -Raw (Join-Path $DbDir "schema.sql")
"DROP DATABASE IF EXISTS healthy360_db;`n$SchemaSql" | & $MySqlExe --user=$MySqlUser --password

if ($LASTEXITCODE -ne 0) {
    throw "MySQL schema reset failed with exit code $LASTEXITCODE."
}

if (-not $SkipSeed) {
    $PyExe = if (Test-Path $DotVenvPython) { $DotVenvPython } elseif (Test-Path $VenvPython) { $VenvPython } else { "python" }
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
