import os, json
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
cliente = OpenAI(base_url=os.getenv("LMSTUDIO_URL", "http://localhost:1234/v1"),
                 api_key="lm-studio", timeout=300)

def extraer_json(texto):
    if "<channel|>" in texto:
        texto = texto.split("<channel|>")[-1]
    dec = json.JSONDecoder()
    validos = []
    for i, ch in enumerate(texto):
        if ch == "{":
            try:
                obj, _ = dec.raw_decode(texto[i:])
                if isinstance(obj, dict) and "total" in obj:
                    validos.append(obj)
            except ValueError:
                pass
    if not validos:
        raise ValueError("El modelo no devolvio un JSON valido:\n" + texto[-500:])
    return validos[-1]

def pedir_json(prompt):
    r = cliente.chat.completions.create(
        model=os.getenv("LMSTUDIO_MODEL", ""),
        messages=[{"role": "user", "content": prompt}],
        temperature=0, max_tokens=3000)
    return extraer_json(r.choices[0].message.content)