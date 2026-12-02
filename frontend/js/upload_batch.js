/** Single Document Upload (PDF/DOCX/HTML/TXT) and Multi-File/ZIP Batch Analysis Handlers. */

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

