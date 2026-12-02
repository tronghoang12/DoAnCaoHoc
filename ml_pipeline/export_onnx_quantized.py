"""
Exports a fine-tuned PhoBERT Transformers checkpoint to ONNX and dynamically quantizes
to INT8 (`onnxruntime`) so desktop Windows CPU deployments run neural PhoBERT fast without GPU.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from typing import Any, Dict


def export_and_quantize_phobert(
    ckpt_dir: str,
    output_dir: str = "models/phobert_dti_int8",
    max_length: int = 256,
) -> Dict[str, Any]:
    if not os.path.isdir(ckpt_dir):
        raise FileNotFoundError(f"PhoBERT checkpoint directory not found: {ckpt_dir}")

    try:
        import numpy as np  # type: ignore
        import onnxruntime as ort  # type: ignore
        from onnxruntime.quantization import QuantType, quantize_dynamic  # type: ignore
        import torch  # type: ignore
        from transformers import AutoModelForSequenceClassification, AutoTokenizer  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "ONNX export & quantization requires torch, transformers, and onnxruntime. "
            "Install missing packages before running export_onnx_quantized.py."
        ) from exc

    os.makedirs(output_dir, exist_ok=True)
    fp32_onnx = os.path.join(output_dir, "model_fp32.onnx")
    int8_onnx = os.path.join(output_dir, "model.onnx")

    tokenizer = AutoTokenizer.from_pretrained(ckpt_dir)
    model = AutoModelForSequenceClassification.from_pretrained(ckpt_dir)
    model.eval()

    dummy = tokenizer(
        "Ngân hàng đã triển khai chuyển đổi số toàn diện và vận hành Data Warehouse.",
        return_tensors="pt",
        truncation=True,
        max_length=min(max_length, 64),
        padding="max_length",
    )
    torch.onnx.export(
        model,
        (dummy["input_ids"], dummy["attention_mask"]),
        fp32_onnx,
        input_names=["input_ids", "attention_mask"],
        output_names=["logits"],
        dynamic_axes={
            "input_ids": {0: "batch", 1: "seq"},
            "attention_mask": {0: "batch", 1: "seq"},
            "logits": {0: "batch"},
        },
        opset_version=14,
    )

    quantize_dynamic(fp32_onnx, int8_onnx, weight_type=QuantType.QInt8)
    tokenizer.save_pretrained(output_dir)

    # Export flat vocab map if fast tokenizer vocab.json not emitted directly
    vocab_json_path = os.path.join(output_dir, "vocab.json")
    if not os.path.isfile(vocab_json_path) and hasattr(tokenizer, "get_vocab"):
        with open(vocab_json_path, "w", encoding="utf-8") as vf:
            json.dump(tokenizer.get_vocab(), vf, ensure_ascii=False)

    # Verify ONNX INT8 inference latency & shape on CPUExecutionProvider
    sess = ort.InferenceSession(int8_onnx, providers=["CPUExecutionProvider"])
    t0 = time.perf_counter()
    ort_out = sess.run(
        None,
        {
            "input_ids": dummy["input_ids"].numpy().astype(np.int64),
            "attention_mask": dummy["attention_mask"].numpy().astype(np.int64),
        },
    )
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    size_mb = round(os.path.getsize(int8_onnx) / (1024.0 * 1024.0), 2)

    if os.path.isfile(fp32_onnx):
        os.remove(fp32_onnx)

    manifest = {
        "source_checkpoint": ckpt_dir,
        "onnx_model_path": int8_onnx,
        "quantization": "INT8_DYNAMIC",
        "size_mb": size_mb,
        "cpu_verify_latency_ms": latency_ms,
        "output_shape": list(ort_out[0].shape),
    }
    with open(os.path.join(output_dir, "onnx_manifest.json"), "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, ensure_ascii=False, indent=2)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Export and INT8-quantize PhoBERT checkpoint for CPU ONNXRuntime.")
    parser.add_argument("--ckpt", default="models/phobert_dti_ckpt")
    parser.add_argument("--out", default="models/phobert_dti_int8")
    args = parser.parse_args()
    res = export_and_quantize_phobert(args.ckpt, args.out)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
