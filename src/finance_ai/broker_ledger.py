"""Genera asientos de Beancount desde los statements de AMP guardados en SQLite."""
import argparse, hashlib, shutil
from collections import defaultdict
from datetime import datetime, date, timedelta
from beancount import loader
from finance_ai.config import cuenta_amp

from finance_ai.database import conectar, RAIZ
from finance_ai.ledger import ruta_ledger

BROKER = "Assets:Broker:AMP"
BANCO = "Assets:Transfers:AMP-Chase"
INGRESO = "Income:Trading:Futures-1256"
APERTURA = "Equity:Opening-Balances"
PLATAFORMA = "Expenses:Business:Platform-Data"
FEES = {"exchange": "Expenses:TradingCosts:Exchange", "nfa": "Expenses:TradingCosts:NFA",
        "clearing client": "Expenses:TradingCosts:Clearing", "rithmic trf": "Expenses:TradingCosts:Rithmic",
        "commission": "Expenses:TradingCosts:Commission", "liquidation fee": "Expenses:TradingCosts:Liquidation"}


def cuenta_fee(concepto):
    return FEES.get(concepto.lower(), "Expenses:TradingCosts:Other")


def cuenta_journal(desc, monto=0.0):
    d = desc.lower()
    if ("wire" in d or "ach" in d) and abs(monto) > 50:
        return BANCO
    if "rithmic" in d or "fee" in d or "mdf" in d:
        return PLATAFORMA
    if "ach" in d or "wire" in d:
        return BANCO
    return None


def h8(*partes):
    return hashlib.sha1("|".join(map(str, partes)).encode()).hexdigest()[:8]


def r2(x):
    return round(x + 0.0, 2)


def construir(con, cuenta):
    stmts = con.execute("""SELECT desde, hasta, tipo, saldo_inicial, saldo_final FROM statements
                           WHERE cuenta=? ORDER BY desde, hasta""", (cuenta,)).fetchall()
    if not stmts:
        return [], [], ["No hay statements de la cuenta " + cuenta]
    eventos, avisos, sin_mapa = [], [], []
    ap_fecha, ap_monto = stmts[0][0], stmts[0][3]
    if abs(ap_monto) > 0.004:
        eventos.append((ap_fecha, 0, "apertura", ap_monto, [
            f'{ap_fecha} * "AMP" "Saldo inicial"', '  amp_key: "apertura"',
            f"  {BROKER}  {r2(ap_monto):.2f} USD", f"  {APERTURA}  {r2(-ap_monto):.2f} USD"]))
    pnl = dict(con.execute("SELECT fecha, pnl FROM pnl_diario WHERE cuenta=?", (cuenta,)).fetchall())
    fees = defaultdict(lambda: defaultdict(float))
    for f, c, m in con.execute("SELECT fecha, concepto, monto FROM comisiones WHERE cuenta=?", (cuenta,)):
        fees[f][cuenta_fee(c)] += m
    for f in sorted(set(pnl) | set(fees)):
        p = r2(pnl.get(f, 0.0))
        por_cta = {k: r2(v) for k, v in fees[f].items()}
        total = r2(sum(por_cta.values()))
        L = [f'{f} * "AMP" "Resultado diario MNQ"', f'  amp_key: "dia-{f}"',
             f"  {BROKER}  {r2(p - total):.2f} USD"]
        L += [f"  {k}  {v:.2f} USD" for k, v in sorted(por_cta.items())]
        if abs(p) > 0.004:
            L.append(f"  {INGRESO}  {r2(-p):.2f} USD")
        eventos.append((f, 1, f"dia-{f}", p - total, L))
    for f, desc, n, m in con.execute(
            "SELECT fecha, descripcion, n, monto FROM journal WHERE cuenta=? ORDER BY fecha", (cuenta,)):
        contra = cuenta_journal(desc, m)
        if contra is None:
            sin_mapa.append((f, desc, m))
            continue
        key = f"jr-{f}-{h8(desc, m)}-{n}"
        eventos.append((f, 2, key, m, [
            f'{f} * "AMP" "{desc.replace(chr(34), chr(39))}"', f'  amp_key: "{key}"',
            f"  {BROKER}  {r2(m):.2f} USD", f"  {contra}  {r2(-m):.2f} USD"]))
    vistos = set()
    for desde, hasta, tipo, ini, fin in stmts:
        d = (date.fromisoformat(hasta) + timedelta(days=1)).isoformat()
        if d in vistos:
            continue
        esperado = r2(ap_monto + sum(e[3] for e in eventos if e[2] != "apertura" and e[0] <= hasta))
        if abs(esperado - fin) < 0.005:
            vistos.add(d)
            eventos.append((d, -1, f"saldo-{d}", 0, [
                f"{d} balance {BROKER}  {fin:.2f} USD", f'  amp_key: "saldo-{d}"']))
        else:
            avisos.append(f"Al {hasta} el ledger daria {esperado:.2f} pero el statement dice {fin:.2f} "
                          f"(diferencia {r2(fin - esperado):+.2f}): falta algun statement o movimiento.")
    eventos.sort(key=lambda e: (e[0], e[1]))
    return eventos, sin_mapa, avisos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default="llc", choices=["llc", "personal"])
    ap.add_argument("--cuenta", default=None)
    a = ap.parse_args()
    a.cuenta = a.cuenta or cuenta_amp()
    con = conectar()
    eventos, sin_mapa, avisos = construir(con, a.cuenta)
    ruta = ruta_ledger(a.ledger)
    texto = ruta.read_text(encoding="utf-8")
    nuevos = [e for e in eventos if f'amp_key: "{e[2]}"' not in texto]
    print(f"Asientos en la base: {len(eventos)} | ya en el ledger: {len(eventos) - len(nuevos)} | nuevos: {len(nuevos)}")
    for f, d, m in sin_mapa:
        print(f"  ! Movimiento sin clasificar (no se escribio): {f} | {d} | {m:+.2f}")
    for x in avisos:
        print("  ! " + x)
    if not nuevos:
        print("Nada que escribir.")
        return
    usadas = {l.split()[0] for e in nuevos for l in e[4] if l.startswith("  ") and "amp_key" not in l}
    extra = "".join(f"2000-01-01 open {c} USD\n" for c in sorted(usadas)
                    if f"open {c}" not in texto)
    respaldo = RAIZ / "data" / "backups" / f"{ruta.stem}_{datetime.now():%Y%m%d_%H%M%S}.beancount"
    respaldo.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(ruta, respaldo)
    bloque = "\n\n".join("\n".join(e[4]) for e in nuevos)
    ruta.write_text(texto.rstrip() + "\n\n" + extra + "\n" + bloque + "\n", encoding="utf-8")
    _, errores, _ = loader.load_file(str(ruta))
    if errores:
        shutil.copy(respaldo, ruta)
        print("Beancount rechazo los asientos; se restauro el ledger:")
        for e in errores[:10]:
            print("  -", e.message)
        return
    print(f"Escritos {len(nuevos)} asientos en {ruta.name}. Beancount los valido sin errores.")


if __name__ == "__main__":
    main()
