import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

def cuenta_amp():
    valor = os.getenv("CUENTA_AMP", "").strip()
    if not valor or set(valor) == {"0"}:
        raise SystemExit("Falta CUENTA_AMP. Copia .env.example como .env y escribe tu numero de cuenta AMP.")
    return valor