from collections import defaultdict
from pathlib import Path
from beancount import loader
from beancount.core import data

ROOT = Path(__file__).resolve().parents[1]
entries, errores, _ = loader.load_file(str(ROOT / "data" / "ledgers" / "llc.beancount"))
saldo = defaultdict(float)
pend = 0
for e in entries:
    if isinstance(e, data.Transaction):
        if e.flag == "!":
            pend += 1
        for p in e.postings:
            saldo[p.account] += float(p.units.number)

def suma(pref):
    return round(sum(v for k, v in saldo.items() if k.startswith(pref)), 2)

puente = suma("Assets:Transfers:AMP-Chase")
sin = suma("Expenses:Uncategorized")
checks = [
    ("Errores de Beancount", len(errores), len(errores) == 0),
    ("Puente AMP-Chase (debe ser 0)", puente, abs(puente) < 0.005),
    ("Sin clasificar (debe ser 0)", sin, abs(sin) < 0.005),
    ("Movimientos marcados ! (debe ser 0)", pend, pend == 0),
]
print()
print("CHEQUEOS")
for nombre, valor, ok in checks:
    print(f"  {'OK      ' if ok else ('PENDIENTE' if nombre.startswith(('Sin clasificar', 'Movimientos')) else 'REVISAR ')} {nombre}: {valor}")
print()
print("COMPARA CON LOS STATEMENTS")
print(f"  Chase      : {suma('Assets:Bank:Chase'):>10.2f}")
print(f"  AMP        : {suma('Assets:Broker:AMP'):>10.2f}")
print()
print("RESULTADO DEL AÑO")
print(f"  Futuros          : {-suma('Income:Trading'):>10.2f}")
print(f"  Costos de trading: {suma('Expenses:TradingCosts'):>10.2f}")
print(f"  Gastos negocio   : {suma('Expenses:Business'):>10.2f}")
print(f"  Otros ingresos   : {-suma('Income:Other'):>10.2f}")
