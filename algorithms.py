"""
Module algorithms.py: Triển khai 4 thuật toán theo SDD:
1. Linear Regression & Moving Average (Hồi quy tuyến tính & Trung bình trượt)
2. Pareto Analysis 80/20 & Phân loại ABC
3. Khai phá luật kết hợp Apriori (Association Rule Mining: Support, Confidence, Lift)
4. Rule-Based Heuristic Decision Engine (Mô hình suy luận khuyến nghị kinh doanh)
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Any
from sklearn.linear_model import LinearRegression

class AnalyticsEngine:
    """Bộ giải thuật phân tích kinh doanh thông minh SSA."""

    # -------------------------------------------------------------
    # 1. LINEAR REGRESSION & MOVING AVERAGE
    # -------------------------------------------------------------
    @staticmethod
    def forecast_linear_regression_and_sma(daily_df: pd.DataFrame, forecast_days: int = 7) -> Dict[str, Any]:
        """
        Dự báo xu hướng doanh thu bằng Hồi quy tuyến tính (y = beta0 + beta1 * t)
        và tính đường trung bình trượt SMA 7 ngày.
        """
        if daily_df.empty or len(daily_df) < 2:
            return {
                "slope": 0.0, "intercept": 0.0, "trend": "Không đủ dữ liệu",
                "historical_dates": [], "historical_values": [], "sma_7": [],
                "forecast_dates": [], "forecast_values": [], "lower_bounds": [], "upper_bounds": []
            }

        df = daily_df.sort_values("date").reset_index(drop=True)
        y = df["total_revenue"].values
        n = len(y)
        X = np.arange(n).reshape(-1, 1)

        model = LinearRegression()
        model.fit(X, y)
        slope = float(model.coef_[0])
        intercept = float(model.intercept_)

        # Đánh giá xu hướng
        if slope > 50000:
            trend = "Tăng trưởng tích cực ↗"
        elif slope < -50000:
            trend = "Suy giảm cảnh báo ↘"
        else:
            trend = "Bình ổn / Đi ngang →"

        # Tính Simple Moving Average (SMA k=7)
        sma_7 = pd.Series(y).rolling(window=7, min_periods=1).mean().tolist()

        # Dự báo tương lai
        future_X = np.arange(n, n + forecast_days).reshape(-1, 1)
        future_preds = model.predict(future_X)
        future_preds = np.maximum(future_preds, 0) # Không âm

        # Tính độ lệch chuẩn sai số (Standard Error) để ra cận trên/dưới
        residuals = y - model.predict(X)
        std_error = float(np.std(residuals)) if len(residuals) > 0 else 0.0

        last_date = pd.to_datetime(df["date"].iloc[-1])
        future_dates = [(last_date + pd.Timedelta(days=i)).strftime("%Y-%m-%d") for i in range(1, forecast_days + 1)]

        return {
            "slope": slope,
            "intercept": intercept,
            "trend": trend,
            "historical_dates": [str(d) for d in df["date"]],
            "historical_values": y.tolist(),
            "sma_7": sma_7,
            "forecast_dates": future_dates,
            "forecast_values": future_preds.tolist(),
            "lower_bounds": np.maximum(future_preds - 1.5 * std_error, 0).tolist(),
            "upper_bounds": (future_preds + 1.5 * std_error).tolist()
        }

    # -------------------------------------------------------------
    # 2. PARETO ANALYSIS (80/20) & ABC CLASSIFICATION
    # -------------------------------------------------------------
    @staticmethod
    def analyze_pareto(services_df: pd.DataFrame) -> pd.DataFrame:
        """
        Phân loại dịch vụ theo Pareto:
        - Nhóm A (Cốt lõi): Đóng góp tích lũy <= 80%
        - Nhóm B (Tiềm năng): Đóng góp tích lũy từ 80% - 95%
        - Nhóm C (Kém hiệu quả): Đóng góp tích lũy > 95%
        """
        if services_df.empty:
            return pd.DataFrame()

        # Tổng hợp doanh thu và lượt chọn theo từng dịch vụ
        agg = services_df.groupby("service_name").agg(
            revenue=("service_price", "sum"),
            orders_count=("transaction_id", "count")
        ).reset_index()

        total_rev = agg["revenue"].sum()
        if total_rev == 0:
            agg["pareto_class"] = "C"
            return agg

        agg = agg.sort_values("revenue", ascending=False).reset_index(drop=True)
        agg["revenue_share"] = (agg["revenue"] / total_rev) * 100
        agg["cumulative_share"] = agg["revenue_share"].cumsum()

        def assign_class(cum_val):
            if cum_val <= 80.0:
                return "A (Cốt lõi)"
            elif cum_val <= 95.0:
                return "B (Tiềm năng)"
            else:
                return "C (Kém hiệu quả)"

        agg["pareto_class"] = agg["cumulative_share"].apply(assign_class)
        return agg

    # -------------------------------------------------------------
    # 3. APRIORI ALGORITHM (BASKET ANALYSIS / CROSS-SELLING)
    # -------------------------------------------------------------
    @staticmethod
    def run_apriori_association_rules(
        services_df: pd.DataFrame, 
        products_df: pd.DataFrame, 
        min_support: float = 0.02, 
        min_confidence: float = 0.2
    ) -> pd.DataFrame:
        """
        Khai phá luật kết hợp giữa Dịch vụ và Sản phẩm theo transaction_id.
        Support: P(A ∩ B), Confidence: P(B|A), Lift: P(B|A) / P(B).
        """
        # Thu thập các mặt hàng (item) trong từng transaction
        s_items = services_df[["transaction_id", "service_name"]].rename(columns={"service_name": "item"})
        s_items["item_type"] = "Dịch vụ"
        
        p_items = products_df[["transaction_id", "product_name"]].rename(columns={"product_name": "item"})
        p_items["item_type"] = "Sản phẩm"

        combined = pd.concat([s_items, p_items], ignore_index=True).dropna()
        if combined.empty:
            return pd.DataFrame(columns=["item_A", "item_B", "support", "confidence", "lift"])

        # Nhóm thành các giao dịch (Transactions)
        tx_groups = combined.groupby("transaction_id")["item"].apply(lambda s: sorted(list(set(s))))
        total_tx = len(tx_groups)
        if total_tx < 2:
            return pd.DataFrame(columns=["item_A", "item_B", "support", "confidence", "lift"])

        # 1-itemsets counts
        item_counts = {}
        for items in tx_groups:
            for it in items:
                item_counts[it] = item_counts.get(it, 0) + 1

        # 2-itemsets counts
        pair_counts = {}
        for items in tx_groups:
            k = len(items)
            for i in range(k):
                for j in range(i + 1, k):
                    pair = (items[i], items[j])
                    pair_counts[pair] = pair_counts.get(pair, 0) + 1

        rules = []
        for (item_1, item_2), count_12 in pair_counts.items():
            supp_12 = count_12 / total_tx
            if supp_12 < min_support:
                continue

            # Chiều: item_1 -> item_2
            supp_1 = item_counts[item_1] / total_tx
            supp_2 = item_counts[item_2] / total_tx
            conf_12 = supp_12 / supp_1 if supp_1 > 0 else 0
            lift_12 = conf_12 / supp_2 if supp_2 > 0 else 0

            if conf_12 >= min_confidence:
                rules.append({
                    "item_A": item_1,
                    "item_B": item_2,
                    "support": round(supp_12 * 100, 2),
                    "confidence": round(conf_12 * 100, 2),
                    "lift": round(lift_12, 2)
                })

            # Chiều ngược lại: item_2 -> item_1
            conf_21 = supp_12 / supp_2 if supp_2 > 0 else 0
            lift_21 = conf_21 / supp_1 if supp_1 > 0 else 0
            if conf_21 >= min_confidence:
                rules.append({
                    "item_A": item_2,
                    "item_B": item_1,
                    "support": round(supp_12 * 100, 2),
                    "confidence": round(conf_21 * 100, 2),
                    "lift": round(lift_21, 2)
                })

        rules_df = pd.DataFrame(rules)
        if not rules_df.empty:
            rules_df = rules_df.sort_values(by=["lift", "confidence"], ascending=[False, False]).reset_index(drop=True)
        return rules_df

    # -------------------------------------------------------------
    # 4. RULE-BASED HEURISTIC DECISION ENGINE
    # -------------------------------------------------------------
    @staticmethod
    def generate_actionable_recommendations(
        daily_df: pd.DataFrame, 
        services_df: pd.DataFrame, 
        products_df: pd.DataFrame,
        pareto_df: pd.DataFrame,
        rules_df: pd.DataFrame
    ) -> List[Dict[str, str]]:
        """
        Tự động tạo các chiến lược khuyến nghị thực thi bằng Heuristic Rules:
        1. Phân bổ nhân sự giờ cao điểm
        2. Gói combo sản phẩm - dịch vụ dựa trên Apriori
        3. Tối ưu danh mục dịch vụ nhóm A & C
        4. Kích cầu khung giờ vàng vắng khách
        """
        recs = []

        # Rule 1: Khung giờ cao điểm & Điều phối nhân sự
        if not services_df.empty:
            hourly_counts = services_df.groupby("hour")["transaction_id"].count()
            avg_hourly = hourly_counts.mean()
            peak_hours = hourly_counts[hourly_counts > 1.4 * avg_hourly].index.tolist()
            if peak_hours:
                peak_str = ", ".join([f"{h}h:00 - {h+1}h:00" for h in sorted(peak_hours)])
                recs.append({
                    "category": "Điều phối Nhân sự & Vận hành",
                    "status": "Cảnh báo Cao điểm",
                    "title": f"Quá tải cục bộ vào các khung giờ {peak_str}",
                    "action": f"Lưu lượng khách vượt hơn 40% trung bình ngày vào các khung giờ trên. "
                              f"Khuyến nghị: Bố trí thêm 1-2 kỹ thuật viên/nhân viên ca gãy, yêu cầu khách đặt lịch hẹn trước "
                              f"(Appointment Booking) và chuẩn bị sẵn đồ nghề để giảm thời gian chờ đợi của khách."
                })

            # Rule 4: Kích cầu khung giờ vắng khách (Off-peak Happy Hours)
            offpeak_hours = hourly_counts[(hourly_counts < 0.6 * avg_hourly) & (hourly_counts.index >= 9) & (hourly_counts.index <= 20)].index.tolist()
            if offpeak_hours:
                offpeak_str = ", ".join([f"{h}h" for h in sorted(offpeak_hours)])
                recs.append({
                    "category": "Chương trình Kích cầu",
                    "status": "Cơ hội Doanh thu",
                    "title": f"Tạo chương trình 'Happy Hours' vào khung giờ vắng khách ({offpeak_str})",
                    "action": f"Các khung giờ này đang thừa công suất ghế và nhân sự rảnh rỗi. "
                              f"Đề xuất: Giảm giá 15% - 20% hoặc tặng voucher dịch vụ phụ trợ cho khách hàng sử dụng dịch vụ trong khoảng giờ này."
                })

        # Rule 2: Gói Combo / Bundling từ Apriori
        if not rules_df.empty:
            top_lift_rule = rules_df[rules_df["lift"] > 1.2].head(2)
            for _, r in top_lift_rule.iterrows():
                recs.append({
                    "category": "Chiến lược Gói Combo (Bundling)",
                    "status": "Đòn bẩy Bán chéo",
                    "title": f"Tạo Combo ưu đãi: [{r['item_A']}] + [{r['item_B']}]",
                    "action": f"Khách hàng sử dụng '{r['item_A']}' có xu hướng chọn kèm '{r['item_B']}' "
                              f"với độ nâng Lift = {r['lift']} (độ tin cậy {r['confidence']}%). "
                              f"Đề xuất: Thiết lập gói dịch vụ trọn gói giảm 10% khi mua kèm để tăng giá trị đơn hàng trung bình (AOV)."
                })

        # Rule 3: Tối ưu danh mục dịch vụ theo Pareto (Ngôi sao & Nhóm C)
        if not pareto_df.empty:
            group_a = pareto_df[pareto_df["pareto_class"].str.contains("A")]["service_name"].tolist()
            group_c = pareto_df[pareto_df["pareto_class"].str.contains("C")]["service_name"].tolist()

            if group_a:
                recs.append({
                    "category": "Tối ưu Danh mục Dịch vụ",
                    "status": "Dịch vụ Ngôi sao (Core)",
                    "title": f"Bảo vệ và nâng cấp dịch vụ nhóm A ({', '.join(group_a[:3])})",
                    "action": f"Đây là các dịch vụ trụ cột đóng góp tới 80% doanh thu. "
                              f"Khuyến nghị: Chuẩn hóa quy trình chăm sóc khách hàng xuất sắc, đào tạo tay nghề nhân viên và giữ chất lượng ổn định tối đa."
                })

            if group_c:
                recs.append({
                    "category": "Tối ưu Chi phí",
                    "status": "Cắt giảm / Cải tổ",
                    "title": f"Rà soát hoặc loại bỏ dịch vụ nhóm C ({', '.join(group_c[:3])})",
                    "action": f"Các dịch vụ này chiếm chi phí lưu kho nguyên vật liệu và thời gian đào tạo nhưng chỉ đóng góp dưới 5% doanh thu. "
                              f"Đề xuất: Xem xét tinh gọn menu, đóng gói kèm dịch vụ chính hoặc dừng cung cấp."
                })

        # Rule 5: Tỷ lệ khách quay lại (Retention Rate)
        if not services_df.empty and "customer_id" in services_df.columns:
            cust_counts = services_df.groupby("customer_id")["transaction_id"].nunique()
            returning_custs = (cust_counts > 1).sum()
            total_custs = len(cust_counts)
            retention_rate = (returning_custs / total_custs) * 100 if total_custs > 0 else 0
            if retention_rate < 30.0:
                recs.append({
                    "category": "Chăm sóc Khách hàng (Retention)",
                    "status": "Cần cải thiện",
                    "title": f"Tỷ lệ khách hàng quay lại chỉ đạt {retention_rate:.1f}%",
                    "action": "Tỷ lệ tái sử dụng dịch vụ dưới mức chuẩn (30%). Cần triển khai hệ thống thẻ tích điểm, gửi tin nhắn Zalo/SMS cảm ơn kèm voucher giảm giá 10% cho lần ghé tiếp theo trong vòng 14 ngày."
                })
    # -------------------------------------------------------------
    # 5. PHÂN KHÚC KHÁCH HÀNG RFM (RECENCY, FREQUENCY, MONETARY)
    # -------------------------------------------------------------
    @staticmethod
    def analyze_rfm_segmentation(services_df: pd.DataFrame, daily_df: pd.DataFrame) -> Dict[str, Any]:
        """
        Phân khúc khách hàng theo mô hình RFM:
        - Recency (R): Số ngày kể từ lần ghé gần nhất
        - Frequency (F): Tổng số lần giao dịch
        - Monetary (M): Tổng số tiền đã chi tiêu
        """
        if services_df.empty or "customer_id" not in services_df.columns:
            return {"df": pd.DataFrame(), "summary": {}}

        # Mốc thời gian tham chiếu là ngày cuối cùng trong dữ liệu
        max_date = pd.to_datetime(services_df["date_time"]).max()

        rfm = services_df.groupby("customer_id").agg(
            last_date=("date_time", "max"),
            frequency=("transaction_id", "nunique"),
            monetary=("service_price", "sum")
        ).reset_index()

        rfm["recency"] = (max_date - pd.to_datetime(rfm["last_date"])).dt.days

        # Phân chia phân khúc dựa trên ngưỡng định lượng
        def classify_segment(row):
            r, f, m = row["recency"], row["frequency"], row["monetary"]
            if r <= 15 and f >= 4:
                return "VIP/Champions"
            elif r <= 30 and f >= 2:
                return "Loyal"
            elif r <= 20 and f == 1:
                return "New Customers"
            elif r > 45 and f >= 2:
                return "At-Risk/Churn"
            else:
                return "Promising/Need Attention"

        rfm["segment"] = rfm.apply(classify_segment, axis=1)
        summary = rfm["segment"].value_counts().to_dict()

        return {
            "df": rfm,
            "summary": summary
        }

    # -------------------------------------------------------------
    # 6. MA TRẬN BCG (BOSTON CONSULTING GROUP) CHO DỊCH VỤ
    # -------------------------------------------------------------
    @staticmethod
    def analyze_bcg_matrix(services_df: pd.DataFrame) -> Dict[str, Any]:
        """
        Phân loại dịch vụ theo ma trận BCG:
        - Tỷ trọng doanh thu (Thị phần)
        - Tốc độ tăng trưởng số lượt chọn
        """
        if services_df.empty:
            return {"df": pd.DataFrame(), "stars": [], "cows": [], "questions": [], "dogs": []}

        # Chia chu kỳ thành 2 nửa để tính tốc độ tăng trưởng
        half_date = services_df["date_time"].min() + (services_df["date_time"].max() - services_df["date_time"].min()) / 2
        p1 = services_df[services_df["date_time"] < half_date]
        p2 = services_df[services_df["date_time"] >= half_date]

        agg_all = services_df.groupby("service_name").agg(
            revenue=("service_price", "sum"),
            orders_total=("transaction_id", "count")
        )
        total_rev = agg_all["revenue"].sum()
        agg_all["revenue_share"] = (agg_all["revenue"] / max(total_rev, 1)) * 100

        # Lượt chọn từng nửa kỳ
        p1_counts = p1.groupby("service_name")["transaction_id"].count()
        p2_counts = p2.groupby("service_name")["transaction_id"].count()

        growth_dict = {}
        for s in agg_all.index:
            c1 = p1_counts.get(s, 1)
            c2 = p2_counts.get(s, 1)
            growth = ((c2 - c1) / max(c1, 1)) * 100
            growth_dict[s] = growth

        agg_all["growth_rate"] = agg_all.index.map(growth_dict)

        # Ngưỡng phân loại
        avg_share = agg_all["revenue_share"].mean()
        avg_growth = agg_all["growth_rate"].mean()

        def assign_bcg(row):
            high_share = row["revenue_share"] >= avg_share
            high_growth = row["growth_rate"] >= avg_growth
            if high_share and high_growth:
                return "Ngôi sao (Star)"
            elif high_share and not high_growth:
                return "Bò sữa (Cash Cow)"
            elif not high_share and high_growth:
                return "Tiềm năng (Question Mark)"
            else:
                return "Kém hiệu quả (Dog)"

        agg_all["bcg_category"] = agg_all.apply(assign_bcg, axis=1)
        res_df = agg_all.reset_index()

        stars = res_df[res_df["bcg_category"].str.contains("Ngôi sao")]["service_name"].tolist()
        cows = res_df[res_df["bcg_category"].str.contains("Bò sữa")]["service_name"].tolist()
        questions = res_df[res_df["bcg_category"].str.contains("Tiềm năng")]["service_name"].tolist()
        dogs = res_df[res_df["bcg_category"].str.contains("Kém hiệu quả")]["service_name"].tolist()

        return {
            "df": res_df,
            "stars": stars,
            "cows": cows,
            "questions": questions,
            "dogs": dogs
        }
        return recs