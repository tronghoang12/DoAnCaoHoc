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
- **Định lượng Tỷ lệ Đáng tin của từng trường dữ liệu ($R_k$) và của toàn bộ báo cáo ($R_{report}\\%$)** nhằm phát hiện sớm rủi ro ảo giác ngôn ngữ (*Hallucination*) hoặc lệch chuẩn thang đo (*Score Mismatch*).
- **Kiểm định Độ tin cậy Hệ thống ở 3 tầng thống kê** (Cronbach's Alpha $\alpha$, Cohen's Kappa có trọng số $\kappa_w$, Spearman's $\rho_s$, MAE, PhoBERT $F_1$-score và Tỷ số nhất quán AHP $CR$).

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

## 3. Thang đo Đánh giá Mức độ Trưởng thành (Rubric 0 – 3) & Thực thể NER

Mỗi chỉ báo $k \in \{1..18\}$ được chấm trên thang điểm thứ bậc $S_k \in \{0, 1, 2, 3\}$ dựa trên sự hiện diện của **04 nhóm thực thể định danh (NER)**:
- **`TECH_SYS`**: Hệ thống công nghệ, phần mềm, tiêu chuẩn kỹ thuật (`SAP S/4HANA`, `Core Banking`, `Cloud`, `ISO/IEC 27001`, `RPA`, `Data Lake`...).
- **`ORG_ROLE`**: Tổ chức, ban chỉ đạo, chức danh lãnh đạo số (`Ban chỉ đạo CĐS`, `Ủy ban CĐS`, `Khối Công nghệ`, `CDO`, `CIO`...).
- **`PLAN_KW`**: Từ khóa biểu thị kế hoạch/định hướng tương lai (`dự kiến`, `định hướng`, `kế hoạch triển khai`, `lộ trình`...).
- **`METRIC_NUM`**: Đại lượng định lượng chứng minh kết quả vận hành thực tế (`92% giao dịch`, `14 triệu khách hàng`, `2.500 tỷ đồng`, `100% quy trình`...).

| Điểm ($S_k$) | Nhãn mức độ (`MATURITY_LABELS`) | Điều kiện Bằng chứng Ngôn ngữ & Thực thể NER |
| :---: | :--- | :--- |
| **`0`** | **Mức 0 - Chưa đề cập** | Không tìm thấy đoạn văn liên quan (`retrieval_score < 0.18` hoặc `phobert_prob < 0.45`). |
| **`1`** | **Mức 1 - Định hướng / Kế hoạch** | Có đề cập chủ trương, tầm nhìn hoặc kế hoạch (`PLAN_KW`), chưa có hệ thống vận hành thực tế. |
| **`2`** | **Mức 2 - Đang triển khai / Vận hành từng phần** | Đã triển khai hệ thống công nghệ (`TECH_SYS`) hoặc bộ máy (`ORG_ROLE`) trong thực tế nhưng chưa công bố chỉ số định lượng đầu ra. |
| **`3`** | **Mức 3 - Vận hành hiệu quả / Có minh chứng định lượng** | Hệ thống/quy trình (`TECH_SYS` / `ORG_ROLE`) đã vận hành đồng bộ **kèm số liệu định lượng cụ thể (`METRIC_NUM`)**. |

---

## 4. Phương pháp Tính Trọng số Kết hợp AHP – Entropy & Điểm `DTI_AR`

### 4.1. Trọng số Chuyên gia theo Phân tích Thứ bậc (AHP)
- Trọng số toàn cục của chỉ báo $k$ thuộc trụ cột $j$:
  $$w_{jk}^{AHP} = W_j \times w_{k|j}^{AHP}, \quad \sum_{j=1}^{6}\sum_{k=1}^{3} w_{jk}^{AHP} = 1.0$$
- Kiểm định tỷ số nhất quán của Saaty:
  $$CI = \frac{\lambda_{\max} - n}{n - 1}, \quad CR = \frac{CI}{RI} < 0.10$$

### 4.2. Trọng số Khách quan theo Entropy Thông tin (Shannon Entropy)
- Với $m$ báo cáo trong cơ sở dữ liệu ($i = 1..m$):
  $$p_{ik} = \frac{x_{ik} + \varepsilon}{\sum_{i=1}^{m} (x_{ik} + \varepsilon)}, \quad E_k = -\frac{1}{\ln(m)} \sum_{i=1}^{m} p_{ik} \ln(p_{ik}), \quad w_k^{Entropy} = \frac{1 - E_k}{\sum_{l=1}^{18} (1 - E_l)}$$

### 4.3. Trọng số Kết hợp (`weight_combined`) và Điểm `DTI_AR` (Thang 100)
- Trọng số lai ghép ($\alpha = 0.5$):
  $$w_k = \alpha \cdot w_k^{AHP} + (1 - \alpha) \cdot w_k^{Entropy}$$
- Điểm Chuyển đổi số tổng hợp từ Báo cáo thường niên:
  $$DTI\_AR = \sum_{k=1}^{18} w_k \cdot \left(\frac{S_k}{3.0}\right) \times 100 \in [0, 100]$$

---

## 5. Công thức Định lượng Tỷ lệ Đáng tin của Trường Dữ liệu ($R_k$) & Báo cáo ($R_{report}$)

### 5.1. Độ tin cậy của từng trường dữ liệu được gán nhãn ($R_k$)
Với mỗi chỉ báo $k \in \{1..18\}$, hệ thống định lượng độ tin cậy $R_k \in [0, 1]$ từ 04 thành phần độc lập:

$$R_k = 0.35 \cdot V_{quote,k} + 0.25 \cdot V_{rule,k} + 0.25 \cdot V_{nlp,k} + 0.15 \cdot V_{pdf,k}$$

Trong đó:
1. **$V_{quote,k} \in [0, 1]$ (Độ khớp nguyên văn câu dẫn chứng – Trọng số 35%)**:
   - Đối sánh chuỗi sau chuẩn hóa Unicode NFC giữa `evidence_quote` và `source_chunk_text`. Nếu khớp chuỗi con nguyên văn $\Rightarrow V_{quote,k} = 1.0$. Nếu $< 0.80 \Rightarrow V_{quote,k} = 0.0$ (gắn cờ `HALLUCINATION_RISK`).
2. **$V_{rule,k} \in [0, 1]$ (Độ nhất quán giữa Điểm số $S_k$ và Thực thể NER – Trọng số 25%)**:
   - $S_k = 3$: Yêu cầu bắt buộc có thực thể định lượng `METRIC_NUM` ($1.0$ nếu có, $0.25$ nếu thiếu $\rightarrow$ gắn cờ `SCORE_MISMATCH`).
   - $S_k = 2$: Yêu cầu có `TECH_SYS` hoặc `ORG_ROLE` ($1.0$ nếu có, $0.40$ nếu thiếu).
   - $S_k = 1$: Yêu cầu có `PLAN_KW` hoặc `TECH_SYS` ($1.0$ nếu có, $0.70$ nếu thiếu).
3. **$V_{nlp,k} \in [0, 1]$ (Độ tự tin của bộ lọc PhoBERT & Hybrid RAG – Trọng số 25%)**:
   - $V_{nlp,k} = 0.5 \cdot P_{PhoBERT}(c_k) + 0.5 \cdot \text{Sim}_{RAG}(q_k, c_k)$.
4. **$V_{pdf,k} \in [0, 1]$ (Chất lượng trích xuất văn bản trang PDF – Trọng số 15%)**:
   - $V_{pdf,k} = 1.0$ với PDF văn bản gốc (Digital-born PDF), hoặc điểm độ tin cậy OCR của trang.

### 5.2. Tỷ lệ Đáng tin Tổng thể của Báo cáo ($R_{report}\\%$)
$$R_{report} (\%) = \left( \sum_{k=1}^{18} w_k \cdot R_k \right) \times 100\%$$

- **Hạng A – Độ tin cậy Cao**: $R_{report} \ge 85\%$
- **Hạng B – Độ tin cậy Khá**: $70\% \le R_{report} < 85\%$
- **Hạng C – Cần chuyên gia rà soát**: $R_{report} < 70\%$

---

## 6. Bảng Chỉ tiêu Kiểm định Độ tin cậy Hệ thống (Bảng 3.5 Đề án)

| Tầng kiểm định | Chỉ số đánh giá | Ký hiệu | Ngưỡng đạt chuẩn | Ý nghĩa học thuật & thực tiễn |
| :--- | :--- | :---: | :---: | :--- |
| **Tầng 1: Độ tin cậy thang đo** | Cronbach's Alpha toàn thang đo | $\alpha$ | $\ge 0.70$ | Đảm bảo 18 chỉ báo đo lường nhất quán nội tại |
| **Tầng 1: Độ tin cậy thang đo** | Hệ số tương quan biến – tổng | $r_{it}$ | $\ge 0.30$ | Không có chỉ báo rác hoặc ngược chiều |
| **Tầng 2: Đồng thuận Chuyên gia** | Cohen's Kappa có trọng số bậc hai | $\kappa_w$ | $\ge 0.70$ | Độ tương đồng cao giữa AI chấm và Chuyên gia |
| **Tầng 2: Đồng thuận Chuyên gia** | Tương quan thứ hạng Spearman | $\rho_s$ | $\ge 0.80$ | Bảo toàn thứ tự xếp hạng DTI giữa các doanh nghiệp |
| **Tầng 2: Đồng thuận Chuyên gia** | Sai số tuyệt đối trung bình | $\text{MAE}$ | $\le 0.35$ | Sai lệch điểm trung bình trên thang 0–3 nhỏ |
| **Tầng 3: Kiểm chứng AI & AHP** | Hiệu năng lọc nhiễu PhoBERT | $F_1\text{-score}$ | $\ge 0.85$ | Lọc bỏ chính xác các đoạn báo cáo tài chính/kế toán nhiễu |
| **Tầng 3: Kiểm chứng AI & AHP** | Tỷ lệ trích dẫn nguyên văn | $\text{Faithfulness}$ | $\ge 90.0\%$ | Chống ảo giác (Anti-Hallucination) khi trích dẫn PDF |
| **Tầng 3: Kiểm chứng AI & AHP** | Tỷ số nhất quán ma trận AHP | $CR$ | $< 0.10$ | Đảm bảo trọng số chuyên gia không mâu thuẫn logic |
