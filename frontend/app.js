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

async function initApp() {
  bindEvents();
  const isStandalone = Boolean(
    window.__STANDALONE_MODE__ === true || window.location.protocol === "file:"
  );
  if (isStandalone) {
    applyStandaloneModeUI(true);
  }

  try {
    const [health, schema, reports, validation] = await Promise.all([
      fetchJson("/api/health").catch(() => null),
      fetchJson("/api/schema"),
      fetchJson("/api/reports"),
      fetchJson("/api/validation-metrics"),
    ]);
    state.health = health;
    state.schema = schema;
    state.reportsSummary = reports || [];
    state.validationMetrics = validation;

    applyStandaloneModeUI(
      Boolean(window.__STANDALONE_MODE__ === true || window.location.protocol === "file:")
    );

    renderReportSelector();
    renderRubricAndWeightsTab();
    renderValidationMetricsTab();

    if (state.reportsSummary.length > 0) {
      await loadReportDetail(state.reportsSummary[0].report_id);
    }
  } catch (err) {
    console.error("Failed to initialize app:", err);
    showToast("Lỗi tải dữ liệu khởi tạo: " + err.message);
  }
}

function bindEvents() {
  // Tab switching
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      const target = document.getElementById(btn.dataset.tab);
      if (target) target.classList.add("active");
    });
  });

  // Report selector
  const selector = document.getElementById("reportSelector");
  if (selector) {
    selector.addEventListener("change", (e) => {
      loadReportDetail(e.target.value);
    });
  }

  // Re-analyze current report
  const btnReanalyze = document.getElementById("btnReanalyzeCurrent");
  if (btnReanalyze) {
    btnReanalyze.addEventListener("click", async () => {
      if (!state.currentReportId) return;
      const mode = document.getElementById("aiModeSelector")?.value || "local_builtin";
      try {
        showToast(`Đang phân tích lại báo cáo ${state.currentReportId} (chế độ: ${mode})...`);
        const updated = await fetchJson(
          `/api/analyze-sample/${encodeURIComponent(state.currentReportId)}?mode=${encodeURIComponent(mode)}`,
          { method: "POST" }
        );
        state.currentReportDetail = updated;
        await refreshGlobalSummariesAndValidation();
        renderCurrentReportAllViews();
        showToast("Đã chạy lại pipeline phân tích 18 nhãn DTI (bảo toàn kết quả chuyên gia đã duyệt)!");
      } catch (err) {
        showToast("Cảnh báo lỗi khi phân tích lại báo cáo: " + err.message);
      }
    });
  }

  // Download original/report PDF
  const btnPdf = document.getElementById("btnDownloadSamplePdf");
  if (btnPdf) {
    btnPdf.addEventListener("click", async () => {
      if (!state.currentReportId) return;
      const rid = state.currentReportId;
      const origText = btnPdf.textContent;
      try {
        btnPdf.disabled = true;
        btnPdf.textContent = "Đang tải PDF...";
        const resp = await fetch(`/api/reports/${encodeURIComponent(rid)}/pdf`);
        if (!resp.ok) {
          let errDetail = `HTTP ${resp.status}`;
          try {
            const errJson = await resp.json();
            if (errJson && errJson.detail) errDetail = errJson.detail;
          } catch (_) {}
          throw new Error(errDetail);
        }
        const blob = await resp.blob();
        const disp = resp.headers.get("content-disposition") || "";
        const meta = state.currentReportDetail?.report_metadata || {};
        let dlName =
          meta.has_original_pdf && meta.source_filename
            ? String(meta.source_filename)
            : `${rid}.pdf`;
        const utf8M = disp.match(/filename\*\s*=\s*UTF-8''([^;\r\n]+)/i);
        const asciiM =
          disp.match(/filename\s*=\s*"([^"]+)"/i) ||
          disp.match(/filename\s*=\s*([^;\r\n]+)/i);
        if (utf8M && utf8M[1]) {
          try {
            dlName = decodeURIComponent(utf8M[1].trim());
          } catch (_) {}
        } else if (asciiM && asciiM[1]) {
          dlName = asciiM[1].trim().replace(/^"|"$/g, "");
        }
        const blobUrl = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = blobUrl;
        a.download = dlName;
        document.body.appendChild(a);
        a.click();
        setTimeout(() => {
          document.body.removeChild(a);
          URL.revokeObjectURL(blobUrl);
        }, 1000);
        showToast(`Đã tải xuống tệp báo cáo: ${dlName}`);
      } catch (err) {
        showToast(`Không thể tải PDF báo cáo (${rid}): ${err.message}`);
      } finally {
        btnPdf.disabled = false;
        btnPdf.textContent = origText;
      }
    });
  }

  // Export JSON, CSV & Validation PDF Report
  document.getElementById("btnExportJson")?.addEventListener("click", () => {
    if (!state.currentReportId) return;
    window.open(`/api/export/${encodeURIComponent(state.currentReportId)}/json`, "_blank");
  });
  document.getElementById("btnExportCsv")?.addEventListener("click", () => {
    if (!state.currentReportId) return;
    window.open(`/api/export/${encodeURIComponent(state.currentReportId)}/csv`, "_blank");
  });
  ["btnExportValidationPdf", "btnExportValidationPdfTab2"].forEach((btnId) => {
    document.getElementById(btnId)?.addEventListener("click", async () => {
      try {
        const resp = await fetch("/api/export/validation-report/pdf");
        if (!resp.ok) {
          let errMsg = "Tính năng xuất PDF kiểm định cần Backend Python.";
          try {
            const j = await resp.json();
            if (j && j.detail) errMsg = j.detail;
          } catch (_) {}
          throw new Error(errMsg);
        }
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "Bao_Cao_Kiem_Dinh_He_Thong_DTI.pdf";
        document.body.appendChild(a);
        a.click();
        setTimeout(() => {
          document.body.removeChild(a);
          URL.revokeObjectURL(url);
        }, 1000);
        showToast("Đã tải xuống PDF Báo cáo Kiểm định Hệ thống!");
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  // Table filters
  document.getElementById("filterPillar")?.addEventListener("change", renderIndicatorsTable);
  document.getElementById("filterStatus")?.addEventListener("change", renderIndicatorsTable);

  // Batch save expert reviews
  document.getElementById("btnSaveAllReviews")?.addEventListener("click", saveAllExpertReviews);

  // NER search & relevance filter
  document.getElementById("nerSearchInput")?.addEventListener("input", renderNerInspectorTab);
  document.getElementById("nerRelevanceFilter")?.addEventListener("change", renderNerInspectorTab);

  // Page Viewer Modal close & navigation
  document.getElementById("btnClosePageModal")?.addEventListener("click", closePageModal);
  document.getElementById("btnClosePageModalBottom")?.addEventListener("click", closePageModal);
  document.getElementById("btnPrevPage")?.addEventListener("click", () => {
    if (state.currentModalPageNo > 1) {
      openPageModal(state.currentModalPageNo - 1, state.currentModalQuote, null);
    }
  });
  document.getElementById("btnNextPage")?.addEventListener("click", () => {
    const totalPages = (state.currentReportDetail?.pages || []).length;
    if (state.currentModalPageNo < totalPages) {
      openPageModal(state.currentModalPageNo + 1, state.currentModalQuote, null);
    }
  });

  // Upload Report Modal
  const uploadModal = document.getElementById("uploadReportModal");
  document.getElementById("btnOpenUploadModal")?.addEventListener("click", () => {
    uploadModal?.classList.remove("hidden");
  });
  document.getElementById("btnCloseUploadModal")?.addEventListener("click", () => {
    uploadModal?.classList.add("hidden");
  });
  document.getElementById("btnCancelUploadModal")?.addEventListener("click", () => {
    uploadModal?.classList.add("hidden");
  });

  const uploadForm = document.getElementById("uploadReportForm");
  if (uploadForm) {
    uploadForm.addEventListener("submit", handleUploadSubmit);
  }

  // Batch Upload Modal
  const batchModal = document.getElementById("batchAnalyzeModal");
  document.getElementById("btnOpenBatchModal")?.addEventListener("click", () => {
    batchModal?.classList.remove("hidden");
  });
  document.getElementById("btnCloseBatchModal")?.addEventListener("click", () => {
    batchModal?.classList.add("hidden");
  });
  document.getElementById("btnCancelBatchModal")?.addEventListener("click", () => {
    batchModal?.classList.add("hidden");
  });
  document.getElementById("batchAnalyzeForm")?.addEventListener("submit", handleBatchSubmit);
}

function renderReportSelector() {
  const selector = document.getElementById("reportSelector");
  if (!selector) return;
  selector.innerHTML = "";
  state.reportsSummary.forEach((r) => {
    const opt = document.createElement("option");
    opt.value = r.report_id;
    const dtiStr = isValidNum(r.dti_ar_score) ? Number(r.dti_ar_score).toFixed(1) : "Chưa đủ DL";
    const relStr = isValidNum(r.reliability_rate) ? `${Number(r.reliability_rate).toFixed(1)}%` : "Chưa đo";
    opt.textContent = `[${r.industry_id}] ${r.ticker} (${r.fiscal_year}) — ${r.company_name} | DTI: ${dtiStr} | R: ${relStr}`;
    if (r.report_id === state.currentReportId) {
      opt.selected = true;
    }
    selector.appendChild(opt);
  });
}

async function loadReportDetail(reportId) {
  if (!reportId) return;
  state.currentReportId = reportId;
  const selector = document.getElementById("reportSelector");
  if (selector && selector.value !== reportId) {
    selector.value = reportId;
  }
  try {
    const detail = await fetchJson(`/api/reports/${encodeURIComponent(reportId)}`);
    state.currentReportDetail = detail;
    renderCurrentReportAllViews();
  } catch (err) {
    showToast("Không thể tải chi tiết báo cáo: " + err.message);
  }
}

async function refreshGlobalSummariesAndValidation() {
  const [reports, validation, schema] = await Promise.all([
    fetchJson("/api/reports"),
    fetchJson("/api/validation-metrics"),
    fetchJson("/api/schema"),
  ]);
  state.reportsSummary = reports || [];
  state.validationMetrics = validation;
  state.schema = schema;
  renderReportSelector();
  renderValidationMetricsTab();
  renderRubricAndWeightsTab();
}

function renderCurrentReportAllViews() {
  const d = state.currentReportDetail;
  if (!d) return;

  const meta = d.report_metadata || {};
  const overall = d.overall_evaluation || {};
  const indicators = d.labeled_18_indicators || [];

  // Meta banner
  document.getElementById("metaTicker").textContent = meta.ticker || d.ticker || "DN";
  document.getElementById("metaCompanyName").textContent = meta.company_name || d.company_name || "";
  document.getElementById("metaIndustry").textContent =
    `${meta.industry_id || d.industry_id} — ${meta.industry_name || d.industry_name || ""}`;
  document.getElementById("metaYear").textContent = `Năm ${meta.fiscal_year || d.fiscal_year || 2024}`;
  document.getElementById("metaPages").textContent = meta.total_pages ?? (d.pages || []).length ?? 0;
  document.getElementById("metaChunks").textContent = meta.total_chunks ?? 0;
  document.getElementById("metaRelevantChunks").textContent = meta.relevant_chunks_count ?? 0;

  const btnPdfEl = document.getElementById("btnDownloadSamplePdf");
  if (btnPdfEl) {
    if (meta.has_original_pdf && meta.source_filename) {
      btnPdfEl.title = `Tải đúng tệp PDF gốc đã tải lên: ${meta.source_filename}`;
    } else if (meta.source_filename) {
      btnPdfEl.title = `Tải bản PDF tạo từ tệp đã tải lên: ${meta.source_filename}`;
    } else {
      btnPdfEl.title = "Tải tệp PDF báo cáo thường niên của doanh nghiệp đang chọn";
    }
  }

  // 4 KPI Cards (strictly distinguish 0 from null/undefined)
  const rawDti =
    overall.dti_ar_score_100 !== undefined ? overall.dti_ar_score_100 : d.dti_ar_score;
  const rawDtiFinal =
    overall.dti_ar_score_final !== undefined ? overall.dti_ar_score_final : d.dti_ar_score_final;
  const rawRelRate =
    overall.report_reliability_rate_percent !== undefined
      ? overall.report_reliability_rate_percent
      : d.reliability_rate;
  const rawFaithRate =
    overall.faithfulness_quote_rate_percent !== undefined
      ? overall.faithfulness_quote_rate_percent
      : d.faithfulness_rate;
  const verifiedCnt =
    overall.verified_fields_count ??
    overall.verified_count ??
    indicators.filter((x) => x.status_flag === "VERIFIED" || x.status_flag === "VERIFIED_ZERO").length;
  const reviewList = overall.fields_requiring_review || [];

  document.getElementById("kpiDtiScore").textContent = fmtNum(rawDti, 2, "Chưa đủ dữ liệu");
  document.getElementById("kpiMaturityLevel").textContent =
    overall.maturity_level || d.maturity_level || "Chưa đủ dữ liệu";
  document.getElementById("kpiFinalScoreSub").textContent = isValidNum(rawDtiFinal)
    ? `Điểm sau xác nhận: ${Number(rawDtiFinal).toFixed(2)} / 100`
    : "Điểm sau xác nhận: Chờ chuyên gia duyệt";

  document.getElementById("kpiReliabilityRate").textContent = fmtNum(rawRelRate, 2, "0.00");
  document.getElementById("kpiReliabilityGrade").textContent =
    overall.reliability_grade || d.reliability_grade || "Chưa đánh giá";

  document.getElementById("kpiFaithfulnessRate").textContent = fmtNum(
    rawFaithRate,
    1,
    "Chưa đủ dữ liệu"
  );
  document.getElementById("kpiVerifiedCount").textContent = isValidNum(verifiedCnt)
    ? String(Number(verifiedCnt))
    : "0";

  const revBadge = document.getElementById("kpiReviewNeededBadge");
  if (revBadge) {
    revBadge.textContent =
      reviewList.length > 0
        ? `Cần rà soát: ${reviewList.join(", ")}`
        : "0 nhãn cảnh báo (Đạt chuẩn)";
    revBadge.className = reviewList.length > 0 ? "badge badge-warning" : "badge badge-success";
  }

  renderPillarChart(overall, indicators);
  renderIndustryComparisonChart();
  renderCompanyTimeline(meta.ticker || d.ticker);
  renderIndicatorsTable();
  renderFieldReliabilityChart(indicators);
  renderNerInspectorTab();
}

function renderPillarChart(overall, indicators) {
  const container = document.getElementById("pillarChartContainer");
  if (!container) return;
  container.innerHTML = "";

  const pillarScores = overall.pillar_scores || {};
  const pillarOrder = ["CX", "ST", "IN", "OP", "CU", "DA"];

  pillarOrder.forEach((pCode) => {
    let score100 = null;
    let score3 = null;
    const pEntry = pillarScores[pCode];
    if (typeof pEntry === "number" && isValidNum(pEntry)) {
      score100 = pEntry <= 3.0 ? (pEntry / 3.0) * 100 : pEntry;
      score3 = (score100 / 100) * 3.0;
    } else if (pEntry && typeof pEntry === "object") {
      const s100Cand = pEntry.score_100 ?? pEntry.score_pct;
      const s3Cand = pEntry.score_3 ?? pEntry.score_0_3 ?? pEntry.avg_score;
      if (isValidNum(s100Cand)) {
        score100 = Number(s100Cand);
        score3 = isValidNum(s3Cand) ? Number(s3Cand) : (score100 / 100) * 3.0;
      } else if (isValidNum(s3Cand)) {
        score3 = Number(s3Cand);
        score100 = (score3 / 3.0) * 100;
      }
    } else {
      const sub = indicators.filter(
        (x) => x.pillar_code === pCode && isValidNum(x.score_suggested ?? x.ai_score)
      );
      if (sub.length > 0) {
        score3 =
          sub.reduce((acc, x) => acc + Number(x.score_suggested ?? x.ai_score), 0) / sub.length;
        score100 = (score3 / 3.0) * 100;
      }
    }

    const row = document.createElement("div");
    row.className = "pillar-bar-row";
    const rightText = isValidNum(score100)
      ? `<strong>${Number(score100).toFixed(1)}</strong> / 100 (${Number(score3).toFixed(2)} / 3.0)`
      : `<span>Chưa đủ dữ liệu</span>`;
    const fillPct = isValidNum(score100) ? Math.min(100, Math.max(0, Number(score100))) : 0;
    row.innerHTML = `
      <div class="pillar-bar-top">
        <span><strong>${pCode}</strong> — ${escapeHtml(PILLAR_NAMES[pCode] || pCode)}</span>
        <span>${rightText}</span>
      </div>
      <div class="pillar-track">
        <div class="pillar-fill" style="width: ${fillPct}%"></div>
      </div>
    `;
    container.appendChild(row);
  });
}

function renderIndustryComparisonChart() {
  const container = document.getElementById("industryComparisonContainer");
  if (!container) return;
  container.innerHTML = "";

  state.reportsSummary.forEach((r) => {
    const isCurrent = r.report_id === state.currentReportId;
    const hasScore = isValidNum(r.dti_ar_score);
    const score = hasScore ? Number(r.dti_ar_score) : 0;
    const relStr = isValidNum(r.reliability_rate) ? `${Number(r.reliability_rate).toFixed(1)}%` : "Chưa đo";
    const dtiStr = hasScore ? score.toFixed(1) : "Chưa đủ dữ liệu";
    const row = document.createElement("div");
    row.className = "pillar-bar-row";
    row.style.cursor = "pointer";
    row.onclick = () => loadReportDetail(r.report_id);
    row.innerHTML = `
      <div class="pillar-bar-top">
        <span>
          <span class="badge ${isCurrent ? "badge-maturity" : "badge-info"}">${escapeHtml(r.industry_id)}</span>
          <strong>${escapeHtml(r.ticker)} (${r.fiscal_year})</strong> — ${escapeHtml(r.company_name)}
        </span>
        <span>DTI: <strong>${dtiStr}</strong> | R: <strong>${relStr}</strong></span>
      </div>
      <div class="pillar-track">
        <div class="pillar-fill ${isCurrent ? "" : "pillar-fill-secondary"}" style="width: ${Math.min(100, Math.max(0, score))}%"></div>
      </div>
    `;
    container.appendChild(row);
  });
}

function renderEntityChipsHtml(entitiesDict) {
  if (!entitiesDict || typeof entitiesDict !== "object") return "";
  const categories = ["TECH_SYS", "METRIC_NUM", "ORG_ROLE", "PLAN_KW"];
  const chips = [];
  categories.forEach((cat) => {
    const arr = entitiesDict[cat] || [];
    arr.slice(0, 5).forEach((val) => {
      chips.push(`<span class="ner-chip ner-${cat}" title="Thực thể ${cat}">[${cat}] ${escapeHtml(val)}</span>`);
    });
  });
  if (chips.length === 0) return "";
  return `<div class="ner-tags-wrap">${chips.join("")}</div>`;
}

function getStatusBadgeClass(flag) {
  if (flag === "VERIFIED" || flag === "VERIFIED_ZERO") return "badge-success";
  if (flag === "NO_EVIDENCE") return "badge-info";
  if (flag === "HALLUCINATION_RISK" || flag === "INSUFFICIENT_DATA") return "badge-danger";
  return "badge-warning";
}

function getExpertStatusBadgeClass(status) {
  if (status === "ACCEPTED" || status === "INDEPENDENT_GOLD") return "badge-success";
  if (status === "MODIFIED") return "badge-info";
  if (status === "REJECTED") return "badge-danger";
  return "badge-warning";
}

function renderIndicatorsTable() {
  const tbody = document.getElementById("indicatorsTableBody");
  if (!tbody || !state.currentReportDetail) return;

  const filterPillar = document.getElementById("filterPillar")?.value || "ALL";
  const filterStatus = document.getElementById("filterStatus")?.value || "ALL";
  const indicators = state.currentReportDetail.labeled_18_indicators || [];

  const filtered = indicators.filter((item) => {
    if (filterPillar !== "ALL" && item.pillar_code !== filterPillar) return false;
    if (filterStatus !== "ALL" && item.status_flag !== filterStatus) return false;
    return true;
  });

  tbody.innerHTML = "";
  filtered.forEach((item) => {
    const fc = item.field_code;
    const rawScoreAi = item.score_suggested !== undefined ? item.score_suggested : item.ai_score;
    const hasScoreAi = isValidNum(rawScoreAi);
    const scoreAi = hasScoreAi ? Number(rawScoreAi) : null;

    const rawExpertScore = item.expert_score !== undefined ? item.expert_score : item.score_final;
    const expertStatus = item.expert_review_status || "PENDING";
    const isReviewedByExpert =
      expertStatus === "ACCEPTED" ||
      expertStatus === "MODIFIED" ||
      expertStatus === "REJECTED" ||
      expertStatus === "INDEPENDENT_GOLD";
    const selectScoreVal =
      isReviewedByExpert && isValidNum(rawExpertScore)
        ? Number(rawExpertScore)
        : hasScoreAi
          ? scoreAi
          : 0;

    const wComb = isValidNum(item.weight_combined) ? Number(item.weight_combined) : 1 / 18;
    const wAhp = isValidNum(item.weight_ahp) ? Number(item.weight_ahp) : 1 / 18;
    const wEnt = isValidNum(item.weight_entropy) ? Number(item.weight_entropy) : 1 / 18;

    const relScorePct = isValidNum(item.field_reliability_score)
      ? Number(item.field_reliability_score) * 100
      : 0.0;
    const rb = item.reliability_breakdown || {};
    const vQuoteStr = fmtPct(rb.quote_match_score, 0, true, "Chưa đo");
    const vRuleStr = fmtPct(rb.rubric_entity_consistency, 0, true, "Chưa đo");
    const vNlpStr = fmtPct(rb.nlp_retrieval_confidence, 0, true, "Chưa đo");
    const vPdfStr = fmtPct(rb.pdf_page_quality, 0, true, "Chưa đo");

    const quote = item.evidence_quote || "";
    const pageNo = item.page_no;
    const statusFlag = item.status_flag || "NO_EVIDENCE";
    const statusFlagLabel = STATUS_FLAG_LABELS[statusFlag] || statusFlag;
    const expertStatusLabel = EXPERT_REVIEW_STATUS_LABELS[expertStatus] || expertStatus;

    const reviewerName = item.reviewer_name || item.reviewed_by || "";
    const reviewedAt = item.reviewed_at || "";
    const reviewVersion = item.review_version;

    const aiBadgeHtml = hasScoreAi
      ? `<span class="score-badge score-${scoreAi}">Mức ${scoreAi} / 3</span>`
      : `<span class="badge badge-danger">Chưa đủ dữ liệu</span>`;

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>
        <span class="code-pill">${escapeHtml(fc)}</span>
        <span class="pillar-mini-tag">Trụ cột ${escapeHtml(item.pillar_code)}</span>
      </td>
      <td>
        <strong>${escapeHtml(item.field_name)}</strong>
        <div class="rationale-text">${escapeHtml(item.pillar_name || PILLAR_NAMES[item.pillar_code] || "")}</div>
      </td>
      <td>
        ${aiBadgeHtml}
        <div class="rationale-text" style="margin-top:4px;">${escapeHtml(item.maturity_label || "")}</div>
      </td>
      <td>
        <strong>${(wComb * 100).toFixed(2)}%</strong>
        <div class="rationale-text">
          AHP: ${(wAhp * 100).toFixed(1)}%<br/>
          Ent: ${(wEnt * 100).toFixed(1)}%
        </div>
      </td>
      <td>
        <div class="quote-text-box ${quote ? "" : "quote-empty"}">
          ${
            quote
              ? `&ldquo;${escapeHtml(quote)}&rdquo;`
              : statusFlag === "INSUFFICIENT_DATA"
                ? "Tài liệu trống hoặc chưa trích xuất được văn bản (Cần OCR / Rà soát thủ công)."
                : "Không phát hiện bằng chứng đề cập trong Báo cáo thường niên (Gán Mức 0 - NO_EVIDENCE)."
          }
        </div>
        ${item.rationale ? `<div class="rationale-text"><strong>Lập luận AI:</strong> ${escapeHtml(item.rationale)}</div>` : ""}
        ${renderEntityChipsHtml(item.detected_entities)}
      </td>
      <td>
        ${
          pageNo
            ? `<button type="button" class="btn-page-link" data-page="${pageNo}" data-field="${escapeHtml(fc)}">
                 Trang ${pageNo}
               </button>
               <div class="rationale-text" style="margin-top:4px;">${escapeHtml(item.chunk_id || "")}</div>`
            : `<span class="badge badge-info">N/A</span>`
        }
      </td>
      <td>
        <div class="rel-cell-box">
          <div class="rel-top-line">
            <span><strong>${relScorePct.toFixed(1)}%</strong></span>
            <span class="badge ${getStatusBadgeClass(statusFlag)}" title="${escapeHtml(statusFlagLabel)}">${escapeHtml(statusFlag)}</span>
          </div>
          <div class="rationale-text" style="margin-bottom:4px;">
            Kiểm chứng tự động: <strong>${escapeHtml(statusFlagLabel)}</strong>
          </div>
          <div class="pillar-track" style="height:8px;">
            <div class="pillar-fill" style="width:${Math.min(100, Math.max(0, relScorePct))}%;"></div>
          </div>
          <div class="rel-mini-bars">
            V_quote: <strong>${vQuoteStr}</strong> |
            V_rule: <strong>${vRuleStr}</strong><br/>
            V_nlp: <strong>${vNlpStr}</strong> |
            V_pdf: <strong>${vPdfStr}</strong>
          </div>
        </div>
      </td>
      <td>
        <div class="review-cell-controls">
          <div class="review-row-inline">
            <select class="form-select form-select-sm expert-score-select" data-field="${escapeHtml(fc)}">
              <option value="0" ${selectScoreVal === 0 ? "selected" : ""}>0 - Chưa đề cập</option>
              <option value="1" ${selectScoreVal === 1 ? "selected" : ""}>1 - Kế hoạch</option>
              <option value="2" ${selectScoreVal === 2 ? "selected" : ""}>2 - Triển khai</option>
              <option value="3" ${selectScoreVal === 3 ? "selected" : ""}>3 - Hiệu quả + Số liệu</option>
            </select>
            <button type="button" class="btn btn-primary btn-sm btn-save-single-review" data-field="${escapeHtml(fc)}">
              Lưu
            </button>
          </div>
          <div style="margin-top:4px;">
            <span class="badge ${getExpertStatusBadgeClass(expertStatus)}">${escapeHtml(expertStatus)}</span>
            <div class="rationale-text" style="margin-top:2px;">
              Chuyên gia: <strong>${escapeHtml(expertStatusLabel)}</strong>
              ${isReviewedByExpert && isValidNum(rawExpertScore) ? ` (Điểm: ${Number(rawExpertScore)}/3)` : " (Chưa chấm)"}
            </div>
            ${
              reviewerName || reviewedAt || reviewVersion
                ? `<div class="rationale-text" style="font-size:11px; color:#64748b;">
                     ${reviewerName ? `Người duyệt: ${escapeHtml(reviewerName)}` : ""}
                     ${reviewVersion ? ` | v${escapeHtml(reviewVersion)}` : ""}
                     ${reviewedAt ? `<br/>Lúc: ${escapeHtml(reviewedAt)}` : ""}
                   </div>`
                : ""
            }
          </div>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  });

  // Bind Page Viewer buttons
  tbody.querySelectorAll(".btn-page-link").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pageNo = Number(btn.dataset.page);
      const fc = btn.dataset.field;
      const ind = indicators.find((x) => x.field_code === fc);
      openPageModal(pageNo, ind?.evidence_quote || "", ind);
    });
  });

  // Bind single row review save buttons
  tbody.querySelectorAll(".btn-save-single-review").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const fc = btn.dataset.field;
      const sel = tbody.querySelector(`.expert-score-select[data-field="${fc}"]`);
      if (!sel) return;
      const newScore = Number(sel.value);
      const ind = indicators.find((x) => x.field_code === fc);
      const aiSc = isValidNum(ind?.score_suggested ?? ind?.ai_score)
        ? Number(ind?.score_suggested ?? ind?.ai_score)
        : 0;
      const action = newScore === aiSc ? "accept" : "modify";
      await submitExpertReviews([
        {
          field_code: fc,
          score_final: newScore,
          action,
          comment: "Chuyên gia xác nhận trên giao diện web",
        },
      ]);
    });
  });
}

async function saveAllExpertReviews() {
  const selects = document.querySelectorAll(".expert-score-select");
  const indicators = state.currentReportDetail?.labeled_18_indicators || [];
  const reviews = [];
  selects.forEach((sel) => {
    const fc = sel.dataset.field;
    const newScore = Number(sel.value);
    const ind = indicators.find((x) => x.field_code === fc);
    const aiSc = isValidNum(ind?.score_suggested ?? ind?.ai_score)
      ? Number(ind?.score_suggested ?? ind?.ai_score)
      : 0;
    const action = newScore === aiSc ? "accept" : "modify";
    reviews.push({
      field_code: fc,
      score_final: newScore,
      action,
      comment: "Xác nhận đồng loạt 18 nhãn DTI",
    });
  });
  await submitExpertReviews(reviews);
}

async function submitExpertReviews(reviews) {
  if (!state.currentReportId || !reviews.length) return;
  const reviewerName =
    (document.getElementById("reviewerNameInput")?.value || "").trim() ||
    "Chuyên gia đánh giá";
  try {
    const updated = await fetchJson(
      `/api/reports/${encodeURIComponent(state.currentReportId)}/review`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          reviewer_name: reviewerName,
          reviews,
        }),
      }
    );
    state.currentReportDetail = updated;
    await refreshGlobalSummariesAndValidation();
    renderCurrentReportAllViews();
    showToast(`Đã lưu xác nhận của "${reviewerName}" và cập nhật trọng số Entropy & kiểm định Bảng 3.5!`);
  } catch (err) {
    showToast("Lỗi lưu đánh giá chuyên gia: " + err.message);
  }
}

function openPageModal(pageNo, quoteText, indicatorItem) {
  const modal = document.getElementById("pageViewerModal");
  if (!modal || !state.currentReportDetail) return;

  const pages = state.currentReportDetail.pages || [];
  const pageObj = pages.find((p) => Number(p.page_no) === Number(pageNo)) || pages[0];
  if (!pageObj) {
    showToast("Không tìm thấy dữ liệu trang PDF.");
    return;
  }

  state.currentModalPageNo = Number(pageObj.page_no);
  state.currentModalQuote = quoteText || "";

  document.getElementById("modalPageTitle").textContent =
    `Đối chiếu Văn bản Trang PDF Gốc — Trang ${pageObj.page_no} / ${pages.length}`;
  document.getElementById("modalPageSubtitle").textContent = indicatorItem
    ? `Chỉ báo ${indicatorItem.field_code}: ${indicatorItem.field_name}`
    : `${state.currentReportDetail.company_name} (${state.currentReportDetail.fiscal_year})`;

  document.getElementById("modalQuoteText").textContent =
    quoteText || "(Đang xem toàn văn trang PDF)";
  document.getElementById("modalEntitiesRow").innerHTML = indicatorItem
    ? renderEntityChipsHtml(indicatorItem.detected_entities)
    : "";
  document.getElementById("modalPdfSectionTitle").textContent =
    `Trang ${pageObj.page_no} — ${pageObj.section_title || "Báo cáo thường niên"}`;
  document.getElementById("modalPageIndicator").textContent =
    `Trang ${pageObj.page_no} / ${pages.length}`;

  const rawPageText = pageObj.clean_text || pageObj.raw_text || "";
  const pageTextEl = document.getElementById("modalPdfPageText");
  const matchBadge = document.getElementById("modalQuoteMatchBadge");

  if (quoteText && rawPageText.includes(quoteText)) {
    const idx = rawPageText.indexOf(quoteText);
    const before = escapeHtml(rawPageText.slice(0, idx));
    const mid = escapeHtml(quoteText);
    const after = escapeHtml(rawPageText.slice(idx + quoteText.length));
    pageTextEl.innerHTML = `${before}<mark class="highlight-quote">${mid}</mark>${after}`;
    matchBadge.textContent = "Khớp nguyên văn 100% (Substring Verified)";
    matchBadge.className = "badge badge-success";
  } else if (quoteText) {
    const snippet = quoteText.slice(0, 45).trim();
    const idx = snippet ? rawPageText.indexOf(snippet) : -1;
    if (idx >= 0) {
      const endIdx = Math.min(rawPageText.length, idx + quoteText.length);
      const before = escapeHtml(rawPageText.slice(0, idx));
      const mid = escapeHtml(rawPageText.slice(idx, endIdx));
      const after = escapeHtml(rawPageText.slice(endIdx));
      pageTextEl.innerHTML = `${before}<mark class="highlight-quote">${mid}</mark>${after}`;
      matchBadge.textContent = "Khớp câu dẫn chứng trên trang";
      matchBadge.className = "badge badge-success";
    } else {
      pageTextEl.textContent = rawPageText;
      matchBadge.textContent = "Xem trang PDF";
      matchBadge.className = "badge badge-info";
    }
  } else {
    pageTextEl.textContent = rawPageText;
    matchBadge.textContent = "Văn bản gốc PDF";
    matchBadge.className = "badge badge-info";
  }

  modal.classList.remove("hidden");
}

function closePageModal() {
  document.getElementById("pageViewerModal")?.classList.add("hidden");
}

function renderFieldReliabilityChart(indicators) {
  const container = document.getElementById("fieldReliabilityChart");
  if (!container) return;
  container.innerHTML = "";

  indicators.forEach((item) => {
    const relPct = isValidNum(item.field_reliability_score)
      ? Number(item.field_reliability_score) * 100
      : 0.0;
    const rb = item.reliability_breakdown || {};
    const statusFlag = item.status_flag || "NO_EVIDENCE";
    const div = document.createElement("div");
    div.className = "field-rel-item";
    div.innerHTML = `
      <div class="pillar-bar-top">
        <span><strong>${escapeHtml(item.field_code)}</strong> — ${escapeHtml(item.field_name)}</span>
        <span class="badge ${getStatusBadgeClass(statusFlag)}">${relPct.toFixed(1)}% (${escapeHtml(statusFlag)})</span>
      </div>
      <div class="pillar-track" style="margin:6px 0;">
        <div class="pillar-fill" style="width:${Math.min(100, Math.max(0, relPct))}%;"></div>
      </div>
      <div style="font-size:11.5px; color:#475569; display:flex; justify-content:space-between;">
        <span>V_quote: ${fmtPct(rb.quote_match_score, 0, true, "Chưa đo")}</span>
        <span>V_rule: ${fmtPct(rb.rubric_entity_consistency, 0, true, "Chưa đo")}</span>
        <span>V_nlp: ${fmtPct(rb.nlp_retrieval_confidence, 0, true, "Chưa đo")}</span>
        <span>V_pdf: ${fmtPct(rb.pdf_page_quality, 0, true, "Chưa đo")}</span>
      </div>
    `;
    container.appendChild(div);
  });
}

function renderValidationMetricsTab() {
  const v = state.validationMetrics;
  if (!v) return;

  const tbody = document.getElementById("validationTable35Body");
  if (tbody) {
    const pb = v.phobert_metrics || {};
    const ahpCr = v.ahp_cr_summary?.pillar_matrix_cr;
    const cronbachVal = v.cronbach_alpha;
    const kappaVal =
      v.cohen_kappa_weighted !== undefined ? v.cohen_kappa_weighted : v.cohen_kappa_w;
    const spearmanVal = v.spearman_rho;
    const maeVal = v.mae !== undefined ? v.mae : v.mae_score;
    const f1Val = pb.f1_score !== undefined ? pb.f1_score : pb.f1;
    const precVal = pb.precision;
    const recVal = pb.recall;
    const faithVal =
      v.faithfulness_rate_avg !== undefined ? v.faithfulness_rate_avg : v.faithfulness_score;

    const f1ActualText = isValidNum(f1Val)
      ? `${fmtPct(f1Val, 2, true)} (P=${fmtPct(precVal, 1, true, "Chưa đo")}, R=${fmtPct(recVal, 1, true, "Chưa đo")})`
      : "Chưa đủ dữ liệu";

    const rows = [
      {
        tier: "Tầng 1: Độ tin cậy nội tại Thang đo 18 Chỉ báo",
        name: "Hệ số Tin cậy Nội tại Cronbach's Alpha toàn thang đo",
        symbol: "α (Cronbach's Alpha)",
        threshold: "α ≥ 0.70 (Chuẩn Nunnally & Bernstein)",
        actual: fmtNum(cronbachVal, 4),
        hasData: isValidNum(cronbachVal),
        pass: isValidNum(cronbachVal) && Number(cronbachVal) >= 0.70,
      },
      {
        tier: "Tầng 1: Độ nhất quán Trọng số Chuyên gia AHP",
        name: "Tỷ số Nhất quán Ma trận So sánh Cặp 06 Trụ cột (Saaty)",
        symbol: "CR = CI / RI",
        threshold: "CR < 0.10 (10%)",
        actual: fmtNum(ahpCr, 4),
        hasData: isValidNum(ahpCr),
        pass: isValidNum(ahpCr) && Number(ahpCr) < 0.10,
      },
      {
        tier: "Tầng 2: Độ đồng thuận Chuyên gia – AI (HITL)",
        name: "Hệ số Đồng thuận Cohen's Kappa có trọng số bậc hai",
        symbol: "κ_w (Quadratic Weighted Kappa)",
        threshold: "κ_w ≥ 0.70 (Đồng thuận cao)",
        actual: fmtNum(kappaVal, 4),
        hasData: isValidNum(kappaVal),
        pass: isValidNum(kappaVal) && Number(kappaVal) >= 0.70,
      },
      {
        tier: "Tầng 2: Tương quan Thứ hạng Điểm DTI_AR",
        name: "Hệ số Tương quan Hạng Spearman giữa AI và Chuyên gia",
        symbol: "ρ (Spearman's Rank Correlation)",
        threshold: "ρ ≥ 0.80",
        actual: fmtNum(spearmanVal, 4),
        hasData: isValidNum(spearmanVal),
        pass: isValidNum(spearmanVal) && Number(spearmanVal) >= 0.80,
      },
      {
        tier: "Tầng 2: Sai số Tuyệt đối Trung bình Chấm điểm (0–3)",
        name: "Sai số Tuyệt đối Trung bình trên 18 chỉ báo DTI",
        symbol: "MAE (Mean Absolute Error)",
        threshold: "MAE ≤ 0.35 điểm",
        actual: fmtNum(maeVal, 4),
        hasData: isValidNum(maeVal),
        pass: isValidNum(maeVal) && Number(maeVal) <= 0.35,
      },
      {
        tier: "Tầng 3: Hiệu năng Mô hình NLP & Chống Ảo giác",
        name: "Điểm F1-Score Tầng Lọc PhoBERT (Phân loại câu CĐS vs Nhiễu)",
        symbol: "F1-Score (PhoBERT Filter)",
        threshold: "F1 ≥ 85.0% (0.85)",
        actual: f1ActualText,
        hasData: isValidNum(f1Val),
        pass: isValidNum(f1Val) && Number(f1Val) >= 0.85,
      },
      {
        tier: "Tầng 3: Độ trung thực Trích dẫn Nguyên văn PDF",
        name: "Tỷ lệ Trích dẫn Nguyên văn (Faithfulness Rate) toàn hệ thống",
        symbol: "Faithfulness (%)",
        threshold: "≥ 90.0%",
        actual: fmtPct(faithVal, 2, false),
        hasData: isValidNum(faithVal),
        pass: isValidNum(faithVal) && Number(faithVal) >= 90.0,
      },
    ];

    tbody.innerHTML = rows
      .map((r) => {
        const badgeCls = !r.hasData
          ? "badge-warning"
          : r.pass
            ? "badge-success"
            : "badge-danger";
        const badgeTxt = !r.hasData
          ? "CHƯA ĐỦ DỮ LIỆU"
          : r.pass
            ? "✓ ĐẠT CHUẨN ĐỀ ÁN"
            : "CẦN HIỆU CHỈNH";
        return `
      <tr>
        <td><strong>${escapeHtml(r.tier)}</strong></td>
        <td>${escapeHtml(r.name)}</td>
        <td><code>${escapeHtml(r.symbol)}</code></td>
        <td><strong>${escapeHtml(r.threshold)}</strong></td>
        <td><strong style="color:#1d4ed8; font-size:14px;">${escapeHtml(r.actual)}</strong></td>
        <td>
          <span class="badge ${badgeCls}">
            ${badgeTxt}
          </span>
        </td>
      </tr>
    `;
      })
      .join("");
  }

  // Item-Total Correlations
  const corrGrid = document.getElementById("itemTotalCorrelationGrid");
  if (corrGrid) {
    const corrs = v.item_total_correlations || {};
    corrGrid.innerHTML = Object.entries(corrs)
      .map(([fc, val]) => {
        const hasVal = isValidNum(val);
        const cls = !hasVal
          ? "badge badge-info"
          : Number(val) >= 0.3
            ? "badge badge-success"
            : "badge badge-warning";
        const text = hasVal ? `r = ${Number(val).toFixed(3)}` : "Chưa đủ dữ liệu";
        return `
      <div class="corr-chip">
        <strong>${escapeHtml(fc)}</strong>
        <span class="${cls}">
          ${text}
        </span>
      </div>
    `;
      })
      .join("");
  }

  // Per-report comparison
  const perRepEl = document.getElementById("perReportValidationTable");
  if (perRepEl) {
    const list = v.per_report_comparison || [];
    perRepEl.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Mã DN</th>
            <th>Ngành</th>
            <th>DTI_AR (AI)</th>
            <th>DTI_AR (Chuyên gia)</th>
            <th>Khớp tuyệt đối</th>
            <th>R_report (%)</th>
          </tr>
        </thead>
        <tbody>
          ${list
            .map((item) => {
              const aiStr = fmtNum(item.dti_ar_ai, 2, "Chưa đủ DL");
              const expStr = fmtNum(item.dti_ar_expert, 2, "Chờ chuyên gia duyệt");
              const matchStr = isValidNum(item.exact_match_count)
                ? `${item.exact_match_count} / ${item.reviewed_fields_count || 18} nhãn`
                : "Chờ duyệt";
              const relStr = fmtPct(item.reliability_rate, 1, false, "0.0%");
              return `
            <tr>
              <td><strong>${escapeHtml(item.ticker)} (${item.fiscal_year})</strong></td>
              <td>${escapeHtml(item.industry_id)}</td>
              <td>${escapeHtml(aiStr)}</td>
              <td>${escapeHtml(expStr)}</td>
              <td><span class="badge ${isValidNum(item.exact_match_count) ? "badge-success" : "badge-warning"}">${escapeHtml(matchStr)}</span></td>
              <td><strong>${escapeHtml(relStr)}</strong></td>
            </tr>
          `;
            })
            .join("")}
        </tbody>
      </table>
    `;
  }

  // Calibration (ECE/Brier) & Multi-Reviewer Inter-Annotator Agreement
  const calEl = document.getElementById("calibrationAndIaaContainer");
  if (calEl) {
    const cal = v.calibration_summary || {};
    const iaa = v.inter_annotator_agreement || {};
    const revSum = v.reviewers_summary || {};
    const bins = (cal.bins || []).filter((b) => Number(b.count || 0) > 0);
    const eceStr = isValidNum(cal.ece) ? Number(cal.ece).toFixed(4) : "Chưa đủ dữ liệu";
    const brierStr = isValidNum(cal.brier_score) ? Number(cal.brier_score).toFixed(4) : "Chưa đủ dữ liệu";
    const iaaKappaStr = isValidNum(iaa.cohen_kappa_weighted)
      ? Number(iaa.cohen_kappa_weighted).toFixed(4)
      : "Chưa đủ cặp 2+ chuyên gia";

    calEl.innerHTML = `
      <div class="sub-grid-2">
        <div>
          <h4 class="section-subtitle">Hiệu chuẩn Độ tin cậy (Reliability Calibration — ECE = ${escapeHtml(eceStr)}, Brier = ${escapeHtml(brierStr)})</h4>
          ${
            bins.length === 0
              ? `<p class="rationale-text">Cần ít nhất 1 cặp đối chứng AI–Chuyên gia để tính đường cong hiệu chuẩn thực nghiệm.</p>`
              : `<table class="data-table"><thead><tr><th>Khoảng R_k</th><th>Số mẫu</th><th>Độ tự tin TB</th><th>Độ khớp thực</th><th>Lệch (Gap)</th></tr></thead><tbody>
                ${bins
                  .map(
                    (b) => `<tr>
                      <td><code>${escapeHtml(b.range_label)}</code></td>
                      <td>${b.count}</td>
                      <td>${fmtPct(b.mean_confidence, 1, true)}</td>
                      <td>${fmtPct(b.empirical_accuracy, 1, true)}</td>
                      <td>${fmtNum(b.calibration_gap, 3)}</td>
                    </tr>`
                  )
                  .join("")}
                </tbody></table>`
          }
        </div>
        <div>
          <h4 class="section-subtitle">Đồng thuận Đa Chuyên gia Mù (Blind Multi-Reviewer IAA)</h4>
          <p class="rationale-text" style="margin-bottom:8px;">
            Số chuyên gia đã tham gia duyệt: <strong>${revSum.distinct_reviewers_count || 0}</strong> |
            Số cặp chéo cùng chỉ báo: <strong>${iaa.total_pairs || 0}</strong> |
            Kappa đa chuyên gia (IAA): <strong>${escapeHtml(iaaKappaStr)}</strong>
          </p>
          ${
            Array.isArray(revSum.reviewer_names) && revSum.reviewer_names.length > 0
              ? `<div>${revSum.reviewer_names.map((n) => `<span class="badge badge-info" style="margin-right:6px;">${escapeHtml(n)}</span>`).join("")}</div>`
              : ""
          }
        </div>
      </div>
    `;
  }
}

function renderNerInspectorTab() {
  const d = state.currentReportDetail;
  if (!d) return;

  const meta = d.report_metadata || {};
  const totalChunks = isValidNum(meta.total_chunks) ? Number(meta.total_chunks) : 0;
  const relChunks = isValidNum(meta.relevant_chunks_count) ? Number(meta.relevant_chunks_count) : 0;
  const noisePct = totalChunks > 0 ? Math.max(0, ((totalChunks - relChunks) / totalChunks) * 100) : 0;

  document.getElementById("nerTotalChunks").textContent = totalChunks;
  document.getElementById("nerRelevantChunks").textContent = relChunks;
  document.getElementById("nerNoiseRemovedBadge").textContent =
    `Đã loại bỏ ${noisePct.toFixed(1)}% phân đoạn nhiễu kế toán/thủ tục`;

  const pb = state.validationMetrics?.phobert_metrics || {};
  const f1Val = pb.f1_score !== undefined ? pb.f1_score : pb.f1;
  if (isValidNum(f1Val)) {
    document.getElementById("nerPhobertF1").textContent = (Number(f1Val) * 100).toFixed(1);
    document.getElementById("nerPhobertPrSub").textContent =
      `Precision: ${fmtPct(pb.precision, 1, true, "Chưa đo")} | Recall: ${fmtPct(pb.recall, 1, true, "Chưa đo")}`;
  } else {
    document.getElementById("nerPhobertF1").textContent = "Chưa đo";
    document.getElementById("nerPhobertPrSub").textContent = "Precision: Chưa đo | Recall: Chưa đo";
  }

  const bannerEl = document.getElementById("nerFontWarningBanner");
  if (bannerEl) {
    const corruptedPages = Number(meta.corrupted_pages_count || 0);
    const repairedSpans = Number(meta.legacy_repaired_spans || 0);
    const avgQuality = isValidNum(meta.avg_text_quality) ? Number(meta.avg_text_quality) : 1.0;
    const warningMsg = meta.font_warning || "";
    if (warningMsg) {
      bannerEl.textContent = warningMsg;
      bannerEl.classList.remove("hidden");
    } else if (corruptedPages > 0 || repairedSpans > 0) {
      const notes = [];
      if (repairedSpans > 0) {
        notes.push(`Đã tự động chuyển mã ${repairedSpans} đoạn font tiếng Việt cũ (TCVN3/VNI-Windows/NFD) sang Unicode NFC chuẩn.`);
      }
      if (corruptedPages > 0) {
        notes.push(`Phát hiện ${corruptedPages} trang PDF có bảng mã font/CMap không chuẩn hoặc dạng ảnh scan (chất lượng văn bản TB ${(avgQuality * 100).toFixed(0)}%), đã tự động lọc ký tự lỗi.`);
      }
      bannerEl.textContent = notes.join(" ");
      bannerEl.classList.remove("hidden");
    } else {
      bannerEl.textContent = "";
      bannerEl.classList.add("hidden");
    }
  }

  const tbody = document.getElementById("nerChunksTableBody");
  if (!tbody) return;

  const query = (document.getElementById("nerSearchInput")?.value || "").trim().toLowerCase();
  const relFilter = document.getElementById("nerRelevanceFilter")?.value || "all";
  const chunks = d.filtered_chunks_preview || [];

  const filtered = chunks.filter((c) => {
    const rawProb = c.relevance_prob !== undefined ? c.relevance_prob : c.phobert_prob;
    const prob = isValidNum(rawProb) ? Number(rawProb) * 100 : 0.0;
    const isRel = c.is_dti_relevant !== undefined ? Boolean(c.is_dti_relevant) : prob >= 50;
    if (relFilter === "relevant" && !isRel) return false;
    if (relFilter === "noise" && isRel) return false;
    if (!query) return true;
    const text = (c.text || "").toLowerCase();
    const entitiesStr = JSON.stringify(c.detected_entities || c.entities || {}).toLowerCase();
    return text.includes(query) || entitiesStr.includes(query);
  });

  tbody.innerHTML = filtered
    .map((c) => {
      const rawProb = c.relevance_prob !== undefined ? c.relevance_prob : c.phobert_prob;
      const probStr = isValidNum(rawProb) ? `${(Number(rawProb) * 100).toFixed(1)}%` : "Chưa đo";
      const isRel =
        c.is_dti_relevant !== undefined
          ? Boolean(c.is_dti_relevant)
          : isValidNum(rawProb) && Number(rawProb) >= 0.5;
      const entities = c.detected_entities || c.entities || {};
      const ctxLabel = c.context_label || "GENERAL_OPERATIONS";
      const ctxBadge =
        c.is_macro_or_b2b_noise || ctxLabel === "MACRO_INDUSTRY_BOILERPLATE" || ctxLabel === "VENDOR_B2B_CONTRACT"
          ? `<div style="margin-top:4px;"><span class="badge badge-warning">${escapeHtml(ctxLabel)}</span></div>`
          : ctxLabel === "INTERNAL_DX"
            ? `<div style="margin-top:4px;"><span class="badge badge-info">INTERNAL_DX</span></div>`
            : "";
      return `
      <tr>
        <td><code>${escapeHtml(c.chunk_id || "")}</code></td>
        <td>
          <button type="button" class="btn-page-link ner-page-btn" data-page="${c.page_no || 1}">
            Trang ${c.page_no || 1}
          </button>
        </td>
        <td>
          <strong>${probStr}</strong>
          <div style="margin-top:4px;">
            <span class="badge ${isRel ? "badge-success" : "badge-info"}">
              ${isRel ? "DTI Relevant (1)" : "Nhiễu kế toán (0)"}
            </span>
          </div>
          ${ctxBadge}
        </td>
        <td>
          <div style="font-size:13px; line-height:1.6;">${escapeHtml(c.text || "")}</div>
        </td>
        <td>${renderEntityChipsHtml(entities) || '<span class="rationale-text">Không có thực thể</span>'}</td>
      </tr>
    `;
    })
    .join("");

  tbody.querySelectorAll(".ner-page-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      openPageModal(Number(btn.dataset.page), "", null);
    });
  });
}

function renderRubricAndWeightsTab() {
  if (!state.schema) return;
  const indicators = state.schema.indicators_18 || [];
  const combinedMap = state.schema.combined_weights_18 || {};

  // Weights comparison cards
  const chartBox = document.getElementById("weightsComparisonChart");
  if (chartBox) {
    chartBox.innerHTML = indicators
      .map((ind) => {
        const fc = ind.field_code;
        const wObj = combinedMap[fc] || {};
        const wAhp = (isValidNum(wObj.weight_ahp) ? Number(wObj.weight_ahp) : 1 / 18) * 100;
        const wEnt = (isValidNum(wObj.weight_entropy) ? Number(wObj.weight_entropy) : 1 / 18) * 100;
        const wComb = (isValidNum(wObj.weight_combined) ? Number(wObj.weight_combined) : 1 / 18) * 100;
        return `
        <div class="weight-item-card">
          <div style="display:flex; justify-content:space-between; font-weight:700; margin-bottom:6px;">
            <span><span class="code-pill">${escapeHtml(fc)}</span> ${escapeHtml(ind.field_name)}</span>
            <span style="color:#1d4ed8;">${wComb.toFixed(2)}%</span>
          </div>
          <div style="font-size:11.5px; color:#475569; display:flex; justify-content:space-between;">
            <span>Chủ quan w^AHP: <strong>${wAhp.toFixed(2)}%</strong></span>
            <span>Khách quan w^Entropy: <strong>${wEnt.toFixed(2)}%</strong></span>
          </div>
        </div>
      `;
      })
      .join("");
  }

  // 18 Indicators Rubric table
  const rubricBody = document.getElementById("rubricTableBody");
  if (rubricBody) {
    rubricBody.innerHTML = indicators
      .map((ind) => {
        const fc = ind.field_code;
        const wObj = combinedMap[fc] || {};
        const wAhp = (isValidNum(wObj.weight_ahp) ? Number(wObj.weight_ahp) : 1 / 18) * 100;
        const wEnt = (isValidNum(wObj.weight_entropy) ? Number(wObj.weight_entropy) : 1 / 18) * 100;
        const wComb = (isValidNum(wObj.weight_combined) ? Number(wObj.weight_combined) : 1 / 18) * 100;
        const rub = ind.rubric || {};
        return `
        <tr>
          <td>
            <span class="code-pill">${escapeHtml(fc)}</span>
            <span class="pillar-mini-tag">${escapeHtml(ind.pillar_code)}</span>
          </td>
          <td>
            <strong>${escapeHtml(ind.field_name)}</strong>
            <div class="rationale-text" style="margin-top:4px;">
              <em>Câu hỏi kiểm chứng:</em> ${escapeHtml(ind.verification_question || "")}
            </div>
          </td>
          <td>
            <div>Kết hợp: <strong>${wComb.toFixed(2)}%</strong></div>
            <div class="rationale-text">AHP: ${wAhp.toFixed(2)}% | Entropy: ${wEnt.toFixed(2)}%</div>
          </td>
          <td><span class="score-badge score-0">Mức 0</span><div class="rationale-text" style="margin-top:4px;">${escapeHtml(rub["0"] || rub[0] || "")}</div></td>
          <td><span class="score-badge score-1">Mức 1</span><div class="rationale-text" style="margin-top:4px;">${escapeHtml(rub["1"] || rub[1] || "")}</div></td>
          <td><span class="score-badge score-2">Mức 2</span><div class="rationale-text" style="margin-top:4px;">${escapeHtml(rub["2"] || rub[2] || "")}</div></td>
          <td><span class="score-badge score-3">Mức 3</span><div class="rationale-text" style="margin-top:4px;">${escapeHtml(rub["3"] || rub[3] || "")}</div></td>
        </tr>
      `;
      })
      .join("");
  }
}

async function handleUploadSubmit(e) {
  e.preventDefault();
  const submitBtn = document.getElementById("btnSubmitUpload");
  const form = e.target;
  const fileInput = document.getElementById("uploadFile");
  const rawTextInput = document.getElementById("uploadRawText");

  const hasFile = Boolean(
    fileInput && fileInput.files && fileInput.files.length > 0 && fileInput.files[0].size > 0
  );
  const hasRawText = Boolean(rawTextInput && String(rawTextInput.value || "").trim().length > 0);

  if (!hasFile && !hasRawText) {
    showToast(EMPTY_UPLOAD_ERROR_MSG);
    return;
  }

  const formData = new FormData(form);

  try {
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "Đang trích xuất PDF & Phân tích 18 Nhãn...";
    }
    const resp = await fetch("/api/analyze-upload", {
      method: "POST",
      body: formData,
    });
    if (!resp.ok) {
      let errMsg = "Lỗi phân tích báo cáo tải lên.";
      try {
        const err = await resp.json();
        errMsg = err.detail || errMsg;
      } catch (_) {}
      throw new Error(errMsg);
    }
    const analyzed = await resp.json();
    document.getElementById("uploadReportModal")?.classList.add("hidden");
    form.reset();

    await refreshGlobalSummariesAndValidation();
    await loadReportDetail(analyzed.report_id);
    const metaInfo = analyzed.report_metadata || {};
    if (metaInfo.analysis_status === "INSUFFICIENT_DATA") {
      showToast(
        metaInfo.font_warning ||
          "Cảnh báo: Tài liệu không đủ dữ liệu văn bản đọc được (INSUFFICIENT_DATA — cần OCR hoặc rà soát thủ công)."
      );
    } else if (metaInfo.font_warning) {
      showToast(metaInfo.font_warning);
    } else if (Number(metaInfo.corrupted_pages_count || 0) > 0) {
      showToast(`Đã phân tích ${analyzed.company_name} (${analyzed.fiscal_year}) — Đã tự động lọc ${metaInfo.corrupted_pages_count} trang PDF lỗi font/scan.`);
    } else {
      showToast(`Đã phân tích thành công báo cáo ${analyzed.company_name} (${analyzed.fiscal_year})!`);
    }
  } catch (err) {
    showToast("Lỗi tải lên báo cáo: " + err.message);
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Bắt đầu Phân tích 18 Nhãn DTI";
    }
  }
}

async function renderCompanyTimeline(ticker) {
  const container = document.getElementById("companyTimelineContainer");
  const badge = document.getElementById("companyTimelineTickerBadge");
  if (!container) return;
  const cleanTicker = String(ticker || "").trim().toUpperCase();
  if (badge) badge.textContent = cleanTicker || "--";
  if (!cleanTicker) {
    container.innerHTML = "<p class='rationale-text'>Chưa xác định mã doanh nghiệp.</p>";
    return;
  }
  try {
    const data = await fetchJson(
      `/api/analytics/company/${encodeURIComponent(cleanTicker)}/timeline`
    );
    const pts = data.timeline || [];
    const anomalies = data.anomalies || [];
    if (pts.length === 0) {
      container.innerHTML = "<p class='rationale-text'>Chưa có báo cáo theo năm cho mã doanh nghiệp này.</p>";
      return;
    }
    const netStr = isValidNum(data.net_dti_change)
      ? `Biến động tích lũy: <strong>${Number(data.net_dti_change) >= 0 ? "+" : ""}${Number(data.net_dti_change).toFixed(2)}</strong> điểm DTI`
      : "Tải lên thêm năm khác cùng mã DN để tự động tính tăng trưởng YoY";

    const rowsHtml = pts
      .map((p) => {
        const dtiVal = isValidNum(p.dti_ar_score) ? `${Number(p.dti_ar_score).toFixed(2)} / 100` : "Chưa đủ DL";
        const deltaStr = isValidNum(p.delta_dti_yoy)
          ? `<span class="badge ${Number(p.delta_dti_yoy) >= 0 ? "badge-success" : "badge-danger"}">${Number(p.delta_dti_yoy) >= 0 ? "+" : ""}${Number(p.delta_dti_yoy).toFixed(2)} YoY</span>`
          : `<span class="badge badge-info">Mốc đầu</span>`;
        const fillPct = isValidNum(p.dti_ar_score) ? Math.min(100, Math.max(0, Number(p.dti_ar_score))) : 0;
        return `
          <div class="pillar-bar-row" style="cursor:pointer;" onclick="loadReportDetail('${escapeHtml(p.report_id)}')">
            <div class="pillar-bar-top">
              <span><strong>Năm ${p.fiscal_year}</strong> — ${escapeHtml(p.maturity_level || p.analysis_status || "")} ${deltaStr}</span>
              <span>DTI: <strong>${dtiVal}</strong> | R: <strong>${fmtPct(p.reliability_rate, 1, false, "0.0%")}</strong></span>
            </div>
            <div class="pillar-track"><div class="pillar-fill" style="width:${fillPct}%"></div></div>
          </div>
        `;
      })
      .join("");

    const anomalyHtml =
      anomalies.length > 0
        ? `<div style="margin-top:10px; padding:8px 12px; border-radius:8px; background:#fef3c7; border:1px solid #f59e0b; color:#92400e; font-size:13px;">
            <strong>Cảnh báo biến động bất thường YoY:</strong>
            ${anomalies.map((a) => `<div>• ${escapeHtml(a.message)}</div>`).join("")}
          </div>`
        : "";

    container.innerHTML = `<div class="rationale-text" style="margin-bottom:8px;">${netStr}</div>${rowsHtml}${anomalyHtml}`;
  } catch (err) {
    container.innerHTML = `<p class='rationale-text'>Chưa có chuỗi thời gian cho ${escapeHtml(cleanTicker)} (${escapeHtml(err.message)}).</p>`;
  }
}

async function handleBatchSubmit(e) {
  e.preventDefault();
  const btn = document.getElementById("btnSubmitBatch");
  const summaryEl = document.getElementById("batchResultSummary");
  const filesInput = document.getElementById("batchFiles");
  if (!filesInput || !filesInput.files || filesInput.files.length === 0) {
    showToast("Vui lòng chọn ít nhất 1 tệp (.pdf, .docx, .html, .txt hoặc .zip).");
    return;
  }

  const formData = new FormData(e.target);
  try {
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Đang xử lý hàng loạt...";
    }
    const resp = await fetch("/api/batch-analyze", {
      method: "POST",
      body: formData,
    });
    const payload = await resp.json();
    if (!resp.ok) {
      throw new Error(payload.detail || "Lỗi phân tích hàng loạt.");
    }
    const results = payload.results || [];
    if (summaryEl) {
      summaryEl.classList.remove("hidden");
      summaryEl.innerHTML = `
        <div class="badge badge-success" style="margin-bottom:8px;">
          Job ${escapeHtml(payload.job_id || "")} — Hoàn tất ${payload.completed_files || 0}/${payload.total_files || results.length} tài liệu
        </div>
        <div class="table-responsive" style="max-height:220px; overflow:auto;">
          <table class="data-table">
            <thead><tr><th>Tệp</th><th>Mã / Năm</th><th>Trạng thái</th><th>DTI_AR</th></tr></thead>
            <tbody>
              ${results
                .map(
                  (r) => `<tr>
                    <td>${escapeHtml(r.filename || "")}</td>
                    <td>${escapeHtml(r.ticker || "--")} (${escapeHtml(r.fiscal_year || "")})</td>
                    <td><span class="badge ${r.status === "OK" ? "badge-success" : "badge-danger"}">${escapeHtml(r.analysis_status || r.status)}</span></td>
                    <td><strong>${isValidNum(r.dti_ar_score) ? Number(r.dti_ar_score).toFixed(2) : "Chưa đủ DL"}</strong></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    }
    await refreshGlobalSummariesAndValidation();
    const firstOk = results.find((r) => r.report_id);
    if (firstOk && firstOk.report_id) {
      await loadReportDetail(firstOk.report_id);
    }
    showToast(`Hoàn tất phân tích hàng loạt (${payload.completed_files || 0} báo cáo)!`);
  } catch (err) {
    showToast("Phân tích hàng loạt: " + err.message);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Chạy Phân tích Hàng loạt";
    }
  }
}

window.addEventListener("DOMContentLoaded", initApp);
