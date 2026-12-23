Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path "data\ledgers\llc.beancount")) {
    New-Item -ItemType Directory -Force "data\ledgers" | Out-Null
    Set-Content "data\ledgers\llc.beancount" -Encoding ASCII -Value @('option "title" "LLC"', 'option "operating_currency" "USD"', '')
}
Write-Host "`n[1/5] Importando PDFs de AMP..." -ForegroundColor Cyan
python -m finance_ai.imports.amp_importer
Write-Host "`n[2/5] Generando asientos de AMP..." -ForegroundColor Cyan
python -m finance_ai.broker_ledger
Write-Host "`n[3/5] Importando estados de Chase..." -ForegroundColor Cyan
python -m finance_ai.bank_chase
Write-Host "`n[4/5] Validando con Beancount..." -ForegroundColor Cyan
bean-check data\ledgers\llc.beancount
if ($LASTEXITCODE -eq 0) { Write-Host "Beancount: sin errores" -ForegroundColor Green }
Write-Host "`n[5/5] Chequeos..." -ForegroundColor Cyan
python scripts\chequeo.py
