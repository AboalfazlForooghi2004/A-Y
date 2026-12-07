# TerminalTTS — Standalone Persian TTS Service

سرویس مستقل تبدیل متن به گفتار فارسی بر پایه Piper ONNX و قابل اجرا روی CPU یا سیستم دوم.

- `GET /health`: وضعیت سرویس و مدل
- `GET /ready`: آمادگی موتور
- `POST /v1/synthesize`: دریافت متن و بازگشت WAV یا JSON شامل `audio_base64`

## Docker

```bash
cp .env.example .env
docker compose up -d --build
```

پورت پیش‌فرض 8003 فقط روی localhost منتشر می‌شود. برای سیستم دوم، در `.env` مقدار `TTS_BIND_ADDRESS` را روی IP واقعی LAN همان سیستم قرار دهید و `TTS_API_TOKEN` را با یک توکن قوی و مشترک با Orchestrator تنظیم کنید. پورت را در Firewall فقط برای سیستم A مجاز کنید.

## اجرای مستقیم

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8003
```

در Windows از `./start_tts.ps1` استفاده کنید. برای حالت Remote، قبل از اجرای اسکریپت مقدار `$env:TTS_HOST` را روی IP شبکه تنظیم کنید، یا در فرمان Uvicorn مقدار `--host` را تغییر دهید. مقدار توکن باید در `.env` موجود باشد.

## تست

از داخل همین پوشه، بعد از نصب وابستگی‌ها و pytest:

```bash
python -m pytest tests -q
```

تست‌های API از موتور آزمایشی استفاده می‌کنند و به وزن مدل واقعی نیاز ندارند. برای استقرار واقعی از TLS و احراز هویت مناسب استفاده کنید.
