"""
Streamlit demo for the AASD 4011 group project:
"Customer Purchase Prediction Using Neural Networks" (Group Project)

This app loads the artifacts exported by the "Export for the Streamlit Demo"
section of anmolbook.ipynb.
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import streamlit as st
import torch
import torch.nn as nn

ARTIFACT_DIR = Path(__file__).parent / "anmol_demo_artifacts"

# ---------------------------------------------------------------------------
# Model definition — must match anmolbook.ipynb's RegularizedPurchaseModel
# ---------------------------------------------------------------------------
class RegularizedPurchaseModel(nn.Module):
    def __init__(self, input_size, dropout_rate=0.30):
        super().__init__()
        self.network = nn.Sequential(
            nn.Linear(input_size, 64),
            nn.ReLU(),
            nn.BatchNorm1d(64),
            nn.Dropout(dropout_rate),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.BatchNorm1d(32),
            nn.Dropout(dropout_rate),
            nn.Linear(32, 1),
            nn.Sigmoid()
        )

    def forward(self, x):
        return self.network(x)

@st.cache_resource
def load_artifacts():
    """Load the trained model, fitted scaler/encoder, and metadata once per session."""
    missing = [
        name
        for name in ["purchase_model.pt", "scaler.joblib", "encoder.joblib", "metadata.json"]
        if not (ARTIFACT_DIR / name).exists()
    ]
    if missing:
        return None, None, None, None, missing

    with (ARTIFACT_DIR / "metadata.json").open() as f:
        metadata = json.load(f)

    scaler = joblib.load(ARTIFACT_DIR / "scaler.joblib")
    encoder = joblib.load(ARTIFACT_DIR / "encoder.joblib")

    model = RegularizedPurchaseModel(input_size=metadata["input_size"])
    state_dict = torch.load(
        ARTIFACT_DIR / "purchase_model.pt", map_location="cpu", weights_only=True
    )
    model.load_state_dict(state_dict)
    model.eval()

    return model, scaler, encoder, metadata, []

def predict_probability(model, scaler, encoder, metadata, input_row: dict) -> float:
    num_cols = metadata["numerical_features"]
    cat_cols = metadata["categorical_features"]
    
    # Process numerical
    num_df = pd.DataFrame([{col: input_row[col] for col in num_cols}])
    num_processed = scaler.transform(num_df).astype(np.float32)
    
    # Process categorical
    cat_df = pd.DataFrame([{col: input_row[col] for col in cat_cols}])
    cat_processed = encoder.transform(cat_df).astype(np.float32)
    
    # Combine
    processed = np.hstack([num_processed, cat_processed])
    tensor_input = torch.tensor(processed, dtype=torch.float32)

    with torch.no_grad():
        probability = model(tensor_input).item()

    return probability

def main():
    st.set_page_config(page_title="Customer Purchase Prediction", page_icon="🛒")
    st.title("🛒 Customer Purchase Prediction")
    st.caption("AASD 4011 group project demo — Regularized Neural Network.")

    model, scaler, encoder, metadata, missing = load_artifacts()

    if missing:
        st.error(
            "Model artifacts not found. Make sure to run the export cell in "
            "`purchase_prediction.ipynb` first — it creates an `anmol_demo_artifacts/` folder "
            "containing:\n\n"
            + "\n".join(f"- `{name}`" for name in missing)
        )
        st.stop()

    with st.expander("About this model", expanded=False):
        st.markdown(
            f"""
- **Architecture:** Regularized Network (`{metadata['input_size']} → 64 → 32 → 1`) 
  with BatchNorm and Dropout.
- **Selected learning rate:** {metadata.get('selected_learning_rate', 'N/A')}
- **Decision threshold:** {metadata.get('threshold', 0.5)}
            """
        )

    st.subheader("Enter a hypothetical customer")

    numerical_ranges = {
        "Age": (18, 90, 35),
        "AnnualIncome": (0, 300_000, 60_000),
        "NumberOfPurchases": (0, 100, 5),
        "TimeSpentOnWebsite": (0, 500, 30),
        "CustomerTenureYears": (0, 30, 2),
        "LastPurchaseDaysAgo": (0, 365, 30),
        "LoyaltyProgram": (0, 1, 0),
        "DiscountsAvailed": (0, 50, 1),
        "SessionCount": (0, 200, 10),
        "CustomerSatisfaction": (1, 5, 3),
    }

    input_row = {}

    col1, col2 = st.columns(2)
    numerical_features = metadata["numerical_features"]
    half = (len(numerical_features) + 1) // 2

    for i, feature in enumerate(numerical_features):
        target_col = col1 if i < half else col2
        low, high, default = numerical_ranges.get(feature, (0, 100, 10))
        with target_col:
            input_row[feature] = st.number_input(
                feature, min_value=float(low), max_value=float(high),
                value=float(default), step=1.0,
            )

    st.markdown("---")
    col3, col4 = st.columns(2)
    categorical_features = metadata["categorical_features"]
    half_cat = (len(categorical_features) + 1) // 2

    for i, feature in enumerate(categorical_features):
        target_col = col3 if i < half_cat else col4
        options = metadata["categories"].get(feature, [])
        with target_col:
            input_row[feature] = st.selectbox(feature, options=options)

    st.markdown("---")

    if st.button("Predict purchase probability", type="primary"):
        probability = predict_probability(model, scaler, encoder, metadata, input_row)
        will_purchase = probability >= metadata.get("threshold", 0.5)

        st.metric("Predicted purchase probability", f"{probability:.1%}")
        if will_purchase:
            st.success(f"Prediction: **Purchase** (probability ≥ {metadata.get('threshold', 0.5):.0%} threshold)")
        else:
            st.info(f"Prediction: **No purchase** (probability < {metadata.get('threshold', 0.5):.0%} threshold)")

    example_csv = ARTIFACT_DIR / "validation_example.csv"
    expected_json = ARTIFACT_DIR / "expected_prediction.json"
    if example_csv.exists() and expected_json.exists():
        with st.expander("Sanity check: reproduce the notebook's own validation example"):
            example_row = pd.read_csv(example_csv).iloc[0].to_dict()
            with expected_json.open() as f:
                expected = json.load(f)["probability"]

            app_probability = predict_probability(model, scaler, encoder, metadata, example_row)

            st.write("Input row (from the notebook's validation set):")
            st.json(example_row)
            st.write(f"Notebook's recorded probability: **{expected:.4f}**")
            st.write(f"This app's probability for the same row: **{app_probability:.4f}**")
            if abs(app_probability - expected) < 1e-4:
                st.success("Match — this example agrees within 0.0001 probability.")
            else:
                st.warning("Mismatch — check that artifacts came from the same training run.")

if __name__ == "__main__":
    main()
