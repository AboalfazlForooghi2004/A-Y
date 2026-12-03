# Development Log — از چت «مطالعه چالش بوت کمپ» تا V2

این گزارش فقط کارهای بازه‌ی گفتگوی «مطالعه چالش بوت کمپ» (از ۲۸ نوامبر ۲۰۲۶) تا آماده شدن V2 در ۳ دسامبر ۲۰۲۶ را ثبت می‌کند. فعالیت‌های قدیمی‌تر از این بازه در این Timeline ادعا نشده‌اند.

## ترتیب کار

1. آماده‌سازی نمونه‌ی صوتی و بررسی resampling از 44.1 kHz به 16 kHz؛ مقایسه با naive decimation و نگهداری متریک‌ها و spectrogram.
2. بررسی Neyshekar و FLEURS برای ساخت مجموعه‌ی عددی؛ scan تعداد 1,886 ردیف، شناسایی 318 کاندید، فیلتر تا 156 مورد، انتخاب و دانلود 18 نمونه و annotation تعداد 34 موجودیت.
3. بازبینی شنیداری نمونه‌ها و بررسی احتمال Ground Truth Mismatch.
4. مقایسه‌ی Whisper Turbo، Large-v3 و Qwen؛ انتخاب Turbo برای مسیر سرویس. Benchmark Wav2Vec2 در این بازه تأیید نشده است.
5. مقایسه‌ی Beam 5 و Beam 10؛ بهبود محدود متریک‌ها در Beam 10 در برابر افزایش هزینه‌ی پردازش، بنابراین حفظ Beam 5.
6. آزمایش Initial Prompt و Hotwords؛ نتایج ناپایدار و بدون بهبود قابل اتکا.
7. ارزیابی جداگانه‌ی موجودیت‌های عددی روی 10 نمونه و 19 موجودیت.
8. بررسی Round-trip صوت، مرز chunkها، hash، raw output و RTF.
9. پیاده‌سازی Word-level confidence و Lightweight Validator.
10. ساخت FastAPI و قرارداد JSON برای اتصال به LLM؛ تست خطاهای ورودی و Mock LLM.
11. توسعه‌ی V2 با Debug View و Safe Normalization؛ حفظ V1 و اجرای تست‌های Normalization و Regression.
12. آزمایش میکروفون به‌صورت batch و ثبت کیفیت پایین خروجی نمونه‌ی ضبط‌شده.
13. آماده‌سازی Notebook مستقل `Reliable_Persian_STT_V2.ipynb`.

## نتایج شاخص

- Original 18: Whisper Turbo WER 42.05%، CER 16.85%.
- Numeric 18: WER 19.72%، CER 6.89%، RTF 0.0642.
- Beam 10 نسبت به Beam 5 بهبود محدودی داشت، ولی هزینه‌ی ASR حدود 50.6% تا 59.8% بیشتر شد.
- Numeric semantic audit: Value Accuracy 84.21% و Entity Accuracy 78.95% روی 19 موجودیت.
- Normalization: 9/9 PASS.
- Mock LLM Integration: 4/4 PASS.
- Local FakeEngine contract tests: 5/5 PASS.
- Regression روی 36 نمونه: raw output و validation تغییر نکردند.
- Microphone: ضبط و پردازش انجام شد، اما متن نیازمند بازبینی بود.

## محدودیت‌های باقی‌مانده

- LLM واقعی متصل نشده است.
- Streaming میکروفون پیاده‌سازی نشده است.
- Fine-tuning انجام نشده است.
- Confidence calibration نشده و Validator heuristic است.
- اجرای کامل Notebook در Runtime تازه نیازمند تأیید مجدد است.
