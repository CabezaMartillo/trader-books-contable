param([string]$Root = (Get-Location).Path)
$enc = New-Object System.Text.UTF8Encoding($false)
function W($rel, $text) {
  $p = Join-Path $Root $rel
  New-Item -ItemType Directory -Force -Path (Split-Path $p) | Out-Null
  if (-not (Test-Path $p)) { [System.IO.File]::WriteAllText($p, $text, $enc); Write-Host "creado  $rel" }
  else { Write-Host "existe  $rel" }
}

$dirs = "config","data\ledgers","data\database","data\receipts\inbox","data\receipts\approved","data\receipts\rejected","data\broker","data\bank","data\backups","dashboard","tests","scripts","src\finance_ai\ai","src\finance_ai\documents","src\finance_ai\imports","src\finance_ai\reports"
foreach ($d in $dirs) { New-Item -ItemType Directory -Force -Path (Join-Path $Root $d) | Out-Null }

foreach ($f in "src\finance_ai\__init__.py","src\finance_ai\ai\__init__.py","src\finance_ai\documents\__init__.py","src\finance_ai\imports\__init__.py","src\finance_ai\reports\__init__.py") { W $f "" }
foreach ($f in "src\finance_ai\main.py","src\finance_ai\database.py","src\finance_ai\ledger.py","src\finance_ai\reconciliation.py","src\finance_ai\ai\prompts.py","src\finance_ai\ai\schemas.py","src\finance_ai\documents\receipt_parser.py","src\finance_ai\documents\document_hash.py","src\finance_ai\imports\bank_csv.py","src\finance_ai\imports\broker_csv.py","src\finance_ai\reports\balance.py","src\finance_ai\reports\investments.py","dashboard\app.py","tests\test_ledger.py","tests\test_ocr.py","tests\test_reconciliation.py","scripts\backup.ps1","scripts\validate.py","config\accounts_llc.yaml","config\accounts_personal.yaml","config\categories.yaml") { W $f "" }

W "README.md" "# llc-finance-ai`nContabilidad local para single-member LLC. Beancount + Fava + FastAPI + Streamlit + LM Studio + Tesseract. Offline-first.`n"

W ".gitignore" @"
.venv/
__pycache__/
*.egg-info/
.env
data/receipts/
data/bank/
data/broker/
data/database/*.db
data/backups/
"@

W ".env.example" @"
LMSTUDIO_URL=http://localhost:1234/v1
LMSTUDIO_MODEL=nombre-del-modelo
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
"@

W "pyproject.toml" @"
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "finance-ai"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["beancount", "fava", "fastapi", "uvicorn[standard]", "streamlit", "pytesseract", "pillow", "openai", "pyyaml", "python-dotenv", "pandas", "python-multipart"]

[tool.setuptools.packages.find]
where = ["src"]
"@

W "config\settings.yaml" @"
entity: single-member LLC
tax_classification: disregarded_entity
currency: USD
offline_first: true
ledgers:
  llc: data/ledgers/llc.beancount
  personal: data/ledgers/personal.beancount
receipts:
  inbox: data/receipts/inbox
  approved: data/receipts/approved
  rejected: data/receipts/rejected
"@

$cuentas = @"
option "operating_currency" "USD"

2026-01-01 open Assets:Banco USD
2026-01-01 open Liabilities:Amex USD
2026-01-01 open Equity:Apertura USD
2026-01-01 open Expenses:Multas USD
2026-01-01 open Expenses:Comisiones USD
2026-01-01 open Expenses:Otros USD
"@
W "data\ledgers\llc.beancount" ("option `"title`" `"LLC`"`n" + $cuentas)
W "data\ledgers\personal.beancount" ("option `"title`" `"Personal`"`n" + $cuentas)

W "src\finance_ai\documents\ocr.py" @"
import os
import pytesseract
from dotenv import load_dotenv

load_dotenv()
pytesseract.pytesseract.tesseract_cmd = os.getenv(
    "TESSERACT_CMD", r"C:\Program Files\Tesseract-OCR\tesseract.exe")

def leer_recibo(ruta: str) -> str:
    return pytesseract.image_to_string(ruta, lang="spa+eng", config="--psm 6")
"@

W "src\finance_ai\ai\lmstudio.py" @"
import os, json, re
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
cliente = OpenAI(base_url=os.getenv("LMSTUDIO_URL", "http://localhost:1234/v1"), api_key="lm-studio")

def pedir_json(prompt: str) -> dict:
    r = cliente.chat.completions.create(
        model=os.getenv("LMSTUDIO_MODEL", ""),
        messages=[{"role": "user", "content": prompt}], temperature=0)
    return json.loads(re.search(r"\{.*\}", r.choices[0].message.content, re.S).group(0))
"@

if (-not (Test-Path (Join-Path $Root ".env"))) { Copy-Item (Join-Path $Root ".env.example") (Join-Path $Root ".env") }

$vieja = Join-Path $Root "data\inbox"
if (Test-Path $vieja) { Get-ChildItem $vieja -File | Move-Item -Destination (Join-Path $Root "data\receipts\inbox") -Force }

Write-Host "`nListo. Ahora ejecuta: pip install -e ."
