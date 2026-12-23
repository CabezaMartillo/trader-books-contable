import sys, shutil
from collections import defaultdict
from datetime import date
from pathlib import Path
from beancount import loader
from beancount.core import data
from openpyxl import Workbook
from openpyxl.styles import Font

anio = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "data" / "ledgers" / "llc.beancount"
entries, errores, _ = loader.load_file(str(LEDGER))
if errores:
    print("Beancount tiene errores; corrige antes de exportar:")
    for e in errores[:10]:
        print(" -", e.message)
    raise SystemExit(1)
ini, fin = date(anio, 1, 1), date(anio, 12, 31)

tax = {e.account: (e.meta or {}).get("tax", "") for e in entries if isinstance(e, data.Open)}
res, sal, diario = defaultdict(float), defaultdict(float), []
ie_acum, pend = 0.0, 0
for e in entries:
    if not isinstance(e, data.Transaction) or e.date > fin:
        continue
    if e.date >= ini and e.flag == "!":
        pend += 1
    for p in e.postings:
        a, n = p.account, float(p.units.number)
        if a.split(":")[0] in ("Income", "Expenses"):
            ie_acum += n
            if e.date >= ini:
                res[a] += n
        else:
            sal[a] += n
        if e.date >= ini:
            diario.append([e.date.isoformat(), e.flag, a, e.narration, round(n, 2), p.units.currency])

carpeta = ROOT / "data" / "export" / f"contador_{anio}"
if carpeta.exists():
    shutil.rmtree(carpeta)
(carpeta / "statements_amp").mkdir(parents=True)
(carpeta / "statements_chase").mkdir()

wb = Workbook()
def hoja(nombre, cab, filas, anchos, primera=False):
    ws = wb.active if primera else wb.create_sheet()
    ws.title = nombre
    ws.append(cab)
    for c in ws[1]:
        c.font = Font(bold=True)
    for f in filas:
        ws.append(f)
    for i, w in enumerate(anchos):
        ws.column_dimensions[chr(65 + i)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if isinstance(c.value, float):
                c.number_format = "#,##0.00"
    return ws

filas, ing, gas = [], 0.0, 0.0
for a in sorted(res):
    es_ing = a.startswith("Income")
    monto = round(-res[a] if es_ing else res[a], 2)
    ing += monto if es_ing else 0
    gas += 0 if es_ing else monto
    filas.append([a, "Ingreso" if es_ing else "Gasto", tax.get(a, ""), monto])
filas += [[], ["TOTAL INGRESOS", "", "", round(ing, 2)], ["TOTAL GASTOS", "", "", round(gas, 2)],
          ["UTILIDAD NETA", "", "", round(ing - gas, 2)]]
hoja(f"Resumen {anio}", ["Cuenta", "Tipo", "Categoria fiscal (confirmar con CPA)", "Monto USD"], filas, [42, 10, 52, 14], True)

filas = [[a, round(v, 2)] for a, v in sorted(sal.items()) if abs(v) > 0.004]
filas.append(["Equity:Earnings (resultado acumulado)", round(ie_acum, 2)])
filas += [[], ["SUMA (debe ser 0.00)", round(sum(sal.values()) + ie_acum, 2)]]
hoja(f"Saldos al 31-dic-{anio}", ["Cuenta", "Saldo USD"], filas, [46, 16])

hoja(f"Libro diario {anio}", ["Fecha", "Flag", "Cuenta", "Descripcion", "Monto", "Moneda"], diario, [12, 6, 42, 60, 14, 8])

puente = round(sal.get("Assets:Transfers:AMP-Chase", 0.0), 2)
sinc = round(res.get("Expenses:Uncategorized", 0.0), 2)
hoja("Chequeos", ["Chequeo", "Valor", "Estado"], [
    ["Errores de Beancount", 0, "OK"],
    ["Puente AMP-Chase (debe ser 0)", puente, "OK" if abs(puente) < 0.005 else "REVISAR"],
    ["Sin clasificar (debe ser 0)", sinc, "OK" if abs(sinc) < 0.005 else "REVISAR"],
    ["Movimientos marcados ! (debe ser 0)", pend, "OK" if pend == 0 else "REVISAR"],
    ["Saldo Chase al 31-dic", round(sum(v for k, v in sal.items() if k.startswith("Assets:Bank:Chase")), 2), "Comparar con statement"],
    ["Saldo AMP al 31-dic", round(sum(v for k, v in sal.items() if k.startswith("Assets:Broker:AMP")), 2), "Comparar con statement"],
], [40, 16, 26])

xlsx = carpeta / f"contabilidad_{anio}.xlsx"
wb.save(xlsx)
shutil.copy(LEDGER, carpeta / "llc.beancount")
for orig, dest, pref in [(ROOT / "data" / "broker" / "amp" / "monthly", "statements_amp", f"{anio}-"),
                         (ROOT / "data" / "bank" / "chase" / "monthly", "statements_chase", str(anio))]:
    for pdf in sorted(orig.glob("*.pdf")):
        if pdf.name.startswith(pref):
            shutil.copy(pdf, carpeta / dest / pdf.name)
zip_path = shutil.make_archive(str(carpeta), "zip", carpeta)
print(f"Listo. Excel: {xlsx}")
print(f"ZIP para enviar: {zip_path}")
print(f"Ingresos {ing:.2f} | Gastos {gas:.2f} | Utilidad neta {ing - gas:.2f}")
