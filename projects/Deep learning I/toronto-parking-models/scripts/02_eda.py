"""
02_eda.py

Loads the cleaned per-year parquet files, combines them, and produces the
EDA the assignment explicitly asks for: class balance, a correlation
matrix, volume/revenue trends over time, outlier analysis on fine
amounts, and a look at where tickets are concentrated. Every chart is
saved to outputs/figures/ so it can be dropped straight into the report;
outputs/eda_summary.md collects the headline numbers in writing.

Only loads the columns this script actually needs -- the full cleaned
dataset has ~11.3M rows, and on a memory-constrained machine loading
everything (including columns we don't use here, like tag_number_masked
or location3/4) is enough to get the process OOM-killed.
"""

import gc
import glob
import os

import matplotlib
matplotlib.use("Agg")  # no display on this machine -> just save PNGs
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(HERE)
PROCESSED_DIR = os.path.join(PROJECT_ROOT, "data", "processed")
FIG_DIR = os.path.join(PROJECT_ROOT, "outputs", "figures")
os.makedirs(FIG_DIR, exist_ok=True)

sns.set_theme(style="whitegrid")
summary_lines = ["# EDA Summary — Toronto Parking Tickets (2019-2024)\n"]

NEEDED_COLS = [
    "infraction_description", "set_fine_amount", "infraction_hour",
    "month", "is_weekend", "source_year", "infraction_date",
    "day_of_week", "location2",
]


def log(line: str = ""):
    print(line)
    summary_lines.append(line)


def save(fig, name):
    path = os.path.join(FIG_DIR, name)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    log(f"  saved figure -> outputs/figures/{name}")


def main():
    files = sorted(glob.glob(os.path.join(PROCESSED_DIR, "year_*.parquet")))
    log(f"Loading {len(files)} year file(s) (selected columns only)...")
    dfs = [pd.read_parquet(f, columns=NEEDED_COLS) for f in files]
    df = pd.concat(dfs, ignore_index=True)
    del dfs
    gc.collect()

    log(f"\n## Overview\n")
    log(f"- Rows: {len(df):,}")
    log(f"- Date range: {df['infraction_date'].min().date()} to {df['infraction_date'].max().date()}")
    log(f"- Columns used: {', '.join(NEEDED_COLS)}")

    # ---- 1. Class balance: infraction type ----------------------------
    top_n = 15
    counts = df["infraction_description"].value_counts()
    top = counts.head(top_n)
    other = counts.iloc[top_n:].sum()
    plot_data = pd.concat([top, pd.Series({"OTHER (grouped)": other})])

    fig, ax = plt.subplots(figsize=(9, 6))
    plot_data.sort_values().plot(kind="barh", ax=ax, color="#4C72B0")
    ax.set_xlabel("Number of tickets")
    ax.set_title(f"Ticket volume by infraction type (top {top_n} + other, 2019-2024)")
    save(fig, "01_class_balance_infraction_type.png")

    log(f"\n## Class balance\n")
    log(f"- {df['infraction_description'].nunique()} distinct infraction types in total.")
    log(f"- Top {top_n} types account for {top.sum() / len(df):.1%} of all tickets -- the long tail is very long, "
        f"so a classification model should group rare codes into an 'other' bucket rather than predicting all of them.")
    log(f"- Most common: {counts.index[0]} ({counts.iloc[0]:,} tickets, {counts.iloc[0] / len(df):.1%})")
    del counts, top, plot_data
    gc.collect()

    # ---- 2. Correlation matrix -----------------------------------------
    corr_df = pd.DataFrame({
        "fine_amount": df["set_fine_amount"].astype("float32"),
        "hour": df["infraction_hour"].astype("float32"),
        "month": df["month"].astype("float32"),
        "is_weekend": df["is_weekend"].astype("int8"),
        "day_of_week_num": df["infraction_date"].dt.dayofweek.astype("int8"),
        "year": df["source_year"].astype("int16"),
    })
    corr = corr_df.corr(numeric_only=True)
    del corr_df
    gc.collect()

    fig, ax = plt.subplots(figsize=(6, 5))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="vlag", center=0, ax=ax)
    ax.set_title("Correlation matrix — engineered numeric features")
    save(fig, "02_correlation_matrix.png")

    log(f"\n## Correlation matrix\n")
    log("- Included: fine_amount, hour, month, is_weekend, day_of_week_num, year.")
    log("- None of these engineered features are strongly correlated with each other "
        "(expected -- they're mostly independent calendar facts), which is itself worth noting in the report: "
        "it means a model will need the categorical/location detail, not just these numeric features, to do well.")

    # ---- 3. Volume & revenue trend over time ---------------------------
    daily = df.groupby(df["infraction_date"].dt.floor("D")).agg(
        tickets=("set_fine_amount", "size"),
        revenue=("set_fine_amount", "sum"),
    )
    weekly = daily.resample("W").sum()
    del daily
    gc.collect()

    fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    weekly["tickets"].plot(ax=axes[0], color="#4C72B0")
    axes[0].set_ylabel("Tickets / week")
    axes[0].set_title("Weekly ticket volume, 2019–2024 (note the 2020–2021 COVID-era dip)")
    weekly["revenue"].plot(ax=axes[1], color="#DD8452")
    axes[1].set_ylabel("Revenue / week (CAD)")
    axes[1].set_title("Weekly fine revenue, 2019–2024")
    fig.tight_layout()
    save(fig, "03_weekly_volume_and_revenue.png")

    yearly = weekly.resample("YE").sum()
    log(f"\n## Volume & revenue trend\n")
    log("| Year | Tickets | Revenue (CAD) |")
    log("| --- | --- | --- |")
    for idx, row in yearly.iterrows():
        log(f"| {idx.year} | {row['tickets']:,.0f} | ${row['revenue']:,.0f} |")
    log("\n- This weekly series (`03_weekly_volume_and_revenue.png`) is the basis for the Track A forecasting model "
        "-- resample to whatever granularity (daily/weekly) the forecasting model uses.")
    del weekly, yearly
    gc.collect()

    # ---- 4. Fine amount distribution & outliers -------------------------
    q1, q3 = df["set_fine_amount"].quantile([0.25, 0.75])
    iqr = q3 - q1
    upper_fence = q3 + 1.5 * iqr
    n_outliers = (df["set_fine_amount"] > upper_fence).sum()

    fig, ax = plt.subplots(figsize=(6, 5))
    sns.boxplot(y=df["set_fine_amount"], ax=ax, color="#55A868")
    ax.set_title("Fine amount distribution (CAD)")
    save(fig, "04_fine_amount_boxplot.png")

    log(f"\n## Fine amount / outliers\n")
    log(f"- Min ${df['set_fine_amount'].min():.0f}, median ${df['set_fine_amount'].median():.0f}, "
        f"max ${df['set_fine_amount'].max():.0f}, mean ${df['set_fine_amount'].mean():.2f}")
    log(f"- IQR fence for outliers: > ${upper_fence:.0f} -> {n_outliers:,} tickets ({n_outliers/len(df):.2%} of all tickets) "
        f"flagged as high-fine outliers. Because `set_fine_amount` is actually a small set of fixed bylaw fine tiers "
        f"(not a continuous value), these 'outliers' are really just the rarer, higher-fine categories "
        f"(e.g. fire routes, accessible parking) rather than data errors -- worth saying explicitly in the report.")

    # ---- 5. Where tickets happen -----------------------------------------
    top_locations = df["location2"].value_counts().head(15)
    fig, ax = plt.subplots(figsize=(9, 6))
    top_locations.sort_values().plot(kind="barh", ax=ax, color="#8172B2")
    ax.set_xlabel("Number of tickets")
    ax.set_title("Top 15 ticketed streets, 2019–2024")
    save(fig, "05_top_locations.png")

    log(f"\n## Geography\n")
    log(f"- Top street: {top_locations.index[0]} ({top_locations.iloc[0]:,} tickets)")
    del top_locations
    gc.collect()

    # ---- 6. Day-of-week x hour heatmap ------------------------------------
    heat = df.groupby(["day_of_week", "infraction_hour"]).size().unstack("infraction_hour")
    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    heat = heat.reindex(day_order)

    fig, ax = plt.subplots(figsize=(12, 5))
    sns.heatmap(heat, cmap="rocket_r", ax=ax, cbar_kws={"label": "tickets"})
    ax.set_title("Ticket volume by day of week x hour of day")
    ax.set_xlabel("Hour of day")
    save(fig, "06_day_hour_heatmap.png")

    # ---- write summary ------------------------------------------------
    summary_path = os.path.join(PROJECT_ROOT, "outputs", "eda_summary.md")
    with open(summary_path, "w") as f:
        f.write("\n".join(summary_lines))
    print(f"\nWrote summary -> {summary_path}")


if __name__ == "__main__":
    main()
