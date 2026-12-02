# -*- coding: utf-8 -*-
import csv
import io
import json
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

try:
    from fastapi.testclient import TestClient
except ImportError:
    from starlette.testclient import TestClient

from tests.cases import EXPECTED_FIELD_CODES, EXPECTED_PILLAR_CODES



def test_desktop_exe_standalone_html_and_zip_package():
    import subprocess
    import zipfile
    from pathlib import Path

    root_dir = Path(ROOT_DIR)
    dist_dir = root_dir / "dist"

    # 1. Verify desktop_launcher.py --self-test
    launcher_py = root_dir / "desktop_launcher.py"
    assert launcher_py.exists(), "desktop_launcher.py must exist"
    proc_py = subprocess.run(
        [sys.executable, str(launcher_py), "--self-test"],
        cwd=str(root_dir),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc_py.returncode == 0, f"desktop_launcher.py --self-test failed: {proc_py.stderr}"
    assert "SELF_TEST_OK" in proc_py.stdout

    # 2. Verify compiled Windows executable AI_Bao_Cao_Chuyen_Doi.exe --self-test
    exe_candidates = [
        dist_dir / "AI_Bao_Cao_Chuyen_Doi" / "AI_Bao_Cao_Chuyen_Doi.exe",
        dist_dir / "AI_Bao_Cao_Chuyen_Doi.exe",
    ]
    exe_found = [p for p in exe_candidates if p.exists()]
    assert len(exe_found) >= 1, "Compiled AI_Bao_Cao_Chuyen_Doi.exe not found in dist/"
    for exe_path in exe_found:
        assert exe_path.stat().st_size > 1_000
        proc_exe = subprocess.run(
            [str(exe_path), "--self-test"],
            cwd=str(exe_path.parent),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc_exe.returncode == 0, f"{exe_path} --self-test failed: {proc_exe.stderr}"
        assert "SELF_TEST_OK" in proc_exe.stdout

    # 3. Verify 100% self-contained single-file Standalone HTML
    standalone_html = dist_dir / "AI_Bao_Cao_Chuyen_Doi_Standalone.html"
    assert standalone_html.exists(), "dist/AI_Bao_Cao_Chuyen_Doi_Standalone.html must exist"
    assert standalone_html.stat().st_size > 200_000, "Standalone HTML should embed full dataset & UI (>200KB)"
    html_content = standalone_html.read_text(encoding="utf-8")
    assert "AI BÁO CÁO CHUYỂN ĐỔI" in html_content.upper()
    for rep_id in ("VCB_2024", "BIDV_2023", "FPT_2024", "CTR_2023", "HPG_2024", "VNM_2023"):
        assert rep_id in html_content, f"Sample report {rep_id} missing in Standalone HTML"
    for f_code in EXPECTED_FIELD_CODES:
        assert f_code in html_content, f"Field code {f_code} missing in Standalone HTML"

    # 4. Verify 1-click launcher .bat and GVHD guide .txt
    bat_file = dist_dir / "Chay_Phan_Mem_AI_Bao_Cao_Chuyen_Doi.bat"
    guide_file = dist_dir / "HUONG_DAN_CHAY_THU_CHO_GVHD.txt"
    assert bat_file.exists() and bat_file.stat().st_size > 50
    assert guide_file.exists() and guide_file.stat().st_size > 200

    # 5. Verify AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip package in project root
    zip_path = root_dir / "AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip"
    assert zip_path.exists(), "AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip must exist in project root"
    assert zip_path.stat().st_size > 100_000
    assert zipfile.is_zipfile(str(zip_path))
    with zipfile.ZipFile(str(zip_path), "r") as zf:
        assert zf.testzip() is None, "ZIP archive has corrupted entries"
        names = zf.namelist()
        assert any(n.endswith("AI_Bao_Cao_Chuyen_Doi.exe") for n in names)
        assert any(n.endswith("AI_Bao_Cao_Chuyen_Doi_Standalone.html") for n in names)
        assert any(n.endswith("Chay_Phan_Mem_AI_Bao_Cao_Chuyen_Doi.bat") for n in names)
        assert any(n.endswith("HUONG_DAN_CHAY_THU_CHO_GVHD.txt") for n in names)
        assert any(n.endswith("ai_bao_cao_chuyen_doi.sqlite") for n in names)


def test_12_standalone_html_offline_pdf_extractor_and_no_binary_text_leak():
    """Ensures Standalone HTML uses pure-JS PDF extraction instead of naive fileObj.text()."""
    from pathlib import Path
    import os
    import shutil
    import subprocess
    import tempfile
    import json
    import pymupdf

    root_dir = Path(ROOT_DIR)
    standalone_html = root_dir / "dist" / "AI_Bao_Cao_Chuyen_Doi_Standalone.html"
    assert standalone_html.exists()
    html = standalone_html.read_text(encoding="utf-8")

    # Regression check: no naive fileObj.text() call for PDF uploads
    assert "fileObj.text()" not in html
    for required_symbol in (
        "extractTextFromUploadedFileJS",
        "DecompressionStream",
        "parseToUnicodeCMapJS",
        "tcvn3ToUnicodeJS",
        "vniToUnicodeJS",
        "fixUtf8MojibakeJS",
        "normalizeVietnameseUnicodeJS",
        "nerRelevanceFilter",
        "nerFontWarningBanner",
    ):
        assert required_symbol in html, f"Standalone HTML missing {required_symbol}"

    assert "التốt nghiệp" not in html
    assert "Độconsistent" not in html

    # If Node.js is available, run end-to-end verification of the offline pure-JS PDF extractor
    if shutil.which("node"):
        font_path = next(
            (p for p in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf") if os.path.exists(p)),
            None,
        )
        assert font_path is not None
        doc = pymupdf.open()
        p = doc.new_page()
        p.insert_font(fontname="F0", fontfile=font_path)
        p.insert_textbox(
            pymupdf.Rect(40, 40, 550, 780),
            "Báo cáo thường niên Công ty Cổ phần FPT năm 2024.\nChuyển đổi số AI Cloud ERP đạt 95% giao dịch số.",
            fontsize=11,
            fontname="F0",
        )
        pdf_bytes = doc.tobytes(deflate=True)
        doc.close()

        i1 = html.find("window.__STANDALONE_DATA__ = ")
        i2 = html.find("\n/**\n * Frontend Application Logic")
        assert i1 != -1 and i2 != -1
        harness = (
            "const fs = require('fs');\n"
            "global.window = { location: { protocol: 'file:' }, fetch: async () => { throw new Error('offline'); }, open: () => null };\n"
            "global.localStorage = { getItem: () => null, setItem: () => {} };\n"
            + html[i1:i2].replace("window.__STANDALONE_DATA__", "global.window.__STANDALONE_DATA__")
            + """
(async () => {
  const buf = fs.readFileSync(process.argv[2]);
  const fd = new FormData();
  fd.append('ticker', 'FPT');
  fd.append('company_name', 'Công ty Cổ phần FPT');
  fd.append('industry_id', 'CN');
  fd.append('fiscal_year', '2024');
  fd.append('file', new Blob([buf], { type: 'application/pdf' }), 'FPT_2024.pdf');
  const resp = await global.window.fetch('/api/analyze-upload', { method: 'POST', body: fd });
  const data = await resp.json();
  console.log(JSON.stringify({ mode: data.report_metadata.mode_used, warn: data.report_metadata.font_warning, texts: data.filtered_chunks_preview.map(c => c.text) }));
})();
"""
        )
        with tempfile.TemporaryDirectory() as td:
            pdf_p = Path(td) / "fpt.pdf"
            js_p = Path(td) / "run.js"
            pdf_p.write_bytes(pdf_bytes)
            js_p.write_text(harness, encoding="utf-8")
            res = subprocess.run(["node", str(js_p), str(pdf_p)], capture_output=True, text=True, encoding="utf-8", timeout=30)
            assert res.returncode == 0, f"Node standalone test failed: {res.stderr}"
            out_json = json.loads(res.stdout.strip().splitlines()[-1])
            joined = " ".join(out_json["texts"])
            assert "Công ty Cổ phần FPT" in joined
            assert "Chuyển đổi số AI Cloud ERP" in joined
            assert out_json["warn"] == ""
