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
- فایل خالی یا خراب: HTTP 422
- فایل بزرگ‌تر از حد: HTTP 413

پاسخ شامل `request_id`, `text`, `raw_text`, `language`, `status`, `model`, `device`, `compute_type`, `audio_seconds`, `segments`, `validation_status`, `warnings`, `low_confidence_words`, `ambiguous_numbers` و `timing` هست.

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
