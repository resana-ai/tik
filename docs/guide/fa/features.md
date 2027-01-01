# تیک · امکانات

[معرفی](index.md) · **امکانات** · [دستیار و عامل‌ها](agents.md) · [رابط‌ها](interfaces.md) · [راه‌اندازی](deployment.md) · [English](../en/features.md)

برای یک موقعیت بستهٔ استعلام انتخاب کنید. اطلاعیهٔ متقاضی و اطلاعات درخواستی را بخوانید. وضعیت رضایت را بسنجید و درخواست را تا گزارش و رسیدگی به اعتراض پیگیری کنید.

<p align="center"><img src="../figures/features.svg" alt="آغاز کار و راهنماها" width="496"></p>

| راهنما | پیش از شروع |
| --- | --- |
| [ساخت بستهٔ استعلام](features.md#topic-check-packages) | عضو مجاز تیم استخدام از فضای سازمان به بخش بسته‌ها می‌رود. |
| [پیش‌فرض‌های استعلام تیم را تعیین کنید](features.md#topic-employer-settings) | مدیر سازمان در بخش کارفرما، تنظیمات را باز می‌کند. پیش از تغییر پیش‌فرض درخواست‌ها، نام سازمان و مصرف ماه جاری را بررسی کنید. |
| [درخواست استعلام با رضایت](features.md#topic-create-request) | مسئول استخدام در فضای سازمان موردنظر از درخواست‌های استعلام، درخواست جدید را باز می‌کند. |
| [پیگیری درخواست](features.md#topic-track-request) | درخواست‌دهنده در فهرست استعلام‌ها با عنوان شغل یا کد استخدام جست‌وجو می‌کند. |
| [خواندن گزارش استعلام](features.md#topic-read-report) | کاربر دارای دسترسی از صفحهٔ درخواست دارای نتیجه، گزارش را باز می‌کند. |
| [فرصت توضیح به کاندید](features.md#topic-candidate-notice) | اگر نتیجه‌ای به توضیح نیاز دارد، مسئول استخدام در صفحهٔ درخواست بخش اطلاع به کاندید را باز می‌کند. |
| [اعتراض به نتیجه](features.md#topic-dispute-finding) | کاندید در درخواست‌های من، درخواست کارفرمایی را که نتیجه‌اش را قبول ندارد باز می‌کند. |
| [پس گرفتن رضایت](features.md#topic-manage-consent) | فردی که رضایت داده، از درخواست‌های من به بخش رضایت‌ها می‌رود. |
| [محدودهٔ نمایش گواهی](features.md#topic-wallet-privacy) | صاحب گواهی در کیف من، گواهی موردنظر را انتخاب می‌کند. |
| [اشتراک‌گذاری گزینشی](features.md#topic-selective-sharing) | دارندهٔ گواهی پس از ورود، از کیف من به اشتراک‌ها و سپس اشتراک جدید می‌رود. |
| [بررسی اصالت گواهی](features.md#topic-verify-credential) | گیرنده وارد صفحهٔ عمومی بررسی گواهی می‌شود یا لینک تأیید دریافتی را باز می‌کند. |
| [بررسی فایل و دریافت رسید](features.md#topic-credential-file) | گیرندهٔ مجاز به بررسی فایل، در صفحهٔ تأیید بخش بررسی فایل مدرک را باز می‌کند. |

![تیک](../../images/workspace.png)

تیک درخواست، رضایت فرد و شواهد موجود را ثبت می‌کند. استعلام واقعی به منبع متصل نیاز دارد. از نتیجهٔ در انتظار نمی‌توان چیزی را استنباط کرد.

<a id="topic-check-packages"></a>

## ساخت بستهٔ استعلام

<p align="center"><img src="../figures/guide-check-packages.svg" alt="ساخت بستهٔ استعلام" width="496"></p>

عضو مجاز تیم استخدام از فضای سازمان به بخش بسته‌ها می‌رود.

### مراحل انجام

1. نام فارسی و انگلیسی بسته را بنویسید.
2. استعلام‌های لازم برای این گروه شغلی را انتخاب کنید.
3. برای بررسی معرف‌ها، حداقل تعداد و الزام حضور مدیر را مشخص کنید.

### نمونهٔ عملی

سارا برای سرپرست شیفت به دو معرف نیاز دارد که یکی از آن‌ها مدیر قبلی باشد. شرط معرفی را در دو بستهٔ ذخیره‌شده کنار هم می‌گذارد.

بسته‌ای را انتخاب کنید که هم دو پاسخ و هم پاسخ مدیر را الزامی کند. شرط دو پاسخ به‌تنهایی تضمین نمی‌کند یکی از پاسخ‌ها از مدیر باشد.

### بررسی نتیجه

بستهٔ ذخیره‌شده را می‌توانید در درخواست‌های بعدی انتخاب کنید. بستهٔ قدیمی را پس از آماده شدن جایگزین بایگانی کنید.

> **نکتهٔ کاربردی**
>
> اگر درخواست‌ها نوع معرف را اشتباه نشان می‌دهند، پیش از استفادهٔ دوباره از بسته، شرط مدیر بودن و حداقل تعداد معرف‌ها را بررسی کنید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/packages`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fpackages)
- [`GET /v1/packages/{package_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fpackages%2F%7Bpackage_id%7D)
- [`tik.list_verification_packages`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.list_verification_packages)
- [`tik.get_verification_package`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.get_verification_package)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/check-packages) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-employer-settings"></a>

## پیش‌فرض‌های استعلام تیم را تعیین کنید

<p align="center"><img src="../figures/guide-employer-settings.svg" alt="پیش‌فرض‌های استعلام تیم را تعیین کنید" width="496"></p>

مدیر سازمان در بخش کارفرما، تنظیمات را باز می‌کند. پیش از تغییر پیش‌فرض درخواست‌ها، نام سازمان و مصرف ماه جاری را بررسی کنید.

### مراحل انجام

1. بستهٔ پیش‌فرض و افرادی را که می‌توانند گزارش‌ها را باز کنند انتخاب کنید.
2. مدت نگهداری پاسخ معرف‌ها را بین ۱ تا ۱۲ ماه بگذارید.
3. مهلت پاسخ متقاضی ۵ تا ۳۰ روز کاری و اعتبار دعوت‌نامه ۱ تا ۷ روز است.
4. دست‌کم یک راه ارسال دعوت را برگزینید.

### نمونهٔ عملی

تیم معمولاً از بستهٔ مهندسی استفاده می‌کند. مدیر برای دسترسی به گزارش‌ها «درخواست‌کننده و مدیران» را انتخاب کرده و پیش از ذخیره کانال ایمیل را بررسی می‌کند.

تنظیمات را دوباره باز کنید و دو مهلت را مقایسه کنید. اعتبار هفت‌روزهٔ دعوت‌نامه با هفت روز کاری فرصت پاسخ متفاوت است. برای این بررسی به ارسال درخواست نیازی نیست.

### بررسی نتیجه

پس از ذخیره، تنظیمات را دوباره باز کنید. پیش از دعوت متقاضی، بستهٔ یک درخواست تازه را بررسی کنید. اگر همکار دیگری تنظیمات را تغییر داده، نسخهٔ تازه را بگیرید و تفاوت‌ها را پیش از ذخیره مرور کنید.

> **نکتهٔ کاربردی**
>
> برای تغییر تنظیمات با API نسخهٔ فعلی را در سربرگ If-Match بفرستید. پیش از تغییر دسترسی به گزارش‌ها یک بار دیگر تنظیمات را بخوانید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/org/usage`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Forg%2Fusage)
- [`GET /v1/org/settings`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Forg%2Fsettings)
- [`PATCH /v1/org/settings`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=patch+%2Fv1%2Forg%2Fsettings)
- [`tik.get_company_settings`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.get_company_settings)
- [`tik.update_company_settings`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=critical+tik.update_company_settings)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/employer-settings) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-create-request"></a>

## درخواست استعلام با رضایت

<p align="center"><img src="../figures/guide-create-request.svg" alt="درخواست استعلام با رضایت" width="496"></p>

مسئول استخدام در فضای سازمان موردنظر از درخواست‌های استعلام، درخواست جدید را باز می‌کند.

### مراحل انجام

1. نام کاندید و شمارهٔ همراه یا ایمیل را بنویسید.
2. عنوان شغل، هدف و زبان دعوت را مشخص کنید و اگر لازم بود کد استخدام را وارد کنید.
3. بسته یا موارد دلخواه را پیش از ارسال مرور کنید.

### نمونهٔ عملی

تیم تدارکات می‌خواهد سابقهٔ کار سرپرست انبار را بررسی کند. رویا همان استعلام را انتخاب می‌کند، شناسهٔ استخدام WH-18 را می‌نویسد و دعوت‌نامه را می‌خواند.

در درخواست تازه باید WH-18 و همان استعلام دیده شوند. تا وقتی داوطلب دربارهٔ رضایت تصمیم نگرفته، استعلام را در انتظار بگذارید.

### بررسی نتیجه

کاندید برای هر استعلام جداگانه تصمیم می‌گیرد. رد یک مورد بر انتخاب‌های دیگر اثری ندارد. استعلام واقعی به منبع فعال نیاز دارد و هزینه هنگام شروع آن محاسبه می‌شود.

> **نکتهٔ کاربردی**
>
> اگر یک استعلام شروع نشده، وضعیت رضایت را برای همان مورد باز کنید. پاسخ به استعلامی دیگر شامل این مورد نمی‌شود.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/verification-requests`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fverification-requests)
- [`GET /v1/verification-requests/{request_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D)
- [`tik.request_verification`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=outward+tik.request_verification)
- [`tik.get_verification_request`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.get_verification_request)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/create-request) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-track-request"></a>

## پیگیری درخواست

<p align="center"><img src="../figures/guide-track-request.svg" alt="پیگیری درخواست" width="496"></p>

درخواست‌دهنده در فهرست استعلام‌ها با عنوان شغل یا کد استخدام جست‌وجو می‌کند.

### مراحل انجام

1. وضعیت را فیلتر و درخواست درست را باز کنید.
2. روند زمانی و نتیجهٔ هر مورد را ببینید.
3. فقط اگر هنوز منتظر پاسخ هستید یادآوری بفرستید.

### نمونهٔ عملی

دو تیم سرپرست پشتیبانی استخدام می‌کنند. ندا درخواست SUP-42 را باز می‌کند و زمان آخرین یادآوری را می‌خواند.

اگر پاسخ پس از یادآوری رسیده، پیش از فرستادن پیام دیگری ببینید کدام استعلام مانده است. درخواست SUP-24 را تغییر ندهید.

### بررسی نتیجه

با لغو درخواست، استعلام‌هایی که شروع نشده‌اند اجرا نمی‌شوند. موارد در حال اجرا پایان می‌یابند و هزینه‌شان باقی می‌ماند. نتایج آزمایشی برچسب دارند.

> **نکتهٔ کاربردی**
>
> اگر چند موقعیت هم‌نام دارید، با شناسهٔ استخدام جست‌وجو کنید و پیش از ارسال یادآوری، آخرین رویدادهای درخواست را ببینید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/verification-requests/{request_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D)
- [`GET /v1/verification-requests/{request_id}/timeline`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D%2Ftimeline)
- [`tik.list_verification_requests`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.list_verification_requests)
- [`tik.get_verification_timeline`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.get_verification_timeline)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/track-request) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-read-report"></a>

## خواندن گزارش استعلام

<p align="center"><img src="../figures/guide-read-report.svg" alt="خواندن گزارش استعلام" width="496"></p>

کاربر دارای دسترسی از صفحهٔ درخواست دارای نتیجه، گزارش را باز می‌کند.

### مراحل انجام

1. ابتدا وضعیت موقت یا نهایی را ببینید.
2. گفته‌های کاندید را با نتیجه‌ها مقایسه کنید، منبع و روش بررسی را بخوانید و توضیحات کاندید را ببینید.
3. اگر اجازه دارید، با چاپ یک نسخه نگه دارید.

### نمونهٔ عملی

آرش گزارش ناقص روز دوشنبه را دارد. چهارشنبه پس از پاسخ معرف دوم همان درخواست را دوباره باز می‌کند.

دو نسخهٔ گزارش را مقایسه کنید. تنها اگر پاسخ تازه در نسخهٔ بعدی آمده از آن استفاده کنید و استعلام‌های ناتمام را یادداشت کنید.

### بررسی نتیجه

پس از پاسخ یا رسیدگی به اعتراض، آخرین نسخهٔ گزارش را بررسی کنید. تیک شواهد را بدون امتیاز کلی برای کاندید ارائه می‌کند.

> **نکتهٔ کاربردی**
>
> اگر گزارش چاپی با نسخهٔ فضای کاری فرق دارد، پیش از استفاده شمارهٔ نسخه را مقایسه کنید و ببینید آیا گزارش چاپی ناقص بوده است.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/verification-requests/{request_id}/report`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D%2Freport)
- [`GET /v1/verification-requests/{request_id}/report/versions`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D%2Freport%2Fversions)
- [`tik.get_verification_report`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.get_verification_report)
- [`tik.list_report_versions`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.list_report_versions)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/read-report) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-candidate-notice"></a>

## فرصت توضیح به کاندید

<p align="center"><img src="../figures/guide-candidate-notice.svg" alt="فرصت توضیح به کاندید" width="496"></p>

اگر نتیجه‌ای به توضیح نیاز دارد، مسئول استخدام در صفحهٔ درخواست بخش اطلاع به کاندید را باز می‌کند.

### مراحل انجام

1. استعلام‌های مربوط را علامت بزنید، پیام روشنی بنویسید و مهلت پاسخ را به روز تعیین کنید.
2. پس از ارسال، کاندید از درخواست‌های من تا تاریخ نمایش‌داده‌شده پاسخ می‌دهد.

### نمونهٔ عملی

گزارش پایان همکاری را خرداد و درخواست کار آن را تیر نشان می‌دهد. مریم فقط دربارهٔ این تاریخ ابلاغی آماده می‌کند.

تاریخ‌های مورد اختلاف باید در ابلاغ مشخص باشند. اگر داوطلب توضیح داد که تیر دورهٔ اعلام قبلی با حقوق بوده، پیش از تصمیم این توضیح را بررسی کنید.

### بررسی نتیجه

توضیح کاندید در نسخهٔ بعدی گزارش می‌آید. پیش از تصمیم‌گیری آن را بخوانید.

> **نکتهٔ کاربردی**
>
> اگر توضیح داوطلب نامرتبط به‌نظر می‌رسد، موارد انتخاب‌شده در ابلاغ را ببینید و پاسخ را کنار همان موارد بخوانید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/verification-requests/{request_id}/candidate-notices`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D%2Fcandidate-notices)
- [`GET /v1/candidate-notices/{notice_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fcandidate-notices%2F%7Bnotice_id%7D)
- [`POST /v1/candidate-notices/{notice_id}/responses`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fcandidate-notices%2F%7Bnotice_id%7D%2Fresponses)
- [`tik.send_candidate_notice`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=outward+tik.send_candidate_notice)
- [`tik.answer_notice`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=outward+tik.answer_notice)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/candidate-notice) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-dispute-finding"></a>

## اعتراض به نتیجه

<p align="center"><img src="../figures/guide-dispute-finding.svg" alt="اعتراض به نتیجه" width="496"></p>

کاندید در درخواست‌های من، درخواست کارفرمایی را که نتیجه‌اش را قبول ندارد باز می‌کند.

### مراحل انجام

1. نسخهٔ گزارش خود را بخوانید.
2. استعلام موردنظر را انتخاب کنید، مغایرت را توضیح دهید و اگر مدرکی دارید پیوست کنید.
3. سپس اعتراض را ثبت کنید.

### نمونهٔ عملی

در استعلام سابقهٔ یک طراح، قراردادی هشت‌ماهه جا افتاده است. لیلا همان نتیجه را انتخاب و گواهی مربوط به همان هشت ماه را پیوست می‌کند.

شمارهٔ اعتراض را نگه دارید. پرونده را دوباره باز کنید و پیش از افزودن مدرک دیگر، کارفرما و تاریخ‌ها را تطبیق دهید.

### بررسی نتیجه

یک بازبین شواهد را بررسی می‌کند. با پذیرش اصلاح، گزارش جدید به هر دو طرف می‌رسد. پیش از استناد به نسخهٔ قبلی، شمارهٔ نسخه را بررسی کنید.

> **نکتهٔ کاربردی**
>
> اگر تاریخ‌های اشتغال هم‌خوان نیست، کارفرما و بازهٔ دقیق را در همان استعلام مورد اعتراض مشخص کنید. فقط مدرک مربوط به آن بازه را پیوست کنید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/disputes`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fdisputes)
- [`POST /v1/disputes/{dispute_id}/evidence`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fdisputes%2F%7Bdispute_id%7D%2Fevidence)
- [`GET /v1/disputes/{dispute_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fdisputes%2F%7Bdispute_id%7D)
- [`tik.dispute_check`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=outward+tik.dispute_check)
- [`tik.get_dispute`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.get_dispute)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/dispute-finding) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-manage-consent"></a>

## پس گرفتن رضایت

<p align="center"><img src="../figures/guide-manage-consent.svg" alt="پس گرفتن رضایت" width="496"></p>

فردی که رضایت داده، از درخواست‌های من به بخش رضایت‌ها می‌رود.

### مراحل انجام

1. درخواست مربوط را پیدا کنید و پیامدهای لغو را بخوانید.
2. لغو رضایت را بزنید و با رمز یک‌بارمصرف تأیید کنید.

### نمونهٔ عملی

امید پس از انصراف از موقعیت فروش، رضایت‌نامهٔ همان موقعیت را انتخاب می‌کند و مرحلهٔ تأیید دوباره را انجام می‌دهد.

فهرست رضایت‌نامه‌ها را دوباره باز کنید. رضایت فروش باید لغو شده باشد و درخواست جداگانهٔ پشتیبانی وضعیت قبلی خود را حفظ کند.

### بررسی نتیجه

استعلام‌های در حال اجرا متوقف می‌شوند، اشتراک‌های مرتبط پایان می‌یابند و دسترسی کارفرما بسته می‌شود. آنچه قبلاً در اختیار گیرنده قرار گرفته قابل بازپس‌گیری نیست.

> **نکتهٔ کاربردی**
>
> اگر بعد از انتخاب لغو رضایت هنوز دسترسی برقرار است، بررسی کنید آیا مرحلهٔ تأیید با کد را برای همان درخواست کامل کرده‌اید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/step-up/challenges`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fstep-up%2Fchallenges)
- [`POST /v1/step-up/challenges/{challenge_id}/verify`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fstep-up%2Fchallenges%2F%7Bchallenge_id%7D%2Fverify)
- [`DELETE /v1/consents/{consent_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=delete+%2Fv1%2Fconsents%2F%7Bconsent_id%7D)
- [`tik.list_my_consents`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.list_my_consents)
- [`tik.withdraw_my_consent`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=critical+tik.withdraw_my_consent)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/manage-consent) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-wallet-privacy"></a>

## محدودهٔ نمایش گواهی

<p align="center"><img src="../figures/guide-wallet-privacy.svg" alt="محدودهٔ نمایش گواهی" width="496"></p>

صاحب گواهی در کیف من، گواهی موردنظر را انتخاب می‌کند.

### مراحل انجام

1. اطلاعات گواهی، تاریخ صدور و اعتبار را بررسی کنید.
2. دربارهٔ نمایش تیک در پروفایل تصمیم بگیرید.
3. برای دریافت نسخهٔ شخصی، خروجی بخواهید و رمز یک‌بارمصرف را تأیید کنید.

### نمونهٔ عملی

مهسا مدرک دانشگاهی تأییدشده را در کیفش نگه می‌دارد و هنگام بررسی فرصت‌های تازه، نشان تأیید نمایه را خصوصی می‌گذارد.

هر دو نما را ببینید. مدرک باید در کیف بماند. اگر کارفرما عنوان مدرک را لازم دارد، مهسا می‌تواند برای همین مورد اشتراک محدودی بسازد.

### بررسی نتیجه

تیک پروفایل فقط اعتبار گواهی را نشان می‌دهد و جزئیات را نمایش نمی‌دهد. فایل خروجی SD-JWT حاوی اطلاعات شخصی است. آن را محرمانه نگه دارید.

> **نکتهٔ کاربردی**
>
> اگر کسی به جزئیات مشخصی نیاز دارد، نشان تأیید نمایه آن‌ها را نمایش نمی‌دهد. فقط همان مورد درخواستی را از کیف خود به اشتراک بگذارید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/me/credentials`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fme%2Fcredentials)
- [`GET /v1/me/profile-state`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fme%2Fprofile-state)
- [`tik.get_credential`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.get_credential)
- [`tik.get_profile_verification`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.get_profile_verification)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/wallet-privacy) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-selective-sharing"></a>

## اشتراک‌گذاری گزینشی

<p align="center"><img src="../figures/guide-selective-sharing.svg" alt="اشتراک‌گذاری گزینشی" width="496"></p>

دارندهٔ گواهی پس از ورود، از کیف من به اشتراک‌ها و سپس اشتراک جدید می‌رود.

### مراحل انجام

1. گواهی و اطلاعات قابل نمایش را انتخاب کنید.
2. مخاطب را یک سازمان مشخص در رسانا یا هر دارندهٔ لینک تعیین کنید.
3. مهلت اعتبار را تنظیم و همین انتخاب‌ها را با رمز تأیید کنید.

### نمونهٔ عملی

استودیوی طراحی فقط می‌خواهد نوع مدرک آوا را بداند. آوا استودیو را انتخاب می‌کند، فیلدهای لازم را می‌سنجد و مهلت کوتاهی تعیین می‌کند.

پیش از تأیید، گیرنده و انقضا را بخوانید. اگر آژانس هم‌نام انتخاب شده است، اشتراک را لغو و استودیو را انتخاب کنید.

### بررسی نتیجه

لینک و کد QR اعتبار یکسان دارند. لغو اشتراک هر دو را از کار می‌اندازد. برای تغییر گیرنده یا اطلاعات، اشتراک جدیدی بسازید.

> **نکتهٔ کاربردی**
>
> اگر سازمان اشتباهی را انتخاب کرده‌اید، اشتراک را لغو کنید و برای گیرندهٔ درست از نو بسازید. کد QR قبلی همچنان برای همان مخاطب است.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/shares`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fshares)
- [`GET /v1/shares/{share_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fshares%2F%7Bshare_id%7D)
- [`POST /v1/shares/{share_id}/confirm`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fshares%2F%7Bshare_id%7D%2Fconfirm)
- [`tik.share_credential`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=outward+tik.share_credential)
- [`tik.get_share`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=read+tik.get_share)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/selective-sharing) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-verify-credential"></a>

## بررسی اصالت گواهی

<p align="center"><img src="../figures/guide-verify-credential.svg" alt="بررسی اصالت گواهی" width="496"></p>

گیرنده وارد صفحهٔ عمومی بررسی گواهی می‌شود یا لینک تأیید دریافتی را باز می‌کند.

### مراحل انجام

1. گواهی یا ارائهٔ دیجیتال تیک را در کادر بررسی قرار دهید و بررسی را بزنید.
2. نتیجهٔ صادرکننده، امضا، تاریخ‌ها و لغو شدن را جداگانه ببینید.

### نمونهٔ عملی

هماهنگ‌کنندهٔ جذب ارائه‌ای برای تأیید مدرک دریافت می‌کند. نام دانشگاه در نتیجه هست اما رشتهٔ تحصیلی دیده نمی‌شود.

فعلاً فقط دانشگاه تأییدشده را ثبت کنید. اگر شغل به رشتهٔ خاصی نیاز دارد، از دارنده ارائهٔ تازه‌ای بخواهید که رشته را هم در بر بگیرد.

### بررسی نتیجه

فقط اطلاعاتی که صاحب گواهی به اشتراک گذاشته دیده می‌شود. برچسب آزمایشی یعنی داده واقعی نیست. اگر بررسی رد شد، از دارنده نسخهٔ جدید بخواهید.

> **نکتهٔ کاربردی**
>
> اگر نتیجه معتبر است ولی جزئیاتی را نمی‌بینید، از دارنده بخواهید همان مورد را در ارائهٔ تازه بگنجاند.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/credentials/verify`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fcredentials%2Fverify)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/verify-credential) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-credential-file"></a>

## بررسی فایل و دریافت رسید

<p align="center"><img src="../figures/guide-credential-file.svg" alt="بررسی فایل و دریافت رسید" width="496"></p>

گیرندهٔ مجاز به بررسی فایل، در صفحهٔ تأیید بخش بررسی فایل مدرک را باز می‌کند.

### مراحل انجام

1. فایل JSON یا SD-JWT با حداکثر ۶۰ هزار کاراکتر را داخل کادر بکشید.
2. متن را ببینید و برای ارسال به سرور، بررسی را بزنید.
3. پس از نمایش نتیجه رسید را دریافت کنید.

### نمونهٔ عملی

حامد دو فایل خروجی مدرک دارد. نسخهٔ تازه‌تر را در صفحهٔ بررسی بارگذاری می‌کند و «بررسی» را می‌زند.

صادرکننده و نتیجه را با فایل انتخاب‌شده تطبیق دهید. رسید را فقط وقتی بگیرید که نتیجهٔ همان فایل آماده باشد.

### بررسی نتیجه

رسید زمان، صادرکننده، محیط و نتیجهٔ بررسی‌ها را ثبت می‌کند. فایل اصلی را محرمانه نگه دارید و در دستگاه مشترک ورودی را پاک کنید.

> **نکتهٔ کاربردی**
>
> اگر فایل باز شد ولی رسیدی نمی‌بینید، متن بارگذاری‌شده را مرور کنید و «بررسی» را بزنید. پس از نمایش نتیجه، رسید را بگیرید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/me/credentials/{credential_id}/export`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=get+%2Fv1%2Fme%2Fcredentials%2F%7Bcredential_id%7D%2Fexport)
- [`POST /v1/credentials/verify`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=api&item=post+%2Fv1%2Fcredentials%2Fverify)
- [`tik.export_credential`](../../../apps/web/public/reference/index.html?lang=fa&product=tik&section=tools&item=critical+tik.export_credential)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/credential-file) · [همهٔ قابلیت‌ها](features.md)

[معرفی](index.md) · **امکانات** · [دستیار و عامل‌ها](agents.md) · [رابط‌ها](interfaces.md) · [راه‌اندازی](deployment.md)
