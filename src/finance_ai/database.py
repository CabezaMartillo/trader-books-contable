import sqlite3
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DB = RAIZ / "data" / "database" / "finance.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS statements (
  hash TEXT PRIMARY KEY, archivo TEXT, tipo TEXT, cuenta TEXT,
  desde TEXT, hasta TEXT, saldo_inicial REAL, saldo_final REAL,
  pnl REAL, comisiones REAL, pagos REAL, importado_en TEXT);
CREATE TABLE IF NOT EXISTS trades (
  cuenta TEXT, fecha TEXT, numero TEXT, lado TEXT, precio REAL, cantidad INTEGER, n INTEGER,
  mercado TEXT, contrato TEXT, statement_hash TEXT,
  PRIMARY KEY (cuenta, fecha, numero, lado, precio, cantidad, n));
CREATE TABLE IF NOT EXISTS comisiones (
  cuenta TEXT, fecha TEXT, concepto TEXT, n INTEGER, monto REAL, statement_hash TEXT,
  PRIMARY KEY (cuenta, fecha, concepto, n));
CREATE TABLE IF NOT EXISTS pnl_diario (
  cuenta TEXT, fecha TEXT, pnl REAL, statement_hash TEXT,
  PRIMARY KEY (cuenta, fecha));
CREATE TABLE IF NOT EXISTS journal (
  cuenta TEXT, fecha TEXT, descripcion TEXT, n INTEGER, monto REAL, statement_hash TEXT,
  PRIMARY KEY (cuenta, fecha, descripcion, n));
"""


def conectar():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(ESQUEMA)
    return con
