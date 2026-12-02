/**
 * Frontend Application Logic for "AI BÁO CÁO CHUYỂN ĐỔI" (MP Transformation)
 * Connects to FastAPI/Starlette endpoints for 18-indicator DTI scoring, PhoBERT + NER inspection,
 * PDF quote verification modal, Expert HITL review, and Table 3.5 System Validation.
 */

const state = {
  schema: null,
  health: null,
  reportsSummary: [],
  currentReportId: null,
  currentReportDetail: null,
  validationMetrics: null,
  currentModalPageNo: 1,
  currentModalQuote: "",
};

const PILLAR_NAMES = {
  CX: "1. Trải nghiệm số cho khách hàng",
  ST: "2. Chiến lược chuyển đổi số",
  IN: "3. Hạ tầng và công nghệ số",
  OP: "4. Vận hành số hóa",
  CU: "5. Chuyển đổi số văn hóa doanh nghiệp",
  DA: "6. Dữ liệu và tài sản thông tin",
};

const STATUS_FLAG_LABELS = {
  VERIFIED: "Đủ minh chứng quy tắc",
  VERIFIED_ZERO: "Xác nhận mức 0",
  NEEDS_REVIEW: "Cần rà soát",
  NO_EVIDENCE: "Không có minh chứng",
  INSUFFICIENT_DATA: "Không đủ dữ liệu / Cần OCR",
  SCORE_MISMATCH: "Lệch luật thực thể",
  HALLUCINATION_RISK: "Cảnh báo trích dẫn",
  LOW_CONF: "Độ tin cậy thấp",
};

const EXPERT_REVIEW_STATUS_LABELS = {
  PENDING: "Chờ duyệt",
  AI_SUGGESTED: "AI gợi ý (Chờ duyệt)",
  ACCEPTED: "Chuyên gia đồng ý",
  MODIFIED: "Chuyên gia chỉnh sửa",
  REJECTED: "Chuyên gia bác bỏ",
  INDEPENDENT_GOLD: "Nhãn chuẩn đối sánh",
};

const EMPTY_UPLOAD_ERROR_MSG =
  "Bắt buộc phải tải lên tệp báo cáo (PDF/TXT) hoặc dán nội dung văn bản báo cáo. Hệ thống không tự tạo dữ liệu giả định.";

const OFFLINE_FALLBACK_WARNING_MSG =
  "Cảnh báo: Không kết nối được máy chủ Python Backend – đang chuyển sang chế độ Offline cục bộ.";

function isValidNum(val) {
  if (val === null || val === undefined || val === "" || typeof val === "boolean") {
    return false;
  }
  const n = Number(val);
  return Number.isFinite(n);
}

function fmtNum(val, digits = 4, fallback = "Chưa đủ dữ liệu") {
  if (!isValidNum(val)) return fallback;
  return Number(val).toFixed(digits);
}

function fmtPct(val, digits = 1, isRatio = false, fallback = "Chưa đủ dữ liệu") {
  if (!isValidNum(val)) return fallback;
  const n = isRatio ? Number(val) * 100 : Number(val);
  return `${n.toFixed(digits)}%`;
}

function showToast(message) {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4200);
}

window.showToast = showToast;

function notifyOfflineFallback(customMsg) {
  const msg = customMsg || OFFLINE_FALLBACK_WARNING_MSG;
  const banner = document.getElementById("apiOfflineWarningBanner");
  if (banner) {
    banner.textContent = msg;
    banner.classList.remove("hidden");
  }
  showToast(msg);
  applyStandaloneModeUI(true);
}

window.notifyOfflineFallback = notifyOfflineFallback;

function applyStandaloneModeUI(isStandalone) {
  const standaloneNotice =
    "Chế độ Standalone Offline: Chỉ chạy bộ phân tích cục bộ (cần khởi chạy Backend Python để gọi Ollama/OpenAI API)";
  const statusEl = document.getElementById("systemStatusText");
  const runtimeNoticeEl = document.getElementById("runtimeModeNotice");
  const uploadNoticeEl = document.getElementById("uploadModeNotice");

  if (isStandalone) {
    if (statusEl) {
      statusEl.textContent = "Chế độ Standalone Offline: Chỉ chạy bộ phân tích cục bộ";
    }
    if (runtimeNoticeEl) {
      runtimeNoticeEl.textContent = standaloneNotice;
    }
    if (uploadNoticeEl) {
      uploadNoticeEl.textContent = standaloneNotice;
    }
    document.getElementById("batchStandaloneNotice")?.classList.remove("hidden");
    ["aiModeSelector", "uploadMode"].forEach((selId) => {
      const sel = document.getElementById(selId);
      if (!sel) return;
      sel.value = "local_builtin";
      Array.from(sel.options).forEach((opt) => {
        if (opt.value === "local_ollama" || opt.value === "online") {
          opt.disabled = true;
          if (!opt.textContent.includes("(Chỉ khi có Backend Python)")) {
            opt.textContent = `${opt.textContent} (Chỉ khi có Backend Python)`;
          }
        }
      });
    });
  } else if (state.health) {
    const nlp = state.health.nlp_engine || {};
    const fw = state.health.framework || "starlette-asgi";
    const modelDesc =
      nlp.model_name ||
      "Rule-based Keyword + BM25 + Gazetteer NER (Chưa nạp checkpoint PhoBERT)";
    if (statusEl) {
      statusEl.textContent = `Backend Python (${fw}) — ${modelDesc}`;
    }
    if (runtimeNoticeEl) {
      runtimeNoticeEl.textContent = `Động cơ NLP hiện hành: ${modelDesc}`;
    }
    if (uploadNoticeEl) {
      uploadNoticeEl.textContent = `Động cơ NLP hiện hành: ${modelDesc}`;
    }
  }
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function fetchJson(url, options = {}) {
  const resp = await fetch(url, options);
  if (!resp.ok) {
    let errText = resp.statusText;
    try {
      const errData = await resp.json();
      errText = errData.detail || JSON.stringify(errData);
    } catch (_) {}
    throw new Error(errText);
  }
  return await resp.json();
}

