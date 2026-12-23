from pathlib import Path
import yaml
from finance_ai.documents.ocr import leer_recibo
from finance_ai.documents.document_hash import hash_archivo
from finance_ai.ai.lmstudio import pedir_json
from finance_ai.ai.prompts import prompt_recibo

RAIZ = Path(__file__).resolve().parents[3]

def cargar_config():
    ruta = RAIZ / "config" / "categories.yaml"
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))

def parsear_recibo(ruta):
    texto = leer_recibo(str(ruta))
    cfg = cargar_config()
    cats = cfg["categorias"]
    datos = pedir_json(prompt_recibo(texto, cats))
    bajo = texto.lower()
    for cuenta, palabras in cfg.get("reglas", {}).items():
        if any(p in bajo for p in palabras):
            datos["categoria"] = cuenta
            break
    if datos.get("categoria") not in cats:
        datos["categoria"] = "Expenses:Otros"
    datos["hash"] = hash_archivo(ruta)
    return datos