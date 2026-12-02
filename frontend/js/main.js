/** Application Initialization & Global Event Wiring (DOMContentLoaded). */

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


window.addEventListener("DOMContentLoaded", initApp);
