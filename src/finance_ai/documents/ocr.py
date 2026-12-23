import os
import pytesseract
from dotenv import load_dotenv

load_dotenv()
pytesseract.pytesseract.tesseract_cmd = os.getenv(
    "TESSERACT_CMD", r"C:\Program Files\Tesseract-OCR\tesseract.exe")

def leer_recibo(ruta: str) -> str:
    return pytesseract.image_to_string(ruta, lang="spa+eng", config="--psm 6")