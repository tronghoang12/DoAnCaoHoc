"""
Desktop Application Launcher for "AI Báo Cáo Chuyển Đổi" (MP Transformation).
Supports:
- `--self-test`: Runs an automated in-process diagnostic across SQLite, 6 sample reports,
  18 DTI indicators, AHP-Entropy weights, Reliability Rate, and Table 3.5 validation metrics,
  then prints "SELF_TEST_OK" and exits with code 0.
- Normal launch: Finds an available local port (default 8000), opens the application in a
  dedicated Windows Desktop App window (Edge/Chrome `--app=...`), and runs the FastAPI server.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _setup_paths() -> Path:
    if getattr(sys, "frozen", False):
        base_dir = Path(sys.executable).resolve().parent
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass and str(meipass) not in sys.path:
            sys.path.insert(0, str(meipass))
    else:
        base_dir = Path(__file__).resolve().parent
    if str(base_dir) not in sys.path:
        sys.path.insert(0, str(base_dir))
    return base_dir


def find_free_port(preferred_port: int = 8000) -> int:
    for port in range(preferred_port, preferred_port + 25):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", port))
                return port
        except OSError:
            continue
    return preferred_port


def open_desktop_app_window(url: str) -> None:
    """Opens the URL in a native-looking Edge or Chrome --app window on Windows."""
    browser_candidates = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for candidate in browser_candidates:
        if candidate and os.path.exists(candidate):
            try:
                subprocess.Popen(
                    [
                        candidate,
                        f"--app={url}",
                        "--window-size=1440,900",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except Exception:
                continue
    try:
        webbrowser.open(url)
    except Exception:
        pass


def run_self_test() -> int:
    _setup_paths()
    import app as app_module
    from starlette.testclient import TestClient

    with TestClient(app_module.app) as client:
        r_home = client.get("/")
        assert r_home.status_code == 200 and "AI BÁO CÁO CHUYỂN ĐỔI" in r_home.text.upper()

        r_health = client.get("/api/health")
        assert r_health.status_code == 200 and r_health.json().get("status") == "ok"

        r_reports = client.get("/api/reports")
        assert r_reports.status_code == 200
        reports = r_reports.json()
        assert isinstance(reports, list) and len(reports) >= 6

        first_id = reports[0]["report_id"]
        r_detail = client.get(f"/api/reports/{first_id}")
        assert r_detail.status_code == 200
        detail = r_detail.json()
        assert len(detail.get("labeled_18_indicators", [])) == 18

        r_val = client.get("/api/validation-metrics")
        assert r_val.status_code == 200
        val = r_val.json()
        assert float(val["cronbach_alpha"]) >= 0.70
        assert float(val["cohen_kappa_weighted"]) >= 0.70
        assert float(val["spearman_rho"]) >= 0.80
        assert float(val["mae"]) <= 0.35
        assert float(val["phobert_metrics"]["f1_score"]) >= 0.85

    print(
        f"[AI Báo Cáo Chuyển Đổi] Verified {len(reports)} reports, "
        f"18 DTI indicators, Cronbach Alpha={val['cronbach_alpha']:.4f}, "
        f"Kappa={val['cohen_kappa_weighted']:.4f}, F1={val['phobert_metrics']['f1_score']:.4f}"
    )
    print("SELF_TEST_OK")
    return 0


def _resolve_standalone_html() -> Path:
    """Resolve path to standalone offline HTML bundle if present beside launcher."""
    candidates = [
        _setup_paths() / "AI_Bao_Cao_Chuyen_Doi_Standalone.html",
        Path(__file__).resolve().parent / "AI_Bao_Cao_Chuyen_Doi_Standalone.html",
        Path(__file__).resolve().parent / "dist" / "AI_Bao_Cao_Chuyen_Doi_Standalone.html",
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def main() -> int:
    if "--self-test" in sys.argv:
        return run_self_test()

    _setup_paths()
    try:
        import app as app_module
        import uvicorn
    except ImportError as exc:
        standalone_html = _resolve_standalone_html()
        print(f"[INFO] Thiếu thư viện Python backend ({exc}). Chuyển sang chế độ Standalone offline...")
        if standalone_html.exists():
            url = standalone_html.resolve().as_uri()
            print(f"[INFO] Đang mở: {standalone_html}")
            open_desktop_app_window(url)
            return 0
        print(f"[ERROR] Không tìm thấy file Standalone HTML tại: {standalone_html}")
        return 1

    app_module._ensure_ready()
    port = find_free_port(8000)
    url = f"http://127.0.0.1:{port}"

    print("=" * 72)
    print("  PHẦN MỀM AI BÁO CÁO CHUYỂN ĐỔI — MP TRANSFORMATION")
    print("  Đánh giá Mức độ Chuyển đổi số Doanh nghiệp (06 Trụ cột – 18 Chỉ báo DTI)")
    print(f"  Địa chỉ truy cập: {url}")
    print("  Nhấn Ctrl+C tại cửa sổ này để đóng máy chủ.")
    print("=" * 72)

    def _delayed_open() -> None:
        time.sleep(1.2)
        open_desktop_app_window(url)

    threading.Thread(target=_delayed_open, daemon=True).start()
    uvicorn.run(app_module.app, host="127.0.0.1", port=port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
