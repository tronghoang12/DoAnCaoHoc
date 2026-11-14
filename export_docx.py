"""
Module export_docx.py: Xuất báo cáo Word đa năng với câu từ tự nhiên (NLG)
và hình ảnh biểu đồ phân tích chuyên sâu.
"""

import io
from datetime import datetime
import pandas as pd
import numpy as np

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from algorithms import AnalyticsEngine
from narrative_engine import NarrativeEngine

def set_cell_background(cell, fill_hex):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill_hex)
    tc_pr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tc_mar.append(node)
    tc_pr.append(tc_mar)

# -----------------------------------------------------------------------------
# CÁC HÀM VẼ BIỂU ĐỒ BỔ SUNG (BCG, RFM, HEATMAP)
# -----------------------------------------------------------------------------
class EnhancedChartRenderer:
    @staticmethod
    def render_bcg_scatter(bcg_df: pd.DataFrame) -> io.BytesIO:
        """Vẽ biểu đồ phân tán Ma trận BCG."""
        fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=200)
        colors_map = {
            "Ngôi sao (Star)": "#2E7D32",
            "Bò sữa (Cash Cow)": "#1565C0",
            "Tiềm năng (Question Mark)": "#F57C00",
            "Kém hiệu quả (Dog)": "#C62828"
        }
        for cat, group in bcg_df.groupby("bcg_category"):
            c = colors_map.get(cat, "#757575")
            ax.scatter(group["revenue_share"], group["growth_rate"], s=group["revenue_share"] * 45 + 80, 
                       color=c, label=cat, alpha=0.75, edgecolors='black', linewidth=1)
            for _, r in group.iterrows():
                short_name = r["service_name"][:14] + ".." if len(r["service_name"]) > 14 else r["service_name"]
                ax.annotate(short_name, (r["revenue_share"] + 0.3, r["growth_rate"] + 0.5), fontsize=8)

        ax.axvline(bcg_df["revenue_share"].mean(), color='gray', linestyle='--', alpha=0.6)
        ax.axhline(bcg_df["growth_rate"].mean(), color='gray', linestyle='--', alpha=0.6)
        ax.set_title("Ma trận Định vị Dịch vụ (BCG Matrix)", fontsize=11, fontweight='bold', pad=12)
        ax.set_xlabel("Thị phần Doanh thu (%)", fontsize=9)
        ax.set_ylabel("Tốc độ Tăng trưởng (%)", fontsize=9)
        ax.legend(loc="upper left", fontsize=8)
        ax.grid(True, linestyle=':', alpha=0.5)
        plt.tight_layout()

        stream = io.BytesIO()
        plt.savefig(stream, format='png', bbox_inches='tight')
        plt.close(fig)
        stream.seek(0)
        return stream

    @staticmethod
    def render_rfm_bar(summary_dict: dict) -> io.BytesIO:
        """Vẽ biểu đồ phân bổ các nhóm khách hàng RFM."""
        fig, ax = plt.subplots(figsize=(6.8, 3.2), dpi=200)
        labels = list(summary_dict.keys())
        counts = list(summary_dict.values())
        colors = ['#2E7D32', '#1976D2', '#0097A7', '#D32F2F', '#757575']

        bars = ax.barh(labels, counts, color=colors[:len(labels)], height=0.55)
        for bar in bars:
            w = bar.get_width()
            ax.text(w + 0.5, bar.get_y() + bar.get_height()/2, f"{int(w)} khách", ha='left', va='center', fontsize=8)

        ax.set_title("Phân bố Cơ cấu Khách hàng theo Phân khúc RFM", fontsize=11, fontweight='bold', pad=10)
        ax.set_xlabel("Số lượng Khách hàng", fontsize=9)
        ax.grid(axis='x', linestyle='--', alpha=0.5)
        plt.tight_layout()

        stream = io.BytesIO()
        plt.savefig(stream, format='png', bbox_inches='tight')
        plt.close(fig)
        stream.seek(0)
        return stream

    @staticmethod
    def render_revenue_donut(service_rev: float, product_rev: float) -> io.BytesIO:
        fig, ax = plt.subplots(figsize=(5.5, 3.2), dpi=200)
        wedges, texts, autotexts = ax.pie(
            [service_rev, product_rev], labels=['Dịch vụ', 'Sản phẩm'],
            autopct='%1.1f%%', startangle=90, colors=['#1976D2', '#FF9800'],
            wedgeprops=dict(width=0.45, edgecolor='white', linewidth=2)
        )
        for autotext in autotexts:
            autotext.set_color('white')
            autotext.set_weight('bold')
        ax.set_title("Cơ cấu Doanh thu (Dịch vụ vs. Sản phẩm)", fontsize=11, fontweight='bold', pad=10)
        plt.tight_layout()
        stream = io.BytesIO()
        plt.savefig(stream, format='png', bbox_inches='tight')
        plt.close(fig)
        stream.seek(0)
        return stream

# -----------------------------------------------------------------------------
# BỘ TẠO BÁO CÁO WORD TOÀN DIỆN VỚI VĂN PHONG TỰ NHIÊN
# -----------------------------------------------------------------------------
def build_comprehensive_docx_report(
    services_df: pd.DataFrame, 
    products_df: pd.DataFrame, 
    daily_df: pd.DataFrame,
    selected_reports: list = None
) -> io.BytesIO:
    """Tạo file Word hoàn chỉnh bao gồm các phân hệ được người dùng chọn."""
    if selected_reports is None:
        selected_reports = [1, 2, 3, 4, 5, 6]

    doc = Document()
    for s in doc.sections:
        s.top_margin = Inches(0.8)
        s.bottom_margin = Inches(0.8)
        s.left_margin = Inches(0.85)
        s.right_margin = Inches(0.85)

    # TIÊU ĐỀ CHÍNH
    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = t.add_run("BÁO CÁO PHÂN TÍCH QUẢN TRỊ & HỖ TRỢ RA QUYẾT ĐỊNH\n")
    r1.bold = True
    r1.font.size = Pt(16)
    r1.font.color.rgb = RGBColor(21, 101, 192)

    r2 = t.add_run("HỆ THỐNG SMART STORE ANALYTICS (SSA)\n")
    r2.bold = True
    r2.font.size = Pt(12)
    r2.font.color.rgb = RGBColor(97, 97, 97)

    doc.add_paragraph(f"Thời gian xuất: {datetime.now().strftime('%d/%m/%Y %H:%M')} | Phiên phân tích dữ liệu chuyên sâu").alignment = WD_ALIGN_PARAGRAPH.CENTER

    total_rev = daily_df['total_revenue'].sum() if not daily_df.empty else 0
    service_rev = daily_df['service_revenue'].sum() if not daily_df.empty else 0
    product_rev = daily_df['product_revenue'].sum() if not daily_df.empty else 0
    total_orders = len(services_df['transaction_id'].unique()) if not services_df.empty else 1
    aov = total_rev / max(total_orders, 1)

    # Tính tốc độ tăng trưởng nửa kỳ sau so với nửa kỳ trước
    growth_rate = 0.0
    if len(daily_df) >= 2:
        mid = len(daily_df) // 2
        rev_p1 = daily_df.iloc[:mid]["total_revenue"].sum()
        rev_p2 = daily_df.iloc[mid:]["total_revenue"].sum()
        if rev_p1 > 0:
            growth_rate = ((rev_p2 - rev_p1) / rev_p1) * 100

    # =========================================================================
    # 1. BÁO CÁO TỔNG QUAN QUẢN TRỊ
    # =========================================================================
    if 1 in selected_reports:
        h = doc.add_heading("1. BÁO CÁO TỔNG QUAN QUẢN TRỊ (EXECUTIVE DASHBOARD)", level=1)
        h.paragraph_format.space_before = Pt(14)

        # Đoạn nhận xét bằng NLG tự nhiên, chống dập khuôn
        p_exec = doc.add_paragraph()
        p_exec.add_run("Nhận định tổng quan từ hệ thống: ").bold = True
        p_exec.add_run(NarrativeEngine.narrate_growth(growth_rate, "Doanh thu"))

        # Bảng KPI
        tbl = doc.add_table(rows=2, cols=3)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        kpi_data = [
            ("Doanh Thu Tổng", f"{total_rev:,.0f} đ"),
            ("Tổng Giao Dịch", f"{total_orders:,} lượt"),
            ("AOV (Đơn TB)", f"{aov:,.0f} đ"),
            ("Tăng Trưởng Kỳ", f"{growth_rate:+.1f}%"),
            ("Doanh Thu Dịch Vụ", f"{service_rev:,.0f} đ"),
            ("Doanh Thu Sản Phẩm", f"{product_rev:,.0f} đ")
        ]
        for idx, (title, val) in enumerate(kpi_data):
            cell = tbl.rows[idx // 3].cells[idx % 3]
            cell.paragraphs[0].add_run(f"{title}\n").bold = True
            cell.paragraphs[0].add_run(val)
            set_cell_background(cell, "F5F5F5")
            set_cell_margins(cell)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)
        doc.add_picture(EnhancedChartRenderer.render_revenue_donut(service_rev, product_rev), width=Inches(5.2))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

    # =========================================================================
    # 2. PHÂN TÍCH HÀNH VI & PHÂN KHÚC KHÁCH HÀNG (RFM)
    # =========================================================================
    if 2 in selected_reports:
        doc.add_page_break()
        h = doc.add_heading("2. PHÂN TÍCH HÀNH VI & PHÂN KHÚC KHÁCH HÀNG (RFM REPORT)", level=1)
        h.paragraph_format.space_before = Pt(14)

        rfm_res = AnalyticsEngine.analyze_rfm_segmentation(services_df, daily_df)
        total_c = len(rfm_res["df"])

        p_rfm = doc.add_paragraph()
        p_rfm.add_run(NarrativeEngine.narrate_rfm_customer_segments(rfm_res["summary"], total_c))

        if rfm_res["summary"]:
            doc.add_picture(EnhancedChartRenderer.render_rfm_bar(rfm_res["summary"]), width=Inches(5.8))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

    # =========================================================================
    # 3. HIỆU QUẢ DỊCH VỤ & MA TRẬN BCG
    # =========================================================================
    if 3 in selected_reports:
        doc.add_page_break()
        h = doc.add_heading("3. HIỆU QUẢ DỊCH VỤ & CƠ CẤU DANH MỤC (BCG MATRIX)", level=1)
        h.paragraph_format.space_before = Pt(14)

        bcg_res = AnalyticsEngine.analyze_bcg_matrix(services_df)
        p_bcg = doc.add_paragraph()
        p_bcg.add_run("Đánh giá chiến lược danh mục: ").bold = True
        p_bcg.add_run(NarrativeEngine.narrate_bcg_matrix(bcg_res["stars"], bcg_res["cows"], bcg_res["dogs"]))

        if not bcg_res["df"].empty:
            doc.add_picture(EnhancedChartRenderer.render_bcg_scatter(bcg_res["df"]), width=Inches(6.2))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

    # =========================================================================
    # 4. PHÂN TÍCH BÁN CHÉO & APRIORI
    # =========================================================================
    if 4 in selected_reports:
        h = doc.add_heading("4. PHÂN TÍCH BÁN CHÉO & MẪU HÌNH MUA KÈM (BASKET ANALYSIS)", level=1)
        h.paragraph_format.space_before = Pt(14)

        rules = AnalyticsEngine.run_apriori_association_rules(services_df, products_df)
        if not rules.empty:
            top_r = rules.iloc[0]
            p_rule = doc.add_paragraph()
            p_rule.add_run("Quy luật kết hợp có độ nâng cao nhất: ").bold = True
            p_rule.add_run(
                f"Khách hàng sử dụng [{top_r['item_A']}] có xác suất mua kèm [{top_r['item_B']}] đạt {top_r['confidence']}% "
                f"(Chỉ số Lift = {top_r['lift']:.2f}). Cơ hội tạo gói Combo đóng gói giảm 10% để nâng cao giá trị giỏ hàng."
            )

    # =========================================================================
    # 5. DỰ BÁO XU HƯỚNG (FORECASTING)
    # =========================================================================
    if 5 in selected_reports:
        h = doc.add_heading("5. XU HƯỚNG & DỰ BÁO NHU CẦU (TREND & FORECASTING)", level=1)
        h.paragraph_format.space_before = Pt(14)

        fc = AnalyticsEngine.forecast_linear_regression_and_sma(daily_df, forecast_days=7)
        p_fc = doc.add_paragraph()
        p_fc.add_run(f"Đánh giá mô hình Hồi quy tuyến tính: Xu hướng {fc['trend']}. ").bold = True
        p_fc.add_run(
            f"Hệ số góc beta_1 = {fc['slope']:,.0f}. Dự báo trong 7 ngày tới, mức doanh thu trung bình dự kiến dao động quanh "
            f"{np.mean(fc['forecast_values']):,.0f} đ/ngày. Cơ sở cần chủ động sắp xếp lịch trực nhân viên kỹ thuật phù hợp."
        )

    # =========================================================================
    # 6. KHUYẾN NGHỊ HÀNH ĐỘNG THỰC THI
    # =========================================================================
    if 6 in selected_reports:
        doc.add_page_break()
        h = doc.add_heading("6. KẾ HOẠCH HÀNH ĐỘNG CHIẾN LƯỢC (ACTIONABLE RECOMMENDATIONS)", level=1)
        h.paragraph_format.space_before = Pt(14)

        pareto_df = AnalyticsEngine.analyze_pareto(services_df)
        rules_df = AnalyticsEngine.run_apriori_association_rules(services_df, products_df)
        recs = AnalyticsEngine.generate_actionable_recommendations(daily_df, services_df, products_df, pareto_df, rules_df)

        for idx, r in enumerate(recs, 1):
            p = doc.add_paragraph()
            r_title = p.add_run(f"Hành động 6.{idx}: [{r['category']}] - {r['title']}\n")
            r_title.bold = True
            r_title.font.color.rgb = RGBColor(46, 125, 50) if "Cơ hội" in r["status"] or "Ngôi sao" in r["status"] else RGBColor(198, 40, 40)
            p.add_run(f"• Bản chất: {r['status']}\n").italic = True
            p.add_run(f"• Giải pháp thực thi: {r['action']}\n")

    # Ký duyệt
    doc.add_paragraph().paragraph_format.space_before = Pt(20)
    p_sign = doc.add_paragraph()
    p_sign.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_sign.add_run("BỘ PHẬN PHÂN TÍCH DỮ LIỆU & CHIẾN LƯỢC (SSA)\nBáo cáo được khởi tạo tự động bằng Engine Phân tích").italic = True

    stream = io.BytesIO()
    doc.save(stream)
    stream.seek(0)
    return stream