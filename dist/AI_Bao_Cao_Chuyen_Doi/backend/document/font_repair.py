"""
Vietnamese Font & Encoding Repair Utilities (TCVN3, VNI-Windows, UTF-8 Mojibake,
Unicode NFC normalization, text quality scoring, spaced-letter healing & section titles).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional, Tuple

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
