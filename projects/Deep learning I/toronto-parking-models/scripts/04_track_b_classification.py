"""
04_track_b_classification.py  --  Track B: classify the infraction type

Given when/where a ticket was issued (day of week, month, hour, weekend
flag, province, street), predict which of the ~15 common infraction
categories (or "OTHER") it is.

Design choices, explained:
- 243 raw infraction_description values exist but the top 15 cover ~91%
  of tickets (see the EDA step) -- everything else is grouped into
  "OTHER" so the model has a learnable, non-tiny class instead of 200+
  near-empty ones.
- Streets: thousands of unique values, most seen only a handful of
  times. Only the top 300 streets get their own embedding; everything
  else maps to "OTHER_LOC" -- otherwise the model just memorizes rare
  one-off streets (a classic overfitting trap worth naming in the report).
- Trained on a random sample of 600k rows (not all 11.3M) -- this is a
  deliberate compute-budget decision for a laptop/CPU environment, not a
  data limitation; scaling to the full dataset is a natural "next time"
  improvement to mention in the report.
- Stratified train/val/test split (70/15/15) since this is a per-ticket
  classification problem, not a forecast -- no time-ordering constraint
  applies here the way it did in Track A.
- Two architectures on the same target, so two teammates can own one
  each: (B1) an embedding+MLP model over the tabular calendar/location
  features, and (B2) a small GRU that reads the location text as a short
  token sequence -- the "NLP model" / RNN angle on the same problem.
"""

import glob
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import torch
import torch.nn as nn
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, TensorDataset

torch.manual_seed(42)
np.random.seed(42)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PROC_DIR = os.path.join(ROOT, "data", "processed")
FIG_DIR = os.path.join(ROOT, "outputs", "figures")
LOG_DIR = os.path.join(ROOT, "outputs", "logs")
MODEL_DIR = os.path.join(ROOT, "models")

SAMPLE_SIZE = 600_000
TOP_CLASSES = 15
TOP_LOCATIONS = 300

log_lines = ["# Track B -- Classification results\n"]


def log(s=""):
    print(s)
    log_lines.append(s)


# ---------------------------------------------------------------- data ----
def load_sample():
    files = sorted(glob.glob(os.path.join(PROC_DIR, "year_*.parquet")))
    cols = ["infraction_description", "day_of_week", "month", "infraction_hour",
            "is_weekend", "province", "location1", "location2", "source_year"]
    parts = [pd.read_parquet(f, columns=cols) for f in files]
    df = pd.concat(parts, ignore_index=True)
    df = df.dropna(subset=["infraction_hour"])
    df = df.sample(n=min(SAMPLE_SIZE, len(df)), random_state=42).reset_index(drop=True)
    return df


def bucket_target(df):
    top = df["infraction_description"].value_counts().head(TOP_CLASSES).index
    df["target"] = df["infraction_description"].where(df["infraction_description"].isin(top), "OTHER")
    return df, list(top) + ["OTHER"]


def bucket_locations(df):
    top = df["location2"].value_counts().head(TOP_LOCATIONS).index
    df["location_bucket"] = df["location2"].where(df["location2"].isin(top), "OTHER_LOC").fillna("OTHER_LOC")
    return df


def bucket_province(df):
    top = df["province"].value_counts().head(6).index
    df["province_bucket"] = df["province"].where(df["province"].isin(top), "OTHER_PROV").fillna("OTHER_PROV")
    return df


class Encoder:
    """Small categorical -> integer-id encoder with an explicit UNK bucket,
    so a category only seen at test time doesn't crash the model."""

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


# --------------------------------------------------------- B1: tabular ----
class TabularMLP(nn.Module):
    def __init__(self, cat_sizes: dict, emb_dim=8, hidden=64, n_out=16):
        super().__init__()
        self.embs = nn.ModuleDict({
            name: nn.Embedding(n, min(emb_dim, max(2, n // 2))) for name, n in cat_sizes.items()
        })
        total_emb = sum(e.embedding_dim for e in self.embs.values())
        self.net = nn.Sequential(
            nn.Linear(total_emb, hidden), nn.ReLU(), nn.Dropout(0.2),
            nn.Linear(hidden, hidden // 2), nn.ReLU(),
            nn.Linear(hidden // 2, n_out),
        )

    def forward(self, cat_inputs: dict):
        embedded = [self.embs[name](cat_inputs[name]) for name in self.embs]
        x = torch.cat(embedded, dim=1)
        return self.net(x)


def train_classifier(model, train_tensors, val_tensors, epochs=15, lr=1e-3, batch_size=512):
    y_train = train_tensors.pop("y")
    y_val = val_tensors.pop("y")
    keys = list(train_tensors.keys())

    ds = TensorDataset(*[train_tensors[k] for k in keys], y_train)
    loader = DataLoader(ds, batch_size=batch_size, shuffle=True)

    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.CrossEntropyLoss()

    history = {"train_loss": [], "val_loss": [], "train_acc": [], "val_acc": []}
    for epoch in range(epochs):
        model.train()
        losses, correct, total = [], 0, 0
        for *xb, yb in loader:
            batch = dict(zip(keys, xb))
            opt.zero_grad()
            logits = model(batch)
            loss = loss_fn(logits, yb)
            loss.backward()
            opt.step()
            losses.append(loss.item())
            correct += (logits.argmax(1) == yb).sum().item()
            total += len(yb)

        model.eval()
        with torch.no_grad():
            val_logits = model(val_tensors)
            val_loss = loss_fn(val_logits, y_val).item()
            val_acc = (val_logits.argmax(1) == y_val).float().mean().item()

        history["train_loss"].append(float(np.mean(losses)))
        history["val_loss"].append(val_loss)
        history["train_acc"].append(correct / total)
        history["val_acc"].append(val_acc)

    train_tensors["y"] = y_train
    val_tensors["y"] = y_val
    return model, history


def evaluate(model, test_tensors, class_names, model_name, forward_fn=None):
    y_test = test_tensors.pop("y") if "y" in test_tensors else None
    model.eval()
    with torch.no_grad():
        logits = model(test_tensors) if forward_fn is None else forward_fn(model, test_tensors)
    preds = logits.argmax(1).numpy()
    y_true = y_test.numpy()

    acc = accuracy_score(y_true, preds)
    f1 = f1_score(y_true, preds, average="macro")
    log(f"\n## {model_name} -- test set performance\n")
    log(f"- Accuracy: {acc:.3f}")
    log(f"- Macro F1: {f1:.3f}")

    cm = confusion_matrix(y_true, preds, labels=range(len(class_names)))
    fig, ax = plt.subplots(figsize=(9, 8))
    sns.heatmap(cm, cmap="Blues", ax=ax, xticklabels=class_names, yticklabels=class_names,
                cbar_kws={"label": "count"})
    ax.set_xlabel("Predicted"); ax.set_ylabel("Actual")
    ax.set_title(f"{model_name} -- confusion matrix (test set)")
    plt.xticks(rotation=75, ha="right"); plt.yticks(rotation=0)
    fname = f"{'11' if 'B1' in model_name else '13'}_{model_name.lower().replace(' ', '_').replace('(', '').replace(')', '')}_confusion_matrix.png"
    fig.savefig(os.path.join(FIG_DIR, fname), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log(f"  saved figure -> outputs/figures/{fname}")
    return {"accuracy": acc, "macro_f1": f1}


def plot_curves(history, title, fname):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    axes[0].plot(history["train_loss"], label="train"); axes[0].plot(history["val_loss"], label="val")
    axes[0].set_title(f"{title}: loss"); axes[0].set_xlabel("epoch"); axes[0].legend()
    axes[1].plot(history["train_acc"], label="train"); axes[1].plot(history["val_acc"], label="val")
    axes[1].set_title(f"{title}: accuracy"); axes[1].set_xlabel("epoch"); axes[1].legend()
    fig.tight_layout()
    fig.savefig(os.path.join(FIG_DIR, fname), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log(f"  saved figure -> outputs/figures/{fname}")


# --------------------------------------------------------- B2: GRU text ---
class LocationTextGRU(nn.Module):
    """Reads the location string (e.g. 'AT 2110 KEELE ST') as a sequence of
    word tokens through an embedding + GRU -- the RNN/NLP-flavored model."""

    def __init__(self, vocab_size, emb_dim=32, hidden=64, n_out=16):
        super().__init__()
        self.emb = nn.Embedding(vocab_size, emb_dim, padding_idx=0)
        self.gru = nn.GRU(emb_dim, hidden, batch_first=True)
        self.head = nn.Linear(hidden, n_out)

    def forward(self, batch):
        x = batch["tokens"]  # (batch, seq_len)
        emb = self.emb(x)
        _, h = self.gru(emb)
        return self.head(h.squeeze(0))


def build_vocab(texts, max_vocab=5000):
    from collections import Counter
    counter = Counter()
    for t in texts:
        counter.update(str(t).split())
    most_common = [w for w, _ in counter.most_common(max_vocab)]
    vocab = {"__PAD__": 0, "__UNK__": 1}
    for w in most_common:
        vocab[w] = len(vocab)
    return vocab


def tokenize(texts, vocab, max_len=8):
    out = np.zeros((len(texts), max_len), dtype=np.int64)
    for i, t in enumerate(texts):
        toks = str(t).split()[:max_len]
        for j, w in enumerate(toks):
            out[i, j] = vocab.get(w, 1)
    return out


# --------------------------------------------------------------- main -----
def main():
    df = load_sample()
    log(f"Sample loaded: {len(df):,} rows")
    df, class_names = bucket_target(df)
    df = bucket_locations(df)
    df = bucket_province(df)
    log(f"Classes ({len(class_names)}): {class_names}")

    # ---- baseline: majority class ----
    majority_class = df["target"].value_counts().idxmax()
    y_all = df["target"]
    maj_acc = (y_all == majority_class).mean()
    log(f"\n## Baseline: majority class\n")
    log(f"- Always predicting '{majority_class}' -> accuracy {maj_acc:.3f} (macro F1 will be much lower, "
        f"since it scores 0 on every other class -- this is exactly why accuracy alone is a misleading "
        f"metric on an imbalanced target, and why macro F1 is reported throughout).")

    # ---- encode categoricals ----
    day_enc, month_enc, hour_enc = Encoder(), Encoder(), Encoder()
    prov_enc, loc_enc, target_enc = Encoder(), Encoder(), Encoder()
    day_enc.fit(df["day_of_week"]); month_enc.fit(df["month"].astype(str)); hour_enc.fit(df["infraction_hour"].astype(int).astype(str))
    prov_enc.fit(df["province_bucket"]); loc_enc.fit(df["location_bucket"])
    target_enc.classes_ = class_names  # fixed order, matches bucket_target
    target_enc.map_ = {c: i for i, c in enumerate(class_names)}

    df["day_id"] = day_enc.transform(df["day_of_week"])
    df["month_id"] = month_enc.transform(df["month"].astype(str))
    df["hour_id"] = hour_enc.transform(df["infraction_hour"].astype(int).astype(str))
    df["prov_id"] = prov_enc.transform(df["province_bucket"])
    df["loc_id"] = loc_enc.transform(df["location_bucket"])
    df["is_weekend_id"] = df["is_weekend"].astype(int)
    df["y"] = df["target"].map(target_enc.map_)

    train_df, temp_df = train_test_split(df, test_size=0.30, stratify=df["y"], random_state=42)
    val_df, test_df = train_test_split(temp_df, test_size=0.50, stratify=temp_df["y"], random_state=42)
    log(f"\nSplit: train {len(train_df):,} / val {len(val_df):,} / test {len(test_df):,}")

    def to_tensors(d):
        return {
            "day": torch.tensor(d["day_id"].values),
            "month": torch.tensor(d["month_id"].values),
            "hour": torch.tensor(d["hour_id"].values),
            "prov": torch.tensor(d["prov_id"].values),
            "loc": torch.tensor(d["loc_id"].values),
            "weekend": torch.tensor(d["is_weekend_id"].values),
            "y": torch.tensor(d["y"].values),
        }

    train_t, val_t, test_t = to_tensors(train_df), to_tensors(val_df), to_tensors(test_df)

    # ============================================================ B1 =====
    cat_sizes = {
        "day": day_enc.n_classes, "month": month_enc.n_classes, "hour": hour_enc.n_classes,
        "prov": prov_enc.n_classes, "loc": loc_enc.n_classes, "weekend": 2,
    }
    b1_inputs = lambda t: {k: t[k] for k in cat_sizes}
    model_b1 = TabularMLP(cat_sizes, emb_dim=8, hidden=64, n_out=len(class_names))

    train_inputs = b1_inputs(train_t); train_inputs["y"] = train_t["y"]
    val_inputs = b1_inputs(val_t); val_inputs["y"] = val_t["y"]
    model_b1, hist_b1 = train_classifier(model_b1, train_inputs, val_inputs, epochs=15)
    plot_curves(hist_b1, "B1 Tabular Embedding+MLP", "11_b1_train_val_curves.png")

    test_inputs = b1_inputs(test_t); test_inputs["y"] = test_t["y"]
    metrics_b1 = evaluate(model_b1, test_inputs, class_names, "B1 (Tabular MLP)")
    torch.save(model_b1.state_dict(), os.path.join(MODEL_DIR, "track_b1_tabular_mlp.pt"))

    # ============================================================ B2 =====
    train_text = (train_df["location1"].fillna("") + " " + train_df["location2"].fillna("")).values
    val_text = (val_df["location1"].fillna("") + " " + val_df["location2"].fillna("")).values
    test_text = (test_df["location1"].fillna("") + " " + test_df["location2"].fillna("")).values

    vocab = build_vocab(train_text, max_vocab=5000)
    log(f"\nB2 vocab size: {len(vocab)}")

    b2_train = {"tokens": torch.tensor(tokenize(train_text, vocab)), "y": train_t["y"]}
    b2_val = {"tokens": torch.tensor(tokenize(val_text, vocab)), "y": val_t["y"]}
    b2_test = {"tokens": torch.tensor(tokenize(test_text, vocab)), "y": test_t["y"]}

    model_b2 = LocationTextGRU(vocab_size=len(vocab), emb_dim=32, hidden=64, n_out=len(class_names))
    model_b2, hist_b2 = train_classifier(model_b2, b2_train, b2_val, epochs=10, batch_size=512)
    plot_curves(hist_b2, "B2 GRU on Location Text", "12_b2_train_val_curves.png")

    metrics_b2 = evaluate(model_b2, b2_test, class_names, "B2 (GRU location text)")
    torch.save(model_b2.state_dict(), os.path.join(MODEL_DIR, "track_b2_gru_location.pt"))

    # ---- wrap up ----
    all_metrics = {
        "majority_baseline_accuracy": float(maj_acc),
        "b1_tabular_mlp": metrics_b1,
        "b2_gru_location_text": metrics_b2,
        "classes": class_names,
    }
    with open(os.path.join(LOG_DIR, "track_b_metrics.json"), "w") as f:
        json.dump(all_metrics, f, indent=2)
    with open(os.path.join(ROOT, "outputs", "track_b_results.md"), "w") as f:
        f.write("\n".join(log_lines))
    print("\nDone. Metrics ->", os.path.join(LOG_DIR, "track_b_metrics.json"))


if __name__ == "__main__":
    main()
