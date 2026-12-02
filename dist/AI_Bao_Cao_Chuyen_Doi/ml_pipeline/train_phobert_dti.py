"""
Reproducible Fine-Tuning Script for vinai/phobert-base-v2 on Company-Disjoint DTI Splits.
Intended for GPU environments (Colab / CUDA workstation) with torch & transformers installed.
"""

from __future__ import annotations

import argparse
import json
import os
from typing import Any, Dict, List

from ml_pipeline.dataset_builder import load_jsonl


def _require_training_deps() -> Any:
    try:
        import numpy as np  # type: ignore
        import torch  # type: ignore
        from transformers import (  # type: ignore
            AutoModelForSequenceClassification,
            AutoTokenizer,
            Trainer,
            TrainingArguments,
        )
        return np, torch, AutoModelForSequenceClassification, AutoTokenizer, Trainer, TrainingArguments
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch and HuggingFace Transformers are required for PhoBERT fine-tuning. "
            "Install via: pip install torch transformers accelerate"
        ) from exc


class _TorchTextDataset:
    def __init__(self, encodings: Dict[str, Any], labels: List[int]):
        self.encodings = encodings
        self.labels = labels

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        import torch  # type: ignore

        item = {key: torch.tensor(val[idx]) for key, val in self.encodings.items()}
        item["labels"] = torch.tensor(self.labels[idx], dtype=torch.long)
        return item


def train_phobert_classifier(
    train_path: str,
    val_path: str,
    output_dir: str = "models/phobert_dti_ckpt",
    base_model: str = "vinai/phobert-base-v2",
    epochs: int = 5,
    batch_size: int = 16,
    learning_rate: float = 2e-5,
    max_length: int = 256,
) -> Dict[str, Any]:
    np, torch, AutoModelForSequenceClassification, AutoTokenizer, Trainer, TrainingArguments = (
        _require_training_deps()
    )

    train_records = load_jsonl(train_path)
    val_records = load_jsonl(val_path)
    if not train_records:
        raise ValueError(f"Empty training split at: {train_path}")

    tokenizer = AutoTokenizer.from_pretrained(base_model)
    model = AutoModelForSequenceClassification.from_pretrained(base_model, num_labels=2)

    train_texts = [str(r.get("segmented_text") or r.get("text") or "") for r in train_records]
    train_labels = [int(r.get("label", 0)) for r in train_records]
    train_enc = tokenizer(train_texts, truncation=True, padding=True, max_length=max_length)
    train_ds = _TorchTextDataset(train_enc, train_labels)

    val_ds = None
    if val_records:
        val_texts = [str(r.get("segmented_text") or r.get("text") or "") for r in val_records]
        val_labels = [int(r.get("label", 0)) for r in val_records]
        val_enc = tokenizer(val_texts, truncation=True, padding=True, max_length=max_length)
        val_ds = _TorchTextDataset(val_enc, val_labels)

    def _compute_metrics(eval_pred: Any) -> Dict[str, float]:
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=-1)
        tp = int(((preds == 1) & (labels == 1)).sum())
        fp = int(((preds == 1) & (labels == 0)).sum())
        fn = int(((preds == 0) & (labels == 1)).sum())
        prec = tp / max(1, tp + fp)
        rec = tp / max(1, tp + fn)
        f1 = (2 * prec * rec / max(1e-9, prec + rec)) if (prec + rec) > 0 else 0.0
        acc = float((preds == labels).mean())
        return {"precision": prec, "recall": rec, "f1": f1, "accuracy": acc}

    training_args = TrainingArguments(
        output_dir=output_dir,
        num_train_epochs=epochs,
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size,
        learning_rate=learning_rate,
        evaluation_strategy="epoch" if val_ds is not None else "no",
        save_strategy="epoch",
        load_best_model_at_end=(val_ds is not None),
        metric_for_best_model="f1",
        logging_steps=20,
        save_total_limit=2,
        fp16=torch.cuda.is_available(),
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        compute_metrics=_compute_metrics,
    )
    trainer.train()
    os.makedirs(output_dir, exist_ok=True)
    trainer.save_model(output_dir)
    tokenizer.save_pretrained(output_dir)
    eval_res = trainer.evaluate() if val_ds is not None else {"status": "trained_without_val"}
    with open(os.path.join(output_dir, "training_metrics.json"), "w", encoding="utf-8") as mf:
        json.dump(eval_res, mf, ensure_ascii=False, indent=2)
    return eval_res


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune PhoBERT on DTI binary relevance dataset.")
    parser.add_argument("--train", default="data/ml_datasets/train.jsonl")
    parser.add_argument("--val", default="data/ml_datasets/val.jsonl")
    parser.add_argument("--out", default="models/phobert_dti_ckpt")
    parser.add_argument("--model", default="vinai/phobert-base-v2")
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch_size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=2e-5)
    args = parser.parse_args()
    metrics = train_phobert_classifier(
        train_path=args.train,
        val_path=args.val,
        output_dir=args.out,
        base_model=args.model,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.lr,
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
