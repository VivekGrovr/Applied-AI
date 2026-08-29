# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb==2.0.0"]
# ///
# How to run: uv run code/verify_outputs.py (after both local analysis and Spark)
"""Check every output row against the raw source and independent SQL execution."""
from pathlib import Path
from typing import Final
from decimal import Decimal
import csv
import json
import duckdb
ROOT: Final = Path(__file__).resolve().parents[1]
with duckdb.connect() as con:
    con.execute('CREATE TABLE reference AS SELECT * FROM read_parquet(?)',[str(ROOT/'data/final_output.parquet')])
    con.execute('CREATE TABLE actual AS SELECT * FROM read_parquet(?)',[str(ROOT/'data/spark_output/*.parquet')])
    mismatch=con.execute('''SELECT count(*) FROM ((SELECT * FROM reference EXCEPT ALL SELECT * FROM actual)
          UNION ALL (SELECT * FROM actual EXCEPT ALL SELECT * FROM reference))''').fetchone()[0]
    assert mismatch==0, f'Spark/reference disagree on {mismatch} rows'
    con.execute('CREATE TABLE raw AS SELECT * FROM read_csv(?,all_varchar=true)',[str(ROOT/'data/source_rows.csv')])
    source_mismatch=con.execute('''SELECT count(*) FROM raw r FULL JOIN actual a ON CAST(r.LineID AS BIGINT)=a.LineID
       WHERE r.LineID IS NULL OR a.LineID IS NULL OR r.Invoice IS DISTINCT FROM a.Invoice
       OR r.SourceSheet IS DISTINCT FROM a.SourceSheet
       OR CAST(r.SourceRow AS BIGINT) IS DISTINCT FROM a.SourceRow
       OR r.StockCode IS DISTINCT FROM a.StockCode OR r.SourceDescription IS DISTINCT FROM a.SourceDescription
       OR r.CustomerID IS DISTINCT FROM a.CustomerID OR r.Country IS DISTINCT FROM a.Country
       OR CAST(r.InvoiceDate AS TIMESTAMP) IS DISTINCT FROM a.InvoiceDate
       OR CAST(r.Quantity AS BIGINT) IS DISTINCT FROM a.Quantity
       OR CAST(r.Price AS DECIMAL(18,4)) IS DISTINCT FROM a.Price''').fetchone()[0]
    assert source_mismatch==0, f'{source_mismatch} source rows were altered'
    raw_sum=Decimal('0')
    with (ROOT/'data/source_rows.csv').open(newline='') as source:
        for row in csv.DictReader(source):
            price=Decimal(row['Price']);quantity=Decimal(row['Quantity'])
            assert price==price.quantize(Decimal('.0001')), 'More than four decimal places in source price'
            raw_sum+=price*quantity
    output_sum=con.execute('SELECT sum(RawLineValue) FROM actual').fetchone()[0]
    assert output_sum==raw_sum, 'Independent Decimal sum differs'
    # Adversarial mini-table exercises sign, price and non-merchandise exceptions.
    con.execute('''CREATE TABLE integrated AS SELECT * FROM (VALUES
        ('1','SKU',2,CAST(3 AS DECIMAL(18,4))),('C1','SKU',-2,3),
        ('2','SKU',2,-3),('C2','SKU',2,3),('3','SKU',-2,3),
        ('4','AMAZONFEE',2,3),('5','SKU',2,0)) t(Invoice,StockCode,Quantity,Price)''')
    fixture=con.execute((ROOT/'code/classify.sql').read_text()).fetchall()
    labels=[col[0] for col in con.description]
    rows=[dict(zip(labels,row)) for row in fixture]
    assert [row['MerchandiseNet'] for row in rows]==[6,-6,0,0,-6,0,0]
    assert rows[2]['LineStatus']=='Negative price'
    assert rows[3]['LineStatus']=='Cancellation sign exception'
    evidence={'spark_vs_reference_differing_rows':mismatch,'source_fields_differing_rows':source_mismatch,
        'independent_decimal_signed_total_gbp':str(raw_sum),'classification_edge_cases_passed':len(rows),
        'checks':'PASS','scope':'Full source and Spark outputs; source mode is recorded in spark_validation.json.'}
    (ROOT/'results/independent_validation.json').write_text(json.dumps(evidence,indent=2))
    print(json.dumps(evidence,indent=2))
