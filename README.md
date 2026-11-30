# طیف‌پاسخ — TayfPasokh

نرم‌افزار دسکتاپ ویندوزی برای تحلیل پاسخ خطی سیستم یک‌درجه‌آزادی (SDOF) و محاسبهٔ
طیف‌های پاسخ شتاب، سرعت و جابه‌جایی با روش **Newmark-β (شتاب متوسط)**.
رابط کاربری کاملاً فارسی و راست‌چین است و همهٔ نمودارها و نتایج داخل خود برنامه
نمایش داده می‌شوند.

**نسخه:** ۲٫۱٫۰

## نصب و اجرا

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

این پروژه تحت مجوز [MIT](LICENSE) منتشر شده است — © ۲۰۲۶ mani (manihaghdadi).
استفاده، تغییر و توزیع با حفظ نام پدیدآورنده و متن مجوز آزاد است.
