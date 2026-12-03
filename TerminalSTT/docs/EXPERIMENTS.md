# آزمایش‌های مدل

## Decoder: Beam 5 در برابر Beam 10

| مجموعه | Decoder | WER | CER | ASR RTF |
|---|---|---:|---:|---:|
| Original | Beam 5 | 42.05% | 16.85% | 0.0725 |
| Original | Beam 10 | 41.54% | 16.25% | 0.1093 |
| Numeric | Beam 5 | 19.72% | 6.89% | 0.0498 |
| Numeric | Beam 10 | 19.01% | 6.11% | 0.0795 |

Beam 10 روی این مجموعه کمی WER/CER رو بهتر کرد، اما زمان inference بالا رفت. برای همین Beam 5 رو به‌عنوان تنظیم پیش‌فرض V2 نگه داشتم. این تصمیم بر اساس همین مجموعه‌ی کوچک هست و حکم عمومی برای همه‌ی داده‌ها نیست.

### Audit معنایی Beam 5 و Beam 10

| معیار | Beam 5 | Beam 10 |
|---|---:|---:|
| Value Accuracy | 82.35% | 85.29% |
| Entity Accuracy | 55.88% | 58.82% |
| Correct entities | 19/34 | 20/34 |
| Recoverable entities | 11/34 | 9/34 |
| Ambiguous | 1 | 2 |
| Wrong | 3 | 3 |

## Initial Prompt و Hotwords

| مجموعه | Experiment | WER | CER | ASR RTF |
|---|---|---:|---:|---:|
| Numeric | Baseline | 19.72% | 6.89% | 0.0501 |
| Numeric | Initial Prompt | 21.83% | 9.16% | 0.0525 |
| Numeric | Hotwords | 27.11% | 11.51% | 0.0545 |
| Original | Baseline | 42.05% | 16.85% | 0.0759 |
| Original | Initial Prompt | 76.41% | 54.36% | 0.0890 |
| Original | Hotwords | 61.03% | 33.21% | 0.0865 |

در این آزمایش‌ها Initial Prompt و Hotwords نتیجه‌ی قابل اتکایی ندادن. خروجی بعضی نمونه‌ها به‌شدت بدتر شد؛ بنابراین در تنظیم نهایی فعال نیستن.

### Audit معنایی سه تنظیم

| معیار | Baseline | Hotwords | Initial Prompt |
|---|---:|---:|---:|
| Value Accuracy | 82.35% | 70.59% | 79.41% |
| Entity Accuracy | 55.88% | 55.88% | 55.88% |
| Correct entities | 19 | 19 | 19 |
| Recoverable entities | 11 | 13 | 11 |
| Ambiguous | 1 | 1 | 1 |
| Wrong | 3 | 1 | 3 |

کم شدن تعداد Wrong در Hotwords به معنی بهتر شدن کلی نیست؛ Value Accuracy پایین‌تر شده و Recoverable/Ambiguous هم باید جدا دیده بشن.

## تصمیم معماری

ترکیب چند مدل یا Multi-Model Pipeline رو وارد نسخه‌ی اصلی نکردم. اولویت رو گذاشتم روی یک مدل، کیفیت داده، تحلیل خطا و یک Validator سبک. همچنین نمونه‌ی شماره تلفن یک مورد مشکوک از نظر تطابق transcript و audio داشت؛ بعد از گوش دادن احتمال Ground Truth Mismatch مطرح شد. این مورد نشون داد که قبل از تغییر مدل باید مرجع صوتی هم بررسی بشه.
