import time
import pandas as pd
import kagglehub
from kagglehub import KaggleDatasetAdapter
from sklearn.model_selection import train_test_split
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC

# using the dataset: "Behavioral Risk Factor Surveillance System (BRFSS)
survey_data = kagglehub.dataset_load(KaggleDatasetAdapter.PANDAS, "cdc/behavioral-risk-factor-surveillance-system", "2015.csv")
survey_data = survey_data.sample(n=10000, random_state=42)

label_col = "DIABETE3"
survey_data = survey_data.select_dtypes(include=['number']) # Keep only numeric
survey_data = survey_data.dropna(subset=[label_col])        # Target cannot have NaNs

feature_set = survey_data.drop(columns=[label_col])
feature_set = feature_set.dropna(axis=1, how="all")  # Drop columns that are entirely empty
target_values = survey_data[label_col]

x_train, x_test, y_train, y_test = train_test_split(feature_set, target_values, test_size=0.20, random_state=42)

candidate_models = {
    "Decision Tree": DecisionTreeClassifier(random_state=1),
    "Logistic Regression": LogisticRegression(max_iter=5000),
    "KNN": KNeighborsClassifier(),
    "Random Forest": RandomForestClassifier(random_state=1),
    "SVM": SVC()
}

runtime_log = {}

for algo, clf in candidate_models.items():
    
    model_pipeline = Pipeline([
        ("fill_missing", SimpleImputer(strategy="mean")), 
        ("normalize", StandardScaler()), 
        ("model", clf)
    ])
    
    start_clock = time.time()
    
    model_pipeline.fit(x_train, y_train)
    model_pipeline.predict(x_test)
    
    runtime_log[algo] = time.time() - start_clock

print("\nRuntime Leaderboard (Fastest to Slowest)")
print("-" * 50)

for rank, (name, elapsed) in enumerate(sorted(runtime_log.items(), key=lambda item: item[1]), 1):
    print(f"{rank}. {name:<20} | {elapsed:.5f} sec")