"""
Hằng số khung DTI (03 nhóm ngành, năm báo cáo, thang điểm trưởng thành 0-3 & 0-100,
06 trụ cột và ma trận so sánh cặp AHP mặc định).
"""

from __future__ import annotations

from typing import Any, Dict, List

INDUSTRIES: Dict[str, str] = {
    "NH": "Ngân hàng – Tài chính",
    "CN": "Công nghệ – Viễn thông",
    "SX": "Sản xuất – Bán lẻ",
}

VALID_YEARS: List[int] = [2022, 2023, 2024, 2025]

MATURITY_LABELS: Dict[int, str] = {
    0: "Mức 0 - Chưa đề cập",
    1: "Mức 1 - Định hướng / Kế hoạch",
    2: "Mức 2 - Đang triển khai / Vận hành từng phần",
    3: "Mức 3 - Vận hành hiệu quả / Có minh chứng định lượng",
}

DTI_MATURITY_LEVELS_100: List[Dict[str, Any]] = [
    {"level": 0, "min_score": 0.0, "max_score": 15.0, "label": "Mức 0 - Chưa chuyển đổi số"},
    {"level": 1, "min_score": 15.0, "max_score": 35.0, "label": "Mức 1 - Khởi động"},
    {"level": 2, "min_score": 35.0, "max_score": 55.0, "label": "Mức 2 - Bắt đầu"},
    {"level": 3, "min_score": 55.0, "max_score": 75.0, "label": "Mức 3 - Hình thành"},
    {"level": 4, "min_score": 75.0, "max_score": 90.0, "label": "Mức 4 - Nâng cao"},
    {"level": 5, "min_score": 90.0, "max_score": 100.01, "label": "Mức 5 - Dẫn dắt"},
]

PILLARS: List[Dict[str, Any]] = [
    {
        "pillar_code": "CX",
        "pillar_id": "P1",
        "pillar_name": "1. Trải nghiệm số cho khách hàng",
        "description": "Đánh giá năng lực tương tác đa kênh, bán hàng trên nền tảng số, cá nhân hóa dịch vụ và chăm sóc khách hàng bằng công nghệ số.",
        "default_ahp_weight": 0.1932,
    },
    {
        "pillar_code": "ST",
        "pillar_id": "P2",
        "pillar_name": "2. Chiến lược chuyển đổi số",
        "description": "Đánh giá tầm nhìn chiến lược số, kế hoạch phân bổ nguồn lực ngân sách đầu tư công nghệ và đổi mới mô hình kinh doanh số.",
        "default_ahp_weight": 0.1748,
    },
    {
        "pillar_code": "IN",
        "pillar_id": "P3",
        "pillar_name": "3. Hạ tầng và công nghệ số",
        "description": "Đánh giá hạ tầng điện toán đám mây, mạng lõi, các hệ thống phần mềm quản trị lõi (ERP/Core/CRM) và năng lực an toàn thông tin.",
        "default_ahp_weight": 0.1955,
    },
    {
        "pillar_code": "OP",
        "pillar_id": "P4",
        "pillar_name": "4. Vận hành số hóa",
        "description": "Đánh giá mức độ số hóa quy trình nội bộ, văn phòng không giấy tờ, tự động hóa quy trình (RPA/IoT) và quản trị rủi ro/chuỗi cung ứng số.",
        "default_ahp_weight": 0.1605,
    },
    {
        "pillar_code": "CU",
        "pillar_id": "P5",
        "pillar_name": "5. Chuyển đổi số văn hóa doanh nghiệp",
        "description": "Đánh giá bộ máy lãnh đạo chuyên trách chuyển đổi số, hoạt động đào tạo kỹ năng số và môi trường làm việc số linh hoạt.",
        "default_ahp_weight": 0.1095,
    },
    {
        "pillar_code": "DA",
        "pillar_id": "P6",
        "pillar_name": "6. Dữ liệu và tài sản thông tin",
        "description": "Đánh giá việc xây dựng kho dữ liệu tập trung (Data Warehouse/Data Lake), quản trị dữ liệu và ứng dụng phân tích Big Data/BI/AI.",
        "default_ahp_weight": 0.1665,
    },
]

# Ma trận so sánh cặp AHP 6x6 giữa 6 trụ cột (CX, ST, IN, OP, CU, DA) với CR < 0.01 (< 0.10)
DEFAULT_AHP_PILLAR_MATRIX: List[List[float]] = [
    [1.0000, 1.1500, 1.0000, 1.2000, 1.7500, 1.1500],  # CX
    [1 / 1.1500, 1.0000, 0.9000, 1.1000, 1.6000, 1.0500],  # ST
    [1.0000, 1 / 0.9000, 1.0000, 1.2500, 1.8000, 1.1500],  # IN
    [1 / 1.2000, 1 / 1.1000, 1 / 1.2500, 1.0000, 1.4500, 0.9500],  # OP
    [1 / 1.7500, 1 / 1.6000, 1 / 1.8000, 1 / 1.4500, 1.0000, 1 / 1.5000],  # CU
    [1 / 1.1500, 1 / 1.0500, 1 / 1.1500, 1 / 0.9500, 1.5000, 1.0000],  # DA
]

# Ma trận so sánh cặp AHP 3x3 cho 3 chỉ báo trong từng trụ cột (CR < 0.02 < 0.10)
DEFAULT_AHP_INDICATOR_MATRICES: Dict[str, List[List[float]]] = {
    "CX": [
        [1.0000, 1.3500, 1.1500],  # CX1
        [1 / 1.3500, 1.0000, 0.8500],  # CX2
        [1 / 1.1500, 1 / 0.8500, 1.0000],  # CX3
    ],
    "ST": [
        [1.0000, 1.1000, 1.2500],  # ST1
        [1 / 1.1000, 1.0000, 1.1500],  # ST2
        [1 / 1.2500, 1 / 1.1500, 1.0000],  # ST3
    ],
    "IN": [
        [1.0000, 0.8500, 1.1000],  # IN1
        [1 / 0.8500, 1.0000, 1.3000],  # IN2
        [1 / 1.1000, 1 / 1.3000, 1.0000],  # IN3
    ],
    "OP": [
        [1.0000, 1.1000, 1.2500],  # OP1
        [1 / 1.1000, 1.0000, 1.1500],  # OP2
        [1 / 1.2500, 1 / 1.1500, 1.0000],  # OP3
    ],
    "CU": [
        [1.0000, 1.2000, 1.4000],  # CU1
        [1 / 1.2000, 1.0000, 1.1500],  # CU2
        [1 / 1.4000, 1 / 1.1500, 1.0000],  # CU3
    ],
    "DA": [
        [1.0000, 1.2500, 0.9000],  # DA1
        [1 / 1.2500, 1.0000, 0.7500],  # DA2
        [1 / 0.9000, 1 / 0.7500, 1.0000],  # DA3
    ],
}
