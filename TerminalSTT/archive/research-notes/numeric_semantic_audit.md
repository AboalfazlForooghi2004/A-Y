```
==========================================================================================
Sample: 0
File: ney_0135.wav
Category: quantity, money

Reference:
زمینه‌های سرمایه‌گذاری خارجی از ۱۰ میلیارد تا ۲۰ میلیارد دلار مهیاست تا مشکلات اساسی اقتصادی ما را رفع کند.

Raw ASR:
زمینه های سرمایه گذاری خارجی از ده میلیار تا بیس میلیار دولار محیاز تا مشکلات اساسی اقتصادی ما رو رفت کند.

Processed ASR:
زمینه های سرمایه گذاری خارجی از ده میلیار تا بیس میلیار دولار محیاز تا مشکلات اساسی اقتصادی ما رو رفت کند.

Expected numeric entities:
   {"type": "money", "value": 10000000000, "unit": "USD", "relation": "range_start"}
   {"type": "money", "value": 20000000000, "unit": "USD", "relation": "range_end"}

WER: 38.1 %
CER: 12.26 %

==========================================================================================
Sample: 1
File: ney_1292.wav
Category: quantity, time_date

Reference:
با اینکه حدود ۲۰ هزار نفر تو ۶ ساعت پست من رو دیده بودن ولی پاکش کردم.

Raw ASR:
با این که حدود 20 هزار نفر توی 6 ساعت پوست من رو دیده بودن ولی پاکش کردم.

Processed ASR:
با این که حدود 20 هزار نفر توی 6 ساعت پوست من رو دیده بودن ولی پاکش کردم.

Expected numeric entities:
   {"type": "quantity", "value": 20000, "unit": "person", "approximate": true}
   {"type": "duration", "value": 6, "unit": "hour"}

WER: 23.53 %
CER: 4.35 %

==========================================================================================
Sample: 2
File: ney_0775.wav
Category: quantity

Reference:
طرح جامع تهران، ۳۵۰ یا ۳۷۰ هزار نفر ظرفیت برای آن دیده شده است.

Raw ASR:
ترح جامعه تهران 350 یا 370 هزار نفر ظرفیت برای آن دیده شده است.

Processed ASR:
ترح جامعه تهران 350 یا 370 هزار نفر ظرفیت برای آن دیده شده است.

Expected numeric entities:
   {"type": "quantity", "value": 350000, "unit": "person", "relation": "alternative"}
   {"type": "quantity", "value": 370000, "unit": "person", "relation": "alternative"}

WER: 14.29 %
CER: 3.28 %

==========================================================================================
Sample: 3
File: fleurs_0278.wav
Category: distance_size

Reference:
برنده مدال طلای المپیک در شنای ۱۰۰ متر و ۲۰۰ متر آزاد و شنای سه‌گانه در بازی‌های کشورهای مشترک‌المنافع بود اما به دلیل شکایت وی در خصوص آمادگی جسمانی او در این مسابقات تردید وجود داشته است

Raw ASR:
برنده مدال تلای اولمپیک در شنای صد متر و دیویست متر آزاد و شنای سگانه در بازی های کشورهای مشترک المنافع بود اما به دلیل شکایت وی در خصوص آمادگی جسمانی او در این مسابقات تردید وجود داشته است

Processed ASR:
برنده مدال تلای اولمپیک در شنای صد متر و دیویست متر آزاد و شنای سگانه در بازی های کشورهای مشترک المنافع بود اما به دلیل شکایت وی در خصوص آمادگی جسمانی او در این مسابقات تردید وجود داشته است

Expected numeric entities:
   {"type": "distance", "value": 100, "unit": "meter"}
   {"type": "distance", "value": 200, "unit": "meter"}

WER: 15.0 %
CER: 6.91 %

==========================================================================================
Sample: 4
File: fleurs_0222.wav
Category: time_date, percentage

Reference:
از بین ۱,۴۰۰ نفری که قبل از انتخابات فدرال ۲۰۱۰ از آنها نظرسنجی شد تعداد کسانی که مخالف جمهوری شدن استرالیا بودند ۸ درصد از سال ۲۰۰۸ افزایش داشت

Raw ASR:
از بین 1400 نفری که قبل از انتخابات فدرال 2010 از آنها نظرسنجی شد، تداد کسانی که مخالف جمهوری شدن استرالیا بودند، 8 درصد از سال 2008 افضایش داشت.

Processed ASR:
از بین 1400 نفری که قبل از انتخابات فدرال 2010 از آنها نظرسنجی شد، تداد کسانی که مخالف جمهوری شدن استرالیا بودند، 8 درصد از سال 2008 افضایش داشت.

Expected numeric entities:
   {"type": "quantity", "value": 1400, "unit": "person"}
   {"type": "year", "value": 2010, "unit": null}
   {"type": "percentage", "value": 8, "unit": "%"}
   {"type": "year", "value": 2008, "unit": null}

WER: 13.33 %
CER: 2.08 %

==========================================================================================
Sample: 5
File: fleurs_0219.wav
Category: distance_size

Reference:
این پارک 19،500 کیلومتر مربع مساحت دارد و به 14 قلمرو مختلف زیست‌جغرافیایی تقسیم می‌شود، که هر یک از آنها حیات‌وحش متفاوتی را پشتیبانی می‌کنند

Raw ASR:
این پارک 19,500 کلومتر مربع مساحت دارد و به 14 قلم روی مختلف زیست جغرافیایی تقسیم می شود که هر یک از آنها حیات وحش متفافتی را پشتیبانی می کنند.

Processed ASR:
این پارک 19,500 کلومتر مربع مساحت دارد و به 14 قلم روی مختلف زیست جغرافیایی تقسیم می شود که هر یک از آنها حیات وحش متفافتی را پشتیبانی می کنند.

Expected numeric entities:
   {"type": "area", "value": 19500, "unit": "km2"}
   {"type": "quantity", "value": 14, "unit": "territory"}

WER: 13.33 %
CER: 2.84 %

==========================================================================================
Sample: 6
File: ney_1353.wav
Category: time_date

Reference:
سلام من سال ۹۷ - ۹۸ فارغ‌التحصیل شدم.

Raw ASR:
سلام من سال 97-98 فارغ و تحصیل شدم.

Processed ASR:
سلام من سال 97-98 فارغ و تحصیل شدم.

Expected numeric entities:
   {"type": "year", "value": 97, "unit": null, "relation": "range_start"}
   {"type": "year", "value": 98, "unit": null, "relation": "range_end"}

WER: 25.0 %
CER: 5.88 %

==========================================================================================
Sample: 7
File: ney_1131.wav
Category: time_date

Reference:
ساعت ۲۱: ۰۰ به‌وقت‌ایران

Raw ASR:
ساعت 21 به وقت ایران

Processed ASR:
ساعت 21 به وقت ایران

Expected numeric entities:
   {"type": "time", "value": "21:00", "unit": null}

WER: 16.67 %
CER: 13.04 %

==========================================================================================
Sample: 8
File: ney_0147.wav
Category: money, time_date

Reference:
در سال‌گذشته ۲۰۰ هزار دلار خلال دندان به کشور وارد شده است!

Raw ASR:
در سال گذشته دیویستزار دولار خلال دندان به کچار وارد شده است.

Processed ASR:
در سال گذشته دیویستزار دولار خلال دندان به کچار وارد شده است.

Expected numeric entities:
   {"type": "money", "value": 200000, "unit": "USD"}

WER: 30.77 %
CER: 15.52 %

==========================================================================================
Sample: 9
File: ney_1732.wav
Category: time_date

Reference:
۲ الی ۵ روز، روزی یک‌بار

Raw ASR:
دو الا پنج روز روزی یک بار

Processed ASR:
دو الا پنج روز روزی یک بار

Expected numeric entities:
   {"type": "duration", "value": 2, "unit": "day", "relation": "range_start"}
   {"type": "duration", "value": 5, "unit": "day", "relation": "range_end"}
   {"type": "frequency", "value": 1, "unit": "per_day"}

WER: 42.86 %
CER: 26.09 %

==========================================================================================
Sample: 10
File: ney_0927.wav
Category: weight_volume

Reference:
وزن این ماشین سنگین حدود ۳۰ تن است.

Raw ASR:
وزن این ماشین سنگین حدود سی تون است.

Processed ASR:
وزن این ماشین سنگین حدود سی تون است.

Expected numeric entities:
   {"type": "weight", "value": 30, "unit": "ton", "approximate": true}

WER: 25.0 %
CER: 8.82 %

==========================================================================================
Sample: 11
File: ney_0500.wav
Category: time_date, percentage

Reference:
۹۹ درصد پرونده‌‌ها در سال اول حل می‌شوند.

Raw ASR:
99 درصد پرونده ها در سال اول حل می شوند.

Processed ASR:
99 درصد پرونده ها در سال اول حل می شوند.

Expected numeric entities:
   {"type": "percentage", "value": 99, "unit": "%"}
   {"type": "ordinal", "value": 1, "unit": "year"}

WER: 0.0 %
CER: 0.0 %

==========================================================================================
Sample: 12
File: ney_0213.wav
Category: time_date

Reference:
این دیدار ساعت ۱۸ در ورزشگاه آزادی برگزار می‌شود.

Raw ASR:
این دیدار ساعت 18 در ورزشگاه آزادی برگزار می شود.

Processed ASR:
این دیدار ساعت 18 در ورزشگاه آزادی برگزار می شود.

Expected numeric entities:
   {"type": "time", "value": "18:00", "unit": null}

WER: 0.0 %
CER: 0.0 %

==========================================================================================
Sample: 13
File: ney_1406.wav
Category: general_numeric

Reference:
خیلی از دانشگاه‌‌ها نمره ۶ ٫ ۵ یا ۷ میخواد، دپارتمان‌ها متفاوته.

Raw ASR:
خیلی از دانشگاه ها نمره 6, 5 یا 7 میخواد. دپارتمان ها متفاوته.

Processed ASR:
خیلی از دانشگاه ها نمره 6, 5 یا 7 میخواد. دپارتمان ها متفاوته.

Expected numeric entities:
   {"type": "score", "value": 6.5, "unit": null, "relation": "alternative"}
   {"type": "score", "value": 7, "unit": null, "relation": "alternative"}

WER: 0.0 %
CER: 0.0 %

==========================================================================================
Sample: 14
File: ney_1305.wav
Category: time_date

Reference:
کمتر از ۲۰ روز دیگه ماه رمضونه.

Raw ASR:
کمتر از بیس روز دیگه ماه رمزونه

Processed ASR:
کمتر از بیس روز دیگه ماه رمزونه

Expected numeric entities:
   {"type": "duration", "value": 20, "unit": "day", "relation": "less_than"}

WER: 28.57 %
CER: 13.33 %

==========================================================================================
Sample: 15
File: fleurs_0195.wav
Category: distance_size

Reference:
قسمت شمالی یا دامنه سنتینل دارای مرتفع‌ترین کوه قطب جنوب یعنی وینسون ماسیف است که دارای ارتفاع ۴۸۹۲ متر در کوه وینسون است

Raw ASR:
قسمت شمالی یا دامنه سنتینل دارای مرتفع ترین کوه قطب جنوب یعنی وینسون ماسیف است که دارای ارتفاع 4892 متر در کوه وینسون است.

Processed ASR:
قسمت شمالی یا دامنه سنتینل دارای مرتفع ترین کوه قطب جنوب یعنی وینسون ماسیف است که دارای ارتفاع 4892 متر در کوه وینسون است.

Expected numeric entities:
   {"type": "distance", "value": 4892, "unit": "meter"}

WER: 0.0 %
CER: 0.0 %

==========================================================================================
Sample: 16
File: ney_1161.wav
Category: general_numeric

Reference:
مثلا ۸ گیگ من فضا داشتم می‌زد ۴ مگ خالی از ۶ مگ

Raw ASR:
مثلا هشت کیک من فضا داشتم میزد چار مک خالی از شش مک

Processed ASR:
مثلا هشت کیک من فضا داشتم میزد چار مک خالی از شش مک

Expected numeric entities:
   {"type": "data_size", "value": 8, "unit": "gig"}
   {"type": "data_size", "value": 4, "unit": "meg"}
   {"type": "data_size", "value": 6, "unit": "meg"}

WER: 57.14 %
CER: 27.66 %

==========================================================================================
Sample: 17
File: ney_0879.wav
Category: general_numeric

Reference:
قاره آسیا برای جام‌جهانی ۲۰۲۲ قطر، ۴ و نیم سهمیه دارد.

Raw ASR:
غاره آسیا برای جامعه جمانی 2022 قطر 4.5 سحمیه دارد.

Processed ASR:
غاره آسیا برای جامعه جمانی 2022 قطر 4.5 سحمیه دارد.

Expected numeric entities:
   {"type": "year", "value": 2022, "unit": null}
   {"type": "quantity", "value": 4.5, "unit": "slot"}

WER: 50.0 %
CER: 19.23 %


```