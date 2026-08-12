# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl==3.1.5", "duckdb==2.0.0"]
# ///
# Run: python code/prepare_sources.py path/to/online_retail_ii.zip
"""Preserve workbook rows and create reproducible platform input files."""
from pathlib import Path
import csv
import hashlib
import json
import sys
import zipfile
from datetime import datetime
from openpyxl import load_workbook
import duckdb

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
DATA.mkdir(exist_ok=True)
archive = Path(sys.argv[1])
with zipfile.ZipFile(archive) as z:
    member = next(n for n in z.namelist() if n.endswith('.xlsx'))
    with z.open(member) as source, (DATA / 'source.xlsx').open('wb') as dest:
        import shutil
        shutil.copyfileobj(source, dest)
book = load_workbook(DATA / 'source.xlsx', read_only=True, data_only=True)
counts = {}
with (DATA / 'source_rows.csv').open('w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    writer.writerow(['LineID','SourceSheet','SourceRow','Invoice','StockCode','SourceDescription','Quantity','Price','InvoiceDate','CustomerID','Country'])
    index = 0
    for sheet in book:
        count = 0
        for row_number, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), 2):
            invoice, stock, description, quantity, date, price, customer, country = row[:8]
            if invoice is None:
                raise ValueError(f'Missing invoice at {sheet.title}:{row_number}')  # noqa: GENERIC_ERR_OK - source location is included for this one-shot import
            index += 1
            count += 1
            writer.writerow([index,sheet.title,row_number,str(invoice),str(stock),description,quantity,str(price),date.isoformat(sep=' '),'' if customer is None else str(int(customer)),country])
        counts[sheet.title] = count
book.close()
with duckdb.connect() as con:
    con.execute('CREATE TABLE raw AS SELECT * FROM read_csv(?, all_varchar=true)', [str(DATA/'source_rows.csv')])
    # An invoice can contain source inconsistencies: retain each distinct header tuple.
    con.execute('''CREATE TABLE headers AS SELECT row_number() OVER (ORDER BY Invoice,InvoiceDate,CustomerID,Country) AS HeaderID,* FROM (SELECT DISTINCT Invoice,InvoiceDate,CustomerID,Country FROM raw)''')
    # Choose the most frequent nonblank description per code, with deterministic tie break.
    con.execute('''CREATE TABLE products AS SELECT StockCode,SourceDescription AS CatalogDescription FROM (SELECT StockCode,SourceDescription,count(*) n,row_number() OVER(PARTITION BY StockCode ORDER BY count(*) DESC,SourceDescription) rn FROM raw WHERE trim(coalesce(SourceDescription,''))<>'' GROUP BY 1,2) WHERE rn=1''')
    con.execute('''CREATE TABLE lines AS SELECT r.LineID,r.SourceSheet,r.SourceRow,h.HeaderID,r.Invoice,r.StockCode,r.SourceDescription,r.Quantity,r.Price FROM raw r JOIN headers h ON r.Invoice=h.Invoice AND r.InvoiceDate=h.InvoiceDate AND r.CustomerID IS NOT DISTINCT FROM h.CustomerID AND r.Country IS NOT DISTINCT FROM h.Country''')
    for name in ['products','headers','lines']:
        key = {'products':'StockCode','headers':'HeaderID','lines':'CAST(LineID AS BIGINT)'}[name]
        con.execute(f"COPY (SELECT * FROM {name} ORDER BY {key}) TO '{DATA/name}.csv' (HEADER, FORMAT CSV)")
    with (DATA/'headers.jsonl').open('w') as f:
        for h in con.execute('SELECT * FROM headers ORDER BY HeaderID').fetchall():
            f.write(json.dumps(dict(zip(['HeaderID','Invoice','InvoiceDate','CustomerID','Country'],h)))+'\n')
    profile = {'source_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'source_url':'https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip','doi':'10.24432/C5CG6D','license':'CC BY 4.0','sheet_rows':counts,'raw_rows':index,'headers':con.execute('SELECT count(*) FROM headers').fetchone()[0],'products':con.execute('SELECT count(*) FROM products').fetchone()[0],'header_conflict_invoices':con.execute('SELECT count(*) FROM (SELECT Invoice FROM headers GROUP BY Invoice HAVING count(*)>1)').fetchone()[0]}
    assert con.execute('SELECT count(*) FROM lines').fetchone()[0] == index
(ROOT/'results/source_profile.json').write_text(json.dumps(profile,indent=2))
print(json.dumps(profile,indent=2))
