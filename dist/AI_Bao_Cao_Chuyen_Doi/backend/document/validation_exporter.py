"""
Live Validation & Benchmark PDF Report Exporter for "AI Báo Cáo Chuyển Đổi".
Renders Table 3.5 psychometric/reliability metrics, Calibration Bins (ECE),
Inter-Annotator Agreement, and Company DTI Rankings purely from live DB payloads.
Never fabricates or interpolates missing figures.
"""

from __future__ import annotations

import datetime
import io
from typing import Any, Dict, List, Optional


def _fmt_metric(val: Any, digits: int = 4, suffix: str = "") -> str:
    if val is None:
        return "Chưa đủ dữ liệu"
    try:
        return f"{float(val):.{digits}f}{suffix}"
    except (TypeError, ValueError):
        return str(val)


def _render_dti_chart_png(summaries: List[Dict[str, Any]]) -> Optional[bytes]:
    valid_rows = [
        s for s in (summaries or []) if s.get("dti_ar_score") is not None
    ][:15]
    if not valid_rows:
        return None
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        labels = [
            f"{s.get('ticker', 'DN')} ({s.get('fiscal_year', '')})"
            for s in valid_rows
        ]
        scores = [float(s["dti_ar_score"]) for s in valid_rows]

        fig, ax = plt.subplots(figsize=(7.6, 3.2), dpi=150)
        y_pos = list(range(len(labels)))[::-1]
        colors = [
            "#1565c0" if sc >= 65 else ("#2e7d32" if sc >= 40 else "#ef6c00")
            for sc in scores
        ]
        ax.barh(y_pos, scores, color=colors, height=0.62, edgecolor="#ffffff")
        ax.set_yticks(y_pos)
        ax.set_yticklabels(labels, fontsize=8)
        ax.set_xlim(0, 108)
        ax.set_xlabel("Chỉ số DTI_AR (thang 0–100)", fontsize=8.5)
        ax.set_title("Tổng hợp Chỉ số Chuyển đổi số (DTI_AR) theo Doanh nghiệp", fontsize=9.5, fontweight="bold")
        ax.grid(axis="x", linestyle="--", alpha=0.35)
        for yp, sc in zip(y_pos, scores):
            ax.text(min(sc + 1.2, 101.0), yp, f"{sc:.1f}", va="center", fontsize=7.5, color="#1f2937")
        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150)
        plt.close(fig)
        return buf.getvalue()
    except Exception:
        return None


def generate_validation_report_pdf_bytes(
    dashboard: Dict[str, Any],
    summaries: Optional[List[Dict[str, Any]]] = None,
) -> bytes:
    """
    Builds a crisp multi-section PDF validation summary directly from database validation
    metrics and stored company evaluations using PyMuPDF (fallback to valid synthetic %PDF).
    """
    dash = dashboard or {}
    reps = list(summaries or [])
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    phobert = dash.get("phobert_metrics") or {}
    ahp = dash.get("ahp_cr_summary") or {}
    cal = dash.get("calibration_summary") or {}
    iaa = dash.get("inter_annotator_agreement") or {}

    try:
        import pymupdf as fitz  # type: ignore
    except ImportError:
        try:
            import fitz  # type: ignore
        except ImportError:
            fitz = None

    if fitz is not None:
        doc = fitz.open()
        page = doc.new_page(width=595, height=842)

        # Header banner
        page.draw_rect(fitz.Rect(36, 32, 559, 98), color=(0.08, 0.25, 0.55), fill=(0.08, 0.25, 0.55))
        page.insert_text(
            (48, 56),
            "BÁO CÁO KIỂM ĐỊNH ĐỘ TIN CẬY & CHẤT LƯỢNG HỆ THỐNG DTI-AI",
            fontsize=13,
            color=(1, 1, 1),
        )
        page.insert_text(
            (48, 76),
            f"Xuất tự động từ CSDL SQLite | Thời điểm: {now_str} | Số báo cáo: {dash.get('report_count', len(reps))}",
            fontsize=8.5,
            color=(0.88, 0.93, 1.0),
        )

        y = 118
        page.insert_text((36, y), "1. CHỈ SỐ KIỂM ĐỊNH THỐNG KÊ (BẢNG 3.5 & NLP BENCHMARK)", fontsize=10.5, color=(0.08, 0.25, 0.55))
        y += 16

        rows_kpi = [
            ("Cronbach's Alpha (18 chỉ báo)", _fmt_metric(dash.get("cronbach_alpha"), 4), ">= 0.70"),
            ("Cohen's Kappa Weighted (AI vs Chuyên gia)", _fmt_metric(dash.get("cohen_kappa_weighted"), 4), ">= 0.70"),
            ("Spearman's Rho (Xếp hạng DTI)", _fmt_metric(dash.get("spearman_rho"), 4), ">= 0.80"),
            ("MAE (Sai số điểm tuyệt đối 0..3)", _fmt_metric(dash.get("mae"), 4), "<= 0.35"),
            ("Exact / Within-1 Agreement", f"{_fmt_metric(dash.get('exact_agreement'), 4)} / {_fmt_metric(dash.get('within1_agreement'), 4)}", "Cặp duyệt: " + str(dash.get("reviewed_pairs_count", 0))),
            ("PhoBERT / Classifier F1 (Precision / Recall)", f"{_fmt_metric(phobert.get('f1_score'), 4)} ({_fmt_metric(phobert.get('precision'), 3)} / {_fmt_metric(phobert.get('recall'), 3)})", ">= 0.85"),
            ("NLP Engine Mode", str(phobert.get("engine_mode") or "rule_based_keyword_bm25"), f"Neural: {bool(phobert.get('is_neural_phobert_loaded', False))}"),
            ("AHP Consistency Ratio (Max CR)", _fmt_metric(ahp.get("max_cr"), 4), "< 0.10"),
            ("Faithfulness Quote Match Rate (%)", _fmt_metric(dash.get("faithfulness_rate_avg"), 2, "%"), ">= 90%"),
            ("Reliability Calibration ECE / Brier", f"{_fmt_metric(cal.get('ece'), 4)} / {_fmt_metric(cal.get('brier_score'), 4)}", f"Mức mẫu: {cal.get('total_samples', 0)}"),
            ("Multi-Reviewer IAA Kappa (Blind)", _fmt_metric(iaa.get("cohen_kappa_weighted"), 4), f"Cặp chéo: {iaa.get('total_pairs', 0)}"),
        ]

        for label, val_str, target_str in rows_kpi:
            page.draw_rect(fitz.Rect(36, y, 559, y + 17), color=(0.86, 0.89, 0.94), fill=(0.98, 0.99, 1.0), width=0.5)
            page.insert_text((42, y + 12), label[:48], fontsize=8.3, color=(0.12, 0.16, 0.22))
            page.insert_text((290, y + 12), val_str[:32], fontsize=8.3, color=(0.05, 0.20, 0.45))
            page.insert_text((452, y + 12), target_str[:22], fontsize=8.0, color=(0.35, 0.40, 0.48))
            y += 18

        y += 14
        chart_png = _render_dti_chart_png(reps)
        if chart_png and y + 210 < 810:
            page.insert_text((36, y), "2. BIỂU ĐỒ CHỈ SỐ CHUYỂN ĐỔI SỐ (DTI_AR) CÁC DOANH NGHIỆP", fontsize=10.5, color=(0.08, 0.25, 0.55))
            y += 8
            page.insert_image(fitz.Rect(36, y, 559, y + 205), stream=chart_png)
            y += 215

        if reps:
            if y > 700:
                page = doc.new_page(width=595, height=842)
                y = 42
            page.insert_text((36, y), "3. TỔNG HỢP KẾT QUẢ THEO TỪNG BÁO CÁO", fontsize=10.5, color=(0.08, 0.25, 0.55))
            y += 14
            for rep in reps[:22]:
                if y > 795:
                    page = doc.new_page(width=595, height=842)
                    y = 42
                tk = str(rep.get("ticker") or "")
                yr = str(rep.get("fiscal_year") or "")
                st = str(rep.get("analysis_status") or "COMPLETED")
                dti = _fmt_metric(rep.get("dti_ar_score"), 2)
                rel = _fmt_metric(rep.get("reliability_rate"), 1, "%")
                faith = _fmt_metric(rep.get("faithfulness_rate"), 1, "%")
                line = f"{tk} ({yr}) | Status: {st} | DTI: {dti} | Reliability: {rel} | Faithfulness: {faith}"
                page.insert_text((40, y), line[:100], fontsize=8.0, color=(0.15, 0.20, 0.25))
                y += 13

        pdf_bytes = doc.tobytes()
        doc.close()
        return pdf_bytes

    # Minimal valid PDF fallback if PyMuPDF missing
    text_block = (
        f"BAO CAO KIEM DINH HE THONG DTI-AI ({now_str})\n"
        f"Reports: {dash.get('report_count', len(reps))} | "
        f"Cronbach: {dash.get('cronbach_alpha')} | Kappa: {dash.get('cohen_kappa_weighted')} | "
        f"Spearman: {dash.get('spearman_rho')} | MAE: {dash.get('mae')}"
    )
    stream_txt = f"BT /F1 11 Tf 40 760 Td ({text_block}) Tj ET"
    return (
        "%PDF-1.4\n"
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        "2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R >> endobj\n"
        f"4 0 obj << /Length {len(stream_txt)} >> stream\n{stream_txt}\nendstream endobj\n"
        "xref\n0 5\n0000000000 65535 f \ntrailer << /Size 5 /Root 1 0 R >>\nstartxref\n0\n%%EOF\n"
    ).encode("utf-8")
