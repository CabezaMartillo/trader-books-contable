def prompt_recibo(texto, categorias):
    lista = "\n".join(f"- {k}: {v}" for k, v in categorias.items())
    return f"""Extrae los datos de este recibo. Responde SOLO con JSON valido con estas claves:
fecha (YYYY-MM-DD; los recibos de EE.UU. usan MM/DD/YYYY),
comercio, descripcion (corta), total (numero), subtotal (numero o null),
comision (numero o null), metodo_pago (texto),
categoria (exactamente una de estas cuentas):
{lista}

Recibo:
{texto}"""