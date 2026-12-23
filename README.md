# trader-books-contable

Contabilidad local para un trader con una LLC. Importa los statements de AMP (futuros) y Chase (banco), genera un ledger de Beancount y valida que los saldos cuadren.

Todo corre en tu computadora. Tus PDFs, la base de datos y los ledgers nunca salen de ella.

## Requisitos

- Python 3.11 o superior (probado con 3.12)
- Tesseract OCR (opcional, para leer recibos)
- LM Studio (opcional, para clasificar con IA local)

## Instalación (Windows)

```powershell
git clone https://github.com/CabezaMartillo/trader-books-contable.git
cd trader-books-contable
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Edita `.env` y pon tu número de cuenta AMP en `CUENTA_AMP`, además de la ruta de Tesseract y el modelo de LM Studio si los usas.

## Datos

La carpeta `data\` ya viene con su estructura de subcarpetas vacía. Copia tus PDFs en las carpetas `monthly` que correspondan. Los archivos de `data\` (PDFs, base de datos y ledgers) y el archivo `.env` están en `.gitignore`, así que nunca se suben al repositorio.

## Uso

Ejecuta `actualizar.bat`. Al final aparecen los chequeos: todos deben decir `OK`. Compara también los saldos de Chase y AMP con tus statements.

### Paquete para el contador

Genera un resumen del año para entregar al contador:

    python scripts\paquete_contador.py 2026

Cambia `2026` por el año que necesites. Incluye los saldos de Chase y AMP al 31 de diciembre, para compararlos con los statements.

## Otro negocio

Clona el proyecto en una carpeta nueva, con su propio `.venv` y su propia carpeta `data` vacía, para que cada negocio tenga su base y su ledger separados. Los lectores de PDF actuales son específicos de AMP y Chase, así que otros bancos o brokers requieren adaptarlos.