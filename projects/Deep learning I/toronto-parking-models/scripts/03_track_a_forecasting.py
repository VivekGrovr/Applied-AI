"""
03_track_a_forecasting.py  --  Track A: forecast daily parking ticket volume

Why this design:
- We aggregate the 11.3M raw tickets down to one number per day (how many
  tickets were issued that day). That daily series is what we actually
  forecast -- it's the "predict revenue per day"-style problem from the
  assignment brief, applied to ticket volume (revenue done the same way,
  see the `TARGET` switch below).
- Time series must be split by TIME, never randomly -- shuffling would let
  the model "see the future" during training. Split:
    train      : 2019-01-01 .. 2023-12-31
    validation : 2024-01-01 .. 2024-06-30
    test       : 2024-07-01 .. 2024-12-31
- Two baselines first (naive persistence, seasonal-naive) so every deep
  model has something concrete to beat -- the report explicitly asks
  "did you have a benchmark model?".
- Two deep architectures on the same problem (LSTM single-step, and a
  GRU encoder-decoder Seq2Seq for 7-day-ahead) -- exactly the kind of
  "different architectures, same problem" split that's fine for multiple
  teammates to divide between them.
"""

import glob
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

torch.manual_seed(42)
np.random.seed(42)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PROC_DIR = os.path.join(ROOT, "data", "processed")
FIG_DIR = os.path.join(ROOT, "outputs", "figures")
LOG_DIR = os.path.join(ROOT, "outputs", "logs")
MODEL_DIR = os.path.join(ROOT, "models")
for d in (FIG_DIR, LOG_DIR, MODEL_DIR):
    os.makedirs(d, exist_ok=True)

TARGET = "tickets"   # or "revenue"
WINDOW = 28          # days of history the model sees
HORIZON_MULTI = 7    # days ahead for the Seq2Seq model

log_lines = ["# Track A -- Forecasting results\n"]


def log(s=""):
    print(s)
    log_lines.append(s)


# ---------------------------------------------------------------- data ----
def load_daily_series():
    files = sorted(glob.glob(os.path.join(PROC_DIR, "year_*.parquet")))
    df = pd.concat(
        [pd.read_parquet(f, columns=["infraction_date", "set_fine_amount"]) for f in files],
        ignore_index=True,
    )
    daily = df.groupby(df["infraction_date"].dt.floor("D")).agg(
        tickets=("set_fine_amount", "size"),
        revenue=("set_fine_amount", "sum"),
    )
    daily = daily.asfreq("D").fillna(0)  # a day with 0 tickets is a real 0, not missing
    # Drop the handful of stray 2025 rows noted in the EDA step -- keep a clean 2019-2024 window.
    daily = daily.loc["2019-01-01":"2024-12-31"]
    return daily


def make_windows(series: np.ndarray, window: int, horizon: int):
    """Slice a 1D array into (X, y) supervised pairs: past `window` days -> next `horizon` day(s)."""
    X, y = [], []
    for i in range(len(series) - window - horizon + 1):
        X.append(series[i : i + window])
        y.append(series[i + window : i + window + horizon])
    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


def mae(a, b):
    return float(np.mean(np.abs(a - b)))


def rmse(a, b):
    return float(np.sqrt(np.mean((a - b) ** 2)))


def mape(a, b):
    mask = a != 0
    return float(np.mean(np.abs((a[mask] - b[mask]) / a[mask])) * 100)


# ------------------------------------------------------------ baselines ---
def run_baselines(daily: pd.DataFrame, test_start: str):
    y = daily[TARGET].values
    dates = daily.index
    test_mask = dates >= test_start
    test_idx = np.where(test_mask)[0]

    naive_pred = y[test_idx - 1]                 # yesterday's value
    seasonal_pred = y[test_idx - 7]               # same weekday last week
    actual = y[test_idx]

    log("\n## Baselines (test period, {} .. {})\n".format(dates[test_idx[0]].date(), dates[test_idx[-1]].date()))
    log("| Model | MAE | RMSE | MAPE |")
    log("| --- | --- | --- | --- |")
    for name, pred in [("Naive (yesterday)", naive_pred), ("Seasonal naive (7 days ago)", seasonal_pred)]:
        log(f"| {name} | {mae(actual, pred):.0f} | {rmse(actual, pred):.0f} | {mape(actual, pred):.1f}% |")

    return {
        "naive_mae": mae(actual, naive_pred), "naive_rmse": rmse(actual, naive_pred), "naive_mape": mape(actual, naive_pred),
        "seasonal_mae": mae(actual, seasonal_pred), "seasonal_rmse": rmse(actual, seasonal_pred), "seasonal_mape": mape(actual, seasonal_pred),
    }


# ------------------------------------------------------------- LSTM -------
class LSTMForecaster(nn.Module):
    def __init__(self, hidden_size=32, num_layers=1):
        super().__init__()
        self.lstm = nn.LSTM(input_size=1, hidden_size=hidden_size, num_layers=num_layers, batch_first=True)
        self.head = nn.Linear(hidden_size, 1)

    def forward(self, x):  # x: (batch, window, 1)
        out, _ = self.lstm(x)
        last = out[:, -1, :]           # last timestep's hidden state
        return self.head(last)         # (batch, 1)


def train_lstm(X_train, y_train, X_val, y_val, hidden_size, epochs=60, lr=1e-3):
    train_ds = TensorDataset(torch.tensor(X_train).unsqueeze(-1), torch.tensor(y_train))
    train_loader = DataLoader(train_ds, batch_size=32, shuffle=True)
    Xv = torch.tensor(X_val).unsqueeze(-1)
    yv = torch.tensor(y_val)

    model = LSTMForecaster(hidden_size=hidden_size)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.MSELoss()

    history = {"train_loss": [], "val_loss": []}
    for epoch in range(epochs):
        model.train()
        epoch_losses = []
        for xb, yb in train_loader:
            opt.zero_grad()
            pred = model(xb)
            loss = loss_fn(pred, yb)
            loss.backward()
            opt.step()
            epoch_losses.append(loss.item())
        model.eval()
        with torch.no_grad():
            val_loss = loss_fn(model(Xv), yv).item()
        history["train_loss"].append(float(np.mean(epoch_losses)))
        history["val_loss"].append(val_loss)
    return model, history


def run_lstm_experiment(train_scaled, val_scaled, test_scaled, scaler_mean, scaler_std, dates_test):
    Xtr, ytr = make_windows(train_scaled, WINDOW, 1)
    Xval, yval = make_windows(np.concatenate([train_scaled[-WINDOW:], val_scaled]), WINDOW, 1)
    Xtest, ytest = make_windows(np.concatenate([val_scaled[-WINDOW:], test_scaled]), WINDOW, 1)

    # --- hyperparameter mini-sweep: hidden size 16 vs 32 vs 64, logged for the report's "tuning story" ---
    log("\n## LSTM hyperparameter sweep (hidden_size)\n")
    log("| hidden_size | final train loss (scaled MSE) | final val loss (scaled MSE) |")
    log("| --- | --- | --- |")
    results = {}
    for hs in (16, 32, 64):
        model, hist = train_lstm(Xtr, ytr, Xval, yval, hidden_size=hs, epochs=40)
        results[hs] = (model, hist)
        log(f"| {hs} | {hist['train_loss'][-1]:.4f} | {hist['val_loss'][-1]:.4f} |")

    best_hs = min(results, key=lambda k: results[k][1]["val_loss"][-1])
    log(f"\nBest hidden_size by validation loss: **{best_hs}**")
    best_model, best_hist = results[best_hs]

    # overfitting check: train vs val loss curve for the chosen model
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(best_hist["train_loss"], label="train")
    ax.plot(best_hist["val_loss"], label="validation")
    ax.set_xlabel("epoch"); ax.set_ylabel("MSE loss (scaled)")
    ax.set_title(f"LSTM training curve (hidden_size={best_hs})")
    ax.legend()
    fig.savefig(os.path.join(FIG_DIR, "07_lstm_train_val_loss.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log("  saved figure -> outputs/figures/07_lstm_train_val_loss.png")

    # test set evaluation, unscaled back to real ticket counts
    best_model.eval()
    with torch.no_grad():
        pred_scaled = best_model(torch.tensor(Xtest).unsqueeze(-1)).numpy().flatten()
    pred = pred_scaled * scaler_std + scaler_mean
    actual = ytest.flatten() * scaler_std + scaler_mean

    log("\n## LSTM test-set performance\n")
    log("| Model | MAE | RMSE | MAPE |")
    log("| --- | --- | --- | --- |")
    log(f"| LSTM (hidden_size={best_hs}) | {mae(actual, pred):.0f} | {rmse(actual, pred):.0f} | {mape(actual, pred):.1f}% |")

    fig, ax = plt.subplots(figsize=(11, 4.5))
    ax.plot(dates_test, actual, label="actual", color="#4C72B0")
    ax.plot(dates_test, pred, label="LSTM prediction", color="#DD8452", alpha=0.85)
    ax.set_title("LSTM: predicted vs. actual daily ticket volume (test period, H2 2024)")
    ax.legend()
    fig.savefig(os.path.join(FIG_DIR, "08_lstm_predictions_vs_actual.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log("  saved figure -> outputs/figures/08_lstm_predictions_vs_actual.png")

    torch.save(best_model.state_dict(), os.path.join(MODEL_DIR, "track_a_lstm.pt"))
    return {"hidden_size": best_hs, "mae": mae(actual, pred), "rmse": rmse(actual, pred), "mape": mape(actual, pred)}


# ------------------------------------------------------ Seq2Seq (GRU) -----
class Seq2SeqForecaster(nn.Module):
    """Encoder-decoder GRU: encodes the past WINDOW days, then unrolls HORIZON_MULTI
    predictions one at a time (feeding each prediction back in as the next input) --
    the standard Seq2Seq pattern used for multi-step forecasting."""

    def __init__(self, hidden_size=32, horizon=HORIZON_MULTI):
        super().__init__()
        self.horizon = horizon
        self.encoder = nn.GRU(input_size=1, hidden_size=hidden_size, batch_first=True)
        self.decoder_cell = nn.GRUCell(input_size=1, hidden_size=hidden_size)
        self.head = nn.Linear(hidden_size, 1)

    def forward(self, x):  # x: (batch, window, 1)
        _, h = self.encoder(x)
        h = h.squeeze(0)                       # (batch, hidden)
        dec_input = x[:, -1, :]                # start the decoder from the last known value
        outputs = []
        for _ in range(self.horizon):
            h = self.decoder_cell(dec_input, h)
            step_pred = self.head(h)           # (batch, 1)
            outputs.append(step_pred)
            dec_input = step_pred              # feed prediction back in as next input
        return torch.cat(outputs, dim=1)       # (batch, horizon)


def train_seq2seq(X_train, y_train, X_val, y_val, hidden_size=32, epochs=60, lr=1e-3):
    train_ds = TensorDataset(torch.tensor(X_train).unsqueeze(-1), torch.tensor(y_train))
    train_loader = DataLoader(train_ds, batch_size=32, shuffle=True)
    Xv = torch.tensor(X_val).unsqueeze(-1)
    yv = torch.tensor(y_val)

    model = Seq2SeqForecaster(hidden_size=hidden_size)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.MSELoss()

    history = {"train_loss": [], "val_loss": []}
    for epoch in range(epochs):
        model.train()
        epoch_losses = []
        for xb, yb in train_loader:
            opt.zero_grad()
            pred = model(xb)
            loss = loss_fn(pred, yb)
            loss.backward()
            opt.step()
            epoch_losses.append(loss.item())
        model.eval()
        with torch.no_grad():
            val_loss = loss_fn(model(Xv), yv).item()
        history["train_loss"].append(float(np.mean(epoch_losses)))
        history["val_loss"].append(val_loss)
    return model, history


def run_seq2seq_experiment(train_scaled, val_scaled, test_scaled, scaler_mean, scaler_std, dates_test):
    Xtr, ytr = make_windows(train_scaled, WINDOW, HORIZON_MULTI)
    Xval, yval = make_windows(np.concatenate([train_scaled[-WINDOW:], val_scaled]), WINDOW, HORIZON_MULTI)
    Xtest, ytest = make_windows(np.concatenate([val_scaled[-WINDOW:], test_scaled]), WINDOW, HORIZON_MULTI)

    model, hist = train_seq2seq(Xtr, ytr, Xval, yval, hidden_size=32, epochs=60)

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(hist["train_loss"], label="train")
    ax.plot(hist["val_loss"], label="validation")
    ax.set_xlabel("epoch"); ax.set_ylabel("MSE loss (scaled)")
    ax.set_title(f"Seq2Seq (GRU) training curve, {HORIZON_MULTI}-day-ahead")
    ax.legend()
    fig.savefig(os.path.join(FIG_DIR, "09_seq2seq_train_val_loss.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log("  saved figure -> outputs/figures/09_seq2seq_train_val_loss.png")

    model.eval()
    with torch.no_grad():
        pred_scaled = model(torch.tensor(Xtest).unsqueeze(-1)).numpy()
    pred = pred_scaled * scaler_std + scaler_mean
    actual = ytest * scaler_std + scaler_mean

    # multi-step persistence baseline for a fair comparison: repeat the last known value 7 times
    persistence_pred = np.repeat(Xtest[:, -1:] * scaler_std + scaler_mean, HORIZON_MULTI, axis=1)

    log(f"\n## Seq2Seq (GRU) {HORIZON_MULTI}-day-ahead test performance\n")
    log("| Model | MAE | RMSE | MAPE |")
    log("| --- | --- | --- | --- |")
    log(f"| {HORIZON_MULTI}-day persistence baseline | {mae(actual, persistence_pred):.0f} | {rmse(actual, persistence_pred):.0f} | {mape(actual, persistence_pred):.1f}% |")
    log(f"| Seq2Seq GRU | {mae(actual, pred):.0f} | {rmse(actual, pred):.0f} | {mape(actual, pred):.1f}% |")

    # plot one example week's forecast vs actual (first test window) to show the shape of predictions
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.plot(range(1, HORIZON_MULTI + 1), actual[0], "o-", label="actual")
    ax.plot(range(1, HORIZON_MULTI + 1), pred[0], "o-", label="Seq2Seq prediction")
    ax.plot(range(1, HORIZON_MULTI + 1), persistence_pred[0], "o--", label="persistence baseline", alpha=0.6)
    ax.set_xlabel("day ahead"); ax.set_ylabel("tickets")
    ax.set_title("Example 7-day-ahead forecast")
    ax.legend()
    fig.savefig(os.path.join(FIG_DIR, "10_seq2seq_example_forecast.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log("  saved figure -> outputs/figures/10_seq2seq_example_forecast.png")

    torch.save(model.state_dict(), os.path.join(MODEL_DIR, "track_a_seq2seq.pt"))
    return {
        "mae": mae(actual, pred), "rmse": rmse(actual, pred), "mape": mape(actual, pred),
        "baseline_mae": mae(actual, persistence_pred),
    }


# --------------------------------------------------------------- main -----
def main():
    daily = load_daily_series()
    log(f"Daily series: {len(daily)} days, {daily.index.min().date()} .. {daily.index.max().date()}")

    TRAIN_END, VAL_END = "2023-12-31", "2024-06-30"
    train = daily.loc[:TRAIN_END]
    val = daily.loc["2024-01-01":VAL_END]
    test = daily.loc["2024-07-01":]
    log(f"Train: {len(train)} days | Val: {len(val)} days | Test: {len(test)} days")

    baseline_metrics = run_baselines(daily, test_start="2024-07-01")

    # scale using train-set statistics only (never let val/test leak into the scaler)
    mean_, std_ = train[TARGET].mean(), train[TARGET].std()
    train_scaled = ((train[TARGET] - mean_) / std_).values.astype(np.float32)
    val_scaled = ((val[TARGET] - mean_) / std_).values.astype(np.float32)
    test_scaled = ((test[TARGET] - mean_) / std_).values.astype(np.float32)

    lstm_metrics = run_lstm_experiment(train_scaled, val_scaled, test_scaled, mean_, std_, test.index)
    seq2seq_metrics = run_seq2seq_experiment(train_scaled, val_scaled, test_scaled, mean_, std_, test.index)

    all_metrics = {"baselines": baseline_metrics, "lstm": lstm_metrics, "seq2seq": seq2seq_metrics}
    with open(os.path.join(LOG_DIR, "track_a_metrics.json"), "w") as f:
        json.dump(all_metrics, f, indent=2)

    with open(os.path.join(ROOT, "outputs", "track_a_results.md"), "w") as f:
        f.write("\n".join(log_lines))
    print("\nDone. Metrics ->", os.path.join(LOG_DIR, "track_a_metrics.json"))


if __name__ == "__main__":
    main()
