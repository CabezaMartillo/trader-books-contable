"""Importa statements de AMP a SQLite. Solo procesa archivos nuevos."""
import hashlib
from collections import Counter
from datetime import datetime
from pathlib import Path

from finance_ai.database import conectar, RAIZ
from finance_ai.imports.amp_statement import leer_statement, verificar

BASE = RAIZ / "data" / "broker" / "amp"
CARPETAS = [BASE / "monthly", BASE / "daily"]


def sha(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(8192), b""):
            h.update(b)
    return h.hexdigest()


def _conflictos(con, cta, st):
    avisos = []
    for fecha, pnl in st["pnl_diario"].items():
        fila = con.execute("SELECT pnl FROM pnl_diario WHERE cuenta=? AND fecha=?", (cta, fecha)).fetchone()
        if fila and abs(fila[0] - pnl) > 0.005:
            avisos.append(f"{fecha}: P&L {pnl:.2f} difiere del ya registrado {fila[0]:.2f}")
    nuevos = Counter()
    for c in st["comisiones"]:
        nuevos[c["fecha"]] += c["monto"]
    for fecha, total in nuevos.items():
        fila = con.execute("SELECT SUM(monto), COUNT(*) FROM comisiones WHERE cuenta=? AND fecha=?", (cta, fecha)).fetchone()
        if fila[1] and abs(fila[0] - total) > 0.005:
            avisos.append(f"{fecha}: comisiones {total:.2f} difieren de las ya registradas {fila[0]:.2f}")
    return avisos


def importar(con, ruta):
    h = sha(ruta)
    if con.execute("SELECT 1 FROM statements WHERE hash=?", (h,)).fetchone():
        return "YA REGISTRADO", []
    st = leer_statement(ruta)
    avisos, c = verificar(st)
    if avisos or not c:
        return "NO IMPORTADO (no cuadra)", avisos
    cta = st["cuenta"]
    conf = _conflictos(con, cta, st)
    if conf:
        return "NO IMPORTADO (conflicto)", conf
    n = Counter()
    for t in st["trades"]:
        k = (t["fecha"], t["numero"], t["lado"], t["precio"], t["cantidad"])
        n[k] += 1
        con.execute("INSERT OR IGNORE INTO trades VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (cta, *k, n[k], t["mercado"], t["contrato"], h))
    n = Counter()
    for x in st["comisiones"]:
        k = (x["fecha"], x["concepto"])
        n[k] += 1
        con.execute("INSERT OR IGNORE INTO comisiones VALUES (?,?,?,?,?,?)",
                    (cta, x["fecha"], x["concepto"], n[k], x["monto"], h))
    for fecha, pnl in st["pnl_diario"].items():
        con.execute("INSERT OR IGNORE INTO pnl_diario VALUES (?,?,?,?)", (cta, fecha, pnl, h))
    n = Counter()
    for j in st["journal"]:
        k = (j["fecha"], j["descripcion"])
        n[k] += 1
        con.execute("INSERT OR IGNORE INTO journal VALUES (?,?,?,?,?,?)",
                    (cta, j["fecha"], j["descripcion"], n[k], j["monto"], h))
    desde, hasta = (st["periodo"] or [None, None])
    con.execute("INSERT INTO statements VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (h, st["archivo"], st["tipo"], cta, desde, hasta, c["saldo_inicial"],
                 c["saldo_final_statement"], c["pnl"], c["comisiones"], c["pagos"],
                 datetime.now().isoformat(timespec="seconds")))
    con.commit()
    return "NUEVO importado", []


def continuidad(con):
    filas = con.execute("""SELECT archivo, desde, saldo_inicial, saldo_final FROM statements
                           WHERE tipo='mensual' ORDER BY desde""").fetchall()
    for ant, act in zip(filas, filas[1:]):
        dif = round(act[2] - ant[3], 2)
        estado = "OK" if abs(dif) < 0.005 else f"SALTO de {dif:+.2f} (falta un movimiento entre ambos)"
        print(f"   {ant[0]} -> {act[0]}: {estado}")


def main():
    con = conectar()
    archivos = [p for c in CARPETAS if c.exists() for p in sorted(c.glob("*.pdf"))]
    if not archivos:
        print("No hay PDFs en", BASE)
        return
    cuenta = Counter()
    for p in archivos:
        estado, avisos = importar(con, p)
        cuenta[estado.split(" (")[0]] += 1
        print(f"{estado:28} {p.parent.name}\\{p.name}")
        for a in avisos:
            print("      !", a)
    print("\nResumen:", dict(cuenta))
    t = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    r = con.execute("SELECT ROUND(SUM(pnl),2) FROM pnl_diario").fetchone()[0]
    f = con.execute("SELECT ROUND(SUM(monto),2) FROM comisiones").fetchone()[0]
    print(f"Base de datos: {t} operaciones | P&L total {r} | comisiones totales {f}")
    print("Continuidad entre mensuales:")
    continuidad(con)


if __name__ == "__main__":
    main()
