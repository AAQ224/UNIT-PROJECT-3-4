
$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

$Root = $PSScriptRoot
$Project = Join-Path $Root "Yemnak"
$Venv = Join-Path $Root ".venv"
$Python = Join-Path $Venv "Scripts\python.exe"

$Requirements = Join-Path $Project "requirements.txt"
$EnvFile = Join-Path $Project ".env"
$EnvExample = Join-Path $Project ".env.example"
$Manage = Join-Path $Project "manage.py"

function Invoke-Step {
    param([string[]]$Arguments)

    & $Python @Arguments

    if ($LASTEXITCODE -ne 0) {
        throw "Setup failed: $($Arguments -join ' ')"
    }
}

Clear-Host

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "         YEMNAK PROJECT SETUP           " -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

# 1. Check required files

foreach ($File in @($Requirements, $EnvExample, $Manage)) {
    if (!(Test-Path $File)) {
        throw "Required file not found: $File"
    }
}

# 2. Create virtual environment

Write-Host "`n[1/6] Virtual environment..." -ForegroundColor Yellow

if (!(Test-Path $Python)) {
    python -m venv $Venv

    if ($LASTEXITCODE -ne 0) {
        throw "Virtual environment creation failed."
    }
}

Write-Host "Virtual environment ready." -ForegroundColor Green

# 3. Install dependencies

Write-Host "`n[2/6] Installing dependencies..." -ForegroundColor Yellow

Invoke-Step -Arguments @(
    "-m", "pip", "install", "-r", $Requirements
)

# 4. Configure environment variables

Write-Host "`n[3/6] Environment configuration..." -ForegroundColor Yellow

if (!(Test-Path $EnvFile)) {

    $SecretKey = & $Python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

    if ($LASTEXITCODE -ne 0) {
        throw "Secret key generation failed."
    }

    $Content = Get-Content $EnvExample -Raw

    $Content = $Content.Replace(
        "SECRET_KEY=",
        "SECRET_KEY='$SecretKey'"
    )

    Set-Content $EnvFile $Content -Encoding ASCII

    Write-Host ".env created successfully." -ForegroundColor Green

} else {
    Write-Host ".env already exists." -ForegroundColor Green
}

Set-Location $Project

# 5. Django system check

Write-Host "`n[4/6] Checking Django configuration..." -ForegroundColor Yellow

Invoke-Step -Arguments @("manage.py", "check")

# 6. Check migrations

Write-Host "`n[5/6] Checking migrations..." -ForegroundColor Yellow

Invoke-Step -Arguments @(
    "manage.py", "makemigrations", "--check", "--dry-run"
)

# 7. Apply migrations

Write-Host "`n[6/6] Applying database migrations..." -ForegroundColor Yellow

Invoke-Step -Arguments @("manage.py", "migrate")

# Completed

Set-Location $Root

Write-Host "`n========================================" -ForegroundColor Green
Write-Host "       SETUP COMPLETED SUCCESSFULLY     " -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green

Write-Host "`nTo activate the environment:"
Write-Host ".\.venv\Scripts\Activate.ps1" -ForegroundColor Cyan

Write-Host "`nTo run the project:"
Write-Host "cd Yemnak" -ForegroundColor Cyan
Write-Host "python manage.py runserver" -ForegroundColor Cyan

Write-Host "`nWebsite: http://127.0.0.1:8000/"
