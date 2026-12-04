"""Main window: sidebar navigation, header, pages and the analysis worker."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from collections.abc import Callable

from .. import __version__
from ..core.engine import (
    AnalysisCancelled,
    AnalysisResult,
    AnalysisSettings,
    MotionData,
    run_analysis,
)
from .pages import (
    ChartsPage,
    DashboardPage,
    DataPage,
    DesignPage,
    DuhamelPage,
    ExplorePage,
    FourierPage,
    HarmonicPage,
    HelpPage,
    MdofPage,
    NonlinearPage,
    RecordPage,
    ResultsPage,
    TimeHistoryPage,
)
from .theme import PALETTE

NAV_ITEMS = [
    ("dashboard", "داشبورد"),
    ("data", "داده و تنظیمات"),
    ("record", "ورودی و ابزار رکورد"),
    ("harmonic", "بار هارمونیک"),
    ("duhamel", "دوهامل و پله‌به‌پله"),
    ("timehistory", "پاسخ زمانی زلزله"),
    ("fourier", "طیف فوریه و سه‌گانه"),
    ("design", "طیف طرح و چند رکورد"),
    ("nonlinear", "تحلیل غیرخطی"),
    ("mdof", "سازهٔ چنددرجهٔ آزادی"),
    ("explore", "کاوش سیستم"),
    ("charts", "نمودارها"),
    ("results", "جدول نتایج"),
    ("help", "راهنما و مبانی"),
]

# Button label and tooltip of the header action on pages that own a calculation.
PAGE_RUN_LABEL = {
    "record": ("اعمال تصحیح", "تصحیح رکورد و مقایسهٔ پیش/پس"),
    "harmonic": ("محاسبه پاسخ", "پاسخ هارمونیک با پارامترهای همین صفحه"),
    "duhamel": ("محاسبه دوهامل", "انتگرال دوهامل و مقایسه با حل دقیق"),
    "timehistory": ("محاسبه پاسخ", "پاسخ زمانی برای دوره و میرایی همین صفحه"),
    "fourier": ("محاسبه طیف", "طیف فوریه و نمودار سه‌گانه"),
    "design": ("طیف طرح", "طیف طرح، یا محاسبهٔ تب فعال (چند رکورد / ترکیب مؤلفه‌ها)"),
    "nonlinear": ("محاسبهٔ طیف غیرخطی", "تقاضای شکل‌پذیری نوسانگر دوخطی"),
    "mdof": ("محاسبهٔ سازه", "مودها، تاریخچهٔ زمانی و ترکیب SRSS/CQC"),
}

SPECTRUM_RUN_LABEL = "اجرای تحلیل"
SPECTRUM_RUN_HINT = "اجرای تحلیل طیف پاسخ روی دادهٔ صفحهٔ «داده و تنظیمات»"

PAGE_META = {
    "dashboard": ("داشبورد", "نمای کلی رکورد زلزله و نتایج تحلیل طیف پاسخ"),
    "data": ("داده و تنظیمات", "ورود دستی شتاب‌نگاشت یا بارگذاری CSV، میرایی و بازه دوره تناوب"),
    "record": ("ورودی و ابزار رکورد", "AT2/CSV، واحد، حذف میانگین و روند، فیلتر صفر فاز و برش"),
    "harmonic": ("بار هارمونیک", "پاسخ ماندگار، گذرا و ضریب بزرگ‌نمایی سیستم یک‌درجه‌آزادی"),
    "duhamel": ("دوهامل و پله‌به‌پله", "انتگرال دوهامل با انتگرال‌گیری عددی و مقایسه با حل دقیق"),
    "timehistory": ("پاسخ زمانی زلزله", "پاسخ u، v و a برای دوره و میرایی انتخابی روی رکورد"),
    "fourier": ("طیف فوریه و سه‌گانه", "فرکانس غالب، هارمونیک‌ها و نمودار D–V–A"),
    "design": (
        "طیف طرح و چند رکورد",
        "طیف استاندارد ۲۸۰۰، آماره‌های چند رکورد و ترکیب مؤلفه‌ها",
    ),
    "nonlinear": ("تحلیل غیرخطی", "طیف تقاضای شکل‌پذیری نوسانگر دوخطی با نیومارک و نیوتن"),
    "mdof": (
        "سازهٔ چنددرجهٔ آزادی",
        "ساختمان برشی: مودها، تاریخچهٔ زمانی نیومارک و ترکیب SRSS/CQC",
    ),
    "explore": (
        "کاوش سیستم",
        "یک نوسانگر را انتخاب کنید، پاسخ زمانی‌اش را ببینید و روی طیف کلیک کنید",
    ),
    "charts": ("نمودارها", "شتاب ورودی و طیف‌های پاسخ با امکان بزرگ‌نمایی و ذخیره تصویر"),
    "results": ("جدول نتایج", "مرتب‌سازی و جستجو در نتایج، خروجی CSV، Excel و گزارش نهایی"),
    "help": ("راهنما و مبانی", "روش محاسبه، تعریف طیف‌ها، محدودیت‌ها و اعتبارسنجی"),
}


class AnalysisWorker(QThread):
    """Runs the (CPU-bound) spectrum calculation off the UI thread."""

    progress = Signal(int, str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        motion: MotionData,
        settings: AnalysisSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._motion = motion
        self._settings = settings
        self._cancel_requested = False

    def cancel(self) -> None:
        self._cancel_requested = True

    def run(self) -> None:  # noqa: D102
        try:
            result = run_analysis(
                self._motion,
                self._settings,
                progress=lambda pct, msg: self.progress.emit(pct, msg),
                cancel=lambda: self._cancel_requested,
            )
        except AnalysisCancelled:
            self.failed.emit("cancelled")
        except Exception as exc:  # pragma: no cover - defensive
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.result: AnalysisResult | None = None
        self.worker: AnalysisWorker | None = None
        self.current_key = "dashboard"
        self._run_label = SPECTRUM_RUN_LABEL

        self.setWindowTitle("طیف‌پاسخ — تحلیل طیف پاسخ زلزله")
        self.setMinimumSize(1180, 700)
        self.resize(1260, 800)
        self.setWindowIcon(self._build_icon())

        self._build_ui()
        self._run_actions: dict[str, Callable[[], None]] = {
            "record": self.record.apply,
            "harmonic": self.harmonic.compute,
            "duhamel": self.duhamel.compute,
            "timehistory": self.time_history.compute,
            "fourier": self.fourier.compute,
            "design": self._run_design,
            "nonlinear": self.nonlinear.compute,
            "mdof": self.mdof.compute,
        }
        self._build_menus()
        self._connect()
        self.navigate("dashboard")
        self.data_page.load_sample()
        self.status_label.setText(
            "آماده | داده نمونه مصنوعی بارگذاری شد؛ برای محاسبه کلید F5 را بزنید."
        )

    # ------------------------------------------------------------------
    # construction
    # ------------------------------------------------------------------
    def _build_icon(self) -> QIcon:
        pix = QPixmap(64, 64)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(QColor(PALETTE["navy"]))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(0, 0, 64, 64, 15, 15)
        pen = QPen(QColor("#38bdf8"))
        pen.setWidthF(4.2)
        painter.setPen(pen)
        path = QPainterPath()
        path.moveTo(9, 46)
        path.cubicTo(19, 46, 25, 14, 34, 20)
        path.cubicTo(43, 26, 42, 44, 56, 20)
        painter.drawPath(path)
        painter.end()
        return QIcon(pix)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(232)
        lay = QVBoxLayout(sidebar)
        lay.setContentsMargins(16, 22, 16, 16)
        lay.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel("ط")
        logo.setFixedSize(38, 38)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet(
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 #16a7c4,stop:1 #0a6f86);"
            "color:#ffffff;border-radius:12px;"
            "font-size:17pt;font-weight:700;"
        )
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        name = QLabel("طیف‌پاسخ")
        name.setObjectName("Brand")
        sub = QLabel("Response Spectrum Studio")
        sub.setObjectName("BrandSub")
        brand_text.addWidget(name)
        brand_text.addWidget(sub)
        brand_row.addWidget(logo)
        brand_row.addLayout(brand_text, 1)
        lay.addLayout(brand_row)

        ruler = QFrame()
        ruler.setObjectName("BrandRule")
        lay.addSpacing(10)
        lay.addWidget(ruler)
        lay.addSpacing(10)

        nav_host = QWidget(sidebar)
        # Scoped to the host: an untyped rule would cascade into the buttons
        # and erase their hover/checked fills.
        nav_host.setObjectName("NavHost")
        nav_host.setStyleSheet("QWidget#NavHost{background:transparent;}")
        nav_lay = QVBoxLayout(nav_host)
        nav_lay.setContentsMargins(0, 0, 2, 0)
        nav_lay.setSpacing(2)
        self.nav_buttons: dict[str, QPushButton] = {}
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for index, (key, label) in enumerate(NAV_ITEMS):
            btn = QPushButton(label)
            btn.setObjectName("Nav")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            self.nav_group.addButton(btn, index)
            self.nav_buttons[key] = btn
            nav_lay.addWidget(btn)
        nav_lay.addStretch(1)
        self.nav_group.idClicked.connect(self._on_nav_clicked)

        scroll = QScrollArea(sidebar)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:none;}"
            "QScrollBar:vertical{width:4px;background:transparent;border:none;}"
            "QScrollBar::handle:vertical{background:#18324c;border-radius:2px;}"
        )
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(nav_host)
        lay.addWidget(scroll, 1)

        method = QLabel("حل دقیق Nigam–Jennings\nرکورد خطی‌شده بین نمونه‌ها\n۶۴ نمونه در هر دوره")
        method.setObjectName("SidebarFoot")
        method.setAlignment(Qt.AlignmentFlag.AlignRight)
        lay.addWidget(method)
        version = QLabel(f"نسخه {__version__}")
        version.setObjectName("SidebarFoot")
        version.setAlignment(Qt.AlignmentFlag.AlignRight)
        lay.addWidget(version)
        return sidebar

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(80)
        lay = QHBoxLayout(header)
        lay.setContentsMargins(26, 12, 26, 12)
        lay.setSpacing(14)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        self.title_label = QLabel("داشبورد")
        self.title_label.setObjectName("PageTitle")
        self.subtitle_label = QLabel("")
        self.subtitle_label.setObjectName("PageSub")
        titles.addWidget(self.title_label)
        titles.addWidget(self.subtitle_label)
        lay.addLayout(titles)
        lay.addStretch(1)

        self.status_chip = QLabel("●  آماده")
        self.status_chip.setObjectName("Chip")
        lay.addWidget(self.status_chip)

        self.run_button = QPushButton("اجرای تحلیل")
        self.run_button.setObjectName("Primary")
        self.run_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_button.setMinimumWidth(132)
        lay.addWidget(self.run_button)
        return header

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_sidebar())

        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)
        right_lay.addWidget(self._build_header())

        self.stack = QStackedWidget()
        self.dashboard = DashboardPage(self)
        self.data_page = DataPage(self)
        self.record = RecordPage(self)
        self.harmonic = HarmonicPage(self)
        self.duhamel = DuhamelPage(self)
        self.time_history = TimeHistoryPage(self)
        self.fourier = FourierPage(self)
        self.design = DesignPage(self)
        self.nonlinear = NonlinearPage(self)
        self.mdof = MdofPage(self)
        self.explore = ExplorePage(self)
        self.charts = ChartsPage(self)
        self.results = ResultsPage(self, image_provider=self.charts.chart_images)
        self.help = HelpPage(self)
        self.pages: dict[str, QWidget] = {
            "dashboard": self.dashboard,
            "data": self.data_page,
            "record": self.record,
            "harmonic": self.harmonic,
            "duhamel": self.duhamel,
            "timehistory": self.time_history,
            "fourier": self.fourier,
            "design": self.design,
            "nonlinear": self.nonlinear,
            "mdof": self.mdof,
            "explore": self.explore,
            "charts": self.charts,
            "results": self.results,
            "help": self.help,
        }
        for page in self.pages.values():
            self.stack.addWidget(page)
        right_lay.addWidget(self.stack, 1)
        outer.addWidget(right, 1)
        self.setCentralWidget(root)

        status = self.statusBar()
        status.setSizeGripEnabled(True)
        self.status_label = QLabel("آماده")
        status.addWidget(self.status_label, 1)

        self.cancel_btn = QPushButton("لغو")
        self.cancel_btn.setObjectName("Ghost")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setVisible(False)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(200)
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)
        status.addPermanentWidget(self.cancel_btn)
        status.addPermanentWidget(self.progress)

    def _build_menus(self) -> None:
        bar = self.menuBar()

        file_menu = bar.addMenu("فایل")
        act_open = QAction("بارگذاری رکورد (CSV)…", self)
        act_open.setShortcut(QKeySequence("Ctrl+O"))
        act_open.triggered.connect(self.on_open_csv)
        file_menu.addAction(act_open)
        file_menu.addSeparator()

        act_csv = QAction("خروجی نتایج به CSV…", self)
        act_csv.triggered.connect(lambda: self._export("csv"))
        act_xlsx = QAction("خروجی نتایج به Excel…", self)
        act_xlsx.triggered.connect(lambda: self._export("excel"))
        act_report = QAction("گزارش نهایی (HTML)…", self)
        act_report.triggered.connect(lambda: self._export("report"))
        act_pdf = QAction("گزارش نهایی (PDF)…", self)
        act_pdf.triggered.connect(lambda: self._export("pdf"))
        file_menu.addAction(act_csv)
        file_menu.addAction(act_xlsx)
        file_menu.addAction(act_report)
        file_menu.addAction(act_pdf)
        file_menu.addSeparator()
        act_quit = QAction("خروج", self)
        act_quit.setShortcut(QKeySequence("Ctrl+Q"))
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        analysis_menu = bar.addMenu("تحلیل")
        act_run = QAction("اجرای محاسبهٔ صفحه", self)
        act_run.setShortcut(QKeySequence("F5"))
        act_run.triggered.connect(self.trigger_analysis)
        analysis_menu.addAction(act_run)
        act_clear = QAction("پاک کردن داده‌ها", self)
        act_clear.triggered.connect(self.data_page.clear_data)
        analysis_menu.addAction(act_clear)

        view_menu = bar.addMenu("نمایش")
        for key, label in NAV_ITEMS:
            action = QAction(label, self)
            action.triggered.connect(lambda _checked=False, k=key: self.navigate(k))
            view_menu.addAction(action)

        help_menu = bar.addMenu("راهنما")
        act_help = QAction("راهنمای روش و محدودیت‌ها", self)
        act_help.setShortcut(QKeySequence("F1"))
        act_help.triggered.connect(lambda: self.navigate("help"))
        help_menu.addAction(act_help)
        act_about = QAction("درباره برنامه", self)
        act_about.triggered.connect(self._about)
        help_menu.addAction(act_about)

        self.addAction(act_run)
        self.addAction(act_open)

    def _connect(self) -> None:
        self.run_button.clicked.connect(self.trigger_analysis)
        self.cancel_btn.clicked.connect(self._cancel_analysis)
        self.dashboard.request_page.connect(self.navigate)
        self.dashboard.request_run.connect(self.trigger_analysis)
        self.data_page.analysis_requested.connect(self.start_analysis)
        self.data_page.motion_changed.connect(self.dashboard.set_motion)
        self.data_page.motion_changed.connect(self.explore.set_motion)
        self.explore.status_message.connect(self._on_status)
        self.data_page.status_message.connect(self._on_status)
        self.charts.status_message.connect(self._on_status)
        self.results.status_message.connect(self._on_status)
        self.record.status_message.connect(self._on_status)
        self.harmonic.status_message.connect(self._on_status)
        self.duhamel.status_message.connect(self._on_status)
        self.time_history.status_message.connect(self._on_status)
        self.fourier.status_message.connect(self._on_status)
        self.design.status_message.connect(self._on_status)
        self.nonlinear.status_message.connect(self._on_status)
        self.mdof.status_message.connect(self._on_status)
        self.data_page.motion_changed.connect(self.nonlinear.set_motion)
        self.data_page.motion_changed.connect(self.mdof.set_motion)
        self.record.motion_changed.connect(self.data_page.load_motion)
        self.record.motion_changed.connect(self.navigate_to_data)
        self.design.tabs.currentChanged.connect(self._on_design_tab_changed)

    # ------------------------------------------------------------------
    # navigation
    # ------------------------------------------------------------------
    def _on_nav_clicked(self, index: int) -> None:
        if 0 <= index < len(NAV_ITEMS):
            self.navigate(NAV_ITEMS[index][0])

    def navigate(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        button = self.nav_buttons.get(key)
        if button is not None and not button.isChecked():
            button.setChecked(True)
        title, subtitle = PAGE_META[key]
        self.title_label.setText(title)
        self.subtitle_label.setText(subtitle)
        self.current_key = key
        self._refresh_run_button()

    def _on_status(self, message: str) -> None:
        self.status_label.setText(message)

    def navigate_to_data(self, *_args) -> None:
        self.navigate("data")

    def _set_chip(self, text: str, warn: bool = False) -> None:
        self.status_chip.setText(f"●  {text}")
        self.status_chip.setObjectName("ChipWarn" if warn else "Chip")
        self.status_chip.style().unpolish(self.status_chip)
        self.status_chip.style().polish(self.status_chip)

    # ------------------------------------------------------------------
    # analysis
    # ------------------------------------------------------------------
    def _run_design(self) -> None:
        self.design.run_current()

    def _page_action(self) -> Callable[[], None] | None:
        """The calculation the header button runs on the current page.

        Pages that own a calculation keep their own inputs and charts; running
        the global spectrum there would analyse the data page instead and jump
        away, which is not what the button says.
        """
        return self._run_actions.get(self.current_key)

    def _refresh_run_button(self) -> None:
        """Name the header action after what it will actually compute."""
        if self.current_key in self._run_actions:
            label, tooltip = PAGE_RUN_LABEL[self.current_key]
            if self.current_key == "design":
                label = {
                    0: "طیف طرح",
                    1: "میانگین رکوردها",
                    2: "ترکیب مؤلفه‌ها",
                }.get(self.design.tabs.currentIndex(), label)
        else:
            label, tooltip = SPECTRUM_RUN_LABEL, SPECTRUM_RUN_HINT
        self._run_label = label
        self.run_button.setToolTip(tooltip)
        if self.worker is None or not self.worker.isRunning():
            self.run_button.setText(label)

    def _on_design_tab_changed(self, _index: int) -> None:
        if self.current_key == "design":
            self._refresh_run_button()

    def trigger_analysis(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        action = self._page_action()
        if action is not None:
            action()
            return
        self.data_page.on_run()

    def start_analysis(self, motion: MotionData, settings: AnalysisSettings) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        self._set_busy(True)
        self._set_chip("در حال محاسبه…")
        self.status_label.setText("در حال محاسبه طیف پاسخ…")
        self.progress.setValue(0)

        worker = AnalysisWorker(motion, settings, self)
        worker.progress.connect(self._on_progress)
        worker.succeeded.connect(self._on_analysis_done)
        worker.failed.connect(self._on_analysis_failed)
        worker.finished.connect(self._cleanup_worker)
        self.worker = worker
        worker.start()

    def _cleanup_worker(self) -> None:
        worker = self.sender()
        if worker is self.worker:
            self.worker = None
        if worker is not None:
            worker.deleteLater()

    def _on_progress(self, percent: int, message: str) -> None:
        self.progress.setValue(percent)
        self.status_label.setText(message)

    def _on_analysis_done(self, result: AnalysisResult) -> None:
        self.result = result
        self.dashboard.set_result(result)
        self.charts.set_result(result)
        self.results.set_result(result)
        self.time_history.set_result(result)
        self.fourier.set_result(result)
        self.design.set_result(result)
        self.nonlinear.set_result(result)
        self.mdof.set_result(result)
        self._set_busy(False)
        self.navigate("charts")
        self._set_chip("تحلیل انجام شد")
        self.status_label.setText(
            f"تحلیل کامل شد | {len(result.spectra)} میرایی × "
            f"{result.settings.n_points} نقطه | {result.elapsed:.2f} ثانیه"
        )
        if result.warnings:
            self._set_chip("انجام شد — با هشدار", warn=True)
            self.status_chip.setToolTip("\n".join(result.warnings))

    def _on_analysis_failed(self, message: str) -> None:
        self._set_busy(False)
        if message == "cancelled":
            self._set_chip("لغو شد")
            self.status_label.setText("تحلیل توسط کاربر لغو شد.")
            return
        self._set_chip("خطا در محاسبه", warn=True)
        self.status_label.setText("محاسبه با خطا مواجه شد.")
        QMessageBox.critical(self, "خطا در محاسبه", message)

    def _cancel_analysis(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.status_label.setText("در حال لغو تحلیل…")

    def _set_busy(self, busy: bool) -> None:
        self.run_button.setEnabled(not busy)
        self.run_button.setText("در حال محاسبه…" if busy else self._run_label)
        self.data_page.set_busy(busy)
        self.progress.setVisible(busy)
        self.cancel_btn.setVisible(busy)
        self.cancel_btn.setEnabled(True)
        if not busy:
            self.progress.setValue(0)

    # ------------------------------------------------------------------
    # file actions
    # ------------------------------------------------------------------
    def on_open_csv(self) -> None:
        self.navigate("data")
        self.data_page.load_csv_dialog()

    def open_motion_file(self, path: str) -> bool:
        self.navigate("data")
        return self.data_page.load_csv(path)

    def _export(self, kind: str) -> None:
        if self.result is None:
            QMessageBox.information(
                self, "خروجی", "ابتدا تحلیل را اجرا کنید تا نتایج تولید شوند."
            )
            return
        if kind == "csv":
            self.results.export_csv()
        elif kind == "excel":
            self.results.export_excel()
        elif kind == "pdf":
            self.results.export_pdf()
        else:
            self.results.export_report()

    def _about(self) -> None:
        QMessageBox.about(
            self,
            "درباره طیف‌پاسخ",
            "<div dir='rtl' style='font-family:Tahoma;font-size:12px;'>"
            "<b>طیف‌پاسخ — تحلیل طیف پاسخ زلزله</b><br>"
            f"نسخه {__version__}<br><br>"
            "تحلیل پاسخ خطی سیستم یک‌درجه‌آزادی با حل دقیق Nigam–Jennings "
            "(بار خطی بین نمونه‌ها، ۶۴ نقطه در هر دوره) و محاسبه طیف‌های Sd، PSV و PSA؛ "
            "به‌علاوهٔ سازهٔ چنددرجهٔ آزادی (ساختمان برشی) با مودها، نیومارک و "
            "ترکیب SRSS/CQC.<br><br>"
            "برنامه آموزشی است و جایگزین تحلیل آیین‌نامه‌ای نیست."
            "</div>",
        )

    # ------------------------------------------------------------------
    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(3000)
        event.accept()
