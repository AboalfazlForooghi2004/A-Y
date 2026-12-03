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


def test_4322_method_and_leading_zeros():
    assert normalize_for_speech("شماره 09123456789") == "شماره صفر نهصد و دوازده، سیصد و چهل و پنج، شصت و هفت، هشتاد و نه"
    assert normalize_for_speech("تلفن 0901-005-07-00") == "تلفن صفر نهصد و یک، صفر صفر پنج، صفر هفت، صفر صفر"
    assert normalize_for_speech("کد 0047") == "کد صفر صفر چهل و هفت"
    assert normalize_for_speech("عدد 10.05") == "عدد ده ممیز صفر پنج"
    assert normalize_for_speech("کد ملی 0012345678") == "کد ملی صفر صفر یک، دویست و سی و چهار، پنجاه و شش، هفتاد و هشت"

