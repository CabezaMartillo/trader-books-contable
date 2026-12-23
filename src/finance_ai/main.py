import argparse, shutil
from pathlib import Path
from finance_ai.documents.receipt_parser import parsear_recibo
from finance_ai.ledger import construir_asiento, agregar

RAIZ = Path(__file__).resolve().parents[2]
INBOX = RAIZ / "data" / "receipts" / "inbox"
APPROVED = RAIZ / "data" / "receipts" / "approved"
REJECTED = RAIZ / "data" / "receipts" / "rejected"

def mover(p, destino):
    destino.mkdir(parents=True, exist_ok=True)
    shutil.move(str(p), str(destino / p.name))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default="llc", choices=["llc", "personal"])
    args = ap.parse_args()
    archivos = [p for p in INBOX.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg"}]
    if not archivos:
        print("No hay recibos en", INBOX)
        return
    for p in archivos:
        print(f"\n=== {p.name} ===")
        try:
            d = parsear_recibo(p)
            print(construir_asiento(d))
        except Exception as e:
            print("Error procesando:", e)
            continue
        r = input("Aprobar? [s = guardar / n = rechazar / Enter = saltar]: ").strip().lower()
        if r == "s":
            try:
                agregar(args.ledger, d)
                mover(p, APPROVED)
                print("Guardado en el ledger", args.ledger)
            except ValueError as e:
                print("No se guardo:", e)
        elif r == "n":
            mover(p, REJECTED)
            print("Rechazado")

if __name__ == "__main__":
    main()