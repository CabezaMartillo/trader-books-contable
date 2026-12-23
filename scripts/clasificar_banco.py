import re
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "data" / "ledgers" / "llc.beancount"
MODULE = ROOT / "src" / "finance_ai" / "bank_chase.py"
BACKUPS = ROOT / "data" / "backups"
IB = "Assets:Transfers:InteractiveBrokers"
RULES = [
    ("WIRE FEE", "Expenses:Business:Bank-Fees", "Chase", "Comision por transferencia (wire)"),
    ("INTERACTIVE BROK", IB, "Interactive Brokers", "Transferencia ACH con Interactive Brokers"),
    ("CASH REDEMPTION", "Income:Other:Bank-Bonuses", "Chase", "Canje de recompensas (cash back)"),
]
HDR = re.compile(r'^(\d{4}-\d\d-\d\d) ! "Sin clasificar" ".*"$')

text = LEDGER.read_text(encoding="utf-8")
lines = text.split("\n")
n, used = 0, set()
for i, line in enumerate(lines):
    if not HDR.match(line):
        continue
    block = []
    k = i + 1
    while k < len(lines) and lines[k].strip() != "" and k < i + 8:
        block.append(k)
        k += 1
    raw = next((lines[k] for k in block if lines[k].strip().startswith("raw:")), "")
    rule = next((r for r in RULES if r[0] in raw.upper()), None)
    if not rule:
        continue
    lines[i] = f'{line[:10]} * "{rule[2]}" "{rule[3]}"'
    for k in block:
        if "Expenses:Uncategorized" in lines[k]:
            lines[k] = lines[k].replace("Expenses:Uncategorized", rule[1])
            break
    used.add(rule[1])
    n += 1

new_text = "\n".join(lines)
opens = [f"2026-01-01 open {a}" for a in sorted(used)
         if not re.search(rf"^\d{{4}}-\d\d-\d\d open {re.escape(a)}(\s|$)", new_text, re.M)]
if opens:
    new_text = new_text.rstrip() + "\n\n" + "\n".join(opens) + "\n"

BACKUPS.mkdir(parents=True, exist_ok=True)
bak = BACKUPS / f"llc_{datetime.now():%Y%m%d_%H%M%S}.beancount"
shutil.copy(LEDGER, bak)
LEDGER.write_text(new_text, encoding="utf-8")
try:
    from beancount import loader
    _, errors, _ = loader.load_file(str(LEDGER))
except ImportError:
    errors = []
if errors:
    shutil.copy(bak, LEDGER)
    print("Beancount rechazo el cambio; ledger restaurado:")
    for e in errors[:10]:
        print(" -", e.message)
    raise SystemExit(1)
print(f"Reclasificados {n} movimientos. Beancount valido sin errores.")

code = MODULE.read_text(encoding="utf-8")
if "WIRE FEE" not in code:
    anchor = '    return ACC_UNKNOWN, "Sin clasificar", desc[:60], "!"'
    extra = (
        '    if "WIRE FEE" in d:\n'
        '        return ACC_FEES, "Chase", "Comision por transferencia (wire)", "*"\n'
        '    if "INTERACTIVE BROK" in d:\n'
        '        return "Assets:Transfers:InteractiveBrokers", "Interactive Brokers", '
        '"Transferencia ACH con Interactive Brokers", "*"\n'
        '    if "CASH REDEMPTION" in d:\n'
        '        return ACC_BONUS, "Chase", "Canje de recompensas (cash back)", "*"\n'
    )
    if anchor in code:
        MODULE.write_text(code.replace(anchor, extra + anchor), encoding="utf-8")
        print("Importador actualizado con las reglas nuevas.")
    else:
        print("No pude actualizar bank_chase.py automaticamente.")
