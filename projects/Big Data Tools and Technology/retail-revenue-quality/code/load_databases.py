# /// script
# requires-python = ">=3.10"
# dependencies = ["pymysql==1.2.3", "pymongo==4.19.0", "python-dotenv==1.2.4"]
# ///
# How to run: uv run code/load_databases.py (configure .env first)
"""Load only project-owned tables/collections; keep unrelated databases intact."""
from pathlib import Path
from typing import Final
import csv
import json
import os
from datetime import datetime, timezone
import pymysql
from pymongo import MongoClient, ReplaceOne
from dotenv import load_dotenv
ROOT: Final = Path(__file__).resolve().parents[1]
load_dotenv(ROOT/'.env')
with (ROOT/'data/products.csv').open(newline='') as source:
    products=[(r['StockCode'],r['CatalogDescription']) for r in csv.DictReader(source)]
with pymysql.connect(host=os.environ.get('MARIADB_HOST','127.0.0.1'),port=int(os.environ.get('MARIADB_PORT','3306')),user=os.environ['MARIADB_USER'],password=os.environ['MARIADB_PASSWORD'],database=os.environ.get('MARIADB_DB','retail_rebuilt'),charset='utf8mb4') as db:
    with db.cursor() as cursor:
        cursor.execute('CREATE TABLE IF NOT EXISTS products_rebuilt (StockCode VARCHAR(64) COLLATE utf8mb4_nopad_bin PRIMARY KEY,CatalogDescription TEXT)')
        cursor.execute('ALTER TABLE products_rebuilt MODIFY StockCode VARCHAR(64) COLLATE utf8mb4_nopad_bin NOT NULL')
        cursor.execute('DELETE FROM products_rebuilt')
        cursor.executemany('INSERT INTO products_rebuilt (StockCode,CatalogDescription) VALUES (%s,%s)',products)
        cursor.execute('SELECT COUNT(*) FROM products_rebuilt')
        product_count=cursor.fetchone()[0]
    db.commit()
with MongoClient(os.environ['MONGO_URI'],serverSelectionTimeoutMS=10000) as client:
    collection=client[os.environ.get('MONGO_DB','retail_rebuilt')]['headers_rebuilt']
    collection.create_index('HeaderID',unique=True)
    batch=[]
    header_count=0
    with (ROOT/'data/headers.jsonl').open() as source:
        for line in source:
            doc=json.loads(line)
            batch.append(ReplaceOne({'HeaderID':doc['HeaderID']},doc,upsert=True))
            header_count+=1
            if len(batch)==1000:
                collection.bulk_write(batch);batch.clear()
    if batch:
        collection.bulk_write(batch)
    actual_headers=collection.count_documents({})
assert product_count==len(products)
assert actual_headers==header_count, 'Stale Mongo records: use a fresh project database'
evidence={'execution_utc':datetime.now(timezone.utc).isoformat(),'mariadb_product_rows':product_count,'mongodb_header_documents':actual_headers}
(ROOT/'results/database_load_validation.json').write_text(json.dumps(evidence,indent=2))
print(json.dumps(evidence,indent=2))
