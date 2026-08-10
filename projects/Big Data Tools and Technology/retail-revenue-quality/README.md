# Retail Revenue Quality and Product Ranking

PySpark project using the [UCI Online Retail II dataset](https://archive.ics.uci.edu/dataset/502/online+retail+ii). Use Python 3.12 and Java 17.

Install with `pip install -r requirements.txt`. Download the original UCI ZIP, then run `python code/prepare_sources.py /path/to/archive.zip`, `PIPELINE_MODE=local python code/spark_pipeline.py`, and `ANALYSIS_INPUT=spark python code/analyse.py` from the repo root. The notebooks follow the same workflow. Live mode requires your own MariaDB, MongoDB, and HDFS configuration.
