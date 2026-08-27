# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["pyspark==3.5.4", "pymongo==4.19.0", "python-dotenv==1.2.4"]
# ///
# How to run: PIPELINE_MODE=local uv run code/spark_pipeline.py
# For actual databases/HDFS: PIPELINE_MODE=live uv run code/spark_pipeline.py
"""Join the three storage sources and enforce source-row integrity in Spark SQL."""
from pathlib import Path
from typing import Final
import os
import sys
import json
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType

ROOT: Final = Path(__file__).resolve().parents[1]
load_dotenv(ROOT/'.env')
os.environ['PYSPARK_PYTHON'] = sys.executable
MODE: Final = os.environ.get('PIPELINE_MODE','local')
if MODE not in {'local','live'}:
    raise RuntimeError('PIPELINE_MODE must be local or live')  # noqa: GENERIC_ERR_OK - explicit script configuration error
builder=SparkSession.builder.appName('RetailRevenueQuality').master(os.environ.get('SPARK_MASTER','local[2]')).config('spark.sql.shuffle.partitions','8').config('spark.sql.ansi.enabled','true').config('spark.sql.session.timeZone','UTC')
if MODE == 'live':
    builder=builder.config('spark.jars',os.environ['MARIADB_JAR'])
spark=builder.getOrCreate()
spark.sparkContext.setLogLevel('WARN')
header_fields: Final = ['HeaderID','Invoice','InvoiceDate','CustomerID','Country']
if MODE == 'live':
    products=(spark.read.format('jdbc').option('url',os.environ['MARIADB_JDBC_URL'])
       .option('dbtable','products_rebuilt').option('user',os.environ['MARIADB_USER'])
       .option('password',os.environ['MARIADB_PASSWORD']).option('driver','org.mariadb.jdbc.Driver')
       .option('sessionInitStatement', "SET SESSION sql_mode = CONCAT(@@sql_mode, ',ANSI_QUOTES')").load())
    # The header dimension has ~54k records; only this small dimension is driver-loaded.
    with MongoClient(os.environ['MONGO_URI'],serverSelectionTimeoutMS=10000) as client:
        cursor=client[os.environ.get('MONGO_DB','retail_rebuilt')]['headers_rebuilt'].find({}, {'_id':0})
        records=[tuple(None if doc.get(k) is None else str(doc[k]) for k in header_fields) for doc in cursor]
    headers=spark.createDataFrame(records,StructType([StructField(k,StringType(),True) for k in header_fields]))
    lines=spark.read.option('header',True).option('multiLine',True).option('escape','"').csv(os.environ['HDFS_LINES'])
else:
    products=spark.read.option('header',True).option('multiLine',True).option('escape','"').csv(str(ROOT/'data/products.csv'))
    headers=spark.read.option('header',True).option('multiLine',True).option('escape','"').csv(str(ROOT/'data/headers.csv'))
    lines=spark.read.option('header',True).option('multiLine',True).option('escape','"').csv(str(ROOT/'data/lines.csv'))
assert products.count()==products.select('StockCode').distinct().count(), 'Duplicate product keys'
assert headers.count()==headers.select('HeaderID').distinct().count(), 'Duplicate header keys'
lines.createOrReplaceTempView('source_lines');headers.createOrReplaceTempView('source_headers');products.createOrReplaceTempView('source_products')
integrated=spark.sql('''SELECT CAST(l.LineID AS BIGINT) LineID,l.SourceSheet,CAST(l.SourceRow AS BIGINT) SourceRow,
 CAST(l.HeaderID AS BIGINT) HeaderID,l.Invoice,l.StockCode,l.SourceDescription,p.CatalogDescription,
 CAST(l.Quantity AS BIGINT) Quantity,CAST(l.Price AS DECIMAL(18,4)) Price,
 CAST(h.InvoiceDate AS TIMESTAMP) InvoiceDate,h.CustomerID,h.Country
 FROM source_lines l JOIN source_headers h ON l.HeaderID=h.HeaderID LEFT JOIN source_products p ON l.StockCode=p.StockCode''')
integrated.createOrReplaceTempView('integrated')
final=spark.sql((ROOT/'code/classify.sql').read_text()).cache()
source_count=lines.count();final_count=final.count();unique_lines=final.select('LineID').distinct().count()
assert source_count==final_count==unique_lines==1067371, 'Join lost or duplicated rows'
assert final.filter(F.col('Price').isNull()|F.col('Quantity').isNull()|F.col('InvoiceDate').isNull()).count()==0, 'Parsing failure'
checks=final.agg(F.sum('MerchandiseGross').alias('gross'),F.sum('MerchandiseCancellation').alias('cancellations'),F.sum('MerchandiseOtherNegative').alias('other_negative'),F.sum('MerchandiseNet').alias('net'),F.sum('RawLineValue').alias('raw_signed'),F.sum('ExcludedSignedValue').alias('excluded')).first().asDict()
assert checks['gross']-checks['cancellations']-checks['other_negative']==checks['net']
assert checks['net']+checks['excluded']==checks['raw_signed']
final.write.mode('overwrite').parquet(str(ROOT/'data/spark_output'))
# Spark writes a directory of Parquet parts. Analyse with ANALYSIS_INPUT=spark.
evidence={'execution_utc':datetime.now(timezone.utc).isoformat(),'mode':MODE,'spark_version':spark.version,'source_rows':source_count,'output_rows':final_count,'unique_line_ids':unique_lines,'product_rows':products.count(),'header_rows':headers.count(),'totals':checks}
(ROOT/'results/spark_validation.json').write_text(json.dumps(evidence,indent=2,default=str))
final.select('LineID','Invoice','StockCode','LineClass','LineStatus','MerchandiseNet').show(10,truncate=False)
print(json.dumps(evidence,indent=2,default=str))
final.unpersist();spark.stop()
