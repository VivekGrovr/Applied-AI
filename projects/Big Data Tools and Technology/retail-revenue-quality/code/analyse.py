# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb==2.0.0", "matplotlib==3.11.2"]
# ///
# How to run: uv run code/analyse.py
"""Recompute auditable results; use Spark export when available, explicit local joins otherwise."""
from pathlib import Path
from typing import Final
import json
import os
from datetime import datetime, timezone
import duckdb
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT: Final = Path(__file__).resolve().parents[1]
DATA: Final = ROOT/'data'
OUT: Final = ROOT/'results'
OUT.mkdir(exist_ok=True)
MODE: Final = os.environ.get('ANALYSIS_INPUT','local')
with duckdb.connect() as con:
    if MODE not in {'local','spark'}:
        raise RuntimeError('ANALYSIS_INPUT must be local or spark')  # noqa: GENERIC_ERR_OK - explicit script configuration error
    if MODE == 'spark':
        con.execute('CREATE TABLE final AS SELECT * FROM read_parquet(?)',[str(DATA/'spark_output/*.parquet')])
    else:
        for name in ['lines','headers','products']:
            con.execute(f'CREATE TABLE {name} AS SELECT * FROM read_csv(?,all_varchar=true)',[str(DATA/f'{name}.csv')])
        con.execute('''CREATE TABLE integrated AS SELECT CAST(l.LineID AS BIGINT) LineID,l.SourceSheet,CAST(l.SourceRow AS BIGINT) SourceRow,
            CAST(l.HeaderID AS BIGINT) HeaderID,l.Invoice,l.StockCode,l.SourceDescription,p.CatalogDescription,
            CAST(l.Quantity AS BIGINT) Quantity,CAST(l.Price AS DECIMAL(18,4)) Price,
            CAST(h.InvoiceDate AS TIMESTAMP) InvoiceDate,h.CustomerID,h.Country
            FROM lines l JOIN headers h ON l.HeaderID=h.HeaderID LEFT JOIN products p ON l.StockCode=p.StockCode''')
        con.execute('CREATE TABLE final AS '+(ROOT/'code/classify.sql').read_text())
        con.execute(f"COPY final TO '{DATA/'final_output.parquet'}' (FORMAT PARQUET)")
    def export(name: str, query: str) -> None:
        """Write a stable, inspectable CSV result table."""
        con.execute(f"COPY ({query}) TO '{OUT/name}.csv' (HEADER,FORMAT CSV)")
    export('classification_audit', '''SELECT LineClass,LineStatus,count(*) Rows,
           sum(RawLineValue) SignedValueGBP FROM final GROUP BY 1,2 ORDER BY 1,2''')
    export('sku_rankings', '''WITH totals AS (
        SELECT StockCode,max(CatalogDescription) Description,sum(MerchandiseGross) GrossGBP,
         sum(MerchandiseCancellation) CancellationGBP,sum(MerchandiseOtherNegative) OtherNegativeGBP,
         sum(MerchandiseNet) NetGBP FROM final WHERE LineClass='Assumed merchandise' GROUP BY 1
         HAVING sum(MerchandiseGross)>0 OR sum(MerchandiseCancellation)>0
       ), ranked AS (SELECT *,row_number() OVER(ORDER BY GrossGBP DESC,StockCode) GrossRank,
         row_number() OVER(ORDER BY NetGBP DESC,StockCode) NetRank FROM totals)
       SELECT *,NetRank-GrossRank AS PositionsLost,100*CancellationGBP/nullif(GrossGBP,0) CancellationToGrossPct
       FROM ranked ORDER BY GrossRank''')
    export('monthly_merchandise', '''SELECT strftime(InvoiceDate,'%Y-%m') AS MonthLabel,
         min(CAST(InvoiceDate AS DATE)) FirstObserved,max(CAST(InvoiceDate AS DATE)) LastObserved,
         sum(MerchandiseGross) GrossGBP,sum(MerchandiseCancellation) CancellationGBP,
         sum(MerchandiseNet) NetGBP FROM final GROUP BY 1 ORDER BY 1''')
    con.execute('''CREATE TABLE purchases AS SELECT CustomerID,Invoice,min(InvoiceDate) PurchaseDate,sum(MerchandiseGross) GrossGBP
         FROM final WHERE CustomerID IS NOT NULL AND MerchandiseGross>0 GROUP BY 1,2''')
    con.execute('''CREATE TABLE customer_summary AS SELECT CustomerID,count(*) PurchaseInvoices,sum(GrossGBP) GrossGBP,
         min(PurchaseDate) FirstObservedPurchase,max(PurchaseDate) LastObservedPurchase FROM purchases GROUP BY 1''')
    export('customer_frequency', '''SELECT CASE WHEN PurchaseInvoices>1 THEN 'Multiple observed purchase invoices' ELSE 'One observed purchase invoice' END CustomerGroup,
         count(*) Customers,sum(PurchaseInvoices) Invoices,sum(GrossGBP) GrossGBP FROM customer_summary GROUP BY 1''')
    export('purchase_sequence', '''SELECT CASE WHEN seq=1 THEN 'First observed invoice' ELSE 'Subsequent observed invoice' END PurchaseStage,
         count(*) Invoices,sum(GrossGBP) GrossGBP FROM (SELECT *,row_number() OVER(PARTITION BY CustomerID ORDER BY PurchaseDate,Invoice) seq FROM purchases) GROUP BY 1''')
    export('bulk_cancellation_evidence', """SELECT Invoice,InvoiceDate,StockCode,Quantity,Price,RawLineValue,LineStatus FROM final WHERE StockCode='23843' ORDER BY InvoiceDate,LineID""")
    result = con.execute('''SELECT count(*) rows,count(DISTINCT LineID) unique_lines,count(DISTINCT Invoice) invoices,
        count(DISTINCT StockCode) stock_codes,count(*) FILTER(WHERE CustomerID IS NULL) missing_customer_rows,
        count(*) FILTER(WHERE SourceDescription IS NULL) missing_source_description_rows,
        count(*) FILTER(WHERE CatalogDescription IS NULL) missing_catalog_description_rows,
        sum(MerchandiseGross) merchandise_gross_gbp,sum(MerchandiseCancellation) merchandise_cancellation_gbp,
        sum(MerchandiseOtherNegative) other_negative_merchandise_gbp,sum(MerchandiseNet) merchandise_net_gbp,
        sum(RawLineValue) raw_signed_value_gbp,sum(ExcludedSignedValue) excluded_signed_value_gbp,
        count(*) FILTER(WHERE Price<0) negative_price_rows,
        min(InvoiceDate) first_observation,max(InvoiceDate) last_observation FROM final''')
    metrics=dict(zip([c[0] for c in result.description], result.fetchone()))
    metrics['execution_utc']=datetime.now(timezone.utc).isoformat()
    metrics['input_mode']=MODE
    metrics['customers']=con.execute('SELECT count(*) FROM customer_summary').fetchone()[0]
    metrics['repeat_customers']=con.execute('SELECT count(*) FROM customer_summary WHERE PurchaseInvoices>1').fetchone()[0]
    assert metrics['rows']==metrics['unique_lines']==1067371, 'Lost or duplicated source lines'
    assert metrics['merchandise_gross_gbp']-metrics['merchandise_cancellation_gbp']-metrics['other_negative_merchandise_gbp']==metrics['merchandise_net_gbp']
    assert metrics['merchandise_net_gbp']+metrics['excluded_signed_value_gbp']==metrics['raw_signed_value_gbp']
    (OUT/'metrics.json').write_text(json.dumps(metrics,indent=2,default=str))
    plt.rcParams.update({'font.family':'DejaVu Sans','axes.spines.top':False,'axes.spines.right':False,'figure.dpi':160})
    ranks=con.execute('SELECT StockCode,GrossGBP,NetGBP FROM read_csv(?) ORDER BY GrossRank LIMIT 10',[str(OUT/'sku_rankings.csv')]).fetchall()
    fig,ax=plt.subplots(figsize=(10,5.5),layout='constrained')
    y=list(range(len(ranks)))
    ax.barh([i-.18 for i in y],[float(r[1])/1000 for r in ranks],height=.35,label='Gross positive merchandise',color='#95A8B8')
    ax.barh([i+.18 for i in y],[float(r[2])/1000 for r in ranks],height=.35,label='Net merchandise',color='#007F7B')
    ax.set_yticks(y,[r[0] for r in ranks]);ax.invert_yaxis();ax.set_xlabel('GBP thousands');ax.set_ylabel('Stock code');ax.set_title('Gross sales can overstate product performance');ax.legend(loc='lower right',frameon=False)
    fig.savefig(OUT/'product_rankings.png');plt.close(fig)
    monthly=con.execute('SELECT MonthLabel,GrossGBP,CancellationGBP FROM read_csv(?) ORDER BY MonthLabel',[str(OUT/'monthly_merchandise.csv')]).fetchall()
    fig,ax=plt.subplots(figsize=(10,4.5),layout='constrained')
    ax.plot([r[0] for r in monthly],[100*float(r[2])/float(r[1]) for r in monthly],marker='o',color='#007F7B')
    ax.set_xticks(range(len(monthly)),[r[0] for r in monthly],rotation=60);ax.set_ylabel('Cancellation value / gross value (%)');ax.set_title('December 2011 covers only 1–9 December');ax.grid(axis='y',alpha=.2)
    fig.savefig(OUT/'monthly_cancellation_ratio.png');plt.close(fig)
    print(json.dumps(metrics,indent=2,default=str))
