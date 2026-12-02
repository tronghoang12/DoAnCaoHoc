/** 18-Indicator DTI Table, NER Entity Chips, Expert HITL Review & Original PDF Page Modal. */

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

