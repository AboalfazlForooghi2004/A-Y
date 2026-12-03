# نتایج ارزیابی و محدودیت‌ها

## Benchmark مجموعه‌ی 36 نمونه‌ای

| Dataset | Samples | WER | CER |
|---|---:|---:|---:|
| Original | 18 | 42.05% | 16.85% |
| Numeric | 18 | 19.72% | 6.89% |

برای Original بدون نمونه‌های دارای defect شناخته‌شده، 16 نمونه باقی موند و baseline به WER=36.87% و CER=14.81% رسید. این اختلاف نشون می‌ده کیفیت مرجع و defectهای دیتاست روی نتیجه تأثیر دارن.

## Final FLEURS test subset

| Group | Samples | WER | CER | ASR RTF | Total RTF |
|---|---:|---:|---:|---:|---:|
| All | 30 | 22.29% | 8.02% | 0.0376 | 0.0446 |
| Random | 20 | 21.64% | 7.72% | 0.0365 | 0.0431 |
| Numeric | 10 | 23.74% | 8.73% | 0.0401 | 0.0481 |

مجموع مدت صوت 532.86 ثانیه بود. Total RTF برابر 0.0446 ثبت شد؛ یعنی در همان محیط آزمایش، زمان پردازش به‌طور میانگین حدود 4.46 درصد زمان صوت بود. این عدد به سخت‌افزار و شرایط اجرا وابسته است.

از 30 نمونه، 7 نمونه `no_warning` و 23 نمونه `needs_review` شدن. Coverage پذیرش بدون هشدار 23.33 درصد بود.

## Numeric semantic audit

- Samples: 10
- Entities: 19
- Value Accuracy: 84.21% (16/19)
- Entity Accuracy: 78.95% (15/19)
- All entities correct: 7/10 samples
- Entity status: 15 Correct، 2 Ambiguous، 1 Recoverable، 1 Wrong

Validator در همین subset:

- TP=3, FP=5, TN=2, FN=0
- Recall=100%
- Precision=37.5%

این اعداد فقط برای همین subset کوچک هستن. Precision پایین نشون می‌ده تعداد false positiveها زیاده.

## Validator روی 36 نمونه

- `low_word_confidence`: 23
- `consecutive_repetition`: 1
- `ambiguous_numeric_format`: 1
- Issue detection recall گزارش‌شده: 90%
- Coverage گزارش‌شده: 33.33%
- Issue rate among unflagged: 16.67%

این audit با subset ده‌نمونه‌ای بالا یکی نیست؛ معیارها رو با هم ترکیب نکردم.

## V2 regression و normalization

- Unit tests برای normalization: 9/9 پاس شد.
- Original: 18/18 raw output unchanged و validation unchanged.
- Numeric: 18/18 raw output unchanged و validation unchanged.
- تعداد نمونه‌هایی که در این 36 فایل واقعاً متن نهایی‌شون عوض شد: صفر.

صفر بودن normalized samples اشکال نیست؛ خروجی‌های این مجموعه از قبل با قواعد جدید سازگار بودن. تست‌های Unit تغییر رقم‌ها و حروف رو جداگانه بررسی کردن.

## محدودیت‌ها

1. مجموعه‌ها کوچک هستن و برای ادعای دقت Production کافی نیستن.
2. بخشی از annotationها دستی و reference-conditioned هستن.
3. مرجع صوتی همه‌ی نمونه‌ها به‌صورت مستقل بازبینی نشده.
4. Numeric insertions به‌صورت مستقل امتیازدهی کامل نشده.
5. Confidenceهای Whisper کالیبره نشده؛ probability بالا تضمین صحت نیست.
6. Validator مبتنی بر heuristic هست و false positive داره.
7. یک مورد مشکوک Ground Truth Mismatch در نمونه‌ی تلفن دیده شد.
8. اجرای کامل Notebook در Runtime تازه بعد از بسته‌بندی نهایی هنوز تأیید نشده.
9. تست میکروفون batch موفق به ضبط بود، اما کیفیت transcript نمونه‌ی ضبط‌شده ضعیف بود.

پس این اعداد رو به‌عنوان نتایج آزمایش‌های انجام‌شده می‌ذارم، نه benchmark جامع یا تضمین عملکرد.
