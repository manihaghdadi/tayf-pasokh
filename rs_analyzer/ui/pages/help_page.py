"""Help page: method, definitions, limitations and validation."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ...core.validation import run_validation, summarize
from ._common import card, card_body, fill_table, hint, table

HELP_HTML = """
<html dir="rtl"><head><style>
body { font-family: Tahoma, "Segoe UI", sans-serif; color:#243447; font-size:13px; line-height:1.95; }
h2 { color:#0e7490; font-size:16px; margin:22px 0 6px; border-right:4px solid #0e7490; padding-right:9px; }
h3 { color:#12263f; font-size:14px; margin:16px 0 4px; }
p, li { font-size:13px; }
code { font-family: Consolas, monospace; background:#eef4f9; padding:1px 5px; border-radius:4px; }
.note { background:#fff8e6; border:1px solid #f0d9a8; border-radius:9px; padding:10px 14px; }
.ok { background:#eaf7ee; border:1px solid #bfe3c9; border-radius:9px; padding:10px 14px; }
table { border-collapse:collapse; margin-top:8px; }
td, th { border:1px solid #dfe7ef; padding:6px 12px; font-size:12.5px; }
th { background:#f2f6fa; }
</style></head><body>

<h2>۱. روش محاسبه</h2>
<p>برای هر دوره تناوب، پاسخ یک نوسانگر خطی یک‌درجه‌آزادی (جرم واحد) با معادله حرکت زیر
محاسبه می‌شود:</p>
<p><code>ü + 2ζω u̇ + ω² u = −a<sub>g</sub>(t)</code></p>
<p>که در آن <code>ω = 2π/T</code>، <code>ζ</code> نسبت میرایی و <code>a<sub>g</sub></code>
شتاب زمین است. رکورد بین نمونه‌ها <b>خطی</b> فرض می‌شود و معادله روی هر بازه با
<b>حل دقیق Nigam–Jennings</b> انتگرال‌گیری می‌شود؛ بنابراین نتیجه به گام زمانی رکورد
وابسته نیست. برای اینکه بیشینهٔ پاسخ بین نمونه‌ها گم نشود، هر دوره روی شبکه‌ای با
<b>حداقل ۶۴ نقطه در هر دوره</b> ارزیابی می‌شود (درون‌یابی خطی یک رکورد خطی‌شده همان
تابع را بازتولید می‌کند و فقط نقطهٔ ارزیابی اضافه می‌کند). روش <b>Newmark-β</b> با شتاب
متوسط (<code>β = 0.25</code>، <code>γ = 0.5</code>) به‌عنوان انتگرال‌گیر مستقل و برای
صفحهٔ «کاوش سیستم» نگه داشته شده است.</p>

<h2>۲. تعریف طیف‌ها</h2>
<table>
<tr><th>کمیت</th><th>رابطه</th><th>واحد</th></tr>
<tr><td>جابه‌جایی طیفی Sd</td><td>بیشینه |u(t)|</td><td>متر</td></tr>
<tr><td>سرعت شبه‌طیفی PSV</td><td>ω · Sd</td><td>متر بر ثانیه</td></tr>
<tr><td>شتاب شبه‌طیفی PSA</td><td>ω² · Sd</td><td>متر بر مجذور ثانیه و g</td></tr>
</table>
<p>PSA و PSV مقادیر <b>شبه‌طیفی</b> هستند و با بیشینه شتاب/سرعت مطلق سازه یکی نیستند.
در جدول نتایج، دو ستون «بیشینه سرعت نسبی» و «بیشینه شتاب مطلق» مستقیماً از تاریخچه
زمانی استخراج می‌شوند تا این تفاوت قابل بررسی باشد.</p>

<h2>۳. واحدها</h2>
<p>شتاب ورودی بر حسب <b>g</b> (شتاب گرانش استاندارد ۹٫۸۰۶۶۵ m/s²)، زمان بر حسب ثانیه،
جابه‌جایی بر حسب متر، سرعت بر حسب متر بر ثانیه و شتاب بر حسب متر بر مجذور ثانیه.
تبدیل واحد در هسته محاسباتی و تنها یک بار انجام می‌شود.</p>

<h2>۴. شرایط اولیه و میرایی</h2>
<p>سیستم از حالت سکون (<code>u₀ = v₀ = 0</code>) شروع می‌شود و شتاب اولیه از معادله حرکت
محاسبه می‌گردد. میرایی به‌صورت نسبت میرایی ویسکوز وارد می‌شود؛ می‌توانید چند مقدار را
هم‌زمان (مثلاً ۲، ۵ و ۱۰ درصد) تحلیل کنید و طیف‌ها را روی هم مقایسه کنید.</p>

<h2>۵. دقت و محدوده اعتبار</h2>
<ul>
<li>دقت حل به گام زمانی رکورد وابسته نیست، اما <b>محتوای</b> حرکت زمین بالاتر از
فرکانس نایکوئیست (<code>f > 1/(2dt)</code>) در رکورد وجود ندارد. برای
<code>T < 4dt</code> نرم‌افزار هشدار می‌دهد، چون در آن محدوده بیشینهٔ پاسخ به
درون‌یابی بین نمونه‌ها وابسته می‌شود.</li>
<li>روش Newmark با شتاب متوسط برای سیستم خطی ناپایدار نمی‌شود، اما دقت آن با بزرگ شدن
نسبت dt/T کاهش می‌یابد؛ به همین دلیل فقط برای مقایسه و صفحهٔ کاوش استفاده می‌شود.</li>
<li>تعداد نقاط طیف روی زمان محاسبه اثر می‌گذارد؛ هر نقطه یک پاسخ کامل روی شبکهٔ
۶۴‌نقطه‌ای در هر دوره است.</li>
</ul>

<h2>۶. محدودیت‌های صریح نسخه فعلی</h2>
<div class="note">
<ul>
<li>طیف پاسخ این صفحه برای سیستم <b>خطی</b> است. رفتار غیرخطی فقط در صفحهٔ
<b>«تحلیل غیرخطی»</b> و به‌صورت نوسانگر یک‌درجه‌آزادی دوخطی (با هیسترزیس و
سخت‌شدگی سینماتیک) مدل شده است؛ سازهٔ چنددرجه‌آزادی غیرخطی در برنامه نیست.</li>
<li><b>PGV و PGD رکورد خطی‌شده را دقیق انتگرال می‌گیرند</b> (سرعت با ذوزنقه که برای
تکه‌خطی دقیق است و جابه‌جایی با جملهٔ اصلاح
<code>dt²(a_i − a_i+1)/12</code>)؛ پس خطای گسسته‌سازی خودشان را ندارند. رکورد دارای
دریفت اما همچنان دریفت دارد: در صفحهٔ «ورودی و ابزار رکورد» هم <b>تصحیح خط مبنای
چندجمله‌ای</b> (درجهٔ ۰–۲ و اختیاری روی جابه‌جایی) و هم <b>تصحیح تکرارشونده به‌سبک
PEER</b> (چند گذر چندجمله‌ای + بالاگذر صفر فاز) هست. فیلتر دو پیاده‌سازی صفر فاز دارد:
دامنهٔ باترورث (به توان ۲، <code>|H|²</code>) در حوزه فرکانس و فیلتر زمانی
<code>filtfilt</code>؛ هر دو هم‌ارزند (بهرهٔ ۰٫۵ در فرکانس گوشه و شیب یکسان) و لبهٔ خود
رکورد را حذف نمی‌کنند. فرکانس‌های پایین و بالا در هر دو مسیر <b>نقطهٔ نیم‌دامنه
(−۶ dB)</b> فیلتر اعمال‌شده‌اند، نه نقطهٔ نیم‌توان؛ همین قرارداد <code>filtfilt</code>
است. نقطهٔ −۳ dB پاسخ نهایی در مرتبهٔ ۴ حدود ۰٫۹۰ برابر گوشهٔ پایین‌گذر و ۱٫۱۲ برابر
گوشهٔ بالاگذر است (مرتبهٔ ۲: ۰٫۸۰ و ۱٫۲۵).</li>
<li>سازهٔ <b>چنددرجهٔ آزادی</b> در صفحهٔ «سازهٔ چنددرجهٔ آزادی» به‌صورت ساختمان برشی
(یک درجهٔ آزادی افقی در هر طبقه) تحلیل می‌شود: مودها، تاریخچهٔ زمانی نیومارک با
میرایی مودال، و ترکیب SRSS/CQC. اثر محوری، پیچش، دیافراگم انعطاف‌پذیر و رفتار
غیرخطی طبقات در آن نیست.</li>
<li>فایل اجرایی و نصب‌کننده <b>امضای دیجیتال</b> ندارند؛ ویندوز ممکن است هشدار
SmartScreen نشان دهد.</li>
<li><b>مقایسه با نرم‌افزار تجاری SeismoSignal انجام نشده است</b> (در دسترس نبود).
در عوض دو مرجع مستقل به‌کار رفته: بستهٔ <code>gmspy</code> (بیشینهٔ اختلاف PSA
۰٫۱۹٪) و <b>OpenSees</b>، نرم‌افزار صنعتی متن‌باز: با همان انتگرال‌گیر Newmark
اختلاف کمتر از ۰٫۰۰۵٪ است (فایل <code>docs/OPENSEES_CROSSCHECK.md</code>).</li>
<li>ضرایب استاندارد ۲۸۰۰ (ویرایش پنجم) در فایل
<code>rs_analyzer/data/iran_2800_coefficients.json</code> ذخیره شده‌اند و از متن
آیین‌نامه استخراج شده‌اند و با مختصات ستون‌های PDF تأیید شده‌اند؛ فهرست «نیازمند
بازبینی» خالی است.</li>
<li>ترکیب دو مؤلفهٔ افقی با <b>SRSS</b> و <b>قاعدهٔ ۱۰۰/۳۰</b> در تب «ترکیب مؤلفه‌ها»
هست، اما اثر پیچش، مؤلفهٔ قائم و تحلیل چندمؤلفه‌ای سازه لحاظ نشده است.</li>
<li>داده نمونه داخل برنامه <b>مصنوعی</b> است و صرفاً برای آزمون نرم‌افزار ساخته شده؛
رکورد واقعی زلزله نیست.</li>
<li>این نرم‌افزار آموزشی است و جایگزین تحلیل و طراحی لرزه‌ای آیین‌نامه‌ای نمی‌شود.</li>
</ul>
</div>

<h2>۷. اعتبارسنجی محاسبات</h2>
<div class="ok">
<p>هسته محاسباتی در برابر مراجع <b>مستقل</b> بررسی می‌شود، نه در برابر خودش:
حل بستهٔ ارتعاش آزاد و پاسخ هارمونیک، حدهای مجانبی پلهٔ شتاب
(<code>PSA → PGA</code> و <code>PSA → 2PGA</code>)، قضیهٔ پارسوال، حل دقیق
پله‌به‌پله در برابر انتگرال دوهامل، نقاط لنگر طیف طرح، و یک انتگرال‌گیر
مستقل Newmark-β و Runge–Kutta.</p>
<p>دکمهٔ «اجرای اعتبارسنجی» در بالای همین صفحه، ۱۸ سنجه را اجرا می‌کند و خطای
هرکدام را در برابر تلورانس نشان می‌دهد (کمتر از یک ثانیه). چهار سنجهٔ تازه
مربوط به طیف طرح ۲۸۰۰ (نقاط لنگر و شاخهٔ TL)، توازن انرژی حل غیرخطی، حد
ارتجاعی آن و انرژی هیسترزیس یک چرخهٔ پایدار است. گزارش کامل و بازتولیدپذیر در
<code>docs/VALIDATION.md</code> است.</p>
<p>روی رکورد واقعی <b>El Centro 1940 (N-S)</b>، طیف این برنامه با بستهٔ مستقل
<code>gmspy</code> مقایسه شده است: بیشینهٔ اختلاف PSA ۰٫۱۹٪ (میانه ۰٫۰۱۵٪).</p>
<p>اجرای آزمون‌ها: <code>python -m unittest discover -s tests -v</code></p>
</div>

<h2>۸. طیف طرح استاندارد ۲۸۰۰ (ویرایش پنجم)</h2>
<p>طیف طرح این برنامه مطابق بندهای ۲-۳ تا ۲-۵ ویرایش پنجم ساخته می‌شود:</p>
<table>
<tr><th>گام</th><th>رابطه</th></tr>
<tr><td>شتاب روی ساختگاه</td><td><code>S<sub>MS</sub> = F<sub>s</sub>·S<sub>s</sub></code> و
<code>S<sub>M1</sub> = F<sub>1</sub>·S<sub>1</sub></code></td></tr>
<tr><td>طیف طرح</td><td><code>S<sub>DS</sub> = ۲/۳·S<sub>MS</sub>·I<sub>e</sub></code> و
<code>S<sub>D1</sub> = ۲/۳·S<sub>M1</sub>·I<sub>e</sub></code></td></tr>
<tr><td>شاخه‌ها</td><td><code>T &lt; T₀</code>: <code>S<sub>DS</sub>(۰٫۴ + ۰٫۶T/T₀)</code> ؛
<code>T₀ ≤ T ≤ T<sub>s</sub></code>: <code>S<sub>DS</sub></code> ؛
<code>T<sub>s</sub> &lt; T ≤ T<sub>L</sub></code>: <code>S<sub>D1</sub>/T</code> ؛
<code>T &gt; T<sub>L</sub></code>: <code>S<sub>D1</sub>·T<sub>L</sub>/T²</code></td></tr>
<tr><td>ثابت‌ها</td><td><code>T₀ = ۰٫۲·S<sub>D1</sub>/S<sub>DS</sub></code> ،
<code>T<sub>s</sub> = S<sub>D1</sub>/S<sub>DS</sub></code> ، <code>T<sub>L</sub> = ۶ ثانیه</code></td></tr>
</table>
<p>ضرایب <code>F<sub>s</sub></code>، <code>F<sub>1</sub></code> و <code>FPGA</code>
از جدول‌های ۲-۱ تا ۲-۳ آیین‌نامه خوانده می‌شوند و در فایل ضرایب برنامه ذخیره
شده‌اند؛ دکمهٔ «ویرایش ضرایب» همان جدول‌ها را باز و ذخیره می‌کند. برای مقادیر
میانی <code>S<sub>s</sub></code> و <code>S<sub>1</sub></code> درون‌یابی خطی انجام
می‌شود و برای زمین نوع VI برنامه طیف ویژهٔ ساختگاه را طلب می‌کند.</p>
<p>شتاب بیشینهٔ سطح زمین، در صورت نیاز، از
<code>PGA<sub>S</sub> = ۰٫۴·S<sub>s</sub>·F<sub>PGA</sub></code> حساب می‌شود.</p>

<h2>۹. تحلیل غیرخطی دوخطی</h2>
<p>در صفحهٔ «تحلیل غیرخطی»، هر دوره با مدل دوخطی
<code>f<sub>s</sub> = α·k·u + (۱−α)·k·z</code> و قید <code>|z| ≤ u<sub>y</sub></code>
انتگرال‌گیری می‌شود (هیسترزیس دوخطی با سخت‌شدگی سینماتیک، α = ۰ برای رفتار
الاستوپلاستیک کامل). هر گام با روش Newmark (β = ۰٫۲۵، γ = ۰٫۵) و تکرار نیوتن
حل می‌شود و بازگشت به سطح تسلیم با تصحیح نزدیک‌ترین نقطه انجام می‌گردد.</p>
<p>خروجی، بیشینهٔ جابه‌جایی، شکل‌پذیری <code>μ = u<sub>max</sub>/u<sub>y</sub></code>،
نیروی بیشینه و انرژی هیسترزیس است. برنامه توازن انرژی هر اجرا را
(<code>E<sub>k</sub> + ∫f<sub>s</sub>du + E<sub>damping</sub> = −∫a<sub>g</sub>du</code>)
می‌سنجد و سه سنجهٔ اعتبارسنجی همین را کنترل می‌کنند.</p>

<h2>۱۰. گزارش PDF و خط فرمان</h2>
<p>گزارش PDF با همان موتور فارسی‌ساز نمودارها (matplotlib) صفحه‌بندی می‌شود و شامل
صفحهٔ خلاصه (چهار عدد اصلی، مشخصات تحلیل و رکورد، هشدارها)، بیشینه‌های طیفی با
نمودارهای شتاب‌نگاشت و PSA، و جدول کامل نتایج در چند صفحهٔ A4 است. از دکمهٔ
«گزارش PDF» در صفحهٔ نتایج یا منوی «فایل» در دسترس است.</p>
<p>برای کار دسته‌ای، بدون رابط گرافیکی:</p>
<p><code>python -m rs_analyzer spectrum records/*.csv --zeta 5,10 --out results</code><br>
<code>python -m rs_analyzer design --ss 0.35 --s1 0.15 --soil II --importance 3</code><br>
<code>python -m rs_analyzer nonlinear records/*.csv --uy 20 --alpha 0.05</code><br>
<code>python -m rs_analyzer validate</code></p>
<p>حل دقیق Nigam–Jennings در نسخهٔ ۲٫۴ به‌صورت یک فیلتر بازگشتی در زبان C اجرا
می‌شود (همان بازگشت مرتبهٔ دوم، بدون تغییر عدد: اختلاف با حلقهٔ پایتونی کمتر از
<code>۳e-۱۳</code>) و طیف ۲۰۰ نقطه‌ای روی El Centro از ۴٫۹ ثانیه به ۰٫۲۷ ثانیه
می‌رسد.</p>

<h2>۱۱. منابع</h2>
<ul>
<li>Chopra, A. K., <i>Dynamics of Structures: Theory and Applications to Earthquake
Engineering</i>.</li>
<li>Clough, R. W. &amp; Penzien, J., <i>Dynamics of Structures</i>.</li>
<li>Nigam, N. C. &amp; Jennings, P. C. (1969), “Digital calculation of response spectra
from strong-motion earthquake records”, <i>Earthquake Engineering Research Laboratory,
Caltech</i>.</li>
<li>Newmark, N. M. (1959), “A Method of Computation for Structural Dynamics”,
<i>Journal of the Engineering Mechanics Division, ASCE</i>.</li>
</ul>
</body></html>
"""


class HelpPage(QWidget):
    """Method notes plus a one-click run of the accuracy checks."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(12)

        panel = card(self)
        lay = card_body(panel, "اعتبارسنجی خودکار محاسبات")
        row = QVBoxLayout()
        row.setSpacing(6)
        self.summary = QLabel("هنوز اجرا نشده است.", panel)
        self.summary.setObjectName("Hint")
        self.run_button = QPushButton("اجرای اعتبارسنجی", panel)
        self.run_button.setObjectName("Secondary")
        self.run_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_button.setMaximumWidth(220)
        self.run_button.clicked.connect(self.run_checks)
        row.addWidget(self.run_button)
        row.addWidget(self.summary)
        lay.addLayout(row)

        self.results_table = table(["سنجه", "خطا", "تلورانس", "نتیجه"], panel)
        header = self.results_table.horizontalHeader()
        header.setStretchLastSection(False)
        # Equal, full-width columns: the four values are short, so no column
        # needs to size itself to its content and the table has no dead strip.
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results_table.verticalHeader().setDefaultSectionSize(26)
        self.results_table.setMinimumHeight(290)
        self.results_table.setMaximumHeight(290)
        lay.addWidget(self.results_table)
        lay.addWidget(
            hint(
                "هر سنجه با یک مرجع مستقل مقایسه می‌شود (حل بسته، حد مجانبی، "
                "انتگرال‌گیر دیگر). گزارش کامل: docs/VALIDATION.md",
                panel,
            )
        )
        root.addWidget(panel)

        browser = QTextBrowser(self)
        browser.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        browser.setOpenExternalLinks(False)
        browser.setHtml(HELP_HTML)
        root.addWidget(browser, 1)

    def run_checks(self) -> list:
        """Run the validation suite and show it; returns the check objects."""
        results = run_validation()
        rows = []
        for check in results:
            unit = f" {check.unit}" if check.unit else ""
            if check.absolute:
                error = f"{check.error:.2e}{unit}"
                tol = f"{check.tolerance_pct:g}{unit}"
            else:
                error = f"{check.error_pct:.3g}٪"
                tol = f"{check.tolerance_pct:g}٪"
            rows.append(
                [check.name, error, tol, "قبول" if check.passed else "رد"]
            )
        fill_table(self.results_table, rows)
        # fill_table sizes columns to their content; stretch them back so the
        # four columns cover the card instead of leaving a dead strip.
        self.results_table.horizontalHeader().resizeSections(
            QHeaderView.ResizeMode.Stretch
        )
        passed, total = summarize(results)
        self.summary.setText(
            f"{passed} از {total} سنجه در محدودهٔ تلورانس است."
            if passed == total
            else f"{total - passed} سنجه خارج از تلورانس: نتیجه را بررسی کنید."
        )
        self.summary.setStyleSheet(
            "color:#15803d;" if passed == total else "color:#b91c1c;"
        )
        return results
