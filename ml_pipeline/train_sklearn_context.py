"""
CPU-Fast Scikit-Learn Auxiliary DTI Relevance & Subject-Context Classifier.
Runs out-of-the-box with installed scikit-learn + joblib/pickle without GPU requirements.
Evaluates strictly on company-disjoint train/test splits built by dataset_builder.py.
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
from typing import Any, Dict, List, Optional

from ml_pipeline.dataset_builder import build_company_disjoint_splits, build_context_samples_from_corpus


def train_and_evaluate_context_classifier(
    samples: Optional[List[Dict[str, Any]]] = None,
    output_model_path: Optional[str] = None,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Trains TF-IDF + LogisticRegression binary DTI relevance & multi-class context classifiers
    on company-disjoint splits and returns truthful out-of-sample test metrics.
    """
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
        from sklearn.pipeline import Pipeline
    except ImportError as exc:
        raise RuntimeError("scikit-learn is required for train_sklearn_context.py") from exc

    dataset = samples if samples is not None else build_context_samples_from_corpus()
    splits = build_company_disjoint_splits(dataset, val_ratio=0.15, test_ratio=0.20, seed=seed)
    train_data = splits["train"] + splits["val"]
    test_data = splits["test"]
    if not train_data or not test_data:
        return {"status": "INSUFFICIENT_DATA", "train_count": len(train_data), "test_count": len(test_data)}

    x_train = [str(r.get("segmented_text") or r.get("text") or "") for r in train_data]
    y_train_bin = [int(r.get("label", 0)) for r in train_data]
    y_train_ctx = [str(r.get("context_label") or "GENERAL_OPERATIONS") for r in train_data]

    x_test = [str(r.get("segmented_text") or r.get("text") or "") for r in test_data]
    y_test_bin = [int(r.get("label", 0)) for r in test_data]
    y_test_ctx = [str(r.get("context_label") or "GENERAL_OPERATIONS") for r in test_data]

    bin_pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000)),
            ("clf", LogisticRegression(max_iter=500, class_weight="balanced", random_state=seed)),
        ]
    )
    bin_pipe.fit(x_train, y_train_bin)
    y_pred_bin = [int(v) for v in bin_pipe.predict(x_test)]

    ctx_pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=8000)),
            ("clf", LogisticRegression(max_iter=500, class_weight="balanced", random_state=seed)),
        ]
    )
    ctx_pipe.fit(x_train, y_train_ctx)
    y_pred_ctx = [str(v) for v in ctx_pipe.predict(x_test)]

    metrics = {
        "status": "VALID",
        "train_count": len(train_data),
        "test_count": len(test_data),
        "train_tickers": sorted(set(splits["train_tickers"] + splits["val_tickers"])),
        "test_tickers": splits["test_tickers"],
        "binary_precision": round(float(precision_score(y_test_bin, y_pred_bin, zero_division=0)), 4),
        "binary_recall": round(float(recall_score(y_test_bin, y_pred_bin, zero_division=0)), 4),
        "binary_f1": round(float(f1_score(y_test_bin, y_pred_bin, zero_division=0)), 4),
        "binary_accuracy": round(float(accuracy_score(y_test_bin, y_pred_bin)), 4),
        "context_accuracy": round(float(accuracy_score(y_test_ctx, y_pred_ctx)), 4),
    }

    if output_model_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_model_path)), exist_ok=True)
        with open(output_model_path, "wb") as mf:
            pickle.dump(ctx_pipe, mf)
        metrics["saved_context_model_path"] = output_model_path

    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Train CPU TF-IDF + LogisticRegression context classifier.")
    parser.add_argument("--out", default="models/sklearn_context_clf.pkl", help="Where to save context .pkl model.")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    res = train_and_evaluate_context_classifier(output_model_path=args.out, seed=args.seed)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
