"""Lector de statements PDF de AMP (diario y mensual). Sin IA: solo reglas exactas."""
import re, sys, json
from pathlib import Path
from collections import defaultdict
import pdfplumber

FECHA = re.compile(r"^\d{2}-[A-Z]{3}-\d{2}$")
MESES = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}
SIN_ESP = lambda s: re.sub(r"\s+", "", s).upper()


def iso(f):
    d, m, a = f.split("-")
    return f"20{a}-{MESES[m]:02d}-{int(d):02d}"


def num(s):
    return float(s.replace(",", ""))


def firmado(monto, dc):
    return monto if dc == "CR" else -monto


def _lineas(pdf):
    for pg in pdf.pages:
        ws = sorted(pg.extract_words(), key=lambda w: (round(w["top"]), w["x0"]))
        fila, ref = [], None
        for w in ws:
            if ref is None or abs(w["top"] - ref) <= 2.5:
                fila.append(w)
                ref = w["top"] if ref is None else ref
            else:
                yield pg.page_number, sorted(fila, key=lambda x: x["x0"])
                fila, ref = [w], w["top"]
        if fila:
            yield pg.page_number, sorted(fila, key=lambda x: x["x0"])


def leer_statement(ruta):
    ruta = Path(ruta)
    st = {"archivo": ruta.name, "tipo": None, "cuenta": None, "periodo": None,
          "trades": [], "comisiones": [], "pnl_diario": {}, "journal": [], "resumen": {}}
    seccion, fecha_act, hdr = None, None, None
    with pdfplumber.open(ruta) as pdf:
        texto = " ".join(" ".join(w["text"] for w in l) for _, l in _lineas(pdf))
        st["tipo"] = "diario" if "DAILY STATEMENT" in texto else "mensual" if "MONTHLY STATEMENT" in texto else "?"
        m = re.search(r"FROM(\d{2}-[A-Z]{3}-\d{2})TO(\d{2}-[A-Z]{3}-\d{2})", SIN_ESP(texto))
        if m:
            st["periodo"] = [iso(m.group(1)), iso(m.group(2))]
        for pag, l in _lineas(pdf):
            t = [w["text"] for w in l]
            plano = SIN_ESP("".join(t))
            if st["cuenta"] is None and pag == 1:
                for w in l:
                    if re.fullmatch(r"\d{6}", w["text"]) and w["top"] < 150:
                        st["cuenta"] = w["text"]
                if st["tipo"] == "diario" and st["periodo"] is None:
                    for w in l:
                        if FECHA.match(w["text"]) and w["top"] < 150:
                            st["periodo"] = [iso(w["text"])] * 2
            if plano.startswith("TRADESCONFIRMATIONS") or plano.startswith("TRADECONFIRMATIONS"):
                seccion = "trades"
            elif plano.startswith("PURCHASE&SALE"):
                seccion = "ps"
            elif plano.startswith("JOURNALENTRIES") and "ASOF" in plano:
                seccion = "journal"
            elif plano.startswith("ACCOUNTSUMMARY"):
                seccion = "resumen"
            m = re.search(r"AS OF (\d{2}-[A-Z]{3}-\d{2})", " ".join(t))
            if m and seccion in ("trades", "ps"):
                fecha_act = iso(m.group(1))
            if "BUY" in t and "SELL" in t:
                hdr = {k: next(w["x1"] for w in l if w["text"] == k) for k in ("BUY", "SELL")}
                continue
            if seccion in ("trades", "ps") and len(t) > 5 and FECHA.match(t[0]) and t[1].isdigit():
                fecha_act = iso(t[0])
                if seccion == "trades":
                    i = len(t) - 1 - t[::-1].index("USD")
                    q = l[3]
                    lado = min(hdr, key=lambda k: abs(q["x1"] - hdr[k]))
                    st["trades"].append({"fecha": fecha_act, "numero": t[1], "mercado": t[2],
                                         "lado": "COMPRA" if lado == "BUY" else "VENTA",
                                         "cantidad": int(t[3]), "contrato": " ".join(t[4:i - 1]),
                                         "precio": num(t[i - 1])})
                continue
            if seccion == "trades" and "USD" in t and t[-1] in ("DR", "CR") and t[0] != "TOTAL":
                i = t.index("USD")
                st["comisiones"].append({"fecha": fecha_act, "concepto": " ".join(t[:i]),
                                         "monto": num(t[i + 1]) * (1 if t[-1] == "DR" else -1)})
            elif seccion == "ps" and t[0] == "TOTAL" and "P&S" in t:
                i = t.index("USD")
                st["pnl_diario"][fecha_act] = firmado(num(t[i + 1]), t[i + 2])
            elif seccion == "journal" and len(t) > 6 and FECHA.match(t[0]) and FECHA.match(t[1]):
                i = t.index("USD")
                st["journal"].append({"fecha": iso(t[0]), "tipo": t[2],
                                      "descripcion": " ".join(t[3:i - 1]),
                                      "monto": firmado(num(t[i + 1]), t[i + 2])})
            elif seccion == "resumen" and t[-1] in ("CR", "DR"):
                idx = next((k for k, x in enumerate(t) if re.fullmatch(r"-?[\d,]+\.\d{2}", x)), None)
                if idx:
                    etiqueta = " ".join(t[:idx])
                    st["resumen"].setdefault(etiqueta, firmado(num(t[idx]), t[idx + 1]))
    return st


def verificar(st):
    r, avisos = st["resumen"], []
    pnl = round(sum(st["pnl_diario"].values()), 2)
    fees = round(sum(c["monto"] for c in st["comisiones"]), 2)
    pagos = round(sum(j["monto"] for j in st["journal"]), 2)
    ini = r.get("ACCOUNT CASH BALANCE")
    fin = r.get("NEW CASH BALANCE")
    if ini is None or fin is None:
        return ["No se encontro saldo inicial/final"], {}
    esperado = round(ini + pnl - fees + pagos, 2)
    if abs(esperado - fin) > 0.005:
        avisos.append(f"NO CUADRA: calculado {esperado:.2f} vs statement {fin:.2f}")
    if "REALIZED PROFIT/LOSS" in r and abs(r["REALIZED PROFIT/LOSS"] - pnl) > 0.005:
        avisos.append(f"P&L leido {pnl:.2f} vs resumen {r['REALIZED PROFIT/LOSS']:.2f}")
    if "TOTAL COMMISSION & FEES" in r and abs(-r["TOTAL COMMISSION & FEES"] - fees) > 0.005:
        avisos.append(f"Comisiones leidas {fees:.2f} vs resumen {-r['TOTAL COMMISSION & FEES']:.2f}")
    return avisos, {"saldo_inicial": ini, "pnl": pnl, "comisiones": fees, "pagos": pagos,
                    "saldo_final_calculado": esperado, "saldo_final_statement": fin}


def _expandir(args):
    import glob
    rutas = []
    for a in args:
        if Path(a).is_dir():
            rutas += sorted(glob.glob(str(Path(a) / "*.pdf")))
        elif any(c in a for c in "*?"):
            rutas += sorted(glob.glob(a))
        else:
            rutas.append(a)
    return rutas


if __name__ == "__main__":
    for ruta in _expandir(sys.argv[1:]):
        st = leer_statement(ruta)
        avisos, cuadre = verificar(st)
        print(f"\n== {st['archivo']} | {st['tipo']} | cuenta {st['cuenta']} | {st['periodo']}")
        print(f"   operaciones: {len(st['trades'])} | dias con P&L: {len(st['pnl_diario'])} | movimientos journal: {len(st['journal'])}")
        print("   ", json.dumps(cuadre))
        print("   ", "OK: cuadra al centavo" if not avisos else avisos)
