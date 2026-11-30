# طیف‌پاسخ — TayfPasokh

نرم‌افزار دسکتاپ ویندوزی برای تحلیل پاسخ خطی سیستم یک‌درجه‌آزادی (SDOF) و محاسبهٔ
طیف‌های پاسخ شتاب، سرعت و جابه‌جایی با روش **Newmark-β (شتاب متوسط)**.
رابط کاربری کاملاً فارسی و راست‌چین است و همهٔ نمودارها و نتایج داخل خود برنامه
نمایش داده می‌شوند.

**نسخه:** ۲٫۱٫۰

## دانلود نسخهٔ آمادهٔ اجرا (بدون نیاز به پایتون)

نسخهٔ ویندوز ۶۴بیتی را از صفحهٔ [Releases](https://github.com/manihaghdadi/tayf-pasokh/releases/latest)
دانلود کنید: فایل `tayf-pasokh-2.1.0-win64.zip` را کامل استخراج کرده و `TayfPasokh.exe`
را اجرا کنید (فایل exe باید کنار پوشهٔ `_internal` بماند).

## نصب و اجرا از سورس

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

اجرای مستقیم با فایل رکورد:

```bat
python main.py samples\sample_synthetic.csv
```

## ساخت نسخهٔ اجرایی (EXE)

```bat
build_exe.bat
```

## مستندات

راهنمای کامل فارسی: [README_FA.md](README_FA.md)

> دادهٔ نمونهٔ موجود در `samples/` مصنوعی است و رکورد واقعی زلزله نیست.

## مجوز

این پروژه تحت مجوز [MIT](LICENSE) منتشر شده است — © ۲۰۲۶ مانی حقدادی (Mani Haghdadi).
استفاده، تغییر و توزیع با حفظ نام پدیدآورنده و متن مجوز آزاد است.
