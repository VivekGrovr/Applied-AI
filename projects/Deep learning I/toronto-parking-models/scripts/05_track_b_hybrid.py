"""
05_track_b_hybrid.py  --  Track B, take 2: a hybrid model combining B1 + B2

B1 (tabular calendar/location-bucket features) got 38.0% accuracy.
B2 (location text alone) got 67.8%. The natural "what would you do
differently" follow-up flagged in the first results doc: combine both
feature sets into one model instead of treating them as competitors.

Architecture: the same categorical embeddings as B1 (day/month/hour/
weekend/province/location-bucket), concatenated with the final hidden
state of the same GRU-over-location-text as B2, then a shared MLP head.
Everything downstream of that concatenation is new; the embedding and
GRU layers are trained from scratch here (not reloaded from B1/B2) so
this is a fair, self-contained comparison.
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

log_lines = ["# Track B -- Hybrid model results\n"]


def log(s=""):
    print(s)
    log_lines.append(s)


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


class HybridClassifier(nn.Module):
    def __init__(self, cat_sizes: dict, vocab_size: int, emb_dim=8, text_emb_dim=32,
                 gru_hidden=64, mlp_hidden=64, n_out=16):
        super().__init__()
        self.cat_embs = nn.ModuleDict({
            name: nn.Embedding(n, min(emb_dim, max(2, n // 2))) for name, n in cat_sizes.items()
        })
        cat_total = sum(e.embedding_dim for e in self.cat_embs.values())

        self.text_emb = nn.Embedding(vocab_size, text_emb_dim, padding_idx=0)
        self.gru = nn.GRU(text_emb_dim, gru_hidden, batch_first=True)

        self.head = nn.Sequential(
            nn.Linear(cat_total + gru_hidden, mlp_hidden), nn.ReLU(), nn.Dropout(0.2),
            nn.Linear(mlp_hidden, mlp_hidden // 2), nn.ReLU(),
            nn.Linear(mlp_hidden // 2, n_out),
        )

    def forward(self, batch):
        cat_parts = [self.cat_embs[name](batch[name]) for name in self.cat_embs]
        cat_vec = torch.cat(cat_parts, dim=1)

        text_emb = self.text_emb(batch["tokens"])
        _, h = self.gru(text_emb)
        text_vec = h.squeeze(0)

        combined = torch.cat([cat_vec, text_vec], dim=1)
        return self.head(combined)


def train_model(model, train_tensors, val_tensors, epochs=15, lr=1e-3, batch_size=512):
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
        print(f"  epoch {epoch+1}/{epochs}  train_loss={history['train_loss'][-1]:.3f}  "
              f"val_loss={val_loss:.3f}  val_acc={val_acc:.3f}")

    train_tensors["y"] = y_train
    val_tensors["y"] = y_val
    return model, history


def main():
    files = sorted(glob.glob(os.path.join(PROC_DIR, "year_*.parquet")))
    cols = ["infraction_description", "day_of_week", "month", "infraction_hour",
            "is_weekend", "province", "location1", "location2"]
    df = pd.concat([pd.read_parquet(f, columns=cols) for f in files], ignore_index=True)
    df = df.dropna(subset=["infraction_hour"])
    df = df.sample(n=min(SAMPLE_SIZE, len(df)), random_state=42).reset_index(drop=True)
    log(f"Sample loaded: {len(df):,} rows")

    top = df["infraction_description"].value_counts().head(TOP_CLASSES).index
    df["target"] = df["infraction_description"].where(df["infraction_description"].isin(top), "OTHER")
    class_names = list(top) + ["OTHER"]

    top_loc = df["location2"].value_counts().head(TOP_LOCATIONS).index
    df["location_bucket"] = df["location2"].where(df["location2"].isin(top_loc), "OTHER_LOC").fillna("OTHER_LOC")
    top_prov = df["province"].value_counts().head(6).index
    df["province_bucket"] = df["province"].where(df["province"].isin(top_prov), "OTHER_PROV").fillna("OTHER_PROV")

    day_enc, month_enc, hour_enc = Encoder(), Encoder(), Encoder()
    prov_enc, loc_enc = Encoder(), Encoder()
    day_enc.fit(df["day_of_week"]); month_enc.fit(df["month"].astype(str)); hour_enc.fit(df["infraction_hour"].astype(int).astype(str))
    prov_enc.fit(df["province_bucket"]); loc_enc.fit(df["location_bucket"])
    target_map = {c: i for i, c in enumerate(class_names)}

    df["day_id"] = day_enc.transform(df["day_of_week"])
    df["month_id"] = month_enc.transform(df["month"].astype(str))
    df["hour_id"] = hour_enc.transform(df["infraction_hour"].astype(int).astype(str))
    df["prov_id"] = prov_enc.transform(df["province_bucket"])
    df["loc_id"] = loc_enc.transform(df["location_bucket"])
    df["weekend_id"] = df["is_weekend"].astype(int)
    df["y"] = df["target"].map(target_map)
    df["loc_text"] = (df["location1"].fillna("") + " " + df["location2"].fillna(""))

    train_df, temp_df = train_test_split(df, test_size=0.30, stratify=df["y"], random_state=42)
    val_df, test_df = train_test_split(temp_df, test_size=0.50, stratify=temp_df["y"], random_state=42)
    log(f"Split: train {len(train_df):,} / val {len(val_df):,} / test {len(test_df):,}")

    vocab = build_vocab(train_df["loc_text"].values, max_vocab=5000)

    def to_tensors(d):
        return {
            "day": torch.tensor(d["day_id"].values), "month": torch.tensor(d["month_id"].values),
            "hour": torch.tensor(d["hour_id"].values), "prov": torch.tensor(d["prov_id"].values),
            "loc": torch.tensor(d["loc_id"].values), "weekend": torch.tensor(d["weekend_id"].values),
            "tokens": torch.tensor(tokenize(d["loc_text"].values, vocab)),
            "y": torch.tensor(d["y"].values),
        }

    train_t, val_t, test_t = to_tensors(train_df), to_tensors(val_df), to_tensors(test_df)

    cat_sizes = {"day": day_enc.n_classes, "month": month_enc.n_classes, "hour": hour_enc.n_classes,
                 "prov": prov_enc.n_classes, "loc": loc_enc.n_classes, "weekend": 2}
    model = HybridClassifier(cat_sizes, vocab_size=len(vocab), n_out=len(class_names))

    log("\n## Training\n")
    model, hist = train_model(model, train_t, val_t, epochs=15)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    axes[0].plot(hist["train_loss"], label="train"); axes[0].plot(hist["val_loss"], label="val")
    axes[0].set_title("Hybrid: loss"); axes[0].legend()
    axes[1].plot(hist["train_acc"], label="train"); axes[1].plot(hist["val_acc"], label="val")
    axes[1].set_title("Hybrid: accuracy"); axes[1].legend()
    fig.tight_layout()
    fig.savefig(os.path.join(FIG_DIR, "14_hybrid_train_val_curves.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log("  saved figure -> outputs/figures/14_hybrid_train_val_curves.png")

    y_test = test_t.pop("y")
    model.eval()
    with torch.no_grad():
        logits = model(test_t)
    preds = logits.argmax(1).numpy()
    y_true = y_test.numpy()
    acc = accuracy_score(y_true, preds)
    f1 = f1_score(y_true, preds, average="macro")

    log(f"\n## Hybrid model -- test set performance\n")
    log(f"- Accuracy: {acc:.3f}")
    log(f"- Macro F1: {f1:.3f}")
    log("\n| Model | Accuracy | Macro F1 |")
    log("| --- | --- | --- |")
    log("| Majority baseline | 0.203 | ~0 |")
    log("| B1 tabular MLP | 0.380 | 0.283 |")
    log("| B2 GRU location text | 0.678 | 0.532 |")
    log(f"| **Hybrid (B1+B2 combined)** | **{acc:.3f}** | **{f1:.3f}** |")

    cm = confusion_matrix(y_true, preds, labels=range(len(class_names)))
    fig, ax = plt.subplots(figsize=(9, 8))
    sns.heatmap(cm, cmap="Blues", ax=ax, xticklabels=class_names, yticklabels=class_names, cbar_kws={"label": "count"})
    ax.set_xlabel("Predicted"); ax.set_ylabel("Actual"); ax.set_title("Hybrid model -- confusion matrix (test set)")
    plt.xticks(rotation=75, ha="right"); plt.yticks(rotation=0)
    fig.savefig(os.path.join(FIG_DIR, "15_hybrid_confusion_matrix.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    log("  saved figure -> outputs/figures/15_hybrid_confusion_matrix.png")

    torch.save(model.state_dict(), os.path.join(MODEL_DIR, "track_b3_hybrid.pt"))

    with open(os.path.join(LOG_DIR, "track_b_hybrid_metrics.json"), "w") as f:
        json.dump({"accuracy": acc, "macro_f1": f1}, f, indent=2)
    with open(os.path.join(ROOT, "outputs", "track_b_hybrid_results.md"), "w") as f:
        f.write("\n".join(log_lines))
    print("\nDone.")


if __name__ == "__main__":
    main()
