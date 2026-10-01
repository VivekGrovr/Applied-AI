"""
06_generate_prediction_samples.py

Produces the "example input data with model predictions on them" piece
the final submission explicitly asks for: a small, readable table of
real inputs alongside what each best model predicted vs. what actually
happened. Uses the best model from each track (LSTM for Track A,
Hybrid for Track B).
"""

import glob
import os

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.model_selection import train_test_split

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PROC_DIR = os.path.join(ROOT, "data", "processed")
MODEL_DIR = os.path.join(ROOT, "models")
OUT_DIR = os.path.join(ROOT, "outputs")

torch.manual_seed(7)
np.random.seed(7)


# ---------------------------------------------------- Track A samples -----
class LSTMForecaster(nn.Module):
    def __init__(self, hidden_size=64, num_layers=1):
        super().__init__()
        self.lstm = nn.LSTM(input_size=1, hidden_size=hidden_size, num_layers=num_layers, batch_first=True)
        self.head = nn.Linear(hidden_size, 1)

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.head(out[:, -1, :])


def track_a_samples():
    files = sorted(glob.glob(os.path.join(PROC_DIR, "year_*.parquet")))
    df = pd.concat([pd.read_parquet(f, columns=["infraction_date", "set_fine_amount"]) for f in files], ignore_index=True)
    daily = df.groupby(df["infraction_date"].dt.floor("D")).agg(tickets=("set_fine_amount", "size")).asfreq("D").fillna(0)
    daily = daily.loc["2019-01-01":"2024-12-31"]

    train = daily.loc[:"2023-12-31"]["tickets"]
    mean_, std_ = train.mean(), train.std()

    model = LSTMForecaster(hidden_size=64)
    model.load_state_dict(torch.load(os.path.join(MODEL_DIR, "track_a_lstm.pt")))
    model.eval()

    test = daily.loc["2024-07-01":]["tickets"]
    all_scaled = ((daily["tickets"] - mean_) / std_).values.astype(np.float32)
    test_start_idx = daily.index.get_loc(test.index[0])

    rows = []
    rng = np.random.default_rng(7)
    sample_positions = sorted(rng.choice(range(test_start_idx, len(daily) - 1), size=15, replace=False))
    for i in sample_positions:
        window = all_scaled[i - 28 : i]
        with torch.no_grad():
            pred_scaled = model(torch.tensor(window).view(1, 28, 1)).item()
        pred = pred_scaled * std_ + mean_
        actual = daily["tickets"].iloc[i]
        rows.append({
            "date": daily.index[i].date().isoformat(),
            "day_of_week": daily.index[i].day_name(),
            "actual_tickets": int(actual),
            "lstm_predicted_tickets": round(pred),
            "abs_error": round(abs(actual - pred)),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------- Track B samples -----
class Encoder:
    def __init__(self):
        self.classes_ = None

    def fit(self, values):
        self.classes_ = ["__UNK__"] + sorted(pd.unique(values))
        self.map_ = {c: i for i, c in enumerate(self.classes_)}
        return self

    def transform(self, values):
        return np.array([self.map_.get(v, 0) for v in values], dtype=np.int64)

    @property
    def n_classes(self):
        return len(self.classes_)


def build_vocab(texts, max_vocab=5000):
    from collections import Counter
    counter = Counter()
    for t in texts:
        counter.update(str(t).split())
    vocab = {"__PAD__": 0, "__UNK__": 1}
    for w, _ in counter.most_common(max_vocab):
        vocab[w] = len(vocab)
    return vocab


def tokenize(texts, vocab, max_len=8):
    out = np.zeros((len(texts), max_len), dtype=np.int64)
    for i, t in enumerate(texts):
        for j, w in enumerate(str(t).split()[:max_len]):
            out[i, j] = vocab.get(w, 1)
    return out


class HybridClassifier(nn.Module):
    def __init__(self, cat_sizes, vocab_size, emb_dim=8, text_emb_dim=32, gru_hidden=64, mlp_hidden=64, n_out=16):
        super().__init__()
        self.cat_embs = nn.ModuleDict({name: nn.Embedding(n, min(emb_dim, max(2, n // 2))) for name, n in cat_sizes.items()})
        cat_total = sum(e.embedding_dim for e in self.cat_embs.values())
        self.text_emb = nn.Embedding(vocab_size, text_emb_dim, padding_idx=0)
        self.gru = nn.GRU(text_emb_dim, gru_hidden, batch_first=True)
        self.head = nn.Sequential(
            nn.Linear(cat_total + gru_hidden, mlp_hidden), nn.ReLU(), nn.Dropout(0.2),
            nn.Linear(mlp_hidden, mlp_hidden // 2), nn.ReLU(), nn.Linear(mlp_hidden // 2, n_out),
        )

    def forward(self, batch):
        cat_vec = torch.cat([self.cat_embs[name](batch[name]) for name in self.cat_embs], dim=1)
        _, h = self.gru(self.text_emb(batch["tokens"]))
        return self.head(torch.cat([cat_vec, h.squeeze(0)], dim=1))


def track_b_samples():
    files = sorted(glob.glob(os.path.join(PROC_DIR, "year_*.parquet")))
    cols = ["infraction_description", "day_of_week", "month", "infraction_hour",
            "is_weekend", "province", "location1", "location2"]
    df = pd.concat([pd.read_parquet(f, columns=cols) for f in files], ignore_index=True)
    df = df.dropna(subset=["infraction_hour"])
    df = df.sample(n=600_000, random_state=42).reset_index(drop=True)

    top = df["infraction_description"].value_counts().head(15).index
    df["target"] = df["infraction_description"].where(df["infraction_description"].isin(top), "OTHER")
    class_names = list(top) + ["OTHER"]

    top_loc = df["location2"].value_counts().head(300).index
    df["location_bucket"] = df["location2"].where(df["location2"].isin(top_loc), "OTHER_LOC").fillna("OTHER_LOC")
    top_prov = df["province"].value_counts().head(6).index
    df["province_bucket"] = df["province"].where(df["province"].isin(top_prov), "OTHER_PROV").fillna("OTHER_PROV")

    day_enc, month_enc, hour_enc = Encoder(), Encoder(), Encoder()
    prov_enc, loc_enc = Encoder(), Encoder()
    day_enc.fit(df["day_of_week"]); month_enc.fit(df["month"].astype(str)); hour_enc.fit(df["infraction_hour"].astype(int).astype(str))
    prov_enc.fit(df["province_bucket"]); loc_enc.fit(df["location_bucket"])

    df["day_id"] = day_enc.transform(df["day_of_week"])
    df["month_id"] = month_enc.transform(df["month"].astype(str))
    df["hour_id"] = hour_enc.transform(df["infraction_hour"].astype(int).astype(str))
    df["prov_id"] = prov_enc.transform(df["province_bucket"])
    df["loc_id"] = loc_enc.transform(df["location_bucket"])
    df["weekend_id"] = df["is_weekend"].astype(int)
    df["y"] = df["target"].map({c: i for i, c in enumerate(class_names)})
    df["loc_text"] = (df["location1"].fillna("") + " " + df["location2"].fillna(""))

    train_df, temp_df = train_test_split(df, test_size=0.30, stratify=df["y"], random_state=42)
    _, test_df = train_test_split(temp_df, test_size=0.50, stratify=temp_df["y"], random_state=42)

    vocab = build_vocab(train_df["loc_text"].values, max_vocab=5000)
    cat_sizes = {"day": day_enc.n_classes, "month": month_enc.n_classes, "hour": hour_enc.n_classes,
                 "prov": prov_enc.n_classes, "loc": loc_enc.n_classes, "weekend": 2}

    model = HybridClassifier(cat_sizes, vocab_size=len(vocab), n_out=len(class_names))
    model.load_state_dict(torch.load(os.path.join(MODEL_DIR, "track_b3_hybrid.pt")))
    model.eval()

    sample = test_df.sample(n=15, random_state=7)
    batch = {
        "day": torch.tensor(sample["day_id"].values), "month": torch.tensor(sample["month_id"].values),
        "hour": torch.tensor(sample["hour_id"].values), "prov": torch.tensor(sample["prov_id"].values),
        "loc": torch.tensor(sample["loc_id"].values), "weekend": torch.tensor(sample["weekend_id"].values),
        "tokens": torch.tensor(tokenize(sample["loc_text"].values, vocab)),
    }
    with torch.no_grad():
        preds = model(batch).argmax(1).numpy()

    rows = []
    for (idx, row), pred in zip(sample.iterrows(), preds):
        rows.append({
            "day_of_week": row["day_of_week"], "hour": int(row["infraction_hour"]),
            "location": row["loc_text"].strip(), "province": row["province"],
            "actual_infraction_type": row["target"],
            "predicted_infraction_type": class_names[pred],
            "correct": row["target"] == class_names[pred],
        })
    return pd.DataFrame(rows)


def main():
    print("Generating Track A samples...")
    a = track_a_samples()
    a.to_csv(os.path.join(OUT_DIR, "sample_predictions_track_a.csv"), index=False)
    print(a.to_string(index=False))

    print("\nGenerating Track B samples...")
    b = track_b_samples()
    b.to_csv(os.path.join(OUT_DIR, "sample_predictions_track_b.csv"), index=False)
    print(b.to_string(index=False))

    print(f"\nSaved -> outputs/sample_predictions_track_a.csv, outputs/sample_predictions_track_b.csv")


if __name__ == "__main__":
    main()
