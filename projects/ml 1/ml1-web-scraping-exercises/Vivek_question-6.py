import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.feature_selection import SelectKBest, mutual_info_classif
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.svm import SVC
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.metrics import accuracy_score, f1_score

url = "https://raw.githubusercontent.com/subashgandyer/datasets/main/great_customers.csv"
df = pd.read_csv(url)
# droping duplicates
df = df.drop_duplicates()
df = df.iloc[:, 1:]

label_col = "great_customer_class"
X = df.drop(columns=[label_col])
y = df[label_col]

cols_num = X.select_dtypes(include=["number"]).columns
cols_cat = X.select_dtypes(exclude=["number"]).columns
# pipline for numerical features
pipeline_num = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("scaler", StandardScaler())
])
# pipline for categorical features
pipeline_cat = Pipeline([
    ("imputer", SimpleImputer(strategy="most_frequent")),
    ("encoder", OneHotEncoder(handle_unknown="ignore"))
])

preprocessor = ColumnTransformer([
    ("num", pipeline_num, cols_num),
    ("cat", pipeline_cat, cols_cat)
])

X_processed = preprocessor.fit_transform(X)
if hasattr(X_processed, "toarray"):
    X_processed = X_processed.toarray()

X_train, X_test, y_train, y_test = train_test_split(
    X_processed,
    y,
    test_size=0.20,
    random_state=42,
    stratify=y
)

selector = SelectKBest(
    score_func=mutual_info_classif,
    k=min(10, X_train.shape[1])
)
X_train = selector.fit_transform(X_train, y_train)
X_test = selector.transform(X_test)

models = {
    "Random Forest": RandomForestClassifier(n_estimators=200, random_state=42),
    "Support Vector Machine": SVC(kernel="rbf"),
    "Logistic Regression": LogisticRegression(max_iter=5000),
    "Naive Bayes": GaussianNB(),
    "KNN": KNeighborsClassifier(n_neighbors=5)
}

print("\n" + "=" * 60)
print("INDIVIDUAL MODELS")
print("=" * 60)

results = {}
for name, model in models.items():
    model.fit(X_train, y_train)
    predictions = model.predict(X_test)
    accuracy = accuracy_score(y_test, predictions)
    f1 = f1_score(y_test, predictions, average="weighted")
    results[name] = accuracy
    print(f"{name:<25} Accuracy = {accuracy:.4f} | F1 = {f1:.4f}")

print("\n" + "=" * 60)
print("ENSEMBLE MODEL (VOTING)")
print("=" * 60)

voting_model = VotingClassifier(
    estimators=[
        ("rf", RandomForestClassifier(n_estimators=200, random_state=42)),
        ("lr", LogisticRegression(max_iter=5000)),
        ("knn", KNeighborsClassifier(n_neighbors=5))
    ],
    voting="hard"
)
voting_model.fit(X_train, y_train)
ensemble_predictions = voting_model.predict(X_test)
ensemble_accuracy = accuracy_score(y_test, ensemble_predictions)
ensemble_f1 = f1_score(y_test, ensemble_predictions, average="weighted")

print(f"Voting Ensemble Accuracy = {ensemble_accuracy:.4f}")
print(f"Voting Ensemble F1 = {ensemble_f1:.4f}")

best_single = max(results.values())
print("\n" + "=" * 60)
print("COMPARISON")
print("=" * 60)
if ensemble_accuracy > best_single:
    print("Ensemble improved accuracy.")
elif ensemble_accuracy == best_single:
    print("Ensemble achieved same accuracy.")
else:
    print("Ensemble did not improve accuracy.")

print("Chosen evaluation metric: Weighted F1 Score")
print("Accuracy is also reported for comparison purposes.")