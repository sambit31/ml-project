import json
import time
from pathlib import Path

import joblib
import pandas as pd

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "dataset" / "processed"
ARTIFACT_DIR = BASE_DIR / "artifacts"
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

LABELS = ["SUPPORTS", "REFUTES", "NOT ENOUGH INFO"]


def load_split(name):
    path = DATA_DIR / f"{name}.csv"
    df = pd.read_csv(path)

    df = df.dropna(subset=["claim", "evidence", "label"])

    texts = (
        "CLAIM: " + df["claim"].astype(str)
        + " EVIDENCE: " + df["evidence"].astype(str)
    )

    return texts, df["label"].astype(str)


def main():
    print("Loading datasets...")

    X_train, y_train = load_split("train")
    X_val, y_val = load_split("validation")
    X_test, y_test = load_split("test")

    print("Training records:", len(X_train))
    print("Validation records:", len(X_val))
    print("Test records:", len(X_test))

    print("\nBuilding TF-IDF features...")

    vectorizer = FeatureUnion([
        (
            "word",
            TfidfVectorizer(
                ngram_range=(1, 2),
                max_features=50000,
                sublinear_tf=True,
                min_df=2,
            ),
        ),
        (
            "char",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(3, 5),
                max_features=20000,
                sublinear_tf=True,
                min_df=2,
            ),
        ),
    ])

    start = time.time()

    X_train_vec = vectorizer.fit_transform(X_train)
    X_val_vec = vectorizer.transform(X_val)
    X_test_vec = vectorizer.transform(X_test)

    print("Feature extraction completed.")
    print("Training matrix:", X_train_vec.shape)
    print("Feature extraction time:", round(time.time() - start, 2), "seconds")

    candidates = {
        "LogisticRegression": LogisticRegression(
    max_iter=300,
    class_weight="balanced",
    solver="lbfgs",
    random_state=42,
    ),
        "LinearSVC": LinearSVC(
            class_weight="balanced",
            random_state=42,
            max_iter=3000,
        ),
    }

    results = []

    for name, model in candidates.items():
        print(f"\nTraining {name}...")

        start = time.time()
        model.fit(X_train_vec, y_train)

        val_predictions = model.predict(X_val_vec)

        accuracy = accuracy_score(y_val, val_predictions)
        macro_f1 = f1_score(
            y_val,
            val_predictions,
            average="macro",
        )

        elapsed = round(time.time() - start, 2)

        print("Validation accuracy:", round(accuracy, 4))
        print("Validation macro F1:", round(macro_f1, 4))
        print("Training time:", elapsed, "seconds")

        results.append({
            "name": name,
            "model": model,
            "accuracy": accuracy,
            "macro_f1": macro_f1,
            "time_seconds": elapsed,
        })

    best = max(results, key=lambda item: item["macro_f1"])

    print("\nSelected model:", best["name"])
    print("\nEvaluating selected model on test set...")

    test_predictions = best["model"].predict(X_test_vec)

    test_accuracy = accuracy_score(y_test, test_predictions)
    test_macro_f1 = f1_score(
        y_test,
        test_predictions,
        average="macro",
    )

    print("\nTest accuracy:", round(test_accuracy, 4))
    print("Test macro F1:", round(test_macro_f1, 4))

    print("\nClassification report:")
    print(
        classification_report(
            y_test,
            test_predictions,
            labels=LABELS,
            zero_division=0,
        )
    )

    print("Confusion matrix:")
    print(confusion_matrix(y_test, test_predictions, labels=LABELS))

    artifact_path = ARTIFACT_DIR / "evidence_classifier.joblib"

    joblib.dump({
        "vectorizer": vectorizer,
        "model": best["model"],
        "model_name": best["name"],
        "labels": LABELS,
    }, artifact_path)

    metrics = {
        "selected_model": best["name"],
        "validation_results": [
            {
                "model": item["name"],
                "accuracy": item["accuracy"],
                "macro_f1": item["macro_f1"],
                "time_seconds": item["time_seconds"],
            }
            for item in results
        ],
        "test_accuracy": test_accuracy,
        "test_macro_f1": test_macro_f1,
        "classification_report": classification_report(
            y_test,
            test_predictions,
            labels=LABELS,
            zero_division=0,
            output_dict=True,
        ),
        "confusion_matrix": confusion_matrix(
            y_test,
            test_predictions,
            labels=LABELS,
        ).tolist(),
    }

    with open(
        ARTIFACT_DIR / "evaluation_metrics.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(metrics, file, indent=4)

    print("\nModel saved:", artifact_path)
    print("Metrics saved:", ARTIFACT_DIR / "evaluation_metrics.json")
    print("\nTraining and evaluation completed!")


if __name__ == "__main__":
    main()
