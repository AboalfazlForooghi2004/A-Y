# Orchestrated Persian Voice AI Pipeline

معماری ماژولار و سرویس‌گرا با هماهنگ‌کننده مرکزی (**Single-Host Modular SOA with Centralized Orchestration**) و پشتیبانی اختیاری از **Distributed TTS Deployment**:

- **Orchestrator (`:8000`):** مدیریت جریان STT → LLM → TTS، Decision Layer سه‌سطحی، Session Store مبتنی بر SQLite، Web UI و Fault Tolerance.
- **TerminalSTT (`:8001`):** تشخیص گفتار فارسی بر پایه `Faster-Whisper` (CPU INT8) با حفظ هسته `stt_v2.py` و اعتبارسنجی کلمات کم‌اطمینان/ابهام عددی.
- **TerminalLLM (`:8002`):** سرویس FastAPI Async متصل به **Google Gemini** با پشتیبانی از سه الگوی قابل انتخاب در زمان اجرا (`single_call`, `routing`, `tool_agent`) و ابزارهای واقعی (`calculator`, `current_datetime`, `unit_conversion`).
- **TerminalTTS (`:8003`):** سرویس کاملاً مستقل تولید صوت فارسی با **Piper ONNX (CPU)** و **Persian Speech Normalizer**؛ قابل اجرا روی همین سیستم (Mode 1) یا سیستم دوم (Mode 2).

## پیکربندی اولیه

```powershell
copy .env.example .env
# مقدار GEMINI_API_KEY و در صورت نیاز GEMINI_MODEL را در .env وارد کنید
```

## اجرای Mode 1 — Single-Host (تمام سرویس‌ها روی Laptop A)

### بدون Docker (با Virtual Environments)

```powershell
.\start_local.ps1
```

سپس در مرورگر باز کنید: `http://127.0.0.1:8000`

برای ورود به دستیار کارکنان، کد یکی از رکوردهای دیتابیس نمونه را وارد کنید. برای مثال، کدهای `1042` و `1085` دو پروفایل متفاوت دارند. بک‌اند هویت کارمند را از نشست ورود می‌گیرد و اطلاعات حساب، تاریخچه، صوت و ردگیری‌های گفتگو را به همان کارمند محدود می‌کند. خروج، نشست را در سرور باطل می‌کند. ورود با کد به‌تنهایی برای داده‌های نمونه است.

### با Docker Compose

```bash
docker compose -f docker-compose.local.yml up -d --build
```

## اجرای Mode 2 — Distributed TTS (اجرای TTS روی Laptop B)

1. پوشه `TerminalTTS/` را به سیستم دوم (Laptop B) منتقل کنید و با `.\start_tts.ps1` یا `docker compose up -d --build` روی پورت `8003` بالا بیاورید.
2. روی Laptop A در فایل `.env` تنظیم کنید:
   ```dotenv
   TTS_URL=http://192.168.1.20:8003
   TTS_API_TOKEN=your-shared-token
   TTS_FALLBACK_ENABLED=false
   ```
3. سرویس‌های Laptop A را اجرا کنید:
   - با اسکریپت محلی: `.\start_local.ps1 -SkipTTS`
   - یا با Docker: `docker compose -f docker-compose.remote-tts.yml up -d --build`

در صورت قطع یا Timeout سرویس TTS از راه دور، Orchestrator در صورت فعال بودن `TTS_FALLBACK_ENABLED=true` به `TTS_FALLBACK_URL` سوئیچ می‌کند و در غیر این صورت پاسخ متنی Gemini را در حالت **Degraded Mode (`partial_ok`)** تحویل می‌دهد.

## اجرای تست‌ها

```powershell
$env:PYTHONPATH = "d:\Code\Terminal"
.\.venv\Scripts\pytest.exe tests -v

$env:PYTHONPATH = "d:\Code\Terminal\TerminalSTT"
.\.venv\Scripts\python.exe -m unittest discover -s TerminalSTT\tests -p "test_*.py" -v

.\TerminalTTS\.venv\Scripts\pytest.exe TerminalTTS\tests -v
```
