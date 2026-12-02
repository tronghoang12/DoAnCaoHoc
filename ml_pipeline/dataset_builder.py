"""
Company-Disjoint Dataset Builder for PhoBERT-DTI Relevance & Context Classification.
Guarantees zero company/ticker overlap across train, validation, and test splits so
evaluation reflects generalization to unseen annual reports rather than boilerplate memorization.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from backend.nlp_phobert_ner import BENCHMARK_CORPUS, classify_chunk_context, segment_vietnamese_words


def load_jsonl(path: str) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    if not os.path.isfile(path):
        return records
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def save_jsonl(path: str, records: List[Dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def build_company_disjoint_splits(
    samples: List[Dict[str, Any]],
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Partitions labeled samples by `ticker` (or `company_id`) so all passages from a
    company reside in exactly one split (train, val, or test). Raises ValueError on empty input.
    """
    if not samples:
        raise ValueError("Cannot build company-disjoint splits from an empty sample list.")

    by_company: Dict[str, List[Dict[str, Any]]] = {}
    for idx, item in enumerate(samples):
        comp = str(
            item.get("ticker")
            or item.get("company_id")
            or item.get("report_id")
            or f"GROUP_{idx}"
        ).strip().upper()
        by_company.setdefault(comp, []).append(dict(item))

    tickers = sorted(by_company.keys())
    rng = random.Random(seed)
    rng.shuffle(tickers)

    n_comp = len(tickers)
    if n_comp >= 3:
        n_test = max(1, int(round(n_comp * test_ratio)))
        n_val = max(1, int(round(n_comp * val_ratio)))
        if n_test + n_val >= n_comp:
            n_test = 1
            n_val = 1
        test_tickers = set(tickers[:n_test])
        val_tickers = set(tickers[n_test : n_test + n_val])
        train_tickers = set(tickers[n_test + n_val :])
    elif n_comp == 2:
        train_tickers = {tickers[0]}
        val_tickers = set()
        test_tickers = {tickers[1]}
    else:
        train_tickers = set(tickers)
        val_tickers = set()
        test_tickers = set()

    assert len(train_tickers & test_tickers) == 0
    assert len(val_tickers & test_tickers) == 0

    train = [rec for tk in sorted(train_tickers) for rec in by_company[tk]]
    val = [rec for tk in sorted(val_tickers) for rec in by_company[tk]]
    test = [rec for tk in sorted(test_tickers) for rec in by_company[tk]]

    return {
        "train": train,
        "val": val,
        "test": test,
        "train_tickers": sorted(train_tickers),
        "val_tickers": sorted(val_tickers),
        "test_tickers": sorted(test_tickers),
    }


def build_context_samples_from_corpus(
    extra_samples: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """
    Builds balanced labeled samples combining BENCHMARK_CORPUS with explicit macro/B2B
    hard-negative cases tagged with distinct synthetic company IDs for offline evaluation.
    """
    base: List[Dict[str, Any]] = []
    for idx, item in enumerate(BENCHMARK_CORPUS):
        text = str(item.get("text", "")).strip()
        label = int(item.get("label", 0))
        ctx = classify_chunk_context(text)
        ticker = f"BENCH_{idx % 8:02d}"
        base.append(
            {
                "ticker": ticker,
                "text": text,
                "segmented_text": segment_vietnamese_words(text),
                "label": label,
                "context_label": "INTERNAL_DX" if label == 1 else ctx["context_label"],
                "source": "benchmark_corpus",
            }
        )

    hard_negatives = [
        ("MACRO_01", "Kinh tế vĩ mô thế giới biến động mạnh, tăng trưởng GDP đạt 6,8% theo chỉ đạo của Chính phủ về chuyển đổi số quốc gia.", "MACRO_INDUSTRY_BOILERPLATE"),
        ("MACRO_02", "Trong bối cảnh toàn ngành ngân hàng nói chung chuyển mình theo xu hướng thế giới, lạm phát toàn cầu dần hạ nhiệt.", "MACRO_INDUSTRY_BOILERPLATE"),
        ("B2B_01", "Công ty đã trúng thầu gói thầu và ký hợp đồng cung cấp giải pháp cho khách hàng Sở Thông tin trị giá 240 tỷ đồng.", "VENDOR_B2B_CONTRACT"),
        ("B2B_02", "Hoàn tất nghiệm thu bàn giao cho chủ đầu tư dự án giao thông thông minh, ghi nhận doanh thu từ hợp đồng thiết bị 115 tỷ đồng.", "VENDOR_B2B_CONTRACT"),
        ("ACCT_01", "Trích khấu hao tài sản cố định hữu hình và dự phòng nợ phải thu khó đòi theo chuẩn mực kế toán Việt Nam.", "ACCOUNTING_AUDIT_NOISE"),
    ]
    for tk, txt, ctx_lbl in hard_negatives:
        base.append(
            {
                "ticker": tk,
                "text": txt,
                "segmented_text": segment_vietnamese_words(txt),
                "label": 0,
                "context_label": ctx_lbl,
                "source": "hard_negative_template",
            }
        )

    if extra_samples:
        for item in extra_samples:
            txt = str(item.get("text", "")).strip()
            if not txt:
                continue
            base.append(
                {
                    "ticker": str(item.get("ticker") or "EXT_01").upper(),
                    "text": txt,
                    "segmented_text": segment_vietnamese_words(txt),
                    "label": int(item.get("label", 0)),
                    "context_label": str(item.get("context_label") or classify_chunk_context(txt)["context_label"]),
                    "source": str(item.get("source") or "external"),
                }
            )
    return base


def export_silver_and_gold_dataset(
    db_path: str,
    output_dir: str,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Exports human-reviewed (gold) evidence spans + silver filtered chunks from SQLite alongside
    BENCHMARK_CORPUS into company-disjoint JSONL files (`train.jsonl`, `val.jsonl`, `test.jsonl`).
    """
    extracted: List[Dict[str, Any]] = []
    if db_path and os.path.isfile(db_path):
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT r.ticker, r.fiscal_year, i.field_code, i.evidence_quote,
                       i.score_final, i.expert_score, i.expert_review_status
                FROM indicator_scores i
                JOIN reports r ON r.report_id = i.report_id
                WHERE i.evidence_quote IS NOT NULL AND length(trim(i.evidence_quote)) >= 25
                """
            ).fetchall()
            for row in rows:
                quote = str(row["evidence_quote"]).strip()
                exp = row["expert_score"]
                final_s = row["score_final"]
                eff_score = exp if exp is not None else final_s
                label = 1 if (eff_score is not None and int(round(float(eff_score))) > 0) else 0
                extracted.append(
                    {
                        "ticker": str(row["ticker"] or "UNKNOWN").upper(),
                        "fiscal_year": row["fiscal_year"],
                        "field_code": row["field_code"],
                        "text": quote,
                        "segmented_text": segment_vietnamese_words(quote),
                        "label": label,
                        "dti_score": int(round(float(eff_score))) if eff_score is not None else 0,
                        "context_label": "INTERNAL_DX" if label == 1 else classify_chunk_context(quote)["context_label"],
                        "source": "gold_reviewed" if str(row["expert_review_status"] or "").upper() in {"CONFIRMED", "OVERRIDDEN"} else "silver_db",
                    }
                )
        finally:
            conn.close()

    all_samples = build_context_samples_from_corpus(extracted)
    splits = build_company_disjoint_splits(
        all_samples, val_ratio=val_ratio, test_ratio=test_ratio, seed=seed
    )

    os.makedirs(output_dir, exist_ok=True)
    save_jsonl(os.path.join(output_dir, "train.jsonl"), splits["train"])
    save_jsonl(os.path.join(output_dir, "val.jsonl"), splits["val"])
    save_jsonl(os.path.join(output_dir, "test.jsonl"), splits["test"])

    manifest = {
        "total_samples": len(all_samples),
        "db_samples_count": len(extracted),
        "train_count": len(splits["train"]),
        "val_count": len(splits["val"]),
        "test_count": len(splits["test"]),
        "train_tickers": splits["train_tickers"],
        "val_tickers": splits["val_tickers"],
        "test_tickers": splits["test_tickers"],
        "disjoint_verified": (
            len(set(splits["train_tickers"]) & set(splits["test_tickers"])) == 0
            and len(set(splits["val_tickers"]) & set(splits["test_tickers"])) == 0
        ),
    }
    with open(os.path.join(output_dir, "dataset_manifest.json"), "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, ensure_ascii=False, indent=2)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Build company-disjoint DTI datasets for PhoBERT training.")
    parser.add_argument("--db", default="db/ai_bao_cao_chuyen_doi.sqlite", help="Path to SQLite database.")
    parser.add_argument("--out", default="data/ml_datasets", help="Output directory for JSONL splits.")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    manifest = export_silver_and_gold_dataset(args.db, args.out, seed=args.seed)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
