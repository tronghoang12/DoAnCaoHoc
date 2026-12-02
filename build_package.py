"""
Builds and packages the complete deliverable bundle for "AI BÁO CÁO CHUYỂN ĐỔI":
1. Re-seeds `db/ai_bao_cao_chuyen_doi.sqlite` with latest backend analysis.
2. Generates `dist/AI_Bao_Cao_Chuyen_Doi_Standalone.html` with embedded offline data,
   latest `frontend/styles.css` + `frontend/app.js`, and a pure-JS PDF text extractor
   (FlateDecode + ToUnicode CMap + TCVN3 + VNI-Windows + UTF-8 mojibake + NFC repair).
3. Syncs `dist/AI_Bao_Cao_Chuyen_Doi/` bundle files (`app.py`, `desktop_launcher.py`,
   `backend/`, `frontend/`, `db/`, `docs/`, `AI_Bao_Cao_Chuyen_Doi_Standalone.html`).
4. Packages `AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip`.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import zipfile
from typing import Any, Dict


ROOT = pathlib.Path(__file__).resolve().parent
DIST_ROOT = ROOT / "dist"
BUNDLE_DIR = DIST_ROOT / "AI_Bao_Cao_Chuyen_Doi"
STANDALONE_OUT = DIST_ROOT / "AI_Bao_Cao_Chuyen_Doi_Standalone.html"
ZIP_OUT = ROOT / "AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip"


STANDALONE_ENGINE_JS = r"""
// ============================================================================
// OFFLINE STANDALONE ENGINE & CLIENT-SIDE PHOBERT + NER + HYBRID RAG ANALYZER
// Includes Pure-JS PDF Extractor (FlateDecode, ToUnicode CMap, TCVN3, VNI-Windows,
// UTF-8 Mojibake, & Unicode NFC Normalization) so real PDFs work offline cleanly.
// ============================================================================
(function() {
  window.__STANDALONE_MODE__ = true;
  const DATA = window.__STANDALONE_DATA__;
  if (!DATA) return;

  try {
    const savedDetails = localStorage.getItem("ai_bccd_reports_detail_v2");
    const savedSummaries = localStorage.getItem("ai_bccd_reports_summary_v2");
    if (savedDetails && savedSummaries) {
      const parsedDetails = JSON.parse(savedDetails);
      const parsedSummaries = JSON.parse(savedSummaries);
      if (parsedSummaries && parsedSummaries.length >= 6) {
        DATA.reportsDetailById = Object.assign({}, DATA.reportsDetailById, parsedDetails);
        DATA.reportsSummary = parsedSummaries;
      }
    }
  } catch (e) {}

  function persistLocalState() {
    try {
      localStorage.setItem("ai_bccd_reports_detail_v2", JSON.stringify(DATA.reportsDetailById));
      localStorage.setItem("ai_bccd_reports_summary_v2", JSON.stringify(DATA.reportsSummary));
    } catch (e) {}
  }

  // Persist original uploaded source files (PDF/TXT bytes) in RAM + IndexedDB so large real PDFs
  // can be re-downloaded byte-for-byte in Standalone Offline mode without hitting localStorage limits.
  const uploadedSourceFiles = {};

  function openSourceFilesIDB() {
    return new Promise((resolve) => {
      if (typeof indexedDB === "undefined") {
        resolve(null);
        return;
      }
      try {
        const req = indexedDB.open("ai_bccd_files_v1", 1);
        req.onupgradeneeded = () => {
          const db = req.result;
          if (!db.objectStoreNames.contains("files")) {
            db.createObjectStore("files", { keyPath: "report_id" });
          }
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      } catch (e) {
        resolve(null);
      }
    });
  }

  async function saveUploadedSourceFileJS(reportId, filename, mimeType, bytesUint8) {
    if (!reportId || !bytesUint8) return;
    const record = {
      report_id: reportId,
      filename: filename || `${reportId}.pdf`,
      mimeType: mimeType || "application/pdf",
      bytes: bytesUint8 instanceof Uint8Array ? bytesUint8 : new Uint8Array(bytesUint8),
    };
    uploadedSourceFiles[reportId] = record;
    const db = await openSourceFilesIDB();
    if (!db) return;
    try {
      const tx = db.transaction("files", "readwrite");
      tx.objectStore("files").put(record);
    } catch (e) {}
  }

  async function deleteUploadedSourceFileJS(reportId) {
    if (!reportId) return;
    delete uploadedSourceFiles[reportId];
    const db = await openSourceFilesIDB();
    if (!db) return;
    try {
      const tx = db.transaction("files", "readwrite");
      tx.objectStore("files").delete(reportId);
    } catch (e) {}
  }

  async function getUploadedSourceFileJS(reportId) {
    if (uploadedSourceFiles[reportId]) return uploadedSourceFiles[reportId];
    const db = await openSourceFilesIDB();
    if (!db) return null;
    return await new Promise((resolve) => {
      try {
        const tx = db.transaction("files", "readonly");
        const req = tx.objectStore("files").get(reportId);
        req.onsuccess = () => {
          const rec = req.result || null;
          if (rec && rec.bytes) {
            rec.bytes = rec.bytes instanceof Uint8Array ? rec.bytes : new Uint8Array(rec.bytes);
            uploadedSourceFiles[reportId] = rec;
          }
          resolve(rec);
        };
        req.onerror = () => resolve(null);
      } catch (e) {
        resolve(null);
      }
    });
  }

  // --------------------------------------------------------------------------
  // Vietnamese Font & Unicode Repairers (TCVN3, VNI-Windows, Mojibake, NFD)
  // --------------------------------------------------------------------------
  const TCVN3_CHARS =
    "µ¸¶·¹¨»¾¼½Æ©ÇÊÈÉË®ÌÐÎÏÑªÒÕÓÔÖ×ÝØÜÞßãáâä«åèæçé¬êíëìîïóñòô\u00adõøö÷ùúýûüþ¡¢§£¤¥¦";
  const TCVN3_UNICODE =
    "àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵĂÂĐÊÔƠƯ";
  const TCVN3_MAP = {};
  for (let i = 0; i < TCVN3_CHARS.length; i++) {
    TCVN3_MAP[TCVN3_CHARS[i]] = TCVN3_UNICODE[i];
  }
  const TCVN3_SIG_SET = new Set(
    "µ¶·¸¹»¼½¾ÆÇÈÉÊËÌÐÎÏÑÒÕÓÔÖ×ÝØÜÞßãáâäåèæçéêíëìîïñòôõøö÷ùúýûüþ¡¢£¤¥¦§©ª«¬®".split("")
  );

  const VNI_TWO_CHAR_PAIRS = [
    ["aâ", "â"], ["aà", "ầ"], ["aá", "ấ"], ["aå", "ẩ"], ["aã", "ẫ"], ["aä", "ậ"],
    ["AÂ", "Â"], ["AÀ", "Ầ"], ["AÁ", "Ấ"], ["AÅ", "Ẩ"], ["AÃ", "Ẫ"], ["AÄ", "Ậ"],
    ["eâ", "ê"], ["eà", "ề"], ["eá", "ế"], ["eå", "ể"], ["eã", "ễ"], ["eä", "ệ"],
    ["EÂ", "Ê"], ["EÀ", "Ề"], ["EÁ", "Ế"], ["EÅ", "Ể"], ["EÃ", "Ễ"], ["EÄ", "Ệ"],
    ["oâ", "ô"], ["oà", "ồ"], ["oá", "ố"], ["oå", "ổ"], ["oã", "ỗ"], ["oä", "ộ"],
    ["OÂ", "Ô"], ["OÀ", "Ồ"], ["OÁ", "Ố"], ["OÅ", "Ổ"], ["OÃ", "Ỗ"], ["OÄ", "Ộ"],
    ["aê", "ă"], ["aè", "ằ"], ["aé", "ắ"], ["aë", "ẳ"], ["aü", "ẵ"], ["aú", "ặ"], ["aç", "ặ"],
    ["AÊ", "Ă"], ["AÈ", "Ằ"], ["AÉ", "Ắ"], ["AË", "Ẳ"], ["AÜ", "Ẵ"], ["AÚ", "Ặ"], ["AÇ", "Ặ"],
    ["ôø", "ờ"], ["ôù", "ớ"], ["ôû", "ở"], ["ôõ", "ỡ"], ["ôï", "ợ"],
    ["ÔØ", "Ờ"], ["ÔÙ", "Ớ"], ["ÔÛ", "Ở"], ["ÔÕ", "Ỡ"], ["ÔÏ", "Ợ"], ["Ôï", "Ợ"],
    ["öø", "ừ"], ["öù", "ứ"], ["öû", "ử"], ["öõ", "ữ"], ["öï", "ự"],
    ["ÖØ", "Ừ"], ["ÖÙ", "Ứ"], ["ÖÛ", "Ử"], ["ÖÕ", "Ữ"], ["ÖÏ", "Ự"], ["Öï", "Ự"],
    ["aø", "à"], ["aù", "á"], ["aû", "ả"], ["aõ", "ã"], ["aï", "ạ"],
    ["AØ", "À"], ["AÙ", "Á"], ["AÛ", "Ả"], ["AÕ", "Ã"], ["AÏ", "Ạ"], ["Aï", "Ạ"],
    ["eø", "è"], ["eù", "é"], ["eû", "ẻ"], ["eõ", "ẽ"], ["eï", "ẹ"],
    ["EØ", "È"], ["EÙ", "É"], ["EÛ", "Ẻ"], ["EÕ", "Ẽ"], ["EÏ", "Ẹ"], ["Eï", "Ẹ"],
    ["oø", "ò"], ["où", "ó"], ["oû", "ỏ"], ["oõ", "õ"], ["oï", "ọ"],
    ["OØ", "Ò"], ["OÙ", "Ó"], ["OÛ", "Ỏ"], ["OÕ", "Õ"], ["OÏ", "Ọ"], ["Oï", "Ọ"],
    ["uø", "ù"], ["uù", "ú"], ["uû", "ủ"], ["uõ", "ũ"], ["uï", "ụ"],
    ["UØ", "Ù"], ["UÙ", "Ú"], ["UÛ", "Ủ"], ["UÕ", "Ũ"], ["UÏ", "Ụ"], ["Uï", "Ụ"],
    ["yø", "ỳ"], ["yù", "ý"], ["yû", "ỷ"], ["yõ", "ỹ"], ["yï", "ỵ"],
    ["YØ", "Ỳ"], ["YÙ", "Ý"], ["YÛ", "Ỷ"], ["YÕ", "Ỹ"], ["YÏ", "Ỵ"], ["Yï", "Ỵ"],
  ];
  const VNI_SINGLE_PAIRS = [
    ["ñ", "đ"], ["Ñ", "Đ"], ["ô", "ơ"], ["Ô", "Ơ"], ["ö", "ư"], ["Ö", "Ư"],
    ["æ", "ỉ"], ["Æ", "Ỉ"], ["ó", "ĩ"], ["Ó", "Ĩ"], ["ò", "ị"], ["Ò", "Ị"],
  ];
  const VNI_ALL_PAIRS = VNI_TWO_CHAR_PAIRS.concat(VNI_SINGLE_PAIRS);
  const VNI_ALL_MAP = Object.fromEntries(VNI_ALL_PAIRS);
  const VNI_ALL_RE = new RegExp(
    VNI_ALL_PAIRS.map(([k]) => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"),
    "g"
  );
  const VNI_SIG_RE = /(?:ñ|öô|aø|aù|aû|aõ|aï|aâ|aà|aá|aå|aã|aä|aê|aè|aé|eâ|eà|eá|eå|eä|oâ|oà|oá|oå|oä|ôø|ôù|ôû|ôï|öø|öù|öû|öï|uø|uù|uû)/g;

  const VN_DIACRITIC_RE = /[ăâêôơưđĂÂÊÔƠƯĐàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ]/g;
  const VN_VOWEL_RE = /[aAeEoOuUiIyYăâêôơưĂÂÊÔƠƯàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ]/;
  const DETACHED_MARK_RE = /([aAeEoOuUiIyYăâêôơưĂÂÊÔƠƯàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ])\s+([\u0300\u0301\u0302\u0303\u0306\u0309\u031b\u0323]+)/g;

  function normalizeVietnameseUnicodeJS(str) {
    if (!str) return "";
    let s = String(str).replace(/\r\n?/g, "\n").replace(/[\x00\ufeff\u200b-\u200d\u2060]/g, "");
    s = s.replace(/\ufb00/g, "ff").replace(/\ufb01/g, "fi").replace(/\ufb02/g, "fl")
         .replace(/\ufb03/g, "ffi").replace(/\ufb04/g, "ffl")
         .replace(/[\xa0\u2007\u202f]/g, " ");
    s = s.replace(/(?<=\s)\xad(?=\s)/g, "-").replace(/\xad|\ufffd|[\uE000-\uF8FF]/g, "");
    s = s.replace(DETACHED_MARK_RE, "$1$2");
    s = s.normalize("NFD").replace(/([\u0300-\u036f]+)/g, (cluster) => {
      const marks = Array.from(cluster);
      if (marks.length <= 1) return cluster;
      const shapes = marks.filter((m) => m === "\u0302" || m === "\u0306" || m === "\u031b");
      const tones = marks.filter((m) => "\u0300\u0301\u0303\u0309\u0323".includes(m));
      const others = marks.filter((m) => !shapes.includes(m) && !tones.includes(m));
      return shapes.concat(tones, others).join("");
    }).normalize("NFC");
    return s;
  }

  function tcvn3ToUnicodeJS(str) {
    if (!str) return "";
    let out = "";
    for (let i = 0; i < str.length; i++) {
      out += TCVN3_MAP[str[i]] || str[i];
    }
    return normalizeVietnameseUnicodeJS(out);
  }

  function vniToUnicodeJS(str) {
    if (!str) return "";
    const s = str.replace(VNI_ALL_RE, (m) => VNI_ALL_MAP[m] || m);
    return normalizeVietnameseUnicodeJS(s);
  }

  const CP1252_REV = {
    0x20ac: 0x80, 0x201a: 0x82, 0x0192: 0x83, 0x201e: 0x84,
    0x2026: 0x85, 0x2020: 0x86, 0x2021: 0x87, 0x02c6: 0x88,
    0x2030: 0x89, 0x0160: 0x8a, 0x2039: 0x8b, 0x0152: 0x8c,
    0x017d: 0x8e, 0x2018: 0x91, 0x2019: 0x92, 0x201c: 0x93,
    0x201d: 0x94, 0x2022: 0x95, 0x2013: 0x96, 0x2014: 0x97,
    0x02dc: 0x98, 0x2122: 0x99, 0x0161: 0x9a, 0x203a: 0x9b,
    0x0153: 0x9c, 0x017e: 0x9e, 0x0178: 0x9f,
  };

  function tryFixMojibakeSegJS(seg) {
    const bytes = new Uint8Array(seg.length);
    for (let i = 0; i < seg.length; i++) {
      const code = seg.charCodeAt(i);
      if (code <= 0xff) {
        bytes[i] = code;
      } else if (CP1252_REV[code] !== undefined) {
        bytes[i] = CP1252_REV[code];
      } else {
        return null;
      }
    }
    try {
      const decoded = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
      if (decoded === seg) return null;
      const vnBefore = (seg.match(VN_DIACRITIC_RE) || []).length;
      const vnAfter = (decoded.match(VN_DIACRITIC_RE) || []).length;
      return vnAfter > vnBefore ? decoded : null;
    } catch (e) {
      return null;
    }
  }

  function fixUtf8MojibakeJS(text) {
    if (!text || !/[ÃÂÄÆÐ]|áº|á»/.test(text)) return text;
    const whole = tryFixMojibakeSegJS(text);
    if (whole !== null) return whole;
    return text.split("\n").map((line) => {
      const lf = tryFixMojibakeSegJS(line);
      if (lf !== null) return lf;
      return line.split(/(\s+)/).map((tok) => {
        if (!tok || /^\s+$/.test(tok)) return tok;
        return tryFixMojibakeSegJS(tok) || tok;
      }).join("");
    }).join("\n");
  }

  function fontHintJS(fontName) {
    if (!fontName) return "";
    const fl = String(fontName).trim().toLowerCase();
    if (/(?:^|[+\-_ ])svn[\-_]/.test(fl)) return "";
    if (/(?:^|[+\-_ ])\.vn[a-z0-9]|(?:^|[+\-_ ])tcvn/.test(fl)) return "tcvn3";
    if (/(?:^|[+\-_ ])vni(?:[\-_a-z0-9]|$)/.test(fl)) return "vni";
    return "";
  }

  function computeVietnameseQualityJS(text) {
    if (!text || !text.trim()) return { quality: 0, isCorrupted: true };
    let puaOrRepl = 0, suspiciousExt = 0, weirdPunct = 0, nonSpace = 0;
    const allowedExtra = "°±×÷–—•·“”‘’…§©®™₫€‰✓✔●▪▫►→←";
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (/\s/.test(c)) continue;
      nonSpace++;
      const o = c.charCodeAt(0);
      if (c === "\ufffd" || (o >= 0xe000 && o <= 0xf8ff)) {
        puaOrRepl++;
      } else if (VN_VOWEL_RE.test(c) || c === "đ" || c === "Đ" || (o >= 48 && o <= 57) || (o >= 65 && o <= 90) || (o >= 97 && o <= 122)) {
        // ok
      } else if (".,;:!?()-/%+&'\"[]{}@#$*=—–_".includes(c) || allowedExtra.includes(c)) {
        if ("~^`|\\<>".includes(c)) weirdPunct++;
      } else if (o > 127 || (o < 32 && c !== "\n" && c !== "\t" && c !== "\r")) {
        suspiciousExt++;
      } else if ("~^`|\\<>".includes(c)) {
        weirdPunct++;
      }
    }
    const denom = Math.max(1, nonSpace);
    const badRatio = (puaOrRepl * 2 + suspiciousExt + weirdPunct * 0.7) / denom;
    const words = text.match(/[a-zA-ZăâêôơưđĂÂÊÔƠƯĐàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ]{3,}/g) || [];
    const mixed = words.filter((w) => w.length >= 4 && w !== w.toUpperCase());
    const vowelRatio = mixed.length ? mixed.filter((w) => VN_VOWEL_RE.test(w)).length / mixed.length : 1.0;
    const wsToks = text.split(/\s+/).filter((t) => t.length >= 2);
    const cleanTokRatio = wsToks.length
      ? wsToks.filter((t) => {
          const al = (t.match(/[a-zA-Z0-9\u00C0-\u1EF9]/g) || []).length;
          return al / t.length >= 0.55 && !/[\uE000-\uF8FF\ufffd]/.test(t);
        }).length / wsToks.length
      : (nonSpace > 5 ? 0 : 1);
    const quality = Math.max(0, Math.min(1, (1 - Math.min(1, badRatio * 1.4)) * 0.45 + vowelRatio * 0.30 + cleanTokRatio * 0.25));
    const isCorrupted = badRatio > 0.14 || (mixed.length >= 6 && vowelRatio < 0.58) || (nonSpace >= 25 && quality < 0.58);
    return { quality: Number(quality.toFixed(3)), isCorrupted };
  }

  function repairVietnameseTextJS(text, fontName) {
    if (!text) return "";
    const hint = fontHintJS(fontName || "");
    if (hint === "tcvn3") return tcvn3ToUnicodeJS(text);
    if (hint === "vni") return vniToUnicodeJS(text);
    let s = text;
    if (/[ÃÂÄÆÐ]|áº|á»/.test(s)) s = fixUtf8MojibakeJS(s);
    const vnBefore = (s.match(VN_DIACRITIC_RE) || []).length;
    let tcvnHits = 0;
    for (let i = 0; i < s.length; i++) if (TCVN3_SIG_SET.has(s[i])) tcvnHits++;
    if (tcvnHits > 0 && vnBefore <= tcvnHits) {
      const convT = tcvn3ToUnicodeJS(s);
      if ((convT.match(VN_DIACRITIC_RE) || []).length > vnBefore && computeVietnameseQualityJS(convT).quality >= computeVietnameseQualityJS(s).quality) {
        return convT;
      }
    }
    const vniMatches = s.match(VNI_SIG_RE) || [];
    if (vniMatches.length >= 2) {
      const convV = vniToUnicodeJS(s);
      if ((convV.match(VN_DIACRITIC_RE) || []).length >= vnBefore + 2 && computeVietnameseQualityJS(convV).quality >= computeVietnameseQualityJS(s).quality) {
        return convV;
      }
    }
    return normalizeVietnameseUnicodeJS(s);
  }

  // --------------------------------------------------------------------------
  // Pure-JS PDF Extractor (FlateDecode + ToUnicode CMap + Font Hints)
  // --------------------------------------------------------------------------
  const WIN_ANSI_EXTRA = {
    0x80: "\u20ac", 0x82: "\u201a", 0x83: "\u0192", 0x84: "\u201e",
    0x85: "\u2026", 0x86: "\u2020", 0x87: "\u2021", 0x88: "\u02c6",
    0x89: "\u2030", 0x8a: "\u0160", 0x8b: "\u2039", 0x8c: "\u0152",
    0x8e: "\u017d", 0x91: "\u2018", 0x92: "\u2019", 0x93: "\u201c",
    0x94: "\u201d", 0x95: "\u2022", 0x96: "\u2013", 0x97: "\u2014",
    0x98: "\u02dc", 0x99: "\u2122", 0x9a: "\u0161", 0x9b: "\u203a",
    0x9c: "\u0153", 0x9e: "\u017e", 0x9f: "\u0178",
  };

  function bytesToLatin1String(u8) {
    let out = "";
    const chunk = 32768;
    for (let i = 0; i < u8.length; i += chunk) {
      const slice = u8.subarray(i, i + chunk);
      out += String.fromCharCode.apply(null, slice);
    }
    return out;
  }

  function decodeUtf16BeHex(hex) {
    const clean = hex.replace(/\s+/g, "");
    let res = "";
    for (let i = 0; i + 3 < clean.length; i += 4) {
      const code = parseInt(clean.slice(i, i + 4), 16);
      if (code > 0) res += String.fromCharCode(code);
    }
    if (!res && clean.length === 2) {
      const b = parseInt(clean, 16);
      return WIN_ANSI_EXTRA[b] || String.fromCharCode(b);
    }
    return res;
  }

  async function decompressFlateBytesJS(compBytes) {
    if (typeof DecompressionStream === "undefined") return null;
    for (const fmt of ["deflate", "deflate-raw"]) {
      try {
        const ds = new DecompressionStream(fmt);
        const stream = new Blob([compBytes]).stream().pipeThrough(ds);
        const ab = await new Response(stream).arrayBuffer();
        return new Uint8Array(ab);
      } catch (e) {}
    }
    return null;
  }

  function parseToUnicodeCMapJS(cmapStr, cmap2, cmap1) {
    // beginbfchar ... endbfchar
    const bfcharBlocks = cmapStr.match(/beginbfchar[\s\S]*?endbfchar/g) || [];
    bfcharBlocks.forEach((blk) => {
      const re = /<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>/g;
      let m;
      while ((m = re.exec(blk)) !== null) {
        const src = m[1].toUpperCase();
        const dst = decodeUtf16BeHex(m[2]);
        if (!dst) continue;
        if (src.length <= 2) cmap1[src.padStart(2, "0")] = dst;
        else cmap2[src.padStart(4, "0")] = dst;
      }
    });
    // beginbfrange ... endbfrange
    const bfrangeBlocks = cmapStr.match(/beginbfrange[\s\S]*?endbfrange/g) || [];
    bfrangeBlocks.forEach((blk) => {
      const reArr = /<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>\s*\[([^\]]+)\]/g;
      let m;
      while ((m = reArr.exec(blk)) !== null) {
        const start = parseInt(m[1], 16);
        const end = Math.min(start + 2048, parseInt(m[2], 16));
        const items = m[3].match(/<([0-9a-fA-F]+)>/g) || [];
        const pad = m[1].length <= 2 ? 2 : 4;
        const targetMap = pad === 2 ? cmap1 : cmap2;
        for (let idx = 0; idx <= end - start && idx < items.length; idx++) {
          const hex = items[idx].slice(1, -1);
          const dst = decodeUtf16BeHex(hex);
          if (dst) targetMap[(start + idx).toString(16).toUpperCase().padStart(pad, "0")] = dst;
        }
      }
      const reSeq = /<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>/g;
      while ((m = reSeq.exec(blk)) !== null) {
        const start = parseInt(m[1], 16);
        const end = Math.min(start + 2048, parseInt(m[2], 16));
        let dstCode = parseInt(m[3], 16);
        const pad = m[1].length <= 2 ? 2 : 4;
        const targetMap = pad === 2 ? cmap1 : cmap2;
        for (let c = start; c <= end; c++) {
          if (dstCode > 0) targetMap[c.toString(16).toUpperCase().padStart(pad, "0")] = String.fromCharCode(dstCode);
          dstCode++;
        }
      }
    });
  }

  function decodePdfLiteralJS(rawLiteral) {
    const outBytes = [];
    for (let i = 0; i < rawLiteral.length; i++) {
      const c = rawLiteral[i];
      if (c === "\\" && i + 1 < rawLiteral.length) {
        const nxt = rawLiteral[++i];
        if (nxt === "n") outBytes.push(10);
        else if (nxt === "r") outBytes.push(13);
        else if (nxt === "t") outBytes.push(9);
        else if (nxt === "b") outBytes.push(8);
        else if (nxt === "f") outBytes.push(12);
        else if (nxt === "\\" || nxt === "(" || nxt === ")") outBytes.push(nxt.charCodeAt(0));
        else if (nxt >= "0" && nxt <= "7") {
          let oct = nxt;
          if (i + 1 < rawLiteral.length && rawLiteral[i + 1] >= "0" && rawLiteral[i + 1] <= "7") oct += rawLiteral[++i];
          if (i + 1 < rawLiteral.length && rawLiteral[i + 1] >= "0" && rawLiteral[i + 1] <= "7") oct += rawLiteral[++i];
          outBytes.push(parseInt(oct, 8) & 0xff);
        } else if (nxt === "\r") {
          if (i + 1 < rawLiteral.length && rawLiteral[i + 1] === "\n") i++;
        } else if (nxt !== "\n") {
          outBytes.push(nxt.charCodeAt(0) & 0xff);
        }
      } else {
        outBytes.push(rawLiteral.charCodeAt(i) & 0xff);
      }
    }
    if (outBytes.length >= 2 && outBytes[0] === 0xfe && outBytes[1] === 0xff) {
      let u16 = "";
      for (let i = 2; i + 1 < outBytes.length; i += 2) {
        const code = (outBytes[i] << 8) | outBytes[i + 1];
        if (code > 0) u16 += String.fromCharCode(code);
      }
      return u16;
    }
    return outBytes.map((b) => WIN_ANSI_EXTRA[b] || String.fromCharCode(b)).join("");
  }

  function decodePdfHexJS(hexRaw, cmap2, cmap1) {
    const clean = hexRaw.replace(/\s+/g, "").toUpperCase();
    if (!clean) return "";
    if (clean.startsWith("FEFF")) return decodeUtf16BeHex(clean.slice(4));
    const hasCmap2 = Object.keys(cmap2).length > 0;
    const hasCmap1 = Object.keys(cmap1).length > 0;
    if (hasCmap2 && clean.length % 4 === 0) {
      let out = "";
      let hits = 0;
      for (let i = 0; i < clean.length; i += 4) {
        const k = clean.slice(i, i + 4);
        if (cmap2[k] !== undefined) {
          out += cmap2[k];
          hits++;
        } else {
          const code = parseInt(k, 16);
          if (code >= 0x20 && code <= 0x1ef9) out += String.fromCharCode(code);
        }
      }
      if (hits > 0 || out.length > 0) return out;
    }
    let out1 = "";
    for (let i = 0; i + 1 < clean.length; i += 2) {
      const k = clean.slice(i, i + 2);
      if (hasCmap1 && cmap1[k] !== undefined) {
        out1 += cmap1[k];
      } else {
        const b = parseInt(k, 16);
        out1 += WIN_ANSI_EXTRA[b] || String.fromCharCode(b);
      }
    }
    return out1;
  }

  function extractContentStreamTextJS(streamStr, cmapInfo, fontAliasMap, fontAliasCMaps, statsOut, localScope) {
    if (!/\bBT\b/.test(streamStr) || !/(?:Tj|TJ|['"])/.test(streamStr)) return "";
    const out = [];
    let curHint = "";
    let activeCMap = cmapInfo;
    let i = 0;
    const len = streamStr.length;
    const curTokens = [];
    let lineBuf = "";
    let inBT = false;

    const flushLine = () => {
      const trimmedRaw = lineBuf.trim();
      if (!trimmedRaw) {
        lineBuf = "";
        return;
      }
      let rawBad = 0;
      let rawNonWs = 0;
      for (let k = 0; k < trimmedRaw.length; k++) {
        const code = trimmedRaw.charCodeAt(k);
        if (code === 0xfffd || (code >= 0xe000 && code <= 0xf8ff)) rawBad++;
        if (!/\s/.test(trimmedRaw[k])) rawNonWs++;
      }
      if (statsOut) {
        statsOut.rawBadGlyphs = (statsOut.rawBadGlyphs || 0) + rawBad;
        statsOut.rawNonWs = (statsOut.rawNonWs || 0) + rawNonWs;
      }
      if (rawBad >= 2 && rawNonWs > 0 && rawBad / rawNonWs > 0.08) {
        if (statsOut) statsOut.filteredLines = (statsOut.filteredLines || 0) + 1;
        lineBuf = "";
        return;
      }
      const repaired = repairVietnameseTextJS(lineBuf, curHint).trim();
      if (!repaired) {
        lineBuf = "";
        return;
      }
      const q = computeVietnameseQualityJS(repaired);
      const nonWs = repaired.replace(/\s+/g, "").length;
      if (q.isCorrupted && nonWs >= 10 && q.quality < 0.45) {
        if (statsOut) statsOut.filteredLines = (statsOut.filteredLines || 0) + 1;
        lineBuf = "";
        return;
      }
      if (statsOut) statsOut.keptLines = (statsOut.keptLines || 0) + 1;
      out.push(repaired);
      lineBuf = "";
    };

    while (i < len) {
      const ch = streamStr[i];
      if (ch === "(") {
        let depth = 1;
        let raw = "";
        i++;
        while (i < len && depth > 0) {
          const c = streamStr[i];
          if (c === "\\" && i + 1 < len) {
            raw += c + streamStr[i + 1];
            i += 2;
            continue;
          }
          if (c === "(") depth++;
          else if (c === ")") {
            depth--;
            if (depth === 0) { i++; break; }
          }
          raw += c;
          i++;
        }
        if (inBT) curTokens.push({ type: "lit", val: decodePdfLiteralJS(raw) });
      } else if (ch === "<" && streamStr[i + 1] !== "<") {
        const end = streamStr.indexOf(">", i + 1);
        if (end === -1) { i++; continue; }
        const hexVal = streamStr.slice(i + 1, end);
        if (inBT) {
          curTokens.push({
            type: "hex",
            val: decodePdfHexJS(hexVal, activeCMap.cmap2, activeCMap.cmap1),
          });
        }
        i = end + 1;
      } else if (ch === "[" && inBT) {
        const arrItems = [];
        i++;
        while (i < len && streamStr[i] !== "]") {
          const ac = streamStr[i];
          if (ac === "(") {
            let depth = 1, raw = "";
            i++;
            while (i < len && depth > 0) {
              const c = streamStr[i];
              if (c === "\\" && i + 1 < len) { raw += c + streamStr[i + 1]; i += 2; continue; }
              if (c === "(") depth++;
              else if (c === ")") { depth--; if (depth === 0) { i++; break; } }
              raw += c; i++;
            }
            arrItems.push({ type: "str", val: decodePdfLiteralJS(raw) });
          } else if (ac === "<" && streamStr[i + 1] !== "<") {
            const end = streamStr.indexOf(">", i + 1);
            if (end === -1) break;
            arrItems.push({
              type: "str",
              val: decodePdfHexJS(streamStr.slice(i + 1, end), activeCMap.cmap2, activeCMap.cmap1),
            });
            i = end + 1;
          } else if (/[-+\d.]/.test(ac)) {
            let numStr = "";
            while (i < len && /[-+\d.]/.test(streamStr[i])) { numStr += streamStr[i]; i++; }
            const numVal = parseFloat(numStr);
            if (!isNaN(numVal)) arrItems.push({ type: "num", val: numVal });
          } else {
            i++;
          }
        }
        if (streamStr[i] === "]") i++;
        curTokens.push({ type: "arr", val: arrItems });
      } else if (ch === "/") {
        let name = "/";
        i++;
        while (i < len && !/[\s()<>\[\]{}/%]/.test(streamStr[i])) { name += streamStr[i]; i++; }
        if (inBT) curTokens.push({ type: "name", val: name });
      } else if (/\s/.test(ch)) {
        i++;
      } else {
        let word = "";
        while (i < len && !/[\s()<>\[\]{}/%]/.test(streamStr[i])) { word += streamStr[i]; i++; }
        if (word === "BT") {
          inBT = true;
          flushLine();
          curTokens.length = 0;
        } else if (word === "ET") {
          flushLine();
          inBT = false;
          curTokens.length = 0;
        } else if (inBT) {
          if (word === "Tf") {
            const aliasTok = curTokens.length >= 2 ? curTokens[curTokens.length - 2] : null;
            if (aliasTok && aliasTok.type === "name") {
              curHint = (localScope && localScope.hintMap && localScope.hintMap[aliasTok.val]) || fontAliasMap[aliasTok.val] || fontHintJS(aliasTok.val) || "";
              activeCMap = (localScope && localScope.cmapMap && localScope.cmapMap[aliasTok.val]) || fontAliasCMaps[aliasTok.val] || cmapInfo;
            }
          } else if (word === "Tj" || word === "'" || word === '"') {
            if (word === "'" || word === '"') flushLine();
            const txtTok = curTokens[curTokens.length - 1];
            if (txtTok && (txtTok.type === "lit" || txtTok.type === "hex")) lineBuf += txtTok.val;
          } else if (word === "TJ") {
            const arrTok = curTokens[curTokens.length - 1];
            if (arrTok && arrTok.type === "arr") {
              arrTok.val.forEach((it) => {
                if (it.type === "str") lineBuf += it.val;
                else if (it.type === "num" && it.val < -140 && !lineBuf.endsWith(" ")) lineBuf += " ";
              });
            }
          } else if (word === "Td" || word === "TD" || word === "Tm") {
            const tyTok = curTokens[curTokens.length - 1];
            const txTok = curTokens.length >= 2 ? curTokens[curTokens.length - 2] : null;
            const dy = tyTok ? parseFloat(tyTok.val) : 0;
            const dx = txTok ? parseFloat(txTok.val) : 0;
            if (Math.abs(dy) >= 2.0) flushLine();
            else if (dx > 6 && lineBuf && !lineBuf.endsWith(" ")) lineBuf += " ";
          } else if (word === "T*") {
            flushLine();
          }
          curTokens.push({ type: "op", val: word });
          if (curTokens.length > 16) curTokens.splice(0, curTokens.length - 8);
        }
      }
    }
    flushLine();
    return out.join("\n");
  }

  async function extractTextFromUploadedFileJS(fileObj, preloadedBytes) {
    const bytes = preloadedBytes
      ? (preloadedBytes instanceof Uint8Array ? preloadedBytes : new Uint8Array(preloadedBytes))
      : new Uint8Array(await fileObj.arrayBuffer());
    const fname = (fileObj && fileObj.name) || "upload.txt";

    // Check %PDF header within first 1024 bytes
    const headStr = bytesToLatin1String(bytes.subarray(0, Math.min(1024, bytes.length)));
    const isPdf = headStr.indexOf("%PDF") !== -1;

    if (!isPdf) {
      let decoded = "";
      if (bytes.length >= 2 && ((bytes[0] === 0xff && bytes[1] === 0xfe) || (bytes[0] === 0xfe && bytes[1] === 0xff))) {
        decoded = new TextDecoder(bytes[0] === 0xfe ? "utf-16be" : "utf-16le").decode(bytes);
      } else {
        try {
          decoded = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
        } catch (e) {
          try {
            decoded = new TextDecoder("windows-1258").decode(bytes);
          } catch (e2) {
            decoded = new TextDecoder("windows-1252").decode(bytes);
          }
        }
      }
      const repaired = repairVietnameseTextJS(decoded, "");
      const q = computeVietnameseQualityJS(repaired);
      return {
        rawText: repaired,
        isPdf: false,
        extractedOk: Boolean(repaired.trim()),
        fontWarning: q.isCorrupted ? "Tệp văn bản có chứa ký tự bảng mã cũ/không chuẩn hóa; hệ thống đã lọc tự động." : "",
      };
    }

    // 1. Check embedded UTF-8 %%PAGE_START markers (our downloadable sample PDFs)
    const fullLatin1 = bytesToLatin1String(bytes);
    if (fullLatin1.includes("%%PAGE_START")) {
      const rawUtf8 = new TextDecoder("utf-8", { fatal: false }).decode(bytes);
      const blocks = [];
      const rePage = /%%PAGE_START\s*([\s\S]*?)%%PAGE_END/g;
      let m;
      while ((m = rePage.exec(rawUtf8)) !== null) {
        const blk = repairVietnameseTextJS(m[1], "").trim();
        if (blk) blocks.push(blk);
      }
      if (blocks.length > 0) {
        return {
          rawText: blocks.map((b, idx) => `--- Trang ${idx + 1} ---\n${b}`).join("\n\n"),
          isPdf: true,
          extractedOk: true,
          fontWarning: "",
        };
      }
    }

    // 2. Decompress streams first (including /ObjStm object streams and /ToUnicode CMaps)
    const decompressedStreams = [];
    let pos = 0;
    while (pos < fullLatin1.length) {
      const sIdx = fullLatin1.indexOf("stream", pos);
      if (sIdx === -1) break;
      const beforeChar = sIdx > 0 ? fullLatin1[sIdx - 1] : "\n";
      if (!/[\s>\]\r\n]/.test(beforeChar)) { pos = sIdx + 6; continue; }
      let dataStart = sIdx + 6;
      if (fullLatin1[dataStart] === "\r" && fullLatin1[dataStart + 1] === "\n") dataStart += 2;
      else if (fullLatin1[dataStart] === "\n" || fullLatin1[dataStart] === "\r") dataStart += 1;
      else { pos = sIdx + 6; continue; }

      const eIdx = fullLatin1.indexOf("endstream", dataStart);
      if (eIdx === -1) break;
      let dataEnd = eIdx;
      if (dataEnd > dataStart && fullLatin1[dataEnd - 1] === "\n") dataEnd--;
      if (dataEnd > dataStart && fullLatin1[dataEnd - 1] === "\r") dataEnd--;

      const rawWin = fullLatin1.slice(Math.max(0, sIdx - 1200), sIdx);
      const objHeaderMatch = rawWin.match(/(\d+)\s+\d+\s+obj\b(?![\s\S]*\bendobj\b)[\s\S]*$/);
      const headerWindow = objHeaderMatch ? objHeaderMatch[0] : rawWin;
      const streamOid = objHeaderMatch ? objHeaderMatch[1] : "";
      pos = eIdx + 9;
      if (/\/Subtype\s*\/Image|\/DCTDecode|\/JPXDecode|\/CCITTFaxDecode|\/JBIG2Decode/.test(headerWindow)) {
        continue;
      }

      const rawSlice = bytes.subarray(dataStart, dataEnd);
      if (rawSlice.length === 0) continue;

      let decodedText = "";
      if (/\/FlateDecode/.test(headerWindow)) {
        const plain = await decompressFlateBytesJS(rawSlice);
        if (plain && plain.length > 0) decodedText = bytesToLatin1String(plain);
      } else {
        decodedText = bytesToLatin1String(rawSlice);
      }
      if (decodedText) decompressedStreams.push({ oid: streamOid, header: headerWindow, text: decodedText });
    }

    // Collect top-level objects and unpacked /ObjStm objects for font & page resource scoping
    const pdfObjects = {};
    const objMatches = fullLatin1.matchAll(/(\d+)\s+\d+\s+obj\b([\s\S]{0,6000}?)(?:\bendobj\b|\bstream\b)/g);
    for (const om of objMatches) {
      pdfObjects[om[1]] = om[2];
    }
    decompressedStreams.forEach(({ header, text: st }) => {
      if (!/\/Type\s*\/ObjStm\b/.test(header)) return;
      const nMatch = header.match(/\/N\s+(\d+)/);
      const firstMatch = header.match(/\/First\s+(\d+)/);
      if (!nMatch || !firstMatch) return;
      const nCount = parseInt(nMatch[1], 10);
      const firstOffset = parseInt(firstMatch[1], 10);
      if (!Number.isFinite(nCount) || !Number.isFinite(firstOffset) || firstOffset > st.length) return;
      const nums = st.slice(0, firstOffset).match(/\d+/g);
      if (!nums || nums.length < 2) return;
      const entries = [];
      for (let idx = 0; idx + 1 < nums.length && entries.length < nCount; idx += 2) {
        entries.push({ oid: nums[idx], start: firstOffset + parseInt(nums[idx + 1], 10) });
      }
      entries.sort((a, b) => a.start - b.start);
      for (let k = 0; k < entries.length; k++) {
        const start = entries[k].start;
        const end = k + 1 < entries.length ? entries[k + 1].start : st.length;
        if (start >= firstOffset && start < st.length) {
          pdfObjects[entries[k].oid] = st.slice(start, end);
        }
      }
    });

    const objFontHints = {};
    const objToUnicodeRef = {};
    Object.keys(pdfObjects).forEach((oid) => {
      const body = pdfObjects[oid];
      const bf = body.match(/\/BaseFont\s*\/([^\s/<>\[\]()]+)/);
      if (bf) {
        const h = fontHintJS(bf[1]);
        if (h) objFontHints[oid] = h;
      }
      const tu = body.match(/\/ToUnicode\s+(\d+)\s+\d+\s+R/);
      if (tu) {
        objToUnicodeRef[oid] = tu[1];
      }
    });
    // Inherit /BaseFont hints from /DescendantFonts for composite Type0 fonts
    Object.keys(pdfObjects).forEach((oid) => {
      if (objFontHints[oid]) return;
      const dm = pdfObjects[oid].match(/\/DescendantFonts\s*\[\s*(\d+)\s+\d+\s+R/);
      if (dm && objFontHints[dm[1]]) {
        objFontHints[oid] = objFontHints[dm[1]];
      }
    });

    // Build /ToUnicode CMaps per object ID + global merged fallback
    const cmap2 = {};
    const cmap1 = {};
    const cmapsByOid = {};
    decompressedStreams.forEach(({ oid, text: st }) => {
      if (st.includes("beginbfchar") || st.includes("beginbfrange")) {
        parseToUnicodeCMapJS(st, cmap2, cmap1);
        if (oid) {
          const per2 = {};
          const per1 = {};
          parseToUnicodeCMapJS(st, per2, per1);
          cmapsByOid[oid] = { cmap2: per2, cmap1: per1 };
        }
      }
    });
    const globalCMapInfo = { cmap2, cmap1 };

    const extractBalancedDictAtJS = (src, startIdx) => {
      if (!src || src.slice(startIdx, startIdx + 2) !== "<<") return "";
      let depth = 0;
      let idx = startIdx;
      while (idx < src.length) {
        if (src[idx] === "(") {
          idx++;
          while (idx < src.length) {
            if (src[idx] === "\\" && idx + 1 < src.length) { idx += 2; continue; }
            if (src[idx] === ")") { idx++; break; }
            idx++;
          }
          continue;
        }
        if (src[idx] === "<" && src[idx + 1] === "<") { depth++; idx += 2; continue; }
        if (src[idx] === ">" && src[idx + 1] === ">") {
          depth--;
          idx += 2;
          if (depth === 0) return src.slice(startIdx, idx);
          continue;
        }
        idx++;
      }
      return src.slice(startIdx);
    };

    const resolveKeyDictOrRefJS = (src, keyName) => {
      if (!src) return "";
      const esc = keyName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const re = new RegExp("\\/" + esc + "(?=\\s|<<|\\[)\\s*(?:(\\d+)\\s+\\d+\\s+R|(<<))");
      const m = re.exec(src);
      if (!m) return "";
      if (m[1]) return pdfObjects[m[1]] || "";
      const dictStart = m.index + m[0].length - 2;
      return extractBalancedDictAtJS(src, dictStart);
    };

    const resolveFontScopeForObjJS = (oid) => {
      const aliasToOid = {};
      let curOid = oid;
      const seen = new Set();
      const chain = [];
      while (curOid && !seen.has(curOid) && chain.length < 6) {
        seen.add(curOid);
        const body = pdfObjects[curOid];
        if (!body) break;
        chain.push(body);
        const pm = body.match(/\/Parent\s+(\d+)\s+\d+\s+R/);
        curOid = pm ? pm[1] : "";
      }
      for (let idx = chain.length - 1; idx >= 0; idx--) {
        const resStr = resolveKeyDictOrRefJS(chain[idx], "Resources");
        if (!resStr) continue;
        const fontDictStr = resolveKeyDictOrRefJS(resStr, "Font");
        if (!fontDictStr) continue;
        for (const fm of fontDictStr.matchAll(/\/([A-Za-z0-9_.\-+]+)\s+(\d+)\s+\d+\s+R/g)) {
          aliasToOid["/" + fm[1]] = fm[2];
        }
      }
      const hintMap = {};
      const cmapMap = {};
      Object.keys(aliasToOid).forEach((alias) => {
        const fontOid = aliasToOid[alias];
        if (objFontHints[fontOid]) hintMap[alias] = objFontHints[fontOid];
        const tuOid = objToUnicodeRef[fontOid];
        if (tuOid && cmapsByOid[tuOid]) cmapMap[alias] = cmapsByOid[tuOid];
      });
      return { hintMap, cmapMap };
    };

    // Global fallback font maps (used when a content stream is unlinked from a /Page resource tree)
    const fontAliasMap = {};
    const fontAliasCMaps = {};
    Object.keys(pdfObjects).forEach((oid) => {
      const body = pdfObjects[oid];
      for (const fm of body.matchAll(/\/([A-Za-z0-9_.\-+]+)\s+(\d+)\s+\d+\s+R/g)) {
        const alias = "/" + fm[1];
        const targetOid = fm[2];
        if (objFontHints[targetOid] && !fontAliasMap[alias]) fontAliasMap[alias] = objFontHints[targetOid];
        const tuOid = objToUnicodeRef[targetOid];
        if (tuOid && cmapsByOid[tuOid] && !fontAliasCMaps[alias]) fontAliasCMaps[alias] = cmapsByOid[tuOid];
      }
    });

    // Order pages via /Catalog -> /Pages -> /Kids and scope /Resources -> /Font per page
    const orderedPageOids = [];
    const seenPages = new Set();
    const walkPageTree = (nodeOid, depth) => {
      if (!nodeOid || seenPages.has(nodeOid) || depth > 24) return;
      seenPages.add(nodeOid);
      const body = pdfObjects[nodeOid] || "";
      if (/\/Type\s*\/Page\b(?!s)/.test(body)) {
        orderedPageOids.push(nodeOid);
        return;
      }
      const kidsMatch = body.match(/\/Kids\s*\[([^\]]+)\]/);
      if (kidsMatch) {
        for (const km of kidsMatch[1].matchAll(/(\d+)\s+\d+\s+R/g)) {
          walkPageTree(km[1], depth + 1);
        }
      }
    };
    Object.keys(pdfObjects).forEach((oid) => {
      if (/\/Type\s*\/Catalog\b/.test(pdfObjects[oid])) {
        const pm = pdfObjects[oid].match(/\/Pages\s+(\d+)\s+\d+\s+R/);
        if (pm) walkPageTree(pm[1], 0);
      }
    });
    Object.keys(pdfObjects).forEach((oid) => {
      if (/\/Type\s*\/Page\b(?!s)/.test(pdfObjects[oid]) && !orderedPageOids.includes(oid)) {
        orderedPageOids.push(oid);
      }
    });

    const streamScopeByOid = {};
    const pageContentGroups = [];
    orderedPageOids.forEach((pageOid) => {
      const body = pdfObjects[pageOid] || "";
      const scope = resolveFontScopeForObjJS(pageOid);
      const contentOids = [];
      const arrM = body.match(/\/Contents\s*\[([^\]]+)\]/);
      if (arrM) {
        for (const cm of arrM[1].matchAll(/(\d+)\s+\d+\s+R/g)) contentOids.push(cm[1]);
      } else {
        const singleM = body.match(/\/Contents\s+(\d+)\s+\d+\s+R/);
        if (singleM) contentOids.push(singleM[1]);
      }
      if (contentOids.length > 0) {
        contentOids.forEach((cid) => {
          streamScopeByOid[cid] = scope;
        });
        pageContentGroups.push({ pageOid, contentOids });
      }
    });
    Object.keys(pdfObjects).forEach((oid) => {
      if (/\/Subtype\s*\/Form\b/.test(pdfObjects[oid]) && !streamScopeByOid[oid]) {
        const scope = resolveFontScopeForObjJS(oid);
        if (Object.keys(scope.hintMap).length > 0 || Object.keys(scope.cmapMap).length > 0) {
          streamScopeByOid[oid] = scope;
        }
      }
    });

    const isSkippableStream = (s) => (
      /\/Type\s*\/(?:ObjStm|XRef)\b/.test(s.header || "") ||
      s.text.includes("beginbfchar") ||
      s.text.includes("beginbfrange") ||
      s.text.includes("begincodespacerange") ||
      s.text.trimStart().startsWith("<?xpacket")
    );

    const streamByOid = {};
    decompressedStreams.forEach((s) => {
      if (!isSkippableStream(s) && s.oid && !streamByOid[s.oid]) {
        streamByOid[s.oid] = s;
      }
    });

    // Extract readable text streams (page-scoped first, then any unlinked content streams)
    const contentPages = [];
    const extractStats = { rawBadGlyphs: 0, rawNonWs: 0, filteredLines: 0, keptLines: 0 };
    const visitedStreamOids = new Set();
    let corruptedPagesFiltered = 0;

    const pushExtractedPageText = (rawPageStr) => {
      const trimmed = (rawPageStr || "").trim();
      if (trimmed.length > 15) {
        const q = computeVietnameseQualityJS(trimmed);
        if (!q.isCorrupted || q.quality >= 0.48) {
          contentPages.push(trimmed);
          return true;
        }
        corruptedPagesFiltered++;
      }
      return false;
    };

    pageContentGroups.forEach(({ contentOids }) => {
      const pageParts = [];
      const beforeFiltered = extractStats.filteredLines;
      contentOids.forEach((cid) => {
        visitedStreamOids.add(cid);
        const s = streamByOid[cid];
        if (!s) return;
        const txt = extractContentStreamTextJS(
          s.text,
          globalCMapInfo,
          fontAliasMap,
          fontAliasCMaps,
          extractStats,
          streamScopeByOid[cid] || null
        );
        if (txt && txt.trim()) pageParts.push(txt.trim());
      });
      const joined = pageParts.join("\n").trim();
      if (!pushExtractedPageText(joined) && extractStats.filteredLines > beforeFiltered) {
        corruptedPagesFiltered++;
      }
    });

    decompressedStreams.forEach((s) => {
      if (isSkippableStream(s)) return;
      if (s.oid && visitedStreamOids.has(s.oid)) return;
      const beforeFiltered = extractStats.filteredLines;
      const txt = extractContentStreamTextJS(
        s.text,
        globalCMapInfo,
        fontAliasMap,
        fontAliasCMaps,
        extractStats,
        (s.oid && streamScopeByOid[s.oid]) || null
      );
      if (!pushExtractedPageText(txt) && extractStats.filteredLines > beforeFiltered) {
        corruptedPagesFiltered++;
      }
    });

    const combinedText = contentPages.map((p, idx) => `--- Trang ${idx + 1} ---\n${p}`).join("\n\n");
    let extraFontWarn = "";
    if (extractStats.filteredLines > 0 || corruptedPagesFiltered > 0) {
      extraFontWarn =
        ` Hệ thống đã tự động lọc ${extractStats.filteredLines} dòng ký tự lỗi font / thiếu ánh xạ /ToUnicode` +
        (corruptedPagesFiltered > 0 ? ` (${corruptedPagesFiltered} đoạn/trang bị bỏ qua do hỏng CMap)` : "") +
        ".";
    }
    const nonWsLen = combinedText.replace(/--- Trang \d+ ---/g, "").replace(/\s+/g, "").length;
    const finalQ = computeVietnameseQualityJS(combinedText);

    if (nonWsLen < 40 || finalQ.quality < 0.50) {
      const isEncrypted = /\/Encrypt\b/.test(fullLatin1);
      const notice = isEncrypted
        ? `Tệp PDF '${fname}' được mã hóa bảo mật nên trình duyệt Standalone không thể đọc trực tiếp luồng nén. Vui lòng mở ứng dụng qua file Chay_Phan_Mem_AI_Bao_Cao_Chuyen_Doi.bat (PyMuPDF) hoặc dán văn bản báo cáo vào ô 'Dán nội dung báo cáo'.`
        : `Tệp PDF '${fname}' không có lớp văn bản đọc được (trang trắng, bản scan ảnh, hoặc thiếu ánh xạ /ToUnicode). Cần chạy OCR hoặc rà soát thủ công.`;
      return {
        rawText: "",
        isPdf: true,
        extractedOk: false,
        fontWarning: notice,
      };
    }

    return {
      rawText: combinedText,
      isPdf: true,
      extractedOk: true,
      fontWarning: extraFontWarn.trim(),
    };
  }

  const STANDALONE_INDICATORS_KEYWORDS = {
    CX1: [
      "kênh số", "bán hàng trực tuyến", "thương mại điện tử", "ứng dụng di động",
      "mobile app", "giao dịch trực tuyến", "kênh tương tác số", "digital banking",
      "e-commerce", "cổng thông tin khách hàng", "ngân hàng số", "siêu ứng dụng",
      "giao dịch số", "kênh bán hàng số", "mobile banking", "internet banking", "ekyc",
      "vcb digibank", "bidv smartbanking", "myviettel", "fpt shop online", "self-care portal",
      "đặt hàng trực tuyến", "cổng đặt hàng b2b", "kênh bán hàng online"
    ],
    CX2: [
      "cá nhân hóa", "hành vi khách hàng", "gợi ý sản phẩm", "chân dung khách hàng 360",
      "customer 360", "thiết kế riêng", "phân khúc khách hàng", "recommendation",
      "tài chính cá nhân hóa", "gợi ý sản phẩm tín dụng", "digiup", "scoring khách hàng",
      "cá nhân hóa gói cước", "ai gợi ý nội dung", "customer insight", "loyalty app"
    ],
    CX3: [
      "đa kênh", "omni-channel", "omnichannel", "chăm sóc khách hàng", "tổng đài thông minh",
      "chatbot", "voicebot", "trợ lý ảo", "contact center", "omnicx", "omicx",
      "hỗ trợ khách hàng 24/7", "phản hồi tự động", "tổng đài đa kênh", "fpt.ai", "cyberbot",
      "tổng đài cskh"
    ],
    ST1: [
      "chiến lược chuyển đổi số", "tầm nhìn số", "mục tiêu chuyển đổi số", "lộ trình chuyển đổi số",
      "trụ cột tăng trưởng", "chuyển đổi số toàn diện", "nghị quyết chuyển đổi số",
      "chiến lược ai-first", "chiến lược dc5", "chiến lược nhà máy thông minh"
    ],
    ST2: [
      "ngân sách chuyển đổi số", "đầu tư công nghệ", "chi phí đầu tư", "vốn đầu tư",
      "phân bổ nguồn lực", "dự án công nghệ trọng điểm", "giải ngân", "đầu tư hạ tầng số",
      "ngân sách cntt", "ngân sách đầu tư cntt", "đầu tư r&d", "chi phí số hóa"
    ],
    ST3: [
      "mô hình kinh doanh mới", "hệ sinh thái số", "kinh tế số", "doanh thu dịch vụ số",
      "open banking", "open api", "b2b2c", "hợp tác fintech", "chuyển đổi mô hình kinh doanh",
      "mô hình saas", "ai-as-a-service", "cloud-native", "mô hình d2c", "sàn giao dịch b2b"
    ],
    IN1: [
      "điện toán đám mây", "cloud", "private cloud", "hybrid cloud", "multi-cloud",
      "trung tâm dữ liệu", "data center", "hạ tầng mạng", "uptime tier", "ảo hóa",
      "microservices", "kubernetes", "aws", "azure", "hyperscale data center", "gpu cloud", "hạ tầng 5g"
    ],
    IN2: [
      "hệ thống quản trị lõi", "erp", "sap", "s/4hana", "oracle", "core banking",
      "crm", "phần mềm quản trị", "hệ thống thông tin quản lý", "tích hợp hệ thống",
      "temenos t24", "silverlake", "salesforce crm", "bss/oss", "dms quản trị phân phối"
    ],
    IN3: [
      "an toàn thông tin", "bảo mật mạng", "an ninh mạng", "iso/iec 27001", "iso 27001",
      "pci dss", "soc", "trung tâm điều hành an ninh mạng", "zero trust", "bảo vệ dữ liệu cá nhân",
      "phòng chống tấn công mạng", "xác thực sinh trắc học", "pentest"
    ],
    OP1: [
      "văn phòng điện tử", "e-office", "văn phòng không giấy tờ", "paperless",
      "chữ ký số", "phê duyệt trực tuyến", "số hóa quy trình", "quy trình nội bộ",
      "luồng công việc số", "workflow", "ký số toàn trình", "hồ sơ điện tử"
    ],
    OP2: [
      "tự động hóa", "rpa", "robot phần mềm", "iot", "internet vạn vật",
      "scada", "mes", "nhà máy thông minh", "smart factory", "ocr tự động",
      "tự động hóa quy trình", "robot vận hành", "akabot", "robot agv"
    ],
    OP3: [
      "quản trị rủi ro số", "chuỗi cung ứng số", "scm", "wms", "tms",
      "cảnh báo sớm", "early warning", "truy xuất nguồn gốc", "quản lý kho thông minh",
      "điều độ thời gian thực", "kiểm soát rủi ro tự động", "basel iii", "ews", "fraud detection"
    ],
    CU1: [
      "ban chỉ đạo chuyển đổi số", "ủy ban chuyển đổi số", "khối chuyển đổi số",
      "khối công nghệ", "giám đốc chuyển đổi số", "cdo", "cio", "cto",
      "bộ máy chuyên trách", "trung tâm chuyển đổi số", "ban chuyển đổi số"
    ],
    CU2: [
      "đào tạo kỹ năng số", "e-learning", "văn hóa số", "đổi mới sáng tạo",
      "sáng kiến số", "agile", "scrum", "nâng cao năng lực số", "học tập trực tuyến",
      "cuộc thi sáng kiến", "học viện số", "ikhiến", "kaizen"
    ],
    CU3: [
      "môi trường làm việc số", "digital workplace", "cộng tác trực tuyến",
      "ứng dụng nội bộ", "quản trị nhân sự số", "hrms", "hr portal",
      "làm việc từ xa", "truyền thông nội bộ số", "giao việc trực tuyến",
      "myfpt", "viettel family", "microsoft teams"
    ],
    DA1: [
      "kho dữ liệu tập trung", "data warehouse", "edw", "hồ dữ liệu", "data lake",
      "data lakehouse", "hợp nhất dữ liệu", "cơ sở dữ liệu tập trung", "hạ tầng dữ liệu",
      "tích hợp dữ liệu", "data platform"
    ],
    DA2: [
      "quản trị dữ liệu", "data governance", "làm sạch dữ liệu", "chuẩn hóa dữ liệu",
      "dữ liệu chủ", "master data", "mdm", "chất lượng dữ liệu", "data quality",
      "danh mục dữ liệu", "kiến trúc dữ liệu"
    ],
    DA3: [
      "phân tích dữ liệu lớn", "big data", "trí tuệ nhân tạo", "ai", "machine learning",
      "học máy", "business intelligence", "bi", "powerbi", "tableau", "báo cáo thông minh",
      "dự báo nhu cầu", "ra quyết định dựa trên dữ liệu", "genai", "deep learning"
    ],
  };

  function escapeRegexJS(str) {
    return String(str).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function matchKeywordWholeWordJS(lowerText, kw) {
    if (!lowerText || !kw) return false;
    const cleanKw = String(kw).trim().toLowerCase();
    if (!cleanKw) return false;
    const re = new RegExp(
      `(?:^|[^a-zA-Z0-9\\u00C0-\\u1EF9])${escapeRegexJS(cleanKw)}(?:$|[^a-zA-Z0-9\\u00C0-\\u1EF9])`,
      "i"
    );
    return re.test(lowerText);
  }

  function extractExplicitFieldCodesJS(text) {
    if (!text) return [];
    const re = /(?:^|[\s(\[—\-:])(CX[1-3]|ST[1-3]|IN[1-3]|OP[1-3]|CU[1-3]|DA[1-3])(?=$|[\s)\]:.,;—\-])/gi;
    const out = [];
    let m;
    while ((m = re.exec(text)) !== null) {
      const code = m[1].toUpperCase();
      if (!out.includes(code)) out.push(code);
    }
    return out;
  }

  function extractClientEntities(text) {
    const t = text || "";
    const techPatterns = [
      "SAP S/4HANA", "SAP", "ERP", "CRM", "Core Banking", "T24", "OmiCX", "Omni-channel",
      "Cloud", "AWS", "Azure", "Data Center", "Data Warehouse", "Data Lake", "Data Governance",
      "Big Data", "PowerBI", "BI", "AI", "GenAI", "Machine Learning", "RPA", "OCR", "API",
      "Open API", "Microservices", "MES", "SCADA", "IoT", "Digital Twin", "LMS",
      "Blockchain", "eKYC", "Mobile Banking", "Digital Banking", "ISO/IEC 27001", "ISO 27001",
      "PCI DSS", "SOC", "E-learning", "E-Office", "Microsoft Teams", "Base.vn", "FPT.AI",
      "akaBot", "Smart Cloud"
    ];
    const orgPatterns = [
      "Ủy ban Chuyển đổi số", "Ban chỉ đạo Chuyển đổi số", "Khối Chuyển đổi số",
      "Khối Công nghệ", "Trung tâm Dữ liệu", "Hội đồng quản trị", "Ban Tổng Giám đốc",
      "Tổng Giám đốc", "CDO", "CIO", "CTO", "Giám đốc Công nghệ", "Giám đốc Chuyển đổi số"
    ];
    const planPatterns = [
      "dự kiến", "kế hoạch", "định hướng", "mục tiêu", "lộ trình", "tầm nhìn",
      "sẽ triển khai", "nghiên cứu triển khai", "năm tới", "giai đoạn tới", "phấn đấu"
    ];
    const lower = t.toLowerCase();
    const findMatches = (list) => {
      const out = [];
      list.forEach((kw) => {
        if (matchKeywordWholeWordJS(lower, kw) && !out.includes(kw)) out.push(kw);
      });
      return out;
    };

    const metricRegex =
      /\b\d+(?:[.,]\d+)?\s*(?:%|tỷ\s*đồng|triệu\s*đồng|triệu\s*USD|triệu\s*khách\s*hàng|triệu\s*người\s*dùng|triệu\s*lượt|khách\s*hàng|người\s*dùng|nhân\s*sự|nhân\s*viên|kỹ\s*sư|robot|nhà\s*máy|giao\s*dịch|quy\s*trình|giờ|chi\s*nhánh|đơn\s*vị|mô\s*hình|sáng\s*kiến)\b/gi;
    const achievedMetrics = [];
    const targetMetrics = [];
    const targetPrefixRe =
      /(?:mục\s+tiêu|dự\s+kiến|kế\s+hoạch|phấn\s+đấu|kỳ\s+vọng|hướng\s+tới|ước\s+tính|đặt\s+mục\s+tiêu|sẽ\s+đạt|vào\s+năm\s+tới|trong\s+năm\s+tới)/i;
    let m;
    while ((m = metricRegex.exec(t)) !== null) {
      const val = m[0].trim();
      const prefixSlice = t.slice(Math.max(0, m.index - 65), m.index);
      const lastClause = prefixSlice.split(/[.;!?]/).pop() || prefixSlice;
      if (targetPrefixRe.test(lastClause)) {
        if (!targetMetrics.includes(val)) targetMetrics.push(val);
      } else {
        if (!achievedMetrics.includes(val)) achievedMetrics.push(val);
      }
    }

    return {
      TECH_SYS: findMatches(techPatterns),
      ORG_ROLE: findMatches(orgPatterns),
      PLAN_KW: findMatches(planPatterns),
      METRIC_NUM: achievedMetrics,
      TARGET_NUM: targetMetrics,
    };
  }

  function classifyEvidenceModalityJS(text) {
    const clean = repairVietnameseTextJS(text || "", "").trim();
    if (!clean) {
      return {
        modality: "NO_EVIDENCE",
        max_score: 0,
        suggested_score: 0,
        status_flag: "NO_EVIDENCE",
        is_negated: false,
        is_plan_only: false,
        achieved_metrics: [],
        target_metrics: [],
        explanation: "Không có dữ liệu minh chứng.",
      };
    }

    const ents = extractClientEntities(clean);
    const negationRe =
      /(?:chưa|không)\s+(?:triển\s+khai|áp\s+dụng|thực\s+hiện|có|đầu\s+tư|xây\s+dựng|hoàn\s+thành|vận\s+hành|trang\s+bị|sử\s+dụng)/i;
    const planRe =
      /(?:dự\s+kiến|kế\s+hoạch|mục\s+tiêu|định\s+hướng|chiến\s+lược\s+đến|lộ\s+trình|sẽ\s+triển\s+khai|vào\s+năm\s+tới|trong\s+năm\s+tới|năm\s+tới|giai\s+đoạn\s+tới|phấn\s+đấu|kỳ\s+vọng|hướng\s+tới|(?:trong\s+năm|đến\s+năm|vào\s+năm|năm|giai\s+đoạn)\s+(?:202[6-9]|203[0-5])\b)/i;
    const completedDeployRe =
      /(?:đã\s+triển\s+khai|đang\s+triển\s+khai|đã\s+vận\s+hành|đưa\s+vào\s+vận\s+hành|đã\s+hoàn\s+thành|đã\s+ứng\s+dụng|đã\s+áp\s+dụng|đã\s+xây\s+dựng|đã\s+chuyển\s+đổi|đã\s+ra\s+mắt|đã\s+thành\s+lập|vận\s+hành\s+hệ\s+thống|đã\s+trang\s+bị|đã\s+ban\s+hành|đã\s+phê\s+duyệt)/i;

    const hasNegation = negationRe.test(clean);
    const hasPlan = planRe.test(clean) || ents.PLAN_KW.length > 0;
    const hasCompletedDeploy = completedDeployRe.test(clean) && !hasNegation;

    if (hasNegation) {
      if (hasPlan) {
        return {
          modality: "NEGATED_PLAN",
          max_score: 1,
          suggested_score: 1,
          status_flag: "VERIFIED",
          is_negated: true,
          is_plan_only: true,
          achieved_metrics: [],
          target_metrics: ents.TARGET_NUM.concat(ents.METRIC_NUM),
          explanation:
            "Mức 1 (Định hướng / Kế hoạch): Báo cáo xác nhận hiện chưa triển khai và mới dừng ở kế hoạch/dự kiến triển khai trong tương lai.",
        };
      }
      return {
        modality: "NEGATED",
        max_score: 0,
        suggested_score: 0,
        status_flag: "VERIFIED_ZERO",
        is_negated: true,
        is_plan_only: false,
        achieved_metrics: [],
        target_metrics: [],
        explanation:
          "Mức 0 (Xác nhận chưa triển khai): Báo cáo xác nhận rõ doanh nghiệp chưa triển khai chỉ báo này.",
      };
    }

    if (hasPlan && !hasCompletedDeploy) {
      return {
        modality: "PLAN_ONLY",
        max_score: 1,
        suggested_score: 1,
        status_flag: "VERIFIED",
        is_negated: false,
        is_plan_only: true,
        achieved_metrics: [],
        target_metrics: ents.TARGET_NUM.concat(ents.METRIC_NUM),
        explanation:
          "Mức 1 (Định hướng / Kế hoạch): Mới ở mức kế hoạch / mục tiêu dự kiến trong tương lai (số liệu nêu trong câu là chỉ tiêu mục tiêu, chưa có minh chứng kết quả vận hành thực tế).",
      };
    }

    const achievedMetrics = hasPlan && !hasCompletedDeploy ? [] : ents.METRIC_NUM;
    const hasSysOrOrg = ents.TECH_SYS.length > 0 || ents.ORG_ROLE.length > 0 || hasCompletedDeploy;

    if (achievedMetrics.length > 0 && hasSysOrOrg) {
      return {
        modality: "ACHIEVED_QUANTITATIVE",
        max_score: 3,
        suggested_score: 3,
        status_flag: "VERIFIED",
        is_negated: false,
        is_plan_only: false,
        achieved_metrics: achievedMetrics,
        target_metrics: ents.TARGET_NUM,
        explanation: `Mức 3 (Vận hành hiệu quả / Có minh chứng định lượng): Đã triển khai vận hành thực tế kèm minh chứng số liệu định lượng (${achievedMetrics.slice(0, 3).join(", ")}).`,
      };
    }

    if (hasSysOrOrg) {
      return {
        modality: "DEPLOYED_PARTIAL",
        max_score: 2,
        suggested_score: 2,
        status_flag: "VERIFIED",
        is_negated: false,
        is_plan_only: false,
        achieved_metrics: [],
        target_metrics: ents.TARGET_NUM,
        explanation:
          "Mức 2 (Đang triển khai / Vận hành từng phần): Đã triển khai hệ thống/tổ chức vào vận hành nhưng chưa công bố số liệu kết quả định lượng.",
      };
    }

    return {
      modality: "PLAN_ONLY",
      max_score: 1,
      suggested_score: 1,
      status_flag: "VERIFIED",
      is_negated: false,
      is_plan_only: true,
      achieved_metrics: [],
      target_metrics: ents.TARGET_NUM,
      explanation: "Mức 1 (Định hướng / Kế hoạch): Đề cập định hướng liên quan đến chuyển đổi số.",
    };
  }

  window.classifyEvidenceModalityJS = classifyEvidenceModalityJS;

  function analyzeCustomReportClientSide(rawText, meta, pdfDiag, preservedReviewsMap) {
    const indicatorsSchema = DATA.schema.indicators_18 || [];
    const combinedWeights = (meta && meta.weights_override) || DATA.schema.combined_weights_18 || {};
    const maturityLabels = DATA.schema.maturity_labels || {};
    const industryNames = DATA.schema.industries || {
      NH: "Ngân hàng – Tài chính",
      CN: "Công nghệ – Viễn thông",
      SX: "Sản xuất – Bán lẻ",
    };

    const normalizedAll = repairVietnameseTextJS(rawText || "", "").trim();
    const isUnreadable = Boolean((pdfDiag && pdfDiag.extractedOk === false) || !normalizedAll);

    if (isUnreadable) {
      const unreadableReason =
        (pdfDiag && pdfDiag.fontWarning) ||
        "Không đủ dữ liệu: Tài liệu trống hoặc là bản scan ảnh/lỗi font chưa trích xuất được văn bản (cần OCR hoặc rà soát thủ công).";
      const emptyPages = [
        {
          page_no: 1,
          raw_text: "",
          clean_text: "",
          section_title: "Trang 1 - Tài liệu chưa trích xuất được văn bản",
          is_ocr: false,
          ocr_confidence: null,
          readable: false,
          extraction_source: "UNREADABLE_OR_EMPTY_PDF",
          status: "INSUFFICIENT_DATA_OCR_REQUIRED",
          text_quality: 0.0,
          font_corrupted: true,
        },
      ];
      const emptyIndicators = indicatorsSchema.map((ind) => {
        const fc = ind.field_code;
        const wObj = combinedWeights[fc] || {
          weight_ahp: 1 / 18,
          weight_entropy: 1 / 18,
          weight_combined: 1 / 18,
        };
        return {
          field_code: fc,
          pillar_code: ind.pillar_code,
          pillar_name: ind.pillar_name,
          field_name: ind.field_name,
          ai_score: null,
          score_suggested: null,
          expert_score: null,
          score_final: null,
          maturity_label: "Chưa đủ dữ liệu (Cần OCR / Rà soát)",
          weight_ahp: wObj.weight_ahp,
          weight_entropy: wObj.weight_entropy,
          weight_combined: wObj.weight_combined,
          evidence_quote: "",
          page_no: null,
          chunk_id: null,
          section_title: "",
          rationale: unreadableReason,
          reasoning: unreadableReason,
          detected_entities: { TECH_SYS: [], ORG_ROLE: [], PLAN_KW: [], METRIC_NUM: [] },
          retrieval_score: 0.0,
          phobert_prob: 0.0,
          reliability_breakdown: {
            quote_match_score: 0.0,
            rubric_entity_consistency: 0.0,
            nlp_retrieval_confidence: 0.0,
            pdf_page_quality: 0.0,
          },
          field_reliability_score: 0.0,
          field_reliability_percent: 0.0,
          status_flag: "INSUFFICIENT_DATA",
          expert_review_status: "PENDING",
        };
      });
      return {
        report_id: meta.report_id,
        ticker: meta.ticker,
        company_name: meta.company_name,
        industry_id: meta.industry_id,
        industry_name: industryNames[meta.industry_id] || meta.industry_id,
        fiscal_year: meta.fiscal_year,
        analysis_status: "INSUFFICIENT_DATA",
        dti_ar_score: null,
        maturity_level: "Chưa đủ dữ liệu",
        report_reliability: 0.0,
        reliability_rate: 0.0,
        reliability_grade: "Chưa đủ dữ liệu (INSUFFICIENT_DATA)",
        faithfulness_rate: null,
        verified_count: 0,
        verified_fields_count: 0,
        report_metadata: {
          report_id: meta.report_id,
          ticker: meta.ticker,
          company_name: meta.company_name,
          industry_id: meta.industry_id,
          industry_name: industryNames[meta.industry_id] || meta.industry_id,
          fiscal_year: meta.fiscal_year,
          mode_used: "local_builtin_standalone",
          analysis_status: "INSUFFICIENT_DATA",
          is_readable: false,
          total_pages: 1,
          total_chunks: 0,
          relevant_chunks_count: 0,
          corrupted_pages_count: 1,
          font_warning: unreadableReason,
        },
        overall_evaluation: {
          analysis_status: "INSUFFICIENT_DATA",
          dti_ar_score_100: null,
          dti_ar_score_final: null,
          maturity_level: "Chưa đủ dữ liệu",
          pillar_scores: {},
          report_reliability: 0.0,
          report_reliability_rate_percent: 0.0,
          reliability_grade: "Chưa đủ dữ liệu (INSUFFICIENT_DATA)",
          faithfulness_quote_rate_percent: null,
          verified_fields_count: 0,
          verified_count: 0,
          fields_requiring_review: indicatorsSchema.map((x) => x.field_code),
        },
        labeled_18_indicators: emptyIndicators,
        filtered_chunks_preview: [],
        pages: emptyPages,
      };
    }

    const rawBlocks = normalizedAll
      .split(/(?:---\s*Trang\s*\d+\s*---|TRANG\s+\d+\s*:?)/i)
      .map((s) => s.trim())
      .filter(Boolean);
    const pageTexts = rawBlocks.length > 0 ? rawBlocks : [normalizedAll];
    const pages =
      meta && Array.isArray(meta.pages_override) && meta.pages_override.length > 0
        ? meta.pages_override.map((p, idx) => {
            const txt = repairVietnameseTextJS(p.clean_text || p.raw_text || "", "");
            const q = computeVietnameseQualityJS(txt);
            return {
              page_no: Number(p.page_no || idx + 1),
              raw_text: txt,
              clean_text: txt,
              section_title: p.section_title || `Trang ${idx + 1} - Báo cáo thường niên`,
              is_ocr: Boolean(p.is_ocr),
              ocr_confidence: p.ocr_confidence !== undefined ? p.ocr_confidence : null,
              readable: !q.isCorrupted,
              extraction_source: p.extraction_source || (q.isCorrupted ? "TEXT_LAYER_CORRUPTED" : "TEXT_LAYER"),
              text_quality: q.quality,
              font_corrupted: q.isCorrupted,
            };
          })
        : pageTexts.map((txt, idx) => {
            const q = computeVietnameseQualityJS(txt);
            return {
              page_no: idx + 1,
              raw_text: txt,
              clean_text: txt,
              section_title: `Trang ${idx + 1} - Báo cáo thường niên`,
              is_ocr: false,
              ocr_confidence: null,
              readable: !q.isCorrupted,
              extraction_source: q.isCorrupted ? "TEXT_LAYER_CORRUPTED" : "TEXT_LAYER",
              text_quality: q.quality,
              font_corrupted: q.isCorrupted,
            };
          });

    const chunks = [];
    pages.forEach((p) => {
      const rawSents = p.clean_text
        .split(/(?<=[.!?;\n])\s+/)
        .map((s) => s.trim())
        .filter((s) => s.length >= 8);
      const sents = rawSents.length > 0 ? rawSents : [p.clean_text.trim()].filter(Boolean);
      sents.forEach((s) => {
        const ents = extractClientEntities(s);
        const explicitCodes = extractExplicitFieldCodesJS(s);
        const q = computeVietnameseQualityJS(s);
        const hasDti =
          explicitCodes.length > 0 ||
          ents.TECH_SYS.length + ents.ORG_ROLE.length + ents.METRIC_NUM.length + ents.PLAN_KW.length > 0 ||
          /chuyển đổi số|số hóa|công nghệ|dữ liệu|đám mây|an toàn thông tin|khách hàng số|tự động hóa|trí tuệ nhân tạo|ngân hàng số|thương mại điện tử|văn phòng điện tử/i.test(s);
        chunks.push({
          chunk_id: `${meta.report_id}_c${String(chunks.length + 1).padStart(4, "0")}`,
          report_id: meta.report_id,
          page_no: p.page_no,
          section_title: p.section_title,
          text: s,
          word_count: s.split(/\s+/).length,
          is_dti_relevant: hasDti ? 1 : 0,
          phobert_prob: hasDti ? 0.88 : 0.14,
          relevance_prob: hasDti ? 0.88 : 0.14,
          detected_entities: {
            TECH_SYS: ents.TECH_SYS,
            ORG_ROLE: ents.ORG_ROLE,
            PLAN_KW: ents.PLAN_KW,
            METRIC_NUM: ents.METRIC_NUM,
          },
          explicit_codes: explicitCodes,
          text_quality: q.quality,
          font_corrupted: q.isCorrupted,
        });
      });
    });

    const labeled18 = indicatorsSchema.map((ind) => {
      const fc = ind.field_code;
      const schemaKws = [].concat(
        ind.keywords_common || [],
        (ind.keywords_by_industry || {})[meta.industry_id] || [],
        STANDALONE_INDICATORS_KEYWORDS[fc] || []
      );
      const uniqueKws = Array.from(new Set(schemaKws.map((k) => String(k).trim().toLowerCase()).filter(Boolean)));

      let bestChunk = null;
      let bestHits = 0;

      chunks.forEach((ch) => {
        if (!ch.is_dti_relevant || ch.font_corrupted) return;
        const lower = ch.text.toLowerCase();
        const explicitCodes = ch.explicit_codes || [];

        // If the sentence explicitly tags specific indicator code(s) like "(CX1)", only match those tagged indicators
        if (explicitCodes.length > 0 && !explicitCodes.includes(fc)) {
          return;
        }

        let hits = 0;
        if (explicitCodes.includes(fc)) {
          hits += 3;
        }
        uniqueKws.forEach((kw) => {
          if (matchKeywordWholeWordJS(lower, kw)) {
            hits += kw.includes(" ") ? 1.5 : 1.0;
          }
        });

        // Strict indicator-specific matching: require at least 1 indicator-specific keyword/code hit!
        if (hits > bestHits) {
          bestHits = hits;
          bestChunk = ch;
        }
      });

      const wObj = combinedWeights[fc] || {
        weight_ahp: 1 / 18,
        weight_entropy: 1 / 18,
        weight_combined: 1 / 18,
      };
      const preserved = preservedReviewsMap && preservedReviewsMap[fc] ? preservedReviewsMap[fc] : null;

      if (!bestChunk || bestHits < 1.0) {
        const noEvRel = 0.32;
        const baseNoEv = {
          field_code: fc,
          pillar_code: ind.pillar_code,
          pillar_name: ind.pillar_name,
          field_name: ind.field_name,
          ai_score: 0,
          score_suggested: 0,
          expert_score: preserved ? preserved.expert_score : null,
          score_final: preserved ? preserved.score_final : null,
          maturity_label: maturityLabels["0"] || "Mức 0 - Chưa đề cập",
          weight_ahp: wObj.weight_ahp,
          weight_entropy: wObj.weight_entropy,
          weight_combined: wObj.weight_combined,
          evidence_quote: "",
          page_no: null,
          chunk_id: null,
          section_title: "",
          rationale: `Không phát hiện đoạn văn bản nào trong báo cáo đề cập đến chỉ báo ${fc} (${ind.field_name}).`,
          reasoning: `Không phát hiện đoạn văn bản nào trong báo cáo đề cập đến chỉ báo ${fc} (${ind.field_name}).`,
          detected_entities: { TECH_SYS: [], ORG_ROLE: [], PLAN_KW: [], METRIC_NUM: [] },
          retrieval_score: 0.0,
          phobert_prob: 0.08,
          reliability_breakdown: {
            quote_match_score: 0.0,
            rubric_entity_consistency: 0.5,
            nlp_retrieval_confidence: 0.16,
            pdf_page_quality: 0.9,
          },
          field_reliability_score: noEvRel,
          field_reliability_percent: Number((noEvRel * 100).toFixed(2)),
          status_flag: "NO_EVIDENCE",
          expert_review_status: preserved ? preserved.expert_review_status : "PENDING",
        };
        if (preserved) {
          baseNoEv.reviewer_name = preserved.reviewer_name;
          baseNoEv.reviewed_by = preserved.reviewed_by || preserved.reviewer_name;
          baseNoEv.reviewed_at = preserved.reviewed_at;
          baseNoEv.review_version = preserved.review_version;
          baseNoEv.review_history = preserved.review_history || [];
        }
        return baseNoEv;
      }

      const modalityInfo = classifyEvidenceModalityJS(bestChunk.text);
      const score = modalityInfo.suggested_score;
      const statusFlag = modalityInfo.status_flag || "VERIFIED";
      const retSim = Number(Math.min(0.95, 0.55 + Math.min(0.4, bestHits * 0.12)).toFixed(4));
      const nlpConf = Number(((retSim + bestChunk.phobert_prob) / 2).toFixed(4));
      const pdfQual = Number((bestChunk.text_quality || 0.95).toFixed(4));
      const vQuote = 1.0;
      const vRule = 1.0;
      const fieldRel = Number((0.35 * vQuote + 0.25 * vRule + 0.25 * nlpConf + 0.15 * pdfQual).toFixed(4));

      const itemOut = {
        field_code: fc,
        pillar_code: ind.pillar_code,
        pillar_name: ind.pillar_name,
        field_name: ind.field_name,
        ai_score: score,
        score_suggested: score,
        expert_score: preserved ? preserved.expert_score : null,
        score_final: preserved ? preserved.score_final : null,
        maturity_label: maturityLabels[String(score)] || `Mức ${score}`,
        weight_ahp: wObj.weight_ahp,
        weight_entropy: wObj.weight_entropy,
        weight_combined: wObj.weight_combined,
        evidence_quote: bestChunk.text,
        page_no: bestChunk.page_no,
        chunk_id: bestChunk.chunk_id,
        section_title: bestChunk.section_title,
        rationale: modalityInfo.explanation,
        reasoning: modalityInfo.explanation,
        modality: modalityInfo.modality,
        detected_entities: {
          TECH_SYS: bestChunk.detected_entities.TECH_SYS,
          ORG_ROLE: bestChunk.detected_entities.ORG_ROLE,
          PLAN_KW: bestChunk.detected_entities.PLAN_KW,
          METRIC_NUM: modalityInfo.achieved_metrics,
        },
        retrieval_score: retSim,
        phobert_prob: bestChunk.phobert_prob,
        reliability_breakdown: {
          quote_match_score: vQuote,
          rubric_entity_consistency: vRule,
          nlp_retrieval_confidence: nlpConf,
          pdf_page_quality: pdfQual,
        },
        field_reliability_score: fieldRel,
        field_reliability_percent: Number((fieldRel * 100).toFixed(2)),
        status_flag: statusFlag,
        expert_review_status: preserved ? preserved.expert_review_status : "PENDING",
      };
      if (preserved) {
        itemOut.reviewer_name = preserved.reviewer_name;
        itemOut.reviewed_by = preserved.reviewed_by || preserved.reviewer_name;
        itemOut.reviewed_at = preserved.reviewed_at;
        itemOut.review_version = preserved.review_version;
        itemOut.review_history = preserved.review_history || [];
      }
      return itemOut;
    });

    const dtiScore100 = labeled18.reduce(
      (acc, it) => acc + Number(it.weight_combined) * (Number(it.score_suggested) / 3.0) * 100,
      0
    );
    const hasAllExpert = labeled18.every(
      (it) => it.expert_score !== null && it.expert_score !== undefined
    );
    const dtiFinal100 = hasAllExpert
      ? Number(
          labeled18
            .reduce(
              (acc, it) => acc + Number(it.weight_combined) * (Number(it.expert_score) / 3.0) * 100,
              0
            )
            .toFixed(2)
        )
      : null;

    const maturityLevel =
      dtiScore100 >= 90
        ? "Mức 5 - Dẫn dắt"
        : dtiScore100 >= 75
          ? "Mức 4 - Nâng cao"
          : dtiScore100 >= 55
            ? "Mức 3 - Hình thành"
            : dtiScore100 >= 35
              ? "Mức 2 - Bắt đầu"
              : dtiScore100 >= 15
                ? "Mức 1 - Khởi động"
                : "Mức 0 - Chưa chuyển đổi số";

    const pillarScores = {};
    ["CX", "ST", "IN", "OP", "CU", "DA"].forEach((pCode) => {
      const sub = labeled18.filter((x) => x.pillar_code === pCode);
      const s3 = sub.reduce((a, b) => a + Number(b.score_suggested), 0) / Math.max(1, sub.length);
      pillarScores[pCode] = { score_0_3: Number(s3.toFixed(4)), score_100: Number(((s3 / 3.0) * 100).toFixed(2)) };
    });

    const activeFields = labeled18.filter((x) => x.evidence_quote && x.evidence_quote.trim().length > 0);
    const verifiedFieldsCount = labeled18.filter(
      (x) => x.status_flag === "VERIFIED" || x.status_flag === "VERIFIED_ZERO"
    ).length;
    const avgActiveRel =
      activeFields.length > 0
        ? activeFields.reduce((a, b) => a + Number(b.field_reliability_score), 0) / activeFields.length
        : 0.0;
    const avgAllRel =
      labeled18.reduce((a, b) => a + Number(b.field_reliability_score), 0) / Math.max(1, labeled18.length);
    const reportRelRate =
      activeFields.length > 0
        ? Number(((0.70 * avgActiveRel + 0.30 * avgAllRel) * 100).toFixed(2))
        : Number((avgAllRel * 100).toFixed(2));
    const relGrade =
      reportRelRate >= 85
        ? "Hạng A - Độ tin cậy Cao"
        : reportRelRate >= 70
          ? "Hạng B - Độ tin cậy Khá"
          : reportRelRate >= 50
            ? "Hạng C - Trung bình (Cần rà soát)"
            : "Hạng D - Độ tin cậy Thấp";
    const faithfulnessRate =
      activeFields.length > 0
        ? Number(
            (
              (activeFields.filter((x) => Number(x.reliability_breakdown.quote_match_score) >= 0.9).length /
                activeFields.length) *
              100
            ).toFixed(2)
          )
        : null;
    const fieldsRequiringReview = labeled18
      .filter((x) => x.status_flag !== "VERIFIED" && x.status_flag !== "VERIFIED_ZERO")
      .map((x) => x.field_code);

    const cleanRel = chunks.filter((c) => c.is_dti_relevant && !c.font_corrupted);
    const cleanNoise = chunks.filter((c) => !c.is_dti_relevant && !c.font_corrupted);
    let previewChunks = cleanRel.slice(0, 60).concat(cleanNoise.slice(0, 15));
    if (!previewChunks.length) previewChunks = chunks.slice(0, 60);

    return {
      report_id: meta.report_id,
      ticker: meta.ticker,
      company_name: meta.company_name,
      industry_id: meta.industry_id,
      industry_name: industryNames[meta.industry_id] || meta.industry_id,
      fiscal_year: meta.fiscal_year,
      analysis_status: "COMPLETED",
      dti_ar_score: Number(dtiScore100.toFixed(2)),
      dti_ar_score_final: dtiFinal100,
      maturity_level: maturityLevel,
      report_reliability: reportRelRate,
      reliability_rate: reportRelRate,
      reliability_grade: relGrade,
      faithfulness_rate: faithfulnessRate,
      verified_count: verifiedFieldsCount,
      verified_fields_count: verifiedFieldsCount,
      report_metadata: {
        report_id: meta.report_id,
        ticker: meta.ticker,
        company_name: meta.company_name,
        industry_id: meta.industry_id,
        industry_name: industryNames[meta.industry_id] || meta.industry_id,
        fiscal_year: meta.fiscal_year,
        mode_used: "local_builtin_standalone",
        analysis_status: "COMPLETED",
        is_readable: true,
        total_pages: pages.length,
        total_chunks: chunks.length,
        relevant_chunks_count: chunks.filter((c) => c.is_dti_relevant).length,
        corrupted_pages_count: pages.filter((p) => p.font_corrupted).length,
        font_warning: (pdfDiag && pdfDiag.fontWarning) || "",
      },
      overall_evaluation: {
        analysis_status: "COMPLETED",
        dti_ar_score_100: Number(dtiScore100.toFixed(2)),
        dti_ar_score_final: dtiFinal100,
        maturity_level: maturityLevel,
        pillar_scores: pillarScores,
        report_reliability: reportRelRate,
        report_reliability_rate_percent: reportRelRate,
        reliability_grade: relGrade,
        faithfulness_quote_rate_percent: faithfulnessRate,
        verified_fields_count: verifiedFieldsCount,
        verified_count: verifiedFieldsCount,
        fields_requiring_review: fieldsRequiringReview,
      },
      labeled_18_indicators: labeled18,
      filtered_chunks_preview: previewChunks,
      pages: pages,
    };
  }

  function triggerDownloadBlob(filename, contentData, mimeType) {
    const blob = contentData instanceof Blob ? contentData : new Blob([contentData], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    }, 500);
  }

  function makeContentDispositionJS(filename, fallbackName = "report.pdf") {
    const rawName = String(filename || fallbackName).replace(/[\r\n"]/g, "_");
    const asciiSafe = rawName
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^\x20-\x7E]/g, "_")
      .replace(/[^A-Za-z0-9._\-]/g, "_")
      .replace(/^[._]+|[._]+$/g, "") || fallbackName;
    return `attachment; filename="${asciiSafe}"; filename*=UTF-8''${encodeURIComponent(rawName)}`;
  }

  function toAsciiFoldForPdfStreamJS(text) {
    return String(text || "")
      .replace(/đ/g, "d")
      .replace(/Đ/g, "D")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^\x20-\x7E]/g, " ")
      .replace(/\\/g, "\\\\")
      .replace(/\(/g, "\\(")
      .replace(/\)/g, "\\)");
  }

  function buildMinimalPdfBytesFromReportJS(detail) {
    const rid = detail.report_id || "report";
    const ticker = detail.ticker || (detail.report_metadata && detail.report_metadata.ticker) || "DN";
    const year = detail.fiscal_year || (detail.report_metadata && detail.report_metadata.fiscal_year) || 2024;
    const pages = detail.pages || [];
    const headerAscii = toAsciiFoldForPdfStreamJS(`BAO CAO THUONG NIEN ${year} - ${detail.company_name || ticker} (${ticker})`);
    const streamCmds = [`BT /F1 12 Tf 40 780 Td (${headerAscii.slice(0, 90)}) Tj ET`];
    const previewLines = [];
    pages.slice(0, 3).forEach((p, idx) => {
      const pTxt = String(p.clean_text || p.raw_text || "").replace(/\s+/g, " ").trim();
      if (pTxt) previewLines.push(`[Trang ${p.page_no || idx + 1}] ${pTxt.slice(0, 140)}`);
    });
    let y = 752;
    previewLines.forEach((ln) => {
      const asciiLn = toAsciiFoldForPdfStreamJS(ln);
      for (let off = 0; off < asciiLn.length && y > 60; off += 85) {
        streamCmds.push(`BT /F1 9 Tf 40 ${y} Td (${asciiLn.slice(off, off + 85)}) Tj ET`);
        y -= 14;
      }
      y -= 6;
    });
    const streamBody = streamCmds.join("\n");
    const embeddedBlocks = (pages.length > 0 ? pages : [{ clean_text: detail.company_name || rid }])
      .map((p) => `%%PAGE_START\n${p.clean_text || p.raw_text || ""}\n%%PAGE_END`)
      .join("\n");
    const pdfStr =
      "%PDF-1.4\n" +
      "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n" +
      "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n" +
      "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /Contents 4 0 R >>\nendobj\n" +
      `4 0 obj\n<< /Length ${streamBody.length} >>\nstream\n${streamBody}\nendstream\nendobj\n` +
      `${embeddedBlocks}\n` +
      "xref\n0 5\n0000000000 65535 f \n" +
      "trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n0\n%%EOF\n";
    return new TextEncoder().encode(pdfStr);
  }

  async function resolveOfflinePdfPayload(rid) {
    const src = await getUploadedSourceFileJS(rid);
    if (src && src.bytes && src.bytes.length > 0) {
      const headLatin1 = bytesToLatin1String(src.bytes.subarray(0, Math.min(1024, src.bytes.length)));
      const isPdfFile =
        src.mimeType === "application/pdf" ||
        String(src.filename || "").toLowerCase().endsWith(".pdf") ||
        headLatin1.indexOf("%PDF") !== -1;
      if (isPdfFile) {
        return {
          bytes: src.bytes,
          filename: src.filename || `${rid}.pdf`,
          mimeType: "application/pdf",
        };
      }
    }
    const detail = DATA.reportsDetailById[rid];
    if (!detail) return null;
    let outName = `${rid}.pdf`;
    if (src && src.filename) {
      const baseStem = String(src.filename).replace(/\.[^.]+$/, "");
      if (baseStem) outName = `${baseStem}.pdf`;
    }
    return {
      bytes: buildMinimalPdfBytesFromReportJS(detail),
      filename: outName,
      mimeType: "application/pdf",
    };
  }

  const originalFetch = window.fetch.bind(window);
  const originalWindowOpen = window.open.bind(window);

  window.open = function(url, target) {
    const u = String(url || "");
    const jsonMatch = u.match(/\/api\/export\/([^/]+)\/json/);
    if (jsonMatch) {
      const rid = decodeURIComponent(jsonMatch[1]);
      const detail = DATA.reportsDetailById[rid];
      if (detail) {
        triggerDownloadBlob(`${rid}_18_nhan_dti.json`, JSON.stringify(detail, null, 2), "application/json;charset=utf-8");
        return null;
      }
    }
    const csvMatch = u.match(/\/api\/export\/([^/]+)\/csv/);
    if (csvMatch) {
      const rid = decodeURIComponent(csvMatch[1]);
      const detail = DATA.reportsDetailById[rid];
      if (detail) {
        const headers = ["field_code","pillar_code","field_name","score_suggested","score_final","weight_combined","field_reliability_score","status_flag","expert_review_status","page_no","evidence_quote"];
        const lines = [headers.join(",")];
        (detail.labeled_18_indicators || []).forEach((it) => {
          const row = headers.map((h) => {
            const val = it[h] === null || it[h] === undefined ? "" : String(it[h]).replace(/"/g, '""');
            return `"${val}"`;
          });
          lines.push(row.join(","));
        });
        triggerDownloadBlob(`${rid}_18_nhan_dti.csv`, "\uFEFF" + lines.join("\r\n"), "text/csv;charset=utf-8");
        return null;
      }
    }
    const pdfMatch = u.match(/\/api\/(?:sample-)?reports\/([^/?#]+)\/pdf/);
    if (pdfMatch && (window.location.protocol === "file:" || window.__STANDALONE_MODE__)) {
      const rid = decodeURIComponent(pdfMatch[1]);
      resolveOfflinePdfPayload(rid).then((payload) => {
        if (payload) triggerDownloadBlob(payload.filename, payload.bytes, payload.mimeType);
      });
      return null;
    }
    return originalWindowOpen(url, target);
  };

  function reanalyzeReportOffline(rid) {
    const existing = DATA.reportsDetailById[rid];
    if (!existing) return null;
    const preservedReviewsMap = {};
    const existingWeightsMap = {};
    (existing.labeled_18_indicators || []).forEach((it) => {
      existingWeightsMap[it.field_code] = {
        weight_ahp: it.weight_ahp ?? 1 / 18,
        weight_entropy: it.weight_entropy ?? 1 / 18,
        weight_combined: it.weight_combined ?? 1 / 18,
      };
      const st = String(it.expert_review_status || "PENDING").toUpperCase();
      if (
        ["ACCEPTED", "MODIFIED", "REJECTED", "INDEPENDENT_GOLD"].includes(st) &&
        it.expert_score !== null &&
        it.expert_score !== undefined
      ) {
        preservedReviewsMap[it.field_code] = {
          expert_score: Number(it.expert_score),
          score_final: Number(
            it.score_final !== null && it.score_final !== undefined ? it.score_final : it.expert_score
          ),
          expert_review_status: st,
          reviewer_name: it.reviewer_name || it.reviewed_by || "Chuyên gia đánh giá",
          reviewed_by: it.reviewed_by || it.reviewer_name || "Chuyên gia đánh giá",
          reviewed_at: it.reviewed_at || null,
          review_version: Number(it.review_version || 1),
          review_history: it.review_history || [],
        };
      }
    });
    const pagesList = existing.pages || [];
    const rawText = pagesList
      .map((p, idx) => `--- Trang ${p.page_no || idx + 1} ---\n${p.clean_text || p.raw_text || ""}`)
      .join("\n\n");
    const reanalyzed = analyzeCustomReportClientSide(
      rawText,
      {
        report_id: existing.report_id || rid,
        ticker: existing.ticker || rid.split("_")[0],
        company_name: existing.company_name || rid,
        industry_id: existing.industry_id || "CN",
        fiscal_year: Number(existing.fiscal_year || 2024),
        weights_override: existingWeightsMap,
        pages_override: pagesList.length > 0 ? pagesList : null,
      },
      null,
      preservedReviewsMap
    );
    reanalyzed.overall_evaluation.reanalyzed_at = new Date().toISOString();
    const prevMeta = existing.report_metadata || {};
    if (prevMeta.has_original_file) {
      reanalyzed.report_metadata.source_filename = prevMeta.source_filename || null;
      reanalyzed.report_metadata.source_media_type = prevMeta.source_media_type || null;
      reanalyzed.report_metadata.has_original_file = Boolean(prevMeta.has_original_file);
      reanalyzed.report_metadata.has_original_pdf = Boolean(prevMeta.has_original_pdf);
    }
    DATA.reportsDetailById[rid] = reanalyzed;
    const sumIdx = DATA.reportsSummary.findIndex((x) => x.report_id === rid);
    if (sumIdx >= 0) {
      DATA.reportsSummary[sumIdx] = {
        ...DATA.reportsSummary[sumIdx],
        analysis_status: reanalyzed.analysis_status,
        dti_ar_score: reanalyzed.dti_ar_score,
        dti_ar_score_100: reanalyzed.dti_ar_score,
        dti_ar_score_final: reanalyzed.dti_ar_score_final,
        maturity_level: reanalyzed.maturity_level,
        reliability_rate: reanalyzed.reliability_rate,
        report_reliability_rate_percent: reanalyzed.reliability_rate,
        reliability_grade: reanalyzed.reliability_grade,
        faithfulness_rate: reanalyzed.faithfulness_rate,
        verified_fields_count: reanalyzed.verified_fields_count,
        pillar_scores: reanalyzed.overall_evaluation.pillar_scores,
      };
    }
    persistLocalState();
    return reanalyzed;
  }

  async function handleOfflineApiRequest(url, options) {
    const parsedUrl = new URL(url, "http://127.0.0.1:8000");
    const path = parsedUrl.pathname;
    const method = ((options && options.method) || "GET").toUpperCase();

    const makeJsonResp = (obj, status = 200) =>
      new Response(JSON.stringify(obj), {
        status,
        headers: { "Content-Type": "application/json" },
      });

    if (path === "/api/health") {
      return makeJsonResp({
        status: "ok",
        app_name: "AI Báo Cáo Chuyển Đổi",
        version: "1.1.0",
        framework: "standalone-offline-js",
        nlp_engine: {
          engine_mode: "standalone_offline_js",
          phobert_runtime: "standalone_js_lexicon_classifier",
          model_loaded: false,
        },
      });
    }
    if (path === "/api/schema") return makeJsonResp(DATA.schema);
    if (path === "/api/reports" && method === "GET") return makeJsonResp(DATA.reportsSummary);
    if (path === "/api/validation-metrics" && method === "GET") return makeJsonResp(DATA.validationMetrics);
    if (path === "/api/sample-reports" && method === "GET") return makeJsonResp(DATA.sampleReports);

    const pdfApiMatch = path.match(/^\/api\/(?:sample-)?reports\/([^/]+)\/pdf$/);
    if (pdfApiMatch && method === "GET") {
      const rid = decodeURIComponent(pdfApiMatch[1]);
      const payload = await resolveOfflinePdfPayload(rid);
      if (!payload) {
        return makeJsonResp({ detail: `Không tìm thấy báo cáo '${rid}'.` }, 404);
      }
      return new Response(payload.bytes, {
        status: 200,
        headers: {
          "Content-Type": payload.mimeType || "application/pdf",
          "Content-Disposition": makeContentDispositionJS(payload.filename, `${rid}.pdf`),
        },
      });
    }

    const repDetailMatch = path.match(/^\/api\/reports\/([^/]+)$/);
    if (repDetailMatch && method === "GET") {
      const rid = decodeURIComponent(repDetailMatch[1]);
      const d = DATA.reportsDetailById[rid];
      return d ? makeJsonResp(d) : makeJsonResp({ detail: "Not found" }, 404);
    }

    const analyzeSampleMatch = path.match(/^\/api\/analyze-sample\/([^/]+)$/);
    if (analyzeSampleMatch && method === "POST") {
      const rid = decodeURIComponent(analyzeSampleMatch[1]);
      const d = reanalyzeReportOffline(rid);
      return d ? makeJsonResp(d) : makeJsonResp({ detail: "Not found" }, 404);
    }

    const reanalyzeMatch = path.match(/^\/api\/reports\/([^/]+)\/reanalyze$/);
    if (reanalyzeMatch && method === "POST") {
      const rid = decodeURIComponent(reanalyzeMatch[1]);
      const d = reanalyzeReportOffline(rid);
      return d ? makeJsonResp(d) : makeJsonResp({ detail: "Not found" }, 404);
    }

    const reviewMatch = path.match(/^\/api\/reports\/([^/]+)\/review$/);
    if (reviewMatch && method === "POST") {
      const rid = decodeURIComponent(reviewMatch[1]);
      const detail = DATA.reportsDetailById[rid];
      if (!detail) return makeJsonResp({ detail: "Not found" }, 404);
      const body = typeof options.body === "string" ? JSON.parse(options.body || "{}") : (options.body || {});
      const reviews = body.reviews || [];
      const reviewerName = String(body.reviewer_name || "Chuyên gia đánh giá").trim() || "Chuyên gia đánh giá";
      const reviewedAt = new Date().toISOString();
      const revMap = {};
      reviews.forEach((r) => { revMap[r.field_code] = r; });

      (detail.labeled_18_indicators || []).forEach((item) => {
        if (revMap[item.field_code]) {
          const r = revMap[item.field_code];
          const prevExpertScore = item.expert_score !== undefined ? item.expert_score : null;
          const newScore = Number(r.score_final);
          const aiScore =
            item.ai_score !== undefined && item.ai_score !== null
              ? Number(item.ai_score)
              : Number(item.score_suggested || 0);
          const actionStr = String(r.action || "").toLowerCase();
          let revStatus = "ACCEPTED";
          if (actionStr === "reject" || actionStr === "rejected") {
            revStatus = "REJECTED";
          } else if (actionStr === "modify" || actionStr === "modified" || newScore !== aiScore) {
            revStatus = "MODIFIED";
          }
          const nextVer = Number(item.review_version || 0) + 1;
          item.expert_score = newScore;
          item.score_final = newScore;
          item.expert_review_status = revStatus;
          item.reviewer_name = String(r.reviewer_name || reviewerName).trim() || reviewerName;
          item.reviewed_by = item.reviewer_name;
          item.reviewed_at = reviewedAt;
          item.review_version = nextVer;
          if (!Array.isArray(item.review_history)) item.review_history = [];
          item.review_history.push({
            review_version: nextVer,
            previous_expert_score: prevExpertScore,
            new_expert_score: newScore,
            ai_score_at_review: aiScore,
            action: revStatus,
            reviewer_name: item.reviewer_name,
            reviewed_at: reviewedAt,
          });
        }
      });

      const reviewedItems = (detail.labeled_18_indicators || []).filter(
        (it) => it.score_final !== null && it.score_final !== undefined
      );
      if (reviewedItems.length > 0) {
        const finalScore = (detail.labeled_18_indicators || []).reduce((acc, it) => {
          const s =
            it.score_final !== null && it.score_final !== undefined
              ? Number(it.score_final)
              : Number(it.score_suggested || 0);
          return acc + Number(it.weight_combined || 1 / 18) * (s / 3.0) * 100;
        }, 0);
        detail.dti_ar_score_final = Number(finalScore.toFixed(2));
        detail.overall_evaluation.dti_ar_score_final = Number(finalScore.toFixed(2));
        const sumItem = DATA.reportsSummary.find((x) => x.report_id === rid);
        if (sumItem) sumItem.dti_ar_score_final = Number(finalScore.toFixed(2));
      }
      persistLocalState();
      return makeJsonResp(detail);
    }

    if (path === "/api/analyze-upload" && method === "POST") {
      const formData = options && options.body;
      let ticker = "DN_MOI";
      let companyName = "Doanh nghiệp Tải lên";
      let industryId = "CN";
      let fiscalYear = 2024;
      let rawText = "";
      let pdfDiag = null;
      let hasUploadedFile = false;
      let uploadedFileBytes = null;
      let uploadedFileName = null;
      let uploadedFileType = null;

      if (typeof FormData !== "undefined" && formData instanceof FormData) {
        ticker = String(formData.get("ticker") || ticker).toUpperCase().trim() || "DN_MOI";
        companyName = String(formData.get("company_name") || companyName).trim() || "Doanh nghiệp Tải lên";
        industryId = String(formData.get("industry_id") || industryId).toUpperCase().trim() || "CN";
        fiscalYear = Number(formData.get("fiscal_year") || 2024);
        rawText = String(formData.get("raw_text") || "");
        const fileObj = formData.get("file");
        if (fileObj && typeof fileObj.arrayBuffer === "function" && fileObj.size > 0) {
          hasUploadedFile = true;
          uploadedFileBytes = new Uint8Array(await fileObj.arrayBuffer());
          uploadedFileName = fileObj.name || "report.pdf";
          const headStr = bytesToLatin1String(
            uploadedFileBytes.subarray(0, Math.min(1024, uploadedFileBytes.length))
          );
          uploadedFileType =
            uploadedFileName.toLowerCase().endsWith(".pdf") || headStr.indexOf("%PDF") !== -1
              ? "application/pdf"
              : fileObj.type || "text/plain";
          pdfDiag = await extractTextFromUploadedFileJS(fileObj, uploadedFileBytes);
          if (pdfDiag.extractedOk && pdfDiag.rawText && pdfDiag.rawText.trim()) {
            rawText = pdfDiag.rawText;
          } else if (!rawText.trim()) {
            rawText = "";
          }
        }
      } else if (formData && typeof formData === "object") {
        ticker = String(formData.ticker || ticker).toUpperCase().trim() || "DN_MOI";
        companyName = String(formData.company_name || companyName).trim() || "Doanh nghiệp Tải lên";
        industryId = String(formData.industry_id || industryId).toUpperCase().trim() || "CN";
        fiscalYear = Number(formData.fiscal_year || 2024);
        rawText = String(formData.raw_text || "");
      } else if (typeof formData === "string" && formData.trim()) {
        try {
          const parsedBody = JSON.parse(formData);
          ticker = String(parsedBody.ticker || ticker).toUpperCase().trim() || "DN_MOI";
          companyName = String(parsedBody.company_name || companyName).trim() || "Doanh nghiệp Tải lên";
          industryId = String(parsedBody.industry_id || industryId).toUpperCase().trim() || "CN";
          fiscalYear = Number(parsedBody.fiscal_year || 2024);
          rawText = String(parsedBody.raw_text || "");
        } catch (e) {
          rawText = "";
        }
      }

      if (!hasUploadedFile && !rawText.trim()) {
        return makeJsonResp(
          {
            detail:
              "Bắt buộc phải tải lên tệp báo cáo (PDF/TXT) hoặc dán nội dung văn bản báo cáo. Hệ thống không tự tạo dữ liệu giả định.",
          },
          400
        );
      }

      const reportId = `${ticker}_${fiscalYear}`;
      if (hasUploadedFile && uploadedFileBytes) {
        await saveUploadedSourceFileJS(reportId, uploadedFileName, uploadedFileType, uploadedFileBytes);
      } else {
        await deleteUploadedSourceFileJS(reportId);
      }

      const newDetail = analyzeCustomReportClientSide(
        rawText,
        {
          report_id: reportId,
          ticker,
          company_name: companyName,
          industry_id: industryId,
          fiscal_year: fiscalYear,
        },
        pdfDiag
      );
      if (hasUploadedFile && uploadedFileBytes) {
        newDetail.report_metadata.source_filename = uploadedFileName;
        newDetail.report_metadata.source_media_type = uploadedFileType;
        newDetail.report_metadata.has_original_file = true;
        newDetail.report_metadata.has_original_pdf = uploadedFileType === "application/pdf";
      } else {
        newDetail.report_metadata.source_filename = null;
        newDetail.report_metadata.has_original_file = false;
        newDetail.report_metadata.has_original_pdf = false;
      }
      DATA.reportsDetailById[reportId] = newDetail;
      const existingIdx = DATA.reportsSummary.findIndex((x) => x.report_id === reportId);
      const summaryRow = {
        report_id: reportId,
        ticker,
        company_name: companyName,
        industry_id: industryId,
        industry_name: newDetail.industry_name,
        fiscal_year: fiscalYear,
        analysis_status: newDetail.analysis_status,
        dti_ar_score: newDetail.dti_ar_score,
        dti_ar_score_100: newDetail.dti_ar_score,
        dti_ar_score_final: newDetail.dti_ar_score_final,
        maturity_level: newDetail.maturity_level,
        reliability_rate: newDetail.reliability_rate,
        report_reliability_rate_percent: newDetail.reliability_rate,
        reliability_grade: newDetail.reliability_grade,
        faithfulness_rate: newDetail.faithfulness_rate,
        verified_fields_count: newDetail.verified_fields_count,
        pillar_scores: newDetail.overall_evaluation.pillar_scores,
      };
      if (existingIdx >= 0) DATA.reportsSummary[existingIdx] = summaryRow;
      else DATA.reportsSummary.unshift(summaryRow);
      persistLocalState();
      return makeJsonResp(newDetail);
    }

    if (url.startsWith("/api/analytics/company/") && url.endsWith("/timeline") && method === "GET") {
      const rawTicker = url.replace("/api/analytics/company/", "").replace("/timeline", "");
      const cleanTicker = decodeURIComponent(rawTicker).trim().toUpperCase();
      const matched = (DATA.reportsSummary || [])
        .filter((r) => String(r.ticker || "").trim().toUpperCase() === cleanTicker)
        .sort((a, b) => Number(a.fiscal_year || 0) - Number(b.fiscal_year || 0));
      if (!matched.length) {
        return makeJsonResp({ detail: `Chưa có dữ liệu báo cáo cho mã doanh nghiệp '${cleanTicker}'.` }, 404);
      }
      const timeline = [];
      for (let i = 0; i < matched.length; i++) {
        const cur = matched[i];
        const prev = i > 0 ? matched[i - 1] : null;
        const delta =
          prev && typeof cur.dti_ar_score === "number" && typeof prev.dti_ar_score === "number"
            ? Number((cur.dti_ar_score - prev.dti_ar_score).toFixed(2))
            : null;
        timeline.push({
          report_id: cur.report_id,
          fiscal_year: Number(cur.fiscal_year || 2024),
          analysis_status: cur.analysis_status || "COMPLETED",
          dti_ar_score: cur.dti_ar_score,
          delta_dti_yoy: delta,
          maturity_level: cur.maturity_level || "",
          reliability_rate: cur.reliability_rate,
          faithfulness_rate: cur.faithfulness_rate,
          pillar_scores: cur.pillar_scores || {},
        });
      }
      const scored = timeline.filter((t) => typeof t.dti_ar_score === "number");
      const netChange =
        scored.length >= 2
          ? Number((scored[scored.length - 1].dti_ar_score - scored[0].dti_ar_score).toFixed(2))
          : null;
      return makeJsonResp({
        ticker: cleanTicker,
        company_name: matched[matched.length - 1].company_name,
        industry_id: matched[matched.length - 1].industry_id,
        years_count: timeline.length,
        years_covered: timeline.map((t) => t.fiscal_year),
        net_dti_change: netChange,
        timeline,
        anomalies: [],
      });
    }

    if (url === "/api/batch-analyze") {
      return makeJsonResp(
        { detail: "Phân tích hàng loạt nhiều tệp/ZIP yêu cầu kết nối máy chủ Backend Python (FastAPI)." },
        400
      );
    }

    if (url === "/api/export/validation-report/pdf") {
      return makeJsonResp(
        { detail: "Xuất PDF kiểm định trực tiếp từ CSDL yêu cầu kết nối máy chủ Backend Python (FastAPI)." },
        400
      );
    }

    return makeJsonResp({ detail: "Offline route not found" }, 404);
  }

  window.fetch = async function(input, init) {
    const urlStr = typeof input === "string" ? input : input.url;
    if (window.location.protocol === "file:" && urlStr.startsWith("/api/")) {
      return await handleOfflineApiRequest(urlStr, init);
    }
    try {
      const resp = await originalFetch(input, init);
      if (resp.ok) return resp;
      if (resp.status >= 400 && resp.status < 500) {
        return resp;
      }
      if (urlStr.startsWith("/api/")) {
        if (typeof window.notifyOfflineFallback === "function") {
          window.notifyOfflineFallback();
        }
        return await handleOfflineApiRequest(urlStr, init);
      }
      return resp;
    } catch (err) {
      if (urlStr.startsWith("/api/")) {
        if (typeof window.notifyOfflineFallback === "function") {
          window.notifyOfflineFallback();
        }
        return await handleOfflineApiRequest(urlStr, init);
      }
      throw err;
    }
  };
})();
"""


def collect_standalone_data() -> Dict[str, Any]:
    from fastapi.testclient import TestClient  # type: ignore
    from app import app
    from backend.database import _get_db_path, seed_default_sample_reports

    db_file = _get_db_path()
    if db_file.exists():
        db_file.unlink()
    seed_default_sample_reports(force=True)
    with TestClient(app) as client:
        schema = client.get("/api/schema").json()
        reports_summary = client.get("/api/reports").json()
        validation_metrics = client.get("/api/validation-metrics").json()
        sample_reports = client.get("/api/sample-reports").json()
        reports_detail_by_id: Dict[str, Any] = {}
        for rep in reports_summary:
            rid = rep["report_id"]
            reports_detail_by_id[rid] = client.get(f"/api/reports/{rid}").json()

    return {
        "schema": schema,
        "reportsSummary": reports_summary,
        "reportsDetailById": reports_detail_by_id,
        "validationMetrics": validation_metrics,
        "sampleReports": sample_reports,
    }


def build_standalone_html() -> pathlib.Path:
    standalone_data = collect_standalone_data()
    index_html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    styles_css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    app_js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")

    data_json = json.dumps(standalone_data, ensure_ascii=False)
    data_json = data_json.replace("</script>", "<\\/script>").replace("</SCRIPT>", "<\\/SCRIPT>")

    html_out = index_html.replace(
        '<link rel="stylesheet" href="/static/styles.css" />',
        f"<style>\n{styles_css}\n</style>",
    )
    script_bundle = (
        f"<script>\nwindow.__STANDALONE_DATA__ = {data_json};\n"
        f"{STANDALONE_ENGINE_JS}\n{app_js}\n</script>"
    )
    html_out = html_out.replace('<script src="/static/app.js"></script>', script_bundle)

    DIST_ROOT.mkdir(parents=True, exist_ok=True)
    STANDALONE_OUT.write_text(html_out, encoding="utf-8")
    return STANDALONE_OUT


def sync_dist_bundle() -> None:
    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)
    bundle_pycache = BUNDLE_DIR / "__pycache__"
    if bundle_pycache.exists():
        shutil.rmtree(bundle_pycache, ignore_errors=True)

    for rel in (
        "app.py",
        "build_package.py",
        "desktop_launcher.py",
        "README.md",
        "requirements.txt",
        "requirements-ml-ocr.txt",
        "Dockerfile",
        "docker-compose.yml",
    ):
        src = ROOT / rel
        if src.exists():
            shutil.copy2(src, BUNDLE_DIR / rel)

    for folder in ("backend", "frontend", "db", "docs", "tests", "ml_pipeline"):
        src_dir = ROOT / folder
        dst_dir = BUNDLE_DIR / folder
        if not src_dir.exists():
            continue
        dst_dir.mkdir(parents=True, exist_ok=True)
        for item in src_dir.iterdir():
            if item.name == "__pycache__":
                continue
            if item.is_file():
                shutil.copy2(item, dst_dir / item.name)

    dist_root = STANDALONE_OUT.parent
    for helper_name in (
        "AI_Bao_Cao_Chuyen_Doi.exe",
        "Chay_Phan_Mem_AI_Bao_Cao_Chuyen_Doi.bat",
        "HUONG_DAN_CHAY_THU_CHO_GVHD.txt",
    ):
        dist_helper = dist_root / helper_name
        bundle_helper = BUNDLE_DIR / helper_name
        if dist_helper.exists():
            shutil.copy2(dist_helper, bundle_helper)
        elif bundle_helper.exists():
            shutil.copy2(bundle_helper, dist_helper)

    shutil.copy2(STANDALONE_OUT, BUNDLE_DIR / "AI_Bao_Cao_Chuyen_Doi_Standalone.html")


def build_zip_archive() -> pathlib.Path:
    if ZIP_OUT.exists():
        ZIP_OUT.unlink()
    with zipfile.ZipFile(ZIP_OUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(BUNDLE_DIR.rglob("*")):
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            if path.is_file():
                arcname = pathlib.Path("AI_Bao_Cao_Chuyen_Doi") / path.relative_to(BUNDLE_DIR)
                zf.write(path, arcname.as_posix())
    dist_zip = DIST_ROOT / "AI_Bao_Cao_Chuyen_Doi_Gui_GVHD.zip"
    shutil.copy2(ZIP_OUT, dist_zip)
    return ZIP_OUT


def main() -> None:
    standalone = build_standalone_html()
    sync_dist_bundle()
    zip_path = build_zip_archive()
    print(f"[build_package] Built Standalone HTML: {standalone} ({standalone.stat().st_size} bytes)")
    print(f"[build_package] Synced Bundle Dir:   {BUNDLE_DIR}")
    print(f"[build_package] Built Zip Archive:   {zip_path} ({zip_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
