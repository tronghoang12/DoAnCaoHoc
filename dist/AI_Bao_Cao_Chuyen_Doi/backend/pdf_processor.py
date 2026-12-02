"""
Layer 1: PDF & Sample Report Processor for "AI Báo Cáo Chuyển Đổi".
Extracts pages from real or synthetic PDFs / UTF-8 text files, performs
sentence-aware chunking with page number preservation, and provides 6 rich
built-in Vietnamese Annual Reports (2023-2024) across NH, CN, SX industries.
"""

from __future__ import annotations

from html.parser import HTMLParser
import io
import os
import re
import unicodedata
import zipfile
from typing import Any, Dict, List, Optional, Tuple

try:
    import pymupdf as _pymupdf  # type: ignore
except ImportError:  # pragma: no cover
    try:
        import fitz as _pymupdf  # type: ignore
    except ImportError:
        _pymupdf = None


# ---------------------------------------------------------------------------
# Vietnamese Font & Encoding Repair Helpers (TCVN3, VNI-Windows, Mojibake, NFD)
# ---------------------------------------------------------------------------

_TCVN3_CHARS = (
    "µ¸¶·¹¨»¾¼½Æ©ÇÊÈÉË®ÌÐÎÏÑªÒÕÓÔÖ×ÝØÜÞßãáâä«åèæçé¬êíëìîïóñòô\u00adõøö÷ùúýûüþ"
    "¡¢§£¤¥¦"
)
_TCVN3_UNICODE = (
    "àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ"
    "ĂÂĐÊÔƠƯ"
)
_TCVN3_TRANS = str.maketrans(dict(zip(_TCVN3_CHARS, _TCVN3_UNICODE)))
_TCVN3_SIGNATURE_CHARS = set("µ¶·¸¹»¼½¾ÆÇÈÉÊËÌÐÎÏÑÒÕÓÔÖ×ÝØÜÞßãáâäåèæçéêíëìîïñòôõøö÷ùúýûüþ¡¢£¤¥¦§©ª«¬®")

# VNI-Windows (VNI-Times / VNI-Helve) multi-character and single-character map.
# Order matters: 2-character base+diacritic pairs are replaced before single characters.
_VNI_TWO_CHAR_PAIRS: List[Tuple[str, str]] = [
    # Circumflex (a, e, o / A, E, O)
    ("aâ", "â"), ("aà", "ầ"), ("aá", "ấ"), ("aå", "ẩ"), ("aã", "ẫ"), ("aä", "ậ"),
    ("AÂ", "Â"), ("AÀ", "Ầ"), ("AÁ", "Ấ"), ("AÅ", "Ẩ"), ("AÃ", "Ẫ"), ("AÄ", "Ậ"),
    ("eâ", "ê"), ("eà", "ề"), ("eá", "ế"), ("eå", "ể"), ("eã", "ễ"), ("eä", "ệ"),
    ("EÂ", "Ê"), ("EÀ", "Ề"), ("EÁ", "Ế"), ("EÅ", "Ể"), ("EÃ", "Ễ"), ("EÄ", "Ệ"),
    ("oâ", "ô"), ("oà", "ồ"), ("oá", "ố"), ("oå", "ổ"), ("oã", "ỗ"), ("oä", "ộ"),
    ("OÂ", "Ô"), ("OÀ", "Ồ"), ("OÁ", "Ố"), ("OÅ", "Ổ"), ("OÃ", "Ỗ"), ("OÄ", "Ộ"),
    # Breve (a / A)
    ("aê", "ă"), ("aè", "ằ"), ("aé", "ắ"), ("aë", "ẳ"), ("aü", "ẵ"), ("aú", "ặ"), ("aç", "ặ"),
    ("AÊ", "Ă"), ("AÈ", "Ằ"), ("AÉ", "Ắ"), ("AË", "Ẳ"), ("AÜ", "Ẵ"), ("AÚ", "Ặ"), ("AÇ", "Ặ"),
    # Tones on ơ (ô/Ô) and ư (ö/Ö) before standalone ô->ơ, ö->ư
    ("ôø", "ờ"), ("ôù", "ớ"), ("ôû", "ở"), ("ôõ", "ỡ"), ("ôï", "ợ"),
    ("ÔØ", "Ờ"), ("ÔÙ", "Ớ"), ("ÔÛ", "Ở"), ("ÔÕ", "Ỡ"), ("ÔÏ", "Ợ"), ("Ôï", "Ợ"),
    ("öø", "ừ"), ("öù", "ứ"), ("öû", "ử"), ("öõ", "ữ"), ("öï", "ự"),
    ("ÖØ", "Ừ"), ("ÖÙ", "Ứ"), ("ÖÛ", "Ử"), ("ÖÕ", "Ữ"), ("ÖÏ", "Ự"), ("Öï", "Ự"),
    # Tones on un-accented vowels (a, e, o, u, y / uppercase)
    ("aø", "à"), ("aù", "á"), ("aû", "ả"), ("aõ", "ã"), ("aï", "ạ"),
    ("AØ", "À"), ("AÙ", "Á"), ("AÛ", "Ả"), ("AÕ", "Ã"), ("AÏ", "Ạ"), ("Aï", "Ạ"),
    ("eø", "è"), ("eù", "é"), ("eû", "ẻ"), ("eõ", "ẽ"), ("eï", "ẹ"),
    ("EØ", "È"), ("EÙ", "É"), ("EÛ", "Ẻ"), ("EÕ", "Ẽ"), ("EÏ", "Ẹ"), ("Eï", "Ẹ"),
    ("oø", "ò"), ("où", "ó"), ("oû", "ỏ"), ("oõ", "õ"), ("oï", "ọ"),
    ("OØ", "Ò"), ("OÙ", "Ó"), ("OÛ", "Ỏ"), ("OÕ", "Õ"), ("OÏ", "Ọ"), ("Oï", "Ọ"),
    ("uø", "ù"), ("uù", "ú"), ("uû", "ủ"), ("uõ", "ũ"), ("uï", "ụ"),
    ("UØ", "Ù"), ("UÙ", "Ú"), ("UÛ", "Ủ"), ("UÕ", "Ũ"), ("UÏ", "Ụ"), ("Uï", "Ụ"),
    ("yø", "ỳ"), ("yù", "ý"), ("yû", "ỷ"), ("yõ", "ỹ"), ("yï", "ỵ"),
    ("YØ", "Ỳ"), ("YÙ", "Ý"), ("YÛ", "Ỷ"), ("YÕ", "Ỹ"), ("YÏ", "Ỵ"), ("Yï", "Ỵ"),
]
_VNI_SINGLE_PAIRS: List[Tuple[str, str]] = [
    ("ñ", "đ"), ("Ñ", "Đ"),
    ("ô", "ơ"), ("Ô", "Ơ"),
    ("ö", "ư"), ("Ö", "Ư"),
    ("ì", "ì"), ("Ì", "Ì"),
    ("í", "í"), ("Í", "Í"),
    ("æ", "ỉ"), ("Æ", "Ỉ"),
    ("ó", "ĩ"), ("Ó", "Ĩ"),
    ("ò", "ị"), ("Ò", "Ị"),
]
# Single-pass longest-match table prevents 'oâ'->'ô' from being re-mapped by 'ô'->'ơ'.
_VNI_ALL_PAIRS: List[Tuple[str, str]] = _VNI_TWO_CHAR_PAIRS + _VNI_SINGLE_PAIRS
_VNI_ALL_DICT: Dict[str, str] = dict(_VNI_ALL_PAIRS)
_VNI_ALL_RE = re.compile("|".join(re.escape(k) for k, _ in _VNI_ALL_PAIRS))
_VNI_SIGNATURE_RE = re.compile(
    r"(?:ñ|öô|aø|aù|aû|aõ|aï|aâ|aà|aá|aå|aã|aä|aê|aè|aé|eâ|eà|eá|eå|eä|oâ|oà|oá|oå|oä|ôø|ôù|ôû|ôï|öø|öù|öû|öï|uø|uù|uû)"
)

_VIETNAMESE_VOWELS_CHAR = (
    "aAeEoOuUiIyYăâêôơưĂÂÊÔƠƯ"
    "àáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ"
    "ÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ"
)
_VIETNAMESE_DIACRITIC_SPECIFIC = set(
    "ăâêôơưđĂÂÊÔƠƯĐ"
    "àáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ"
    "ÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ"
)
_VN_ALLOWED_EXTRA = set("°±×÷–—•·“”‘’…§©®™₫€‰✓✔•●▪▫►→←")
_DETACHED_MARK_RE = re.compile(
    rf"([{_VIETNAMESE_VOWELS_CHAR}])\s+([\u0300\u0301\u0302\u0303\u0306\u0309\u031b\u0323]+)"
)
_COMBINING_CLUSTER_RE = re.compile(r"([\u0300-\u036f]+)")
_SHAPE_MARKS = ("\u0302", "\u0306", "\u031b")
_TONE_MARKS = ("\u0300", "\u0301", "\u0303", "\u0309", "\u0323")
_LIGATURE_TRANS = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\ufb05": "ft",
        "\ufb06": "st",
        "\xa0": " ",
        "\u2007": " ",
        "\u202f": " ",
    }
)
_PUA_RE = re.compile(r"[\uE000-\uF8FF]")
_ZERO_WIDTH_RE = re.compile(r"[\x00\ufeff\u200b\u200c\u200d\u2060]")


def _sort_combining_cluster(match: re.Match[str]) -> str:
    marks = list(match.group(1))
    if len(marks) <= 1:
        return match.group(1)
    shapes = [m for m in marks if m in _SHAPE_MARKS]
    tones = [m for m in marks if m in _TONE_MARKS]
    others = [m for m in marks if m not in _SHAPE_MARKS and m not in _TONE_MARKS]
    return "".join(shapes + tones + others)


def normalize_vietnamese_unicode(text: str) -> str:
    """
    Repairs decomposed NFD/out-of-order Vietnamese combining diacritics, strips
    PUA/replacement/zero-width artifacts, normalizes ligatures & soft hyphens,
    and returns canonical Unicode NFC text.
    """
    if not text:
        return ""
    s = text.replace("\r\n", "\n").replace("\r", "\n")
    s = _ZERO_WIDTH_RE.sub("", s)
    s = s.translate(_LIGATURE_TRANS)
    # PyMuPDF's default dehyphenate flag turns spaced hyphens into ' \xad '; preserve spaced hyphens, strip intra-word soft hyphens.
    s = re.sub(r"(?<=\s)\xad(?=\s)", "-", s)
    s = s.replace("\xad", "").replace("\ufffd", "")
    s = _PUA_RE.sub("", s)
    # Reattach mistakenly spaced combining marks after Vietnamese vowels
    s = _DETACHED_MARK_RE.sub(r"\1\2", s)
    # Canonicalize mark ordering (circumflex/breve/horn BEFORE tone marks) prior to NFC
    s = unicodedata.normalize("NFD", s)
    s = _COMBINING_CLUSTER_RE.sub(_sort_combining_cluster, s)
    s = unicodedata.normalize("NFC", s)
    return s


def _tcvn3_to_unicode(text: str) -> str:
    """Converts a TCVN3 (ABC / .Vn*) string to Unicode NFC."""
    if not text:
        return ""
    return normalize_vietnamese_unicode(text.translate(_TCVN3_TRANS))


def _vni_to_unicode(text: str) -> str:
    """Converts a VNI-Windows (VNI-Times / VNI-*) string to Unicode NFC in a single longest-match pass."""
    if not text:
        return ""
    s = _VNI_ALL_RE.sub(lambda m: _VNI_ALL_DICT[m.group(0)], text)
    return normalize_vietnamese_unicode(s)


_CP1252_REVERSE_FALLBACK: Dict[str, int] = {
    "\u20ac": 0x80, "\u201a": 0x82, "\u0192": 0x83, "\u201e": 0x84,
    "\u2026": 0x85, "\u2020": 0x86, "\u2021": 0x87, "\u02c6": 0x88,
    "\u2030": 0x89, "\u0160": 0x8A, "\u2039": 0x8B, "\u0152": 0x8C,
    "\u017d": 0x8E, "\u2018": 0x91, "\u2019": 0x92, "\u201c": 0x93,
    "\u201d": 0x94, "\u2022": 0x95, "\u2013": 0x96, "\u2014": 0x97,
    "\u02dc": 0x98, "\u2122": 0x99, "\u0161": 0x9A, "\u203a": 0x9B,
    "\u0153": 0x9C, "\u017e": 0x9E, "\u0178": 0x9F,
}


def _chars_to_cp1252_bytes(segment: str) -> Optional[bytes]:
    out = bytearray()
    for ch in segment:
        code = ord(ch)
        if code <= 0xFF:
            out.append(code)
        elif ch in _CP1252_REVERSE_FALLBACK:
            out.append(_CP1252_REVERSE_FALLBACK[ch])
        else:
            return None
    return bytes(out)


def _fix_utf8_mojibake(text: str) -> str:
    """
    Detects and repairs UTF-8 bytes that were double-decoded as CP1252/Latin-1
    (e.g. 'CÃ´ng ty Cá»• pháº§n FPT' -> 'Công ty Cổ phần FPT').
    Supports both full-string and token-level repair.
    """
    if not text or not any(ch in text for ch in ("Ã", "Â", "Ä", "áº", "á»", "Æ", "Ð")):
        return text

    def _try_decode(seg: str) -> Optional[str]:
        raw = _chars_to_cp1252_bytes(seg)
        if raw is None:
            return None
        try:
            decoded = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
        if decoded == seg:
            return None
        vn_before = sum(1 for c in seg if c in _VIETNAMESE_DIACRITIC_SPECIFIC)
        vn_after = sum(1 for c in decoded if c in _VIETNAMESE_DIACRITIC_SPECIFIC)
        if vn_after > vn_before:
            return decoded
        return None

    whole = _try_decode(text)
    if whole is not None:
        return whole

    # Line-by-line or token-by-token repair when clean & mojibake runs mix
    repaired_lines: List[str] = []
    for line in text.split("\n"):
        line_fixed = _try_decode(line)
        if line_fixed is not None:
            repaired_lines.append(line_fixed)
            continue
        tokens = re.split(r"(\s+)", line)
        out_toks: List[str] = []
        for tok in tokens:
            if not tok or tok.isspace():
                out_toks.append(tok)
                continue
            tok_fixed = _try_decode(tok)
            out_toks.append(tok_fixed if tok_fixed is not None else tok)
        repaired_lines.append("".join(out_toks))
    return "\n".join(repaired_lines)


def _font_encoding_hint(font_name: str) -> str:
    """Returns 'tcvn3', 'vni', or '' based on embedded PDF font name."""
    if not font_name:
        return ""
    fl = font_name.strip().lower()
    # Ignore modern Unicode design fonts like SVN-Gilroy / UVN / VN-Unicode
    if re.search(r"(?:^|[+\-_ ])svn[\-_]", fl):
        return ""
    if re.search(r"(?:^|[+\-_ ])\.vn[a-z0-9]|(?:^|[+\-_ ])tcvn", fl):
        return "tcvn3"
    if re.search(r"(?:^|[+\-_ ])vni(?:[\-_a-z0-9]|$)", fl):
        return "vni"
    return ""


def _compute_vietnamese_text_quality(text: str) -> Tuple[float, bool]:
    """
    Scores extracted text readability in [0.0, 1.0] and detects broken /ToUnicode
    font maps, PUA gibberish, binary streams, or shifted glyph encodings.
    Returns (quality_score, is_corrupted_font).
    """
    if not text or not text.strip():
        return 0.0, True

    total = len(text)
    if total == 0:
        return 0.0, True

    pua_or_repl = sum(1 for c in text if c == "\ufffd" or (0xE000 <= ord(c) <= 0xF8FF))
    # Suspicious non-Vietnamese extended chars (boxes, mojibake glyphs, strange Latin-1 accents)
    suspicious_ext = 0
    valid_vn_chars = 0
    ascii_alnum = 0
    weird_punct = 0
    for c in text:
        if c.isspace():
            continue
        o = ord(c)
        if c in _VIETNAMESE_DIACRITIC_SPECIFIC:
            valid_vn_chars += 1
        elif ("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9"):
            ascii_alnum += 1
        elif c in ".,;:!?()-/%+&'\"[]{}@#$*=—–_":
            if c in "~^`|\\<>":
                weird_punct += 1
        elif c in _VN_ALLOWED_EXTRA:
            pass
        elif o > 127:
            suspicious_ext += 1
        elif o < 32 and c not in "\n\t\r":
            suspicious_ext += 1
        elif c in "~^`|\\<>":
            weird_punct += 1

    non_space = max(1, sum(1 for c in text if not c.isspace()))
    bad_ratio = (pua_or_repl * 2.0 + suspicious_ext + weird_punct * 0.7) / non_space

    # Check token-level vowel presence on longer lowercase/mixed words (>= 4 letters)
    alpha_words = re.findall(r"[^\W\d_]{3,}", text, flags=re.UNICODE)
    long_mixed_words = [w for w in alpha_words if len(w) >= 4 and not w.isupper()]
    vowel_set = set(_VIETNAMESE_VOWELS_CHAR)
    if long_mixed_words:
        vowel_ok = sum(1 for w in long_mixed_words if any(ch in vowel_set for ch in w))
        vowel_ratio = vowel_ok / len(long_mixed_words)
    else:
        vowel_ratio = 1.0

    # Check readable word ratio among space-separated tokens
    ws_tokens = [t for t in text.split() if len(t) >= 2]
    if ws_tokens:
        clean_toks = sum(
            1
            for t in ws_tokens
            if sum(1 for c in t if c.isalnum()) / len(t) >= 0.55
            and not any(0xE000 <= ord(c) <= 0xF8FF or c == "\ufffd" for c in t)
        )
        token_clean_ratio = clean_toks / len(ws_tokens)
    else:
        token_clean_ratio = 0.0 if non_space > 5 else 1.0

    quality = max(0.0, min(1.0, (1.0 - min(1.0, bad_ratio * 1.4)) * 0.45 + vowel_ratio * 0.30 + token_clean_ratio * 0.25))
    is_corrupted = (
        bad_ratio > 0.14
        or (len(long_mixed_words) >= 6 and vowel_ratio < 0.58)
        or (non_space >= 25 and quality < 0.58)
    )
    return round(quality, 3), is_corrupted


def _is_likely_tcvn3(text: str, font_name: str = "") -> bool:
    if _font_encoding_hint(font_name) == "tcvn3":
        return True
    if not text:
        return False
    vn_uni = sum(1 for c in text if c in _VIETNAMESE_DIACRITIC_SPECIFIC)
    sig_hits = sum(1 for c in text if c in _TCVN3_SIGNATURE_CHARS)
    if sig_hits == 0 or vn_uni > sig_hits:
        return False
    # Check if converting via TCVN3 actually improves readability
    q_before, _ = _compute_vietnamese_text_quality(text)
    converted = _tcvn3_to_unicode(text)
    q_after, _ = _compute_vietnamese_text_quality(converted)
    vn_after = sum(1 for c in converted if c in _VIETNAMESE_DIACRITIC_SPECIFIC)
    return vn_after > vn_uni and q_after >= q_before


def _is_likely_vni(text: str, font_name: str = "") -> bool:
    if _font_encoding_hint(font_name) == "vni":
        return True
    if not text:
        return False
    matches = _VNI_SIGNATURE_RE.findall(text)
    if len(matches) < 2:
        return False
    vn_uni = sum(1 for c in text if c in _VIETNAMESE_DIACRITIC_SPECIFIC)
    converted = _vni_to_unicode(text)
    vn_after = sum(1 for c in converted if c in _VIETNAMESE_DIACRITIC_SPECIFIC)
    q_before, _ = _compute_vietnamese_text_quality(text)
    q_after, _ = _compute_vietnamese_text_quality(converted)
    return vn_after >= vn_uni + 2 and q_after >= q_before


def _repair_vietnamese_text(text: str, font_name: str = "") -> str:
    """
    Repairs span/page text from legacy Vietnamese encodings (TCVN3, VNI-Windows),
    UTF-8-as-CP1252 mojibake, and broken Unicode NFD combining diacritics.
    """
    if not text:
        return ""
    hint = _font_encoding_hint(font_name)
    if hint == "tcvn3":
        return _tcvn3_to_unicode(text)
    if hint == "vni":
        return _vni_to_unicode(text)

    s = text
    if any(ch in s for ch in ("Ã", "Â", "Ä", "áº", "á»", "Æ", "Ð")):
        s = _fix_utf8_mojibake(s)
    if _is_likely_tcvn3(s):
        s = _tcvn3_to_unicode(s)
    elif _is_likely_vni(s):
        s = _vni_to_unicode(s)
    return normalize_vietnamese_unicode(s)


_NON_STANDALONE_VN_DIACRITIC = (
    "ăằắẳẵặâầấẩẫậđềểễổỗồớờởỡứừửữựằắầấẩẫậếểệ"
)
_BARE_VN_ONSET_RE = re.compile(
    r"(?<![A-Za-zÀ-ỹ])([bcdfghklmnpqrstvwxzđBCDFGHKLMNPQRSTVWXZĐ]{1,3}|"
    r"(?:ch|gh|gi|kh|ng|ngh|nh|ph|qu|th|tr|tri|chuy|nguy|quy|thuy|khuy|huy))"
    r"\s+([àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ])"
    r"(?:\s+([bcdfghklmnpqrstvwxzđ]{1,3}|ng|nh|ch|i|o|u|y))?(?![A-Za-zÀ-ỹ])",
    flags=re.IGNORECASE,
)
_MID_SYLLABLE_SPLIT_RE = re.compile(
    rf"(?<=[A-Za-zÀ-ỹ]{{2}})\s+([{_NON_STANDALONE_VN_DIACRITIC}])(?:\s+([a-zđ]{{1,3}}))?(?![A-Za-zÀ-ỹ])",
    flags=re.IGNORECASE,
)


def _repair_spaced_vietnamese_letters(text: str) -> str:
    """
    Heals broken intra-syllable spaces produced by tight PDF kerning around
    Vietnamese diacritic glyphs (e.g. 'tri ể n khai' -> 'triển khai',
    'chuy ể n đ ổ i s ố' -> 'chuyển đổi số', 'n ă ng l ự c' -> 'năng lực')
    while preserving legitimate 1-letter words ('ở', 'ý', 'à', 'ô') and uppercase acronyms.
    """
    if not text or " " not in text:
        return text

    def _join_onset(m: re.Match) -> str:
        onset = m.group(1)
        vowel = m.group(2)
        coda = m.group(3) or ""
        # Preserve all-caps acronyms like 'C O' or ASCII initials without diacritics
        if onset.isupper() and len(onset) <= 3 and vowel.isascii():
            return m.group(0)
        # Preserve valid single-vowel standalone words when preceded by bare 'd'/'v' only if it's a real split
        if onset.lower() == "t" and vowel.lower() in {"à", "ạ"}:
            return m.group(0)
        return f"{onset}{vowel}{coda}"

    prev = None
    cur = text
    # Two bounded passes resolve chained syllable splits like 'đ ổ i' -> 'đổi' and 'chuy ể n' -> 'chuyển'
    for _ in range(3):
        if cur == prev:
            break
        prev = cur
        cur = _BARE_VN_ONSET_RE.sub(_join_onset, cur)
        cur = _MID_SYLLABLE_SPLIT_RE.sub(
            lambda m: f"{m.group(1)}{m.group(2) or ''}",
            cur,
        )
    return cur


def _clean_page_text(raw_text: str) -> str:
    """Normalizes Vietnamese Unicode, whitespace, spaced kerning letters, and line breaks."""
    if not raw_text:
        return ""
    text = _repair_vietnamese_text(raw_text)
    # Collapse horizontal whitespace
    lines = [re.sub(r"[ \t\f\v]+", " ", line).strip() for line in text.split("\n")]
    cleaned_lines: List[str] = []
    blank_Streak = 0
    for line in lines:
        if not line:
            blank_Streak += 1
            if blank_Streak <= 1:
                cleaned_lines.append("")
        else:
            blank_Streak = 0
            cleaned_lines.append(_repair_spaced_vietnamese_letters(line))
    return "\n".join(cleaned_lines).strip()


def _detect_section_title(text: str, page_no: int) -> str:
    """Infers a bilingual (VI/EN) section heading from the top of a page."""
    if not text:
        return f"Trang {page_no}"
    heading_hint_re = re.compile(
        r"^(?:CHƯƠNG|PHẦN|MỤC|BÁO CÁO|CHUYỂN ĐỔI SỐ|CÔNG NGHỆ|QUẢN TRỊ|AN NINH|"
        r"CHAPTER|PART|SECTION|DIGITAL TRANSFORMATION|TECHNOLOGY|GOVERNANCE|"
        r"SUSTAINABILITY|ESG|DATA|CLOUD|AI|[IVX]+\.|[0-9]+(?:\.[0-9]+)?\.?)\b",
        flags=re.IGNORECASE,
    )
    fallback_first = ""
    for idx, line in enumerate(text.split("\n")):
        stripped = line.strip()
        if not stripped:
            continue
        if not fallback_first:
            fallback_first = stripped
        if idx < 5 and len(stripped) <= 110 and heading_hint_re.match(stripped) and not stripped.endswith("."):
            return stripped
        if len(stripped) <= 110 and not stripped.endswith("."):
            return stripped
        first_sentence = stripped.split(".")[0].strip()
        if 5 <= len(first_sentence) <= 95:
            return first_sentence
        return f"Trang {page_no} - Nội dung báo cáo thường niên"
    return fallback_first[:95] if fallback_first else f"Trang {page_no}"


def _extract_text_from_synthetic_pdf_bytes(pdf_bytes: bytes) -> List[str]:
    """
    Fallback parser strictly for embedded synthetic PDF markers (%%PAGE_START..%%PAGE_END)
    or explicit Tj text operators when no PDF library can open the stream.
    Never extracts raw %PDF structural tokens (obj, endobj, trailer, xref, stream).
    """
    decoded = pdf_bytes.decode("utf-8", errors="ignore")
    page_blocks = re.findall(r"%%PAGE_START\n(.*?)\n%%PAGE_END", decoded, flags=re.DOTALL)
    if page_blocks:
        return [b.strip() for b in page_blocks if b.strip()]

    tj_strings = re.findall(r"\(([^()]+)\)\s*Tj", decoded)
    if tj_strings:
        joined = "\n".join(s.strip() for s in tj_strings if s.strip())
        if len(joined.strip()) >= 20:
            return [joined.strip()]

    return []


def _try_ocr_pdf_page(page: Any, page_no: int = 1) -> Dict[str, Any]:
    """
    Attempts real page-level OCR on a PyMuPDF page when its text layer has < 15
    readable characters or severely corrupted fonts (text_quality < 0.50).
    Renders the page at 200 DPI and attempts in order:
      1. rapidocr_onnxruntime (if installed)
      2. pytesseract / tesseract binary (if installed on PATH)
      3. Windows native WinRT Windows.Media.Ocr.OcrEngine (only if explicitly enabled/fast, 3s timeout)
    Never fabricates OCR text or confidence when no OCR engine succeeds.
    """
    default_unreadable = {
        "page_no": page_no,
        "page_number": page_no,
        "text": "",
        "readable": False,
        "is_ocr": False,
        "ocr_confidence": None,
        "extraction_source": "EMPTY_PAGE",
        "engine_name": None,
    }
    if page is None or not hasattr(page, "get_pixmap"):
        return default_unreadable

    try:
        pix = page.get_pixmap(dpi=200)
        samples = getattr(pix, "samples", b"")
        # Fast check: if rendered page is completely uniform (blank white canvas), skip heavy OCR calls
        if samples and len(set(samples[::max(1, len(samples) // 512)])) <= 1 and min(samples) == max(samples):
            return default_unreadable
        png_bytes = pix.tobytes("png")
    except Exception:
        return default_unreadable

    if not png_bytes:
        return default_unreadable

    # 1. Try rapidocr_onnxruntime (if installed)
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        ocr_engine = RapidOCR()
        ocr_out, _ = ocr_engine(png_bytes)
        if ocr_out:
            lines = [str(item[1]).strip() for item in ocr_out if len(item) >= 2 and str(item[1]).strip()]
            confs = [
                float(item[2])
                for item in ocr_out
                if len(item) >= 3 and item[2] is not None
            ]
            cleaned = _clean_page_text("\n".join(lines))
            if sum(1 for c in cleaned if not c.isspace()) >= 10:
                actual_conf = sum(confs) / len(confs) if confs else 0.85
                return {
                    "page_no": page_no,
                    "page_number": page_no,
                    "text": cleaned,
                    "readable": True,
                    "is_ocr": True,
                    "ocr_confidence": round(float(actual_conf), 4),
                    "extraction_source": "OCR:rapidocr_onnxruntime",
                    "engine_name": "rapidocr_onnxruntime",
                }
    except Exception:
        pass

    # 2. Try pytesseract / tesseract binary (if installed on PATH)
    try:
        import shutil
        import subprocess
        import tempfile

        tess_bin = shutil.which("tesseract")
        if tess_bin:
            ocr_timeout = float(os.environ.get("OCR_PAGE_TIMEOUT_SEC", "12.0") or 12.0)
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tf.write(png_bytes)
                tmp_png = tf.name
            try:
                proc = subprocess.run(
                    [tess_bin, tmp_png, "stdout", "-l", "vie+eng"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    timeout=ocr_timeout,
                )
                if proc.returncode != 0 or not (proc.stdout or "").strip():
                    proc = subprocess.run(
                        [tess_bin, tmp_png, "stdout"],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="ignore",
                        timeout=ocr_timeout,
                    )
                cleaned = _clean_page_text(proc.stdout or "")
                if sum(1 for c in cleaned if not c.isspace()) >= 10:
                    return {
                        "page_no": page_no,
                        "page_number": page_no,
                        "text": cleaned,
                        "readable": True,
                        "is_ocr": True,
                        "ocr_confidence": 0.85,
                        "extraction_source": "OCR:tesseract",
                        "engine_name": "tesseract",
                    }
            finally:
                try:
                    os.remove(tmp_png)
                except OSError:
                    pass
    except Exception:
        pass

    # 3. Try Windows native WinRT Windows.Media.Ocr.OcrEngine (only if explicitly enabled via ENABLE_WINRT_OCR=1)
    if os.environ.get("ENABLE_WINRT_OCR", "").strip() == "1":
        try:
            import subprocess
            import tempfile

            ocr_timeout = float(os.environ.get("OCR_PAGE_TIMEOUT_SEC", "12.0") or 12.0)
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tf.write(png_bytes)
                tmp_png = tf.name
            try:
                ps_script = (
                    "$ErrorActionPreference = 'Stop'; "
                    "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
                    "$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | "
                    "Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and "
                    "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
                    "function Await($WinRtTask, $ResultType) { "
                    "$asTask = $asTaskGeneric.MakeGenericMethod($ResultType); "
                    "$netTask = $asTask.Invoke($null, @($WinRtTask)); "
                    "$netTask.Wait(-1) | Out-Null; $netTask.Result }; "
                    "$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]; "
                    "$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]; "
                    "$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics, ContentType=WindowsRuntime]; "
                    "$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]; "
                    "$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]; "
                    "$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
                    "if ($null -eq $engine) { exit 0 }; "
                    "$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:WINRT_OCR_IMAGE_PATH)) ([Windows.Storage.StorageFile]); "
                    "$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]); "
                    "$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder]); "
                    "$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]); "
                    "$ocr = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult]); "
                    "if ($null -ne $ocr -and $ocr.Text) { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Write-Output $ocr.Text }"
                )
                child_env = dict(os.environ)
                child_env["WINRT_OCR_IMAGE_PATH"] = tmp_png
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    env=child_env,
                    timeout=ocr_timeout,
                )
                cleaned = _clean_page_text(proc.stdout or "")
                if sum(1 for c in cleaned if not c.isspace()) >= 10:
                    return {
                        "page_no": page_no,
                        "page_number": page_no,
                        "text": cleaned,
                        "readable": True,
                        "is_ocr": True,
                        "ocr_confidence": 0.80,
                        "extraction_source": "OCR:winrt_ocr",
                        "engine_name": "winrt_ocr",
                    }
            finally:
                try:
                    os.remove(tmp_png)
                except OSError:
                    pass
        except Exception:
            pass

    return default_unreadable


def _split_plain_text_into_pages(text: str) -> List[str]:
    """Splits plain UTF-8 text into logical pages using markers or word count thresholds."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []

    # Check explicit form-feed or --- TRANG X --- / === PAGE X === markers
    marker_pattern = r"(?:\f|\n\s*(?:---+|===+)\s*(?:TRANG|Trang|PAGE|Page)\s*\d+\s*(?:---+|===+)?\s*\n)"
    if re.search(marker_pattern, text):
        parts = [p.strip() for p in re.split(marker_pattern, text) if p.strip()]
        if parts:
            return parts

    # Otherwise split by paragraphs into ~260-word pages (or 1 paragraph per page if structured)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) >= 6:
        pages: List[str] = []
        current_pars: List[str] = []
        current_words = 0
        for par in paragraphs:
            w_count = len(par.split())
            if current_pars and (current_words + w_count > 260):
                pages.append("\n\n".join(current_pars))
                current_pars = [par]
                current_words = w_count
            else:
                current_pars.append(par)
                current_words += w_count
        if current_pars:
            pages.append("\n\n".join(current_pars))
        return pages

    # Fallback: split by sentence groups if a single large block
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    pages = []
    cur: List[str] = []
    cur_w = 0
    for sent in sentences:
        w = len(sent.split())
        if cur and cur_w + w > 250:
            pages.append(" ".join(cur))
            cur = [sent]
            cur_w = w
        else:
            cur.append(sent)
            cur_w += w
    if cur:
        pages.append(" ".join(cur))
    return pages if pages else [text]


def _decode_plain_text_bytes(raw_bytes: bytes) -> str:
    """Decodes non-PDF text bytes trying UTF-8 BOM, UTF-16, UTF-8, CP1258, CP1252, Latin-1."""
    if not raw_bytes:
        return ""
    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw_bytes.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for enc in ("utf-8-sig", "utf-8", "cp1258"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("cp1252", errors="replace")


def _extract_pymupdf_page_text(page: Any) -> Tuple[str, int, int]:
    """
    Extracts text from a PyMuPDF page inspecting each span's embedded font name
    (converting TCVN3 .Vn* and VNI-* spans cleanly) and preserves reading order.
    Returns (page_text, legacy_spans_repaired, corrupted_lines_filtered).
    """
    legacy_repaired = 0
    corrupted_filtered = 0
    flags = 0
    if _pymupdf is not None:
        flags = (
            getattr(_pymupdf, "TEXT_PRESERVE_SPANS", 0)
            | getattr(_pymupdf, "TEXT_PRESERVE_WHITESPACE", 0)
            | getattr(_pymupdf, "TEXT_MEDIABOX_CLIP", 0)
        )
    try:
        page_dict = page.get_text("dict", sort=True, flags=flags) if flags else page.get_text("dict", sort=True)
    except TypeError:
        try:
            page_dict = page.get_text("dict", sort=True)
        except Exception:
            page_dict = None
    except Exception:
        page_dict = None

    if not page_dict or not isinstance(page_dict, dict):
        fallback = page.get_text("text", sort=True) or page.get_text("text") or ""
        if not isinstance(fallback, str):
            return "", 0, 0
        raw_bad = sum(1 for c in fallback if c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF)
        return _repair_vietnamese_text(fallback), 0, (1 if raw_bad >= 2 else 0)

    lines_out: List[str] = []
    for block in page_dict.get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            if not spans:
                continue
            parts: List[str] = []
            prev_x1: Optional[float] = None
            line_raw_bad = 0
            line_raw_non_ws = 0
            for sp in spans:
                raw_sp_txt = sp.get("text") or ""
                if not raw_sp_txt:
                    continue
                line_raw_bad += sum(
                    1 for c in raw_sp_txt if c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF
                )
                line_raw_non_ws += sum(1 for c in raw_sp_txt if not c.isspace())
                font_name = sp.get("font") or ""
                hint = _font_encoding_hint(font_name)
                if hint or _is_likely_tcvn3(raw_sp_txt, font_name) or _is_likely_vni(raw_sp_txt, font_name):
                    legacy_repaired += 1
                repaired = _repair_vietnamese_text(raw_sp_txt, font_name)
                if not repaired:
                    continue
                bbox = sp.get("bbox")
                cur_size = float(sp.get("size") or 10.0)
                if parts and bbox and prev_x1 is not None:
                    prev_text = parts[-1]
                    x0 = float(bbox[0])
                    rep_strip = repaired.strip()
                    is_split_diacritic = (
                        len(rep_strip) == 1
                        and (rep_strip in _VIETNAMESE_DIACRITIC_SPECIFIC or rep_strip.lower() in {"a", "e", "i", "o", "u", "y", "n", "m", "c", "g", "h", "t", "p"})
                        and (x0 - prev_x1) <= max(2.8, cur_size * 0.36)
                    )
                    if (
                        not is_split_diacritic
                        and not prev_text.endswith((" ", "\t", "-", "–", "/", "("))
                        and not repaired.startswith((" ", "\t", ",", ".", ";", ":", "!", "?", ")", "]", "%"))
                        and (x0 - prev_x1) > max(2.2, cur_size * 0.28)
                    ):
                        parts.append(" ")
                parts.append(repaired)
                if bbox:
                    prev_x1 = float(bbox[2])
            if line_raw_bad >= 2 and line_raw_non_ws > 0 and (line_raw_bad / line_raw_non_ws) > 0.08:
                corrupted_filtered += 1
                continue
            line_text = "".join(parts).strip()
            if not line_text:
                continue
            line_q, line_bad = _compute_vietnamese_text_quality(line_text)
            non_ws = sum(1 for c in line_text if not c.isspace())
            if line_bad and non_ws >= 10 and line_q < 0.45:
                corrupted_filtered += 1
                continue
            lines_out.append(line_text)

    if not lines_out:
        fallback = page.get_text("text", sort=True) or page.get_text("text") or ""
        if corrupted_filtered > 0:
            return "", legacy_repaired, corrupted_filtered
        return _repair_vietnamese_text(fallback), legacy_repaired, corrupted_filtered

    # Append compact pipe-formatted tables when PyMuPDF detects real multi-column tables
    table_blocks: List[str] = []
    if hasattr(page, "find_tables"):
        try:
            tf = page.find_tables()
            tables = getattr(tf, "tables", None) or []
            existing_joined = " ".join(lines_out)
            for tbl in tables[:4]:
                rows = tbl.extract() if hasattr(tbl, "extract") else []
                if not rows or len(rows) < 2:
                    continue
                cleaned_rows: List[str] = []
                for r in rows[:25]:
                    cells = [
                        _clean_page_text(str(c or "")).replace("\n", " ")
                        for c in (r or [])
                    ]
                    non_empty = [c for c in cells if c]
                    if len(non_empty) >= 2:
                        cleaned_rows.append(" | ".join(cells))
                if len(cleaned_rows) >= 2:
                    sample_cell = max((c for c in cleaned_rows[1].split(" | ") if len(c.strip()) >= 8), key=len, default="")
                    if sample_cell and " | ".join(cleaned_rows[0].split(" | ")[:2]) not in existing_joined:
                        table_blocks.append("[Bảng dữ liệu]:\n" + "\n".join(cleaned_rows))
        except Exception:
            pass

    if table_blocks:
        lines_out.extend(["", *table_blocks])
    return "\n".join(lines_out), legacy_repaired, corrupted_filtered


_SIGNATURE_BOILERPLATE_RE = re.compile(
    r"(?:digitally\s+signed\s+by|signature\s+(?:is\s+)?valid|foxit|adobe\s+acrobat|"
    r"vnpt[\-\s]?ca|viettel[\-\s]?ca|bkav[\-\s]?ca|misa\s+esign|fpt[\-\s]?ca|"
    r"signed\s+date|signed\s+by|k[ýy]\s*(?:s[ốo]|b[ởo]i|ng[àa]y)|ch[ữư]\s*k[ýy]\s*s[ốo]|"
    r"x[áa]c\s*th[ựu]c\s*ch[ữư]\s*k[ýy]|reason:|location:|timestamp|"
    r"c[ôo]ng\s*ty\s*c[ổo]\s*ph[ầa]n|ng[âa]n\s*h[àa]ng\s*tmcp)",
    flags=re.IGNORECASE,
)


def _is_signature_boilerplate_only(text: str) -> bool:
    """Returns True when text only contains CA/PDF digital signature stamps & metadata."""
    cleaned = _clean_page_text(text)
    if not cleaned:
        return True
    if not re.search(
        r"(?:digitally\s+signed|signature\s+(?:is\s+)?valid|foxit|vnpt[\-\s]?ca|viettel[\-\s]?ca|"
        r"bkav|misa|fpt[\-\s]?ca|signed\s+by|k[ýy]\s*(?:s[ốo]|b[ởo]i|ng[àa]y)|ch[ữư]\s*k[ýy])",
        cleaned,
        flags=re.IGNORECASE,
    ):
        return False
    stripped = _SIGNATURE_BOILERPLATE_RE.sub(" ", cleaned)
    # Strip dates, numbers, punctuation, and single tokens left from signature boxes
    remaining_words = re.findall(r"[^\W\d_]{3,}", stripped, flags=re.UNICODE)
    return len(remaining_words) < 18


def _finalize_pages_readability_metadata(pages_result: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Computes and attaches document-level readability, coverage, & OCR summary fields onto each page dict."""
    total_pages = len(pages_result)
    readable_pages = [p for p in pages_result if bool(p.get("readable", False))]

    # Trap multi-page scanned PDFs whose only "readable" page is a CA digital signature stamp (e.g., VIB 1/112, DAT 1/2)
    combined_clean = "\n".join(str(p.get("clean_text") or p.get("text") or "") for p in readable_pages)
    total_clean_chars = sum(1 for c in combined_clean if not c.isspace())
    if (
        total_pages >= 2
        and readable_pages
        and len(readable_pages) <= max(2, total_pages // 4)
        and total_clean_chars < 1500
        and _is_signature_boilerplate_only(combined_clean)
    ):
        for p in readable_pages:
            p["readable"] = False
            p["is_readable"] = False
            p["status"] = "INSUFFICIENT_DATA_OCR_REQUIRED"
            p["extraction_source"] = "SIGNATURE_STAMP_ONLY"
        readable_pages = []
        total_clean_chars = 0

    readable_pages_count = len(readable_pages)
    unreadable_page_numbers = [
        int(p.get("page_no", idx))
        for idx, p in enumerate(pages_result, start=1)
        if not bool(p.get("readable", False))
    ]
    unreadable_pages_count = len(unreadable_page_numbers)
    readable_ratio = (readable_pages_count / total_pages) if total_pages > 0 else 0.0
    doc_is_readable = readable_pages_count > 0
    readability_reason = "OK" if doc_is_readable else "NO_READABLE_TEXT_LAYER_OCR_REQUIRED"

    # Trap large annual reports (>= 10 pages) whose text layer is mostly scanned/corrupted (e.g., LPB 34/119 pages)
    if doc_is_readable and total_pages >= 10:
        if readable_ratio < 0.15 or (total_clean_chars < 5000 and readable_ratio < 0.40):
            doc_is_readable = False
            readability_reason = "LOW_READABLE_PAGE_COVERAGE_OCR_REQUIRED"

    for p in pages_result:
        p["page_number"] = int(p.get("page_no", 1))
        p["is_readable"] = bool(p.get("readable", False))
        p["document_is_readable"] = doc_is_readable
        p["document_readability_reason"] = readability_reason
        p["readable_coverage_ratio"] = round(readable_ratio, 4)
        p["readable_total_chars"] = int(total_clean_chars)
        p["readable_pages_count"] = readable_pages_count
        p["unreadable_pages_count"] = unreadable_pages_count
        p["unreadable_page_numbers"] = list(unreadable_page_numbers)
    return pages_result


def _evaluate_text_layer_page(
    page_no: int,
    raw_page: str,
    rep_cnt: int,
    bad_cnt: int,
    filename: str,
    pymupdf_page: Any = None,
    has_images_hint: bool = False,
) -> Dict[str, Any]:
    """
    Evaluates a single extracted page's text layer, runs real OCR if the page has
    < 15 readable characters or severely corrupted fonts (text_quality < 0.50),
    and returns an honest page record without fabricating OCR flags or confidences.
    """
    raw_bad_glyphs = sum(
        1 for c in raw_page if c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF
    )
    raw_non_ws = sum(1 for c in raw_page if not c.isspace())
    clean_txt = _clean_page_text(raw_page)
    readable_chars = sum(1 for c in clean_txt if not c.isspace())

    text_quality, is_corrupted_font = (
        _compute_vietnamese_text_quality(clean_txt) if clean_txt else (0.0, bool(bad_cnt > 0 or raw_bad_glyphs >= 2))
    )
    if raw_bad_glyphs >= 2 and raw_non_ws > 0 and (raw_bad_glyphs / raw_non_ws) > 0.05:
        is_corrupted_font = True
        text_quality = round(max(0.0, text_quality - (raw_bad_glyphs / raw_non_ws)), 4)
    if bad_cnt > 0:
        text_quality = round(max(0.0, text_quality - min(0.40, bad_cnt * 0.06)), 4)
        if bad_cnt >= 3:
            is_corrupted_font = True

    needs_ocr = (readable_chars < 15) or (is_corrupted_font and text_quality < 0.50)

    if needs_ocr:
        if pymupdf_page is not None:
            ocr_res = _try_ocr_pdf_page(pymupdf_page, page_no=page_no)
            if ocr_res.get("readable") and ocr_res.get("text"):
                ocr_txt = str(ocr_res["text"])
                ocr_q, ocr_bad = _compute_vietnamese_text_quality(ocr_txt)
                return {
                    "page_no": page_no,
                    "page_number": page_no,
                    "raw_text": ocr_txt,
                    "clean_text": ocr_txt,
                    "section_title": _detect_section_title(ocr_txt, page_no),
                    "readable": True,
                    "is_readable": True,
                    "is_ocr": True,
                    "ocr_confidence": float(ocr_res["ocr_confidence"]),
                    "extraction_source": str(ocr_res["extraction_source"]),
                    "status": "OK",
                    "text_quality": ocr_q,
                    "font_corrupted": bool(ocr_bad),
                    "legacy_font_repaired": rep_cnt,
                }

        has_images = has_images_hint
        if pymupdf_page is not None and not has_images:
            try:
                has_images = bool(pymupdf_page.get_images())
            except Exception:
                has_images = False

        # If a page has 1..14 readable characters of valid plain text (e.g., short test snippet)
        # and is NOT a binary/image/corrupted PDF page, preserve it as readable text layer.
        if pymupdf_page is None and readable_chars >= 3 and not is_corrupted_font and not has_images:
            return {
                "page_no": page_no,
                "page_number": page_no,
                "raw_text": raw_page,
                "clean_text": clean_txt,
                "section_title": _detect_section_title(clean_txt, page_no),
                "readable": True,
                "is_readable": True,
                "is_ocr": False,
                "ocr_confidence": None,
                "extraction_source": "TEXT_LAYER",
                "status": "OK",
                "text_quality": text_quality if text_quality > 0 else 1.0,
                "font_corrupted": False,
                "legacy_font_repaired": rep_cnt,
            }

        ext_source = "UNREADABLE_IMAGE_PAGE" if (has_images or is_corrupted_font or bad_cnt > 0) else "EMPTY_PAGE"
        return {
            "page_no": page_no,
            "page_number": page_no,
            "raw_text": "",
            "clean_text": "",
            "section_title": f"Trang {page_no} - Không đủ dữ liệu / Cần OCR ({filename})",
            "readable": False,
            "is_readable": False,
            "is_ocr": False,
            "ocr_confidence": None,
            "extraction_source": ext_source,
            "status": "INSUFFICIENT_DATA_OCR_REQUIRED",
            "text_quality": round(text_quality, 4) if is_corrupted_font else 0.0,
            "font_corrupted": bool(is_corrupted_font),
            "legacy_font_repaired": rep_cnt,
        }

    sec_title = _detect_section_title(clean_txt, page_no)
    return {
        "page_no": page_no,
        "page_number": page_no,
        "raw_text": raw_page,
        "clean_text": clean_txt,
        "section_title": sec_title,
        "readable": True,
        "is_readable": True,
        "is_ocr": False,
        "ocr_confidence": None,
        "extraction_source": "TEXT_LAYER_CORRUPTED" if is_corrupted_font else "TEXT_LAYER",
        "status": "OK",
        "text_quality": text_quality,
        "font_corrupted": bool(is_corrupted_font),
        "legacy_font_repaired": rep_cnt,
    }


def extract_pages_from_pdf(pdf_bytes: bytes, filename: str = "report.pdf") -> List[Dict[str, Any]]:
    """
    Extracts pages from real PDF files (PyMuPDF, pdfplumber, pypdf) with per-page
    inspection, Vietnamese font repair (TCVN3, VNI-Windows, UTF-8 mojibake, NFC),
    font-corruption diagnostics, and real page-level OCR fallback (`_try_ocr_pdf_page`).
    Never fabricates `is_ocr = True` or `ocr_confidence` from font quality, and never
    falls back to extracting raw `%PDF` structural tokens when a PDF has 0 text chars.
    """
    if isinstance(pdf_bytes, str):
        pdf_bytes = pdf_bytes.encode("utf-8")
    if not pdf_bytes or not pdf_bytes.strip():
        return _finalize_pages_readability_metadata(
            [
                {
                    "page_no": 1,
                    "page_number": 1,
                    "raw_text": "",
                    "clean_text": "",
                    "section_title": f"Trang 1 - Tài liệu trống ({filename})",
                    "readable": False,
                    "is_readable": False,
                    "is_ocr": False,
                    "ocr_confidence": None,
                    "extraction_source": "EMPTY_PAGE",
                    "status": "INSUFFICIENT_DATA_OCR_REQUIRED",
                    "text_quality": 0.0,
                    "font_corrupted": False,
                    "legacy_font_repaired": 0,
                }
            ]
        )

    pages_result: List[Dict[str, Any]] = []
    is_pdf_header = pdf_bytes.lstrip().startswith(b"%PDF")

    # 0. Check if it's our embedded synthetic PDF with explicit %%PAGE_START markers first
    if b"%%PAGE_START" in pdf_bytes:
        for idx, txt in enumerate(_extract_text_from_synthetic_pdf_bytes(pdf_bytes), start=1):
            pages_result.append(
                _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
            )
        if pages_result:
            return _finalize_pages_readability_metadata(pages_result)

    if is_pdf_header:
        pdf_opened = False
        # 1. Try PyMuPDF with per-page inspection and real OCR fallback
        if _pymupdf is not None:
            try:
                doc = _pymupdf.open(stream=pdf_bytes, filetype="pdf")
                pdf_opened = len(doc) > 0
                for idx, page in enumerate(doc, start=1):
                    txt, rep_cnt, bad_cnt = _extract_pymupdf_page_text(page)
                    page_rec = _evaluate_text_layer_page(
                        page_no=idx,
                        raw_page=txt,
                        rep_cnt=rep_cnt,
                        bad_cnt=bad_cnt,
                        filename=filename,
                        pymupdf_page=page,
                    )
                    pages_result.append(page_rec)
                doc.close()
            except Exception:
                pages_result = []
                pdf_opened = False

        # 2. Try pdfplumber if PyMuPDF did not open the PDF
        if not pdf_opened and not pages_result:
            try:
                import pdfplumber  # type: ignore

                with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                    pdf_opened = len(pdf.pages) > 0
                    for idx, page in enumerate(pdf.pages, start=1):
                        txt = _repair_vietnamese_text(page.extract_text() or "")
                        has_imgs = bool(getattr(page, "images", None))
                        pages_result.append(
                            _evaluate_text_layer_page(
                                page_no=idx,
                                raw_page=txt,
                                rep_cnt=0,
                                bad_cnt=0,
                                filename=filename,
                                pymupdf_page=None,
                                has_images_hint=has_imgs,
                            )
                        )
            except Exception:
                pages_result = []
                pdf_opened = False

        # 3. Try pypdf / PyPDF2 if still not opened
        if not pdf_opened and not pages_result:
            for mod_name in ("pypdf", "PyPDF2"):
                try:
                    mod = __import__(mod_name)
                    reader = mod.PdfReader(io.BytesIO(pdf_bytes))
                    pdf_opened = len(reader.pages) > 0
                    for idx, page in enumerate(reader.pages, start=1):
                        txt = _repair_vietnamese_text(page.extract_text() or "")
                        pages_result.append(
                            _evaluate_text_layer_page(
                                page_no=idx,
                                raw_page=txt,
                                rep_cnt=0,
                                bad_cnt=0,
                                filename=filename,
                                pymupdf_page=None,
                            )
                        )
                    if pdf_opened:
                        break
                except Exception:
                    continue

        # 4. Fallback strictly for explicit (text) Tj synthetic streams when no PDF reader could open it
        if not pdf_opened and not pages_result:
            for idx, txt in enumerate(_extract_text_from_synthetic_pdf_bytes(pdf_bytes), start=1):
                pages_result.append(
                    _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
                )

        # If a valid or minimal %PDF has 0 pages or could not yield any page entries, record 1 unreadable page
        if not pages_result:
            has_img_marker = (b"/Subtype /Image" in pdf_bytes) or (b"/Image" in pdf_bytes)
            pages_result.append(
                {
                    "page_no": 1,
                    "page_number": 1,
                    "raw_text": "",
                    "clean_text": "",
                    "section_title": f"Trang 1 - Cần OCR / PDF không có lớp văn bản ({filename})",
                    "readable": False,
                    "is_readable": False,
                    "is_ocr": False,
                    "ocr_confidence": None,
                    "extraction_source": "UNREADABLE_IMAGE_PAGE" if has_img_marker else "EMPTY_PAGE",
                    "status": "INSUFFICIENT_DATA_OCR_REQUIRED",
                    "text_quality": 0.0,
                    "font_corrupted": False,
                    "legacy_font_repaired": 0,
                }
            )
        return _finalize_pages_readability_metadata(pages_result)

    # 4b. Microsoft Word (.docx) extraction (paragraphs + structured tables)
    if _is_docx_payload(pdf_bytes, filename):
        docx_blocks = _extract_docx_blocks(pdf_bytes)
        for idx, txt in enumerate(_split_structured_blocks_into_pages(docx_blocks), start=1):
            page_rec = _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
            if page_rec.get("readable"):
                page_rec["extraction_source"] = "DOCX_PARSER"
            pages_result.append(page_rec)
        if pages_result:
            return _finalize_pages_readability_metadata(pages_result)

    # 4c. Web/Investor-Relations HTML (.html / .htm) extraction via stdlib HTMLParser
    if _is_html_payload(pdf_bytes, filename):
        html_blocks = _extract_html_blocks(pdf_bytes)
        for idx, txt in enumerate(_split_structured_blocks_into_pages(html_blocks), start=1):
            page_rec = _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
            if page_rec.get("readable"):
                page_rec["extraction_source"] = "HTML_PARSER"
            pages_result.append(page_rec)
        if pages_result:
            return _finalize_pages_readability_metadata(pages_result)

    # 5. Plain text input (ONLY when input is NOT a binary PDF/DOCX/HTML file)
    text_str = _decode_plain_text_bytes(pdf_bytes)
    text_str = _repair_vietnamese_text(text_str)
    for idx, txt in enumerate(_split_plain_text_into_pages(text_str), start=1):
        pages_result.append(
            _evaluate_text_layer_page(idx, txt, 0, 0, filename=filename, pymupdf_page=None)
        )

    if not pages_result:
        pages_result.append(
            {
                "page_no": 1,
                "page_number": 1,
                "raw_text": "",
                "clean_text": "",
                "section_title": f"Trang 1 - Tài liệu trống ({filename})",
                "readable": False,
                "is_readable": False,
                "is_ocr": False,
                "ocr_confidence": None,
                "extraction_source": "EMPTY_PAGE",
                "status": "INSUFFICIENT_DATA_OCR_REQUIRED",
                "text_quality": 0.0,
                "font_corrupted": False,
                "legacy_font_repaired": 0,
            }
        )
    return _finalize_pages_readability_metadata(pages_result)


def _is_docx_payload(raw_bytes: bytes, filename: str = "") -> bool:
    fname = (filename or "").lower()
    if raw_bytes[:4] != b"PK\x03\x04":
        return False
    if fname.endswith(".docx"):
        return True
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            return "word/document.xml" in zf.namelist()
    except Exception:
        return False


def _extract_docx_blocks(docx_bytes: bytes) -> List[Tuple[bool, str]]:
    """Extracts ordered (is_heading, text) blocks from .docx paragraphs & tables."""
    blocks: List[Tuple[bool, str]] = []
    try:
        from docx import Document as _DocxDocument  # type: ignore
        from docx.oxml.table import CT_Tbl  # type: ignore
        from docx.oxml.text.paragraph import CT_P  # type: ignore
        from docx.table import Table as _DocxTable  # type: ignore
        from docx.text.paragraph import Paragraph as _DocxPara  # type: ignore

        doc = _DocxDocument(io.BytesIO(docx_bytes))
        for child in doc.element.body.iterchildren():
            if isinstance(child, CT_P):
                para = _DocxPara(child, doc)
                txt = _clean_page_text(para.text or "")
                if not txt:
                    continue
                style_name = str(getattr(para.style, "name", "") or "").lower()
                is_heading = "heading" in style_name or "title" in style_name
                blocks.append((is_heading, txt))
            elif isinstance(child, CT_Tbl):
                tbl = _DocxTable(child, doc)
                row_lines: List[str] = []
                for row in tbl.rows[:40]:
                    cells = [_clean_page_text(c.text or "").replace("\n", " ") for c in row.cells]
                    if any(cells):
                        row_lines.append(" | ".join(cells))
                if row_lines:
                    blocks.append((False, "[Bảng DOCX]:\n" + "\n".join(row_lines)))
        return blocks
    except Exception:
        # Lightweight XML fallback if python-docx is unavailable
        try:
            import xml.etree.ElementTree as ET

            with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            for p_elem in root.iter():
                if p_elem.tag.endswith("}p"):
                    texts = [el.text for el in p_elem.iter() if el.tag.endswith("}t") and el.text]
                    joined = _clean_page_text("".join(texts))
                    if joined:
                        blocks.append((False, joined))
        except Exception:
            pass
    return blocks


class _CleanHtmlTextParser(HTMLParser):
    """Minimal stdlib HTML extractor preserving headings, paragraphs, list items, and table rows."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "template"}
    _HEADING_TAGS = {"h1", "h2", "h3", "h4"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_heading = False
        self._in_block = False
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._buf: List[str] = []
        self._cell_buf: List[str] = []
        self._row_cells: List[str] = []
        self._table_rows: List[str] = []
        self.blocks: List[Tuple[bool, str]] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t in self._HEADING_TAGS:
            self._flush_buf()
            self._in_heading = True
            self._in_block = True
        elif t in {"p", "li", "blockquote", "pre", "article", "section"}:
            if not self._in_table:
                self._flush_buf()
                self._in_block = True
        elif t == "br":
            if self._in_cell:
                self._cell_buf.append(" ")
            else:
                self._buf.append("\n")
        elif t == "table":
            self._flush_buf()
            self._in_table = True
            self._table_rows = []
        elif t == "tr" and self._in_table:
            self._in_row = True
            self._row_cells = []
        elif t in {"th", "td"} and self._in_row:
            self._in_cell = True
            self._cell_buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return
        if t in self._HEADING_TAGS:
            self._flush_buf()
            self._in_heading = False
            self._in_block = False
        elif t in {"p", "li", "blockquote", "pre", "article", "section"} and not self._in_table:
            self._flush_buf()
            self._in_block = False
        elif t in {"th", "td"} and self._in_cell:
            cell_txt = _clean_page_text("".join(self._cell_buf)).replace("\n", " ")
            self._row_cells.append(cell_txt)
            self._in_cell = False
            self._cell_buf = []
        elif t == "tr" and self._in_row:
            if any(c.strip() for c in self._row_cells):
                self._table_rows.append(" | ".join(self._row_cells))
            self._in_row = False
            self._row_cells = []
        elif t == "table" and self._in_table:
            if self._table_rows:
                self.blocks.append((False, "[Bảng HTML]:\n" + "\n".join(self._table_rows[:40])))
            self._in_table = False
            self._table_rows = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0 or not data:
            return
        if self._in_cell:
            self._cell_buf.append(data)
        else:
            self._buf.append(data)

    def _flush_buf(self) -> None:
        txt = _clean_page_text("".join(self._buf))
        self._buf = []
        if txt:
            self.blocks.append((self._in_heading, txt))


def _is_html_payload(raw_bytes: bytes, filename: str = "") -> bool:
    fname = (filename or "").lower()
    if fname.endswith((".html", ".htm")):
        return True
    head = raw_bytes[:512].decode("utf-8", errors="ignore").lstrip().lower()
    return head.startswith("<!doctype html") or head.startswith("<html")


def _extract_html_blocks(html_bytes: bytes) -> List[Tuple[bool, str]]:
    text = _decode_plain_text_bytes(html_bytes)
    parser = _CleanHtmlTextParser()
    parser.feed(text)
    parser.close()
    parser._flush_buf()
    return parser.blocks


def _split_structured_blocks_into_pages(
    blocks: List[Tuple[bool, str]], target_words: int = 320
) -> List[str]:
    """Groups ordered (is_heading, block_text) pairs into clean logical pages."""
    if not blocks:
        return []
    pages: List[str] = []
    cur_parts: List[str] = []
    cur_words = 0
    for is_heading, txt in blocks:
        wc = len(txt.split())
        if (is_heading and cur_words >= 80) or (cur_words > 0 and cur_words + wc > target_words):
            pages.append("\n\n".join(cur_parts))
            cur_parts = [txt]
            cur_words = wc
        else:
            cur_parts.append(txt)
            cur_words += wc
    if cur_parts:
        pages.append("\n\n".join(cur_parts))
    return pages


def extract_pages_from_document(file_bytes: bytes, filename: str = "report.pdf") -> List[Dict[str, Any]]:
    """Unified multi-format document extractor supporting PDF, DOCX, HTML, and plain text."""
    return extract_pages_from_pdf(file_bytes, filename=filename)


def chunk_report_pages(
    pages: List[Dict[str, Any]],
    report_id: str,
    target_words: int = 320,
    overlap_words: int = 45,
) -> List[Dict[str, Any]]:
    """
    Splits readable report pages into sentence-aware chunks while preserving page numbers
    and section titles. Guarantees that sentences are intact so verbatim quotes
    always match source chunks. Unreadable/empty pages (readable == False) are not chunked.
    """
    chunks: List[Dict[str, Any]] = []
    chunk_idx = 1

    for p_idx, page in enumerate(pages, start=1):
        if page.get("readable") is False or page.get("is_readable") is False:
            continue
        if page.get("status") == "INSUFFICIENT_DATA_OCR_REQUIRED":
            continue
        page_no = int(page.get("page_no", p_idx) or p_idx)
        raw_or_clean = (
            page.get("clean_text")
            or page.get("raw_text")
            or page.get("text")
            or ""
        )
        clean_text = _clean_page_text(str(raw_or_clean))
        if not clean_text:
            continue

        section_title = str(
            page.get("section_title") or _detect_section_title(clean_text, page_no)
        )
        is_ocr = bool(page.get("is_ocr", False))
        raw_ocr_conf = page.get("ocr_confidence")
        ocr_confidence: Optional[float] = (
            float(raw_ocr_conf) if (is_ocr and raw_ocr_conf is not None) else None
        )
        text_quality = float(
            page.get("text_quality", 1.0) if page.get("text_quality") is not None else 1.0
        )
        font_corrupted = bool(page.get("font_corrupted", False))
        extraction_source = str(page.get("extraction_source") or "TEXT_LAYER")

        def _append_chunk(chunk_text: str) -> None:
            nonlocal chunk_idx
            chunks.append(
                {
                    "chunk_id": f"{report_id}_c{chunk_idx:04d}",
                    "report_id": report_id,
                    "page_no": page_no,
                    "section_title": section_title,
                    "text": chunk_text,
                    "word_count": len(chunk_text.split()),
                    "readable": True,
                    "is_readable": True,
                    "is_ocr": is_ocr,
                    "ocr_confidence": ocr_confidence,
                    "extraction_source": extraction_source,
                    "text_quality": text_quality,
                    "font_corrupted": font_corrupted,
                }
            )
            chunk_idx += 1

        words_total = clean_text.split()
        if len(words_total) <= target_words:
            _append_chunk(clean_text)
            continue

        # Sentence-aware splitting for pages longer than target_words
        sentences = [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+|\n+", clean_text)
            if s.strip()
        ]
        current_sents: List[str] = []
        current_w_count = 0

        for sent in sentences:
            s_words = len(sent.split())
            if current_sents and (current_w_count + s_words > target_words):
                _append_chunk(" ".join(current_sents).strip())

                # Build sentence overlap
                overlap_sents: List[str] = []
                overlap_w = 0
                for prev_s in reversed(current_sents):
                    pw = len(prev_s.split())
                    if overlap_w + pw <= overlap_words or not overlap_sents:
                        overlap_sents.insert(0, prev_s)
                        overlap_w += pw
                    else:
                        break
                current_sents = overlap_sents + [sent]
                current_w_count = sum(len(x.split()) for x in current_sents)
            else:
                current_sents.append(sent)
                current_w_count += s_words

        if current_sents:
            _append_chunk(" ".join(current_sents).strip())

    return chunks


def _make_page(page_no: int, section_title: str, paragraph: str) -> Dict[str, Any]:
    full_text = f"{section_title}\n{paragraph.strip()}"
    return {
        "page_no": page_no,
        "page_number": page_no,
        "raw_text": full_text,
        "clean_text": full_text,
        "section_title": section_title,
        "readable": True,
        "is_readable": True,
        "is_ocr": False,
        "ocr_confidence": None,
        "extraction_source": "TEXT_LAYER",
        "status": "OK",
        "text_quality": 1.0,
        "font_corrupted": False,
    }


# ==============================================================================
# BUILT-IN DATASET: 6 REALISTIC VIETNAMESE ANNUAL REPORTS (2023-2024)
# Across 3 target industries:
#   - NH (Ngân hàng – Tài chính): VCB_2024, BIDV_2023
#   - CN (Công nghệ – Viễn thông): FPT_2024, CTR_2023
#   - SX (Sản xuất – Bán lẻ): VNM_2023, HPG_2024
# ==============================================================================

SAMPLE_REPORTS: List[Dict[str, Any]] = [
    # --------------------------------------------------------------------------
    # 1. VIETCOMBANK 2024 (NH - Ngân hàng TMCP Ngoại thương Việt Nam)
    # --------------------------------------------------------------------------
    {
        "report_id": "VCB_2024",
        "ticker": "VCB",
        "company_name": "Ngân hàng TMCP Ngoại thương Việt Nam (Vietcombank)",
        "industry_id": "NH",
        "fiscal_year": 2024,
        "expert_ground_truth_scores": {
            "CX1": 3, "CX2": 3, "CX3": 3,
            "ST1": 3, "ST2": 3, "ST3": 3,
            "IN1": 3, "IN2": 3, "IN3": 3,
            "OP1": 3, "OP2": 3, "OP3": 2,
            "CU1": 3, "CU2": 3, "CU3": 2,
            "DA1": 3, "DA2": 3, "DA3": 3,
        },
        "pages": [
            _make_page(
                1,
                "Báo cáo Trải nghiệm Khách hàng Số - Ngân hàng số VCB Digibank (CX1)",
                "Trong năm 2024, Vietcombank đã triển khai nâng cấp toàn diện nền tảng ngân hàng số VCB Digibank và Mobile App thế hệ mới cho khách hàng cá nhân và doanh nghiệp. Kết thúc năm 2024, kênh tương tác và bán hàng số VCB Digibank đạt hơn 14,5 triệu khách hàng sử dụng thường xuyên, chiếm 92% tổng số giao dịch toàn ngân hàng với quy mô mở mới tài khoản trực tuyến qua eKYC tăng 38% so với cùng kỳ.",
            ),
            _make_page(
                2,
                "Cá nhân hóa Sản phẩm và Dịch vụ Tài chính Số (CX2)",
                "Vietcombank đã triển khai hệ thống gợi ý sản phẩm thông minh dựa trên AI và Big Data nhằm cá nhân hóa sản phẩm, dịch vụ số theo hành vi chi tiêu của từng phân khúc khách hàng trên VCB Digibank. Giải pháp cá nhân hóa ưu đãi thẻ và gói vay trực tuyến đã mang lại tỷ lệ chuyển đổi đạt 28% và phục vụ hơn 6,2 triệu người dùng nhận khuyến nghị tài chính tự động hàng tháng.",
            ),
            _make_page(
                3,
                "Chăm sóc Khách hàng Đa kênh Hợp nhất Omni-channel (CX3)",
                "Ngân hàng đã vận hành hệ thống chăm sóc khách hàng đa kênh Omni-channel kết hợp CRM tập trung và Trợ lý ảo VCB Digibot tích hợp AI trên tổng đài Contact Center, website và ứng dụng di động. Trong năm 2024, Trợ lý ảo Chatbot đã xử lý tự động 84% yêu cầu tra cứu và hỗ trợ hơn 4,8 triệu giao dịch giải đáp khách hàng với mức độ hài lòng CSAT đạt 96%.",
            ),
            _make_page(
                4,
                "Tầm nhìn và Mục tiêu Chiến lược Chuyển đổi số đến năm 2025 - 2030 (ST1)",
                "Hội đồng quản trị Vietcombank đã triển khai đề án chiến lược chuyển đổi số toàn hàng với mục tiêu đưa Vietcombank trở thành ngân hàng số đứng đầu Việt Nam về trải nghiệm khách hàng và quản trị dữ liệu. Đến hết năm 2024, ngân hàng đã hoàn thành 95% các sáng kiến trọng điểm trong lộ trình chiến lược số hóa giai đoạn 2021-2025 và số hóa thành công hơn 320 hành trình nghiệp vụ cốt lõi.",
            ),
            _make_page(
                5,
                "Kế hoạch Phân bổ Ngân sách và Đầu tư Công nghệ Trọng điểm (ST2)",
                "Trong năm tài chính 2024, Ban Tổng Giám đốc đã phê duyệt và giải ngân ngân sách đầu tư chuyển đổi số đạt hơn 2.450 tỷ đồng, chiếm 18,5% tổng chi phí đầu tư phát triển của toàn ngân hàng. Nguồn vốn đầu tư công nghệ được phân bổ trực tiếp cho hạ tầng Cloud, nâng cấp Core Banking và các dự án AI nhằm tối ưu hóa hiệu suất sinh lời trên vốn đầu tư công nghệ.",
            ),
            _make_page(
                6,
                "Đổi mới Mô hình Kinh doanh Dựa trên Hệ sinh thái Ngân hàng Mở (ST3)",
                "Vietcombank đã triển khai mô hình kinh doanh ngân hàng mở Open Banking thông qua cổng kết nối Open API tích hợp trực tiếp với các siêu ứng dụng thương mại điện tử, ví điện tử và dịch vụ công quốc gia. Mô hình hợp tác hệ sinh thái số này đã kết nối hơn 1.200 đối tác doanh nghiệp và đóng góp tăng 31% doanh thu phí dịch vụ thanh toán số trong năm 2024.",
            ),
            _make_page(
                7,
                "Hạ tầng Điện toán Đám mây Private Cloud và Trung tâm Dữ liệu (IN1)",
                "Vietcombank đã vận hành hạ tầng điện toán đám mây Private Cloud kết hợp kiến trúc Microservices tại 2 Trung tâm Dữ liệu Data Center đạt chuẩn quốc tế Tier III. Hệ thống hạ tầng mạng lõi SD-WAN và đám mây nội bộ đã đáp ứng 99,99% thời gian hoạt động liên tục và chịu tải hơn 15.000 giao dịch mỗi giây trong các khung giờ cao điểm.",
            ),
            _make_page(
                8,
                "Hệ thống Phần mềm Quản trị Lõi Core Banking và ERP (IN2)",
                "Ngân hàng đã hoàn thành vận hành hệ thống phần mềm quản trị lõi Core Banking Signature thế hệ mới đồng bộ cùng nền tảng CRM, hệ thống quản trị nguồn lực ERP và hệ thống khởi tạo khoản vay số VCB Tablet. Việc tích hợp đồng bộ Core Banking và ERP đã rút ngắn 65% thời gian xử lý hồ sơ tín dụng và phục vụ ổn định hơn 90 triệu giao dịch hạch toán mỗi ngày.",
            ),
            _make_page(
                9,
                "Năng lực An toàn Thông tin và Bảo mật Mạng Đa lớp (IN3)",
                "Vietcombank đã áp dụng tiêu chuẩn an toàn thông tin quốc tế ISO/IEC 27001 và chứng chỉ bảo mật thẻ PCI DSS phiên bản mới nhất kết hợp Trung tâm Điều hành An ninh mạng SOC hoạt động liên tục. Trong năm 2024, hệ thống bảo mật SOC và xác thực sinh trắc học đã ngăn chặn tự động 99,8% các cuộc tấn công mạng và bảo vệ an toàn cho hơn 14 triệu khách hàng.",
            ),
            _make_page(
                10,
                "Số hóa Quy trình Nội bộ và Văn phòng Điện tử E-Office (OP1)",
                "Ngân hàng đã triển khai toàn diện hệ thống văn phòng điện tử E-Office và chữ ký số tập trung cho toàn bộ các phòng ban tại Trụ sở chính và mạng lưới chi nhánh. Đến cuối năm 2024, 94% văn bản tờ trình phê duyệt nội bộ được xử lý hoàn toàn trên môi trường không giấy tờ, giúp tiết kiệm hơn 45 tỷ đồng chi phí in ấn và hành chính mỗi năm.",
            ),
            _make_page(
                11,
                "Tự động hóa Quy trình Nghiệp vụ bằng Robot Phần mềm RPA (OP2)",
                "Vietcombank đã vận hành hệ thống tự động hóa quy trình nghiệp vụ bằng công nghệ RPA kết hợp nhận diện ký tự quang học OCR trong khâu đối soát thanh toán, hậu kiểm tín dụng và hạch toán kế toán nội bộ. Hơn 180 robot ảo RPA đã tự động hóa 85% thao tác nhập liệu lặp lại và tiết kiệm hơn 320 nghìn giờ làm việc thủ công trong năm 2024.",
            ),
            _make_page(
                12,
                "Quản trị Rủi ro Tín dụng và Chuỗi Cung ứng Số (OP3)",
                "Vietcombank đang triển khai hệ thống quản trị rủi ro hoạt động, cảnh báo sớm rủi ro tín dụng theo chuẩn Basel III kết hợp cổng tài trợ chuỗi cung ứng trực tuyến dành cho khách hàng doanh nghiệp. Hệ thống phần mềm quản trị rủi ro tập trung giúp Khối Quản trị rủi ro giám sát hạn mức tín dụng và dòng tiền giao dịch theo thời gian thực trên nền tảng số.",
            ),
            _make_page(
                13,
                "Bộ máy Lãnh đạo và Ủy ban Chuyển đổi số Chuyên trách (CU1)",
                "Hội đồng quản trị đã thành lập và vận hành Ủy ban Chuyển đổi số cùng Khối Chuyển đổi số và Trung tâm Ngân hàng số dưới sự điều hành trực tiếp của Giám đốc Chuyển đổi số CDO và Giám đốc Công nghệ CIO. Đội ngũ chuyên trách chuyển đổi số của ngân hàng hiện quy tụ hơn 850 kỹ sư công nghệ, chuyên gia dữ liệu và kiến trúc sư hệ thống làm việc theo mô hình Agile.",
            ),
            _make_page(
                14,
                "Đào tạo Kỹ năng Số và Phát triển Văn hóa Đổi mới Sáng tạo (CU2)",
                "Ngân hàng đã triển khai học viện đào tạo trực tuyến E-learning nhằm nâng cao kỹ năng số, phân tích dữ liệu và phương pháp làm việc Agile cho toàn thể cán bộ nhân viên. Trong năm 2024, 98% nhân sự trên toàn hệ thống đã hoàn thành các khóa đào tạo kỹ năng số với tổng cộng hơn 650 nghìn giờ học trực tuyến và hàng trăm sáng kiến cải tiến số được vinh danh.",
            ),
            _make_page(
                15,
                "Môi trường Làm việc Số Linh hoạt Digital Workplace (CU3)",
                "Vietcombank đã đưa vào vận hành môi trường làm việc số Digital Workplace tích hợp cổng thông tin nhân sự tự phục vụ, hệ thống họp trực tuyến bảo mật và không gian cộng tác nhóm cho các dự án liên phòng ban. Nền tảng làm việc số giúp các nhóm dự án Agile phối hợp linh hoạt và chia sẻ tri thức nghiệp vụ nhanh chóng trên toàn hệ thống.",
            ),
            _make_page(
                16,
                "Xây dựng Kho Dữ liệu Tập trung Enterprise Data Warehouse và Data Lake (DA1)",
                "Ngân hàng đã hoàn thành xây dựng và vận hành kho dữ liệu tập trung Enterprise Data Warehouse kết hợp nền tảng Data Lake lưu trữ dữ liệu có cấu trúc và phi cấu trúc từ toàn bộ các kênh giao dịch. Kho dữ liệu tập trung hiện đồng bộ tự động 99% dữ liệu giao dịch từ Core Banking và VCB Digibank với dung lượng xử lý hơn 450 tỷ bản ghi lịch sử.",
            ),
            _make_page(
                17,
                "Chuẩn hóa Quy trình Quản trị và Làm sạch Dữ liệu Data Governance (DA2)",
                "Vietcombank đã áp dụng khung quản trị dữ liệu Data Governance và hệ thống quản lý dữ liệu chủ Master Data Management nhằm chuẩn hóa, làm sạch dữ liệu khách hàng trên toàn hàng. Quy trình kiểm soát chất lượng dữ liệu tự động đã chuẩn hóa 97% hồ sơ định danh khách hàng và đồng bộ dữ liệu sinh trắc học cho hơn 11 triệu khách hàng cá nhân.",
            ),
            _make_page(
                18,
                "Ứng dụng Phân tích Dữ liệu Lớn Big Data, BI và Trí tuệ Nhân tạo AI (DA3)",
                "Trung tâm Dữ liệu và Phân tích của Vietcombank đã triển khai các mô hình Machine Learning, AI chấm điểm tín dụng tự động và hệ thống báo cáo quản trị thông minh PowerBI trên nền tảng Big Data. Các mô hình AI phân tích dữ liệu lớn đã hỗ trợ phê duyệt tự động 78% khoản vay tiêu dùng trực tuyến và cung cấp hơn 420 bảng điều khiển BI thời gian thực cho lãnh đạo.",
            ),
            # Noise pages (Accounting / Audit / Dividend / Shareholder structure)
            _make_page(
                19,
                "Thuyết minh Báo cáo Tài chính Hợp nhất - Chính sách Kế toán và Khấu hao",
                "Báo cáo tài chính hợp nhất được lập theo Chuẩn mực Kế toán Việt Nam và các quy định của Ngân hàng Nhà nước về chế độ kế toán tổ chức tín dụng. Tài sản cố định hữu hình được ghi nhận theo nguyên giá trừ đi giá trị hao mòn lũy kế. Khấu hao tài sản cố định được tính theo phương pháp đường thẳng dựa trên thời gian hữu dụng ước tính của nhà cửa vật kiến trúc và phương tiện vận tải.",
            ),
            _make_page(
                20,
                "Báo cáo của Kiểm toán Độc lập và Phương án Phân phối Lợi nhuận Chia Cổ tức",
                "Theo ý kiến của công ty kiểm toán độc lập, báo cáo tài chính hợp nhất đã phản ánh trung thực và hợp lý tình hình tài chính hợp nhất của ngân hàng tại ngày 31 tháng 12. Đại hội đồng cổ đông thông qua phương án trích lập quỹ dự trữ bổ sung vốn điều lệ, quỹ dự phòng tài chính, quỹ khen thưởng phúc lợi và phương án chi trả cổ tức bằng cổ phiếu theo quy định pháp luật.",
            ),
            _make_page(
                21,
                "Cơ cấu Cổ đông, Giao dịch Cổ phiếu Quỹ và Thù lao Hội đồng Quản trị",
                "Danh sách cổ đông lớn nắm giữ trên năm phần trăm vốn điều lệ bao gồm cổ đông nhà nước và cổ đông chiến lược nước ngoài Mizuho Bank. Trong năm tài chính, ngân hàng không phát sinh giao dịch mua bán cổ phiếu quỹ. Thù lao của Hội đồng quản trị và Ban Kiểm soát được chi trả theo nghị quyết của Đại hội đồng cổ đông thường niên và hạch toán vào chi phí quản lý chung.",
            ),
            _make_page(
                22,
                "Bảng Cân đối Kế toán Tóm tắt - Tiền mặt, Vàng bạc và Chứng khoán Kinh doanh",
                "Khoản mục tiền mặt, vàng bạc đá quý tại quỹ và tiền gửi thanh toán tại Ngân hàng Nhà nước được đối chiếu biên bản kiểm kê định kỳ cuối kỳ kế toán. Chứng khoán nợ do Chính phủ phát hành được ghi nhận theo giá gốc và trích lập dự phòng giảm giá chứng khoán theo thông tư hướng dẫn hiện hành của Bộ Tài chính.",
            ),
        ],
    },
    # --------------------------------------------------------------------------
    # 2. BIDV 2023 (NH - Ngân hàng TMCP Đầu tư và Phát triển Việt Nam)
    # --------------------------------------------------------------------------
    {
        "report_id": "BIDV_2023",
        "ticker": "BID",
        "company_name": "Ngân hàng TMCP Đầu tư và Phát triển Việt Nam (BIDV)",
        "industry_id": "NH",
        "fiscal_year": 2023,
        "expert_ground_truth_scores": {
            "CX1": 3, "CX2": 2, "CX3": 3,
            "ST1": 3, "ST2": 2, "ST3": 3,
            "IN1": 2, "IN2": 3, "IN3": 3,
            "OP1": 3, "OP2": 2, "OP3": 2,
            "CU1": 3, "CU2": 3, "CU3": 2,
            "DA1": 3, "DA2": 2, "DA3": 2,
        },
        "pages": [
            _make_page(
                1,
                "Kênh Tương tác và Bán hàng Ngân hàng Số BIDV SmartBanking (CX1)",
                "Trong năm 2023, BIDV đã triển khai đồng bộ hệ sinh thái ngân hàng số BIDV SmartBanking cho khách hàng cá nhân và nền tảng số BIDV iBank cho khách hàng tổ chức. Tổng số lượng khách hàng đăng ký sử dụng kênh số đạt hơn 9,6 triệu người dùng với tỷ trọng giao dịch qua kênh số đạt 91% tổng lượng giao dịch toàn hệ thống và thu hút hơn 2,1 triệu khách hàng mới qua eKYC.",
            ),
            _make_page(
                2,
                "Cá nhân hóa Dịch vụ và Giao diện Ngân hàng Số theo Phân khúc (CX2)",
                "BIDV đã triển khai tính năng tùy biến giao diện và cá nhân hóa danh mục sản phẩm dịch vụ số trên ứng dụng Mobile App BIDV SmartBanking dựa trên độ tuổi, khung giờ và thói quen giao dịch của khách hàng. Hệ thống CRM phân tích hành vi khách hàng đang vận hành ổn định để hiển thị các gói tiết kiệm trực tuyến và thẻ tín dụng phù hợp cho từng nhóm khách hàng mục tiêu.",
            ),
            _make_page(
                3,
                "Hệ thống Chăm sóc Khách hàng Đa kênh Omni-channel (CX3)",
                "Ngân hàng đã hoàn thành triển khai hệ thống chăm sóc khách hàng đa kênh Omni-channel tích hợp tổng đài thông minh, mạng xã hội và Trợ lý ảo Chatbot AI trên ứng dụng di động. Trong năm 2023, hệ thống chăm sóc khách hàng số đã tiếp nhận và xử lý hơn 5,4 triệu lượt tương tác khách hàng với tỷ lệ phản hồi tự động qua Chatbot đạt 79%.",
            ),
            _make_page(
                4,
                "Chiến lược Chuyển đổi số Toàn diện Giai đoạn 2021 - 2025 (ST1)",
                "Hội đồng quản trị BIDV đã ban hành và triển khai Chiến lược chuyển đổi số đến năm 2025, tầm nhìn 2030 với mục tiêu số hóa toàn diện hoạt động ngân hàng bán lẻ và bán buôn. Tính đến cuối năm 2023, ngân hàng đã hoàn thành 86% mục tiêu lộ trình chuyển đổi số giai đoạn đầu và đưa vào vận hành hơn 240 quy trình dịch vụ số hóa cho khách hàng.",
            ),
            _make_page(
                5,
                "Kế hoạch Phân bổ Nguồn lực và Ngân sách Đầu tư Chuyển đổi số (ST2)",
                "Ban Tổng Giám đốc BIDV đã phê duyệt và triển khai cơ chế ưu tiên phân bổ ngân sách đầu tư công nghệ thông tin hàng năm cho các dự án chuyển đổi số trọng điểm. Nguồn vốn đầu tư được tập trung cho việc hiện đại hóa hệ thống Core Banking, nâng cấp hạ tầng máy chủ trung tâm và mua sắm bản quyền phần mềm bảo mật trên toàn hệ thống.",
            ),
            _make_page(
                6,
                "Đổi mới Mô hình Kinh doanh Ngân hàng Mở Open API (ST3)",
                "BIDV đã triển khai nền tảng Open API nhằm phát triển mô hình kinh doanh Ngân hàng như một Dịch vụ (BaaS) kết nối trực tiếp với hệ thống ERP của doanh nghiệp và các cổng thanh toán Fintech. Giải pháp ngân hàng mở đã kết nối hơn 850 đối tác tài chính và xử lý hơn 120 triệu giao dịch thanh toán tự động qua API trong năm 2023.",
            ),
            _make_page(
                7,
                "Hạ tầng Điện toán Đám mây và Mạng Lõi Ngân hàng (IN1)",
                "Ngân hàng đang vận hành hạ tầng ảo hóa máy chủ và điện toán đám mây nội bộ Private Cloud tại Trung tâm Dữ liệu chính và Trung tâm Dữ liệu dự phòng thảm họa. Kiến trúc mạng lõi và nền tảng container hóa đã được triển khai nhằm sẵn sàng mở rộng tài nguyên tính toán cho các ứng dụng ngân hàng số hiện đại.",
            ),
            _make_page(
                8,
                "Chuyển đổi Hệ thống Quản trị Lõi Core Banking Profile (IN2)",
                "Trong năm 2023, BIDV đã hoàn thành chuyển đổi và vận hành chính thức hệ thống Core Banking Profile thế hệ mới thay thế hệ thống lõi cũ trên toàn bộ 189 chi nhánh trong nước. Hệ thống Core Banking mới tích hợp cùng CRM và ERP đã nâng công suất xử lý lên gấp 5 lần và đáp ứng hơn 65 triệu giao dịch ngân hàng mỗi ngày.",
            ),
            _make_page(
                9,
                "Năng lực An toàn Thông tin và Giám sát An ninh Mạng SOC (IN3)",
                "BIDV đã áp dụng hệ thống quản lý an toàn thông tin theo tiêu chuẩn quốc tế ISO/IEC 27001 và chứng chỉ bảo mật PCI DSS kết hợp Trung tâm Giám sát An ninh mạng SOC. Trong năm 2023, hệ thống phòng thủ bảo mật đa lớp đã phát hiện và xử lý tự động 99,5% cảnh báo rủi ro an ninh mạng và đạt 100% yêu cầu tuân thủ an toàn thông tin của Ngân hàng Nhà nước.",
            ),
            _make_page(
                10,
                "Số hóa Quy trình Nội bộ và Văn phòng Điện tử B.One (OP1)",
                "Ngân hàng đã triển khai hệ thống văn phòng điện tử E-Office mang tên B.One tích hợp chữ ký số nội bộ cho toàn thể cán bộ nhân viên tại Trụ sở chính và các chi nhánh. Tỷ lệ xử lý văn bản và phê duyệt tờ trình trên môi trường điện tử đạt 90%, giúp rút ngắn 50% thời gian luân chuyển hồ sơ hành chính nội bộ.",
            ),
            _make_page(
                11,
                "Tự động hóa Quy trình Nghiệp vụ Tác nghiệp với RPA (OP2)",
                "BIDV đang triển khai công nghệ tự động hóa quy trình bằng robot phần mềm RPA kết hợp OCR tại Trung tâm Tác nghiệp Tài trợ Thương mại và Trung tâm Xử lý Nợ. Các robot phần mềm RPA đã được đưa vào vận hành để tự động kiểm tra bộ chứng từ thanh toán quốc tế và đối soát dữ liệu giao dịch cuối ngày.",
            ),
            _make_page(
                12,
                "Số hóa Quản trị Rủi ro và Tài trợ Chuỗi Cung ứng (OP3)",
                "Ngân hàng đã đưa vào vận hành hệ thống phần mềm quản trị rủi ro tín dụng, quản lý hạn mức tự động và nền tảng tài trợ chuỗi cung ứng trực tuyến cho các nhà phân phối. Hệ thống cho phép số hóa quy trình thẩm định rủi ro đối tác và theo dõi trạng thái giải ngân chuỗi cung ứng trên một nền tảng tập trung.",
            ),
            _make_page(
                13,
                "Bộ máy Lãnh đạo, Ban Chỉ đạo và Trung tâm Ngân hàng Số (CU1)",
                "Hội đồng quản trị BIDV đã thành lập Ủy ban Chuyển đổi số, Ban chỉ đạo Chuyển đổi số và Trung tâm Ngân hàng số chuyên trách dưới sự điều hành của Ban Tổng Giám đốc và Giám đốc Công nghệ CIO. Hiện nay, đội ngũ nhân sự công nghệ thông tin và chuyển đổi số tại hội sở đạt hơn 720 chuyên gia và kỹ sư phần mềm.",
            ),
            _make_page(
                14,
                "Đào tạo Kỹ năng Số và Văn hóa Học tập Chuyển đổi số (CU2)",
                "Ngân hàng đã vận hành hệ thống đào tạo trực tuyến E-learning và tổ chức các chương trình sát hạch năng lực số định kỳ cho đội ngũ cán bộ quản lý và nhân viên. Trong năm 2023, hơn 26 nghìn nhân sự đã tham gia học tập trên nền tảng số với tỷ lệ hoàn thành các khóa học chuyển đổi số bắt buộc đạt 95%.",
            ),
            _make_page(
                15,
                "Môi trường Làm việc Số và Cộng tác Nội bộ Linh hoạt (CU3)",
                "BIDV đã triển khai không gian làm việc số tích hợp công cụ giao tiếp nội bộ bảo mật, hệ thống hội nghị truyền hình trực tuyến và kho tri thức số dùng chung cho các đơn vị. Môi trường làm việc số giúp các bộ phận nghiệp vụ phối hợp xử lý hồ sơ khách hàng từ xa một cách thông suốt và an toàn.",
            ),
            _make_page(
                16,
                "Hệ thống Kho Dữ liệu Tập trung Enterprise Data Warehouse (DA1)",
                "BIDV đã vận hành hệ thống kho dữ liệu tập trung Data Warehouse và kiến trúc Data Lake tích hợp dữ liệu từ hệ thống Core Banking Profile và các kênh giao dịch số. Kho dữ liệu tập trung hiện lưu trữ và đồng bộ 98% dữ liệu nghiệp vụ toàn hàng, phục vụ truy vấn báo cáo phân tích cho hơn 180 đơn vị chi nhánh.",
            ),
            _make_page(
                17,
                "Chuẩn hóa Quy trình Quản trị Dữ liệu Data Governance (DA2)",
                "Ngân hàng đã triển khai bộ quy chuẩn quản trị dữ liệu Data Governance, từ điển dữ liệu doanh nghiệp và quy trình làm sạch dữ liệu khách hàng trên hệ thống CRM và Core Banking. Công tác chuẩn hóa dữ liệu giúp đảm bảo tính nhất quán, toàn vẹn và minh bạch của dữ liệu khách hàng phục vụ quản trị điều hành.",
            ),
            _make_page(
                18,
                "Ứng dụng Phân tích Dữ liệu Lớn Big Data, BI và AI (DA3)",
                "BIDV đang triển khai các công cụ phân tích dữ liệu lớn Big Data, hệ thống báo cáo quản trị thông minh BI và mô hình AI hỗ trợ chấm điểm tín dụng khách hàng bán lẻ. Nền tảng phân tích BI giúp Ban lãnh đạo theo dõi các chỉ số kinh doanh cốt lõi và hành vi sử dụng dịch vụ ngân hàng số của khách hàng.",
            ),
            # Noise pages
            _make_page(
                19,
                "Thuyết minh Báo cáo Tài chính - Nguyên tắc Ghi nhận Thu nhập Lãi và Chi phí Lãi",
                "Thu nhập lãi và chi phí lãi được ghi nhận trong báo cáo kết quả hoạt động kinh doanh hợp nhất theo cơ sở dồn tích. Lãi dự thu của các khoản nợ được phân loại là nợ đủ tiêu chuẩn theo quy định của Ngân hàng Nhà nước. Khi một khoản nợ bị chuyển sang nhóm nợ xấu, số lãi dự thu chưa thu được sẽ được xuất toán khỏi bảng cân đối kế toán và theo dõi ngoại bảng.",
            ),
            _make_page(
                20,
                "Thuyết minh Tài sản Cố định Hữu hình và Bất động sản Đầu tư",
                "Nguyên giá tài sản cố định hữu hình bao gồm giá mua và các chi phí liên quan trực tiếp đến việc đưa tài sản vào trạng thái sẵn sàng sử dụng. Chi phí sửa chữa và bảo dưỡng định kỳ trụ sở làm việc được ghi nhận vào chi phí hoạt động trong kỳ kế toán phát sinh mà không ghi tăng nguyên giá tài sản cố định.",
            ),
            _make_page(
                21,
                "Phương án Phân phối Lợi nhuận Sau thuế và Chi trả Cổ tức Thường niên",
                "Căn cứ kết quả kinh doanh hợp nhất đã được kiểm toán, Hội đồng quản trị trình Đại hội đồng cổ đông phê duyệt phương án trích lập quỹ dự trữ bổ sung vốn điều lệ, quỹ dự phòng tài chính và quỹ khen thưởng phúc lợi cho người lao động. Phần lợi nhuận còn lại được sử dụng để chia cổ tức để tăng vốn điều lệ theo phê duyệt của cơ quan nhà nước có thẩm quyền.",
            ),
            _make_page(
                22,
                "Báo cáo của Ban Kiểm soát về Thẩm định Báo cáo Tài chính Năm",
                "Ban Kiểm soát đã thực hiện kiểm tra việc chấp hành các quy định của pháp luật và Điều lệ ngân hàng trong công tác kế toán, thống kê và lập báo cáo tài chính. Số liệu hạch toán trên sổ cái kế toán khớp đúng với các bảng tổng hợp tài sản nợ và tài sản có tại thời điểm khóa sổ kế toán cuối năm.",
            ),
        ],
    },
    # --------------------------------------------------------------------------
    # 3. FPT 2024 (CN - Công ty Cổ phần FPT)
    # --------------------------------------------------------------------------
    {
        "report_id": "FPT_2024",
        "ticker": "FPT",
        "company_name": "Công ty Cổ phần FPT",
        "industry_id": "CN",
        "fiscal_year": 2024,
        "expert_ground_truth_scores": {
            "CX1": 3, "CX2": 3, "CX3": 3,
            "ST1": 3, "ST2": 3, "ST3": 3,
            "IN1": 3, "IN2": 3, "IN3": 3,
            "OP1": 3, "OP2": 3, "OP3": 3,
            "CU1": 3, "CU2": 3, "CU3": 3,
            "DA1": 3, "DA2": 3, "DA3": 3,
        },
        "pages": [
            _make_page(
                1,
                "Kênh Tương tác và Bán hàng Số Đa dịch vụ Hi FPT & Cổng Khách hàng Doanh nghiệp (CX1)",
                "Trong năm 2024, Tập đoàn FPT đã vận hành siêu ứng dụng Hi FPT và cổng thương mại số tự phục vụ cho khách hàng cá nhân lẫn khách hàng doanh nghiệp trên toàn quốc. Kênh tương tác và bán hàng số Hi FPT đạt hơn 8,5 triệu người dùng hoạt động thường xuyên với 89% hợp đồng dịch vụ viễn thông và giải pháp số được đăng ký, ký kết và thanh toán trực tuyến.",
            ),
            _make_page(
                2,
                "Cá nhân hóa Sản phẩm và Dịch vụ Số bằng Trí tuệ Nhân tạo (CX2)",
                "FPT đã triển khai nền tảng trí tuệ nhân tạo FPT.AI kết hợp hệ thống phân tích dữ liệu lớn Big Data để cá nhân hóa các gói cước Internet, truyền hình FPT Play và giải pháp Cloud cho từng tập khách hàng. Thuật toán gợi ý cá nhân hóa theo thời gian thực đã phục vụ hơn 12 triệu khách hàng và giúp doanh thu bán chéo dịch vụ số tăng 34% trong năm 2024.",
            ),
            _make_page(
                3,
                "Hệ thống Chăm sóc Khách hàng Đa kênh OmiCX và Trợ lý Ảo AI (CX3)",
                "Tập đoàn đã vận hành nền tảng chăm sóc khách hàng đa kênh hợp nhất Omni-channel và tổng đài thông minh tích hợp Trợ lý ảo Voicebot, Chatbot FPT.AI Mentor. Trong năm 2024, hệ thống AI Contact Center đã thực hiện tự động hơn 18 triệu cuộc gọi và tin nhắn hỗ trợ khách hàng, giúp giải quyết 88% yêu cầu ngay từ lần tương tác đầu tiên.",
            ),
            _make_page(
                4,
                "Tầm nhìn và Chiến lược Chuyển đổi số AI - Bán - Xe - Số - Xanh (ST1)",
                "Hội đồng quản trị FPT đã triển khai chiến lược phát triển dài hạn xoay quanh 5 trụ cột công nghệ gồm Trí tuệ nhân tạo AI, Bán dẫn, Công nghệ ô tô số, Chuyển đổi số và Chuyển đổi xanh. Trong năm 2024, FPT đã hoàn thành 100% chỉ tiêu kế hoạch chiến lược số hóa với doanh thu dịch vụ công nghệ thông tin toàn cầu đạt hơn 30.900 tỷ đồng, tăng 29% so với cùng kỳ.",
            ),
            _make_page(
                5,
                "Phân bổ Ngân sách Đầu tư R&D và Hạ tầng Chuyển đổi số (ST2)",
                "Trong năm 2024, Ban Tổng Giám đốc FPT đã giải ngân ngân sách đầu tư cho chuyển đổi số, nghiên cứu phát triển R&D và hạ tầng nhà máy AI đạt hơn 4.600 tỷ đồng, chiếm hơn 7,5% tổng doanh thu hợp nhất toàn Tập đoàn. Nguồn vốn đầu tư được phân bổ trọng điểm cho việc xây dựng AI Factory tại Việt Nam và Nhật Bản cùng các nền tảng sản phẩm Made by FPT.",
            ),
            _make_page(
                6,
                "Đổi mới Mô hình Kinh doanh Dựa trên Hệ sinh thái Sản phẩm Made by FPT (ST3)",
                "FPT đã chuyển dịch mạnh mẽ mô hình kinh doanh sang cung cấp dịch vụ phần mềm dạng thuê bao SaaS, nền tảng AI as a Service và hệ sinh thái hơn 200 sản phẩm công nghệ Made by FPT. Trong năm 2024, mô hình kinh doanh dựa trên nền tảng công nghệ số đã mang lại doanh thu đạt hơn 2.260 tỷ đồng, tăng 31% và phục vụ hàng nghìn doanh nghiệp toàn cầu.",
            ),
            _make_page(
                7,
                "Hạ tầng Điện toán Đám mây FPT Cloud và Trung tâm Dữ liệu Uptime Tier III (IN1)",
                "Tập đoàn đã vận hành 4 Trung tâm Dữ liệu Data Center quy mô lớn đạt chuẩn Uptime Tier III tại Hà Nội và TP. Hồ Chí Minh cùng nền tảng điện toán đám mây thế hệ mới FPT Cloud và AI Factory tích hợp siêu chip NVIDIA. Hạ tầng đám mây và mạng lõi tốc độ cao của FPT đảm bảo độ sẵn sàng đạt 99,99% cho hơn 100 dịch vụ Cloud Native.",
            ),
            _make_page(
                8,
                "Hệ thống Phần mềm Quản trị Lõi ERP, CRM và Quản trị Dự án Toàn cầu (IN2)",
                "FPT đã vận hành đồng bộ hệ thống quản trị nguồn lực doanh nghiệp SAP S/4HANA, hệ thống quản trị quan hệ khách hàng CRM Salesforce và hệ thống quản trị sản xuất phần mềm tự động trên toàn bộ các công ty thành viên tại 30 quốc gia. Hệ thống ERP và CRM tập trung đã tự động hóa 96% quy trình ghi nhận doanh thu và khóa sổ tài chính hợp nhất chỉ trong 3 ngày.",
            ),
            _make_page(
                9,
                "Năng lực An toàn Thông tin ISO/IEC 27001 và Trung tâm SOC 24/7 (IN3)",
                "FPT đã áp dụng nghiêm ngặt hệ thống quản lý an toàn thông tin đạt chuẩn quốc tế ISO/IEC 27001:2022, PCI DSS và vận hành Trung tâm Giám sát An ninh mạng SOC tự động hóa bằng AI. Trong năm 2024, hệ thống SOC của FPT đã giám sát bảo mật cho hơn 45.000 thiết bị đầu cuối và ngăn chặn thành công 99,9% nguy cơ tấn công mạng.",
            ),
            _make_page(
                10,
                "Số hóa Quy trình Nội bộ Paperless và Hợp đồng Điện tử FPT.eContract (OP1)",
                "Tập đoàn đã triển khai toàn diện nền tảng văn phòng điện tử không giấy tờ, chữ ký số FPT.eSign và hệ thống hợp đồng điện tử FPT.eContract cho toàn bộ hoạt động điều hành nội bộ. Đến cuối năm 2024, 99% quy trình phê duyệt tờ trình, thanh toán và ký kết hợp đồng nội bộ được số hóa hoàn toàn, xử lý hơn 3,5 triệu chứng từ điện tử mỗi năm.",
            ),
            _make_page(
                11,
                "Tự động hóa Quy trình Nghiệp vụ Siêu tự động hóa Hyperautomation akaBot (OP2)",
                "FPT đã triển khai giải pháp tự động hóa quy trình bằng robot phần mềm RPA akaBot kết hợp AI và OCR trong toàn bộ các nghiệp vụ tài chính kế toán, nhân sự và vận hành mạng viễn thông. Hệ thống hơn 1.200 robot ảo akaBot đã giúp tự động hóa 90% tác vụ lặp lại, rút ngắn 75% thời gian xử lý nghiệp vụ và tiết kiệm hơn 1,4 triệu giờ làm việc mỗi năm.",
            ),
            _make_page(
                12,
                "Quản trị Rủi ro và Chuỗi Cung ứng Số theo Thời gian Thực (OP3)",
                "FPT đã vận hành hệ thống quản trị rủi ro doanh nghiệp số hóa và nền tảng quản lý chuỗi cung ứng, mua sắm điện tử e-Procurement tích hợp trực tiếp với hệ thống ERP. Nền tảng chuỗi cung ứng số đã kết nối hơn 4.200 nhà cung cấp thiết bị công nghệ và tự động hóa 92% quy trình đấu thầu, đánh giá rủi ro nhà cung cấp theo thời gian thực.",
            ),
            _make_page(
                13,
                "Bộ máy Lãnh đạo, Ủy ban Chuyển đổi số và Đội ngũ Chuyên gia Công nghệ (CU1)",
                "Hội đồng quản trị và Ban Tổng Giám đốc FPT trực tiếp chỉ đạo Ban Chuyển đổi số Tập đoàn cùng đội ngũ Giám đốc Công nghệ CTO và Giám đốc Chuyển đổi số CDO tại từng công ty thành viên. Tính đến cuối năm 2024, FPT sở hữu lực lượng nhân sự công nghệ hùng hậu với hơn 33.000 kỹ sư công nghệ, chuyên gia AI và chuyên gia tư vấn chuyển đổi số.",
            ),
            _make_page(
                14,
                "Đào tạo Kỹ năng Số, Chứng chỉ Quốc tế và Văn hóa Đổi mới Sáng tạo iKhiến (CU2)",
                "FPT đã triển khai nền tảng học tập trực tuyến E-learning kết hợp trợ lý học tập AI và chương trình thi đua đổi mới sáng tạo iKhiến trên toàn Tập đoàn. Trong năm 2024, cán bộ nhân viên FPT đã hoàn thành hơn 1,8 triệu giờ đào tạo kỹ năng số, đạt hơn 12.500 chứng chỉ công nghệ quốc tế và đăng ký hơn 3.200 sáng kiến số hóa giúp tăng 30% năng suất lao động.",
            ),
            _make_page(
                15,
                "Môi trường Làm việc Số Linh hoạt Digital Workplace trên Toàn cầu (CU3)",
                "Tập đoàn đã vận hành môi trường làm việc số hợp nhất tích hợp mạng xã hội doanh nghiệp, ứng dụng nhân sự myFPT và nền tảng cộng tác đám mây cho toàn bộ nhân viên tại 30 quốc gia. Ứng dụng làm việc số myFPT đạt tỷ lệ tương tác 98% trên tổng số hơn 54.000 cán bộ nhân viên, hỗ trợ làm việc từ xa và cộng tác dự án xuyên biên giới.",
            ),
            _make_page(
                16,
                "Kho Dữ liệu Tập trung Enterprise Data Lakehouse Tập đoàn (DA1)",
                "FPT đã xây dựng và vận hành kiến trúc kho dữ liệu tập trung Data Warehouse kết hợp Data Lake trên nền tảng FPT Cloud nhằm hợp nhất dữ liệu từ các khối Công nghệ, Viễn thông và Giáo dục. Hệ thống Data Lake tập trung hiện đồng bộ 100% dữ liệu hoạt động từ các công ty thành viên và xử lý hơn 600 tỷ bản ghi dữ liệu mỗi năm.",
            ),
            _make_page(
                17,
                "Chuẩn hóa Quy trình Quản trị và Làm sạch Dữ liệu Data Governance (DA2)",
                "Tập đoàn đã áp dụng khung quản trị dữ liệu Data Governance chuẩn quốc tế cùng hệ thống quản lý dữ liệu chủ Master Data Management nhằm chuẩn hóa và làm sạch dữ liệu khách hàng, nhân sự và tài chính. Quy trình kiểm soát chất lượng dữ liệu tự động đạt độ chính xác 99% và đảm bảo tuân thủ nghiêm ngặt quy định bảo vệ dữ liệu cá nhân.",
            ),
            _make_page(
                18,
                "Ứng dụng Phân tích Dữ liệu Lớn Big Data, BI và AI Tạo sinh GenAI (DA3)",
                "FPT đã triển khai rộng rãi hệ thống phân tích dữ liệu lớn Big Data, báo cáo quản trị thông minh PowerBI thời gian thực và trợ lý AI tạo sinh hỗ trợ lập trình CodeVista cho các đơn vị. Việc ứng dụng Big Data và AI đã cung cấp hơn 550 báo cáo BI điều hành tự động và giúp tăng 28% hiệu suất phát triển phần mềm của đội ngũ kỹ sư.",
            ),
            # Noise pages
            _make_page(
                19,
                "Thuyết minh Báo cáo Tài chính Hợp nhất - Chính sách Khấu hao và Hao mòn Tài sản",
                "Tài sản cố định hữu hình và tài sản cố định vô hình được trình bày theo nguyên giá trừ đi giá trị hao mòn lũy kế trên bảng cân đối kế toán hợp nhất. Khấu hao được trích theo phương pháp đường thẳng trong suốt thời gian hữu dụng ước tính của tài sản theo quy định tại Thông tư hướng dẫn chế độ quản lý, sử dụng và trích khấu hao tài sản cố định.",
            ),
            _make_page(
                20,
                "Nghị quyết Đại hội đồng Cổ đông về Chi trả Cổ tức Tiền mặt và Cổ phiếu",
                "Đại hội đồng cổ đông thường niên phê duyệt phương án phân phối lợi nhuận sau thuế chưa phân phối năm tài chính để chi trả cổ tức bằng tiền mặt và phát hành cổ phiếu thưởng tăng vốn cổ phần từ nguồn vốn chủ sở hữu. Danh sách cổ đông hưởng quyền nhận cổ tức được chốt theo thông báo của Tổng công ty Lưu ký và Bù trừ chứng khoán Việt Nam.",
            ),
            _make_page(
                21,
                "Báo cáo Kiểm toán Độc lập về Báo cáo Tài chính Hợp nhất Năm Tài chính",
                "Chúng tôi đã kiểm toán báo cáo tài chính hợp nhất kèm theo của Công ty Cổ phần bao gồm bảng cân đối kế toán hợp nhất tại ngày 31 tháng 12, báo cáo kết quả hoạt động kinh doanh hợp nhất và báo cáo lưu chuyển tiền tệ hợp nhất. Công việc kiểm toán bao gồm việc thực hiện các thủ tục nhằm thu thập bằng chứng kiểm toán về các số liệu kế toán.",
            ),
            _make_page(
                22,
                "Cơ cấu Vốn Điều lệ, Cổ phiếu Lưu hành và Giao dịch của Người Nội bộ",
                "Tổng số cổ phiếu phổ thông đang lưu hành được niêm yết trên Sở Giao dịch Chứng khoán Thành phố Hồ Chí Minh với mệnh giá mười nghìn đồng một cổ phiếu. Các giao dịch mua bán cổ phiếu của thành viên Hội đồng quản trị, Ban Tổng Giám đốc và người có liên quan đều được công bố thông tin đầy đủ theo quy định của pháp luật chứng khoán.",
            ),
        ],
    },
    # --------------------------------------------------------------------------
    # 4. VIETTEL CONSTRUCTION 2023 (CN - Tổng Công ty CP Công trình Viettel)
    # --------------------------------------------------------------------------
    {
        "report_id": "CTR_2023",
        "ticker": "CTR",
        "company_name": "Tổng Công ty Cổ phần Công trình Viettel (Viettel Construction)",
        "industry_id": "CN",
        "fiscal_year": 2023,
        "expert_ground_truth_scores": {
            "CX1": 3, "CX2": 2, "CX3": 2,
            "ST1": 3, "ST2": 2, "ST3": 2,
            "IN1": 2, "IN2": 3, "IN3": 2,
            "OP1": 3, "OP2": 2, "OP3": 2,
            "CU1": 2, "CU2": 3, "CU3": 2,
            "DA1": 2, "DA2": 1, "DA3": 2,
        },
        "pages": [
            _make_page(
                1,
                "Kênh Tương tác và Bán hàng Trực tuyến Ứng dụng AIO (CX1)",
                "Trong năm 2023, Viettel Construction đã triển khai mạnh mẽ ứng dụng di động Mobile App AIO và cổng thương mại điện tử giúp khách hàng hộ gia đình đặt dịch vụ bảo dưỡng thiết bị, lắp đặt điện mặt trời và xây dựng dân dụng trực tuyến. Kênh bán hàng số AIO đã thu hút hơn 1,2 triệu người dùng đăng ký và đóng góp 35% tổng số đơn hàng dịch vụ kỹ thuật toàn Tổng công ty.",
            ),
            _make_page(
                2,
                "Cá nhân hóa Gói Giải pháp Kỹ thuật và Nhà Thông minh trên Kênh Số (CX2)",
                "Tổng công ty đã triển khai phân hệ gợi ý sản phẩm dịch vụ trên hệ thống CRM và ứng dụng AIO nhằm cá nhân hóa các gói giải pháp Smart Home, năng lượng mặt trời và bảo trì thiết bị theo khu vực địa lý của khách hàng. Hệ thống đang vận hành ổn định để gửi thông báo nhắc lịch bảo dưỡng định kỳ phù hợp với vòng đời thiết bị của từng hộ gia đình.",
            ),
            _make_page(
                3,
                "Chăm sóc Khách hàng Đa kênh Hợp nhất Omni-channel (CX3)",
                "Viettel Construction đã đưa vào vận hành hệ thống chăm sóc khách hàng đa kênh Omni-channel kết nối tổng đài Contact Center, ứng dụng di động AIO, website và Trợ lý ảo Chatbot hỗ trợ khách hàng. Nền tảng chăm sóc khách hàng tích hợp CRM giúp đồng bộ lịch sử yêu cầu kỹ thuật và điều phối kỹ thuật viên tại 63 tỉnh thành.",
            ),
            _make_page(
                4,
                "Tầm nhìn Chiến lược Chuyển đổi số và Mục tiêu Trưởng thành Số (ST1)",
                "Hội đồng quản trị Viettel Construction đã triển khai chiến lược chuyển đổi số giai đoạn 2021-2025 hướng tới mô hình doanh nghiệp công nghệ dẫn đầu trong lĩnh vực vận hành khai thác hạ tầng và xây dựng thông minh. Kết thúc năm 2023, Tổng công ty đã hoàn thành 85% mục tiêu số hóa quy trình cốt lõi và đạt điểm trưởng thành số thuộc nhóm dẫn đầu khối doanh nghiệp hạ tầng kỹ thuật.",
            ),
            _make_page(
                5,
                "Kế hoạch Phân bổ Ngân sách Đầu tư Công nghệ và Chuyển đổi số (ST2)",
                "Ban Tổng Giám đốc đã phê duyệt và triển khai ngân sách đầu tư công nghệ thông tin thường niên tập trung cho việc nâng cấp hệ thống quản trị ERP, phát triển siêu ứng dụng AIO và trang bị thiết bị số cho lực lượng kỹ thuật hiện trường. Việc đầu tư có trọng tâm giúp tối ưu hóa chi phí vận hành và nâng cao năng lực quản trị dự án trên toàn quốc.",
            ),
            _make_page(
                6,
                "Đổi mới Mô hình Kinh doanh Dựa trên Nền tảng Kỹ thuật Số (ST3)",
                "Tổng công ty đã triển khai mô hình kinh doanh dịch vụ kỹ thuật tại nhà và cho thuê hạ tầng viễn thông TowerCo dựa trên nền tảng điều phối công việc trực tuyến giống mô hình kinh tế chia sẻ. Nền tảng công nghệ số cho phép kết nối trực tiếp nhu cầu sửa chữa, lắp đặt của hộ gia đình với mạng lưới kỹ thuật viên rộng khắp các xã phường.",
            ),
            _make_page(
                7,
                "Hạ tầng Điện toán Đám mây và Mạng Kết nối Điều hành (IN1)",
                "Viettel Construction đang vận hành hệ thống máy chủ trên hạ tầng điện toán đám mây Cloud và Trung tâm Dữ liệu Data Center tiêu chuẩn cao của Tập đoàn kết hợp mạng truyền dẫn bảo mật kết nối toàn bộ 63 chi nhánh tỉnh. Hạ tầng đám mây đảm bảo khả năng truy cập ổn định cho các ứng dụng điều hành công trình và giám sát trạm viễn thông.",
            ),
            _make_page(
                8,
                "Hệ thống Phần mềm Quản trị Lõi ERP, CRM và Quản lý Công trình (IN2)",
                "Tổng công ty đã vận hành đồng bộ hệ thống phần mềm quản trị doanh nghiệp ERP, hệ thống quản trị khách hàng CRM và phần mềm quản lý vận hành khai thác nhà trạm trên toàn mạng lưới. Hệ thống quản trị lõi đã kết nối trực tuyến 100% chi nhánh kỹ thuật tỉnh thành và quản lý tập trung hơn 50.000 trạm phát sóng viễn thông.",
            ),
            _make_page(
                9,
                "Năng lực An toàn Thông tin và Bảo mật Hệ thống Số (IN3)",
                "Viettel Construction đã áp dụng hệ thống quản lý an toàn thông tin theo tiêu chuẩn quốc tế ISO/IEC 27001 cùng quy trình giám sát bảo mật mạng định kỳ phối hợp với Trung tâm An ninh mạng SOC. Các ứng dụng nghiệp vụ nội bộ và cơ sở dữ liệu khách hàng đều được trang bị tường lửa bảo vệ, mã hóa đường truyền và kiểm soát quyền truy cập chặt chẽ.",
            ),
            _make_page(
                10,
                "Số hóa Quy trình Nội bộ và Văn phòng Điện tử VOffice (OP1)",
                "Tổng công ty đã vận hành hệ thống văn phòng điện tử E-Office (VOffice) tích hợp chữ ký số cho toàn bộ quy trình trình ký công văn, phê duyệt hợp đồng xây dựng và thanh quyết toán nội bộ. Trong năm 2023, 96% văn bản điều hành và hồ sơ thanh toán được ký số hoàn toàn trên VOffice, giúp rút ngắn 60% thời gian phê duyệt thủ tục hành chính.",
            ),
            _make_page(
                11,
                "Tự động hóa Giám sát Hạ tầng Trạm bằng IoT và RPA (OP2)",
                "Viettel Construction đang triển khai hệ thống cảm biến IoT giám sát từ xa nguồn điện, nhiệt độ phòng máy trạm viễn thông kết hợp công nghệ RPA tự động tổng hợp cảnh báo sự cố tại Trung tâm Điều hành IOC. Hệ thống IoT và tự động hóa giúp phát hiện sớm các bất thường kỹ thuật và hỗ trợ điều phối nhân sự ứng cứu thông tin kịp thời.",
            ),
            _make_page(
                12,
                "Quản trị Rủi ro Dự án và Chuỗi Cung ứng Vật tư trên Môi trường Số (OP3)",
                "Tổng công ty đã triển khai phần mềm quản lý chuỗi cung ứng SCM, quản lý kho vật tư WMS và hệ thống giám sát tiến độ, rủi ro thi công công trình trên nền tảng số. Hệ thống cho phép theo dõi luân chuyển vật tư xây dựng từ kho tổng đến từng công trường và cảnh báo sớm nguy cơ chậm tiến độ dự án.",
            ),
            _make_page(
                13,
                "Bộ máy Lãnh đạo và Ban Chỉ đạo Chuyển đổi số Tổng Công ty (CU1)",
                "Hội đồng quản trị và Ban Tổng Giám đốc đã thành lập Ban chỉ đạo Chuyển đổi số cùng Trung tâm Công nghệ thông tin chuyên trách điều phối các dự án số hóa trên toàn hệ thống. Đội ngũ cán bộ phụ trách chuyển đổi số tại các phòng ban và chi nhánh tỉnh đóng vai trò hạt nhân triển khai các phần mềm nghiệp vụ mới.",
            ),
            _make_page(
                14,
                "Đào tạo Kỹ năng Số và Văn hóa Sáng kiến Ý tưởng Số (CU2)",
                "Viettel Construction đã triển khai nền tảng đào tạo trực tuyến E-learning và phát động phong trào lao động sáng tạo công nghệ số cho toàn thể cán bộ nhân viên và kỹ thuật viên. Trong năm 2023, hơn 11.000 nhân sự đã hoàn thành các khóa đào tạo kỹ năng số với tỷ lệ đạt chuẩn 94% và đóng góp hơn 480 sáng kiến cải tiến kỹ thuật số.",
            ),
            _make_page(
                15,
                "Môi trường Làm việc Số Linh hoạt cho Nhân sự Hiện trường (CU3)",
                "Tổng công ty đã trang bị môi trường làm việc số trên thiết bị di động cho phép đội ngũ kỹ sư công trường và nhân viên kỹ thuật nhận việc, báo cáo nghiệm thu bằng hình ảnh và tra cứu quy chuẩn kỹ thuật mọi lúc mọi nơi. Nền tảng cộng tác số giúp kết nối tức thời giữa ban điều hành trung tâm và lực lượng lao động tại hiện trường.",
            ),
            _make_page(
                16,
                "Xây dựng Kho Dữ liệu Tập trung phục vụ Điều hành IOC (DA1)",
                "Viettel Construction đã triển khai kho dữ liệu tập trung Data Warehouse tích hợp dữ liệu từ hệ thống ERP, CRM và các phần mềm quản lý công trình về Trung tâm Điều hành Thông minh IOC. Hệ thống kho dữ liệu giúp lưu trữ tập trung thông tin tài sản hạ tầng, lịch sử bảo dưỡng và kết quả kinh doanh của toàn bộ các chi nhánh.",
            ),
            _make_page(
                17,
                "Kế hoạch Chuẩn hóa Quy trình Quản trị Dữ liệu Data Governance (DA2)",
                "Trong lộ trình tiếp theo, Tổng công ty dự kiến xây dựng và ban hành khung quản trị dữ liệu Data Governance thống nhất cùng kế hoạch chuẩn hóa danh mục dữ liệu chủ giữa khối xây lắp dân dụng và khối vận hành hạ tầng. Định hướng đến năm 2025 sẽ triển khai công cụ kiểm soát chất lượng dữ liệu tự động trên toàn hệ thống.",
            ),
            _make_page(
                18,
                "Ứng dụng Phân tích Dữ liệu Lớn BI và AI trong Điều hành (DA3)",
                "Trung tâm Điều hành IOC của Viettel Construction đã triển khai hệ thống báo cáo quản trị thông minh BI trực quan hóa dữ liệu kinh doanh và ứng dụng AI nhận diện hình ảnh để kiểm tra chất lượng an toàn lao động tại công trường. Công cụ phân tích dữ liệu BI hỗ trợ Ban lãnh đạo giám sát tiến độ doanh thu và năng suất lao động hàng ngày.",
            ),
            # Noise pages
            _make_page(
                19,
                "Thuyết minh Báo cáo Tài chính - Ghi nhận Doanh thu Hợp đồng Xây dựng",
                "Doanh thu của hợp đồng xây dựng được ghi nhận trong báo cáo kết quả hoạt động kinh doanh khi kết quả thực hiện hợp đồng xây dựng được ước tính một cách đáng tin cậy và được khách hàng xác nhận khối lượng hoàn thành. Giá vốn hàng bán bao gồm chi phí nguyên vật liệu trực tiếp, chi phí nhân công trực tiếp và chi phí sản xuất chung phân bổ.",
            ),
            _make_page(
                20,
                "Thuyết minh Phải thu Ngắn hạn của Khách hàng và Dự phòng Nợ phải thu Khó đòi",
                "Các khoản phải thu thương mại được phản ánh theo giá trị ghi sổ trừ đi dự phòng phải thu khó đòi. Dự phòng nợ phải thu khó đòi được trích lập cho từng khoản nợ phải thu căn cứ vào tuổi nợ quá hạn của các khoản nợ hoặc dự kiến mức tổn thất có thể xảy ra theo hướng dẫn của chế độ kế toán doanh nghiệp hiện hành.",
            ),
            _make_page(
                21,
                "Phương án Phân phối Lợi nhuận và Trích lập các Quỹ Năm Tài chính",
                "Đại hội đồng cổ đông thông qua tờ trình phân phối lợi nhuận sau thuế thu nhập doanh nghiệp để trích lập quỹ đầu tư phát triển, quỹ khen thưởng phúc lợi và chi trả cổ tức bằng tiền mặt và cổ phiếu cho các cổ đông hiện hữu. Tỷ lệ chi trả cổ tức thực hiện theo đúng nghị quyết đã được Đại hội đồng cổ đông thường niên thông qua.",
            ),
            _make_page(
                22,
                "Báo cáo Kiểm toán Độc lập và Thù lao Hội đồng Quản trị, Ban Kiểm soát",
                "Báo cáo tài chính hợp nhất đã được kiểm toán bởi công ty kiểm toán độc lập theo các Chuẩn mực Kiểm toán Việt Nam. Khoản chi phí thù lao Hội đồng quản trị và kinh phí hoạt động của Ban Kiểm soát được quyết toán minh bạch và trình bày chi tiết tại thuyết minh giao dịch với các bên liên quan.",
            ),
        ],
    },
    # --------------------------------------------------------------------------
    # 5. VINAMILK 2023 (SX - Công ty Cổ phần Sữa Việt Nam)
    # --------------------------------------------------------------------------
    {
        "report_id": "VNM_2023",
        "ticker": "VNM",
        "company_name": "Công ty Cổ phần Sữa Việt Nam (Vinamilk)",
        "industry_id": "SX",
        "fiscal_year": 2023,
        "expert_ground_truth_scores": {
            "CX1": 3, "CX2": 2, "CX3": 2,
            "ST1": 3, "ST2": 2, "ST3": 2,
            "IN1": 2, "IN2": 3, "IN3": 2,
            "OP1": 3, "OP2": 3, "OP3": 3,
            "CU1": 2, "CU2": 2, "CU3": 2,
            "DA1": 2, "DA2": 2, "DA3": 2,
        },
        "pages": [
            _make_page(
                1,
                "Kênh Tương tác và Thương mại Điện tử Giấc Mơ Sữa Việt (CX1)",
                "Trong năm 2023, Vinamilk đã vận hành và mở rộng nền tảng thương mại điện tử Giấc Mơ Sữa Việt cùng ứng dụng di động Mobile App đặt hàng trực tuyến kết nối với hơn 650 cửa hàng giới thiệu sản phẩm trên toàn quốc. Doanh thu từ kênh bán hàng trực tuyến và các sàn thương mại điện tử tăng 42% so với cùng kỳ với hơn 2,5 triệu đơn hàng trực tuyến được giao thành công.",
            ),
            _make_page(
                2,
                "Cá nhân hóa Chương trình Chăm sóc Dinh dưỡng và Thành viên Số (CX2)",
                "Vinamilk đã triển khai chương trình khách hàng thân thiết tích hợp trên hệ thống CRM và ứng dụng di động nhằm cá nhân hóa ưu đãi sản phẩm dinh dưỡng theo độ tuổi và nhu cầu sức khỏe của từng gia đình. Hệ thống CRM đang vận hành ổn định để phân nhóm khách hàng và gửi thông điệp tư vấn dinh dưỡng phù hợp trên các kênh số.",
            ),
            _make_page(
                3,
                "Chăm sóc Khách hàng Đa kênh Hợp nhất Omni-channel (CX3)",
                "Công ty đã vận hành nền tảng chăm sóc khách hàng đa kênh Omni-channel tích hợp tổng đài CSKH, website thương mại điện tử, mạng xã hội và Chatbot tư vấn sản phẩm tự động. Hệ thống hợp nhất lịch sử mua sắm giữa cửa hàng vật lý và kênh trực tuyến giúp đội ngũ tư vấn hỗ trợ người tiêu dùng nhanh chóng và đồng nhất.",
            ),
            _make_page(
                4,
                "Tầm nhìn Chiến lược Chuyển đổi số Chuỗi Giá trị Sữa 2022 - 2026 (ST1)",
                "Hội đồng quản trị Vinamilk đã triển khai chiến lược chuyển đổi số toàn diện giai đoạn 2022-2026 bao trùm từ trang trại thông minh, nhà máy thông minh đến hệ thống phân phối đa kênh. Đến hết năm 2023, công ty đã hoàn thành 82% các dự án trọng điểm trong lộ trình số hóa giai đoạn đầu trên toàn bộ 14 trang trại bò sữa và 13 nhà máy chế biến.",
            ),
            _make_page(
                5,
                "Phân bổ Ngân sách Đầu tư Công nghệ và Hiện đại hóa Sản xuất (ST2)",
                "Ban Tổng Giám đốc Vinamilk đã phê duyệt và triển khai ngân sách đầu tư công nghệ thông tin và tự động hóa sản xuất hàng năm trong kế hoạch vốn đầu tư phát triển của công ty. Nguồn lực tài chính được ưu tiên phân bổ cho việc nâng cấp hệ thống quản trị SAP ERP, giải pháp đám mây và dây chuyền robot tự động tại các siêu nhà máy.",
            ),
            _make_page(
                6,
                "Đổi mới Mô hình Kinh doanh D2C và Phân phối Đa kênh Số (ST3)",
                "Vinamilk đã triển khai mô hình kinh doanh trực tiếp tới người tiêu dùng D2C kết hợp nền tảng đặt hàng số hóa B2B dành cho các điểm bán lẻ truyền thống trên toàn quốc. Việc đổi mới mô hình tiếp cận thị trường thông qua nền tảng số giúp công ty rút ngắn khâu trung gian và nắm bắt trực tiếp xu hướng tiêu dùng mới.",
            ),
            _make_page(
                7,
                "Hạ tầng Điện toán Đám mây Cloud và Trung tâm Dữ liệu Doanh nghiệp (IN1)",
                "Công ty đã triểnals và vận hành hạ tầng điện toán đám mây lai Hybrid Cloud kết hợp nền tảng đám mây quốc tế AWS, Azure và Trung tâm Dữ liệu Data Center nội bộ. Hệ thống hạ tầng mạng và máy chủ đám mây đảm bảo kết nối thông suốt giữa Trụ sở chính, các chi nhánh kinh doanh, trang trại và hệ thống nhà máy trên cả nước.",
            ),
            _make_page(
                8,
                "Hệ thống Phần mềm Quản trị Lõi SAP S/4HANA và DMS Solomon (IN2)",
                "Vinamilk đã vận hành đồng bộ hệ thống quản trị nguồn lực doanh nghiệp SAP S/4HANA kết hợp hệ thống quản lý phân phối DMS One và CRM kết nối hơn 200 nhà phân phối cùng hơn 200 nghìn điểm bán lẻ trên toàn quốc. Hệ thống ERP và DMS lõi đã tự động hóa 98% quy trình xử lý đơn hàng từ đại lý về nhà máy theo thời gian thực.",
            ),
            _make_page(
                9,
                "Năng lực An toàn Thông tin theo Chuẩn Quốc tế ISO/IEC 27001 (IN3)",
                "Công ty đã áp dụng hệ thống quản lý an toàn thông tin đạt chứng nhận quốc tế ISO/IEC 27001 và triển khai các giải pháp giám sát bảo mật mạng cho cả hệ thống công nghệ thông tin IT lẫn hệ thống điều khiển nhà máy OT. Cơ chế sao lưu dự phòng và kiểm soát truy cập đa yếu tố giúp bảo vệ an toàn dữ liệu vận hành của doanh nghiệp.",
            ),
            _make_page(
                10,
                "Số hóa Quy trình Nội bộ và Văn phòng Điện tử E-Office (OP1)",
                "Vinamilk đã vận hành hệ thống văn phòng điện tử E-Office và chữ ký số điện tử trong toàn bộ quy trình phê duyệt tờ trình, quản lý hợp đồng thương mại và hồ sơ thanh toán nội bộ. Đến cuối năm 2023, hơn 91% quy trình phê duyệt hành chính và tài chính được thực hiện hoàn toàn không giấy tờ, giúp tiết kiệm hơn 28 tỷ đồng chi phí vận hành.",
            ),
            _make_page(
                11,
                "Tự động hóa Sản xuất Nhà máy Thông minh với Robot LGV, WMS và IoT (OP2)",
                "Tại các siêu nhà máy sữa Việt Nam, Vinamilk đã vận hành dây chuyền tự động hóa toàn diện điều khiển bởi hệ thống MES, SCADA, cảm biến IoT, robot tự hành LGV và kho thông minh Wamas WMS. Hệ thống robot LGV và kho tự động đã tự động hóa 100% khâu bốc xếp, lưu kho thành phẩm với công suất xử lý hàng triệu lít sữa mỗi ngày.",
            ),
            _make_page(
                12,
                "Quản trị Chuỗi Cung ứng Số SCM và Truy xuất Nguồn gốc (OP3)",
                "Công ty đã triển khai hệ thống quản trị chuỗi cung ứng số SCM tích hợp cảm biến IoT giám sát nhiệt độ chuỗi cung ứng lạnh Cold Chain từ trang trại đến điểm bán. Hệ thống số hóa chuỗi cung ứng đã giám sát trực tuyến 100% đội xe vận chuyển lạnh và giảm 22% chi phí lưu kho vận chuyển trong năm 2023.",
            ),
            _make_page(
                13,
                "Bộ máy Lãnh đạo, Khối Công nghệ Thông tin và Ban Chuyển đổi số (CU1)",
                "Hội đồng quản trị và Ban Tổng Giám đốc Vinamilk đã thành lập Ban chỉ đạo Chuyển đổi số phối hợp cùng Khối Công nghệ thông tin dưới sự điều hành của Giám đốc Công nghệ thông tin CIO. Các nhóm dự án chuyển đổi số liên phòng ban được tổ chức chặt chẽ để triển khai các giải pháp công nghệ vào sản xuất, chuỗi cung ứng và kinh doanh.",
            ),
            _make_page(
                14,
                "Đào tạo Kỹ năng Số và Phát triển Văn hóa Đổi mới Sáng tạo (CU2)",
                "Vinamilk đã triển khai hệ thống đào tạo trực tuyến E-learning nhằm bồi dưỡng kỹ năng sử dụng phần mềm quản trị, phân tích dữ liệu và phương pháp làm việc Agile cho đội ngũ nhân sự. Các chương trình đào tạo nội bộ và cuộc thi sáng kiến cải tiến giúp lan tỏa văn hóa số hóa tại cả khối văn phòng lẫn khối nhà máy, trang trại.",
            ),
            _make_page(
                15,
                "Môi trường Làm việc Số Linh hoạt Digital Workplace (CU3)",
                "Công ty đã đưa vào vận hành không gian làm việc số Digital Workplace tích hợp bộ công cụ cộng tác đám mây, cổng thông tin nhân sự điện tử và ứng dụng di động tác nghiệp cho đội ngũ nhân viên bán hàng ngoài thị trường. Nền tảng làm việc số giúp kết nối hiệu quả hàng nghìn nhân viên tại các vùng nguyên liệu và chi nhánh.",
            ),
            _make_page(
                16,
                "Xây dựng Kho Dữ liệu Tập trung Data Warehouse và Data Lake (DA1)",
                "Vinamilk đã triển khai hệ thống kho dữ liệu tập trung Enterprise Data Warehouse kết hợp nền tảng Data Lake nhằm tích hợp dữ liệu từ hệ thống SAP ERP, DMS, CRM và hệ thống quản lý trang trại. Kho dữ liệu tập trung đóng vai trò nền tảng cung cấp nguồn dữ liệu thống nhất cho hoạt động phân tích kinh doanh và dự báo nhu cầu thị trường.",
            ),
            _make_page(
                17,
                "Chuẩn hóa Quy trình Quản trị và Làm sạch Dữ liệu Data Governance (DA2)",
                "Công ty đã áp dụng quy trình quản trị dữ liệu Data Governance và hệ thống quản lý dữ liệu chủ Master Data Management để chuẩn hóa danh mục sản phẩm SKU, dữ liệu nhà cung cấp và điểm bán lẻ. Việc làm sạch và đồng bộ dữ liệu chủ giúp đảm bảo tính chính xác và nhất quán trên toàn bộ chuỗi giá trị từ sản xuất đến phân phối.",
            ),
            _make_page(
                18,
                "Ứng dụng Phân tích Dữ liệu Lớn Big Data và Báo cáo BI (DA3)",
                "Vinamilk đang vận hành hệ thống phân tích dữ liệu lớn Big Data và nền tảng báo cáo quản trị thông minh PowerBI phục vụ phân tích sản lượng bán hàng theo thời gian thực và dự báo nhu cầu nguyên vật liệu. Các bảng điều khiển BI giúp Ban điều hành theo dõi hiệu quả hoạt động của từng ngành hàng và tối ưu kế hoạch sản xuất.",
            ),
            # Noise pages
            _make_page(
                19,
                "Thuyết minh Báo cáo Tài chính Hợp nhất - Hàng Tồn kho và Chi phí Chăn nuôi",
                "Hàng tồn kho được ghi nhận theo giá thấp hơn giữa giá gốc và giá trị thuần có thể thực hiện được. Giá gốc hàng tồn kho bao gồm chi phí nguyên vật liệu trực tiếp, chi phí nhân công trực tiếp và chi phí sản xuất chung. Đàn bò sữa sinh học tại các trang trại được theo dõi và trích khấu hao theo thời gian khai thác sữa tiêu chuẩn theo quy định kế toán.",
            ),
            _make_page(
                20,
                "Báo cáo của Kiểm toán Độc lập và Phương án Chia Cổ tức bằng Tiền mặt",
                "Theo ý kiến của kiểm toán viên độc lập, báo cáo tài chính hợp nhất đã phản ánh trung thực và hợp lý tình hình tài chính hợp nhất của Công ty Cổ phần Sữa Việt Nam. Đại hội đồng cổ đông thông qua mức chi trả cổ tức bằng tiền mặt cho các cổ đông hiện hữu từ nguồn lợi nhuận sau thuế chưa phân phối năm tài chính.",
            ),
            _make_page(
                21,
                "Cơ cấu Cổ đông Lớn, Vốn Chủ sở hữu và Thù lao Hội đồng Quản trị",
                "Danh sách cổ đông lớn bao gồm Tổng công ty Đầu tư và Kinh doanh vốn Nhà nước SCIC và các quỹ đầu tư tổ chức nước ngoài. Trong năm không phát sinh giao dịch cổ phiếu quỹ. Thù lao của các thành viên Hội đồng quản trị độc lập và không điều hành được hạch toán và chi trả theo đúng mức ngân sách đã được Đại hội đồng cổ đông phê duyệt.",
            ),
            _make_page(
                22,
                "Bảng Cân đối Kế toán - Tiền Gửi Có Kỳ hạn và Phải trả Nhà cung cấp",
                "Các khoản đầu tư nắm giữ đến ngày đáo hạn bao gồm các hợp đồng tiền gửi có kỳ hạn tại các ngân hàng thương mại có kỳ hạn gốc trên ba tháng đến dưới mười hai tháng. Khoản mục phải trả người bán ngắn hạn phản ánh nghĩa vụ thanh toán tiền mua nguyên vật liệu bao bì và sữa tươi nguyên liệu theo hợp đồng thương mại.",
            ),
        ],
    },
    # --------------------------------------------------------------------------
    # 6. HÒA PHÁT 2024 (SX - Công ty Cổ phần Tập đoàn Hòa Phát)
    # --------------------------------------------------------------------------
    {
        "report_id": "HPG_2024",
        "ticker": "HPG",
        "company_name": "Công ty Cổ phần Tập đoàn Hòa Phát",
        "industry_id": "SX",
        "fiscal_year": 2024,
        "expert_ground_truth_scores": {
            "CX1": 2, "CX2": 0, "CX3": 1,
            "ST1": 2, "ST2": 2, "ST3": 1,
            "IN1": 2, "IN2": 3, "IN3": 2,
            "OP1": 3, "OP2": 3, "OP3": 2,
            "CU1": 2, "CU2": 1, "CU3": 1,
            "DA1": 2, "DA2": 1, "DA3": 1,
        },
        "pages": [
            _make_page(
                1,
                "Cổng Giao dịch Đơn hàng Trực tuyến cho Hệ thống Đại lý Phân phối (CX1)",
                "Tập đoàn Hòa Phát đã triển khai cổng thông tin đặt hàng trực tuyến và ứng dụng Mobile App dành cho mạng lưới đại lý phân phối thép xây dựng, ống thép và tôn mạ trên toàn quốc. Hệ thống cổng giao dịch số đang vận hành giúp các đại lý tra cứu tồn kho sản phẩm, gửi yêu cầu đặt hàng và theo dõi tiến độ giao nhận thép trực tiếp từ nhà máy.",
            ),
            _make_page(
                2,
                "Thuyết minh Chi phí Bán hàng Truyền thống và Chiết khấu Thương mại Đại lý",
                "Chi phí bán hàng trong kỳ kế toán bao gồm chi phí vận chuyển bốc xếp hàng hóa xuất khẩu, chi phí hội nghị khách hàng đại lý thường niên và các khoản chiết khấu thương mại theo sản lượng tiêu thụ. Các khoản giảm trừ doanh thu được hạch toán theo đúng quy định của Chuẩn mực Kế toán Việt Nam khi phát sinh hóa đơn điều chỉnh cuối kỳ.",
            ),
            _make_page(
                3,
                "Định hướng Xây dựng Hệ thống Chăm sóc Khách hàng Đa kênh (CX3)",
                "Trong giai đoạn tới, Tập đoàn Hòa Phát định hướng nghiên cứu triển khai nền tảng chăm sóc khách hàng đa kênh Omni-channel nhằm hợp nhất các kênh tiếp nhận phản hồi từ đại lý phân phối và chủ đầu tư dự án. Kế hoạch đến năm 2026 sẽ tích hợp cổng hỗ trợ kỹ thuật trực tuyến với hệ thống quản lý bảo hành sản phẩm điện máy gia dụng.",
            ),
            _make_page(
                4,
                "Chiến lược Chuyển đổi số Giai đoạn 2024 - 2030 của Tập đoàn Hòa Phát (ST1)",
                "Hội đồng quản trị Tập đoàn Hòa Phát đã phê duyệt và đang triển khai lộ trình chuyển đổi số tổng thể nhằm chuẩn hóa quản trị sản xuất công nghiệp nặng tại các Khu liên hợp sản xuất gang thép Dung Quất và Hải Dương. Chương trình chuyển đổi số tập trung vào việc số hóa dữ liệu vận hành nhà máy và kết nối xuyên suốt chuỗi giá trị sản xuất thép.",
            ),
            _make_page(
                5,
                "Phân bổ Ngân sách Đầu tư Hệ thống Công nghệ Thông tin và Tự động hóa (ST2)",
                "Ban Tổng Giám đốc Hòa Phát đã phê duyệt kế hoạch phân bổ ngân sách đầu tư công nghệ thông tin nằm trong tổng vốn đầu tư dự án Khu liên hợp sản xuất gang thép Dung Quất 2 và các nhà máy thành viên. Nguồn kinh phí đầu tư được sử dụng để triển khai bản quyền phần mềm quản trị SAP ERP, hạ tầng máy chủ và hệ thống điều khiển tự động hóa dây chuyền.",
            ),
            _make_page(
                6,
                "Định hướng Nghiên cứu Đổi mới Mô hình Kinh doanh Dựa trên Công nghệ (ST3)",
                "Tập đoàn định hướng trong tương lai sẽ nghiên cứu phát triển các dịch vụ giá trị gia tăng trên nền tảng số phục vụ hệ sinh thái nhà thầu xây dựng và chuỗi cung ứng cơ khí chế tạo. Mục tiêu đến năm 2027 sẽ từng bước mở rộng mô hình thương mại số cho nhóm hàng điện máy gia dụng và nội thất.",
            ),
            _make_page(
                7,
                "Hạ tầng Trung tâm Dữ liệu Data Center và Mạng Kết nối Nhà máy (IN1)",
                "Hòa Phát đã đưa vào vận hành Trung tâm Dữ liệu Data Center tập trung kết hợp hạ tầng ảo hóa Private Cloud và đường truyền cáp quang chuyên dụng kết nối Trụ sở chính với các Khu liên hợp sản xuất gang thép. Hạ tầng mạng lõi đảm bảo truyền tải dữ liệu ổn định giữa hệ thống điều khiển sản xuất tại nhà máy và hệ thống quản trị trung tâm.",
            ),
            _make_page(
                8,
                "Vận hành Hệ thống Phần mềm Quản trị Lõi SAP S/4HANA Toàn Tập đoàn (IN2)",
                "Tập đoàn Hòa Phát đã hoàn thành triển khai và vận hành chính thức hệ thống phần mềm quản trị nguồn lực doanh nghiệp SAP S/4HANA cùng giải pháp quản lý nhân sự SAP SuccessFactors tại các công ty thành viên. Hệ thống ERP SAP S/4HANA đã chuẩn hóa 95% quy trình kế toán giá thành, vật tư và quản lý hơn 30.000 hồ sơ nhân sự trên toàn Tập đoàn.",
            ),
            _make_page(
                9,
                "Năng lực An toàn Thông tin và Bảo mật Hệ thống Mạng Công nghiệp (IN3)",
                "Tập đoàn đã triển khai hệ thống tường lửa thế hệ mới, giải pháp phòng chống mã độc tập trung và quy trình bảo mật mạng phân tách an toàn giữa mạng văn phòng IT và mạng điều khiển nhà máy OT theo định hướng tiêu chuẩn ISO 27001. Các máy chủ dữ liệu quan trọng đều được thiết lập cơ chế sao lưu định kỳ và kiểm soát truy cập nghiêm ngặt.",
            ),
            _make_page(
                10,
                "Số hóa Quy trình Nội bộ và Văn phòng Điện tử E-Office (OP1)",
                "Hòa Phát đã triển khai và vận hành hệ thống văn phòng điện tử E-Office tích hợp chữ ký số trên toàn bộ các công ty thành viên từ khối gang thép, ống thép đến nông nghiệp. Trong năm 2024, 92% tờ trình phê duyệt và văn bản điều hành nội bộ được ký duyệt hoàn toàn trên E-Office, giúp rút ngắn 55% thời gian xử lý thủ tục hành chính.",
            ),
            _make_page(
                11,
                "Tự động hóa Dây chuyền Luyện kim với Hệ thống MES, SCADA và IoT (OP2)",
                "Tại Khu liên hợp sản xuất gang thép Dung Quất, Hòa Phát đã vận hành hệ thống điều hành sản xuất MES kết hợp hệ thống điều khiển giám sát SCADA và hàng nghìn cảm biến IoT trên toàn bộ lò cao, lò thổi và dây chuyền cán thép nóng. Hệ thống tự động hóa đã kiểm soát 96% thông số kỹ thuật thời gian thực cho công suất hơn 8,5 triệu tấn thép thô mỗi năm.",
            ),
            _make_page(
                12,
                "Quản trị Chuỗi Cung ứng Nguyên liệu và Kho Vận trên Nền tảng Số (OP3)",
                "Tập đoàn đã triển khai phân hệ quản lý chuỗi cung ứng SCM, quản lý kho hàng WMS và hệ thống cân điện tử tự động tích hợp trực tiếp với SAP S/4HANA tại các cảng biển nước sâu và kho thành phẩm. Hệ thống số hóa giúp kiểm soát chặt chẽ luồng nhập khẩu quặng sắt, than mỡ và điều phối xuất hàng thép cuộn cán nóng.",
            ),
            _make_page(
                13,
                "Bộ máy Lãnh đạo, Ban Chuyển đổi số và Ban Công nghệ Thông tin (CU1)",
                "Hội đồng quản trị và Ban Tổng Giám đốc Hòa Phát đã thành lập Ban chỉ đạo Chuyển đổi số Tập đoàn phối hợp cùng Ban Công nghệ thông tin để trực tiếp triển khai các dự án ERP và số hóa nhà máy. Tại mỗi công ty thành viên đều bố trí đội ngũ cán bộ phụ trách công nghệ thông tin và quản trị hệ thống phần mềm nghiệp vụ.",
            ),
            _make_page(
                14,
                "Kế hoạch Đào tạo Kỹ năng Số cho Đội ngũ Kỹ sư và Công nhân Vận hành (CU2)",
                "Tập đoàn đã xây dựng kế hoạch mở rộng chương trình đào tạo trực tuyến E-learning nhằm bồi dưỡng kỹ năng vận hành phần mềm quản trị mới cho đội ngũ kỹ sư luyện kim và nhân viên văn phòng. Định hướng trong giai đoạn tới sẽ chuẩn hóa bộ khung năng lực số cho các cấp quản lý tại khu liên hợp sản xuất.",
            ),
            _make_page(
                15,
                "Lộ trình Phát triển Môi trường Làm việc Số Linh hoạt (CU3)",
                "Hòa Phát đang xây dựng lộ trình nâng cấp cổng thông tin nội bộ và dự kiến triển khai không gian làm việc số tích hợp các tiện ích tự phục vụ cho người lao động trên thiết bị di động. Kế hoạch này hướng tới việc giúp cán bộ công nhân viên tại các nhà máy dễ dàng tra cứu thông tin nhân sự và quy trình nội bộ.",
            ),
            _make_page(
                16,
                "Xây dựng Kho Dữ liệu Tập trung Tích hợp Dữ liệu Sản xuất và ERP (DA1)",
                "Tập đoàn đã triển khai hệ thống kho dữ liệu tập trung Data Warehouse nhằm kết nối và lưu trữ dữ liệu kế toán quản trị từ hệ thống SAP S/4HANA cùng dữ liệu sản lượng từ hệ thống MES của các nhà máy thép. Kho dữ liệu tập trung giúp Ban điều hành tổng hợp số liệu sản xuất kinh doanh của toàn bộ các lĩnh vực hoạt động.",
            ),
            _make_page(
                17,
                "Kế hoạch Chuẩn hóa Quy trình Quản trị Dữ liệu Data Governance (DA2)",
                "Ban Công nghệ thông tin dự kiến thiết lập quy chế quản trị dữ liệu Data Governance và kế hoạch chuẩn hóa bộ mã danh mục vật tư, phụ tùng thiết bị dùng chung giữa các Khu liên hợp sản xuất gang thép. Lộ trình chuẩn hóa dữ liệu chủ sẽ được triển khai đồng bộ khi đưa dự án Dung Quất 2 vào vận hành thương mại.",
            ),
            _make_page(
                18,
                "Định hướng Ứng dụng Phân tích Dữ liệu Lớn Big Data và AI trong Sản xuất (DA3)",
                "Trong định hướng công nghệ sắp tới, Tập đoàn có kế hoạch nghiên cứu triển khai các công cụ phân tích dữ liệu lớn Big Data, báo cáo thông minh BI và mô hình AI dự báo bảo trì thiết bị lò cao. Mục tiêu của kế hoạch là tối ưu hóa định mức tiêu hao năng lượng và giảm thời gian dừng máy ngoài kế hoạch tại nhà máy.",
            ),
            # Noise pages
            _make_page(
                19,
                "Thuyết minh Báo cáo Tài chính Hợp nhất - Chi phí Xây dựng Cơ bản Dở dang",
                "Chi phí xây dựng cơ bản dở dang phản ánh các chi phí liên quan trực tiếp đến việc xây dựng nhà xưởng, lắp đặt dây chuyền máy móc thiết bị chưa hoàn thành nghiệm thu đưa vào sử dụng tại ngày kết thúc kỳ kế toán. Chi phí đi vay liên quan trực tiếp đến việc đầu tư xây dựng tài sản dở dang được vốn hóa vào giá trị tài sản theo chuẩn mực kế toán.",
            ),
            _make_page(
                20,
                "Báo cáo của Kiểm toán Độc lập và Phương án Phân phối Lợi nhuận Năm Tài chính",
                "Chúng tôi đã kiểm toán báo cáo tài chính hợp nhất của Công ty Cổ phần Tập đoàn Hòa Phát được lập ngày 31 tháng 12. Đại hội đồng cổ đông thường niên thông qua phương án trích lập quỹ đầu tư phát triển, quỹ khen thưởng phúc lợi và phương án giữ lại lợi nhuận để bổ sung nguồn vốn đối ứng cho dự án đầu tư mở rộng sản xuất.",
            ),
            _make_page(
                21,
                "Cơ cấu Cổ đông, Giao dịch với Các bên Liên quan và Thù lao Hội đồng Quản trị",
                "Danh sách cổ đông lớn bao gồm Chủ tịch Hội đồng quản trị, các thành viên sáng lập và các quỹ đầu tư trong và ngoài nước. Các giao dịch mua bán hàng hóa và nguyên vật liệu giữa công ty mẹ và các công ty con trong Tập đoàn đã được loại trừ hoàn toàn khi lập báo cáo tài chính hợp nhất theo quy định kế toán.",
            ),
            _make_page(
                22,
                "Bảng Cân đối Kế toán Hợp nhất - Vay và Nợ Thuê Tài chính Ngắn hạn, Dài hạn",
                "Các khoản vay ngân hàng thương mại trong nước và nước ngoài được đảm bảo bằng tài sản cố định hình thành từ vốn vay và hàng tồn kho luân chuyển. Lãi suất vay vốn được áp dụng theo lãi suất thả nổi hoặc cố định quy định cụ thể trong từng hợp đồng tín dụng và khế ước nhận nợ.",
            ),
        ],
    },
]


def get_sample_reports_list() -> List[Dict[str, Any]]:
    """Returns summary metadata for all 6 built-in sample annual reports."""
    summaries: List[Dict[str, Any]] = []
    for rep in SAMPLE_REPORTS:
        summaries.append(
            {
                "report_id": rep["report_id"],
                "ticker": rep["ticker"],
                "company_name": rep["company_name"],
                "industry_id": rep["industry_id"],
                "fiscal_year": rep["fiscal_year"],
                "total_pages": len(rep["pages"]),
                "expert_ground_truth_scores": dict(rep["expert_ground_truth_scores"]),
            }
        )
    return summaries


def get_sample_report_by_id(report_id: str) -> Optional[Dict[str, Any]]:
    """Returns the full sample report dict (including pages and ground truth) by report_id or ticker."""
    if not report_id:
        return None
    norm = report_id.strip().upper()
    for rep in SAMPLE_REPORTS:
        if rep["report_id"].upper() == norm or rep["ticker"].upper() == norm:
            return rep
    return None


def generate_pdf_bytes_from_report_data(report_data: Dict[str, Any]) -> bytes:
    """
    Generates downloadable PDF bytes for a report dictionary (sample or pasted text)
    using PyMuPDF with Windows Unicode TTF fonts plus embedded UTF-8 page markers
    so extract_pages_from_pdf round-trips Vietnamese text accurately.
    """
    ticker = str(report_data.get("ticker") or (report_data.get("report_metadata") or {}).get("ticker") or "DN")
    company_name = str(
        report_data.get("company_name")
        or (report_data.get("report_metadata") or {}).get("company_name")
        or ticker
    )
    fiscal_year = int(
        report_data.get("fiscal_year")
        or (report_data.get("report_metadata") or {}).get("fiscal_year")
        or 2024
    )
    pages = report_data.get("pages") or []
    header_line = f"BÁO CÁO THƯỜNG NIÊN {fiscal_year} - {company_name} ({ticker})"

    embedded_blocks: List[str] = []
    for idx, p in enumerate(pages, start=1):
        txt = str(p.get("clean_text") or p.get("raw_text") or "")
        embedded_blocks.append(f"%%PAGE_START\n{txt}\n%%PAGE_END")
    if not embedded_blocks:
        embedded_blocks.append(f"%%PAGE_START\n{header_line}\n%%PAGE_END")
    embedded_payload = "\n".join(embedded_blocks)

    if _pymupdf is not None:
        try:
            unicode_font_path: Optional[str] = None
            for candidate in (
                "C:/Windows/Fonts/arial.ttf",
                "C:/Windows/Fonts/segoeui.ttf",
                "C:/Windows/Fonts/times.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            ):
                if os.path.exists(candidate):
                    unicode_font_path = candidate
                    break

            doc = _pymupdf.open()
            render_pages = pages if pages else [{"page_no": 1, "clean_text": header_line}]
            for idx, p in enumerate(render_pages, start=1):
                page_obj = doc.new_page(width=595, height=842)
                page_no = p.get("page_no", idx)
                page_txt = str(p.get("clean_text") or p.get("raw_text") or "")
                text_content = f"{header_line}\nTrang {page_no}\n\n{page_txt}"
                if unicode_font_path:
                    page_obj.insert_font(fontname="F0", fontfile=unicode_font_path)
                    page_obj.insert_textbox(
                        _pymupdf.Rect(45, 45, 550, 795),
                        text_content,
                        fontsize=10.5,
                        fontname="F0",
                    )
                else:
                    page_obj.insert_textbox(
                        _pymupdf.Rect(45, 45, 550, 795),
                        text_content,
                        fontsize=10.5,
                    )
            pdf_raw = doc.tobytes()
            doc.close()
            return pdf_raw + b"\n" + embedded_payload.encode("utf-8")
        except Exception:
            pass

    minimal_pdf = (
        "%PDF-1.4\n"
        "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R >>\nendobj\n"
        f"4 0 obj\n<< /Length {len(header_line)} >>\nstream\n"
        f"BT /F1 12 Tf 50 780 Td ({ticker} Annual Report {fiscal_year}) Tj ET\n"
        "endstream\nendobj\n"
        f"{embedded_payload}\n"
        "xref\n0 5\n0000000000 65535 f \n"
        "trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n0\n%%EOF\n"
    )
    return minimal_pdf.encode("utf-8")


def generate_sample_pdf_bytes(report_id: str) -> bytes:
    """
    Generates downloadable PDF bytes for a built-in sample report by report_id or ticker.
    Raises KeyError if `report_id` is not a built-in sample (never silently returns another company).
    """
    rep = get_sample_report_by_id(report_id)
    if rep is None:
        raise KeyError(f"Sample report '{report_id}' not found.")
    return generate_pdf_bytes_from_report_data(rep)
