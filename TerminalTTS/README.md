# TerminalTTS — Standalone Persian TTS Service

سرویس مستقل تبدیل متن به گفتار فارسی (CPU-Only) مبتنی بر **Piper ONNX** و مجهز به **Persian Speech Normalizer**.
این پوشه هیچ وابستگی کد به `Orchestrator`، `TerminalSTT` یا `TerminalLLM` ندارد و می‌تواند عیناً روی سیستم دوم (**Laptop B**) اجرا شود.

## Endpoints

- `GET /health`: وضعیت سرویس، مدل و مصرف CPU/RAM
- `GET /ready`: آمادگی موتور TTS (HTTP 200 یا 503)
- `POST /v1/synthesize`: دریافت متن فارسی و بازگشت باینری `audio/wav` (پیش‌فرض) یا JSON شامل `audio_base64`

## اجرای محلی بدون Docker (روی Laptop A یا Laptop B)

```powershell
copy .env.example .env
.\start_tts.ps1
```

یا اجرای مستقیم:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8003
```

## اجرای مستقل با Docker (مناسب Laptop B)

```bash
docker compose up -d --build
```

## امنیت در حالت Remote (Mode 2)

1. مقدار `TTS_API_TOKEN` را در `.env` با مقدار مشابه روی Orchestrator تنظیم کنید.
2. پورت `8003` را در Firewall سیستم میزبان فقط برای IP لپ‌تاپ A باز بگذارید و از انتشار عمومی در اینترنت خودداری کنید.
