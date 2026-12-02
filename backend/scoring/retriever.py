"""Hybrid RAG Retriever combining Semantic Keyword Overlap, BM25, and NER Entity Boost."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Dict, List

from backend.dti_schema import FIELD_CODES_18, INDICATORS_18, INDUSTRIES, get_indicator_by_code
from backend.nlp.ner import extract_dti_entities

def _normalize_vi(text: str) -> str:
    """Lowercases and normalizes Unicode NFC for Vietnamese keyword matching."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFC", str(text)).lower()
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def _tokenize_vi(text: str) -> List[str]:
    """Tokenizes normalized Vietnamese text into alphanumeric/Vietnamese word tokens."""
    norm = _normalize_vi(text)
    return re.findall(r"[\wÀ-ỹ]+", norm)


class HybridRAGRetriever:
    """
    Indexes PhoBERT-filtered chunks and retrieves Top-k (k=5) evidence chunks
    for each of the 18 DTI indicators (CX1..DA3) using Hybrid Scoring:
      score = 0.6 * semantic_overlap_score + 0.4 * bm25_keyword_score + entity_boost
    """

    def __init__(self, chunks: List[Dict[str, Any]], industry_id: str = "NH"):
        self.all_chunks = chunks or []
        self.industry_id = industry_id if industry_id in INDUSTRIES else "NH"

        # Prefer PhoBERT-relevant chunks; keep fallback if report has very few chunks
        relevant = [c for c in self.all_chunks if int(c.get("is_dti_relevant", 1)) == 1]
        self.indexed_chunks = relevant if len(relevant) >= 3 else list(self.all_chunks)

        # Precompute BM25 corpus statistics
        self.doc_tokens: List[List[str]] = []
        self.doc_freqs: Dict[str, int] = {}
        total_len = 0

        for ch in self.indexed_chunks:
            tokens = _tokenize_vi(ch.get("text", ""))
            self.doc_tokens.append(tokens)
            total_len += len(tokens)
            for tok in set(tokens):
                self.doc_freqs[tok] = self.doc_freqs.get(tok, 0) + 1

        self.num_docs = max(1, len(self.indexed_chunks))
        self.avg_dl = (total_len / self.num_docs) if self.num_docs > 0 else 100.0

    def _compute_bm25(self, query_tokens: List[str], doc_idx: int, k1: float = 1.5, b: float = 0.75) -> float:
        tokens = self.doc_tokens[doc_idx]
        if not tokens or not query_tokens:
            return 0.0
        dl = len(tokens)
        tf_map: Dict[str, int] = {}
        for t in tokens:
            tf_map[t] = tf_map.get(t, 0) + 1

        # Use an effective corpus size >= 18 (the 18-indicator DTI domain space)
        # so short 1-chunk or 2-chunk documents do not suffer degenerate IDF (~0.28).
        effective_n = max(18, self.num_docs)
        score = 0.0
        for qt in set(query_tokens):
            tf = tf_map.get(qt, 0)
            if tf == 0:
                continue
            df = min(effective_n, self.doc_freqs.get(qt, 0))
            idf = math.log(1.0 + (effective_n - df + 0.5) / (df + 0.5))
            denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, self.avg_dl)))
            score += idf * ((tf * (k1 + 1.0)) / max(1e-6, denom))

        # Normalize BM25 score into [0.0, 1.0] using soft saturation
        return score / (score + 3.2)

    @staticmethod
    def _contains_kw(norm_haystack: str, norm_kw: str) -> bool:
        if not norm_haystack or not norm_kw:
            return False
        pattern = rf"(?<![\wÀ-ỹ]){re.escape(norm_kw)}(?![\wÀ-ỹ])"
        return bool(re.search(pattern, norm_haystack))

    def _compute_semantic_overlap(self, indicator: Dict[str, Any], chunk: Dict[str, Any]) -> float:
        field_code = indicator["field_code"]
        chunk_text = chunk.get("text", "")
        section_title = chunk.get("section_title", "")
        norm_text = _normalize_vi(chunk_text)
        norm_title = _normalize_vi(section_title)

        # Check explicit indicator tag in heading/text (e.g. "(CX1)")
        explicit_tag = 0.0
        if re.search(rf"\b{re.escape(field_code.lower())}\b", norm_title) or re.search(
            rf"\b{re.escape(field_code.lower())}\b", norm_text
        ):
            explicit_tag = 0.52
        elif re.search(r"\b(?:cx|st|in|op|cu|da)[123]\b", norm_title) or re.search(
            r"\b(?:cx|st|in|op|cu|da)[123]\b", norm_text
        ):
            # Explicitly tagged for a DIFFERENT indicator -> zero overlap to prevent cross-indicator bleed
            return 0.0

        common_kws: List[str] = list(indicator.get("keywords_common", []))
        if field_code == "CX1" and "giao dịch số" not in common_kws:
            common_kws.append("giao dịch số")

        ind_kws_map: Dict[str, List[str]] = indicator.get("keywords_by_industry", {})
        ind_kws: List[str] = list(ind_kws_map.get(self.industry_id, []))
        all_other_ind_kws: List[str] = []
        for k_list in ind_kws_map.values():
            all_other_ind_kws.extend(k_list)

        # If chunk does NOT have an explicit tag for IN2, avoid letting standalone "CRM" bleed into IN2
        # when the chunk is about customer channels / sales / marketing (CX1/CX2/CX3) and has no ERP/Core keywords.
        if field_code == "IN2" and explicit_tag == 0.0:
            has_core_erp_kw = any(
                self._contains_kw(norm_text, _normalize_vi(k))
                for k in (
                    "erp",
                    "sap",
                    "s/4hana",
                    "oracle",
                    "core banking",
                    "hệ thống quản trị lõi",
                    "phần mềm quản trị",
                    "hệ thống thông tin quản lý",
                    "tích hợp hệ thống",
                    "temenos",
                    "silverlake",
                    "mes",
                    "dms",
                )
            )
            if not has_core_erp_kw and any(
                self._contains_kw(norm_text, _normalize_vi(cx_k))
                for cx_k in (
                    "giao dịch số",
                    "kênh số",
                    "bán hàng",
                    "cá nhân hóa",
                    "chăm sóc khách hàng",
                    "đa kênh",
                    "omnichannel",
                    "omni-channel",
                )
            ):
                common_kws = [k for k in common_kws if _normalize_vi(k) != "crm"]

        phrase_hits = 0.0
        for kw in common_kws:
            n_kw = _normalize_vi(kw)
            if n_kw and self._contains_kw(norm_text, n_kw):
                phrase_hits += 1.0
                if self._contains_kw(norm_title, n_kw):
                    phrase_hits += 0.5

        norm_ind_kws = {_normalize_vi(x) for x in ind_kws if x}
        for kw in ind_kws:
            n_kw = _normalize_vi(kw)
            if n_kw and self._contains_kw(norm_text, n_kw):
                phrase_hits += 1.25
                if self._contains_kw(norm_title, n_kw):
                    phrase_hits += 0.5

        for kw in all_other_ind_kws:
            n_kw = _normalize_vi(kw)
            if n_kw and n_kw not in norm_ind_kws and self._contains_kw(norm_text, n_kw):
                phrase_hits += 0.75

        # Require at least one indicator-specific keyword match or explicit indicator code tag.
        # Generic field_name words ("hệ", "thống", "số", "quản", "trị") alone must NOT trigger false matches.
        if explicit_tag == 0.0 and phrase_hits <= 0.0:
            return 0.0

        # Also check field_name token overlap only when indicator keywords/tag already matched
        field_name_tokens = [
            t
            for t in _tokenize_vi(indicator.get("field_name", ""))
            if len(t) > 2
            and t not in {"cho", "của", "và", "các", "trên", "trong", "hoặc", "với", "hệ", "thống", "số"}
        ]
        chunk_token_set = set(_tokenize_vi(chunk_text))
        fn_overlap = (
            sum(1 for t in field_name_tokens if t in chunk_token_set) / max(1, len(field_name_tokens))
            if field_name_tokens
            else 0.0
        )

        # Since keywords_common are synonyms/alternatives for the indicator, matching >= 1 domain keyword
        # already establishes strong semantic relevance to this indicator.
        phrase_score = min(1.0, 0.55 + 0.22 * phrase_hits) if phrase_hits > 0 else 0.0
        sem_score = min(1.0, explicit_tag + 0.72 * phrase_score + 0.28 * fn_overlap)
        return round(sem_score, 4)

    def retrieve_for_indicator(self, field_code: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """Retrieves Top-k ranked chunks for a specific indicator `field_code`."""
        indicator = get_indicator_by_code(field_code)
        if not indicator or not self.indexed_chunks:
            return []

        common_kws = indicator.get("keywords_common", [])
        ind_kws = indicator.get("keywords_by_industry", {}).get(self.industry_id, [])
        query_str = " ".join([indicator.get("field_name", "")] + common_kws + ind_kws)
        query_tokens = _tokenize_vi(query_str)
        expected_ents = set(indicator.get("expected_entities", []))

        scored_chunks: List[Dict[str, Any]] = []
        for idx, ch in enumerate(self.indexed_chunks):
            sem_score = self._compute_semantic_overlap(indicator, ch)
            bm25_score = self._compute_bm25(query_tokens, idx)

            # Strict indicator relevance: if semantic overlap is 0 (no indicator keywords/tag matched),
            # do NOT let generic BM25 words or entity boosts create cross-indicator false positives.
            if sem_score <= 0.0:
                hybrid_score = 0.0
            else:
                ents = ch.get("detected_entities") or extract_dti_entities(ch.get("text", ""))
                ent_boost = 0.0
                for e_type in expected_ents:
                    if ents.get(e_type):
                        ent_boost += 0.05
                ent_boost = min(0.14, ent_boost)

                hybrid_score = 0.65 * sem_score + 0.35 * bm25_score + ent_boost
                phobert_prob = float(ch.get("phobert_prob", 0.5))
                if phobert_prob < 0.45:
                    hybrid_score *= 0.35

            hybrid_score = round(max(0.0, min(0.99, hybrid_score)), 4)

            item = dict(ch)
            item["retrieval_score"] = hybrid_score
            item["semantic_overlap_score"] = round(sem_score, 4)
            item["bm25_keyword_score"] = round(bm25_score, 4)
            scored_chunks.append(item)

        scored_chunks.sort(key=lambda x: (x["retrieval_score"], x.get("phobert_prob", 0.0)), reverse=True)
        return scored_chunks[:top_k]

    def retrieve_all_18(self, top_k: int = 5) -> Dict[str, List[Dict[str, Any]]]:
        """Retrieves Top-k chunks for all 18 DTI indicators (CX1..DA3)."""
        return {code: self.retrieve_for_indicator(code, top_k=top_k) for code in FIELD_CODES_18}
