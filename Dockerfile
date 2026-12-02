FROM python:3.11-slim

ARG INSTALL_ML_OCR=0

WORKDIR /app

# Install system OCR (Tesseract VI + EN) & build dependencies cleanly
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-vie \
    tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-ml-ocr.txt ./

RUN pip install --no-cache-dir -r requirements.txt \
    && if [ "$INSTALL_ML_OCR" = "1" ]; then pip install --no-cache-dir -r requirements-ml-ocr.txt; fi

COPY app.py desktop_launcher.py build_package.py README.md ./
COPY backend ./backend
COPY frontend ./frontend
COPY docs ./docs
COPY ml_pipeline ./ml_pipeline

RUN mkdir -p /app/db /app/data/pdfs /app/models/phobert_dti_int8

ENV PYTHONUNBUFFERED=1 \
    DTI_STORAGE_DIR=/app/data/pdfs \
    DTI_STORAGE_MODE=dual

EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
