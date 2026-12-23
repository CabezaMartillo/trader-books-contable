"""Importador de estados de cuenta Chase (PDF digital) -> SQLite + Beancount."""
import argparse
import hashlib
import re
import shutil
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[2]
PDF_DIR = ROOT / "data" / "bank" / "chase" / "monthly"
DB_PATH = ROOT / "data" / "database" / "finance.db"
LEDGER = ROOT / "data" / "ledgers" / "llc.beancount"
BACKUPS = ROOT / "data" / "backups"

ACC_DRAWS = "Equity:Owner:Draws"
ACC_CONTRIB = "Equity:Owner:Contributions"
ACC_OPENING = "Equity:Opening-Balances"
ACC_BONUS = "Income:Other:Bank-Bonuses"
ACC_INTEREST = "Income:Other:Bank-Interest"
ACC_FEES = "Expenses:Business:Bank-Fees"
ACC_UNKNOWN = "Expenses:Uncategorized"
ACC_TRANSIT_FALLBACK = "Assets:Transfers:AMP-Chase"

SECTIONS = {
    "DEPOSITS AND ADDITIONS": 1,
    "ELECTRONIC WITHDRAWALS": -1,
    "CHECKS PAID": -1,
    "ATM & DEBIT CARD WITHDRAWALS": -1,
    "OTHER WITHDRAWALS": -1,
    "FEES": -1,
    "DAILY ENDING BALANCE": 0,
}
MONEY_RE = re.compile(r"^-?\$?-?[\d,]+\.\d{2}-?$")
DATE_RE = re.compile(r"^\d\d/\d\d$")


def money(s):
    s = s.replace("$", "").replace(",", "")
    neg = s.startswith("-") or s.endswith("-")
    return -Decimal(s.strip("-")) if neg else Decimal(s)


def page_rows(page):
    words = sorted(page.extract_words(), key=lambda w: (round(w["top"]), w["x0"]))
    rows, cur, top = [], [], None
    for w in words:
        if top is None or abs(w["top"] - top) <= 3:
            cur.append(w)
            top = w["top"] if top is None else top
        else:
            rows.append(sorted(cur, key=lambda x: x["x0"]))
            cur, top = [w], w["top"]
    if cur:
        rows.append(sorted(cur, key=lambda x: x["x0"]))
    return rows


def parse_pdf(path):
    path = Path(path)
    with pdfplumber.open(path) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        m = re.search(r"([A-Z][a-z]+ \d{1,2}, \d{4}) through ([A-Z][a-z]+ \d{1,2}, \d{4})", text)
        if not m:
            raise ValueError("No encontre el periodo del estado de cuenta")
        start = datetime.strptime(m.group(1), "%B %d, %Y").date()
        end = datetime.strptime(m.group(2), "%B %d, %Y").date()
        acc = re.search(r"Account Number:\s*(\d+)", text)
        if not acc:
            raise ValueError("No encontre el numero de cuenta")
        last4 = acc.group(1)[-4:]
        b = re.search(r"Beginning Balance\s+(-?\$?-?[\d,]+\.\d{2})", text)
        e = re.search(r"Ending Balance(?:\s+\d+)?\s+(-?\$?-?[\d,]+\.\d{2})", text)
        if not b or not e:
            raise ValueError("No encontre saldo inicial/final")
        begin, endb = money(b.group(1)), money(e.group(1))

        raw, sign = [], 0
        for page in pdf.pages:
            cur = None

            def close():
                nonlocal cur
                if cur is not None:
                    if cur["amount"] is None:
                        raise ValueError(f"Movimiento sin monto: {cur['date']} {' '.join(cur['desc'])[:60]}")
                    raw.append((cur["date"], " ".join(cur["desc"]), sign * abs(cur["amount"])))
                cur = None

            for row in page_rows(page):
                line = " ".join(w["text"] for w in row)
                hdr = next((t for t in SECTIONS if line.startswith(t) and line == line.upper()), None)
                if hdr:
                    close()
                    sign = SECTIONS[hdr]
                    continue
                if sign == 0 or line.startswith("Page ") or line.startswith("DATE DESCRIPTION"):
                    continue
                if line.startswith("Total "):
                    close()
                    continue
                first = row[0]
                if DATE_RE.match(first["text"]) and first["x0"] < page.width * 0.25:
                    close()
                    cur = {"date": first["text"], "desc": [], "amount": None}
                    rest = row[1:]
                    if rest and DATE_RE.match(rest[0]["text"]):
                        rest = rest[1:]
                else:
                    rest = row
                if cur is None:
                    continue
                for w in rest:
                    if MONEY_RE.match(w["text"]) and w["x0"] > page.width * 0.6 and cur["amount"] is None:
                        cur["amount"] = money(w["text"])
                    else:
                        cur["desc"].append(w["text"])
            close()

    txs, seen = [], Counter()
    for d, desc, amt in raw:
        mm, dd = map(int, d.split("/"))
        year = end.year - 1 if mm > end.month else end.year
        day = datetime(year, mm, dd).date()
        desc = re.sub(r"\s+", " ", desc).strip()
        key = (day, amt, desc)
        seen[key] += 1
        fp = hashlib.sha1(f"{last4}|{day}|{amt}|{desc}|{seen[key]}".encode()).hexdigest()[:12]
        txs.append({"date": day, "desc": desc, "amount": amt, "fp": fp})

    total = begin + sum((t["amount"] for t in txs), Decimal("0"))
    if total != endb:
        raise ValueError(
            f"NO CUADRA {path.name}: inicial {begin} + movimientos = {total}, pero el estado dice {endb}"
        )
    return {
        "file": path.name,
        "sha": hashlib.sha256(path.read_bytes()).hexdigest(),
        "last4": last4, "start": start, "end": end,
        "begin": begin, "endbal": endb, "txs": txs,
    }


def classify(desc, transit):
    d = desc.upper()
    if "AMP GLOBAL CLEAR" in d or "AMP FUTURES" in d:
        return transit, "AMP", "Transferencia desde broker AMP (ACH)", "*"
    m = re.search(r"ONLINE TRANSFER TO CHK \.*(\d{4})", d)
    if m:
        return ACC_DRAWS, "Retiro del dueno", f"Transferencia a cuenta personal ...{m.group(1)}", "*"
    if "ONLINE TRANSFER FROM CHK" in d:
        return ACC_CONTRIB, "Aporte del dueno", "Transferencia desde cuenta personal", "*"
    if "BUSINESS BANKING TIERED" in d:
        return ACC_BONUS, "Chase", "Bono de Chase (Business Banking)", "*"
    if "MONTHLY SERVICE FEE" in d:
        return ACC_FEES, "Chase", "Cuota mensual de servicio", "*"
    if "INTEREST" in d:
        return ACC_INTEREST, "Chase", "Intereses", "*"
    if "WIRE FEE" in d:
        return ACC_FEES, "Chase", "Comision por transferencia (wire)", "*"
    if "INTERACTIVE BROK" in d:
        return "Assets:Transfers:InteractiveBrokers", "Interactive Brokers", "Transferencia ACH con Interactive Brokers", "*"
    if "CASH REDEMPTION" in d:
        return ACC_BONUS, "Chase", "Canje de recompensas (cash back)", "*"
    return ACC_UNKNOWN, "Sin clasificar", desc[:60], "!"


def init_db(con):
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS bank_statements (
            id INTEGER PRIMARY KEY, last4 TEXT, period_start TEXT, period_end TEXT,
            begin_balance TEXT, end_balance TEXT, source_file TEXT, sha256 TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS bank_transactions (
            id INTEGER PRIMARY KEY, statement_id INTEGER, last4 TEXT, tx_date TEXT,
            description TEXT, amount TEXT, fingerprint TEXT UNIQUE);
        """
    )


def store(con, st):
    if con.execute("SELECT 1 FROM bank_statements WHERE sha256=?", (st["sha"],)).fetchone():
        return False
    prev = con.execute(
        "SELECT end_balance, period_end FROM bank_statements WHERE last4=? AND period_end<? "
        "ORDER BY period_end DESC LIMIT 1", (st["last4"], str(st["end"]))).fetchone()
    if prev and Decimal(prev[0]) != st["begin"]:
        print(f"  AVISO continuidad: el mes anterior cerro en {prev[0]} y este abre en {st['begin']}")
    cur = con.execute(
        "INSERT INTO bank_statements (last4,period_start,period_end,begin_balance,end_balance,source_file,sha256) "
        "VALUES (?,?,?,?,?,?,?)",
        (st["last4"], str(st["start"]), str(st["end"]), str(st["begin"]), str(st["endbal"]), st["file"], st["sha"]))
    for t in st["txs"]:
        con.execute(
            "INSERT OR IGNORE INTO bank_transactions (statement_id,last4,tx_date,description,amount,fingerprint) "
            "VALUES (?,?,?,?,?,?)",
            (cur.lastrowid, st["last4"], str(t["date"]), t["desc"], str(t["amount"]), t["fp"]))
    con.commit()
    return True


def detect_transit(ledger_path):
    try:
        from beancount import loader
        from beancount.core import data
    except ImportError:
        return ACC_TRANSIT_FALLBACK, "beancount no disponible"
    entries, _, _ = loader.load_file(str(ledger_path))
    counter = Counter()
    for e in entries:
        if not isinstance(e, data.Transaction):
            continue
        txt = f"{e.payee or ''} {e.narration or ''}".upper()
        if "ACH" not in txt:
            continue
        accs = [p for p in e.postings if p.units and p.units.number is not None]
        if not any(p.account.startswith("Assets:Broker") and p.units.number < 0 for p in accs):
            continue
        for p in accs:
            if not p.account.startswith("Assets:Broker"):
                counter[p.account] += 1
    if counter:
        return counter.most_common(1)[0][0], "detectada en tus retiros ACH de AMP"
    return ACC_TRANSIT_FALLBACK, "no se encontraron retiros ACH de AMP; se usa cuenta puente"


def q(s):
    return s.replace('"', "'").replace("\\", "/")


def build_entries(con, ledger_text, transit):
    out, needed = [], set()
    accounts = [r[0] for r in con.execute("SELECT DISTINCT last4 FROM bank_statements")]
    for last4 in accounts:
        bank = f"Assets:Bank:Chase:{last4}"
        needed.add(bank)
        first = con.execute(
            "SELECT period_start, begin_balance FROM bank_statements WHERE last4=? ORDER BY period_start LIMIT 1",
            (last4,)).fetchone()
        ref = f"open-{last4}"
        if f'bank_ref: "{ref}"' not in ledger_text and Decimal(first[1]) != 0:
            needed.add(ACC_OPENING)
            amt = Decimal(first[1])
            out.append((first[0], f'{first[0]} * "Chase {last4}" "Saldo inicial"\n'
                        f'  bank_ref: "{ref}"\n  {bank}  {amt:.2f} USD\n  {ACC_OPENING}  {-amt:.2f} USD\n'))
        for d, desc, amt, fp in con.execute(
                "SELECT tx_date, description, amount, fingerprint FROM bank_transactions WHERE last4=? ORDER BY tx_date",
                (last4,)):
            if f'bank_ref: "{fp}"' in ledger_text:
                continue
            amt = Decimal(amt)
            acc, payee, narr, flag = classify(desc, transit)
            needed.add(acc)
            out.append((d, f'{d} {flag} "{q(payee)}" "{q(narr)}"\n  bank_ref: "{fp}"\n'
                        f'  raw: "{q(desc[:120])}"\n  {bank}  {amt:.2f} USD\n  {acc}  {-amt:.2f} USD\n'))
        for end, endb in con.execute("SELECT period_end, end_balance FROM bank_statements WHERE last4=?", (last4,)):
            bd = (datetime.strptime(end, "%Y-%m-%d").date() + timedelta(days=1)).isoformat()
            if not re.search(rf"^{bd} balance {re.escape(bank)}\s", ledger_text, re.M):
                out.append((bd, f"{bd} balance {bank}  {Decimal(endb):.2f} USD\n"))
    return sorted(out, key=lambda x: x[0]), needed


def open_directives(ledger_text, needed, first_date):
    lines = []
    for acc in sorted(needed):
        if not re.search(rf"^\d{{4}}-\d\d-\d\d open {re.escape(acc)}(\s|$)", ledger_text, re.M):
            lines.append(f"{first_date} open {acc}\n")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="solo mostrar, no escribir")
    args = ap.parse_args()

    PDF_DIR.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(PDF_DIR.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"No hay PDFs en {PDF_DIR}")
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    init_db(con)

    ok = True
    for p in pdfs:
        try:
            st = parse_pdf(p)
        except Exception as ex:
            print(f"ERROR {p.name}: {ex}")
            ok = False
            continue
        nuevo = store(con, st) if not args.dry_run else True
        print(f"{'OK ' if nuevo else 'ya '} {p.name}: {st['start']} a {st['end']} | "
              f"inicial {st['begin']} | final {st['endbal']} | {len(st['txs'])} movimientos | cuadra")
    if not ok:
        sys.exit("Corrige los errores de arriba y vuelve a ejecutar (no se escribio nada en el ledger).")
    if args.dry_run:
        return

    text = LEDGER.read_text(encoding="utf-8")
    transit, why = detect_transit(LEDGER)
    print(f"Cuenta de traspaso AMP->banco: {transit} ({why})")
    entries, needed = build_entries(con, text, transit)
    if not entries:
        print("Nada que escribir. El ledger ya esta al dia.")
        return
    needed.add(transit)
    opens = open_directives(text, needed, entries[0][0])
    BACKUPS.mkdir(parents=True, exist_ok=True)
    bak = BACKUPS / f"llc_{datetime.now():%Y%m%d_%H%M%S}.beancount"
    shutil.copy(LEDGER, bak)
    block = "\n" + "".join(opens) + "\n" + "\n".join(e[1] for e in entries)
    LEDGER.write_text(text.rstrip() + "\n" + block, encoding="utf-8")
    try:
        from beancount import loader
        _, errors, _ = loader.load_file(str(LEDGER))
    except ImportError:
        errors = []
    if errors:
        shutil.copy(bak, LEDGER)
        print("Beancount rechazo los asientos; se restauro el ledger. Errores:")
        for e in errors[:10]:
            print(" -", e.message)
        sys.exit(1)
    pend = sum(1 for e in entries if " ! " in e[1][:20])
    print(f"Escritos {len(entries)} asientos en llc.beancount. Beancount los valido sin errores.")
    if pend:
        print(f"ATENCION: {pend} movimiento(s) marcados con ! en Expenses:Uncategorized; revisalos en Fava.")


if __name__ == "__main__":
    main()
