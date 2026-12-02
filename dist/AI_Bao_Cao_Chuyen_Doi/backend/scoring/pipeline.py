"""End-to-End 18-Indicator Local Multi-Chunk Scoring & Full Annual Report Analysis Pipeline."""

from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional

from backend.document.extractors import chunk_report_pages
from backend.dti_schema import (
    FIELD_CODES_18,
    INDICATORS_18,
    INDUSTRIES,
    MATURITY_LABELS,
    PILLARS,
)
from backend.metrics.reliability import (
    compute_field_reliability,
    compute_quote_match_score,
    compute_report_reliability,
)
from backend.metrics.weights import (
    compute_combined_weights_18,
    compute_default_ahp_weights_18,
    compute_dti_ar_score,
)
from backend.nlp.context_classifier import classify_chunk_context
from backend.nlp.ner import extract_dti_entities
from backend.nlp.relevance_filter import PhoBERTFilter
from backend.scoring.llm_connector import _call_external_llm_pillar, build_pillar_prompt
from backend.scoring.modality import _select_verbatim_evidence_quote, classify_evidence_modality
from backend.scoring.retriever import HybridRAGRetriever

def _score_indicator_local_builtin(
    indicator: Dict[str, Any],
    retrieved_chunks: List[Dict[str, Any]],
    industry_id: str,
) -> Dict[str, Any]:
    """
    Deterministic, rubric-verified local scoring engine (Layer 3 fallback / local_builtin).
    Inspects the top retrieved chunk, extracts a verbatim evidence_quote, classifies
    sentence modality/temporality (`classify_evidence_modality`), and assigns score 0, 1, 2, or 3
    according to Decision 2158 rubric without artificial floor boosting.
    """
    field_code = indicator["field_code"]
    field_name = indicator["field_name"]

    if not retrieved_chunks:
        empty_rationale = f"Không tìm thấy đoạn văn bản nào trong báo cáo đề cập đến chỉ báo {field_code} ({field_name})."
        return {
            "field_code": field_code,
            "score_suggested": 0,
            "evidence_quote": "",
            "page_no": None,
            "chunk_id": "",
            "section_title": "",
            "source_chunk_text": "",
            "detected_entities": {"TECH_SYS": [], "ORG_ROLE": [], "PLAN_KW": [], "METRIC_NUM": [], "TARGET_NUM": []},
            "retrieval_score": 0.0,
            "phobert_prob": 0.0,
            "pdf_page_quality": 1.0,
            "evidence_modality": "NO_EVIDENCE",
            "evidence_state": "NO_EVIDENCE",
            "status_flag": "NO_EVIDENCE",
            "rationale": empty_rationale,
        }

    first_chunk = retrieved_chunks[0]
    top_ret = float(first_chunk.get("retrieval_score", 0.0))
    top_prob = float(first_chunk.get("phobert_prob", 0.0))
    raw_top_qual = first_chunk.get("text_quality")
    if raw_top_qual is None:
        raw_top_qual = first_chunk.get("ocr_confidence")
    top_page_qual = float(raw_top_qual) if raw_top_qual is not None else 1.0

    # Evaluate Top-3 retrieved chunks so multi-page evidence is aggregated rather than
    # relying blindly on retrieved_chunks[0] (fixes QM_ZERO_CHUNK_SUPPRESSION & multi-page miss).
    candidates: List[Dict[str, Any]] = []
    suppressed_reason = ""
    for rank_idx, cand in enumerate(retrieved_chunks[:3]):
        c_ret = float(cand.get("retrieval_score", 0.0))
        c_sem = float(cand.get("semantic_overlap_score", 0.0))
        c_prob = float(cand.get("phobert_prob", 0.0))
        c_text = str(cand.get("text", ""))
        if c_ret < 0.20 or c_sem < 0.12:
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = f"độ khớp ngữ nghĩa RAG = {c_ret:.2f} < ngưỡng 0.20"
            continue
        if c_prob < 0.30 and c_sem < 0.25:
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = f"xác suất lọc PhoBERT = {c_prob:.2f} và độ khớp từ khóa = {c_sem:.2f} thấp"
            continue
        if rank_idx > 0 and c_ret < max(0.22, top_ret * 0.70):
            continue

        c_ctx_label = str(cand.get("context_label") or "")
        if not c_ctx_label:
            c_ctx_label = str(classify_chunk_context(c_text, cand.get("detected_entities"))["context_label"])
        if c_ctx_label in ("MACRO_INDUSTRY_BOILERPLATE", "ACCOUNTING_AUDIT_NOISE"):
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = f"đoạn văn mang ngữ cảnh nhiễu vĩ mô/kế toán ({c_ctx_label})"
            continue
        if c_ctx_label == "VENDOR_B2B_CONTRACT" and field_code != "ST3":
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = "đoạn văn mô tả hợp đồng bán giải pháp B2B cho bên thứ ba, không phải CĐS nội bộ"
            continue

        c_quote = _select_verbatim_evidence_quote(c_text, indicator, industry_id)
        q_ctx_label = str(classify_chunk_context(c_quote)["context_label"])
        if q_ctx_label in ("MACRO_INDUSTRY_BOILERPLATE", "ACCOUNTING_AUDIT_NOISE") or (
            q_ctx_label == "VENDOR_B2B_CONTRACT" and field_code != "ST3"
        ):
            if rank_idx == 0 and not suppressed_reason:
                suppressed_reason = f"trích dẫn mang ngữ cảnh {q_ctx_label}, không phản ánh CĐS nội bộ"
            continue

        c_mod = classify_evidence_modality(c_quote)
        c_modality = c_mod["modality"]
        c_max_score = int(c_mod["max_score"])

        c_ents = extract_dti_entities(c_quote)
        chunk_ents = cand.get("detected_entities") or extract_dti_entities(c_text)
        for k in ("TECH_SYS", "ORG_ROLE", "PLAN_KW", "TARGET_NUM"):
            merged = list(c_ents.get(k, []))
            for item in chunk_ents.get(k, []):
                if item.lower() not in {x.lower() for x in merged}:
                    merged.append(item)
            c_ents[k] = merged
        c_ents["METRIC_NUM"] = list(c_mod.get("achieved_metrics", []))
        for t_item in c_mod.get("target_metrics", []):
            if t_item.lower() not in {x.lower() for x in c_ents.get("TARGET_NUM", [])}:
                c_ents.setdefault("TARGET_NUM", []).append(t_item)

        if c_modality == "NEGATED":
            c_score = 0
        elif c_modality == "PLAN_ONLY":
            c_score = 1
        elif c_modality == "ACHIEVED_QUANTITATIVE" and len(c_ents["METRIC_NUM"]) > 0:
            c_score = min(3, c_max_score)
        elif c_modality == "DEPLOYED_PARTIAL" or len(c_ents["TECH_SYS"]) > 0 or len(c_ents["ORG_ROLE"]) > 0:
            c_score = min(2, c_max_score) if c_max_score > 0 else 0
        else:
            c_score = min(1, c_max_score)

        raw_pq = cand.get("text_quality")
        if raw_pq is None:
            raw_pq = cand.get("ocr_confidence")
        candidates.append(
            {
                "chunk": cand,
                "quote": c_quote,
                "modality_info": c_mod,
                "modality": c_modality,
                "max_score": c_max_score,
                "entities": c_ents,
                "score": c_score,
                "ret_score": c_ret,
                "phobert_prob": c_prob,
                "pdf_page_quality": float(raw_pq) if raw_pq is not None else 1.0,
            }
        )

    # Rule 0: No qualifying evidence passed retrieval, quality, and subject/context filters
    if not candidates:
        reason_detail = suppressed_reason or f"độ khớp ngữ nghĩa RAG = {top_ret:.2f} < ngưỡng 0.20"
        no_ev_rationale = (
            f"Chưa ghi nhận minh chứng trực tiếp cho {field_code} ({field_name}) trong báo cáo thường niên "
            f"({reason_detail})."
        )
        return {
            "field_code": field_code,
            "score_suggested": 0,
            "evidence_quote": "",
            "page_no": None,
            "chunk_id": "",
            "section_title": "",
            "source_chunk_text": "",
            "detected_entities": {"TECH_SYS": [], "ORG_ROLE": [], "PLAN_KW": [], "METRIC_NUM": [], "TARGET_NUM": []},
            "retrieval_score": round(top_ret, 4),
            "phobert_prob": round(top_prob, 4),
            "pdf_page_quality": round(top_page_qual, 4),
            "evidence_modality": "NO_EVIDENCE",
            "evidence_state": "NO_EVIDENCE",
            "status_flag": "NO_EVIDENCE",
            "rationale": no_ev_rationale,
        }

    # Pick strongest qualifying candidate across Top-3 (highest score, then retrieval score)
    chosen = max(candidates, key=lambda item: (item["score"], item["ret_score"]))
    best = chosen["chunk"]
    ret_score = chosen["ret_score"]
    phobert_prob = chosen["phobert_prob"]
    chunk_text = str(best.get("text", ""))
    pdf_page_quality = chosen["pdf_page_quality"]
    quote = chosen["quote"]
    modality_info = chosen["modality_info"]
    modality = chosen["modality"]
    max_allowed_score = chosen["max_score"]
    entities = chosen["entities"]

    supporting_pages = sorted(
        {
            int(c["chunk"].get("page_no", 1))
            for c in candidates
            if c["score"] > 0 and int(c["chunk"].get("page_no", 1)) != int(best.get("page_no", 1))
        }
    )
    support_note = (
        f" (đối chiếu thêm Trang {', '.join(str(p) for p in supporting_pages[:2])})"
        if supporting_pages
        else ""
    )

    has_metric = len(entities["METRIC_NUM"]) > 0
    has_tech = len(entities["TECH_SYS"]) > 0
    has_org = len(entities["ORG_ROLE"]) > 0

    if modality == "NEGATED":
        score = 0
        evidence_state = "VERIFIED_ZERO"
        status_flag = "VERIFIED_ZERO"
        rationale = (
            f"Mức 0 (Xác nhận chưa triển khai - VERIFIED_ZERO): Báo cáo xác nhận tường minh doanh nghiệp "
            f"chưa triển khai {field_name} tại Trang {best.get('page_no')}."
        )
    elif modality == "PLAN_ONLY":
        score = 1
        evidence_state = "EVIDENCE_FOUND"
        status_flag = "VERIFIED"
        plan_preview = ", ".join((entities.get("PLAN_KW", []) + entities.get("TARGET_NUM", []))[:3]) or "định hướng/kế hoạch"
        rationale = (
            f"Mức 1 (Định hướng / Kế hoạch): Mới ở mức kế hoạch / mục tiêu dự kiến (chưa có minh chứng kết quả đã thực hiện) "
            f"cho {field_name} tại Trang {best.get('page_no')}{support_note} ({plan_preview})."
        )
    elif modality == "ACHIEVED_QUANTITATIVE" and has_metric:
        score = min(3, max_allowed_score)
        evidence_state = "EVIDENCE_FOUND"
        status_flag = "VERIFIED"
        metric_preview = ", ".join(entities["METRIC_NUM"][:3])
        sys_preview = ", ".join((entities["TECH_SYS"] + entities["ORG_ROLE"])[:3]) or "hệ thống số"
        rationale = (
            f"Mức 3 (Vận hành hiệu quả / Có minh chứng định lượng): Đã triển khai vận hành {sys_preview} "
            f"kèm minh chứng định lượng cụ thể ({metric_preview}) tại Trang {best.get('page_no')}{support_note}."
        )
    elif modality == "DEPLOYED_PARTIAL" or has_tech or has_org:
        score = min(2, max_allowed_score) if max_allowed_score > 0 else 0
        evidence_state = "EVIDENCE_FOUND" if score > 0 else "NO_EVIDENCE"
        status_flag = "VERIFIED" if score > 0 else "NO_EVIDENCE"
        sys_preview = ", ".join((entities["TECH_SYS"] + entities["ORG_ROLE"])[:3]) or field_name
        rationale = (
            f"Mức 2 (Đang triển khai / Vận hành từng phần): Đã ghi nhận triển khai/vận hành ({sys_preview}) "
            f"tại Trang {best.get('page_no')}{support_note}, nhưng chưa công bố chỉ số đo lường kết quả định lượng đã đạt (METRIC_NUM)."
        )
    else:
        score = min(1, max_allowed_score)
        evidence_state = "EVIDENCE_FOUND" if score > 0 else "NO_EVIDENCE"
        status_flag = "VERIFIED" if score > 0 else "NO_EVIDENCE"
        rationale = (
            f"Mức 1 (Định hướng / Kế hoạch): Mới ở mức kế hoạch / mục tiêu dự kiến (chưa có minh chứng kết quả đã thực hiện) "
            f"liên quan đến {field_name} tại Trang {best.get('page_no')}{support_note}."
        )

    # Pass true, uninflated retrieval_score and phobert_prob without artificial floor boosting
    return {
        "field_code": field_code,
        "score_suggested": score,
        "evidence_quote": quote,
        "page_no": int(best.get("page_no", 1)),
        "chunk_id": str(best.get("chunk_id", "")),
        "section_title": str(best.get("section_title", "")),
        "source_chunk_text": chunk_text,
        "detected_entities": entities,
        "retrieval_score": round(ret_score, 4),
        "phobert_prob": round(phobert_prob, 4),
        "pdf_page_quality": round(pdf_page_quality, 4),
        "evidence_modality": modality,
        "evidence_state": evidence_state,
        "status_flag": status_flag,
        "rationale": rationale,
    }


def analyze_report_pipeline(
    pages: List[Dict[str, Any]],
    metadata: Dict[str, Any],
    mode: str = "local_builtin",
    llm_config: Optional[Dict[str, Any]] = None,
    existing_reports_scores: Optional[List[Dict[str, float]]] = None,
) -> Dict[str, Any]:
    """
    Runs the full 4-Stage "AI Báo Cáo Chuyển Đổi" Pipeline:
      1. Sentence-aware PDF page chunking (`chunk_report_pages`)
      2. PhoBERT binary relevance filtering + 4-category NER (`PhoBERTFilter`, `extract_dti_entities`)
      3. Hybrid RAG retrieval for all 18 DTI indicators (`HybridRAGRetriever`)
      4. Multi-mode Rubric 0-3 scoring, verbatim quote extraction, AHP-Entropy weighting,
         and 4-factor Field & Report Reliability calculation (`R_k` and `R_report`).
    If the document has 0 readable pages (`is_readable == False`), halts maturity scoring
    and marks the report and all 18 indicators as `INSUFFICIENT_DATA`.
    """
    meta = metadata or {}
    ticker = str(meta.get("ticker") or "DN").strip().upper()
    fiscal_year = int(meta.get("fiscal_year") or 2024)
    report_id = str(meta.get("report_id") or f"{ticker}_{fiscal_year}").strip()
    company_name = str(meta.get("company_name") or f"Doanh nghiệp {ticker}").strip()
    industry_id = str(meta.get("industry_id") or "NH").strip().upper()
    if industry_id not in INDUSTRIES:
        industry_id = "NH"
    industry_name = INDUSTRIES[industry_id]

    now_iso = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pages_list = list(pages or [])

    readable_pages: List[Dict[str, Any]] = []
    unreadable_pages: List[Dict[str, Any]] = []
    unreadable_page_numbers: List[int] = []
    for idx, p in enumerate(pages_list):
        p_no = int(p.get("page_no") or p.get("page_number") or (idx + 1))
        p_readable = p.get("readable", p.get("is_readable", True))
        p_text = str(p.get("clean_text") if p.get("clean_text") is not None else p.get("raw_text", "")).strip()
        if p_readable is False or not p_text:
            unreadable_pages.append(p)
            unreadable_page_numbers.append(p_no)
        else:
            readable_pages.append(p)

    # Also honor explicit metadata overrides if provided
    if "unreadable_page_numbers" in meta and isinstance(meta["unreadable_page_numbers"], list):
        for p_no in meta["unreadable_page_numbers"]:
            if int(p_no) not in unreadable_page_numbers:
                unreadable_page_numbers.append(int(p_no))
    readable_pages_count = len(readable_pages)
    unreadable_pages_count = max(len(unreadable_pages), int(meta.get("unreadable_pages_count", 0) or 0))

    meta_readable_flag = meta.get("is_readable", meta.get("document_is_readable", None))
    pages_doc_readable_flag = (
        False
        if (pages_list and all(p.get("document_is_readable") is False for p in pages_list))
        else None
    )
    doc_readability_reason = str(
        meta.get("document_readability_reason")
        or (pages_list[0].get("document_readability_reason") if pages_list else "")
        or "OK"
    )
    is_document_readable = (
        (meta_readable_flag is not False)
        and (pages_doc_readable_flag is not False)
        and (len(pages_list) > 0)
        and (readable_pages_count > 0)
    )

    corrupted_pages_count = sum(1 for p in pages_list if p.get("font_corrupted"))
    legacy_repaired_spans = sum(int(p.get("legacy_font_repaired", 0) or 0) for p in pages_list)
    avg_text_quality = (
        round(sum(float(p.get("text_quality", 0.0 if p in unreadable_pages else 1.0)) for p in pages_list) / len(pages_list), 3)
        if pages_list
        else 0.0
    )

    # Handle Unreadable / Blank / Scan-without-OCR / Low-coverage multi-page documents immediately (`INSUFFICIENT_DATA`)
    if not is_document_readable:
        combined_weights = compute_combined_weights_18(existing_reports_scores, alpha=0.5)
        ahp_summary = compute_default_ahp_weights_18()
        none_scores_map: Dict[str, Optional[float]] = {fc: None for fc in FIELD_CODES_18}
        dti_ar_result = compute_dti_ar_score(none_scores_map, combined_weights=combined_weights)
        if doc_readability_reason == "LOW_READABLE_PAGE_COVERAGE_OCR_REQUIRED":
            insufficient_msg = (
                f"Không đủ dữ liệu toàn tài liệu: Chỉ trích xuất được {readable_pages_count}/{len(pages_list)} trang "
                f"văn bản sạch ({unreadable_pages_count} trang ảnh scan/lỗi font), chưa đủ độ phủ để kết luận DTI (cần OCR)."
            )
        else:
            insufficient_msg = (
                "Không đủ dữ liệu: Tài liệu trống hoặc là bản scan ảnh/lỗi font/chỉ có chữ ký số chưa trích xuất được văn bản "
                "(cần OCR hoặc rà soát thủ công)."
            )

        labeled_18_indicators: List[Dict[str, Any]] = []
        for ind in INDICATORS_18:
            fc = ind["field_code"]
            w_info = combined_weights[fc]
            rel_breakdown = compute_field_reliability(
                field_code=fc,
                score_suggested=None,
                quote_text="",
                source_chunk_text="",
                detected_entities={"TECH_SYS": [], "ORG_ROLE": [], "PLAN_KW": [], "METRIC_NUM": [], "TARGET_NUM": []},
                nlp_prob=0.0,
                retrieval_sim=0.0,
                pdf_page_quality=0.0,
                evidence_state="INSUFFICIENT_DATA",
                status_flag="INSUFFICIENT_DATA",
            )
            labeled_18_indicators.append(
                {
                    "field_code": fc,
                    "pillar_code": ind["pillar_code"],
                    "pillar_name": ind["pillar_name"],
                    "field_name": ind["field_name"],
                    "verification_question": ind.get("verification_question", ""),
                    "ai_score": None,
                    "expert_score": None,
                    "score_suggested": None,
                    "score_final": None,
                    "maturity_label": "Chưa đủ dữ liệu (INSUFFICIENT_DATA)",
                    "weight_ahp": w_info["weight_ahp"],
                    "weight_entropy": w_info["weight_entropy"],
                    "weight_combined": w_info["weight_combined"],
                    "evidence_quote": "",
                    "page_no": None,
                    "chunk_id": "",
                    "section_title": "",
                    "rationale": insufficient_msg,
                    "reasoning": insufficient_msg,
                    "explanation": insufficient_msg,
                    "detected_entities": {"TECH_SYS": [], "ORG_ROLE": [], "PLAN_KW": [], "METRIC_NUM": [], "TARGET_NUM": []},
                    "retrieval_score": 0.0,
                    "phobert_prob": 0.0,
                    "quote_match_score": 0.0,
                    "reliability_breakdown": rel_breakdown,
                    "field_reliability_score": 0.0,
                    "field_reliability_percent": 0.0,
                    "evidence_modality": "INSUFFICIENT_DATA",
                    "evidence_state": "INSUFFICIENT_DATA",
                    "status_flag": "INSUFFICIENT_DATA",
                    "expert_review_status": "PENDING",
                }
            )

        report_rel = compute_report_reliability(labeled_18_indicators)
        return {
            "report_metadata": {
                "report_id": report_id,
                "ticker": ticker,
                "company_name": company_name,
                "industry_id": industry_id,
                "industry_name": industry_name,
                "fiscal_year": fiscal_year,
                "analysis_status": "INSUFFICIENT_DATA",
                "is_readable": False,
                "document_is_readable": False,
                "readable_pages_count": 0,
                "unreadable_pages_count": len(pages_list),
                "unreadable_page_numbers": unreadable_page_numbers,
                "mode_used": "local_builtin",
                "total_pages": len(pages_list),
                "total_chunks": 0,
                "relevant_chunks_count": 0,
                "noise_chunks_count": 0,
                "noise_reduction_percent": 0.0,
                "corrupted_pages_count": corrupted_pages_count,
                "legacy_repaired_spans": legacy_repaired_spans,
                "avg_text_quality": avg_text_quality,
                "analyzed_at": now_iso,
            },
            "dti_ar_result": dti_ar_result,
            "reliability_summary": report_rel,
            "overall_evaluation": {
                "analysis_status": "INSUFFICIENT_DATA",
                "dti_ar_score": None,
                "dti_ar_score_100": None,
                "dti_ar_score_3": None,
                "maturity_level": dti_ar_result["maturity_level"],
                "pillar_scores": dti_ar_result["pillar_scores"],
                "report_reliability": 0.0,
                "report_reliability_rate_percent": 0.0,
                "reliability_grade": report_rel["reliability_grade"],
                "faithfulness_quote_rate_percent": 0.0,
                "faithfulness_score": 0.0,
                "verified_count": 0,
                "verified_fields_count": 0,
                "fields_requiring_review": report_rel["fields_requiring_review"],
                "ahp_consistency_cr": ahp_summary["max_cr"],
            },
            "labeled_18_indicators": labeled_18_indicators,
            "filtered_chunks_preview": [],
            "pillar_prompts_preview": {},
        }

    # Stage 1: Chunk readable pages
    raw_chunks = chunk_report_pages(pages_list, report_id=report_id)

    # Stage 2: PhoBERT binary filter & NER extraction on every chunk
    phobert = PhoBERTFilter()
    annotated_chunks = phobert.filter_chunks(raw_chunks)
    relevant_chunks = [c for c in annotated_chunks if int(c.get("is_dti_relevant", 0)) == 1]
    noise_chunks_count = len(annotated_chunks) - len(relevant_chunks)
    noise_reduction_pct = (
        round((noise_chunks_count / len(annotated_chunks)) * 100.0, 2)
        if annotated_chunks
        else 0.0
    )

    # Stage 3: Hybrid RAG retrieval for all 18 indicators (CX1..DA3)
    retriever = HybridRAGRetriever(annotated_chunks, industry_id=industry_id)
    retrieved_by_field = retriever.retrieve_all_18(top_k=5)

    # Stage 4: Score all 18 indicators (by pillar for LLM prompt structure + fallback to local_builtin)
    company_info = {
        "report_id": report_id,
        "ticker": ticker,
        "company_name": company_name,
        "industry_id": industry_id,
        "fiscal_year": fiscal_year,
    }

    pillar_prompts: Dict[str, str] = {}
    raw_field_evals: Dict[str, Dict[str, Any]] = {}
    actual_mode_used = "local_builtin"

    for pillar in PILLARS:
        p_code = pillar["pillar_code"]
        p_indicators = [ind for ind in INDICATORS_18 if ind["pillar_code"] == p_code]
        prompt_str = build_pillar_prompt(p_code, p_indicators, retrieved_by_field, company_info)
        pillar_prompts[p_code] = prompt_str

        llm_evals: Optional[List[Dict[str, Any]]] = None
        if mode in ("online", "local_ollama"):
            llm_evals = _call_external_llm_pillar(prompt_str, mode=mode, llm_config=llm_config)
            if llm_evals:
                actual_mode_used = mode

        llm_map: Dict[str, Dict[str, Any]] = {}
        if llm_evals:
            for ev in llm_evals:
                if isinstance(ev, dict) and ev.get("field_code"):
                    llm_map[str(ev["field_code"]).upper()] = ev

        for ind in p_indicators:
            fc = ind["field_code"]
            top_chunks = retrieved_by_field.get(fc, [])
            builtin_res = _score_indicator_local_builtin(ind, top_chunks, industry_id)

            if fc in llm_map:
                ev = llm_map[fc]
                cand_quote = str(ev.get("evidence_quote") or "").strip()
                cand_score = int(ev.get("score_suggested", builtin_res["score_suggested"]))
                cand_score = max(0, min(3, cand_score))
                source_text = builtin_res.get("source_chunk_text", "")
                if cand_score > 0 and compute_quote_match_score(cand_quote, source_text) >= 0.85:
                    mod_info = classify_evidence_modality(cand_quote)
                    capped_score = min(cand_score, int(mod_info["max_score"]))
                    builtin_res["score_suggested"] = capped_score
                    builtin_res["evidence_quote"] = cand_quote
                    builtin_res["detected_entities"] = extract_dti_entities(cand_quote)
                    builtin_res["evidence_modality"] = mod_info["modality"]
                    builtin_res["evidence_state"] = mod_info["evidence_state"]
                    builtin_res["status_flag"] = mod_info["status_flag"]
                    if ev.get("rationale") and capped_score == cand_score:
                        builtin_res["rationale"] = str(ev["rationale"])

            raw_field_evals[fc] = builtin_res

    # Stage 5: Compute AHP-Entropy Combined Weights, DTI_AR Score, and Reliability Breakdown
    current_scores_map: Dict[str, float] = {
        fc: float(raw_field_evals[fc]["score_suggested"]) for fc in FIELD_CODES_18
    }
    score_matrix_for_entropy: List[Dict[str, float]] = []
    if existing_reports_scores:
        score_matrix_for_entropy.extend(existing_reports_scores)
    score_matrix_for_entropy.append(current_scores_map)

    combined_weights = compute_combined_weights_18(score_matrix_for_entropy, alpha=0.5)
    ahp_summary = compute_default_ahp_weights_18()
    dti_ar_result = compute_dti_ar_score(current_scores_map, combined_weights=combined_weights)

    labeled_18_indicators = []
    for ind in INDICATORS_18:
        fc = ind["field_code"]
        ev = raw_field_evals[fc]
        score_sugg = int(ev["score_suggested"])
        w_info = combined_weights[fc]
        ev_state = str(ev.get("evidence_state") or ("NO_EVIDENCE" if score_sugg == 0 else "EVIDENCE_FOUND"))
        ev_flag = str(ev.get("status_flag") or ev_state)
        rationale_str = str(ev.get("rationale") or "")

        # If the PDF had some unreadable image pages requiring OCR, any indicator without evidence
        # must be flagged as NEEDS_REVIEW with a warning about the unreadable pages.
        if ev_state == "NO_EVIDENCE" and unreadable_pages_count > 0:
            ev_flag = "NEEDS_REVIEW"
            pages_str = ", ".join(str(p) for p in unreadable_page_numbers[:8])
            rationale_str = (
                f"{rationale_str} Cảnh báo: Báo cáo có {unreadable_pages_count} trang ảnh scan/lỗi font "
                f"(Trang {pages_str}) chưa trích xuất được văn bản (cần OCR hoặc rà soát thủ công)."
            ).strip()

        rel_breakdown = compute_field_reliability(
            field_code=fc,
            score_suggested=score_sugg,
            quote_text=ev["evidence_quote"],
            source_chunk_text=ev["source_chunk_text"],
            detected_entities=ev["detected_entities"],
            nlp_prob=ev["phobert_prob"],
            retrieval_sim=ev["retrieval_score"],
            pdf_page_quality=ev["pdf_page_quality"],
            evidence_state=ev_state,
            status_flag=ev_flag,
        )

        final_flag = rel_breakdown["status_flag"]
        if ev_state == "NO_EVIDENCE" and unreadable_pages_count > 0:
            final_flag = "NEEDS_REVIEW"
        elif ev_state == "EVIDENCE_FOUND":
            if rel_breakdown["field_reliability_score"] >= 0.70 and not ev.get("font_corrupted"):
                final_flag = "VERIFIED"
            elif final_flag == "VERIFIED" and rel_breakdown["field_reliability_score"] < 0.70:
                final_flag = "NEEDS_REVIEW"

        labeled_18_indicators.append(
            {
                "field_code": fc,
                "pillar_code": ind["pillar_code"],
                "pillar_name": ind["pillar_name"],
                "field_name": ind["field_name"],
                "verification_question": ind.get("verification_question", ""),
                "ai_score": score_sugg,
                "expert_score": None,
                "score_suggested": score_sugg,
                "score_final": score_sugg,
                "maturity_label": MATURITY_LABELS.get(score_sugg, "Mức 0 - Chưa đề cập"),
                "weight_ahp": w_info["weight_ahp"],
                "weight_entropy": w_info["weight_entropy"],
                "weight_combined": w_info["weight_combined"],
                "evidence_quote": ev["evidence_quote"],
                "page_no": ev["page_no"],
                "chunk_id": ev["chunk_id"],
                "section_title": ev["section_title"],
                "rationale": rationale_str,
                "reasoning": rationale_str,
                "explanation": rationale_str,
                "detected_entities": ev["detected_entities"],
                "retrieval_score": ev["retrieval_score"],
                "phobert_prob": ev["phobert_prob"],
                "quote_match_score": rel_breakdown["quote_match_score"],
                "reliability_breakdown": rel_breakdown,
                "field_reliability_score": rel_breakdown["field_reliability_score"],
                "field_reliability_percent": rel_breakdown["field_reliability_percent"],
                "evidence_modality": ev.get("evidence_modality", ev_state),
                "evidence_state": rel_breakdown.get("evidence_state", ev_state),
                "status_flag": final_flag,
                "expert_review_status": "PENDING",
            }
        )

    report_rel = compute_report_reliability(labeled_18_indicators)

    # Prioritize clean DTI-relevant chunks first + sample noise chunks so Tab 3 shows crisp evidence
    clean_relevant = sorted(
        [
            ch
            for ch in annotated_chunks
            if ch.get("is_dti_relevant") == 1 and not ch.get("font_corrupted")
        ],
        key=lambda c: (-float(c.get("text_quality", 1.0)), -float(c.get("phobert_prob", 0.0)), int(c.get("page_no", 1))),
    )
    clean_noise = sorted(
        [
            ch
            for ch in annotated_chunks
            if ch.get("is_dti_relevant") != 1 and not ch.get("font_corrupted")
        ],
        key=lambda c: (-float(c.get("text_quality", 1.0)), int(c.get("page_no", 1))),
    )
    fallback_other = [ch for ch in annotated_chunks if ch.get("font_corrupted")]
    preview_pool = clean_relevant[:60] + clean_noise[:15]
    if not preview_pool:
        preview_pool = fallback_other[:60]

    filtered_chunks_preview: List[Dict[str, Any]] = []
    for ch in preview_pool[:75]:
        filtered_chunks_preview.append(
            {
                "chunk_id": ch["chunk_id"],
                "page_no": ch["page_no"],
                "section_title": ch["section_title"],
                "text": ch["text"],
                "word_count": ch["word_count"],
                "is_dti_relevant": ch["is_dti_relevant"],
                "phobert_prob": ch["phobert_prob"],
                "detected_entities": ch["detected_entities"],
                "text_quality": float(ch.get("text_quality", 1.0)),
                "font_corrupted": bool(ch.get("font_corrupted", False)),
                "context_label": str(ch.get("context_label", "GENERAL_OPERATIONS")),
                "is_macro_or_b2b_noise": bool(ch.get("is_macro_or_b2b_noise", False)),
            }
        )

    analysis_status = "PARTIAL_OCR_REQUIRED" if unreadable_pages_count > 0 else "COMPLETED"

    return {
        "report_metadata": {
            "report_id": report_id,
            "ticker": ticker,
            "company_name": company_name,
            "industry_id": industry_id,
            "industry_name": industry_name,
            "fiscal_year": fiscal_year,
            "analysis_status": analysis_status,
            "is_readable": True,
            "document_is_readable": True,
            "document_readability_reason": doc_readability_reason,
            "readable_pages_count": readable_pages_count,
            "unreadable_pages_count": unreadable_pages_count,
            "unreadable_page_numbers": unreadable_page_numbers,
            "mode_used": actual_mode_used,
            "nlp_engine_info": phobert.get_engine_info(),
            "total_pages": len(pages_list),
            "total_chunks": len(annotated_chunks),
            "relevant_chunks_count": len(relevant_chunks),
            "noise_chunks_count": noise_chunks_count,
            "noise_reduction_percent": noise_reduction_pct,
            "corrupted_pages_count": corrupted_pages_count,
            "legacy_repaired_spans": legacy_repaired_spans,
            "avg_text_quality": avg_text_quality,
            "analyzed_at": now_iso,
        },
        "dti_ar_result": dti_ar_result,
        "reliability_summary": report_rel,
        "overall_evaluation": {
            "analysis_status": analysis_status,
            "dti_ar_score": dti_ar_result["dti_ar_score_100"],
            "dti_ar_score_100": dti_ar_result["dti_ar_score_100"],
            "dti_ar_score_3": dti_ar_result["dti_ar_score_3"],
            "maturity_level": dti_ar_result["maturity_level"],
            "pillar_scores": dti_ar_result["pillar_scores"],
            "report_reliability": report_rel["report_reliability_rate_percent"],
            "report_reliability_rate_percent": report_rel["report_reliability_rate_percent"],
            "reliability_grade": report_rel["reliability_grade"],
            "faithfulness_quote_rate_percent": report_rel["faithfulness_quote_rate_percent"],
            "faithfulness_score": report_rel.get("faithfulness_score"),
            "verified_count": report_rel["verified_fields_count"],
            "verified_fields_count": report_rel["verified_fields_count"],
            "fields_requiring_review": report_rel["fields_requiring_review"],
            "ahp_consistency_cr": ahp_summary["max_cr"],
        },
        "labeled_18_indicators": labeled_18_indicators,
        "filtered_chunks_preview": filtered_chunks_preview,
        "pillar_prompts_preview": pillar_prompts,
    }
