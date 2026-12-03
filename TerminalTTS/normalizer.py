"""Persian Speech Normalizer: prepares LLM/UI text for natural Persian TTS."""
from __future__ import annotations

import re

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

_ONES = [
    "", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه",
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


def number_token_to_persian(token: str) -> str:
    clean = token.translate(_DIGIT_MAP).replace(",", "").replace("٬", "").replace("٫", ".")
    if "." in clean:
        left, right = clean.split(".", 1)
        left_w = int_to_persian(int(left)) if left.lstrip("-").isdigit() else left
        if right.isdigit():
            # Read 1-2 decimal digits naturally; longer decimals digit-by-digit
            if len(right) <= 2:
                right_w = int_to_persian(int(right))
                unit = "دهم" if len(right) == 1 else "صدم"
                return f"{left_w} ممیز {right_w} {unit}" if left.lstrip("-") != "0" else f"صفر ممیز {right_w} {unit}"
            digit_words = " ".join(int_to_persian(int(d)) for d in right)
            return f"{left_w} ممیز {digit_words}"
        return clean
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

    # Convert remaining numbers (including thousand-separated & decimals)
    s = re.sub(
        r"-?\d+(?:[,\u066c]\d{3})*(?:[.\u066b]\d+)?",
        lambda m: number_token_to_persian(m.group(0)),
        s,
    )

    s = re.sub(r"\s*\n+\s*", "، ", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip(" ،")
