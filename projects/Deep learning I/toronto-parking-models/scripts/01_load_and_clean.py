"""
01_load_and_clean.py

Loads one year of Toronto Parking Tickets CSVs at a time, cleans it, and
writes data/processed/year_<YYYY>.parquet. Run once per year (see the
`YEAR` env var below) to keep memory use low -- the raw files add up to
~17M rows across 2019-2024, more than comfortably fits in memory all at
once on a laptop.

Usage:
    YEAR=2019 python3 scripts/01_load_and_clean.py
"""

import glob
import os
import sys
import time

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(HERE)
RAW_DIR = os.path.join(PROJECT_ROOT, "data", "raw")
PROCESSED_DIR = os.path.join(PROJECT_ROOT, "data", "processed")
os.makedirs(PROCESSED_DIR, exist_ok=True)

# Read as plain strings/objects (not pandas "string" dtype -- lower memory
# overhead) and only convert to leaner dtypes after parsing.
DTYPES = {
    "tag_number_masked": "object",
    "date_of_infraction": "object",
    "infraction_code": "object",
    "infraction_description": "category",
    "set_fine_amount": "float32",
    "time_of_infraction": "object",
    "location1": "category",
    "location2": "object",
    "location3": "category",
    "location4": "object",
    "province": "category",
}
USECOLS = list(DTYPES.keys())


def files_for_year(year: int) -> list[str]:
    """2021's split files have no .csv extension; every other year does."""
    patterns = [
        os.path.join(RAW_DIR, f"Parking_Tags_Data_{year}*.csv"),
        os.path.join(RAW_DIR, f"Parking_Tags_Data_{year}.0*"),
    ]
    files = sorted(set(f for p in patterns for f in glob.glob(p)))
    return files


def clean_chunk(df: pd.DataFrame) -> pd.DataFrame:
    df["infraction_date"] = pd.to_datetime(df["date_of_infraction"], format="%Y%m%d", errors="coerce")

    t = df["time_of_infraction"].astype(str).str.zfill(4)
    hour = pd.to_numeric(t.str[:2], errors="coerce")
    minute = pd.to_numeric(t.str[2:4], errors="coerce")
    valid_time = hour.between(0, 23) & minute.between(0, 59)
    df["infraction_hour"] = hour.where(valid_time).astype("float32")

    df["infraction_code"] = pd.to_numeric(df["infraction_code"], errors="coerce").astype("Int32")

    df = df.dropna(subset=["infraction_date", "set_fine_amount", "infraction_code"])
    df = df.drop_duplicates()

    df["day_of_week"] = df["infraction_date"].dt.day_name().astype("category")
    df["month"] = df["infraction_date"].dt.month.astype("int8")
    df["is_weekend"] = df["infraction_date"].dt.dayofweek >= 5

    return df.drop(columns=["date_of_infraction", "time_of_infraction"])


def main():
    year = int(os.environ.get("YEAR", sys.argv[1] if len(sys.argv) > 1 else 0))
    if not year:
        print("Set YEAR env var or pass a year as the first argument, e.g. YEAR=2019 python3 scripts/01_load_and_clean.py")
        sys.exit(1)

    t0 = time.time()
    files = files_for_year(year)
    if not files:
        raise FileNotFoundError(f"No files found for {year} in {RAW_DIR}")

    print(f"{year}: {len(files)} file(s) to read", flush=True)
    parts = []
    for f in files:
        df = pd.read_csv(f, usecols=USECOLS, dtype=DTYPES, encoding="latin1")
        parts.append(df)
        print(f"  read {os.path.basename(f)}: {len(df):,} rows", flush=True)

    year_df = pd.concat(parts, ignore_index=True)
    del parts
    print(f"  raw total: {len(year_df):,} rows", flush=True)

    year_df["source_year"] = year
    year_df = clean_chunk(year_df)
    print(f"  cleaned: {len(year_df):,} rows", flush=True)

    out_path = os.path.join(PROCESSED_DIR, f"year_{year}.parquet")
    year_df.to_parquet(out_path, index=False)
    print(f"  saved -> {out_path} ({os.path.getsize(out_path) / 1e6:.1f} MB)", flush=True)
    print(f"  done in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
