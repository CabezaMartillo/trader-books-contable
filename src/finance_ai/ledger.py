import shutil
from datetime import datetime
from pathlib import Path
import yaml
from beancount import loader

RAIZ = Path(__file__).resolve().parents[2]

def ruta_ledger(nombre):
    s = yaml.safe_load((RAIZ / "config" / "settings.yaml").read_text(encoding="utf-8"))
    return RAIZ / s["ledgers"][nombre]

def cuenta_pago(metodo):
    return "Liabilities:CreditCard:Amex" if "amex" in (metodo or "").lower() else "Assets:Banco"

def _limpio(t):
    return str(t).replace('"', "'")

def construir_asiento(d):
    datetime.strptime(d["fecha"], "%Y-%m-%d")
    total = float(d["total"])
    com = float(d["comision"]) if d.get("comision") else 0.0
    gasto = float(d["subtotal"]) if d.get("subtotal") else total - com
    if abs(gasto + com - total) > 0.01:
        raise ValueError(f"Los montos no cuadran: {gasto} + {com} != {total}")
    lineas = [
        f'{d["fecha"]} * "{_limpio(d["comercio"])}" "{_limpio(d["descripcion"])}"',
        f'  receipt_hash: "{d["hash"]}"',
        f'  {d["categoria"]}  {gasto:.2f} USD',
    ]
    if com:
        lineas.append(f"  Expenses:Business:Fees-Other  {com:.2f} USD")
    lineas.append(f'  {cuenta_pago(d.get("metodo_pago"))}')
    return "\n".join(lineas)

def agregar(nombre, d):
    ruta = ruta_ledger(nombre)
    texto = ruta.read_text(encoding="utf-8")
    if d["hash"] in texto:
        raise ValueError("Recibo duplicado: ya esta en el ledger")
    asiento = construir_asiento(d)
    extra = ""
    for cta in {d["categoria"], "Expenses:Business:Fees-Other", cuenta_pago(d.get("metodo_pago"))}:
        if f"open {cta}" not in texto:
            extra += f"2000-01-01 open {cta} USD\n"
    respaldo = RAIZ / "data" / "backups" / f"{ruta.stem}_{datetime.now():%Y%m%d_%H%M%S}.beancount"
    respaldo.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(ruta, respaldo)
    ruta.write_text(texto.rstrip() + "\n\n" + extra + asiento + "\n", encoding="utf-8")
    _, errores, _ = loader.load_file(str(ruta))
    if errores:
        shutil.copy(respaldo, ruta)
        raise ValueError("Beancount rechazo el asiento: " + "; ".join(e.message for e in errores))