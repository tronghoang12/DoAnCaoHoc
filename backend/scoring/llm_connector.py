"""Pillar-Grouped RAG Prompt Builder and Multi-Mode External LLM Connector (Ollama / Gemini / OpenAI)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from backend.dti_schema import INDUSTRIES, get_pillar_by_code

def build_pillar_prompt(
    pillar_code: str,
    indicators: List[Dict[str, Any]],
    retrieved_chunks_by_field: Dict[str, List[Dict[str, Any]]],
    company_info: Dict[str, Any],
) -> str:
    """
    Builds the structured Vietnamese RAG prompt for a pillar (3 indicators)
    enforcing Rubric 0-3 scoring rules and verbatim evidence quoting.
    """
    pillar_obj = get_pillar_by_code(pillar_code) or {"pillar_code": pillar_code, "pillar_name": pillar_code}
    comp_name = company_info.get("company_name", "Doanh nghiệp")
    ticker = company_info.get("ticker", "N/A")
    industry_id = company_info.get("industry_id", "NH")
    industry_name = INDUSTRIES.get(industry_id, industry_id)
    fiscal_year = company_info.get("fiscal_year", 2024)

    ind_lines: List[str] = []
    evidence_lines: List[str] = []

    for ind in indicators:
        fc = ind["field_code"]
        rubric = ind.get("rubric", {})
        ind_lines.append(
            f"- [{fc}] {ind['field_name']}:\n"
            f"  + Câu hỏi kiểm chứng: {ind.get('verification_question', '')}\n"
            f"  + Mức 0: {rubric.get(0, 'Chưa đề cập')}\n"
            f"  + Mức 1: {rubric.get(1, 'Định hướng / Kế hoạch')}\n"
            f"  + Mức 2: {rubric.get(2, 'Đang triển khai / Vận hành từng phần')}\n"
            f"  + Mức 3: {rubric.get(3, 'Vận hành hiệu quả / Có minh chứng định lượng')}"
        )

        chunks = retrieved_chunks_by_field.get(fc, [])[:3]
        if not chunks:
            evidence_lines.append(f"=== BẰNG CHỨNG CHO {fc}: Không tìm thấy đoạn văn liên quan ===")
        else:
            evidence_lines.append(f"=== BẰNG CHỨNG TRUY XUẤT CHO {fc} ===")
            for ch in chunks:
                evidence_lines.append(
                    f"[Chunk: {ch.get('chunk_id')} | Trang {ch.get('page_no')} | Độ khớp RAG: {ch.get('retrieval_score', 0):.2f}]\n"
                    f"{ch.get('text', '')}"
                )

    prompt = (
        f"Bạn là Chuyên gia Kiểm toán và Đánh giá Chuyển đổi số Quốc gia (theo Quyết định 2158/QĐ-BTTTT).\n"
        f"Nhiệm vụ: Phân tích Báo cáo thường niên năm {fiscal_year} của {comp_name} (Mã CK: {ticker}, Ngành: {industry_name}) "
        f"cho Trụ cột {pillar_obj['pillar_code']} - {pillar_obj['pillar_name']}.\n\n"
        f"QUY TẮC CHẤM ĐIỂM RUBRIC 0-3 BẮT BUỘC:\n"
        f"1. Tuyệt đối KHÔNG suy diễn ngoài văn bản truy xuất. Mọi điểm > 0 phải trích dẫn NGUYÊN VĂN (verbatim substring) câu bằng chứng trong `evidence_quote` kèm `page_no`.\n"
        f"2. Mức 3 bắt buộc phải có số liệu định lượng cụ thể (METRIC_NUM: %, tỷ đồng, triệu người dùng...) đi kèm hệ thống/vận hành thực tế.\n"
        f"3. Mức 2 khi đã triển khai hệ thống/bộ máy (TECH_SYS / ORG_ROLE) nhưng chưa công bố số liệu định lượng kết quả.\n"
        f"4. Mức 1 khi mới dừng ở định hướng, lộ trình, dự kiến, kế hoạch trong tương lai (PLAN_KW).\n"
        f"5. Mức 0 khi không có thông tin liên quan trong báo cáo.\n\n"
        f"DANH SÁCH 03 CHỈ BÁO CẦN ĐÁNH GIÁ:\n"
        + "\n".join(ind_lines)
        + "\n\nCÁC ĐOẠN VĂN BẢN TRUY XUẤT TỪ BÁO CÁO PDF (HYBRID RAG):\n"
        + "\n\n".join(evidence_lines)
        + "\n\nHãy trả về kết quả định dạng JSON chuẩn với khóa `evaluations` là danh sách gồm 3 phần tử ứng với 3 chỉ báo trên, "
        "mỗi phần tử gồm: `field_code`, `score_suggested` (0..3), `evidence_quote` (trích nguyên văn từ chunk), `page_no` (số nguyên), `chunk_id`, `rationale` (giải thích tiếng Việt ngắn gọn)."
    )
    return prompt


def _call_external_llm_pillar(
    prompt: str,
    mode: str,
    llm_config: Optional[Dict[str, Any]] = None,
) -> Optional[List[Dict[str, Any]]]:
    """
    Optional REST connector for `online` (Gemini / OpenAI compatible) or `local_ollama`
    (http://localhost:11434/api/generate). Gracefully returns None on any error/timeout
    so the caller seamlessly falls back to `local_builtin`.
    """
    cfg = dict(llm_config or {})
    if mode == "local_ollama" and not cfg.get("base_url"):
        env_ollama = os.environ.get("OLLAMA_BASE_URL", "").strip()
        if env_ollama:
            cfg["base_url"] = env_ollama.rstrip("/") + "/api/generate" if not env_ollama.endswith("/api/generate") else env_ollama
    if mode == "online" and not cfg.get("api_key"):
        model_hint = str(cfg.get("model_name") or "").lower()
        if "gpt" in model_hint:
            cfg["api_key"] = os.environ.get("OPENAI_API_KEY", "").strip()
        else:
            cfg["api_key"] = os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("OPENAI_API_KEY", "").strip()

    try:
        if mode == "local_ollama":
            model_name = cfg.get("model_name") or os.environ.get("OLLAMA_MODEL_NAME", "qwen2.5:7b")
            url = cfg.get("base_url") or "http://localhost:11434/api/generate"
            payload = json.dumps(
                {
                    "model": model_name,
                    "prompt": prompt,
                    "format": "json",
                    "stream": False,
                    "options": {"temperature": 0.0},
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
            )
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                parsed = json.loads(body.get("response", "{}"))
                if isinstance(parsed, dict) and isinstance(parsed.get("evaluations"), list):
                    return parsed["evaluations"]

        elif mode == "online" and cfg.get("api_key"):
            api_key = str(cfg["api_key"]).strip()
            model_name = cfg.get("model_name") or os.environ.get("LLM_ONLINE_MODEL", "gemini-2.5-flash")
            if "gpt" in model_name.lower():
                url = "https://api.openai.com/v1/chat/completions"
                payload = json.dumps(
                    {
                        "model": model_name,
                        "temperature": 0.0,
                        "response_format": {"type": "json_object"},
                        "messages": [{"role": "user", "content": prompt}],
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {api_key}",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    content = body["choices"][0]["message"]["content"]
                    parsed = json.loads(content)
                    if isinstance(parsed.get("evaluations"), list):
                        return parsed["evaluations"]
            else:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
                payload = json.dumps(
                    {
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": 0.0,
                            "responseMimeType": "application/json",
                        },
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    text_out = body["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(text_out)
                    if isinstance(parsed.get("evaluations"), list):
                        return parsed["evaluations"]
    except Exception:
        return None
    return None
