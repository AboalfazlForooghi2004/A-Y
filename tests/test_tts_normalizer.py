from TerminalTTS.normalizer import int_to_persian, normalize_for_speech


def test_int_to_persian():
    assert int_to_persian(0) == "صفر"
    assert int_to_persian(26) == "بیست و شش"
    assert int_to_persian(1405) == "یک هزار و چهارصد و پنج"
    assert int_to_persian(3500) == "سه هزار و پانصد"


def test_normalize_markdown_units_and_dates():
    raw = "**نتیجه**: دمای امروز `25 °C` در تاریخ 1405/09/12 ساعت 14:30 و فاصله 3.5 km است."
    norm = normalize_for_speech(raw)
    assert "**" not in norm
    assert "`" not in norm
    assert "بیست و پنج" in norm
    assert "درجه سانتی‌گراد" in norm
    assert "آذر" in norm
    assert "چهارده و سی دقیقه" in norm
    assert "سه ممیز پنج دهم کیلومتر" in norm
