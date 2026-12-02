/** Dashboard, 6-Pillar Chart, Industry Ranking & Longitudinal Company Timeline Views. */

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

