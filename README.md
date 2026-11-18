# AI BÁO CÁO CHUYỂN ĐỔI — MP Transformation

**Hệ thống Phân tích Báo cáo Thường niên & Đánh giá Mức độ Chuyển đổi số Doanh nghiệp theo 06 Trụ cột – 18 Chỉ báo DTI kết hợp PhoBERT, NER, Hybrid RAG-LLM và Trọng số kết hợp AHP – Entropy.**

---

## 1. Giới thiệu Tổng quan

Phần mềm **"AI Báo Cáo Chuyển Đổi"** được thiết kế và phát triển phục vụ Đề án Tốt nghiệp tại **MP Transformation**, giải quyết bài toán tự động hóa bóc tách, gán nhãn **18 trường dữ liệu Chuyển đổi số (`CX1` → `DA3`)** từ Báo cáo Thường niên (PDF/Văn bản) của các doanh nghiệp Việt Nam thuộc 03 nhóm ngành trọng điểm:
- **`NH` — Ngân hàng – Tài chính** (Vietcombank, BIDV,...)
- **`CN` — Công nghệ – Viễn thông** (FPT, Viettel Construction,...)
- **`SX` — Sản xuất – Bán lẻ** (Hòa Phát, Vinamilk,...)

---

## 2. Kiến trúc 04 Tầng Xử lý & Phân tích Độ tin cậy

1. **Tầng 1 — Tiền xử lý PDF & Phân đoạn bảo toàn số trang (`backend/pdf_processor.py`):**
   - Trích xuất văn bản theo từng trang PDF (`page_no >= 1`), làm sạch lỗi ngắt dòng và chia đoạn theo câu (~320 từ/chunk, overlap 45 từ).
2. **Tầng 2 — Lọc Nhiễu bằng PhoBERT & Nhận diện Thực thể Có tên NER (`backend/nlp_phobert_ner.py`):**
   - Tách từ ghép tiếng Việt (`chuyển_đổi_số`, `điện_toán_đám_mây`, `ngân_hàng_số`...).
   - Phân loại nhị phân từng phân đoạn văn bản (`is_dti_relevant` $\in \{0, 1\}$, xác suất $P_{phobert}$) nhằm loại bỏ hoàn toàn các trang báo cáo tài chính kế toán thuần túy.
   - Nhận diện 04 nhóm thực thể phục vụ kiểm chứng Rubric (0–3):
     - `TECH_SYS`: Hệ thống công nghệ, phần mềm lõi, tiêu chuẩn (`SAP S/4HANA`, `Core Banking`, `Cloud`, `RPA`, `ISO/IEC 27001`, `Data Lake`...).
     - `METRIC_NUM`: Minh chứng số liệu định lượng (`92% giao dịch số`, `14 triệu người dùng`, `tiết kiệm 35% chi phí`...).
     - `ORG_ROLE`: Bộ máy tổ chức & lãnh đạo CĐS (`Ủy ban Chuyển đổi số`, `Khối Công nghệ`, `CDO`, `CTO`...).
     - `PLAN_KW`: Từ khóa định hướng / kế hoạch tương lai (`dự kiến`, `kế hoạch`, `lộ trình đến năm`...).
3. **Tầng 3 — Truy hồi Ngữ nghĩa Lai (Hybrid RAG) & Chấm điểm Đa Chế độ (`backend/rag_llm_engine.py`):**
   - Truy hồi Top-$k$ phân đoạn văn bản cho từng chỉ báo trong 18 chỉ báo DTI.
   - Hỗ trợ 03 chế độ vận hành: `local_builtin` (PhoBERT + Extractive RAG nội bộ), `local_ollama` (Qwen2.5 qua Ollama), và `online` (Gemini / OpenAI API).
   - Trích xuất nguyên văn câu dẫn chứng (`evidence_quote`) kèm số trang (`page_no`) và gán điểm mức độ trưởng thành `0 – 3`.
4. **Tầng 4 — Trọng số Kết hợp AHP – Entropy & Phân tích Tỷ lệ Đáng tin (`backend/weighting_reliability.py`):**
   - Kết hợp trọng số chuyên gia **AHP** ($w_{jk}^{AHP}$, kiểm định tỷ số nhất quán Saaty $CR < 0.10$) và trọng số dữ liệu khách quan **Entropy** ($w_{jk}^{Entropy}$):
     $$w_{jk} = \alpha \cdot w_{jk}^{AHP} + (1 - \alpha) \cdot w_{jk}^{Entropy}$$
   - Tính **Tỷ lệ Đáng tin của từng trường dữ liệu ($R_k$)** theo công thức 4 thành phần:
     $$R_k = 0.35 \cdot V_{quote,k} + 0.25 \cdot V_{rule,k} + 0.25 \cdot V_{nlp,k} + 0.15 \cdot V_{pdf,k}$$
   - Kiểm định độ tin cậy toàn hệ thống theo **03 tầng kiểm chứng (Bảng 3.5 Đề án)**:
     - **Tầng 1:** Hệ số tin cậy nội tại **Cronbach's Alpha ($\alpha \ge 0.70$)** & Tương quan biến – tổng.
     - **Tầng 2:** Hệ số đồng thuận chuyên gia **Cohen's Kappa có trọng số ($\kappa_w \ge 0.70$)**, Tương quan hạng **Spearman ($\rho \ge 0.80$)**, Sai số **MAE ($\le 0.35$)**.
     - **Tầng 3:** Điểm **F1-Score PhoBERT ($\ge 85\%$)** & Tỷ lệ trích dẫn trung thực **Faithfulness Rate ($\ge 90\%$)**.

---

## 3. Cấu trúc Thư mục Dự án

```text
├── app.py                          # Máy chủ ASGI (Starlette / FastAPI) & RESTful API Endpoints
├── build_package.py                # Đóng gói Standalone HTML & gói zip nộp GVHD (kèm tests/)
├── requirements.txt                # Danh sách thư viện Python
├── README.md                       # Tài liệu hướng dẫn cài đặt & vận hành
├── backend/
│   ├── __init__.py
│   ├── dti_schema.py               # Khung 06 Trụ cột – 18 Chỉ báo DTI & Ma trận AHP
│   ├── weighting_reliability.py    # Động cơ AHP-Entropy, Điểm DTI_AR & Công thức Độ tin cậy R_k
│   ├── pdf_processor.py            # Trích xuất PDF theo trang, OCR Fallback & 06 Báo cáo mẫu
│   ├── nlp_phobert_ner.py          # Tầng lọc Nhiễu & Nhận diện 04 nhóm Thực thể NER + Modality
│   ├── rag_llm_engine.py           # Hybrid RAG Retriever & Pipeline Chấm điểm 18 Nhãn
│   └── database.py                 # Lưu trữ SQLite (reports, indicator_scores, indicator_review_history)
├── frontend/
│   ├── index.html                  # Giao diện Web Tiếng Việt 04 Phân hệ
│   ├── styles.css                  # Thiết kế giao diện trực quan
│   └── app.js                      # Logic tương tác, Biểu đồ, Modal đối chiếu PDF & Xuất CSV/JSON
├── docs/
│   └── Dac_ta_du_lieu_DTI_AI.md    # Tài liệu Đặc tả Dữ liệu 18 Chỉ báo & Độ tin cậy
└── tests/
    └── test_ai_bao_cao_chuyen_doi.py # Bộ kiểm thử tự động toàn diện (Pytest)
```

---

## 4. Chế độ Vận hành & Phân tách Trạng thái Kiểm chứng

1. **Chế độ Máy chủ Python Backend (`python app.py`):**
   - Thực thi đầy đủ pipeline Python (`local_builtin`, `local_ollama` qua Ollama, hoặc `online` qua OpenAI/Gemini API).
   - Cung cấp endpoint `/api/health` báo cáo trung thực `framework` (`starlette-asgi` / `fastapi`) và trạng thái nạp mô hình NLP (`nlp_engine`).
2. **Chế độ Standalone Offline (`AI_Bao_Cao_Chuyen_Doi_Standalone.html`):**
   - Chạy trực tiếp trên trình duyệt không cần cài đặt Python, sử dụng bộ phân tích cục bộ JavaScript đối khớp từ khóa 18 chỉ báo và phân loại phương thức câu (`classifyEvidenceModalityJS`).
   - Tự động hiển thị nhãn chế độ Standalone Offline và khóa tùy chọn `Ollama`/`Online API` khi không kết nối máy chủ Python.
3. **Phân tách Trạng thái Kiểm chứng Tự động (`status_flag`) và Chuyên gia Duyệt (`expert_review_status`):**
   - `status_flag` (Tự động): `VERIFIED`, `VERIFIED_ZERO`, `NEEDS_REVIEW`, `NO_EVIDENCE`, `INSUFFICIENT_DATA`.
   - `expert_review_status` (Chuyên gia HITL): `PENDING` (mặc định khi mới phân tích), `ACCEPTED`, `MODIFIED`, `REJECTED`, `INDEPENDENT_GOLD`.

---

## 5. Hướng dẫn Cài đặt, Đóng gói & Kiểm thử

### Bước 1: Cài đặt thư viện
```bash
pip install -r requirements.txt
```

### Bước 2: Khởi chạy máy chủ Web Backend
```bash
python app.py
# Hoặc chạy với uvicorn:
uvicorn app:app --host 127.0.0.1 --port 8000
```
Sau khi khởi chạy, mở trình duyệt tại địa chỉ: **`http://127.0.0.1:8000`**

### Bước 3: Đóng gói bản Standalone HTML & Gói nộp GVHD
```bash
python build_package.py
```

### Bước 4: Chạy bộ kiểm thử tự động (Unit & Integration Tests)
```bash
pytest -v
```
