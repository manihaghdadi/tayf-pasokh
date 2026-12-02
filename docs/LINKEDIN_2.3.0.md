# پست لینکدین — طیف‌پاسخ ۲٫۳٫۰

## فارسی

نسخهٔ ۲٫۳٫۰ «طیف‌پاسخ» منتشر شد — این بار سراغ همان چیزهایی رفتم که در نسخهٔ قبل
به‌عنوان محدودیت نوشته بودم.

تغییرات نسبت به ۲٫۲٫۰:

📈 **تصحیح خط مبنا داخل خود برنامه**
دیگر لازم نیست رکورد را جای دیگری آماده کنید: تصحیح خط مبنای چندجمله‌ای (درجهٔ ۰ تا ۲،
اختیاری روی جابه‌جایی) و پنجرهٔ کسینوسی ۵٪ به صفحهٔ ورودی رکورد اضافه شد. روی رکورد
آزمایشی با رانش ساختگی، سرعت انتهایی از ۱٫۰۰ به ۰٫۰۰۰۱ رسید.

📦 **نصب‌کنندهٔ ویندوز**
کنار نسخهٔ قابل حمل، حالا یک setup.exe هم هست: نصب در پوشهٔ کاربر، بدون درخواست
دسترسی مدیر، با میان‌بر و حذف‌کنندهٔ استاندارد.

🧪 **تست‌ها از ۷۰ به ۸۲ رسید**
۹ تست تازه برای دیالوگ‌ها و خروجی‌های فایل (AT2، CSV، Excel، گزارش HTML، PNG نمودار)
و ۳ تست برای تصحیح خط مبنا. دیگر هیچ هشدار منسوخ‌شدنی در خروجی تست‌ها نیست.

⏱ **مستندات کارایی**
زمان هر مسیر محاسبه روی رکورد El Centro اندازه‌گیری و در docs/PERFORMANCE.md ثبت شد.

اعداد همان‌جا هم قابل بررسی است: ۹ سنجهٔ اعتبارسنجی خودکار، مقایسه با بستهٔ مستقل
gmspy روی رکورد واقعی El Centro (اختلاف PSA زیر ۰٫۲٪) و تست رگرسیونی که همان باگ
انتگرال سیمپسون نسخهٔ قبل را می‌پاید.

صادقانه: تحلیل هنوز خطی و تک‌مؤلفه است، مقایسه با نرم‌افزار تجاری انجام نشده و
فایل‌ها امضای دیجیتال ندارند. اینها را هم در README نوشته‌ام.

کد و ریلیز: https://github.com/manihaghdadi/tayf-pasokh

#زلزله #مهندسی_عمران #پایتون #تحلیل_دینامیکی #نرم_افزار

---

## English

TayfPasokh 2.3.0 is out — this release closes the gaps I had listed as limitations in 2.2.0.

What changed since 2.2.0:

📈 **Baseline correction built in**
No more pre-processing the record elsewhere: polynomial baseline correction (degree 0–2,
optionally on displacement) and a 5 % cosine taper now live in the record page. On a
synthetic drift case the final velocity drops from 1.00 to 0.0001 m/s.

📦 **Windows installer**
Alongside the portable zip there is now a per-user setup.exe: no administrator prompt,
Start-menu and desktop shortcuts, standard uninstaller.

🧪 **Tests: 70 → 82**
Nine new dialog/export tests (AT2, CSV, Excel, HTML report, chart PNG) and three for the
baseline correction. The suite no longer prints Qt 6.12 deprecation warnings.

⏱ **Performance documented**
Measured timings for every analysis path on the El Centro record, in docs/PERFORMANCE.md.

The numbers are still checkable: nine automatic validation checks, a comparison with the
independent gmspy package on the real El Centro record (PSA difference below 0.2 %), and
the regression test that guards the Simpson-quadrature bug fixed in 2.2.0.

Honestly: the analysis is still linear and single-component, no comparison with commercial
software has been done, and the binaries are unsigned. All of that is stated in the README.

Code and release: https://github.com/manihaghdadi/tayf-pasokh
