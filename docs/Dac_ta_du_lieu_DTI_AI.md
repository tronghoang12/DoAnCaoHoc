# TÀI LIỆU ĐẶC TẢ DỮ LIỆU & KIẾN TRÚC ĐỊNH LƯỢNG ĐỘ TIN CẬY
## Phần mềm: **AI Báo Cáo Chuyển Đổi**
*(Hệ thống Phân tích Báo cáo Thường niên & Đánh giá Mức độ Chuyển đổi số Doanh nghiệp theo 06 Trụ cột – 18 Chỉ báo DTI)*

---

## 1. Tổng quan & Mục tiêu Hệ thống

Phần mềm **"AI Báo Cáo Chuyển Đổi"** được thiết kế đồng bộ 100% với **Đề án tốt nghiệp tại Công ty TNHH MP Transformation**, nhằm tự động hóa quy trình bóc tách, phân loại, gán nhãn **18 chỉ báo chuyển đổi số (`CX1` $\rightarrow$ `DA3`)** thuộc **06 trụ cột DTI** (tham chiếu Quyết định 2158/QĐ-BTTTT) từ các **Báo cáo thường niên (PDF/Văn bản)** giai đoạn **2022–2025** của các doanh nghiệp niêm yết thuộc 03 nhóm ngành:
1. **`NH` – Ngân hàng – Tài chính** *(Vietcombank, BIDV,...)*
2. **`CN` – Công nghệ – Viễn thông** *(FPT, Viettel Construction,...)*
3. **`SX` – Sản xuất – Bán lẻ** *(Hòa Phát, Vinamilk,...)*

Hệ thống trả lời trực diện bài toán nghiên cứu và kiểm toán dữ liệu:
- **Gán nhãn 18 trường dữ liệu chuẩn hóa (`CX1`..`DA3`)** trên thang đo thứ bậc 4 mức độ trưởng thành (`0, 1, 2, 3`) kèm **câu dẫn chứng nguyên văn (`evidence_quote`)** và **số trang PDF (`page_no`)**.
- **Tách biệt minh bạch giữa Điểm AI gợi ý (`ai_score` / `score_suggested`) và Điểm Chuyên gia thẩm định (`expert_score`)**, cũng như giữa **Trạng thái kiểm chứng tự động (`status_flag`)** và **Trạng thái duyệt của chuyên gia (`expert_review_status`)**.
- **Định lượng Tỷ lệ Đáng tin của từng trường dữ liệu ($R_k$) và của toàn bộ báo cáo ($R_{report}\\%$)** nhằm phát hiện sớm rủi ro ảo giác ngôn ngữ (*Hallucination*), lệch chuẩn thang đo (*Score Mismatch*), hoặc tài liệu không đủ dữ liệu (*Insufficient Data*).
- **Kiểm định Độ tin cậy Hệ thống ở 3 tầng thống kê** (Cronbach's Alpha $\alpha$, Cohen's Kappa có trọng số $\kappa_w$, Spearman's $\rho_s$, MAE, $F_1$-score và Tỷ số nhất quán AHP $CR$) theo đúng công thức toán học thuần túy, không dùng hằng số thay thế hay cắt ngưỡng giả tạo.

---

## 2. Đặc tả Khung 06 Trụ cột & 18 Trường Dữ liệu Chỉ báo DTI (`CX1` $\rightarrow$ `DA3`)

### 2.1. Danh mục 06 Trụ cột DTI (`PILLARS`)

| Mã trụ cột (`pillar_code`) | Định danh (`pillar_id`) | Tên trụ cột (`pillar_name`) | Trọng số AHP mặc định ($W_j$) |
| :--- | :---: | :--- | :---: |
| **`CX`** | `P1` | 1. Trải nghiệm số cho khách hàng | `0.1932` |
| **`ST`** | `P2` | 2. Chiến lược chuyển đổi số | `0.1748` |
| **`IN`** | `P3` | 3. Hạ tầng và công nghệ số | `0.1955` |
| **`OP`** | `P4` | 4. Vận hành số hóa | `0.1605` |
| **`CU`** | `P5` | 5. Chuyển đổi số văn hóa doanh nghiệp | `0.1095` |
| **`DA`** | `P6` | 6. Dữ liệu và tài sản thông tin | `0.1665` |

### 2.2. Đặc tả Chi tiết 18 Chỉ báo (`INDICATORS_18`)

| TT | Mã trường (`field_code`) | Trụ cột | Tên chỉ báo (`field_name`) | Thực thể kỳ vọng (`expected_entities`) | Từ khóa đặc trưng theo ngành (`NH` / `CN` / `SX`) |
| :-: | :---: | :---: | :--- | :--- | :--- |
| 1 | **`CX1`** | `CX` | Kênh tương tác và bán hàng số | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Digibank, SmartBanking, eKYC, MyViettel, E-commerce, B2B Portal |
| 2 | **`CX2`** | `CX` | Cá nhân hóa sản phẩm, dịch vụ số | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Customer 360, gợi ý sản phẩm AI, phân khúc hành vi, Loyalty App |
| 3 | **`CX3`** | `CX` | Chăm sóc khách hàng đa kênh (Omni-channel) | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Omni-channel, OmiCX, Contact Center, Chatbot AI, Voicebot 24/7 |
| 4 | **`ST1`** | `ST` | Tầm nhìn và mục tiêu chiến lược số | `PLAN_KW`, `ORG_ROLE`, `METRIC_NUM` | Chiến lược CĐS đến 2025/2030, AI-First, lộ trình nhà máy thông minh |
| 5 | **`ST2`** | `ST` | Kế hoạch phân bổ ngân sách/đầu tư CĐS | `METRIC_NUM`, `PLAN_KW`, `TECH_SYS` | Ngân sách CNTT, tỷ đồng đầu tư công nghệ, R&D, CAPEX hạ tầng số |
| 6 | **`ST3`** | `ST` | Đổi mới mô hình kinh doanh dựa trên công nghệ | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Open Banking, Open API, SaaS, AIaaS, D2C, O2O, hệ sinh thái số |
| 7 | **`IN1`** | `IN` | Hạ tầng điện toán đám mây và mạng lõi | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Private/Hybrid Cloud, Data Center Tier III, Microservices, 5G |
| 8 | **`IN2`** | `IN` | Hệ thống phần mềm quản trị lõi (ERP, CRM, Core) | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Core Banking T24, SAP S/4HANA, Oracle ERP, Salesforce CRM, MES |
| 9 | **`IN3`** | `IN` | Năng lực an toàn thông tin và bảo mật mạng | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | ISO/IEC 27001:2022, PCI DSS, Trung tâm SOC 24/7, Zero Trust |
| 10 | **`OP1`** | `OP` | Số hóa quy trình nội bộ và văn phòng điện tử | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | E-Office, văn phòng không giấy tờ (Paperless), chữ ký số |
| 11 | **`OP2`** | `OP` | Tự động hóa quy trình nghiệp vụ/sản xuất (RPA/IoT) | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | RPA, akaBot, OCR tự động, IoT cảm biến, SCADA, Robot AGV |
| 12 | **`OP3`** | `OP` | Quản trị rủi ro và chuỗi cung ứng trên môi trường số | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Basel III, Early Warning (EWS), SCM, WMS, TMS, truy xuất nguồn gốc |
| 13 | **`CU1`** | `CU` | Bộ máy lãnh đạo và ban chỉ đạo/khối CĐS chuyên trách | `ORG_ROLE`, `METRIC_NUM`, `PLAN_KW` | Ủy ban/Ban chỉ đạo CĐS, Khối CĐS, CDO, CIO, CTO |
| 14 | **`CU2`** | `CU` | Đào tạo kỹ năng số và văn hóa đổi mới sáng tạo | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | E-learning, văn hóa Agile, sáng kiến số iKhiến/Kaizen |
| 15 | **`CU3`** | `CU` | Môi trường làm việc số linh hoạt cho nhân sự | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Digital Workplace, HRMS, myFPT, cổng nhân sự tự phục vụ |
| 16 | **`DA1`** | `DA` | Xây dựng kho dữ liệu tập trung (Data Warehouse/Lake) | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Enterprise Data Warehouse (EDW), Data Lake, Data Lakehouse |
| 17 | **`DA2`** | `DA` | Chuẩn hóa quy trình quản trị và làm sạch dữ liệu | `TECH_SYS`, `ORG_ROLE`, `METRIC_NUM` | Data Governance, Master Data (MDM), làm sạch dữ liệu dân cư |
| 18 | **`DA3`** | `DA` | Ứng dụng phân tích dữ liệu lớn (Big Data/BI) và AI | `TECH_SYS`, `METRIC_NUM`, `PLAN_KW` | Big Data, PowerBI/Tableau, AI/Machine Learning, GenAI |

---

## 3. Thang đo Đánh giá Mức độ Trưởng thành (Rubric 0 – 3), Thái độ Câu (Modality) & Thực thể NER

Mỗi chỉ báo $k \in \{1..18\}$ được chấm trên thang điểm thứ bậc $S_k \in \{0, 1, 2, 3\}$ (hoặc `NULL` khi tài liệu không đọc được) dựa trên sự kết hợp giữa **04 nhóm thực thể định danh (NER)** và **Bộ phân loại thái độ & thời gian của mệnh đề (`classify_evidence_modality`)**:
- **`TECH_SYS`**: Hệ thống công nghệ, phần mềm, tiêu chuẩn kỹ thuật (`SAP S/4HANA`, `Core Banking`, `Cloud`, `ISO/IEC 27001`, `RPA`, `Data Lake`...).
- **`ORG_ROLE`**: Tổ chức, ban chỉ đạo, chức danh lãnh đạo số (`Ban chỉ đạo CĐS`, `Ủy ban CĐS`, `Khối Công nghệ`, `CDO`, `CIO`...).
- **`PLAN_KW`**: Từ khóa biểu thị kế hoạch/định hướng/mục tiêu tương lai (`dự kiến`, `định hướng`, `kế hoạch`, `mục tiêu`, `lộ trình`, `năm tới`, `năm 2030`...).
- **`METRIC_NUM`**: Đại lượng định lượng chứng minh kết quả vận hành thực tế đã đạt được (`92% giao dịch`, `14 triệu khách hàng`, `2.500 tỷ đồng`...). Các con số nằm trong mệnh đề kế hoạch/mục tiêu tương lai (`mục tiêu tăng 30%`, `dự kiến năm 2030`) được phân loại là `TARGET_METRIC`, tuyệt đối không tính là kết quả thực hiện mức 3.

| Điểm ($S_k$) | Nhãn mức độ (`MATURITY_LABELS`) | Điều kiện Bằng chứng Ngôn ngữ, Modality & Thực thể NER |
| :---: | :--- | :--- |
| **`NULL`** | **Chưa đủ dữ liệu (`INSUFFICIENT_DATA`)** | Tài liệu PDF trống, ảnh scan chưa trích xuất được văn bản (cần OCR hoặc rà soát thủ công). Hệ thống dừng chấm điểm (`dti_ar_score = NULL`). |
| **`0`** | **Mức 0 - Chưa đề cập** | Không tìm thấy đoạn văn liên quan (`NO_EVIDENCE`) hoặc báo cáo khẳng định rõ chưa triển khai và chưa có kế hoạch (`VERIFIED_ZERO`). |
| **`1`** | **Mức 1 - Định hướng / Kế hoạch** | Mới đề cập ở mức chủ trương, kế hoạch, mục tiêu dự kiến (`PLAN_ONLY`, bao cả trường hợp có con số mục tiêu tương lai như *"mục tiêu tăng 30%"*), hoặc phủ định hiện tại kèm kế hoạch tương lai (*"chưa triển khai... dự kiến năm 2030"*). |
| **`2`** | **Mức 2 - Đang triển khai / Vận hành từng phần** | Đã triển khai hệ thống công nghệ (`TECH_SYS`) hoặc bộ máy (`ORG_ROLE`) trong thực tế (`DEPLOYED_PARTIAL`) nhưng chưa công bố chỉ số định lượng đầu ra đã đạt được. |
| **`3`** | **Mức 3 - Vận hành hiệu quả / Có minh chứng định lượng** | Hệ thống/quy trình (`TECH_SYS` / `ORG_ROLE`) đã triển khai vận hành thực tế **kèm số liệu định lượng kết quả đã đạt được (`ACHIEVED_QUANTITATIVE`)**. |

---

## 4. Kiến trúc Cơ sở Dữ liệu SQLite & Tách biệt Trạng thái Tự động vs. Chuyên gia

Hệ thống quản lý dữ liệu trên SQLite (`db/ai_bao_cao_chuyen_doi.sqlite`) thông qua 03 bảng quan hệ chuẩn hóa:
1. **`reports`**: Lưu thông tin tổng hợp của báo cáo (`report_id`, `ticker`, `company_name`, `industry_id`, `fiscal_year`, `analysis_status`, `dti_ar_score`, `maturity_level`, `reliability_rate`, `reliability_grade`, `faithfulness_rate`, `faithfulness_score`, `report_json`, `pages_json`, `expert_scores_json`, `updated_at`).
2. **`indicator_scores`**: Lưu chi tiết 18 chỉ báo của từng báo cáo, tách biệt rõ:
   - `ai_score` (`score_suggested`): Điểm do AI chấm (`0..3` hoặc `NULL` khi `INSUFFICIENT_DATA`).
   - `expert_score`: Điểm do chuyên gia thẩm định độc lập (`0..3` hoặc `NULL` khi chưa duyệt). Khi AI mới phân tích xong báo cáo, `expert_score` **bắt buộc là `NULL` (`None`)**, tuyệt đối không tự động sao chép `expert_score = ai_score`.
   - `status_flag` (**Trạng thái kiểm chứng tự động bằng quy tắc**):
     - `VERIFIED`: Có dẫn chứng nguyên văn khớp nguồn ($\ge 0.85$), khớp quy tắc thực thể và độ tin cậy trường $R_k \ge 0.65$.
     - `VERIFIED_ZERO`: Có câu phủ định tường minh trong báo cáo xác nhận chưa triển khai chỉ báo.
     - `NO_EVIDENCE`: Không tìm thấy thông tin đề cập chỉ báo trong báo cáo (điểm 0 do vắng mặt bằng chứng; độ tự tin $R_k \le 0.50$, không gắn `VERIFIED`).
     - `NEEDS_REVIEW` / `LOW_CONF` / `SCORE_MISMATCH` / `HALLUCINATION_RISK`: Cần chuyên gia kiểm tra lại.
     - `INSUFFICIENT_DATA`: Tài liệu trống hoặc bản scan chưa đọc được văn bản (`R_k = 0.0`).
   - `expert_review_status` (**Trạng thái thẩm định của con người / chuyên gia**):
     - `PENDING`: Chờ chuyên gia duyệt (mặc định cho mọi báo cáo mới phân tích).
     - `ACCEPTED`: Chuyên gia đồng ý với điểm gợi ý của AI.
     - `MODIFIED`: Chuyên gia hiệu chỉnh sang mức điểm khác.
     - `REJECTED`: Chuyên gia bác bỏ kết quả gợi ý.
     - `INDEPENDENT_GOLD`: Nhãn chuẩn đối sánh độc lập của Hội đồng chuyên gia trên bộ dữ liệu mẫu.
   - `reviewer_name`, `reviewed_at`, `review_version`, `expert_note`.
3. **`indicator_review_history`**: Bảng lưu vết kiểm toán lịch sử thẩm định (`history_id`, `report_id`, `field_code`, `previous_ai_score`, `new_ai_score`, `expert_score`, `expert_review_status`, `reviewer_name`, `review_note`, `review_version`, `created_at`).
   - Khi người dùng bấm **"Phân tích lại"** trên một báo cáo đã có quyết định duyệt của chuyên gia (`ACCEPTED`, `MODIFIED`, `REJECTED`), hệ thống tự động **bảo toàn quyết định của chuyên gia** (`expert_score`, `expert_review_status`, `reviewer_name`, `reviewed_at`, `review_version`, `expert_note`) và ghi thêm bản ghi đối chiếu `previous_ai_score -> new_ai_score` vào bảng `indicator_review_history`.
   - Mọi giá trị `0.0` (ví dụ `faithfulness_score = 0.0`) được bảo toàn chính xác là `0.0` (`0.0%`), phân biệt chặt chẽ với `NULL` (`None` – chưa đủ dữ liệu), không bao giờ dùng toán tử `or 1.0` hay `or 0.9`.

---

## 5. Phương pháp Tính Trọng số Kết hợp AHP – Entropy & Điểm `DTI_AR`

### 5.1. Trọng số Chuyên gia theo Phân tích Thứ bậc (AHP)
- Trọng số toàn cục của chỉ báo $k$ thuộc trụ cột $j$:
  $$w_{jk}^{AHP} = W_j \times w_{k|j}^{AHP}, \quad \sum_{j=1}^{6}\sum_{k=1}^{3} w_{jk}^{AHP} = 1.0$$
- Kiểm định tỷ số nhất quán của Saaty:
  $$CI = \frac{\lambda_{\max} - n}{n - 1}, \quad CR = \frac{CI}{RI} < 0.10$$

### 5.2. Trọng số Khách quan theo Entropy Thông tin (Shannon Entropy)
- Với $m$ báo cáo hợp lệ trong cơ sở dữ liệu ($i = 1..m$):
  $$p_{ik} = \frac{x_{ik} + \varepsilon}{\sum_{i=1}^{m} (x_{ik} + \varepsilon)}, \quad E_k = -\frac{1}{\ln(m)} \sum_{i=1}^{m} p_{ik} \ln(p_{ik}), \quad w_k^{Entropy} = \frac{1 - E_k}{\sum_{l=1}^{18} (1 - E_l)}$$

### 5.3. Trọng số Kết hợp (`weight_combined`) và Điểm `DTI_AR` (Thang 100)
- Trọng số lai ghép ($\alpha = 0.5$):
  $$w_k = \alpha \cdot w_k^{AHP} + (1 - \alpha) \cdot w_k^{Entropy}$$
- Điểm Chuyển đổi số tổng hợp từ Báo cáo thường niên:
  $$DTI\_AR = \sum_{k=1}^{18} w_k \cdot \left(\frac{S_k}{3.0}\right) \times 100 \in [0, 100]$$

---

## 6. Công thức Định lượng Tỷ lệ Đáng tin của Trường Dữ liệu ($R_k$) & Báo cáo ($R_{report}$)

### 6.1. Độ tin cậy của từng trường dữ liệu được gán nhãn ($R_k$)
Với mỗi chỉ báo $k \in \{1..18\}$, hệ thống định lượng độ tin cậy $R_k \in [0, 1]$ từ 04 thành phần độc lập (không nâng sàn xác suất giả tạo):

$$R_k = 0.35 \cdot V_{quote,k} + 0.25 \cdot V_{rule,k} + 0.25 \cdot V_{nlp,k} + 0.15 \cdot V_{pdf,k}$$

- Nếu `status_flag == "INSUFFICIENT_DATA"`: $R_k = 0.0$ và $R_{report} = 0.0\%$.
- Nếu `status_flag == "NO_EVIDENCE"` (điểm $0$ do không tìm thấy đề cập trong văn bản): $V_{quote,k} = 0.0$, $R_k \le 0.50$, không tính vào số trường đã xác thực (`verified_fields_count`).

### 6.2. Tỷ lệ Đáng tin Tổng thể của Báo cáo ($R_{report}\\%$)
$$R_{report} (\%) = \left( \sum_{k=1}^{18} w_k \cdot R_k \right) \times 100\%$$

---

## 7. Công thức Toán học Nghiêm ngặt cho Kiểm định Độ tin cậy 3 Tầng (Bảng 3.5)

Hệ thống tính toán các chỉ số kiểm định hoàn toàn theo công thức thống kê thực nghiệm, **không sử dụng hằng số mặc định (`0.82`, `0.32`, `0.9429`, `0.9231`) và không cắt ngưỡng âm**:

1. **Cronbach's Alpha ($\alpha$)**:
   $$\alpha = \frac{K}{K - 1}\left(1 - \frac{\sum_{k=1}^{K} \sigma_k^2}{\sigma_{total}^2}\right)$$
   - Nếu số báo cáo $m < 2$ hoặc phương sai tổng $\sigma_{total}^2 \le 10^{-12}$: trả về `cronbach_alpha = None` và `alpha_status = "INSUFFICIENT_DATA"` (*"Chưa đủ dữ liệu (phương sai tổng bằng 0 hoặc số mẫu < 2)"*). Giữ nguyên giá trị toán học thực tế kể cả khi $\alpha \le 0$.
2. **Tương quan Biến – Tổng Hiệu chỉnh ($r_{it}$)**:
   - Tính hệ số tương quan tuyến tính Pearson chính xác giữa cột điểm chỉ báo $k$ và tổng điểm 17 chỉ báo còn lại $(T - X_k)$.
   - Nếu phương sai một trong hai chuỗi bằng $0$ hoặc $m < 2$: trả về `None`. Giữ nguyên giá trị âm, $0.0$ và giá trị thấp.
3. **Cohen's Kappa có Trọng số Bậc hai ($\kappa_w$) & MAE**:
   - Chỉ tính trên các cặp `(ai_score, expert_score)` đã được chuyên gia duyệt độc lập (`expert_score IS NOT NULL` và `expert_review_status IN ('ACCEPTED', 'MODIFIED', 'REJECTED', 'INDEPENDENT_GOLD')`).
   - Khi chưa có cặp nhãn nào được chuyên gia duyệt (`reviewed_pairs_count == 0`): trả về `cohen_kappa_w = None`, `mae_score = None`, `validation_status = "INSUFFICIENT_EXPERT_DATA"`.
4. **Tương quan Thứ hạng Spearman ($\rho_s$)**:
   - Gán hạng trung bình (*Average Rank*) cho các giá trị bằng nhau và tính tương quan Pearson trên hai vector hạng giữa điểm AI và điểm Chuyên gia.
   - Nếu số cặp quan sát $< 2$ hoặc phương sai một phía bằng $0$: trả về `None` (`"INSUFFICIENT_DATA"`). Bảo toàn chính xác mọi giá trị âm (ví dụ $\rho_s = -1.0$ khi hai báo cáo đảo ngược thứ hạng hoàn toàn).
5. **Hiệu năng Phân loại Nhị phân ($Precision, Recall, F_1\text{-score}, Accuracy$)**:
   - Khi không có tập dữ liệu đánh giá có nhãn: trả về `precision = None, recall = None, f1 = None, accuracy = None, status = "INSUFFICIENT_DATA"`.

---

## 8. Bổ sung Kiến trúc Kiểm định Nâng cao (Calibration, Blind IAA & Bộ lọc Chủ thể)

1. **Hiệu chuẩn Độ tin cậy (Reliability Calibration / ECE & Brier Score):**
   - Chia các trường đã đối chứng thành $B = 5$ khoảng độ tin cậy $R_k \in [0, 1]$ (`[0.0, 0.2)`, ..., `[0.8, 1.0]`), tính sai số hiệu chuẩn kỳ vọng:
     $$\text{ECE} = \sum_{b=1}^{B} \frac{|B_b|}{N} \left|\text{acc}(B_b) - \text{conf}(B_b)\right|, \quad \text{Brier} = \frac{1}{N}\sum_{i=1}^{N}(R_{k,i} - y_i)^2$$
   - Khi $N = 0$ (chưa có cặp duyệt): trả về `ece = None`, `status = "INSUFFICIENT_DATA"`.
2. **Đồng thuận Đa Chuyên gia Mù (Blind Multi-Reviewer Inter-Annotator Agreement):**
   - Bảng `indicator_review_history` ghi nhận tách biệt từng `reviewer_name` theo `(report_id, field_code)`. Khi $\ge 2$ chuyên gia độc lập cùng đánh giá một chỉ báo, hệ thống tính $\kappa_w$ giữa các cặp chuyên gia (`inter_annotator_agreement`).
3. **Phân loại Ngữ cảnh Chủ thể & Ngưỡng Đọc Tài liệu Đa trang:**
   - Bộ lọc `classify_chunk_context` tách biệt `INTERNAL_DX` khỏi đoạn nền kinh tế vĩ mô (`MACRO_INDUSTRY_BOILERPLATE`) và hợp đồng bán giải pháp CNTT bên thứ ba (`VENDOR_B2B_CONTRACT`).
   - Tài liệu nhiều trang ($\ge 10$ trang) có tỷ lệ trang đọc được $< 15\%$ hoặc $< 5.000$ ký tự (khi tỷ lệ $< 40\%$) hoặc chỉ chứa khung chữ ký số CA được gắn nhãn `INSUFFICIENT_DATA` (`LOW_READABLE_PAGE_COVERAGE_OCR_REQUIRED` / `SIGNATURE_STAMP_ONLY`).
