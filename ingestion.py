"""
Module ingestion.py: Kiểm tra Schema, điền khuyết thiếu, chuẩn hóa định dạng DateTime và số liệu.
Đảm bảo độ chịu lỗi và thời gian thực thi < 3s.
"""

import pandas as pd
import numpy as np
from typing import Dict, Tuple, Optional

# Định nghĩa các trường bắt buộc theo SDD
REQUIRED_SCHEMAS = {
    "Service_Logs": [
        "transaction_id", "date_time", "customer_id", 
        "service_id", "service_name", "service_price", "staff_id"
    ],
    "Product_Sales": [
        "sale_id", "transaction_id", "date_time", 
        "product_id", "product_name", "quantity", "unit_price", "cost_of_goods"
    ],
    "Daily_Revenue": [
        "date", "service_revenue", "product_revenue", 
        "total_revenue", "discount_amount", "cost_amount"
    ]
}

class DataIngestionPipeline:
    def __init__(self):
        self.validation_errors = []

    def load_from_excel(self, file_path_or_buffer) -> Dict[str, pd.DataFrame]:
        """Tải dữ liệu từ workbook Excel có 3 sheet hoặc tự động ánh xạ sheet tương ứng."""
        excel_file = pd.ExcelFile(file_path_or_buffer)
        sheet_names = excel_file.sheet_names
        data_dict = {}

        # Ánh xạ mềm dẻo tên sheet (không phân biệt hoa thường)
        for expected_name in REQUIRED_SCHEMAS.keys():
            matched_sheet = None
            for s in sheet_names:
                if s.strip().lower() == expected_name.lower():
                    matched_sheet = s
                    break
            if matched_sheet:
                data_dict[expected_name] = pd.read_excel(excel_file, sheet_name=matched_sheet)
            else:
                data_dict[expected_name] = pd.DataFrame()

        return data_dict

    def clean_service_logs(self, df: pd.DataFrame) -> pd.DataFrame:
        """Làm sạch bảng Service_Logs."""
        if df.empty:
            return pd.DataFrame(columns=REQUIRED_SCHEMAS["Service_Logs"])

        df = df.copy()
        # Chuẩn hóa tên cột
        df.columns = [str(c).strip().lower() for c in df.columns]

        # Kiểm tra và thêm cột nếu thiếu
        for col in REQUIRED_SCHEMAS["Service_Logs"]:
            if col not in df.columns:
                df[col] = np.nan

        # Chuyển đổi datetime
        df["date_time"] = pd.to_datetime(df["date_time"], errors="coerce")
        # Điền khuyết thiếu datetime bằng mốc hiện tại nếu lỗi toàn bộ
        df["date_time"] = df["date_time"].fillna(pd.Timestamp.now())

        # Chuẩn hóa kiểu số
        df["service_price"] = pd.to_numeric(df["service_price"], errors="coerce").fillna(0.0)

        # Xử lý chuỗi
        df["transaction_id"] = df["transaction_id"].astype(str).str.strip().replace("nan", "TX_UNKNOWN")
        df["customer_id"] = df["customer_id"].astype(str).str.strip().replace("nan", "CUST_ANONYMOUS")
        df["service_name"] = df["service_name"].astype(str).str.strip().replace("nan", "Dịch vụ chưa đặt tên")
        df["staff_id"] = df["staff_id"].astype(str).str.strip().replace("nan", "STAFF_01")

        # Thêm các cột phụ trợ phục vụ phân tích
        df["date"] = df["date_time"].dt.date
        df["hour"] = df["date_time"].dt.hour
        df["day_of_week"] = df["date_time"].dt.day_name()

        return df

    def clean_product_sales(self, df: pd.DataFrame) -> pd.DataFrame:
        """Làm sạch bảng Product_Sales."""
        if df.empty:
            return pd.DataFrame(columns=REQUIRED_SCHEMAS["Product_Sales"])

        df = df.copy()
        df.columns = [str(c).strip().lower() for c in df.columns]

        for col in REQUIRED_SCHEMAS["Product_Sales"]:
            if col not in df.columns:
                df[col] = np.nan

        df["date_time"] = pd.to_datetime(df["date_time"], errors="coerce").fillna(pd.Timestamp.now())
        df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce").fillna(1).astype(int)
        df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce").fillna(0.0)
        df["cost_of_goods"] = pd.to_numeric(df["cost_of_goods"], errors="coerce").fillna(0.0)

        df["transaction_id"] = df["transaction_id"].astype(str).str.strip().replace("nan", "TX_UNKNOWN")
        df["product_name"] = df["product_name"].astype(str).str.strip().replace("nan", "Sản phẩm khác")
        df["line_total"] = df["quantity"] * df["unit_price"]
        df["line_cost"] = df["quantity"] * df["cost_of_goods"]
        df["date"] = df["date_time"].dt.date

        return df

    def clean_or_generate_daily_revenue(
        self, 
        daily_df: pd.DataFrame, 
        service_df: pd.DataFrame, 
        product_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Nếu bảng Daily_Revenue đã có thì làm sạch.
        Nếu rỗng hoặc thiếu, tự động tổng hợp từ Service_Logs và Product_Sales!
        """
        if not daily_df.empty and len(daily_df) > 0:
            df = daily_df.copy()
            df.columns = [str(c).strip().lower() for c in df.columns]
            df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date
            for c in ["service_revenue", "product_revenue", "total_revenue", "discount_amount", "cost_amount"]:
                if c in df.columns:
                    df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
                else:
                    df[c] = 0.0
            df["net_profit"] = df["total_revenue"] - df["discount_amount"] - df["cost_amount"]
            return df.sort_values("date").reset_index(drop=True)

        # Tự động tính toán tổng hợp từ 2 bảng chi tiết
        s_agg = service_df.groupby("date")["service_price"].sum().rename("service_revenue")
        p_agg = product_df.groupby("date")["line_total"].sum().rename("product_revenue")
        p_cost = product_df.groupby("date")["line_cost"].sum().rename("cost_amount")

        merged = pd.concat([s_agg, p_agg, p_cost], axis=1).fillna(0.0).reset_index()
        merged["date"] = pd.to_datetime(merged["date"]).dt.date
        merged["total_revenue"] = merged["service_revenue"] + merged["product_revenue"]
        merged["discount_amount"] = 0.0
        # Giả định chi phí vận hành dịch vụ ~ 30% giá dịch vụ nếu chưa có
        merged["cost_amount"] = merged["cost_amount"] + (merged["service_revenue"] * 0.3)
        merged["net_profit"] = merged["total_revenue"] - merged["cost_amount"]

        return merged.sort_values("date").reset_index(drop=True)

    def process_all(self, file_path_or_buffer) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Quy trình tổng thể tiếp nhận & xử lý dữ liệu hoàn chỉnh."""
        raw_dict = self.load_from_excel(file_path_or_buffer)
        clean_services = self.clean_service_logs(raw_dict.get("Service_Logs", pd.DataFrame()))
        clean_products = self.clean_product_sales(raw_dict.get("Product_Sales", pd.DataFrame()))
        clean_daily = self.clean_or_generate_daily_revenue(
            raw_dict.get("Daily_Revenue", pd.DataFrame()), 
            clean_services, 
            clean_products
        )
        return clean_services, clean_products, clean_daily