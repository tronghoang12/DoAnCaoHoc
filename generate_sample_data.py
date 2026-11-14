"""
Script generate_sample_data.py: Tự động sinh tệp Excel dữ liệu mẫu 90 ngày
chuẩn theo đúng 3 sheet của tài liệu thiết kế SDD.
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import random

def generate_sample_dataset(file_path="smart_store_sample_data.xlsx"):
    random.seed(42)
    np.random.seed(42)

    start_date = datetime.now() - timedelta(days=90)
    
    # 1. Danh mục dịch vụ chuẩn
    services_list = [
        ("SV01", "Cắt gội tạo kiểu chuẩn Salon", 120000),
        ("SV02", "Uốn phục hồi Collagen cao cấp", 450000),
        ("SV03", "Nhuộm phủ bóng thời trang", 500000),
        ("SV04", "Tẩy tế bào chết & Chăm sóc da đầu", 180000),
        ("SV05", "Gội đầu dưỡng sinh thảo dược", 150000),
        ("SV06", "Hấp dầu phục hồi Keratin", 300000),
        ("SV07", "Dịch vụ sấy tạo kiểu dạ tiệc", 90000)
    ]

    # 2. Danh mục sản phẩm bán lẻ
    products_list = [
        ("PR01", "Tinh dầu dưỡng tóc Moroccanoil", 280000, 160000),
        ("PR02", "Sáp vuốt tóc Volcanic Clay", 220000, 120000),
        ("PR03", "Dầu gội phục hồi hư tổn 500ml", 350000, 200000),
        ("PR04", "Xịt dưỡng bảo vệ tóc trước nhiệt", 150000, 80000),
        ("PR05", "Lược gỡ rối chuyên dụng", 80000, 40000)
    ]

    customers = [f"CUST_{i:03d}" for i in range(1, 120)]
    staffs = [f"STAFF_{i:02d}" for i in range(1, 8)]

    service_logs = []
    product_sales = []
    tx_counter = 1000

    # Phân phối giờ: cao điểm trưa (11-13h) và chiều tối (17-20h)
    hour_weights = [1, 1, 1, 1, 1, 1, 1, 2, 4, 6, 8, 12, 10, 6, 7, 9, 14, 16, 15, 10, 6, 2, 1, 1]

    for day in range(90):
        current_date = start_date + timedelta(days=day)
        # Cuối tuần đông khách hơn 40%
        is_weekend = current_date.weekday() >= 5
        daily_tx_count = random.randint(18, 30) if is_weekend else random.randint(10, 20)

        for _ in range(daily_tx_count):
            tx_id = f"TX_{tx_counter}"
            tx_counter += 1

            hour = random.choices(range(24), weights=hour_weights)[0]
            minute = random.randint(0, 59)
            tx_time = current_date.replace(hour=hour, minute=minute, second=0)

            cust = random.choice(customers)
            stf = random.choice(staffs)

            # Chọn 1-2 dịch vụ
            chosen_sv = random.choice(services_list)
            service_logs.append({
                "transaction_id": tx_id,
                "date_time": tx_time,
                "customer_id": cust,
                "service_id": chosen_sv[0],
                "service_name": chosen_sv[1],
                "service_price": chosen_sv[2],
                "staff_id": stf
            })

            # Xác suất 35% khách mua kèm sản phẩm (tạo mẫu kết hợp Apriori)
            if random.random() < 0.35:
                # Nếu làm uốn/nhuộm thì thường mua tinh dầu hoặc dầu gội phục hồi
                if chosen_sv[0] in ["SV02", "SV03"]:
                    chosen_pr = random.choice([products_list[0], products_list[2]])
                else:
                    chosen_pr = random.choice(products_list)

                product_sales.append({
                    "sale_id": f"SALE_{tx_counter}",
                    "transaction_id": tx_id,
                    "date_time": tx_time,
                    "product_id": chosen_pr[0],
                    "product_name": chosen_pr[1],
                    "quantity": 1,
                    "unit_price": chosen_pr[2],
                    "cost_of_goods": chosen_pr[3]
                })

    sv_df = pd.DataFrame(service_logs)
    pr_df = pd.DataFrame(product_sales)

    # Tổng hợp Daily_Revenue
    sv_revenue = sv_df.groupby(sv_df["date_time"].dt.date)["service_price"].sum()
    pr_revenue = pr_df.groupby(pr_df["date_time"].dt.date)["unit_price"].sum()
    pr_costs = pr_df.groupby(pr_df["date_time"].dt.date)["cost_of_goods"].sum()

    daily_revenue = pd.DataFrame({
        "service_revenue": sv_revenue,
        "product_revenue": pr_revenue,
        "cost_amount": pr_costs
    }).fillna(0.0).reset_index().rename(columns={"date_time": "date"})

    daily_revenue["total_revenue"] = daily_revenue["service_revenue"] + daily_revenue["product_revenue"]
    daily_revenue["discount_amount"] = daily_revenue["total_revenue"] * 0.05
    # Chi phí biến đổi dịch vụ 25%
    daily_revenue["cost_amount"] += daily_revenue["service_revenue"] * 0.25

    # Ghi ra Excel 3 sheet đúng chuẩn SDD
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        sv_df.to_excel(writer, sheet_name="Service_Logs", index=False)
        pr_df.to_excel(writer, sheet_name="Product_Sales", index=False)
        daily_revenue.to_excel(writer, sheet_name="Daily_Revenue", index=False)

    print(f"✅ Đã tạo thành công bộ dữ liệu mẫu: {file_path}")

if __name__ == "__main__":
    generate_sample_dataset()