# متن پیشنهادی پست لینکدین — انتشار ۲٫۲٫۰

## نسخهٔ فارسی

> نسخهٔ ۲٫۲٫۰ «طیف‌پاسخ» منتشر شد — این بار قبل از هر چیز، اعداد را با یک مرجع
> بیرونی سنجیدم.
>
> طیف‌پاسخ یک نرم‌افزار دسکتاپ برای تحلیل طیف پاسخ زلزله است: پاسخ خطی سیستم
> یک‌درجه‌آزادی با حل دقیق Nigam–Jennings، بار هارمونیک، دوهامل، پاسخ زمانی،
> طیف فوریه و سه‌گانه، طیف طرح سه‌شاخه و میانگین چند رکورد.
>
> در این نسخه:
> ✅ ۹ سنجهٔ اعتبارسنجی خودکار با مرجع مستقل (حل بسته، حد مجانبی، پارسوال،
> انتگرال‌گیر دیگر) — همه در محدودهٔ تلورانس
> ✅ مقایسه با بستهٔ متن‌باز gmspy روی رکورد واقعی El Centro 1940:
> بیشینهٔ اختلاف طیف PSA فقط ۰٫۱۹٪
> ✅ رفع یک باگ واقعی در انتگرال سیمپسون صفحهٔ دوهامل که تا ۵۰٪ بیش‌برآورد
> می‌داد
> ✅ رکورد واقعی El Centro به نمونه‌های برنامه اضافه شد
> ✅ نمودارها فارسی شدند و رابط کاربری کامل بازطراحی شد
> ✅ تست‌ها از ۵۱ به ۷۰ رسید و روی GitHub Actions اجرا می‌شوند
>
> کد، گزارش اعتبارسنجی و نسخهٔ اجرایی در گیت‌هاب:
> https://github.com/manihaghdadi/tayf-pasokh
>
> #مهندسی_عمران #زلزله #تحلیل_دینامیکی #پایتون #نرم_افزار

## English version (shorter)

> Released v2.2.0 of Tayf-Pasokh, a desktop response-spectrum studio for
> linear SDOF earthquake analysis:
>
> ✅ 9 automated accuracy checks, each against an independent reference
> ✅ Cross-checked against the open-source `gmspy` package on the real
> El Centro 1940 record — max PSA difference 0.19%
> ✅ Fixed a Simpson-integration bug in the Duhamel page that overestimated
> peaks by up to 50%
> ✅ Persian chart labels, redesigned UI, real-record sample
> ✅ 70 tests (from 51) running on GitHub Actions
>
> Code and validation report: https://github.com/manihaghdadi/tayf-pasokh
>
> #StructuralEngineering #EarthquakeEngineering #Python #OpenSource
