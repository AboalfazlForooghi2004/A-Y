# API و قرارداد تحویل به LLM

## STT API

### Health

`GET /health`

پاسخ نمونه:

```json
{
  "status": "ready",
  "model": "turbo",
  "device": "cuda"
}
```

### Transcribe

`POST /v1/transcribe`

- ورودی: `multipart/form-data` با فیلد `file`
- حداکثر اندازه فایل: 20 MiB
- حداکثر مدت صوت: 120 ثانیه
- فرمت داخلی: mono, 16 kHz, float32 PCM
- برای ورودی کم‌حجم، پیش‌پردازش تطبیقی پیش از مدل نویز فرکانس پایین را با فیلتر بالاگذر ۷۰ هرتز کم می‌کند و سطح صدا را با سقف تقویت و محدودیت قله تنظیم می‌کند. صداهای واضح و سکوت نزدیک به صفر از این مرحله عبور می‌کنند. برای مقایسه با حالت خام، `STT_AUDIO_PREPROCESS=false` را تنظیم کنید.
- فایل خالی یا خراب: HTTP 422
- فایل بزرگ‌تر از حد: HTTP 413

پاسخ شامل `request_id`, `text`, `raw_text`, `language`, `status`, `model`, `device`, `compute_type`, `audio_seconds`, `segments`, `validation_status`, `warnings`, `low_confidence_words`, `ambiguous_numbers` و `timing` هست.

با `?debug=true` می‌توانید فرکانس فیلتر اعمال‌شده و میزان تقویت را در `debug.preprocessing` ببینید. متن خام همان خروجی مدل است و پیش‌پردازش صوتی عدد یا واحد پول را حدس نمی‌زند.

## وضعیت‌ها

- `no_warning`: Validator هشداری پیدا نکرده؛ به معنی تضمین صحت نیست.
- `needs_review`: حداقل یک هشدار وجود داره و بهتره متن بررسی بشه.
- `no_transcript`: متن خالی یا گفتاری شناسایی نشده.

برای `no_transcript` درخواست به LLM ارسال نمی‌شه.

## Payload پیشنهادی LLM

```json
{
  "request_id": "...",
  "source": "microphone",
  "language": "fa",
  "text": "متن تشخیص داده شده",
  "status": "ok",
  "validation_status": "needs_review",
  "warnings": ["low_word_confidence"],
  "low_confidence_words": [],
  "ambiguous_numbers": []
}
```

این Payload در Mock تست شده. قرارداد نهایی با تیم LLM باید درباره endpoint، authentication، فیلدهای اجباری و رفتار `needs_review` هماهنگ بشه. Mock LLM داخل Notebook فقط شبیه‌ساز رفتار هست و مدل زبانی واقعی نیست.
