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

## 3. Cấu trúc Thư mục Dự án (Kiến trúc Module hóa)

```text
├── app.py                              # Điểm khởi chạy ASGI mỏng (mount static & đăng ký routes từ backend/api)
├── build_package.py                    # Đóng gói Standalone HTML & gói zip nộp GVHD (~180 dòng)
├── desktop_launcher.py                 # Trình khởi chạy Desktop (PyInstaller .exe)
├── Dockerfile & docker-compose.yml     # Triển khai Container kèm Tesseract OCR (vie+eng)
├── requirements.txt                    # Thư viện lõi (FastAPI/Starlette, PyMuPDF, python-docx, sklearn, onnxruntime)
├── requirements-ml-ocr.txt             # Thư viện tùy chọn nâng cao (PyTorch, Transformers, PyVi, RapidOCR)
├── README.md                           # Tài liệu hướng dẫn cài đặt & vận hành
├── backend/
│   ├── core/                           # Khung dữ liệu lõi DTI
│   │   ├── constants.py                # Hằng số ngành, năm, thang điểm 0-3/0-100, 06 trụ cột & ma trận AHP
│   │   └── indicators.py               # Danh mục 18 chỉ báo DTI (CX1..DA3) & hàm tra cứu Schema
│   ├── api/                            # Tầng REST API & tương thích ASGI
│   │   ├── asgi_compat.py              # Starlette ASGI wrapper, FastAPI shim & TestClient sync bridge
│   │   ├── routes_reports.py           # /api/health, /api/schema, /api/reports/*, /api/analyze-*, HITL review
│   │   └── routes_analytics.py         # /api/validation-metrics, /api/analytics/*/timeline, /api/batch-*, /api/export/*
│   ├── document/                       # Tầng 1: Tiền xử lý tài liệu & xuất PDF
│   │   ├── font_repair.py              # Sửa mã TCVN3, VNI-Windows, mojibake, Unicode NFC & chữ tách dấu
│   │   ├── ocr_engine.py               # RapidOCR, Tesseract CLI & Windows WinRT OCR fallback
│   │   ├── extractors.py               # Trích xuất PDF/Bảng/DOCX/HTML/TXT, cổng đa trang & chunking
│   │   ├── pdf_generator.py            # Tạo PDF từ dữ liệu báo cáo & báo cáo mẫu
│   │   ├── validation_exporter.py      # Tạo PDF Báo cáo Kiểm định Hệ thống trực tiếp từ CSDL SQLite
│   │   └── sample_reports.py           # 06 Báo cáo Thường niên mẫu (VCB, BIDV, FPT, CTR, HPG, VNM)
│   ├── nlp/                            # Tầng 2: NLP Tiếng Việt & Lọc nhiễu
│   │   ├── tokenizer.py                # Tách từ ghép tiếng Việt (Compound dict + PyVi/Underthesea)
│   │   ├── ner.py                      # Nhận diện 4 nhóm thực thể DTI (TECH_SYS, ORG_ROLE, PLAN_KW, METRIC/TARGET)
│   │   ├── context_classifier.py       # Phân loại ngữ cảnh (INTERNAL_DX vs MACRO vs VENDOR_B2B vs ACCOUNTING)
│   │   └── relevance_filter.py         # PhoBERTFilter (Transformers / ONNX INT8 / Rule-based) & BENCHMARK_CORPUS
│   ├── scoring/                        # Tầng 3: Truy hồi & Chấm điểm RAG-LLM
│   │   ├── retriever.py                # HybridRAGRetriever (Semantic Overlap + BM25 + Entity Boost)
│   │   ├── modality.py                 # Phân tích phủ định, kế hoạch tương lai & trích dẫn nguyên văn
│   │   ├── llm_connector.py            # Tạo Prompt theo trụ cột & gọi Ollama / Gemini / OpenAI API
│   │   └── pipeline.py                 # Chấm điểm Top-3 Multi-Chunk & analyze_report_pipeline
│   ├── metrics/                        # Tầng 4: Trọng số & Kiểm định Thống kê
│   │   ├── weights.py                  # AHP Saaty (CR), Shannon Entropy, trọng số kết hợp & tính DTI_AR
│   │   ├── reliability.py              # Độ khớp trích dẫn, độ tin cậy trường R_k & báo cáo R_report
│   │   └── validation.py               # Bảng 3.5: Cronbach Alpha, QWK Kappa, Spearman, MAE, F1, ECE & IAA
│   ├── db/                             # Tầng Lưu trữ SQLite & Tệp gốc theo Repository
│   │   ├── connection.py               # Kết nối SQLite, schema, trigger & migration
│   │   ├── storage.py                  # Lưu trữ tệp gốc theo mã băm SHA-256 (`data/pdfs/{sha256[:2]}/...`)
│   │   ├── source_files.py             # Quản lý tệp nguồn tải lên (`report_source_files`)
│   │   ├── reports_repo.py             # CRUD báo cáo, tính lại Entropy & seed báo cáo mẫu
│   │   ├── reviews_repo.py             # Thẩm định chuyên gia HITL & lịch sử kiểm toán
│   │   └── analytics_repo.py           # Dashboard Bảng 3.5, Batch Jobs & Longitudinal Timeline
│   └── (dti_schema.py, storage.py, report_exporter.py, pdf_processor.py, nlp_phobert_ner.py, rag_llm_engine.py, weighting_reliability.py, database.py) # Facade tương thích ngược
├── frontend/
│   ├── index.html                      # Giao diện Web Tiếng Việt 04 Phân hệ + Timeline + Batch Modal
│   ├── styles.css                      # Thiết kế giao diện trực quan
│   ├── js/                             # Các module giao diện theo chức năng
│   │   ├── state_api.js                # State, formatter, toast, standalone mode & fetchJson
│   │   ├── dashboard.js                # Tổng quan KPI, biểu đồ 6 trụ cột, đối sánh ngành & Timeline đa năm
│   │   ├── indicators_hitl.js          # Bảng 18 chỉ báo, lưu thẩm định chuyên gia & Modal đối chiếu trang PDF
│   │   ├── validation_ner_rubric.js    # Tab 2 (Bảng 3.5, Calibration, IAA), Tab 3 (NER), Tab 4 (Rubric/AHP)
│   │   ├── upload_batch.js             # Xử lý tải báo cáo đơn lẻ & tải hàng loạt Batch/ZIP
│   │   └── main.js                     # Khởi tạo ứng dụng & gắn sự kiện DOM
│   └── standalone/
│       └── offline_engine.js           # Động cơ Standalone Offline & bộ đọc PDF thuần JS
├── ml_pipeline/                        # Pipeline huấn luyện & lượng tử hóa PhoBERT ONNX / Sklearn
├── docs/                               # Tài liệu Đặc tả Dữ liệu 18 Chỉ báo & Độ tin cậy
├── tests/
│   ├── test_ai_bao_cao_chuyen_doi.py   # Suite tổng hợp (52 ca Pytest & Unittest)
│   └── cases/                          # Các module test theo tầng (schema_metrics, document_ocr, nlp_rag, api_storage_ml, packaging_standalone)
└── legacy_smart_store/                 # Lưu trữ tách biệt các tệp thử nghiệm Smart Store cũ khỏi thư mục gốc
```

---

## 4. Chế độ Vận hành, Đa định dạng & API Mở rộng

1. **Chế độ Máy chủ Python Backend (`python app.py`):**
   - Hỗ trợ tải lên đa định dạng: **`.pdf`**, **`.docx`**, **`.html` / `.htm`**, **`.txt`**, **`.md`** và nén **`.zip`** (Batch).
   - Tự động nhận diện chữ rời PDF (*"tri ể n khai"* → *"triển khai"*), trích xuất bảng có cấu trúc qua `page.find_tables()`, chặn tài liệu scan đa trang hoặc chỉ có chữ ký số bằng trạng thái `INSUFFICIENT_DATA`.
   - Biến môi trường hỗ trợ LLM an toàn: `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_BASE_URL`, `PHOBERT_ONNX_PATH`, `ENABLE_WINRT_OCR=1`.
   - API mới:
     - `GET /api/analytics/company/{ticker}/timeline` — Xu hướng DTI đa năm (2022–2025) & cảnh báo biến động bất thường YoY.
     - `POST /api/batch-analyze` & `GET /api/batch-jobs/{job_id}` — Phân tích hàng loạt nhiều tệp hoặc tệp `.zip`.
     - `GET /api/export/validation-report/pdf` — Xuất PDF Báo cáo Kiểm định Hệ thống (Bảng 3.5, Calibration ECE, Multi-Reviewer IAA).
2. **Chế độ Standalone Offline (`AI_Bao_Cao_Chuyen_Doi_Standalone.html`):**
   - Chạy trực tiếp trên trình duyệt không cần cài đặt Python, sử dụng bộ phân tích cục bộ JavaScript đối khớp từ khóa 18 chỉ báo và phân loại phương thức câu (`classifyEvidenceModalityJS`).
   - Tự động hiển thị nhãn chế độ Standalone Offline và khóa tùy chọn `Ollama`/`Online API`/Batch server-only khi không kết nối máy chủ Python.
3. **Phân tách Trạng thái Kiểm chứng Tự động (`status_flag`) và Chuyên gia Duyệt (`expert_review_status`):**
   - `status_flag` (Tự động): `VERIFIED`, `VERIFIED_ZERO`, `NEEDS_REVIEW`, `NO_EVIDENCE`, `INSUFFICIENT_DATA`.
   - `expert_review_status` (Chuyên gia HITL): `PENDING` (mặc định khi mới phân tích), `ACCEPTED`, `MODIFIED`, `REJECTED`, `INDEPENDENT_GOLD`.

---

## 5. Hướng dẫn Cài đặt, Huấn luyện ML & Triển khai Docker

### Bước 1: Cài đặt thư viện & Khởi chạy Backend
```bash
pip install -r requirements.txt
python app.py
# Hoặc bằng Docker Compose (kèm Tesseract OCR vie+eng):
docker compose up --build
```
Sau khi khởi chạy, mở trình duyệt tại địa chỉ: **`http://127.0.0.1:8000`**

### Bước 2: Đóng gói bản Standalone HTML & Gói nộp GVHD
```bash
python build_package.py
```

### Bước 3: Quy trình Huấn luyện & Đóng gói ONNX INT8 (Tùy chọn trên máy GPU/Colab)
```bash
python -m ml_pipeline.dataset_builder --db db/ai_bao_cao_chuyen_doi.sqlite --out data/ml_datasets
python -m ml_pipeline.train_sklearn_context --out models/sklearn_context_clf.pkl
# Trên máy GPU đã cài requirements-ml-ocr.txt:
python -m ml_pipeline.train_phobert_dti --train data/ml_datasets/train.jsonl --val data/ml_datasets/val.jsonl --out models/phobert_dti_ckpt
python -m ml_pipeline.export_onnx_quantized --ckpt models/phobert_dti_ckpt --out models/phobert_dti_int8
```

### Bước 4: Chạy bộ kiểm thử tự động (Unit & Integration Tests)
```bash
pytest -v
```
