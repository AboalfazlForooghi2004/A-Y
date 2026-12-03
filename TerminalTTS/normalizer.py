"""Persian Speech Normalizer: prepares LLM/UI text for natural Persian TTS."""
from __future__ import annotations

import re

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

_ONES = [
    "", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نُه",
    "ده", "یازده", "دوازده", "سیزده", "چهارده", "پانزده", "شانزده", "هفده", "هجده", "نوزده",
]
_TENS = ["", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود"]
_HUNDREDS = [
    "", "صد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد", "هفتصد", "هشتصد", "نهصد",
]
_SCALES = ["", "هزار", "میلیون", "میلیارد", "تریلیون"]

_JALALI_MONTHS = {
    1: "فروردین", 2: "اردیبهشت", 3: "خرداد", 4: "تیر",
    5: "مرداد", 6: "شهریور", 7: "مهر", 8: "آبان",
    9: "آذر", 10: "دی", 11: "بهمن", 12: "اسفند",
}

_ABBREVIATIONS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bSTT\b", re.I), "تبدیل گفتار به متن"),
    (re.compile(r"\bTTS\b", re.I), "تبدیل متن به گفتار"),
    (re.compile(r"\bLLM\b", re.I), "مدل زبانی"),
    (re.compile(r"\bAPI\b", re.I), "اِی پی آی"),
    (re.compile(r"\bAI\b", re.I), "هوش مصنوعی"),
    (re.compile(r"\bCPU\b", re.I), "سی پی یو"),
    (re.compile(r"\bRAM\b", re.I), "رم"),
    (re.compile(r"°\s*[Cc]\b"), " درجه سانتی‌گراد"),
    (re.compile(r"°\s*[Ff]\b"), " درجه فارنهایت"),
    (re.compile(r"(\d)\s*km\b", re.I), r"\1 کیلومتر"),
    (re.compile(r"(\d)\s*cm\b", re.I), r"\1 سانتی‌متر"),
    (re.compile(r"(\d)\s*mm\b", re.I), r"\1 میلی‌متر"),
    (re.compile(r"(\d)\s*kg\b", re.I), r"\1 کیلوگرم"),
    (re.compile(r"(\d)\s*GB\b", re.I), r"\1 گیگابایت"),
    (re.compile(r"(\d)\s*MB\b", re.I), r"\1 مگابایت"),
    (re.compile(r"(\d)\s*m\b"), r"\1 متر"),
    (re.compile(r"(\d)\s*g\b"), r"\1 گرم"),
    (re.compile(r"(\d)\s*%"), r"\1 درصد"),
]


def _three_digits_to_fa(n: int) -> str:
    if n == 0:
        return ""
    parts: list[str] = []
    h, rem = divmod(n, 100)
    if h:
        parts.append(_HUNDREDS[h])
    if rem:
        if rem < 20:
            parts.append(_ONES[rem])
        else:
            t, o = divmod(rem, 10)
            parts.append(_TENS[t])
            if o:
                parts.append(_ONES[o])
    return " و ".join(parts)


def int_to_persian(n: int) -> str:
    if n == 0:
        return "صفر"
    if n < 0:
        return "منفی " + int_to_persian(-n)
    groups: list[str] = []
    scale_idx = 0
    while n > 0:
        n, chunk = divmod(n, 1000)
        if chunk:
            words = _three_digits_to_fa(chunk)
            if scale_idx < len(_SCALES) and _SCALES[scale_idx]:
                groups.append(f"{words} {_SCALES[scale_idx]}")
            else:
                groups.append(words)
        scale_idx += 1
    return " و ".join(reversed(groups))


def chunk_with_zeros_to_persian(chunk: str) -> str:
    """Read a digit chunk in Persian while explicitly speaking every leading zero with pause."""
    if not chunk:
        return ""
    if set(chunk) == {"0"}:
        return "، ".join(["صفر"] * len(chunk))
    leading_zeros = len(chunk) - len(chunk.lstrip("0"))
    parts = ["صفر"] * leading_zeros
    parts.append(int_to_persian(int(chunk)))
    return "، ".join(parts)


def format_4322(digits: str) -> str:
    """Read an 11-digit phone number using the 4-3-2-2 method and explicit zeros."""
    groups = (digits[0:4], digits[4:7], digits[7:9], digits[9:11])
    return "، ".join(chunk_with_zeros_to_persian(g) for g in groups)


def format_3322(digits: str) -> str:
    """Read a 10-digit phone/ID sequence in 3-3-2-2 chunks with explicit zeros."""
    groups = (digits[0:3], digits[3:6], digits[6:8], digits[8:10])
    return "، ".join(chunk_with_zeros_to_persian(g) for g in groups)


def format_4444(digits: str) -> str:
    """Read a 16-digit card/account number in 4-4-4-4 chunks with explicit zeros."""
    groups = (digits[0:4], digits[4:8], digits[8:12], digits[12:16])
    return "، ".join(chunk_with_zeros_to_persian(g) for g in groups)


def number_token_to_persian(token: str) -> str:
    clean = token.translate(_DIGIT_MAP).replace(",", "").replace("٬", "").replace("٫", ".")
    if "." in clean:
        left, right = clean.split(".", 1)
        left_w = (
            chunk_with_zeros_to_persian(left)
            if (len(left) > 1 and left.startswith("0") and left.isdigit())
            else (int_to_persian(int(left)) if left.lstrip("-").isdigit() else left)
        )
        if right.isdigit():
            # If fractional part has a leading zero (e.g., 10.05) or >2 digits, read digit-by-digit
            if right.startswith("0") or len(right) > 2:
                digit_words = "، ".join("صفر" if d == "0" else int_to_persian(int(d)) for d in right)
                return f"{left_w} ممیز {digit_words}"
            right_w = int_to_persian(int(right))
            unit = "دهم" if len(right) == 1 else "صدم"
            return f"{left_w} ممیز {right_w} {unit}" if left.lstrip("-") != "0" else f"صفر ممیز {right_w} {unit}"
        return clean
    if clean.isdigit():
        # 11-digit numbers starting with 0 (Iranian mobile/landline) -> 4-3-2-2 phone reading
        if len(clean) == 11 and clean.startswith("0"):
            return format_4322(clean)
        # 16-digit card numbers (without commas) -> 4-4-4-4
        if len(clean) == 16 and "," not in token and "٬" not in token:
            return format_4444(clean)
        # Other codes with leading zeros (e.g. 0047, 0012345678) -> preserve every leading zero
        if len(clean) > 1 and clean.startswith("0"):
            if len(clean) <= 4:
                return chunk_with_zeros_to_persian(clean)
            if len(clean) == 10:
                return format_3322(clean)
            chunks = [clean[i:i + 3] for i in range(0, len(clean), 3)]
            return "، ".join(chunk_with_zeros_to_persian(c) for c in chunks)
        # All other numbers (e.g. 12000000, 12,000,000, 12000000000) -> cardinal reading
        return int_to_persian(int(clean))
    if clean.lstrip("-").isdigit():
        return int_to_persian(int(clean))
    return token


def _replace_dates(text: str) -> str:
    def _jalali_repl(m: re.Match[str]) -> str:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1300 <= y <= 1500 and 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{int_to_persian(d)} {_JALALI_MONTHS[mo]} {int_to_persian(y)}"
        return f"{int_to_persian(y)}، {int_to_persian(mo)}، {int_to_persian(d)}"

    return re.sub(r"\b(\d{4})[/-](\d{1,2})[/-](\d{1,2})\b", _jalali_repl, text)


def _replace_times(text: str) -> str:
    def _time_repl(m: re.Match[str]) -> str:
        hh, mm = int(m.group(1)), int(m.group(2))
        if mm == 0:
            return f"ساعت {int_to_persian(hh)}"
        return f"ساعت {int_to_persian(hh)} و {int_to_persian(mm)} دقیقه"

    return re.sub(r"\b(\d{1,2}):(\d{2})(?::\d{2})?\b", _time_repl, text)


def normalize_for_speech(text: str) -> str:
    """Strip Markdown, expand abbreviations, and convert numbers/dates/times into Persian words."""
    if not text:
        return ""
    s = text.replace("ي", "ی").replace("ك", "ک").translate(_DIGIT_MAP)
    # Strip markdown formatting
    s = re.sub(r"```[\s\S]*?```", " ", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"^\s{0,3}#{1,6}\s+", "", s, flags=re.MULTILINE)
    s = re.sub(r"^\s*[-*•]\s+", "", s, flags=re.MULTILINE)
    s = re.sub(r"^\s*\|?[\s:\-|]+\|?\s*$", " ", s, flags=re.MULTILINE)
    s = s.replace("|", "، ")
    s = re.sub(r"[*_~]+", "", s)

    # Expand abbreviations & units before converting numbers
    for pat, repl in _ABBREVIATIONS:
        s = pat.sub(repl, s)

    s = _replace_dates(s)
    s = _replace_times(s)

    # International Iranian mobile (+98 9xx... / 00989xx...) -> 4-3-2-2
    s = re.sub(
        r"(?:\+98|0098)[-\s]?(9\d{2})[-\s]?(\d{3})[-\s]?(\d{2})[-\s]?(\d{2})(?!\d)",
        lambda m: format_4322("0" + "".join(m.groups())),
        s,
    )

    # Formatted 11-digit phone numbers (4-3-2-2) and 16-digit card numbers (4-4-4-4)
    s = re.sub(
        r"(?<!\d)(0\d{3})[-\s](\d{3})[-\s](\d{2})[-\s](\d{2})(?!\d)",
        lambda m: format_4322("".join(m.groups())),
        s,
    )
    s = re.sub(
        r"(?<!\d)(\d{4})[-\s](\d{4})[-\s](\d{4})[-\s](\d{4})(?!\d)",
        lambda m: format_4444("".join(m.groups())),
        s,
    )

    # 10-digit mobile without leading 0 when explicitly marked as phone (e.g. "شماره 9123456789")
    s = re.sub(
        r"(شماره|تلفن|موبایل|تماس)(\s*:?\s*)(9\d{9})(?!\d)",
        lambda m: f"{m.group(1)}{m.group(2)}{format_3322(m.group(3))}",
        s,
    )

    # Convert remaining numbers (including thousand-separated & decimals)
    s = re.sub(
        r"-?\d+(?:[,\u066c]\d{3})*(?:[.\u066b]\d+)?",
        lambda m: number_token_to_persian(m.group(0)),
        s,
    )

    s = re.sub(r"\s*\n+\s*", "، ", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip(" ،")
