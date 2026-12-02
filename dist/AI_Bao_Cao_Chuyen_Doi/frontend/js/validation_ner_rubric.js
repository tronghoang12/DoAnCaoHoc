/** Tab 2 (Reliability R_k, Table 3.5, Calibration, IAA), Tab 3 (NER Inspector), Tab 4 (Rubric & AHP-Entropy). */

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

