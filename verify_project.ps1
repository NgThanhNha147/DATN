$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$WebUiDir = Join-Path $ProjectRoot "web_ui"

if (-not (Test-Path $PythonExe)) {
    throw "Khong tim thay Python virtual environment tai: $PythonExe"
}

Write-Host "[1/3] Kiem thu loi toan hoc va phap y..."
& $PythonExe (Join-Path $ProjectRoot "tests\test_core_pipeline.py")

Write-Host "[2/3] Kiem tra hop dong API..."
& $PythonExe (Join-Path $ProjectRoot "tests\test_api_smoke.py")

Write-Host "[3/3] Build frontend production..."
Push-Location $WebUiDir
try {
    npm run build
}
finally {
    Pop-Location
}

Write-Host "BASELINE VERIFICATION PASSED"
