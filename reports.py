"""
Module reports.py: Tạo 3 báo cáo chuyên sâu theo đúng mục 5 của SDD:
- Báo cáo 1: Tổng hợp đánh giá số liệu (Tài chính & Hiệu suất, IQR Outlier)
- Báo cáo 2: Đánh giá xu hướng người dùng và dịch vụ được sử dụng (Heatmap, Pareto, Apriori)
- Báo cáo 3: Các hướng phát triển của quán dựa trên dữ liệu (Nhân sự, Combo, Danh mục, Kích cầu)
"""

import pandas as pd
import numpy as np
from typing import Dict, Any
from algorithms import AnalyticsEngine

class ReportGenerator:
    def __init__(self, services_df: pd.DataFrame, products_df: pd.DataFrame, daily_df: pd.DataFrame):
        self.services_df = services_df
        self.products_df = products_df
        self.daily_df = daily_df

    # -------------------------------------------------------------------------
    # BÁO CÁO 1: TỔNG HỢP ĐÁNH GIÁ SỐ LIỆU (TÀI CHÍNH & HIỆU SUẤT)
    # -------------------------------------------------------------------------
    def generate_report_1_financial_summary(self) -> Dict[str, Any]:
        """Tính toán Scorecard KPI, so sánh tăng trưởng MoM/QoQ, Donut Doanh thu và IQR Outlier."""
        total_service_rev = self.daily_df["service_revenue"].sum() if not self.daily_df.empty else 0.0
        total_product_rev = self.daily_df["product_revenue"].sum() if not self.daily_df.empty else 0.0
        total_rev = self.daily_df["total_revenue"].sum() if not self.daily_df.empty else 0.0
        total_cost = self.daily_df["cost_amount"].sum() if not self.daily_df.empty else 0.0
        net_profit = self.daily_df["net_profit"].sum() if not self.daily_df.empty else 0.0

        total_orders = len(self.services_df["transaction_id"].unique()) if not self.services_df.empty else 1
        aov = total_rev / total_orders if total_orders > 0 else 0.0
        gross_margin = (net_profit / total_rev * 100) if total_rev > 0 else 0.0

        # Phát hiện bất thường bằng IQR (Interquartile Range)
        outlier_days = []
        if not self.daily_df.empty and len(self.daily_df) >= 4:
            q25 = self.daily_df["total_revenue"].quantile(0.25)
            q75 = self.daily_df["total_revenue"].quantile(0.75)
            iqr = q75 - q25
            lower_bound = q25 - 1.5 * iqr
            upper_bound = q75 + 1.5 * iqr
            outliers = self.daily_df[(self.daily_df["total_revenue"] < lower_bound) | (self.daily_df["total_revenue"] > upper_bound)]
            for _, r in outliers.iterrows():
                outlier_days.append({
                    "date": str(r["date"]),
                    "revenue": float(r["total_revenue"]),
                    "type": "Tăng đột biến 🚀" if r["total_revenue"] > upper_bound else "Sụt giảm bất thường ⚠️"
                })

        # So sánh 2 nửa chu kỳ (Growth MoM / Period-over-Period)
        growth_rate = 0.0
        if len(self.daily_df) >= 2:
            mid = len(self.daily_df) // 2
            rev_p1 = self.daily_df.iloc[:mid]["total_revenue"].sum()
            rev_p2 = self.daily_df.iloc[mid:]["total_revenue"].sum()
            if rev_p1 > 0:
                growth_rate = ((rev_p2 - rev_p1) / rev_p1) * 100

        return {
            "kpi": {
                "total_revenue": total_rev,
                "service_revenue": total_service_rev,
                "product_revenue": total_product_rev,
                "total_orders": total_orders,
                "aov": aov,
                "net_profit": net_profit,
                "gross_margin": gross_margin,
                "growth_rate": growth_rate
            },
            "outliers": outlier_days,
            "daily_trend": self.daily_df
        }

    # -------------------------------------------------------------------------
    # BÁO CÁO 2: ĐÁNH GIÁ XU HƯỚNG NGƯỜI DÙNG & DỊCH VỤ TIÊU BIỂU
    # -------------------------------------------------------------------------
    def generate_report_2_user_and_service_trends(self) -> Dict[str, Any]:
        """Tạo Heatmap theo giờ & ngày, Bảng Pareto ABC, Retention rate, Cross-selling Apriori."""
        # 1. Heatmap dữ liệu: Ngày trong tuần x Khung giờ
        heatmap_data = None
        if not self.services_df.empty:
            days_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            df_heat = self.services_df.copy()
            df_heat["day_of_week"] = pd.Categorical(df_heat["day_of_week"], categories=days_order, ordered=True)
            pivot = df_heat.pivot_table(index="day_of_week", columns="hour", values="transaction_id", aggfunc="count", fill_value=0)
            heatmap_data = pivot

        # 2. Pareto ABC Services
        pareto_df = AnalyticsEngine.analyze_pareto(self.services_df)

        # 3. Phân tích tệp khách hàng & Tỷ lệ quay lại (Retention)
        retention_stats = {"total_customers": 0, "returning_customers": 0, "retention_rate": 0.0, "avg_visits": 0.0}
        if not self.services_df.empty and "customer_id" in self.services_df.columns:
            cust_tx = self.services_df.groupby("customer_id")["transaction_id"].nunique()
            total_c = len(cust_tx)
            returning_c = (cust_tx > 1).sum()
            retention_stats = {
                "total_customers": total_c,
                "returning_customers": returning_c,
                "retention_rate": (returning_c / total_c * 100) if total_c > 0 else 0.0,
                "avg_visits": float(cust_tx.mean()) if total_c > 0 else 0.0
            }

        # 4. Ma trận bán chéo Apriori
        rules_df = AnalyticsEngine.run_apriori_association_rules(self.services_df, self.products_df)

        return {
            "heatmap": heatmap_data,
            "pareto": pareto_df,
            "retention": retention_stats,
            "rules": rules_df
        }

    # -------------------------------------------------------------------------
    # BÁO CÁO 3: ĐỊNH HƯỚNG PHÁT TRIỂN & ĐỀ XUẤT TỐI ƯU KINH DOANH
    # -------------------------------------------------------------------------
    def generate_report_3_growth_and_decision_strategies(self) -> Dict[str, Any]:
        """Sinh các khuyến nghị tự động (Heuristic Decision Engine) và dự báo hồi quy tuyến tính."""
        pareto_df = AnalyticsEngine.analyze_pareto(self.services_df)
        rules_df = AnalyticsEngine.run_apriori_association_rules(self.services_df, self.products_df)
        forecast_result = AnalyticsEngine.forecast_linear_regression_and_sma(self.daily_df, forecast_days=7)
        recommendations = AnalyticsEngine.generate_actionable_recommendations(
            self.daily_df, self.services_df, self.products_df, pareto_df, rules_df
        )

        return {
            "forecast": forecast_result,
            "recommendations": recommendations
        }