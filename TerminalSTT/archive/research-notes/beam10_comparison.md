```
==========================================================================================
DATASET: ORIGINAL
==========================================================================================

------------------------------------------------------------------------------------------
File: number_13_phone.wav
Category: synthetic_numeric
Result: IMPROVED

Reference: شماره تلفن ساختگی من صفر نه صفر صفر صفر صفر صفر صفر صفر صفر صفر است.
Beam 5:    شمار تلفن صافتگی من سفر لا سفر سفر سفر سفر سفر سفر سفر سفر سفر سفر سفر سفب است.
Beam 10:   شمار تلفن صافتگی من سفر لا سفر سفر سفر سفر سفر سفر سفر سفر سفر سفر سفب است.

WER Beam 5: 100.0
WER Beam 10: 93.75
WER Delta: -6.25

Beam 5 confidence signals:
{'text': 'شمار تلفن صافتگی من سفر لا سفر سفر سفر سفر سفر سفر سفر سفر سفر سفر سفر سفب است.', 'avg_logprob': -0.12342378967686703, 'no_speech_prob': 0.0, 'compression_ratio': 2.074626865671642}

Beam 10 confidence signals:
{'text': 'شمار تلفن صافتگی من سفر لا سفر سفر سفر سفر سفر سفر سفر سفر سفر سفر سفب است.', 'avg_logprob': -0.1150173611111111, 'no_speech_prob': 0.0, 'compression_ratio': 1.9701492537313432}

------------------------------------------------------------------------------------------
File: formal_bip_fa-0028_noise5dB.wav
Category: noisy
Result: SAME_WER

Reference: سکوت بر همه جا سایه انداخته بود
Beam 5:    تو کونس بر همه جا پای انداخته بود
Beam 10:   تو کونس بر همه جا پایه انداخته بود

WER Beam 5: 42.86
WER Beam 10: 42.86
WER Delta: 0.0

Beam 5 confidence signals:
{'text': 'تو کونس بر همه جا پای انداخته بود', 'avg_logprob': -0.3401834290960561, 'no_speech_prob': 0.0, 'compression_ratio': 0.9516129032258065}

Beam 10 confidence signals:
{'text': 'تو کونس بر همه جا پایه انداخته بود', 'avg_logprob': -0.3362630245586236, 'no_speech_prob': 0.0, 'compression_ratio': 0.9682539682539683}

SUMMARY: original
{'SAME_WER': 16, 'identical_raw_output': 15, 'IMPROVED': 1, 'silence': 1}

==========================================================================================
DATASET: NUMERIC
==========================================================================================

------------------------------------------------------------------------------------------
File: ney_0135.wav
Category: quantity, money
Result: SAME_WER

Reference: زمینه‌های سرمایه‌گذاری خارجی از ۱۰ میلیارد تا ۲۰ میلیارد دلار مهیاست تا مشکلات اساسی اقتصادی ما را رفع کند.
Beam 5:    زمینه های سرمایه گذاری خارجی از ده میلیار تا بیس میلیار دولار محیاز تا مشکلات اساسی اقتصادی ما رو رفت کند.
Beam 10:   زمینه های سرمایه گذاری خارجی از ده میلیار تا بیس میلیار دولار محیاز تا مشکلات اساسی اقتصادی ما رو رفت کند.

WER Beam 5: 38.1
WER Beam 10: 38.1
WER Delta: 0.0

Expected entities:
{"type": "money", "value": 10000000000, "unit": "USD", "relation": "range_start"}
{"type": "money", "value": 20000000000, "unit": "USD", "relation": "range_end"}

Beam 5 confidence signals:
{'text': 'زمینه های سرمایه گذاری خارجی از ده میلیار تا بیس میلیار دولار محیاز تا مشکلات اساسی اقتصادی ما رو رفت کند.', 'avg_logprob': -0.07020089264426913, 'no_speech_prob': 0.0, 'compression_ratio': 1.578512396694215}

Beam 10 confidence signals:
{'text': 'زمینه های سرمایه گذاری خارجی از ده میلیار تا بیس میلیار دولار محیاز تا مشکلات اساسی اقتصادی ما رو رفت کند.', 'avg_logprob': -0.07020089264426913, 'no_speech_prob': 0.0, 'compression_ratio': 1.578512396694215}

------------------------------------------------------------------------------------------
File: ney_1292.wav
Category: quantity, time_date
Result: SAME_WER

Reference: با اینکه حدود ۲۰ هزار نفر تو ۶ ساعت پست من رو دیده بودن ولی پاکش کردم.
Beam 5:    با این که حدود 20 هزار نفر توی 6 ساعت پوست من رو دیده بودن ولی پاکش کردم.
Beam 10:   با این که حدود 20 هزار نفر توی 6 ساعت پوست من رو دیده بودن ولی پاکش کردم.

WER Beam 5: 23.53
WER Beam 10: 23.53
WER Delta: 0.0

Expected entities:
{"type": "quantity", "value": 20000, "unit": "person", "approximate": true}
{"type": "duration", "value": 6, "unit": "hour"}

Beam 5 confidence signals:
{'text': 'با این که حدود 20 هزار نفر توی 6 ساعت پوست من رو دیده بودن ولی پاکش کردم.', 'avg_logprob': -0.07309674487469044, 'no_speech_prob': 0.0, 'compression_ratio': 1.146788990825688}

Beam 10 confidence signals:
{'text': 'با این که حدود 20 هزار نفر توی 6 ساعت پوست من رو دیده بودن ولی پاکش کردم.', 'avg_logprob': -0.07293051512951547, 'no_speech_prob': 0.0, 'compression_ratio': 1.146788990825688}

------------------------------------------------------------------------------------------
File: ney_0775.wav
Category: quantity
Result: SAME_WER

Reference: طرح جامع تهران، ۳۵۰ یا ۳۷۰ هزار نفر ظرفیت برای آن دیده شده است.
Beam 5:    ترح جامعه تهران 350 یا 370 هزار نفر ظرفیت برای آن دیده شده است.
Beam 10:   ترح جامعه تهران 350 یا 370 هزار نفر ظرفیت برای آن دیده شده است.

WER Beam 5: 14.29
WER Beam 10: 14.29
WER Delta: 0.0

Expected entities:
{"type": "quantity", "value": 350000, "unit": "person", "relation": "alternative"}
{"type": "quantity", "value": 370000, "unit": "person", "relation": "alternative"}

Beam 5 confidence signals:
{'text': 'ترح جامعه تهران 350 یا 370 هزار نفر ظرفیت برای آن دیده شده است.', 'avg_logprob': -0.10174005800350146, 'no_speech_prob': 0.0, 'compression_ratio': 1.1397849462365592}

Beam 10 confidence signals:
{'text': 'ترح جامعه تهران 350 یا 370 هزار نفر ظرفیت برای آن دیده شده است.', 'avg_logprob': -0.10174005800350146, 'no_speech_prob': 0.0, 'compression_ratio': 1.1397849462365592}

------------------------------------------------------------------------------------------
File: fleurs_0278.wav
Category: distance_size
Result: IMPROVED

Reference: برنده مدال طلای المپیک در شنای ۱۰۰ متر و ۲۰۰ متر آزاد و شنای سه‌گانه در بازی‌های کشورهای مشترک‌المنافع بود اما به دلیل شکایت وی در خصوص آمادگی جسمانی او در این مسابقات تردید وجود داشته است
Beam 5:    برنده مدال تلای اولمپیک در شنای صد متر و دیویست متر آزاد و شنای سگانه در بازی های کشورهای مشترک المنافع بود اما به دلیل شکایت وی در خصوص آمادگی جسمانی او در این مسابقات تردید وجود داشته است
Beam 10:   برنده مدال تلای اولمپیک در شنای 100 متر و 200 متر آزاد و شنای سگانه در بازی های کشورهای مشترک المنافع بود اما به دلیل شکایت وی در خصوص آمادگی جسمانی او در این مسابقات تردید وجود داشته است

WER Beam 5: 15.0
WER Beam 10: 10.0
WER Delta: -5.0

Expected entities:
{"type": "distance", "value": 100, "unit": "meter"}
{"type": "distance", "value": 200, "unit": "meter"}

Beam 5 confidence signals:
{'text': 'برنده مدال تلای اولمپیک در شنای صد متر و دیویست متر آزاد و شنای سگانه در بازی های کشورهای مشترک المنافع بود', 'avg_logprob': -0.07476755902786886, 'no_speech_prob': 0.0, 'compression_ratio': 1.780104712041885}
{'text': 'اما به دلیل شکایت وی در خصوص آمادگی جسمانی او در این مسابقات تردید وجود داشته است', 'avg_logprob': -0.07476755902786886, 'no_speech_prob': 0.0, 'compression_ratio': 1.780104712041885}

Beam 10 confidence signals:
{'text': 'برنده مدال تلای اولمپیک در شنای 100 متر و 200 متر آزاد و شنای سگانه در بازی های کشورهای مشترک المنافع بود', 'avg_logprob': -0.06856142157881424, 'no_speech_prob': 0.0, 'compression_ratio': 1.736842105263158}
{'text': 'اما به دلیل شکایت وی در خصوص آمادگی جسمانی او در این مسابقات تردید وجود داشته است', 'avg_logprob': -0.06856142157881424, 'no_speech_prob': 0.0, 'compression_ratio': 1.736842105263158}

------------------------------------------------------------------------------------------
File: fleurs_0222.wav
Category: time_date, percentage
Result: SAME_WER

Reference: از بین ۱,۴۰۰ نفری که قبل از انتخابات فدرال ۲۰۱۰ از آنها نظرسنجی شد تعداد کسانی که مخالف جمهوری شدن استرالیا بودند ۸ درصد از سال ۲۰۰۸ افزایش داشت
Beam 5:    از بین 1400 نفری که قبل از انتخابات فدرال 2010 از آنها نظرسنجی شد، تداد کسانی که مخالف جمهوری شدن استرالیا بودند، 8 درصد از سال 2008 افضایش داشت.
Beam 10:   از بین 1400 نفری که قبل از انتخابات فدرال 2010 از آنها نظرسنجی شد، تداد کسانی که مخالف جمهوری شدن استرالیا بودند، 8 درصد از سال 2008 افضایش داشت.

WER Beam 5: 13.33
WER Beam 10: 13.33
WER Delta: 0.0

Expected entities:
{"type": "quantity", "value": 1400, "unit": "person"}
{"type": "year", "value": 2010, "unit": null}
{"type": "percentage", "value": 8, "unit": "%"}
{"type": "year", "value": 2008, "unit": null}

Beam 5 confidence signals:
{'text': 'از بین 1400 نفری که قبل از انتخابات فدرال 2010 از آنها نظرسنجی شد، تداد کسانی که مخالف جمهوری شدن استرالیا بودند، 8 درصد از سال 2008 افضایش داشت.', 'avg_logprob': -0.050309067080309106, 'no_speech_prob': 0.0, 'compression_ratio': 1.503030303030303}

Beam 10 confidence signals:
{'text': 'از بین 1400 نفری که قبل از انتخابات فدرال 2010 از آنها نظرسنجی شد، تداد کسانی که مخالف جمهوری شدن استرالیا بودند، 8 درصد از سال 2008 افضایش داشت.', 'avg_logprob': -0.050309067080309106, 'no_speech_prob': 0.0, 'compression_ratio': 1.503030303030303}

------------------------------------------------------------------------------------------
File: fleurs_0219.wav
Category: distance_size
Result: REGRESSED

Reference: این پارک 19،500 کیلومتر مربع مساحت دارد و به 14 قلمرو مختلف زیست‌جغرافیایی تقسیم می‌شود، که هر یک از آنها حیات‌وحش متفاوتی را پشتیبانی می‌کنند
Beam 5:    این پارک 19,500 کلومتر مربع مساحت دارد و به 14 قلم روی مختلف زیست جغرافیایی تقسیم می شود که هر یک از آنها حیات وحش متفافتی را پشتیبانی می کنند.
Beam 10:   این پارک 19,500 کلومتر مربع مساحت دارد و به 14 قلم روی مختلف زیست جغرافیایی تقسیم می شود که هر یک از آنها حیات بحش متفافتی را پشتیبانی می کنند.

WER Beam 5: 13.33
WER Beam 10: 16.67
WER Delta: 3.33

Expected entities:
{"type": "area", "value": 19500, "unit": "km2"}
{"type": "quantity", "value": 14, "unit": "territory"}

Beam 5 confidence signals:
{'text': 'این پارک 19,500 کلومتر مربع مساحت دارد و به 14 قلم روی مختلف زیست جغرافیایی تقسیم می شود که هر یک از آنها حیات وحش متفافتی را پشتیبانی می کنند.', 'avg_logprob': -0.07808159978853332, 'no_speech_prob': 0.0, 'compression_ratio': 1.4090909090909092}

Beam 10 confidence signals:
{'text': 'این پارک 19,500 کلومتر مربع مساحت دارد و به 14 قلم روی مختلف زیست جغرافیایی تقسیم می شود که هر یک از آنها حیات بحش متفافتی را پشتیبانی می کنند.', 'avg_logprob': -0.07816839979754554, 'no_speech_prob': 0.0, 'compression_ratio': 1.4090909090909092}

------------------------------------------------------------------------------------------
File: ney_1353.wav
Category: time_date
Result: SAME_WER

Reference: سلام من سال ۹۷ - ۹۸ فارغ‌التحصیل شدم.
Beam 5:    سلام من سال 97-98 فارغ و تحصیل شدم.
Beam 10:   سلام من سال 97-98 فارغ و تحصیل شدم.

WER Beam 5: 25.0
WER Beam 10: 25.0
WER Delta: 0.0

Expected entities:
{"type": "year", "value": 97, "unit": null, "relation": "range_start"}
{"type": "year", "value": 98, "unit": null, "relation": "range_end"}

Beam 5 confidence signals:
{'text': 'سلام من سال 97-98 فارغ و تحصیل شدم.', 'avg_logprob': -0.14487092650454977, 'no_speech_prob': 0.0, 'compression_ratio': 0.8636363636363636}

Beam 10 confidence signals:
{'text': 'سلام من سال 97-98 فارغ و تحصیل شدم.', 'avg_logprob': -0.14487092650454977, 'no_speech_prob': 0.0, 'compression_ratio': 0.8636363636363636}

------------------------------------------------------------------------------------------
File: ney_1131.wav
Category: time_date
Result: SAME_WER

Reference: ساعت ۲۱: ۰۰ به‌وقت‌ایران
Beam 5:    ساعت 21 به وقت ایران
Beam 10:   ساعت 21 به وقت ایران

WER Beam 5: 16.67
WER Beam 10: 16.67
WER Delta: 0.0

Expected entities:
{"type": "time", "value": "21:00", "unit": null}

Beam 5 confidence signals:
{'text': 'ساعت 21 به وقت ایران', 'avg_logprob': -0.10449218483907836, 'no_speech_prob': 0.0, 'compression_ratio': 0.7906976744186046}

Beam 10 confidence signals:
{'text': 'ساعت 21 به وقت ایران', 'avg_logprob': -0.10449218483907836, 'no_speech_prob': 0.0, 'compression_ratio': 0.7906976744186046}

------------------------------------------------------------------------------------------
File: ney_0147.wav
Category: money, time_date
Result: IMPROVED

Reference: در سال‌گذشته ۲۰۰ هزار دلار خلال دندان به کشور وارد شده است!
Beam 5:    در سال گذشته دیویستزار دولار خلال دندان به کچار وارد شده است.
Beam 10:   در سال گذشته 200.000 دولار خلال دندان به کچار وارد شده است.

WER Beam 5: 30.77
WER Beam 10: 23.08
WER Delta: -7.69

Expected entities:
{"type": "money", "value": 200000, "unit": "USD"}

Beam 5 confidence signals:
{'text': 'در سال گذشته دیویستزار دولار خلال دندان به کچار وارد شده است.', 'avg_logprob': -0.173477570215861, 'no_speech_prob': 0.0, 'compression_ratio': 1.264367816091954}

Beam 10 confidence signals:
{'text': 'در سال گذشته 200.000 دولار خلال دندان به کچار وارد شده است.', 'avg_logprob': -0.17064732313156128, 'no_speech_prob': 0.0, 'compression_ratio': 1.2073170731707317}

------------------------------------------------------------------------------------------
File: ney_1732.wav
Category: time_date
Result: SAME_WER

Reference: ۲ الی ۵ روز، روزی یک‌بار
Beam 5:    دو الا پنج روز روزی یک بار
Beam 10:   دو الا پنج روز روزی یک بار

WER Beam 5: 42.86
WER Beam 10: 42.86
WER Delta: 0.0

Expected entities:
{"type": "duration", "value": 2, "unit": "day", "relation": "range_start"}
{"type": "duration", "value": 5, "unit": "day", "relation": "range_end"}
{"type": "frequency", "value": 1, "unit": "per_day"}

Beam 5 confidence signals:
{'text': 'دو الا پنج روز', 'avg_logprob': -0.18998579613187097, 'no_speech_prob': 0.0, 'compression_ratio': 0.8846153846153846}
{'text': 'روزی یک بار', 'avg_logprob': -0.18998579613187097, 'no_speech_prob': 0.0, 'compression_ratio': 0.8846153846153846}

Beam 10 confidence signals:
{'text': 'دو الا پنج روز', 'avg_logprob': -0.18998579613187097, 'no_speech_prob': 0.0, 'compression_ratio': 0.8846153846153846}
{'text': 'روزی یک بار', 'avg_logprob': -0.18998579613187097, 'no_speech_prob': 0.0, 'compression_ratio': 0.8846153846153846}

------------------------------------------------------------------------------------------
File: ney_0927.wav
Category: weight_volume
Result: SAME_WER

Reference: وزن این ماشین سنگین حدود ۳۰ تن است.
Beam 5:    وزن این ماشین سنگین حدود سی تون است.
Beam 10:   وزن این ماشین سنگین حدود سی تون است.

WER Beam 5: 25.0
WER Beam 10: 25.0
WER Delta: 0.0

Expected entities:
{"type": "weight", "value": 30, "unit": "ton", "approximate": true}

Beam 5 confidence signals:
{'text': 'وزن این ماشین سنگین حدود سی تون است.', 'avg_logprob': -0.15307617063323656, 'no_speech_prob': 0.0, 'compression_ratio': 1.032258064516129}

Beam 10 confidence signals:
{'text': 'وزن این ماشین سنگین حدود سی تون است.', 'avg_logprob': -0.15307617063323656, 'no_speech_prob': 0.0, 'compression_ratio': 1.032258064516129}

------------------------------------------------------------------------------------------
File: ney_0500.wav
Category: time_date, percentage
Result: SAME_WER

Reference: ۹۹ درصد پرونده‌‌ها در سال اول حل می‌شوند.
Beam 5:    99 درصد پرونده ها در سال اول حل می شوند.
Beam 10:   99 درصد پرونده ها در سال اول حل می شوند.

WER Beam 5: 0.0
WER Beam 10: 0.0
WER Delta: 0.0

Expected entities:
{"type": "percentage", "value": 99, "unit": "%"}
{"type": "ordinal", "value": 1, "unit": "year"}

Beam 5 confidence signals:
{'text': '99 درصد پرونده ها در سال اول حل می شوند.', 'avg_logprob': -0.13413783322487557, 'no_speech_prob': 0.0, 'compression_ratio': 1.0149253731343284}

Beam 10 confidence signals:
{'text': '99 درصد پرونده ها در سال اول حل می شوند.', 'avg_logprob': -0.13413783322487557, 'no_speech_prob': 0.0, 'compression_ratio': 1.0149253731343284}

------------------------------------------------------------------------------------------
File: ney_0213.wav
Category: time_date
Result: SAME_WER

Reference: این دیدار ساعت ۱۸ در ورزشگاه آزادی برگزار می‌شود.
Beam 5:    این دیدار ساعت 18 در ورزشگاه آزادی برگزار می شود.
Beam 10:   این دیدار ساعت 18 در ورزشگاه آزادی برگزار می شود.

WER Beam 5: 0.0
WER Beam 10: 0.0
WER Delta: 0.0

Expected entities:
{"type": "time", "value": "18:00", "unit": null}

Beam 5 confidence signals:
{'text': 'این دیدار ساعت 18 در ورزشگاه آزادی برگزار می شود.', 'avg_logprob': -0.09352021817775334, 'no_speech_prob': 0.0, 'compression_ratio': 1.075}

Beam 10 confidence signals:
{'text': 'این دیدار ساعت 18 در ورزشگاه آزادی برگزار می شود.', 'avg_logprob': -0.09352021817775334, 'no_speech_prob': 0.0, 'compression_ratio': 1.075}

------------------------------------------------------------------------------------------
File: ney_1406.wav
Category: general_numeric
Result: SAME_WER

Reference: خیلی از دانشگاه‌‌ها نمره ۶ ٫ ۵ یا ۷ میخواد، دپارتمان‌ها متفاوته.
Beam 5:    خیلی از دانشگاه ها نمره 6, 5 یا 7 میخواد. دپارتمان ها متفاوته.
Beam 10:   خیلی از دانشگاه ها نمره 6, 5 یا 7 میخواد. دپارتمان ها متفاوته.

WER Beam 5: 0.0
WER Beam 10: 0.0
WER Delta: 0.0

Expected entities:
{"type": "score", "value": 6.5, "unit": null, "relation": "alternative"}
{"type": "score", "value": 7, "unit": null, "relation": "alternative"}

Beam 5 confidence signals:
{'text': 'خیلی از دانشگاه ها نمره 6, 5 یا 7 میخواد.', 'avg_logprob': -0.1340277738041348, 'no_speech_prob': 0.0, 'compression_ratio': 1.1521739130434783}
{'text': 'دپارتمان ها متفاوته.', 'avg_logprob': -0.1340277738041348, 'no_speech_prob': 0.0, 'compression_ratio': 1.1521739130434783}

Beam 10 confidence signals:
{'text': 'خیلی از دانشگاه ها نمره 6, 5 یا 7 میخواد.', 'avg_logprob': -0.1340277738041348, 'no_speech_prob': 0.0, 'compression_ratio': 1.1521739130434783}
{'text': 'دپارتمان ها متفاوته.', 'avg_logprob': -0.1340277738041348, 'no_speech_prob': 0.0, 'compression_ratio': 1.1521739130434783}

------------------------------------------------------------------------------------------
File: ney_1305.wav
Category: time_date
Result: SAME_WER

Reference: کمتر از ۲۰ روز دیگه ماه رمضونه.
Beam 5:    کمتر از بیس روز دیگه ماه رمزونه
Beam 10:   کمتر از بیس روز دیگه ماه رمزونه

WER Beam 5: 28.57
WER Beam 10: 28.57
WER Delta: 0.0

Expected entities:
{"type": "duration", "value": 20, "unit": "day", "relation": "less_than"}

Beam 5 confidence signals:
{'text': 'کمتر از بیس روز دیگه ماه رمزونه', 'avg_logprob': -0.14047476534660047, 'no_speech_prob': 0.0, 'compression_ratio': 0.9491525423728814}

Beam 10 confidence signals:
{'text': 'کمتر از بیس روز دیگه ماه رمزونه', 'avg_logprob': -0.14047476534660047, 'no_speech_prob': 0.0, 'compression_ratio': 0.9491525423728814}

------------------------------------------------------------------------------------------
File: fleurs_0195.wav
Category: distance_size
Result: SAME_WER

Reference: قسمت شمالی یا دامنه سنتینل دارای مرتفع‌ترین کوه قطب جنوب یعنی وینسون ماسیف است که دارای ارتفاع ۴۸۹۲ متر در کوه وینسون است
Beam 5:    قسمت شمالی یا دامنه سنتینل دارای مرتفع ترین کوه قطب جنوب یعنی وینسون ماسیف است که دارای ارتفاع 4892 متر در کوه وینسون است.
Beam 10:   قسمت شمالی یا دامنه سنتینل دارای مرتفع ترین کوه قطب جنوب یعنی وینسون ماسیف است که دارای ارتفاع 4892 متر در کوه وینسون است.

WER Beam 5: 0.0
WER Beam 10: 0.0
WER Delta: 0.0

Expected entities:
{"type": "distance", "value": 4892, "unit": "meter"}

Beam 5 confidence signals:
{'text': 'قسمت شمالی یا دامنه سنتینل دارای مرتفع ترین کوه قطب جنوب یعنی وینسون ماسیف است که دارای ارتفاع 4892 متر در کوه وینسون است.', 'avg_logprob': -0.04420230091598473, 'no_speech_prob': 0.0, 'compression_ratio': 1.542857142857143}

Beam 10 confidence signals:
{'text': 'قسمت شمالی یا دامنه سنتینل دارای مرتفع ترین کوه قطب جنوب یعنی وینسون ماسیف است که دارای ارتفاع 4892 متر در کوه وینسون است.', 'avg_logprob': -0.04420230091598473, 'no_speech_prob': 0.0, 'compression_ratio': 1.542857142857143}

------------------------------------------------------------------------------------------
File: ney_1161.wav
Category: general_numeric
Result: SAME_WER

Reference: مثلا ۸ گیگ من فضا داشتم می‌زد ۴ مگ خالی از ۶ مگ
Beam 5:    مثلا هشت کیک من فضا داشتم میزد چار مک خالی از شش مک
Beam 10:   مثلا هشت کیک من فضا داشتم میزد چار مک خالی از شش مک

WER Beam 5: 57.14
WER Beam 10: 57.14
WER Delta: 0.0

Expected entities:
{"type": "data_size", "value": 8, "unit": "gig"}
{"type": "data_size", "value": 4, "unit": "meg"}
{"type": "data_size", "value": 6, "unit": "meg"}

Beam 5 confidence signals:
{'text': 'مثلا هشت کیک من فضا داشتم میزد چار مک خالی از شش مک', 'avg_logprob': -0.19696969696969696, 'no_speech_prob': 0.0, 'compression_ratio': 1.1688311688311688}

Beam 10 confidence signals:
{'text': 'مثلا هشت کیک من فضا داشتم میزد چار مک خالی از شش مک', 'avg_logprob': -0.19696969696969696, 'no_speech_prob': 0.0, 'compression_ratio': 1.1688311688311688}

------------------------------------------------------------------------------------------
File: ney_0879.wav
Category: general_numeric
Result: SAME_WER

Reference: قاره آسیا برای جام‌جهانی ۲۰۲۲ قطر، ۴ و نیم سهمیه دارد.
Beam 5:    غاره آسیا برای جامعه جمانی 2022 قطر 4.5 سحمیه دارد.
Beam 10:   غاره آسیا برای جامعه جمانی 2022 قطر 4.5 سحمیه دارد.

WER Beam 5: 50.0
WER Beam 10: 50.0
WER Delta: 0.0

Expected entities:
{"type": "year", "value": 2022, "unit": null}
{"type": "quantity", "value": 4.5, "unit": "slot"}

Beam 5 confidence signals:
{'text': 'غاره آسیا برای جامعه جمانی 2022 قطر 4.5 سحمیه دارد.', 'avg_logprob': -0.17087053401129587, 'no_speech_prob': 0.0, 'compression_ratio': 1.0119047619047619}

Beam 10 confidence signals:
{'text': 'غاره آسیا برای جامعه جمانی 2022 قطر 4.5 سحمیه دارد.', 'avg_logprob': -0.17087053401129587, 'no_speech_prob': 0.0, 'compression_ratio': 1.0119047619047619}

SUMMARY: numeric
{'SAME_WER': 15, 'identical_raw_output': 15, 'IMPROVED': 2, 'REGRESSED': 1}

```