"""
Page-level OCR Fallback Engine (RapidOCR ONNX, Tesseract CLI, optional Windows WinRT OCR).
Never fabricates `is_ocr = True` or fake confidence when no OCR engine returns readable text.
"""

from __future__ import annotations

import os
from typing import Any, Dict

try:
    import pymupdf as _pymupdf  # type: ignore
except ImportError:  # pragma: no cover
    try:
        import fitz as _pymupdf  # type: ignore
    except ImportError:
        _pymupdf = None

from backend.document.font_repair import _clean_page_text

def _try_ocr_pdf_page(page: Any, page_no: int = 1) -> Dict[str, Any]:
    """
    Attempts real page-level OCR on a PyMuPDF page when its text layer has < 15
    readable characters or severely corrupted fonts (text_quality < 0.50).
    Renders the page at 200 DPI and attempts in order:
      1. rapidocr_onnxruntime (if installed)
      2. pytesseract / tesseract binary (if installed on PATH)
      3. Windows native WinRT Windows.Media.Ocr.OcrEngine (only if explicitly enabled/fast, 3s timeout)
    Never fabricates OCR text or confidence when no OCR engine succeeds.
    """
    default_unreadable = {
        "page_no": page_no,
        "page_number": page_no,
        "text": "",
        "readable": False,
        "is_ocr": False,
        "ocr_confidence": None,
        "extraction_source": "EMPTY_PAGE",
        "engine_name": None,
    }
    if page is None or not hasattr(page, "get_pixmap"):
        return default_unreadable

    try:
        pix = page.get_pixmap(dpi=200)
        samples = getattr(pix, "samples", b"")
        # Fast check: if rendered page is completely uniform (blank white canvas), skip heavy OCR calls
        if samples and len(set(samples[::max(1, len(samples) // 512)])) <= 1 and min(samples) == max(samples):
            return default_unreadable
        png_bytes = pix.tobytes("png")
    except Exception:
        return default_unreadable

    if not png_bytes:
        return default_unreadable

    # 1. Try rapidocr_onnxruntime (if installed)
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        ocr_engine = RapidOCR()
        ocr_out, _ = ocr_engine(png_bytes)
        if ocr_out:
            lines = [str(item[1]).strip() for item in ocr_out if len(item) >= 2 and str(item[1]).strip()]
            confs = [
                float(item[2])
                for item in ocr_out
                if len(item) >= 3 and item[2] is not None
            ]
            cleaned = _clean_page_text("\n".join(lines))
            if sum(1 for c in cleaned if not c.isspace()) >= 10:
                actual_conf = sum(confs) / len(confs) if confs else 0.85
                return {
                    "page_no": page_no,
                    "page_number": page_no,
                    "text": cleaned,
                    "readable": True,
                    "is_ocr": True,
                    "ocr_confidence": round(float(actual_conf), 4),
                    "extraction_source": "OCR:rapidocr_onnxruntime",
                    "engine_name": "rapidocr_onnxruntime",
                }
    except Exception:
        pass

    # 2. Try pytesseract / tesseract binary (if installed on PATH)
    try:
        import shutil
        import subprocess
        import tempfile

        tess_bin = shutil.which("tesseract")
        if tess_bin:
            ocr_timeout = float(os.environ.get("OCR_PAGE_TIMEOUT_SEC", "12.0") or 12.0)
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tf.write(png_bytes)
                tmp_png = tf.name
            try:
                proc = subprocess.run(
                    [tess_bin, tmp_png, "stdout", "-l", "vie+eng"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    timeout=ocr_timeout,
                )
                if proc.returncode != 0 or not (proc.stdout or "").strip():
                    proc = subprocess.run(
                        [tess_bin, tmp_png, "stdout"],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="ignore",
                        timeout=ocr_timeout,
                    )
                cleaned = _clean_page_text(proc.stdout or "")
                if sum(1 for c in cleaned if not c.isspace()) >= 10:
                    return {
                        "page_no": page_no,
                        "page_number": page_no,
                        "text": cleaned,
                        "readable": True,
                        "is_ocr": True,
                        "ocr_confidence": 0.85,
                        "extraction_source": "OCR:tesseract",
                        "engine_name": "tesseract",
                    }
            finally:
                try:
                    os.remove(tmp_png)
                except OSError:
                    pass
    except Exception:
        pass

    # 3. Try Windows native WinRT Windows.Media.Ocr.OcrEngine (only if explicitly enabled via ENABLE_WINRT_OCR=1)
    if os.environ.get("ENABLE_WINRT_OCR", "").strip() == "1":
        try:
            import subprocess
            import tempfile

            ocr_timeout = float(os.environ.get("OCR_PAGE_TIMEOUT_SEC", "12.0") or 12.0)
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tf.write(png_bytes)
                tmp_png = tf.name
            try:
                ps_script = (
                    "$ErrorActionPreference = 'Stop'; "
                    "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
                    "$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | "
                    "Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and "
                    "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
                    "function Await($WinRtTask, $ResultType) { "
                    "$asTask = $asTaskGeneric.MakeGenericMethod($ResultType); "
                    "$netTask = $asTask.Invoke($null, @($WinRtTask)); "
                    "$netTask.Wait(-1) | Out-Null; $netTask.Result }; "
                    "$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]; "
                    "$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]; "
                    "$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics, ContentType=WindowsRuntime]; "
                    "$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]; "
                    "$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]; "
                    "$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
                    "if ($null -eq $engine) { exit 0 }; "
                    "$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:WINRT_OCR_IMAGE_PATH)) ([Windows.Storage.StorageFile]); "
                    "$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]); "
                    "$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder]); "
                    "$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]); "
                    "$ocr = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult]); "
                    "if ($null -ne $ocr -and $ocr.Text) { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Write-Output $ocr.Text }"
                )
                child_env = dict(os.environ)
                child_env["WINRT_OCR_IMAGE_PATH"] = tmp_png
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    env=child_env,
                    timeout=ocr_timeout,
                )
                cleaned = _clean_page_text(proc.stdout or "")
                if sum(1 for c in cleaned if not c.isspace()) >= 10:
                    return {
                        "page_no": page_no,
                        "page_number": page_no,
                        "text": cleaned,
                        "readable": True,
                        "is_ocr": True,
                        "ocr_confidence": 0.80,
                        "extraction_source": "OCR:winrt_ocr",
                        "engine_name": "winrt_ocr",
                    }
            finally:
                try:
                    os.remove(tmp_png)
                except OSError:
                    pass
        except Exception:
            pass

    return default_unreadable
