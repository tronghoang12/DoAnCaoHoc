"""
Định nghĩa Khung dữ liệu 06 Trụ cột – 18 Chỉ báo Đánh giá Mức độ Chuyển đổi số (DTI)
theo Quyết định 2158/QĐ-BTTTT và Ma trận so sánh cặp AHP mặc định.
"""

from typing import Dict, List, Optional, Any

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

INDICATORS_18: List[Dict[str, Any]] = [
    # ==================== PILLAR 1: CX ====================
    {
        "field_code": "CX1",
        "pillar_code": "CX",
        "pillar_name": "1. Trải nghiệm số cho khách hàng",
        "field_name": "Kênh tương tác và bán hàng số",
        "verification_question": "Doanh nghiệp có triển khai ứng dụng di động (Mobile App), cổng giao dịch trực tuyến, thương mại điện tử hoặc kênh bán hàng số phục vụ khách hàng không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "kênh số", "bán hàng trực tuyến", "thương mại điện tử", "ứng dụng di động",
            "mobile app", "giao dịch trực tuyến", "kênh tương tác số", "digital banking",
            "e-commerce", "cổng thông tin khách hàng", "ngân hàng số", "siêu ứng dụng",
            "bán hàng đa kênh", "cổng dịch vụ khách hàng", "website bán hàng", "đặt lịch trực tuyến",
            "qr code", "ví điện tử", "digital channel", "online banking", "mobile banking",
            "e-payment", "ekyc", "giao dịch điện tử"
        ],
        "keywords_by_industry": {
            "NH": ["VCB Digibank", "BIDV SmartBanking", "Mobile Banking", "Internet Banking", "mở tài khoản eKYC", "ngân hàng số", "giao dịch qua kênh số"],
            "CN": ["cổng dịch vụ trực tuyến", "ứng dụng MyViettel", "FPT Shop online", "nền tảng số", "đăng ký dịch vụ trực tuyến", "self-care portal"],
            "SX": ["đặt hàng trực tuyến", "cổng đặt hàng B2B", "website thương mại điện tử", "Giấc Mơ Sữa Việt", "kênh bán hàng online", "ứng dụng đặt hàng"]
        },
        "rubric": {
            0: "Chưa đề cập đến kênh tương tác hoặc bán hàng số trong báo cáo.",
            1: "Mới dừng ở định hướng, kế hoạch phát triển kênh bán hàng trực tuyến hoặc ứng dụng số.",
            2: "Đã triển khai và đưa vào vận hành ứng dụng di động, website giao dịch hoặc kênh bán hàng số.",
            3: "Vận hành hiệu quả kênh bán hàng/giao dịch số với minh chứng định lượng cụ thể (số lượng người dùng, tỷ lệ % giao dịch số, doanh thu kênh số)."
        },
    },
    {
        "field_code": "CX2",
        "pillar_code": "CX",
        "pillar_name": "1. Trải nghiệm số cho khách hàng",
        "field_name": "Cá nhân hóa sản phẩm, dịch vụ số",
        "verification_question": "Doanh nghiệp có ứng dụng công nghệ dữ liệu/AI để cá nhân hóa trải nghiệm, gợi ý sản phẩm hoặc thiết kế gói dịch vụ số theo hành vi khách hàng không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "cá nhân hóa", "trải nghiệm khách hàng", "hành vi khách hàng", "gợi ý sản phẩm",
            "chân dung khách hàng 360", "customer 360", "thiết kế riêng", "theo nhu cầu",
            "phân khúc khách hàng", "recommendation", "tối ưu trải nghiệm",
            "customer experience", "nps", "csat", "chân dung khách hàng",
            "digital loyalty", "tailored services", "segmentation"
        ],
        "keywords_by_industry": {
            "NH": ["tài chính cá nhân hóa", "gợi ý sản phẩm tín dụng", "chân dung khách hàng 360", "gói tài khoản số chuyên biệt", "DigiUp", "scoring khách hàng"],
            "CN": ["cá nhân hóa gói cước", "AI gợi ý nội dung", "phân tích hành vi người dùng", "dịch vụ số may đo", "customer insight"],
            "SX": ["cá nhân hóa dinh dưỡng", "chương trình khách hàng thân thiết số", "loyalty app", "gợi ý đơn hàng thông minh", "ưu đãi theo hành vi mua sắm"]
        },
        "rubric": {
            0: "Chưa đề cập đến hoạt động cá nhân hóa sản phẩm, dịch vụ số.",
            1: "Đề cập định hướng nghiên cứu hành vi khách hàng để cá nhân hóa dịch vụ trong tương lai.",
            2: "Đã triển khai công cụ phân tích chân dung khách hàng (Customer 360/CRM) để cá nhân hóa sản phẩm, ưu đãi số.",
            3: "Triển khai sâu cá nhân hóa bằng AI/Big Data kèm số liệu định lượng (tỷ lệ chuyển đổi, mức độ hài lòng CSAT/NPS, số chiến dịch cá nhân hóa)."
        },
    },
    {
        "field_code": "CX3",
        "pillar_code": "CX",
        "pillar_name": "1. Trải nghiệm số cho khách hàng",
        "field_name": "Chăm sóc khách hàng đa kênh (Omni-channel)",
        "verification_question": "Doanh nghiệp có vận hành nền tảng chăm sóc khách hàng đa kênh hợp nhất (Omni-channel Contact Center, Chatbot AI, Voicebot) không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "đa kênh", "omni-channel", "omnichannel", "chăm sóc khách hàng", "tổng đài thông minh",
            "chatbot", "voicebot", "trợ lý ảo", "contact center", "omnicx", "hỗ trợ khách hàng 24/7",
            "phản hồi tự động", "tổng đài cskh", "cskh đa kênh", "hỗ trợ trực tuyến",
            "tiếp nhận phản ánh trực tuyến", "zalo oa", "live chat", "tự động phản hồi",
            "self-service", "customer care", "virtual assistant"
        ],
        "keywords_by_industry": {
            "NH": ["tổng đài đa kênh", "Trợ lý ảo VCB", "Chatbot AI", "Contact Center hợp nhất", "giải đáp tự động 24/7"],
            "CN": ["OmiCX", "FPT.AI", "Cyberbot", "tổng đài thông minh đa kênh", "Voicebot AI chăm sóc khách hàng"],
            "SX": ["hợp nhất đa kênh", "O2O", "hỗ trợ đại lý và người tiêu dùng đa kênh", "tổng đài CSKH số hóa", "CRM đa kênh"]
        },
        "rubric": {
            0: "Chưa đề cập đến hệ thống chăm sóc khách hàng số hoặc đa kênh.",
            1: "Có kế hoạch nâng cấp tổng đài hoặc nghiên cứu ứng dụng Chatbot hỗ trợ khách hàng.",
            2: "Đã vận hành hệ thống CSKH đa kênh (Omni-channel Contact Center, Chatbot/Voicebot) kết nối các điểm chạm.",
            3: "Vận hành hệ thống Omni-channel/AI Bot hiệu quả với số liệu cụ thể (tỷ lệ xử lý tự động, triệu lượt tương tác, điểm hài lòng)."
        },
    },

    # ==================== PILLAR 2: ST ====================
    {
        "field_code": "ST1",
        "pillar_code": "ST",
        "pillar_name": "2. Chiến lược chuyển đổi số",
        "field_name": "Tầm nhìn và mục tiêu chiến lược số",
        "verification_question": "Doanh nghiệp có xác lập tầm nhìn, lộ trình và mục tiêu chiến lược chuyển đổi số rõ ràng trong định hướng phát triển dài hạn không?",
        "expected_entities": ["PLAN_KW", "ORG_ROLE", "METRIC_NUM"],
        "keywords_common": [
            "chiến lược chuyển đổi số", "tầm nhìn số", "mục tiêu chuyển đổi số", "lộ trình chuyển đổi số",
            "định hướng chiến lược", "trụ cột tăng trưởng", "doanh nghiệp số", "chuyển đổi số toàn diện",
            "nghị quyết chuyển đổi số", "chiến lược số", "lộ trình số", "chương trình chuyển đổi số",
            "định hướng chuyển đổi số", "digital transformation strategy", "digital roadmap",
            "digitalization roadmap", "dx strategy"
        ],
        "keywords_by_industry": {
            "NH": ["ngân hàng số hàng đầu", "chiến lược Chuyển đổi số đến năm 2025", "tầm nhìn 2030", "mục tiêu ngân hàng số"],
            "CN": ["chiến lược AI-First", "tầm nhìn kiến tạo xã hội số", "chiến lược DC5", "chuyển dịch sang dịch vụ số"],
            "SX": ["chiến lược nhà máy thông minh", "lộ trình chuyển đổi số giai đoạn", "mục tiêu số hóa chuỗi giá trị", "phát triển bền vững gắn với CĐS"]
        },
        "rubric": {
            0: "Không đề cập đến tầm nhìn hay chiến lược chuyển đổi số.",
            1: "Có nêu khẩu hiệu hoặc định hướng chung về chuyển đổi số nhưng chưa có lộ trình cụ thể.",
            2: "Đã phê duyệt chiến lược, lộ trình chuyển đổi số chính thức theo từng giai đoạn gắn với mục tiêu hoạt động.",
            3: "Chiến lược chuyển đổi số toàn diện có KPI định lượng rõ ràng theo năm/giai đoạn và đánh giá kết quả hoàn thành mục tiêu."
        },
    },
    {
        "field_code": "ST2",
        "pillar_code": "ST",
        "pillar_name": "2. Chiến lược chuyển đổi số",
        "field_name": "Kế hoạch phân bổ ngân sách/đầu tư CĐS",
        "verification_question": "Doanh nghiệp có kế hoạch phân bổ ngân sách, vốn đầu tư cụ thể cho các dự án công nghệ thông tin và chuyển đổi số không?",
        "expected_entities": ["METRIC_NUM", "PLAN_KW", "TECH_SYS"],
        "keywords_common": [
            "ngân sách chuyển đổi số", "đầu tư công nghệ", "chi phí đầu tư", "vốn đầu tư",
            "phân bổ nguồn lực", "dự án công nghệ trọng điểm", "giải ngân", "đầu tư hạ tầng số",
            "ngân sách CNTT", "ngân sách cntt", "chi phí công nghệ", "vốn đầu tư công nghệ",
            "đầu tư phần mềm", "đầu tư hạ tầng cntt", "it budget", "tech investment", "digital investment"
        ],
        "keywords_by_industry": {
            "NH": ["ngân sách đầu tư CNTT", "tỷ đồng đầu tư ngân hàng số", "dự án hiện đại hóa CNTT", "chi phí đầu tư công nghệ"],
            "CN": ["đầu tư R&D công nghệ", "vốn đầu tư trung tâm dữ liệu", "ngân sách phát triển sản phẩm số", "tỷ lệ doanh thu dành cho R&D"],
            "SX": ["vốn đầu tư dây chuyền tự động hóa", "ngân sách triển khai ERP", "đầu tư công nghệ sản xuất", "chi phí số hóa"]
        },
        "rubric": {
            0: "Không đề cập đến việc đầu tư hay phân bổ ngân sách cho công nghệ/chuyển đổi số.",
            1: "Đề cập chủ trương ưu tiên nguồn lực tài chính cho chuyển đổi số nhưng chưa nêu dự án/ngân sách.",
            2: "Đã phê duyệt và triển khai giải ngân cho danh mục các dự án đầu tư CNTT/chuyển đổi số trọng điểm.",
            3: "Công bố rõ quy mô ngân sách/vốn đầu tư cho CĐS & R&D bằng số liệu định lượng (tỷ đồng, triệu USD, % doanh thu/CAPEX)."
        },
    },
    {
        "field_code": "ST3",
        "pillar_code": "ST",
        "pillar_name": "2. Chiến lược chuyển đổi số",
        "field_name": "Đổi mới mô hình kinh doanh dựa trên công nghệ",
        "verification_question": "Doanh nghiệp có phát triển mô hình kinh doanh mới, hệ sinh thái số, nền tảng số hoặc nguồn doanh thu mới dựa trên công nghệ không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "mô hình kinh doanh mới", "hệ sinh thái số", "kinh tế số", "doanh thu dịch vụ số",
            "nền tảng số", "open banking", "b2b2c", "dịch vụ giá trị gia tăng", "hợp tác fintech",
            "chuyển đổi mô hình kinh doanh", "kinh doanh số", "doanh thu số", "hợp tác số",
            "api banking", "digital ecosystem", "platform business", "fintech partnership"
        ],
        "keywords_by_industry": {
            "NH": ["Open Banking", "Open API", "hệ sinh thái ngân hàng - fintech", "ngân hàng mở", "phân phối bảo hiểm/đầu tư số"],
            "CN": ["mô hình SaaS", "AI-as-a-Service", "Cloud-native", "hệ sinh thái sản phẩm Made by", "dịch vụ chuyển đổi số cho doanh nghiệp"],
            "SX": ["mô hình D2C trực tiếp đến người tiêu dùng", "sàn giao dịch B2B", "chuỗi cửa hàng thông minh O2O", "kinh doanh tuần hoàn số hóa"]
        },
        "rubric": {
            0: "Chưa đề cập đến đổi mới mô hình kinh doanh dựa trên công nghệ số.",
            1: "Đang nghiên cứu, thử nghiệm mô hình kinh doanh mới hoặc hợp tác đối tác công nghệ.",
            2: "Đã ra mắt mô hình kinh doanh số mới (Open API, SaaS, D2C, hệ sinh thái số) trên thị trường.",
            3: "Mô hình kinh doanh số tạo ra kết quả định lượng rõ nét (doanh thu dịch vụ số, tốc độ tăng trưởng, số lượng đối tác tích hợp)."
        },
    },

    # ==================== PILLAR 3: IN ====================
    {
        "field_code": "IN1",
        "pillar_code": "IN",
        "pillar_name": "3. Hạ tầng và công nghệ số",
        "field_name": "Hạ tầng điện toán đám mây và mạng lõi",
        "verification_question": "Doanh nghiệp có đầu tư, vận hành hạ tầng điện toán đám mây (Cloud), Trung tâm dữ liệu (Data Center) tiêu chuẩn quốc tế và mạng lõi tốc độ cao không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "điện toán đám mây", "cloud", "private cloud", "hybrid cloud", "multi-cloud",
            "trung tâm dữ liệu", "data center", "hạ tầng mạng", "uptime tier", "ảo hóa",
            "microservices", "kubernetes", "aws", "azure", "hạ tầng công nghệ", "hạ tầng cntt",
            "máy chủ ảo hóa", "đám mây", "cloud computing", "cloud infrastructure",
            "network infrastructure", "disaster recovery"
        ],
        "keywords_by_industry": {
            "NH": ["Private Cloud", "Hybrid Cloud", "Data Center chuẩn Tier III", "kiến trúc Microservices", "hạ tầng dự phòng DR"],
            "CN": ["Hyperscale Data Center", "Cloud Sovereign", "hạ tầng 5G", "mạng cáp quang lõi", "GPU Cloud", "Uptime Tier III"],
            "SX": ["hạ tầng Cloud", "chuyển dịch máy chủ lên đám mây", "mạng công nghiệp", "hạ tầng CNTT nhà máy", "Data Center nội bộ"]
        },
        "rubric": {
            0: "Chưa đề cập đến hạ tầng điện toán đám mây hoặc trung tâm dữ liệu.",
            1: "Có kế hoạch nâng cấp máy chủ hoặc lộ trình dịch chuyển lên điện toán đám mây (Cloud).",
            2: "Đã vận hành hạ tầng Cloud (Private/Hybrid/Public Cloud) và Trung tâm dữ liệu hiện đại.",
            3: "Hạ tầng Cloud/Data Center quy mô lớn đạt chuẩn quốc tế kèm chỉ số định lượng (% tải công việc trên Cloud, Uptime 99.98%, công suất rack)."
        },
    },
    {
        "field_code": "IN2",
        "pillar_code": "IN",
        "pillar_name": "3. Hạ tầng và công nghệ số",
        "field_name": "Hệ thống phần mềm quản trị lõi (ERP, CRM, Core)",
        "verification_question": "Doanh nghiệp có triển khai và vận hành các hệ thống phần mềm quản trị lõi như ERP (SAP/Oracle), Core Banking, CRM, MES không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "hệ thống quản trị lõi", "erp", "sap", "s/4hana", "oracle", "core banking",
            "crm", "phần mềm quản trị", "hệ thống thông tin quản lý", "tích hợp hệ thống",
            "phần mềm kế toán", "phần mềm erp", "core system", "enterprise resource planning",
            "phần mềm fast", "misa amis", "sap erp", "oracle fusion", "microsoft dynamics", "odoo"
        ],
        "keywords_by_industry": {
            "NH": ["Core Banking", "Temenos T24", "Silverlake", "LOS", "hệ thống Treasury", "CRM toàn hàng"],
            "CN": ["SAP S/4HANA", "Salesforce CRM", "hệ thống BSS/OSS", "ERP toàn tập đoàn", "quản trị dự án số"],
            "SX": ["SAP S/4HANA", "Oracle ERP", "hệ thống MES", "DMS quản trị phân phối", "WMS quản lý kho"]
        },
        "rubric": {
            0: "Chưa đề cập đến hệ thống phần mềm quản trị lõi (ERP, Core, CRM).",
            1: "Đang trong giai đoạn khảo sát, lựa chọn nhà thầu hoặc lập kế hoạch triển khai ERP/Core mới.",
            2: "Đã triển khai và vận hành hệ thống ERP, Core Banking hoặc CRM tại các đơn vị/nhà máy.",
            3: "Hệ thống ERP/Core/CRM vận hành đồng bộ trên toàn hệ thống với số liệu minh chứng (% đơn vị kết nối, công suất xử lý giao dịch)."
        },
    },
    {
        "field_code": "IN3",
        "pillar_code": "IN",
        "pillar_name": "3. Hạ tầng và công nghệ số",
        "field_name": "Năng lực an toàn thông tin và bảo mật mạng",
        "verification_question": "Doanh nghiệp có triển khai hệ thống giám sát an ninh mạng (SOC), tiêu chuẩn bảo mật quốc tế (ISO/IEC 27001, PCI DSS) và phòng chống tấn công mạng không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "an toàn thông tin", "bảo mật mạng", "an ninh mạng", "iso/iec 27001", "iso 27001",
            "pci dss", "soc", "trung tâm điều hành an ninh mạng", "zero trust", "bảo vệ dữ liệu cá nhân",
            "phòng chống tấn công mạng", "bảo mật thông tin", "an ninh dữ liệu", "phòng thủ mạng",
            "firewall", "tường lửa", "mã hóa dữ liệu", "cybersecurity", "information security",
            "data protection", "soc 24/7"
        ],
        "keywords_by_industry": {
            "NH": ["ISO/IEC 27001:2022", "PCI DSS", "Trung tâm SOC 24/7", "xác thực sinh trắc học", "bảo mật giao dịch ngân hàng"],
            "CN": ["Trung tâm giám sát SOC", "ISO 27001", "ISO 27017", "phòng thủ an ninh mạng AI", "kiểm thử xâm nhập Pentest"],
            "SX": ["an toàn thông tin mạng OT/IT", "ISO/IEC 27001", "bảo mật hệ thống ERP", "sao lưu khôi phục dữ liệu sau thảm họa"]
        },
        "rubric": {
            0: "Chưa đề cập đến công tác an toàn thông tin và bảo mật mạng.",
            1: "Có nêu quy định nội bộ hoặc kế hoạch nâng cao an toàn thông tin cơ bản.",
            2: "Đã triển khai hệ thống bảo mật chuyên sâu, Trung tâm SOC hoặc áp dụng tiêu chuẩn ISO/IEC 27001, PCI DSS.",
            3: "Đạt chứng nhận quốc tế (ISO/IEC 27001, PCI DSS), vận hành SOC 24/7 kèm chỉ số định lượng (0 sự cố trọng yếu, % hệ thống được bảo vệ)."
        },
    },

    # ==================== PILLAR 4: OP ====================
    {
        "field_code": "OP1",
        "pillar_code": "OP",
        "pillar_name": "4. Vận hành số hóa",
        "field_name": "Số hóa quy trình nội bộ và văn phòng điện tử",
        "verification_question": "Doanh nghiệp có triển khai văn phòng điện tử không giấy tờ (E-Office), chữ ký số, phê duyệt trực tuyến và số hóa quy trình nội bộ không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "văn phòng điện tử", "e-office", "văn phòng không giấy tờ", "paperless",
            "chữ ký số", "phê duyệt trực tuyến", "số hóa quy trình", "quy trình nội bộ",
            "luồng công việc số", "workflow", "quản lý văn bản điện tử",
            "hành chính không giấy tờ", "giao dịch nội bộ điện tử", "nộp hồ sơ trực tuyến",
            "phê duyệt điện tử", "electronic office", "digital workflow", "e-signature",
            "digital approval"
        ],
        "keywords_by_industry": {
            "NH": ["văn phòng điện tử E-Office", "số hóa quy trình tín dụng", "hồ sơ điện tử", "phê duyệt không giấy tờ"],
            "CN": ["100% quy trình không giấy tờ", "hệ thống E-Office", "ký số toàn trình", "số hóa tác nghiệp nội bộ"],
            "SX": ["văn phòng điện tử", "số hóa phiếu yêu cầu vật tư", "chữ ký số nội bộ", "cắt giảm hồ sơ giấy"]
        },
        "rubric": {
            0: "Chưa đề cập đến số hóa quy trình nội bộ hay văn phòng điện tử.",
            1: "Có chủ trương giảm giấy tờ, bước đầu chuẩn hóa quy trình để chuẩn bị số hóa.",
            2: "Đã vận hành hệ thống văn phòng điện tử (E-Office), chữ ký số và phê duyệt quy trình trực tuyến.",
            3: "Số hóa toàn diện quy trình nội bộ kèm minh chứng định lượng (% văn bản/quy trình ký số, số giờ/chi phí tiết kiệm được)."
        },
    },
    {
        "field_code": "OP2",
        "pillar_code": "OP",
        "pillar_name": "4. Vận hành số hóa",
        "field_name": "Tự động hóa quy trình nghiệp vụ/sản xuất (RPA/IoT)",
        "verification_question": "Doanh nghiệp có ứng dụng Robot phần mềm tự động hóa quy trình (RPA), cảm biến IoT, dây chuyền tự động SCADA/MES trong nghiệp vụ hoặc sản xuất không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "tự động hóa", "rpa", "robot phần mềm", "iot", "internet vạn vật",
            "scada", "mes", "nhà máy thông minh", "smart factory", "ocr tự động",
            "tự động hóa quy trình", "robot vận hành", "tự động hóa vận hành",
            "quy trình tự động", "dây chuyền tự động", "công nghiệp 4.0",
            "robotic process automation", "automation", "smart manufacturing", "telemetry"
        ],
        "keywords_by_industry": {
            "NH": ["RPA tự động hóa tác vụ", "OCR bóc tách chứng từ", "tự động hóa phê duyệt khoản vay", "robot nghiệp vụ"],
            "CN": ["nền tảng akaBot RPA", "tự động hóa vận hành mạng lưới", "AI/IoT giám sát trạm phát sóng", "Auto-provisioning"],
            "SX": ["dây chuyền tự động hóa", "SCADA", "IoT cảm biến nhà máy", "robot AGV/LGV", "nhà máy thông minh Smart Factory"]
        },
        "rubric": {
            0: "Chưa đề cập đến tự động hóa quy trình (RPA) hay tự động hóa sản xuất (IoT/SCADA).",
            1: "Đang nghiên cứu, thử nghiệm PoC giải pháp RPA hoặc cảm biến IoT tại một số khâu.",
            2: "Đã triển khai RPA trong nghiệp vụ hoặc hệ thống IoT/SCADA/Robot trong vận hành sản xuất.",
            3: "Vận hành tự động hóa quy mô lớn kèm số liệu định lượng (số quy trình RPA, % tự động hóa nhà máy, năng suất tăng thêm)."
        },
    },
    {
        "field_code": "OP3",
        "pillar_code": "OP",
        "pillar_name": "4. Vận hành số hóa",
        "field_name": "Quản trị rủi ro và chuỗi cung ứng trên môi trường số",
        "verification_question": "Doanh nghiệp có ứng dụng hệ thống số trong quản trị rủi ro (Basel, Early Warning) hoặc quản trị chuỗi cung ứng, kho vận, điều độ số (SCM, WMS, TMS) không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "quản trị rủi ro số", "chuỗi cung ứng số", "scm", "wms", "tms",
            "cảnh báo sớm", "early warning", "truy xuất nguồn gốc", "quản lý kho thông minh",
            "điều độ thời gian thực", "kiểm soát rủi ro tự động",
            "phần mềm quản trị rủi ro", "chấm điểm tín dụng tự động", "số hóa chuỗi cung ứng",
            "quản lý kho vận số", "kiểm soát rủi ro thời gian thực", "early warning system",
            "fraud detection", "supply chain management", "basel"
        ],
        "keywords_by_industry": {
            "NH": ["quản trị rủi ro Basel III", "hệ thống cảnh báo sớm EWS", "chấm điểm tín dụng tự động", "phòng chống gian lận Fraud Detection"],
            "CN": ["quản trị rủi ro dự án thời gian thực", "điều hành kỹ thuật số NOC/SOC", "quản lý chuỗi cung ứng thiết bị số"],
            "SX": ["quản trị chuỗi cung ứng SCM", "kho thông minh WMS", "quản lý vận tải TMS", "truy xuất nguồn gốc sản phẩm"]
        },
        "rubric": {
            0: "Chưa đề cập đến số hóa công tác quản trị rủi ro hoặc chuỗi cung ứng.",
            1: "Định hướng xây dựng công cụ số hỗ trợ kiểm soát rủi ro và theo dõi chuỗi cung ứng.",
            2: "Đã vận hành phần mềm quản trị rủi ro tự động (EWS/Basel) hoặc hệ thống chuỗi cung ứng số (SCM/WMS).",
            3: "Hệ thống quản trị rủi ro/chuỗi cung ứng số vận hành theo thời gian thực với minh chứng định lượng (tỷ lệ nợ xấu kiểm soát, độ chính xác tồn kho, rút ngắn thời gian giao hàng)."
        },
    },

    # ==================== PILLAR 5: CU ====================
    {
        "field_code": "CU1",
        "pillar_code": "CU",
        "pillar_name": "5. Chuyển đổi số văn hóa doanh nghiệp",
        "field_name": "Bộ máy lãnh đạo và ban chỉ đạo/khối CĐS chuyên trách",
        "verification_question": "Doanh nghiệp có thành lập Ủy ban/Ban chỉ đạo Chuyển đổi số, Khối Chuyển đổi số hoặc bổ nhiệm lãnh đạo chuyên trách (CDO/CIO/CTO) không?",
        "expected_entities": ["ORG_ROLE", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "ban chỉ đạo chuyển đổi số", "ủy ban chuyển đổi số", "khối chuyển đổi số",
            "khối công nghệ", "giám đốc chuyển đổi số", "cdo", "cio", "cto",
            "bộ máy chuyên trách", "trung tâm chuyển đổi số",
            "ban công nghệ", "phòng công nghệ thông tin", "phòng cntt", "bộ phận cntt",
            "ban quản lý dự án chuyển đổi số", "đội ngũ công nghệ", "nhân sự cntt",
            "chief digital officer", "chief information officer", "digital transformation committee"
        ],
        "keywords_by_industry": {
            "NH": ["Ủy ban Chuyển đổi số", "Khối Ngân hàng số", "Khối Công nghệ thông tin và CĐS", "Giám đốc Chuyển đổi số (CDO)"],
            "CN": ["Ban Chuyển đổi số tập đoàn", "Giám đốc Công nghệ (CTO)", "Khối Công nghệ và Giải pháp số", "Hội đồng Khoa học Công nghệ"],
            "SX": ["Ban chỉ đạo Chuyển đổi số", "Ban Công nghệ thông tin", "Tổ dự án ERP/Chuyển đổi số", "Giám đốc Công nghệ thông tin (CIO)"]
        },
        "rubric": {
            0: "Không đề cập đến bộ máy hay nhân sự lãnh đạo phụ trách chuyển đổi số.",
            1: "Giao nhiệm vụ kiêm nhiệm bước đầu cho bộ phận CNTT mà chưa có ban chỉ đạo chuyên trách.",
            2: "Đã thành lập Ban chỉ đạo/Ủy ban Chuyển đổi số hoặc Khối CĐS chuyên trách do lãnh đạo cấp cao đứng đầu.",
            3: "Bộ máy CĐS chuyên trách vận hành bài bản với đội ngũ nhân sự/kỹ sư số quy mô lớn (có số liệu nhân sự CNTT/CĐS cụ thể)."
        },
    },
    {
        "field_code": "CU2",
        "pillar_code": "CU",
        "pillar_name": "5. Chuyển đổi số văn hóa doanh nghiệp",
        "field_name": "Đào tạo kỹ năng số và văn hóa đổi mới sáng tạo",
        "verification_question": "Doanh nghiệp có tổ chức đào tạo kỹ năng số trực tuyến (E-learning), các chương trình khuyến khích sáng kiến số và văn hóa đổi mới sáng tạo (Agile) không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "đào tạo kỹ năng số", "e-learning", "văn hóa số", "đổi mới sáng tạo",
            "sáng kiến số", "agile", "scrum", "nâng cao năng lực số", "học tập trực tuyến",
            "cuộc thi sáng kiến", "đào tạo nội bộ trực tuyến", "đào tạo cntt",
            "tập huấn chuyển đổi số", "phát triển năng lực số", "học trực tuyến",
            "digital skills", "upskilling", "innovation culture", "hackathon", "lms"
        ],
        "keywords_by_industry": {
            "NH": ["hệ thống E-learning", "đào tạo nhân sự số", "văn hóa Agile", "chương trình sáng kiến cải tiến số"],
            "CN": ["học viện số", "chứng chỉ công nghệ quốc tế", "cuộc thi iKhiến", "Innovative", "đào tạo AI cho nhân viên"],
            "SX": ["đào tạo vận hành hệ thống số", "E-learning nội bộ", "phong trào Kaizen - sáng kiến kỹ thuật số", "nâng cao tay nghề công nghệ"]
        },
        "rubric": {
            0: "Chưa đề cập đến đào tạo kỹ năng số hay văn hóa đổi mới sáng tạo.",
            1: "Có định hướng khuyến khích cán bộ nhân viên học tập, làm quen với công nghệ mới.",
            2: "Đã triển khai hệ thống đào tạo trực tuyến (E-learning) về kỹ năng số và phát động phong trào sáng kiến số.",
            3: "Hoạt động đào tạo số và đổi mới sáng tạo có kết quả định lượng rõ ràng (số giờ đào tạo/người, số lượt học E-learning, số sáng kiến số được áp dụng)."
        },
    },
    {
        "field_code": "CU3",
        "pillar_code": "CU",
        "pillar_name": "5. Chuyển đổi số văn hóa doanh nghiệp",
        "field_name": "Môi trường làm việc số linh hoạt cho nhân sự",
        "verification_question": "Doanh nghiệp có trang bị nền tảng cộng tác số, cổng thông tin nhân sự tự phục vụ (HR Portal/App nội bộ) và không gian làm việc số linh hoạt không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "môi trường làm việc số", "digital workplace", "cộng tác trực tuyến",
            "ứng dụng nội bộ", "quản trị nhân sự số", "hrms", "hr portal",
            "làm việc từ xa", "truyền thông nội bộ số", "giao việc trực tuyến",
            "mạng nội bộ", "hệ thống chấm công trực tuyến", "chữ ký nội bộ",
            "làm việc trực tuyến", "cộng tác số", "họp trực tuyến",
            "portal nhân viên", "cổng thông tin nhân viên", "quản trị nhân sự trực tuyến",
            "employee self-service", "intranet", "hybrid working"
        ],
        "keywords_by_industry": {
            "NH": ["Digital Workplace", "cổng nhân sự HRMS", "ứng dụng nội bộ cho CBNV", "không gian cộng tác số"],
            "CN": ["siêu ứng dụng nội bộ myFPT", "Viettel Family", "môi trường làm việc số toàn cầu", "cộng tác trực tuyến"],
            "SX": ["cổng thông tin nhân viên", "phần mềm quản trị nhân sự tiền lương", "ứng dụng chấm công và tác nghiệp di động"]
        },
        "rubric": {
            0: "Chưa đề cập đến môi trường làm việc số hay công cụ cộng tác cho nhân sự.",
            1: "Bắt đầu trang bị các công cụ họp trực tuyến cơ bản cho nhân viên.",
            2: "Đã vận hành nền tảng Digital Workplace, hệ thống HRMS/App nhân sự nội bộ trên toàn doanh nghiệp.",
            3: "Môi trường làm việc số hợp nhất với tỷ lệ gắn kết và sử dụng cao (minh chứng bằng % CBNV sử dụng hàng ngày, số lượng người dùng nội bộ)."
        },
    },

    # ==================== PILLAR 6: DA ====================
    {
        "field_code": "DA1",
        "pillar_code": "DA",
        "pillar_name": "6. Dữ liệu và tài sản thông tin",
        "field_name": "Xây dựng kho dữ liệu tập trung (Data Warehouse/Lake)",
        "verification_question": "Doanh nghiệp có xây dựng và vận hành Kho dữ liệu tập trung (Enterprise Data Warehouse - EDW), Hồ dữ liệu (Data Lake) hoặc nền tảng Data Lakehouse không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "kho dữ liệu tập trung", "data warehouse", "edw", "hồ dữ liệu", "data lake",
            "data lakehouse", "hợp nhất dữ liệu", "cơ sở dữ liệu tập trung", "hạ tầng dữ liệu",
            "tích hợp dữ liệu", "cơ sở dữ liệu", "dữ liệu tập trung", "hệ thống dữ liệu",
            "lưu trữ dữ liệu tập trung", "data platform", "data repository", "centralized database"
        ],
        "keywords_by_industry": {
            "NH": ["Enterprise Data Warehouse (EDW)", "Data Lake", "Data Lakehouse", "kho dữ liệu khách hàng và giao dịch tập trung"],
            "CN": ["nền tảng dữ liệu lớn Data Platform", "Data Lakehouse", "hồ dữ liệu tập trung", "tích hợp dữ liệu đa nguồn"],
            "SX": ["kho dữ liệu tập trung Data Warehouse", "tích hợp dữ liệu sản xuất - bán hàng - tồn kho", "đồng bộ dữ liệu về trung tâm"]
        },
        "rubric": {
            0: "Chưa đề cập đến việc xây dựng kho dữ liệu tập trung (Data Warehouse/Data Lake).",
            1: "Có kế hoạch quy hoạch lại cơ sở dữ liệu phân tán để tiến tới xây dựng kho dữ liệu chung.",
            2: "Đã xây dựng và đưa vào vận hành hệ thống Data Warehouse (EDW) hoặc Data Lake tập trung.",
            3: "Kho dữ liệu EDW/Data Lakehouse vận hành ở quy mô lớn với số liệu định lượng (dung lượng dữ liệu, % hệ thống nguồn được tích hợp, số bản ghi xử lý)."
        },
    },
    {
        "field_code": "DA2",
        "pillar_code": "DA",
        "pillar_name": "6. Dữ liệu và tài sản thông tin",
        "field_name": "Chuẩn hóa quy trình quản trị và làm sạch dữ liệu",
        "verification_question": "Doanh nghiệp có ban hành khung quản trị dữ liệu (Data Governance), quản lý dữ liệu chủ (Master Data Management - MDM) và làm sạch dữ liệu định kỳ không?",
        "expected_entities": ["TECH_SYS", "ORG_ROLE", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "quản trị dữ liệu", "data governance", "làm sạch dữ liệu", "chuẩn hóa dữ liệu",
            "dữ liệu chủ", "master data", "mdm", "chất lượng dữ liệu", "data quality",
            "danh mục dữ liệu", "kiến trúc dữ liệu", "bảo vệ dữ liệu", "chính sách dữ liệu",
            "kiểm soát dữ liệu", "đồng bộ dữ liệu", "chuẩn hóa thông tin",
            "data standardization", "data cleansing", "data stewardship"
        ],
        "keywords_by_industry": {
            "NH": ["khung Quản trị dữ liệu (Data Governance)", "làm sạch dữ liệu khách hàng đối chiếu CSDL quốc gia về dân cư", "Data Quality", "Master Data"],
            "CN": ["tiêu chuẩn quản trị dữ liệu", "chuẩn hóa Master Data", "kiểm soát chất lượng dữ liệu tự động", "bảo vệ tài sản thông tin"],
            "SX": ["chuẩn hóa danh mục vật tư và khách hàng (Master Data)", "quản trị dữ liệu xuyên suốt", "đồng bộ và làm sạch dữ liệu đại lý"]
        },
        "rubric": {
            0: "Chưa đề cập đến quy trình quản trị dữ liệu hay làm sạch dữ liệu.",
            1: "Bước đầu rà soát, thống nhất quy tắc nhập liệu và danh mục dữ liệu cơ bản.",
            2: "Đã ban hành khung Quản trị dữ liệu (Data Governance), hệ thống Master Data (MDM) và quy trình làm sạch dữ liệu.",
            3: "Hoạt động quản trị và làm sạch dữ liệu đạt hiệu quả định lượng cao (% hồ sơ khách hàng được làm sạch/xác thực sinh trắc, độ chính xác dữ liệu chuẩn hóa)."
        },
    },
    {
        "field_code": "DA3",
        "pillar_code": "DA",
        "pillar_name": "6. Dữ liệu và tài sản thông tin",
        "field_name": "Ứng dụng phân tích dữ liệu lớn (Big Data/BI) và AI",
        "verification_question": "Doanh nghiệp có ứng dụng công cụ phân tích thông minh (Business Intelligence - BI, PowerBI/Tableau), phân tích dữ liệu lớn (Big Data) và Trí tuệ nhân tạo (AI/Machine Learning) hỗ trợ ra quyết định không?",
        "expected_entities": ["TECH_SYS", "METRIC_NUM", "PLAN_KW"],
        "keywords_common": [
            "phân tích dữ liệu lớn", "big data", "trí tuệ nhân tạo", "ai", "machine learning",
            "học máy", "business intelligence", "bi", "powerbi", "tableau", "báo cáo thông minh",
            "dự báo nhu cầu", "ra quyết định dựa trên dữ liệu", "genai",
            "khai thác dữ liệu", "phân tích dữ liệu", "báo cáo quản trị", "dashboard",
            "trực quan hóa dữ liệu", "học sâu", "big data analytics", "predictive analytics",
            "data analytics", "artificial intelligence"
        ],
        "keywords_by_industry": {
            "NH": ["mô hình AI/Machine Learning chấm điểm tín dụng", "phân tích Big Data", "hệ thống báo cáo quản trị BI", "GenAI hỗ trợ tác nghiệp"],
            "CN": ["nền tảng AI tạo sinh (GenAI)", "phân tích Big Data thời gian thực", "báo cáo điều hành thông minh BI", "mô hình học sâu Deep Learning"],
            "SX": ["hệ thống báo cáo quản trị BI (PowerBI)", "AI dự báo nhu cầu thị trường và tối ưu tồn kho", "phân tích dữ liệu sản xuất"]
        },
        "rubric": {
            0: "Chưa đề cập đến ứng dụng phân tích dữ liệu lớn (Big Data/BI) hay Trí tuệ nhân tạo (AI).",
            1: "Định hướng nghiên cứu ứng dụng báo cáo BI hoặc thử nghiệm AI trong hoạt động.",
            2: "Đã triển khai hệ thống báo cáo quản trị thông minh (BI) và các mô hình phân tích Big Data/AI vào vận hành.",
            3: "Làm chủ và ứng dụng sâu Big Data, BI, AI/GenAI tạo giá trị định lượng rõ rệt (số mô hình AI vận hành, độ chính xác dự báo, hiệu quả kinh tế mang lại)."
        },
    },
]

FIELD_CODES_18: List[str] = [ind["field_code"] for ind in INDICATORS_18]


def get_indicator_by_code(field_code: str) -> Optional[Dict[str, Any]]:
    """Tra cứu thông tin chi tiết của 1 trong 18 chỉ báo theo mã field_code (VD: 'CX1')."""
    if not field_code:
        return None
    code_upper = field_code.strip().upper()
    for ind in INDICATORS_18:
        if ind["field_code"] == code_upper:
            return ind
    return None


def get_pillar_by_code(pillar_code: str) -> Optional[Dict[str, Any]]:
    """Tra cứu thông tin trụ cột theo mã pillar_code (VD: 'CX')."""
    if not pillar_code:
        return None
    code_upper = pillar_code.strip().upper()
    for pillar in PILLARS:
        if pillar["pillar_code"] == code_upper:
            return pillar
    return None


def get_schema_dict() -> Dict[str, Any]:
    """Trả về toàn bộ cấu trúc Schema 06 Trụ cột - 18 Chỉ báo DTI để phục vụ API và giao diện."""
    return {
        "industries": INDUSTRIES,
        "valid_years": VALID_YEARS,
        "maturity_labels": MATURITY_LABELS,
        "dti_maturity_levels_100": DTI_MATURITY_LEVELS_100,
        "pillars": PILLARS,
        "indicators_18": INDICATORS_18,
        "field_codes_18": FIELD_CODES_18,
        "default_ahp_pillar_matrix": DEFAULT_AHP_PILLAR_MATRIX,
        "default_ahp_indicator_matrices": DEFAULT_AHP_INDICATOR_MATRICES,
    }
