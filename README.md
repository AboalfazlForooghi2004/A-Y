# دستیار هوشمند HR | Persian Voice Assistant

**Team A-Y · Terminal AI Challenge**

دستیار صوتی فارسی برای امور منابع انسانی. کارمند از طریق رابط وب سؤال می‌پرسد و سیستم با استفاده از داده‌های نمونه HR پاسخ متنی و صوتی می‌دهد. سه سرویس مستقل STT، LLM و TTS به کمک Orchestrator در کنار هم کار می‌کنند. نسخه مسابقه به داوران نمایش داده شد؛ این مخزن فورک [پروژه تیم A-Y](https://github.com/SeyyedAliKamel/A-Y) است.

## امکانات

- ورودی گفتاری فارسی، نمایش متن تشخیص داده‌شده و پخش پاسخ صوتی.
- بررسی مرخصی، تقویم کاری و آیین‌نامه‌ها با داده‌ها و ابزارهای نمونه HR.
- الگوهای قابل انتخاب `single_call`، `routing`، `tool_agent` و حالت انتخاب خودکار `auto`.
- Planner برای اصلاح متن تشخیص‌داده‌شده و پیشنهاد مسیر پردازش.
- نشست مکالمه، وضعیت سرویس‌ها، زمان پردازش و ردگیری درخواست‌ها.
- امکان اجرای مستقل TTS روی سیستم دوم و تحویل پاسخ متنی هنگام خرابی تولید صوت.

## معماری

```mermaid
flowchart LR
    U[Employee / Web UI] --> O[Orchestrator :8000]
    O <-->|Audio / JSON| S[TerminalSTT :8001]
    O <-->|JSON| L[TerminalLLM :8002]
    L --> G[Gemini API]
    O --> G
    L --> H[HR tools / sample data]
    O <-->|Text / WAV| T[TerminalTTS :8003]
    O --> U
```

| سرویس | فناوری و مسئولیت | پورت |
|---|---|---:|
| Orchestrator | FastAPI، SQLite، هماهنگی سرویس‌ها و Web UI | 8000 |
| STT | FFmpeg، Faster-Whisper، پیش‌پردازش و اعتبارسنجی | 8001 |
| LLM | Gemini API، الگوهای پردازش و ابزارهای HR | 8002 |
| TTS | Piper ONNX، نرمال‌سازی گفتاری فارسی | 8003 |

در نسخه مسابقه، مدل پیش‌فرض STT برابر Whisper Small روی CPU با INT8 است. موتور Groq Whisper نیز اختیاری است. Pipeline متن خام را نگه می‌دارد، گفتار را نرمال‌سازی می‌کند و هشدارهای Confidence و ابهام عددی را در JSON برمی‌گرداند. نبود هشدار تضمین صحت نیست.

## اجرای سریع با Docker

پیش‌نیازها: Git، Docker Compose v2، اتصال اینترنت برای دانلود اولیه مدل‌ها و کلید معتبر Gemini.

```bash
git clone https://github.com/AboalfazlForooghi2004/A-Y.git
cd A-Y
cp .env.example .env
```

در `.env` مقدار `GEMINI_API_KEY` را وارد کنید و `GEMINI_MODEL` را با مدل قابل‌دسترسی حساب خود تنظیم کنید. در Windows به‌جای `cp` از `Copy-Item` استفاده کنید.

```bash
docker compose -f docker-compose.local.yml up -d --build
docker compose -f docker-compose.local.yml ps
```

رابط وب: **http://127.0.0.1:8000**. برای دمو از کدهای کارمندی نمونه `1042` یا `1085` استفاده کنید؛ مثلاً بپرسید «چند روز مرخصی باقی مانده دارم؟». پورت‌های Compose به‌صورت پیش‌فرض فقط روی localhost منتشر می‌شوند.

```bash
docker compose -f docker-compose.local.yml logs -f
docker compose -f docker-compose.local.yml down
```

## اجرای بدون Docker

Python 3.12 و FFmpeg در PATH پیشنهاد می‌شوند. در ریشه پروژه، پس از ساخت `.env` و تنظیم Gemini:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r TerminalSTT/requirements.txt -r TerminalLLM/service/requirements.txt -r orchestrator/requirements.txt
python -m venv TerminalTTS/.venv
TerminalTTS/.venv/bin/python -m pip install -r TerminalTTS/requirements.txt
```

در چهار ترمینال از ریشه پروژه اجرا کنید:

```bash
.venv/bin/python -m uvicorn api_v2:app --app-dir TerminalSTT --host 127.0.0.1 --port 8001
.venv/bin/python -m uvicorn TerminalLLM.service.app:app --host 127.0.0.1 --port 8002
TerminalTTS/.venv/bin/python -m uvicorn app:app --app-dir TerminalTTS --host 127.0.0.1 --port 8003
.venv/bin/python -m uvicorn orchestrator.app:app --host 127.0.0.1 --port 8000
```

در PowerShell پس از آماده‌سازی دو محیط مجازی و نصب همان وابستگی‌ها با مسیر `Scripts/python.exe`، از `./start_local.ps1` استفاده کنید.

## اجرای TTS روی سیستم دوم

روی سیستم B، از داخل پوشه `TerminalTTS` فایل `.env` را از نمونه بسازید. `TTS_BIND_ADDRESS` را روی IP واقعی LAN سیستم B و `TTS_API_TOKEN` را روی یک توکن قوی تنظیم کنید؛ سپس `docker compose up -d --build` را اجرا کنید. جزئیات اجرای مستقل در [TerminalTTS/README.md](TerminalTTS/README.md) آمده است.

روی سیستم A در `.env` ریشه:

```dotenv
TTS_URL=http://192.168.1.20:8003
TTS_API_TOKEN=YOUR_SHARED_TOKEN
TTS_FALLBACK_ENABLED=false
```

آدرس IP نمونه است. توکن باید با سیستم B یکسان باشد. تنها IP سیستم A را در Firewall سیستم B مجاز کنید.

```bash
docker compose -f docker-compose.remote-tts.yml up -d --build
```

برای fallback محلی در Docker، `TTS_FALLBACK_ENABLED=true` را تنظیم و Compose را با `--profile fallback` اجرا کنید. آدرس داخلی پیش‌فرض `http://tts-fallback:8003` است؛ `TTS_DOCKER_FALLBACK_URL` برای override و `TTS_FALLBACK_URL` برای اجرای بدون Docker استفاده می‌شوند. در اجرای PowerShell از `./start_local.ps1 -SkipTTS` استفاده کنید.

## API

| سرویس | Endpoint | کاربرد |
|---|---|---|
| Orchestrator | `GET /health` و `GET /v1/services/health` | وضعیت سرویس‌ها |
| Orchestrator | `POST /v1/voice/turn` | پردازش صوت با نشست معتبر |
| STT | `POST /v1/transcribe` | فایل multipart، خروجی JSON |
| LLM | `POST /v1/chat` | پردازش متن |
| TTS | `POST /v1/synthesize` | تولید WAV یا JSON Base64 |

```bash
curl http://127.0.0.1:8001/health
curl -F 'file=@sample.wav' 'http://127.0.0.1:8001/v1/transcribe?debug=true'
```

`sample.wav` را با فایل واقعی جایگزین کنید. اگر `STT_API_TOKEN` تنظیم شده باشد هدر Bearer لازم است. Swagger UI در `/docs` هر سرویس در دسترس است.

## نتایج STT

نتیجه تحقیقاتی Whisper Turbo روی GPU، روی ۳۰ نمونه FLEURS: WER برابر 22.29%، CER برابر 8.02% و Total RTF برابر 0.0446. در ارزیابی معنایی جداگانه، 16/19 مقدار و 15/19 موجودیت درست بودند. این اعداد عملکرد نسخه CPU یا کل سیستم نیستند.

در بنچمارک CPU/INT8 پروژه مسابقه، پنج جمله مصنوعی تولیدشده با TTS بررسی شدند:

| مدل | WER | CER | Total RTF |
|---|---:|---:|---:|
| Tiny | 100.00% | 43.65% | 0.5914 |
| Base | 97.73% | 43.65% | 0.9063 |
| Small | 68.18% | 28.43% | 3.7686 |

Small در این مجموعه خطای کمتری داشت ولی کندتر بود. هر پنج نمونه برای هر سه مدل هشدار گرفتند؛ داده مصنوعی محدود است و نتیجه به گفتار طبیعی تعمیم داده نمی‌شود.

منابع: [README تحقیق STT](TerminalSTT/README.md)، [Evaluation](TerminalSTT/artifacts/evaluation/benchmark_summary.json)، [Semantic audit](TerminalSTT/artifacts/evaluation/semantic_audit_summary.json)، [بنچمارک پروژه](tests/benchmark_results.json) و [تمرین‌های چالش](https://github.com/AboalfazlForooghi2004/terminal-stt-challenge).

## تست‌های نرم‌افزاری

در یک محیط مجازی تازه، بدون دانلود وزن مدل‌ها:

```bash
python -m pip install -r requirements-test.txt
python -m pytest tests -q
PYTHONPATH=TerminalSTT python -m unittest discover -s TerminalSTT/tests -q
(cd TerminalTTS && python -m pytest tests -q)
```

در PowerShell:

```powershell
python -m pytest tests -q
$env:PYTHONPATH = (Resolve-Path TerminalSTT).Path
python -m unittest discover -s TerminalSTT/tests -q
Remove-Item Env:PYTHONPATH
Push-Location TerminalTTS
python -m pytest tests -q
Pop-Location
```

تست‌ها قرارداد API، خطاهای ارتباطی، تنظیمات deployment و رفتار موتورهای آزمایشی را می‌سنجند؛ جایگزین اجرای واقعی Whisper، Gemini یا Piper نیستند.

## STT performance tuning

پیش‌پردازش صدای کم‌حجم اکنون پس از یک بار Decode، با High-pass در حافظه انجام می‌شود. برای سکوت دیجیتال کامل مدل فراخوانی نمی‌شود؛ صدای ضعیف غیرصفر همچنان وارد مدل خواهد شد. تنظیم‌های `STT_BEAM_SIZE` (پیش‌فرض 5)، `STT_VAD_THRESHOLD` (0.5) و `STT_CONFIDENCE_THRESHOLD` (0.75) از `.env` و Compose اعمال می‌شوند. `timing.total_rtf` زمان کل را در کنار RTF مدل گزارش می‌کند.

برای مقایسه سرعت و کیفیت روی گفتار واقعی، فایل JSONL جداگانه با مسیر صوت نسبت به Manifest و متن مرجع دستی آماده کنید (مثلاً `{"audio":"sample.wav","text":"چند روز مرخصی دارم؟"}`). سپس با وابستگی‌های کامل STT نصب‌شده:

```bash
python TerminalSTT/scripts/benchmark_stt.py samples/manifest.jsonl --model small --beams 5 3 10 --output results/stt-comparison.json
```

گزارش WER/CER و RTF را برای هر Beam و هر نمونه ذخیره می‌کند. قبل از تغییر پیش‌فرض‌ها کیفیت اعداد و تاریخ‌ها را هم دستی بررسی کنید. بهبود WER روی گفتار واقعی هنوز تأیید نشده است. خروجی‌هایی که حاوی صوت یا متن خصوصی کارکنان هستند را منتشر نکنید.

GitHub Actions روی push به main، pull request و اجرای دستی، تست‌های تیم، STT و TTS را بدون کلید API و وزن مدل اجرا می‌کند.

## ساختار مخزن

```text
TerminalSTT/    # STT، تحقیق و بنچمارک
TerminalLLM/    # آزمایش الگوها و سرویس HR
TerminalTTS/    # سرویس مستقل TTS
orchestrator/   # Planner، نشست، هماهنگی و Web UI
shared/         # قراردادها، احراز هویت و لاگ
infra/          # Dockerfileها
tests/          # تست‌های تیمی و بنچمارک
```

## محدودیت‌ها و ادامه توسعه

این نسخه آموزشی است؛ ورود با کد کارمندی به‌تنهایی احراز هویت سازمانی محسوب نمی‌شود. اطلاعات واقعی کارکنان، کلیدها و صوت خصوصی را در Git قرار ندهید. متن و تاریخچه ممکن است برای پردازش به Gemini ارسال شوند و در حالت STT ابری، صوت هم به سرویس خارجی می‌رود. قبل از استفاده واقعی به احراز هویت مناسب، سیاست نگهداری داده، TLS و ارزیابی روی گفتار طبیعی نیاز است.

مسیر بعدی: داده آزمون بزرگ‌تر، کالیبراسیون Confidence، بررسی حفظ اعداد پس از Planner و اندازه‌گیری تأخیر انتها به انتها.

**Team A-Y — STT · LLM · TTS**
