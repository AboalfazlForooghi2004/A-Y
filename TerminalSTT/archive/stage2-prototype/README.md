# Persian STT — Stage 2

نسخه اولیه سرویس برای یکپارچه‌سازی با LLM و TTS. مدل پیشنهادی برای GPU: Whisper Large-v3 Turbo با Faster Whisper. مدل CPU پشتیبان: Small/INT8. این انتخاب اولیه است؛ کیفیت واقعی باید در Colab سنجیده شود.

## Colab

فایل `STT_Stage2.ipynb` مستقل است؛ آن را در https://colab.research.google.com باز کنید، Runtime > Change runtime type > GPU را انتخاب کنید و سلول‌ها را به ترتیب اجرا کنید. نصب کتابخانه، ایجاد ماژول‌ها، بارگذاری مدل، تست صوت، benchmark و تست API در Notebook توضیح داده شده‌اند. GPU رایگان تضمین نیست. اگر CUDA/cuDNN ناسازگار بود، تنظیم CPU را انتخاب کنید یا Runtime را با GPU سازگار دوباره راه‌اندازی کنید. اجرای API در Notebook با TestClient فقط داخل همان runtime است؛ برای دسترسی سایر اعضا از یک میزبان قابل دسترس و مورد توافق استفاده کنید.

## اجرای محلی (Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# FFmpeg باید در PATH باشد (Ubuntu: sudo apt install ffmpeg)
python -m unittest -v test_contract.py
STT_DEVICE=cpu STT_MODEL=small uvicorn api:app --host 127.0.0.1 --port 8000
```

برای GPU سازگار با CUDA 12 و cuDNN 9، از `STT_DEVICE=cuda STT_MODEL=turbo STT_COMPUTE=float16` استفاده کنید. در اولین اجرا مدل دانلود می‌شود. در نسخه اولیه یک worker و یک مدل داریم. اجرای چند worker می‌تواند چند نسخه مدل در RAM/VRAM ایجاد کند.

## قرارداد API

```bash
curl http://127.0.0.1:8000/health
curl -F 'file=@sample.wav' http://127.0.0.1:8000/v1/transcribe
```

ورودی: multipart/form-data با فیلد `file`. FFmpeg فرمت صوت را تشخیص می‌دهد و اولین جریان صوت را به mono PCM float32 16 kHz تبدیل می‌کند. سقف ۲۰ MiB و ۱۲۰ ثانیه؛ فایل نامعتبر 422، فایل بزرگ 413. فایل موقت پس از پردازش حذف می‌شود. پاسخ شامل `request_id`, `text`, `raw_text`, `status`, `language`, `model`, `device`, `compute_type`, `audio_seconds`, `segments`, `timing` است. در حالت `no_speech` متن به LLM فرستاده نمی‌شود. `timing.rtf = asr_seconds / audio_seconds`. زمان دانلود و بارگذاری مدل جداست؛ زمان API با زمان استنتاج یکی نیست.

### اتصال LLM

توافق اولیه: تیم LLM یک endpoint و نام مدل می‌دهد. اگر API آن OpenAI-compatible باشد، `llm_client.send_to_llm(result, endpoint, model, api_key)` متن استخراج‌شده را در `messages` با role=user می‌فرستد و پاسخ متنی را می‌گیرد. کلید را در متغیر محیطی/Colab Secrets نگه دارید. این قرارداد پیشنهادی است نه قرارداد قطعی تیم. از متن خام مدل به عنوان دستور سیستمی استفاده نکنید.

## طراحی و محدودیت‌ها

- VAD با padding چهارصد میلی‌ثانیه فعال است؛ تشخیص سکوت می‌تواند گفتار کم‌حجم را هم حذف کند، بنابراین روی نمونه‌های عددی بررسی شود.
- نرمال‌سازی نمایشی فقط ی/ک و فاصله‌ها را یکدست می‌کند؛ با توجه به خطاهای معنایی مرحله قبل، تبدیل عدد و تاریخ را خودکار فعال نکرده‌ایم. متن خام همیشه باقی می‌ماند.
- Benchmark: مرجع انسانی، WER و CER نرمال‌شده (CER با فاصله)، RTF، زمان پردازش و نویز کنترل‌شده. نرمال‌سازی عدد به حروف انجام نمی‌شود؛ خروجی عددی جداگانه با گوش و متن مرجع بررسی شود. یک نمونه نویزی برای تعمیم کافی نیست.
- دریافت صوت ضبط‌شده از میکروفون batch است، نه streaming واقعی. برای streaming بعد از MVP باید VAD endpointing، partial/final، buffer و کنترل backpressure طراحی شود.
- `test_contract.py` با موتور مصنوعی قرارداد API و LLM و نرمال‌سازی را می‌سنجد، نه دقت مدل. سه تست روی محیط ساخت بسته پاس شدند؛ اجرای واقعی GPU و اتصال LLM تیم هنوز انجام نشده.
- سرویس نمونه برای localhost است. پیش از اشتراک روی شبکه، احراز هویت، TLS، محدودیت درخواست در reverse proxy و سیاست داده را مشخص کنید. از انتشار عمومی Colab یا توکن‌ها اجتناب کنید.

منابع: https://github.com/SYSTRAN/faster-whisper ، https://huggingface.co/openai/whisper-large-v3-turbo ، https://research.google.com/colaboratory/faq.html
