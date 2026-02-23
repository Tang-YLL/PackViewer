"""预览组件 - PDF、Excel和图片预览"""

import os
import time
import logging
from typing import Optional, Tuple, List, Dict
from io import BytesIO
import numpy as np
from PIL import Image

# 设置文件日志
DEBUG_LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "debug_ocr", "ocr_debug.log")
os.makedirs(os.path.dirname(DEBUG_LOG_FILE), exist_ok=True)

# 创建logger（默认禁用，需要时改为 logging.INFO）
debug_logger = logging.getLogger('ocr_debug')
debug_logger.setLevel(logging.WARNING)  # 禁用调试日志
handler = logging.FileHandler(DEBUG_LOG_FILE, encoding='utf-8')
handler.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
debug_logger.addHandler(handler)

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QScrollArea,
    QLabel,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QStackedWidget,
    QDialog,
    QTextEdit,
    QAbstractItemView,
)
from PySide6.QtCore import Qt, QEvent, Signal, QPoint, QRect, QSize
from PySide6.QtGui import (
    QPixmap,
    QImage,
    QCursor,
    QFont,
    QWheelEvent,
    QPainter,
    QPen,
    QColor,
    QKeyEvent,
    QImageReader,
)
from PySide6.QtWidgets import QApplication

from core.pdf_parser import PDFParser, get_pdf_info

try:
    from rapidocr_onnxruntime import RapidOCR

    HAS_RAPIDOCR = True
except ImportError:
    HAS_RAPIDOCR = False

try:
    import openpyxl

    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

try:
    import xlrd

    HAS_XLRD = True
except ImportError:
    HAS_XLRD = False

# 支持的图片扩展名
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tiff", ".tif", ".webp"}


class OCRResultDialog(QDialog):
    """OCR结果对话框 - 可编辑的弹窗"""

    def __init__(self, ocr_text: str, parent=None, cropped_image: QPixmap = None):
        super().__init__(parent)
        self.setWindowTitle("OCR识别结果")
        self.setMinimumSize(500, 350)
        self.cropped_image = cropped_image
        self.init_ui(ocr_text)

    def init_ui(self, ocr_text: str):
        """初始化UI"""
        layout = QVBoxLayout(self)

        # 裁切区域图像预览
        if self.cropped_image:
            img_label = QLabel()
            img_label.setPixmap(self.cropped_image.scaled(
                min(400, self.cropped_image.width()),
                min(150, self.cropped_image.height()),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))
            img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(img_label)

        # 说明标签
        hint_label = QLabel("🔍 已识别文字，您可以直接编辑内容：")
        hint_label.setStyleSheet("font-weight: bold; padding: 5px;")
        layout.addWidget(hint_label)

        # 文本编辑区
        self.text_edit = QTextEdit()
        self.text_edit.setPlainText(ocr_text)
        self.text_edit.setFont(QFont("", 12))
        layout.addWidget(self.text_edit)

        # 按钮区
        btn_layout = QHBoxLayout()

        self.copy_btn = QPushButton("📋 复制全部")
        self.copy_btn.clicked.connect(self.copy_text)

        self.ok_btn = QPushButton("确定")
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self.accept)

        btn_layout.addStretch()
        btn_layout.addWidget(self.copy_btn)
        btn_layout.addWidget(self.ok_btn)

        layout.addLayout(btn_layout)

    def copy_text(self):
        """复制文本"""
        QApplication.clipboard().setText(self.text_edit.toPlainText())
        self.copy_btn.setText("✅ 已复制!")
        QApplication.processEvents()

    def get_text(self) -> str:
        """获取编辑后的文本"""
        return self.text_edit.toPlainText()


class LoadingOverlay(QWidget):
    """加载覆盖层 - 显示Loading动画"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setVisible(False)
        self._setup_ui()

    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        container = QWidget()
        container.setStyleSheet("""
            background-color: rgba(0, 0, 0, 150);
            border-radius: 8px;
        """)
        container_layout = QVBoxLayout(container)

        self.label = QLabel("加载中...")
        self.label.setStyleSheet("""
            color: white;
            font-size: 16px;
            font-weight: bold;
        """)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        container_layout.addWidget(self.label)

        layout.addWidget(container, 0, Qt.AlignmentFlag.AlignCenter)

    def show_loading(self, message: str = "加载中..."):
        """显示loading"""
        self.label.setText(message)
        if self.parent():
            self.setGeometry(self.parent().rect())
        self.setVisible(True)
        self.raise_()
        QApplication.processEvents()

    def hide_loading(self):
        """隐藏loading"""
        self.setVisible(False)


class OCRSelectionOverlay(QWidget):
    """OCR框选覆盖层 - 按住Shift拖动选择区域进行OCR识别"""

    selection_made = Signal(tuple)  # 发出选区坐标 (x1, y1, x2, y2)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.selection_start = QPoint()
        self.selection_end = QPoint()
        self.is_selecting = False
        self.selection_rect = QRect()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def paintEvent(self, event):
        """绘制选择框"""
        if not self.is_selecting or self.selection_rect.isNull():
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 半透明背景
        painter.fillRect(self.selection_rect, QColor(0, 120, 215, 30))

        # 边框
        pen = QPen(QColor(0, 120, 215), 2)
        painter.setPen(pen)
        painter.drawRect(self.selection_rect)

    def event(self, event):
        """全局事件处理 - 检测Shift键"""
        if event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Shift:
                return False  # 不拦截Shift键
        return super().event(event)

    def mousePressEvent(self, event):
        """鼠标按下"""
        if event.button() == Qt.MouseButton.LeftButton:
            # 检查Shift键是否按下
            modifiers = QApplication.queryKeyboardModifiers()
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                self.selection_start = event.pos()
                self.selection_end = event.pos()
                self.is_selecting = True
                self.selection_rect = QRect(self.selection_start, self.selection_end)
                self.update()
                event.accept()
            else:
                event.ignore()

    def mouseMoveEvent(self, event):
        """鼠标移动"""
        if self.is_selecting:
            self.selection_end = event.pos()
            self.selection_rect = QRect(
                self.selection_start, self.selection_end
            ).normalized()
            self.update()
            event.accept()
        else:
            event.ignore()

    def mouseReleaseEvent(self, event):
        """鼠标释放"""
        if self.is_selecting and event.button() == Qt.MouseButton.LeftButton:
            self.is_selecting = False
            self.update()

            # 发出选区坐标信号
            if (
                not self.selection_rect.isNull()
                and self.selection_rect.width() > 10
                and self.selection_rect.height() > 10
            ):
                rect = self.selection_rect
                self.selection_made.emit(
                    (rect.left(), rect.top(), rect.right(), rect.bottom())
                )

            self.selection_rect = QRect()
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        """按键事件"""
        if event.key() == Qt.Key.Key_Escape and self.is_selecting:
            self.is_selecting = False
            self.selection_rect = QRect()
            self.update()
            event.accept()
        else:
            super().keyPressEvent(event)


def ocr_image_region(image: Image.Image, bbox: Tuple[int, int, int, int], binarize: bool = False) -> str:
    """对图像指定区域进行OCR识别

    Args:
        image: PIL Image对象
        bbox: (x1, y1, x2, y2) 裁剪区域坐标
        binarize: 是否进行二值化处理

    Returns:
        识别到的文本
    """
    if not HAS_RAPIDOCR:
        return "OCR库未安装"

    try:
        # 裁剪图像
        cropped = image.crop(bbox)

        # 二值化处理
        if binarize:
            # 转换为灰度图
            if cropped.mode != 'L':
                cropped = cropped.convert('L')
            # Otsu二值化
            img_array = np.array(cropped)
            # 使用Otsu方法自动计算阈值
            from PIL import ImageOps
            cropped = ImageOps.autocontrast(cropped)
            img_array = np.array(cropped)
            # 简单二值化
            threshold = np.mean(img_array)
            img_array = (img_array > threshold) * 255
            cropped = Image.fromarray(img_array.astype(np.uint8))

        # 转换为numpy数组
        img_array = np.array(cropped)

        # 进行OCR识别
        ocr_engine = RapidOCR()
        result, _ = ocr_engine(img_array)

        if result is None:
            return "未识别到文字"

        # 合并所有识别文本
        text = "\n".join([item[1] for item in result])
        return text if text else "未识别到文字"

    except Exception as e:
        return f"OCR识别失败: {str(e)}"


class PDFPreviewWidget(QWidget):
    """PDF预览组件"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_pdf: Optional[str] = None
        self.current_page: int = 0
        self.total_pages: int = 0
        self.zoom_level: float = 1.0
        self.auto_fit_zoom: float = 1.0
        self.rotation_angle: int = 0  # 旋转角度（0, 90, 180, 270）
        self.binarize_enabled: bool = False  # OCR二值化开关
        self.crop_white_enabled: bool = True
        self.parser: Optional[PDFParser] = None
        self.field_markers: List[dict] = []  # 字段标记坐标
        self.dragging = False
        self.last_pos = None
        self.pixmap = None
        self.current_page_image: Optional[Image.Image] = None  # 当前页PIL图像
        self._cached_full_image: Optional[Image.Image] = None  # 缓存完整分辨率图像
        self._cached_page_num: int = -1  # 缓存的页码

        # 缩放节流定时器
        from PySide6.QtCore import QTimer
        self._zoom_timer = QTimer()
        self._zoom_timer.setSingleShot(True)
        self._zoom_timer.timeout.connect(self._do_zoom_render)
        self._pending_zoom_value = None

        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.scroll_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("background-color: #f0f0f0;")
        self.image_label.setMinimumSize(400, 500)
        self.image_label.setText(
            "请选择PDF文件进行预览\n\n💡 提示: 按住 Shift + 鼠标拖动 选择区域进行OCR识别"
        )
        self.image_label.setMouseTracking(True)
        self.image_label.setScaledContents(False)
        self.scroll_area.setWidget(self.image_label)

        # OCR选择覆盖层
        self.ocr_overlay = OCRSelectionOverlay(self.image_label)
        self.ocr_overlay.setFixedSize(self.image_label.size())
        self.ocr_overlay.selection_made.connect(self._on_ocr_selection)

        # 安装事件过滤器
        viewport = self.scroll_area.viewport()
        if viewport:
            viewport.installEventFilter(self)
            viewport.setMouseTracking(True)
        self.image_label.installEventFilter(self)
        self.image_label.setMouseTracking(True)

        layout.addWidget(self.scroll_area)

        # Loading覆盖层
        self.loading_overlay = LoadingOverlay(self)
        self.loading_overlay.setFixedSize(self.size())

        control_layout = QHBoxLayout()

        # 翻页按钮
        self.prev_btn = QPushButton("◀")
        self.prev_btn.setToolTip("上一页")
        self.prev_btn.setMaximumWidth(40)
        self.prev_btn.clicked.connect(self.prev_page)
        self.prev_btn.setEnabled(False)

        # 页码标签
        self.page_label = QLabel("0/0")
        self.page_label.setMinimumWidth(80)
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        self.page_label.setTextFormat(Qt.TextFormat.RichText)

        self.next_btn = QPushButton("▶")
        self.next_btn.setToolTip("下一页")
        self.next_btn.setMaximumWidth(40)
        self.next_btn.clicked.connect(self.next_page)
        self.next_btn.setEnabled(False)

        control_layout.addWidget(self.prev_btn)
        control_layout.addWidget(self.page_label)
        control_layout.addWidget(self.next_btn)

        # 缩放控制
        self.zoom_label = QLabel("缩放:")
        self.zoom_minus_btn = QPushButton("−")
        self.zoom_minus_btn.setToolTip("缩小")
        self.zoom_minus_btn.setMaximumWidth(30)
        self.zoom_minus_btn.clicked.connect(lambda: self._zoom_by_button(-5))
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setMinimum(25)
        self.zoom_slider.setMaximum(300)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setSingleStep(5)
        self.zoom_slider.setPageStep(20)
        self.zoom_slider.setMinimumWidth(150)
        self.zoom_plus_btn = QPushButton("+")
        self.zoom_plus_btn.setToolTip("放大")
        self.zoom_plus_btn.setMaximumWidth(30)
        self.zoom_plus_btn.clicked.connect(lambda: self._zoom_by_button(5))
        self.zoom_value_label = QLabel("100%")
        self.zoom_value_label.setMinimumWidth(45)
        # 拖动时只更新标签，点击轨道/滚轮时重新渲染
        self._slider_dragging = False  # 拖动状态标志
        self.zoom_slider.sliderPressed.connect(lambda: setattr(self, '_slider_dragging', True))
        self.zoom_slider.sliderMoved.connect(self._on_zoom_slider_moved)
        self.zoom_slider.valueChanged.connect(self._on_zoom_value_changed)
        self.zoom_slider.sliderReleased.connect(self._on_zoom_slider_released)

        self.fit_btn = QPushButton("⛶")
        self.fit_btn.setToolTip("适应窗口")
        self.fit_btn.setMaximumWidth(35)
        self.fit_btn.clicked.connect(self.fit_to_window)

        self.actual_btn = QPushButton("1:1")
        self.actual_btn.setToolTip("实际大小")
        self.actual_btn.setMaximumWidth(40)
        self.actual_btn.clicked.connect(self.actual_size)

        control_layout.addWidget(self.zoom_label)
        control_layout.addWidget(self.zoom_minus_btn)
        control_layout.addWidget(self.zoom_slider)
        control_layout.addWidget(self.zoom_plus_btn)
        control_layout.addWidget(self.zoom_value_label)
        control_layout.addWidget(self.fit_btn)
        control_layout.addWidget(self.actual_btn)

        # 旋转控制
        self.rotate_label = QLabel("旋转:")
        self.rotate_left_btn = QPushButton("↺")
        self.rotate_left_btn.setToolTip("左转90°")
        self.rotate_left_btn.setMaximumWidth(35)
        self.rotate_left_btn.clicked.connect(self.rotate_left)
        self.rotate_right_btn = QPushButton("↻")
        self.rotate_right_btn.setToolTip("右转90°")
        self.rotate_right_btn.setMaximumWidth(35)
        self.rotate_right_btn.clicked.connect(self.rotate_right)

        # OCR二值化开关
        self.binarize_btn = QPushButton("▓")
        self.binarize_btn.setToolTip("OCR二值化")
        self.binarize_btn.setMaximumWidth(35)
        self.binarize_btn.setCheckable(True)
        self.binarize_btn.clicked.connect(self.toggle_binarize)

        # 裁剪白边开关
        self.crop_white_btn = QPushButton("⬜")
        self.crop_white_btn.setToolTip("裁剪白边")
        self.crop_white_btn.setMaximumWidth(35)
        self.crop_white_btn.setCheckable(True)
        self.crop_white_btn.setChecked(True)  # 默认开启
        self.crop_white_btn.clicked.connect(self.toggle_crop_white)

        control_layout.addWidget(self.rotate_label)
        control_layout.addWidget(self.rotate_left_btn)
        control_layout.addWidget(self.rotate_right_btn)
        control_layout.addWidget(self.binarize_btn)
        control_layout.addWidget(self.crop_white_btn)

        layout.addLayout(control_layout)

    def wheelEvent(self, event: QWheelEvent):
        """滚轮事件 - Ctrl+滚轮缩放"""
        modifiers = event.modifiers()
        if modifiers == Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self._zoom_by_button(5)
            else:
                self._zoom_by_button(-5)
            event.accept()
        else:
            super().wheelEvent(event)

    def eventFilter(self, obj, event):
        """处理PDF预览区域的鼠标拖拽"""
        is_viewport = obj == self.scroll_area.viewport()
        is_image_label = obj == self.image_label

        if (is_viewport or is_image_label) and self.pixmap:
            event_type = event.type()

            if event_type == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self.dragging = True
                    global_pos = event.globalPosition().toPoint()
                    viewport_pos = self.scroll_area.viewport().mapFromGlobal(global_pos)
                    self.last_pos = viewport_pos
                    self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
                    return True

            elif event_type == QEvent.Type.MouseMove:
                if self.dragging and self.last_pos:
                    global_pos = event.globalPosition().toPoint()
                    viewport_pos = self.scroll_area.viewport().mapFromGlobal(global_pos)
                    delta = viewport_pos - self.last_pos

                    h_bar = self.scroll_area.horizontalScrollBar()
                    v_bar = self.scroll_area.verticalScrollBar()

                    if h_bar and h_bar.minimum() != h_bar.maximum():
                        h_bar.setValue(h_bar.value() - delta.x())
                    if v_bar and v_bar.minimum() != v_bar.maximum():
                        v_bar.setValue(v_bar.value() - delta.y())

                    self.last_pos = viewport_pos
                    return True

            elif event_type == QEvent.Type.MouseButtonRelease:
                if event.button() == Qt.MouseButton.LeftButton:
                    self.dragging = False
                    self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
                    return True

        return super().eventFilter(obj, event)

    def mousePressEvent(self, event):
        pass

    def mouseMoveEvent(self, event):
        pass

    def mouseReleaseEvent(self, event):
        pass

    def prev_page(self):
        """上一页"""
        if self.current_page > 0:
            self.show_page(self.current_page - 1)

    def next_page(self):
        """下一页"""
        if self.current_page < self.total_pages - 1:
            self.show_page(self.current_page + 1)

    def _on_zoom_slider_moved(self, value: int):
        """缩放滑块拖动时只更新标签"""
        self.zoom_value_label.setText(f"{value}%")

    def _on_zoom_value_changed(self, value: int):
        """缩放值改变时重新渲染（点击轨道/滚轮时触发，拖动时不渲染）"""
        self.zoom_value_label.setText(f"{value}%")
        # 拖动中不渲染，等松开后再渲染
        if not self._slider_dragging and self.parser:
            self.show_page(self.current_page)

    def _on_zoom_slider_released(self):
        """缩放滑块松开时应用缩放"""
        self._slider_dragging = False
        if self.parser:
            self.show_page(self.current_page)

    def _zoom_by_button(self, delta: int):
        """缩放按钮点击/滚轮 - 使用节流"""
        new_value = self.zoom_slider.value() + delta
        new_value = max(25, min(300, new_value))  # 限制范围
        self.zoom_slider.blockSignals(True)  # 暂时阻止信号
        self.zoom_slider.setValue(new_value)
        self.zoom_slider.blockSignals(False)
        self.zoom_value_label.setText(f"{new_value}%")
        # 节流：100ms内只渲染最后一次
        self._pending_zoom_value = new_value
        self._zoom_timer.start(100)

    def _do_zoom_render(self):
        """执行实际的缩放渲染（由定时器触发）"""
        if self.parser and self._pending_zoom_value is not None:
            self.show_page(self.current_page)
            self._pending_zoom_value = None

    def on_zoom_changed(self, value: int):
        """缩放滑块值改变（按钮点击时调用）"""
        self.zoom_value_label.setText(f"{value}%")
        if self.parser:
            self.show_page(self.current_page)

    def load_pdf(self, pdf_path: str):
        """加载PDF文件"""
        self.loading_overlay.show_loading("正在加载PDF...")

        try:
            if self.parser:
                self.parser.close()
                self.parser = None
        except Exception:
            pass
            self.parser = None

        self.current_pdf = pdf_path
        self.current_page = 0
        self.rotation_angle = 0  # 重置旋转角度
        self.pdf_type = ""  # PDF类型（文本/图片）
        self.pixmap = None
        self.image_label.clear()
        self.image_label.setText("加载中...")

        try:
            self.parser = PDFParser(pdf_path)
            self.total_pages = self.parser.get_page_count()

            # 获取PDF类型
            try:
                info = get_pdf_info(pdf_path)
                if info["text_based_pages"] > info["image_based_pages"]:
                    self.pdf_type = "文本"
                    # 文本类型PDF，自动提取字段坐标
                    self._extract_field_markers(pdf_path)
                else:
                    self.pdf_type = "图片"
                    self.field_markers = []
            except:
                self.pdf_type = ""
                self.field_markers = []

        except Exception as e:
            self.total_pages = 0
            self.parser = None
            self.image_label.setText(f"无法加载PDF: {str(e)}")
            self.loading_overlay.hide_loading()
            return

        # 设置翻页按钮状态
        self.prev_btn.setEnabled(self.total_pages > 1)
        self.next_btn.setEnabled(self.total_pages > 1)

        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(100)
        self.zoom_value_label.setText("100%")
        self.zoom_slider.blockSignals(False)

        self.show_page(0)
        self.loading_overlay.hide_loading()

    def show_page(self, page_num: int):
        """显示指定页"""
        if not self.parser or page_num < 0 or page_num >= self.total_pages:
            return

        self.current_page = page_num
        # 更新翻页按钮状态
        self.prev_btn.setEnabled(page_num > 0)
        self.next_btn.setEnabled(page_num < self.total_pages - 1)
        # 更新页码标签（包含PDF类型）
        if self.pdf_type:
            type_color = "#4CAF50" if self.pdf_type == "文本" else "#FF9800"
            self.page_label.setText(f"{page_num + 1}/{self.total_pages} <b style='color:{type_color}'>{self.pdf_type}</b>")
        else:
            self.page_label.setText(f"{page_num + 1}/{self.total_pages}")

        # 滚动到顶部
        self.scroll_area.verticalScrollBar().setValue(0)
        self.scroll_area.horizontalScrollBar().setValue(0)

        zoom_percent = self.zoom_slider.value()

        # 始终使用固定zoom=1.5的图像用于OCR
        self.current_page_image = self.parser.get_page_image(page_num, zoom=1.5)

        # 用于显示的图像（可能缩放）
        img = None

        debug_logger.info(f"=== PDF渲染调试 ===")
        debug_logger.info(f"缩放滑块值: {zoom_percent}%")

        if zoom_percent == 100:
            # 获取适合窗口大小的图像（不裁白边）
            raw_img = self.parser.get_page_image(page_num, zoom=1.5)
            if raw_img:
                viewport_size = self.scroll_area.viewport().size()
                width_ratio = (viewport_size.width() - 20) / raw_img.width
                zoom = width_ratio * 1.5
                img = self.parser.get_page_image(page_num, zoom=zoom)
                debug_logger.info(f"100%模式: viewport={viewport_size.width()}x{viewport_size.height()}, raw_img={raw_img.width}x{raw_img.height}, display_zoom={zoom}")
        else:
            zoom = zoom_percent / 100.0 * 1.5
            img = self.parser.get_page_image(page_num, zoom=zoom)
            debug_logger.info(f"缩放模式: zoom_percent={zoom_percent}%, display_zoom={zoom}")

        debug_logger.info(f"OCR图像zoom: 1.5, 尺寸: {self.current_page_image.width}x{self.current_page_image.height}")

        # 保存显示图像的尺寸（用于OCR坐标转换）
        if img:
            self._display_image_size = (img.width, img.height)
        else:
            self._display_image_size = None

        # 先绘制字段标记（在旋转/切边之前，这样坐标转换简单）
        if img and self.field_markers and page_num == 0:
            img = self._draw_field_markers_on_image(img)

        # 应用旋转
        if img and self.rotation_angle != 0:
            img = img.rotate(-self.rotation_angle, expand=True)

        # 裁剪白边（仅用于显示）
        if img and self.crop_white_enabled:
            img = self._crop_white_margins(img)

        # 应用二值化（如果启用）
        if img and self.binarize_enabled:
            img = self._apply_binarize(img)

        if img:
            buffer = BytesIO()
            img.save(buffer, format="PNG")
            buffer.seek(0)
            self.pixmap = QPixmap()
            self.pixmap.loadFromData(buffer.getvalue())
            self.image_label.setPixmap(self.pixmap)
            self.image_label.setFixedSize(self.pixmap.size())
            # 同步OCR覆盖层大小
            self.ocr_overlay.setFixedSize(self.image_label.size())
        else:
            self.image_label.setText("无法加载页面")
            self.pixmap = None

    def _extract_field_markers(self, pdf_path: str):
        """提取字段坐标"""
        try:
            from core.info_extractor import InfoExtractor
            extractor = InfoExtractor()
            self.field_markers = extractor.extract_field_coordinates(pdf_path, page_num=0)
        except Exception as e:
            print(f"提取字段坐标失败: {e}")
            self.field_markers = []

    def set_field_markers(self, markers: Dict[str, List[dict]]):
        """设置字段标记坐标

        Args:
            markers: 字段名到坐标列表的字典
                如 {"收货人": [{"x0": 0, "y0": 0, "x1": 100, "y1": 20}], ...}
        """
        self.field_markers = markers
        # 如果当前有PDF显示，重新绘制
        if self.parser and self.current_page == 0 and self.pixmap:
            self.show_page(0)  # 重新渲染页面

    def _draw_field_markers_on_image(self, img):
        """在原始渲染图像上绘制字段标记（透明色块覆盖）

        在旋转/切边之前调用，这样后续操作会自动应用到整张图像（包括标记）
        坐标转换非常简单：PDF点 -> 渲染图像像素
        """
        if not self.field_markers:
            return img

        # 获取PDF页面尺寸（点），用于坐标转换
        try:
            page = self.parser.doc[self.current_page]
            pdf_width = page.rect.width   # PDF页面宽度（点）
            pdf_height = page.rect.height  # PDF页面高度（点）
        except Exception as e:
            print(f"获取PDF页面尺寸失败: {e}")
            return img

        # 计算PDF点到当前图像的缩放比例
        scale_x = img.width / pdf_width if pdf_width > 0 else 1
        scale_y = img.height / pdf_height if pdf_height > 0 else 1

        # 转换为RGBA模式以支持透明度
        from PIL import Image as PILImage, ImageDraw
        img = img.convert('RGBA')

        # 字段颜色（透明度约0.16，即40/255）
        color_map = {
            "consignee": (255, 0, 0, 40),       # 红色 - 收货人
            "quantity": (0, 255, 0, 40),        # 绿色 - 件数
            "supervision_mode": (0, 0, 255, 40), # 蓝色 - 监管方式
        }

        # 绘制每个字段的标记
        for field_name, coords_list in self.field_markers.items():
            color = color_map.get(field_name, (255, 255, 0, 40))  # 默认黄色

            for coord in coords_list:
                # PDF点 -> 当前图像像素（非常简单的坐标转换）
                x0 = int(coord["x0"] * scale_x)
                y0 = int(coord["y0"] * scale_y)
                x1 = int(coord["x1"] * scale_x)
                y1 = int(coord["y1"] * scale_y)

                # 创建一个透明的覆盖层
                overlay = PILImage.new('RGBA', img.size, (0, 0, 0, 0))
                draw = ImageDraw.Draw(overlay, 'RGBA')
                # 在覆盖层上绘制透明矩形
                draw.rectangle([x0, y0, x1, y1], fill=color)
                # 合成到原图
                img = PILImage.alpha_composite(img, overlay)

        return img

    def fit_to_window(self):
        """适应窗口大小"""
        if not self.parser:
            return

        # 获取视口大小
        viewport_size = self.scroll_area.viewport().size()
        margin = 20

        # 获取当前页面图像以计算比例（不裁白边）
        raw_img = self.parser.get_page_image(self.current_page, zoom=1.0)
        if not raw_img:
            return

        # 计算适应窗口的缩放比例
        available_width = viewport_size.width() - margin
        available_height = viewport_size.height() - margin

        width_ratio = available_width / raw_img.width
        height_ratio = available_height / raw_img.height
        scale = min(width_ratio, height_ratio)

        # 转换为百分比（基于1.5基准缩放）
        zoom_percent = int(scale * 100 / 1.5 * 100)
        zoom_percent = max(25, min(300, zoom_percent))

        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(zoom_percent)
        self.zoom_value_label.setText(f"{zoom_percent}%")
        self.zoom_slider.blockSignals(False)

        # 使用自定义缩放模式
        self._use_fit_zoom = True
        self.show_page(self.current_page)

    def actual_size(self):
        """实际大小(100%)"""
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(100)
        self.zoom_value_label.setText("100%")
        self.zoom_slider.blockSignals(False)
        if self.parser:
            self.show_page(self.current_page)

    def rotate_left(self):
        """向左旋转90度"""
        self.rotation_angle = (self.rotation_angle - 90) % 360
        if self.parser:
            self.show_page(self.current_page)

    def rotate_right(self):
        """向右旋转90度"""
        self.rotation_angle = (self.rotation_angle + 90) % 360
        if self.parser:
            self.show_page(self.current_page)

    def toggle_binarize(self):
        """切换OCR二值化"""
        self.binarize_enabled = not self.binarize_enabled
        # 更新按钮外观
        if self.binarize_enabled:
            self.binarize_btn.setStyleSheet("background-color: #4CAF50;")
        else:
            self.binarize_btn.setStyleSheet("")
        # 刷新显示
        if self.parser:
            self.show_page(self.current_page)

    def toggle_crop_white(self):
        """切换裁剪白边"""
        self.crop_white_enabled = not self.crop_white_enabled
        # 更新按钮外观
        if self.crop_white_enabled:
            self.crop_white_btn.setStyleSheet("background-color: #4CAF50;")
        else:
            self.crop_white_btn.setStyleSheet("")
        # 刷新显示
        if self.parser:
            self.show_page(self.current_page)

    def _apply_binarize(self, img: Image.Image) -> Image.Image:
        """对图像进行二值化处理"""
        # 转换为灰度图
        if img.mode != 'L':
            gray = img.convert('L')
        else:
            gray = img
        # 转换为numpy数组
        img_array = np.array(gray)
        # 使用Otsu方法计算阈值
        threshold = np.mean(img_array)
        # 二值化
        img_array = (img_array > threshold) * 255
        return Image.fromarray(img_array.astype(np.uint8))

    def resizeEvent(self, event):
        """窗口大小改变时，如果当前是100%缩放，重新计算并更新"""
        if self.zoom_slider.value() == 100 and self.parser and self.pixmap:
            self.show_page(self.current_page)
        # 更新loading覆盖层大小
        if hasattr(self, "loading_overlay"):
            self.loading_overlay.setFixedSize(self.size())
        super().resizeEvent(event)

    def _crop_white_margins(self, img):
        """裁切图片四周的白边，并保存偏移量"""
        import numpy as np

        try:
            # 确保转换为RGB模式
            if img.mode != 'RGB':
                img = img.convert('RGB')

            img_array = np.array(img)

            if len(img_array.shape) == 3 and img_array.shape[2] == 4:
                img_array = img_array[:, :, :3]

            white_threshold = 250
            white_mask = np.all(img_array >= white_threshold, axis=2)
            non_white_rows = np.any(~white_mask, axis=1)
            non_white_cols = np.any(~white_mask, axis=0)

            rows = np.where(non_white_rows)[0]
            cols = np.where(non_white_cols)[0]

            if len(rows) == 0 or len(cols) == 0:
                # 全白图像，不裁剪，偏移量为0
                self._crop_offset = (0, 0)
                return img

            top, bottom = rows[0], rows[-1]
            left, right = cols[0], cols[-1]

            # 保存切边偏移量（用于字段标记坐标转换）
            self._crop_offset = (left, top)

            cropped = img.crop((left, top, right + 1, bottom + 1))
            return cropped
        except Exception:
            self._crop_offset = (0, 0)
            return img

    def _on_ocr_selection(self, bbox: Tuple[int, int, int, int]):
        """OCR框选回调 - 弹出对话框"""
        if not self.pixmap:
            return

        self.loading_overlay.show_loading("正在OCR识别...")

        # 记录调试信息
        debug_logger.info(f"=== OCR框选调试 ===")
        debug_logger.info(f"原始框选坐标: bbox={bbox}")

        # 直接使用显示的pixmap进行OCR，这样图像完全一致
        # 坐标无需转换（比例是1:1）
        display_width = self.pixmap.width()
        display_height = self.pixmap.height()

        debug_logger.info(f"显示/OCR图像尺寸: {display_width}x{display_height}")

        # 确保坐标有效
        x1 = max(0, min(bbox[0], display_width - 1))
        y1 = max(0, min(bbox[1], display_height - 1))
        x2 = max(0, min(bbox[2], display_width))
        y2 = max(0, min(bbox[3], display_height))

        debug_logger.info(f"裁剪坐标: x1={x1}, y1={y1}, x2={x2}, y2={y2}")
        debug_logger.info(f"框选区域大小: width={x2-x1}, height={y2-y1}")

        crop_bbox = (x1, y1, x2, y2)

        cropped_pixmap = None  # 裁切区域图像
        # 将QPixmap转换为PIL Image进行OCR - 使用临时文件
        try:
            import tempfile

            # 保存到临时文件
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                temp_path = tmp.name

            # 保存pixmap到临时文件
            self.pixmap.save(temp_path, "PNG")

            # 从文件加载为PIL图像
            pil_img = Image.open(temp_path)

            # 裁剪
            cropped = pil_img.crop(crop_bbox)

            # 转换为QPixmap用于对话框显示
            buffer = BytesIO()
            cropped.save(buffer, format="PNG")
            buffer.seek(0)
            cropped_pixmap = QPixmap()
            cropped_pixmap.loadFromData(buffer.getvalue())

            # 保存调试图像
            debug_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "debug_ocr")
            os.makedirs(debug_dir, exist_ok=True)
            debug_path = os.path.join(debug_dir, f"ocr_debug_{int(time.time())}.png")
            cropped.save(debug_path)
            debug_logger.info(f"调试图像已保存: {debug_path}")
            debug_logger.info(f"裁剪图像尺寸: {cropped.width}x{cropped.height}")

            # OCR识别
            text = ocr_image_region(cropped, (0, 0, cropped.width, cropped.height), self.binarize_enabled)

            # 清理临时文件
            try:
                os.unlink(temp_path)
            except:
                pass
        except Exception as e:
            import traceback
            debug_logger.info(f"OCR处理失败: {e}")
            debug_logger.info(traceback.format_exc())
            text = "OCR处理失败"

        self.loading_overlay.hide_loading()

        # 弹出对话框
        dialog = OCRResultDialog(text if text else "未识别到文字", self, cropped_pixmap)
        dialog.exec()

    def cleanup(self):
        """清理资源"""
        if self.parser:
            self.parser.close()
            self.parser = None


class ExcelPreviewWidget(QWidget):
    """Excel预览组件"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.highlight_column: Optional[int] = None
        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        toolbar = QHBoxLayout()
        self.goto_highlight_btn = QPushButton("📍一般贸易")
        self.goto_highlight_btn.setToolTip("跳转到「一般贸易」列")
        self.goto_highlight_btn.setVisible(False)
        self.goto_highlight_btn.setMaximumWidth(100)
        self.goto_highlight_btn.clicked.connect(self._goto_highlight_column)
        toolbar.addWidget(self.goto_highlight_btn)

        toolbar.addStretch()

        self.info_label = QLabel("请选择Excel文件进行预览")
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        toolbar.addWidget(self.info_label, stretch=1)

        layout.addLayout(toolbar)

        self.table = QTableWidget()
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(True)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        layout.addWidget(self.table)

        self.loading_overlay = LoadingOverlay(self)
        self.loading_overlay.setFixedSize(self.size())

    def _goto_highlight_column(self):
        """跳转到高亮列"""
        if self.highlight_column is not None and self.highlight_column < self.table.columnCount():
            self.table.scrollToItem(
                self.table.item(0, self.highlight_column),
                QAbstractItemView.ScrollHint.PositionAtCenter
            )

    def load_excel(self, excel_path: str, highlight_keywords: List[str] = None):
        """智能加载Excel预览 - 只加载有内容的区域

        Args:
            excel_path: Excel文件路径
            highlight_keywords: 需要高亮的列名关键词列表（如["一般贸易"]）
        """
        ext = os.path.splitext(excel_path)[1].lower()

        # .xls 使用 xlrd，.xlsx/.xlsm 使用 openpyxl
        if ext == ".xls":
            self._load_xls(excel_path, highlight_keywords)
        else:
            self._load_xlsx(excel_path, highlight_keywords)

    def _load_xls(self, excel_path: str, highlight_keywords: List[str] = None):
        """使用 xlrd 加载 .xls 文件"""
        self.loading_overlay.show_loading("正在加载Excel...")

        if not HAS_XLRD:
            self.info_label.setText("需要安装xlrd库才能预览.xls文件")
            self.table.setVisible(False)
            self.loading_overlay.hide_loading()
            return

        self.info_label.setText("加载中...")
        self.info_label.setVisible(True)
        self.table.setVisible(False)
        QApplication.processEvents()

        try:
            workbook = xlrd.open_workbook(excel_path)
            worksheet = workbook.sheet_by_index(0)

            rows = worksheet.nrows
            cols = worksheet.ncols

            if rows == 0 or cols == 0:
                self.info_label.setText("Excel文件为空")
                self.table.setVisible(False)
                self.loading_overlay.hide_loading()
                return

            # 获取表头
            headers = []
            for c in range(cols):
                val = worksheet.cell_value(0, c)
                headers.append(str(val) if val != "" else f"列{c + 1}")

            # 查找高亮列
            self.highlight_column = None
            if highlight_keywords:
                for col_idx, header in enumerate(headers):
                    header_str = str(header) if header else ""
                    for keyword in highlight_keywords:
                        if keyword.lower() in header_str.lower():
                            self.highlight_column = col_idx
                            break
                    if self.highlight_column is not None:
                        break

            self.goto_highlight_btn.setVisible(self.highlight_column is not None)

            # 填充表格
            preview_rows = rows - 1  # 减去表头
            preview_cols = cols

            self.table.setRowCount(preview_rows)
            self.table.setColumnCount(preview_cols)
            self.table.setHorizontalHeaderLabels(headers)

            highlight_bg = QColor(255, 243, 205)
            highlight_fg = QColor(133, 100, 4)

            for row_idx in range(1, rows):
                for col_idx in range(cols):
                    val = worksheet.cell_value(row_idx, col_idx)
                    item = QTableWidgetItem(str(val) if val != "" else "")
                    if self.highlight_column is not None and col_idx == self.highlight_column:
                        item.setBackground(highlight_bg)
                        item.setForeground(highlight_fg)
                        font = item.font()
                        font.setBold(True)
                        item.setFont(font)
                    self.table.setItem(row_idx - 1, col_idx, item)
                self.table.resizeRowToContents(row_idx - 1)
                if self.table.rowHeight(row_idx - 1) < 30:
                    self.table.setRowHeight(row_idx - 1, 30)
                if row_idx % 200 == 0:
                    QApplication.processEvents()

            for col in range(min(preview_cols, 15)):
                self.table.resizeColumnToContents(col)
                if self.table.columnWidth(col) < 80:
                    self.table.setColumnWidth(col, 80)
                if self.table.columnWidth(col) > 300:
                    self.table.setColumnWidth(col, 300)

            info_text = f"已加载 {preview_rows} 行 x {preview_cols} 列"
            if self.highlight_column is not None:
                info_text += f" | 已标记「{headers[self.highlight_column]}」列"
            self.info_label.setText(info_text)
            self.info_label.setVisible(False)
            self.table.setVisible(True)
            self.loading_overlay.hide_loading()

        except Exception as e:
            self.info_label.setText(f"加载Excel失败: {str(e)}")
            self.table.setVisible(False)
            self.loading_overlay.hide_loading()

    def _load_xlsx(self, excel_path: str, highlight_keywords: List[str] = None):
        """使用 openpyxl 加载 .xlsx/.xlsm 文件"""
        self.loading_overlay.show_loading("正在加载Excel...")

        if not HAS_OPENPYXL:
            self.info_label.setText("需要安装openpyxl库才能预览Excel")
            self.table.setVisible(False)
            self.loading_overlay.hide_loading()
            return

        self.info_label.setText("加载中...")
        self.info_label.setVisible(True)
        self.table.setVisible(False)
        QApplication.processEvents()

        try:
            import pandas as pd
            from openpyxl import load_workbook

            df = pd.read_excel(excel_path, header=None, dtype=str)
            df = df.dropna(how="all")
            df = df.dropna(axis=1, how="all")

            if df.empty:
                self.info_label.setText("Excel文件为空")
                self.table.setVisible(False)
                self.loading_overlay.hide_loading()
                return

            first_row = int(df.index.min())
            last_row = int(df.index.max())
            first_col = int(df.columns.min())
            last_col = int(df.columns.max())

            wb = load_workbook(excel_path, data_only=True)
            ws = wb.active

            merged_map = {}
            for merged_range in ws.merged_cells.ranges:
                min_r = merged_range.min_row - 1
                max_r = merged_range.max_row - 1
                min_c = merged_range.min_col - 1
                max_c = merged_range.max_col - 1
                for r in range(min_r, max_r + 1):
                    for c in range(min_c, max_c + 1):
                        merged_map[(r, c)] = (min_r, min_c)

            def get_cell_value(row, col):
                if (row, col) in merged_map:
                    actual_r, actual_c = merged_map[(row, col)]
                    return ws.cell(actual_r + 1, actual_c + 1).value
                return ws.cell(row + 1, col + 1).value

            headers = []
            for c in range(first_col, last_col + 1):
                val = get_cell_value(first_row, c)
                headers.append(str(val) if val is not None else f"列{c + 1}")

            self.highlight_column = None
            if highlight_keywords:
                for col_idx, header in enumerate(headers):
                    header_str = str(header) if header else ""
                    for keyword in highlight_keywords:
                        if keyword.lower() in header_str.lower():
                            self.highlight_column = col_idx
                            break
                    if self.highlight_column is not None:
                        break

            self.goto_highlight_btn.setVisible(self.highlight_column is not None)

            rows_data = []
            for r in range(first_row, last_row + 1):
                row_data = []
                for c in range(first_col, last_col + 1):
                    val = get_cell_value(r, c)
                    row_data.append(str(val) if val is not None else "")
                rows_data.append(row_data)
                if (r - first_row) % 200 == 0:
                    QApplication.processEvents()

            wb.close()

            preview_rows = len(rows_data)
            preview_cols = len(headers)

            self.table.setRowCount(preview_rows)
            self.table.setColumnCount(preview_cols)
            self.table.setHorizontalHeaderLabels(headers)

            highlight_bg = QColor(255, 243, 205)
            highlight_fg = QColor(133, 100, 4)

            for row_idx, row in enumerate(rows_data):
                for col_idx, value in enumerate(row):
                    item = QTableWidgetItem(value)
                    if self.highlight_column is not None and col_idx == self.highlight_column:
                        item.setBackground(highlight_bg)
                        item.setForeground(highlight_fg)
                        font = item.font()
                        font.setBold(True)
                        item.setFont(font)
                    self.table.setItem(row_idx, col_idx, item)
                self.table.resizeRowToContents(row_idx)
                if self.table.rowHeight(row_idx) < 30:
                    self.table.setRowHeight(row_idx, 30)

            for col in range(min(preview_cols, 15)):
                self.table.resizeColumnToContents(col)
                if self.table.columnWidth(col) < 80:
                    self.table.setColumnWidth(col, 80)
                if self.table.columnWidth(col) > 300:
                    self.table.setColumnWidth(col, 300)

            info_text = f"已加载 {preview_rows} 行 x {preview_cols} 列"
            if self.highlight_column is not None:
                info_text += f" | 已标记「{headers[self.highlight_column]}」列"
            self.info_label.setText(info_text)
            self.info_label.setVisible(False)
            self.table.setVisible(True)
            self.loading_overlay.hide_loading()

        except Exception as e:
            self.info_label.setText(f"加载Excel失败: {str(e)}")
            self.table.setVisible(False)
            self.loading_overlay.hide_loading()


class ImagePreviewWidget(QWidget):
    """图片预览组件"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_image: Optional[str] = None
        self.original_pixmap: Optional[QPixmap] = None
        self.pixmap = None
        self.dragging = False
        self.last_pos = None
        self.original_image: Optional[Image.Image] = None  # 原始PIL图像
        self._scale_factor = 1.0  # 当前显示缩放比例
        self.rotation_angle: int = 0  # 旋转角度（0, 90, 180, 270）
        self.binarize_enabled: bool = False  # OCR二值化开关
        self.crop_white_enabled: bool = True  # 裁剪白边开关

        # 缩放节流定时器
        from PySide6.QtCore import QTimer
        self._zoom_timer = QTimer()
        self._zoom_timer.setSingleShot(True)
        self._zoom_timer.timeout.connect(self._do_zoom_render)
        self._pending_zoom_value = None

        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # 滚动区域
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.scroll_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("background-color: #2a2a2a;")
        self.image_label.setMinimumSize(400, 500)
        self.image_label.setText(
            "请选择图片文件进行预览\n\n💡 提示: 按住 Shift + 鼠标拖动 选择区域进行OCR识别"
        )
        self.image_label.setScaledContents(False)
        self.scroll_area.setWidget(self.image_label)

        # OCR选择覆盖层
        self.ocr_overlay = OCRSelectionOverlay(self.image_label)
        self.ocr_overlay.setFixedSize(self.image_label.size())
        self.ocr_overlay.selection_made.connect(self._on_ocr_selection)

        # 安装事件过滤器
        viewport = self.scroll_area.viewport()
        if viewport:
            viewport.installEventFilter(self)
            viewport.setMouseTracking(True)
        self.image_label.installEventFilter(self)
        self.image_label.setMouseTracking(True)

        layout.addWidget(self.scroll_area)

        # Loading覆盖层
        self.loading_overlay = LoadingOverlay(self)
        self.loading_overlay.setFixedSize(self.size())

        # 控制栏
        control_layout = QHBoxLayout()

        self.zoom_label = QLabel("缩放:")
        self.zoom_minus_btn = QPushButton("−")
        self.zoom_minus_btn.setToolTip("缩小")
        self.zoom_minus_btn.setMaximumWidth(30)
        self.zoom_minus_btn.clicked.connect(lambda: self._zoom_by_button(-5))
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setMinimum(10)
        self.zoom_slider.setMaximum(300)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setSingleStep(5)
        self.zoom_slider.setPageStep(20)
        self.zoom_slider.setMinimumWidth(200)
        self.zoom_plus_btn = QPushButton("+")
        self.zoom_plus_btn.setToolTip("放大")
        self.zoom_plus_btn.setMaximumWidth(30)
        self.zoom_plus_btn.clicked.connect(lambda: self._zoom_by_button(5))
        self.zoom_value_label = QLabel("100%")
        self.zoom_value_label.setMinimumWidth(50)

        self.fit_btn = QPushButton("⛶")
        self.fit_btn.setToolTip("适应窗口")
        self.fit_btn.setMaximumWidth(35)
        self.fit_btn.clicked.connect(self.fit_to_window)

        self.actual_btn = QPushButton("1:1")
        self.actual_btn.setToolTip("实际大小")
        self.actual_btn.setMaximumWidth(40)
        self.actual_btn.clicked.connect(self.actual_size)

        # 拖动时只更新标签，点击轨道/滚轮时重新渲染
        self._slider_dragging = False  # 拖动状态标志
        self.zoom_slider.sliderPressed.connect(lambda: setattr(self, '_slider_dragging', True))
        self.zoom_slider.sliderMoved.connect(self._on_zoom_slider_moved)
        self.zoom_slider.valueChanged.connect(self._on_zoom_value_changed)
        self.zoom_slider.sliderReleased.connect(self._on_zoom_slider_released)

        control_layout.addWidget(self.zoom_label)
        control_layout.addWidget(self.zoom_minus_btn)
        control_layout.addWidget(self.zoom_slider)
        control_layout.addWidget(self.zoom_plus_btn)
        control_layout.addWidget(self.zoom_value_label)
        control_layout.addStretch()
        control_layout.addWidget(self.fit_btn)
        control_layout.addWidget(self.actual_btn)

        # 旋转控制
        self.rotate_label = QLabel("旋转:")
        self.rotate_left_btn = QPushButton("↺")
        self.rotate_left_btn.setToolTip("左转90°")
        self.rotate_left_btn.setMaximumWidth(35)
        self.rotate_left_btn.clicked.connect(self.rotate_left)
        self.rotate_right_btn = QPushButton("↻")
        self.rotate_right_btn.setToolTip("右转90°")
        self.rotate_right_btn.setMaximumWidth(35)
        self.rotate_right_btn.clicked.connect(self.rotate_right)

        # OCR二值化开关
        self.binarize_btn = QPushButton("▓")
        self.binarize_btn.setToolTip("OCR二值化")
        self.binarize_btn.setMaximumWidth(35)
        self.binarize_btn.setCheckable(True)
        self.binarize_btn.clicked.connect(self.toggle_binarize)

        # 裁剪白边开关
        self.crop_white_btn = QPushButton("⬜")
        self.crop_white_btn.setToolTip("裁剪白边")
        self.crop_white_btn.setMaximumWidth(35)
        self.crop_white_btn.setCheckable(True)
        self.crop_white_btn.setChecked(True)  # 默认开启
        self.crop_white_btn.clicked.connect(self.toggle_crop_white)

        control_layout.addWidget(self.rotate_label)
        control_layout.addWidget(self.rotate_left_btn)
        control_layout.addWidget(self.rotate_right_btn)
        control_layout.addWidget(self.binarize_btn)
        control_layout.addWidget(self.crop_white_btn)

        layout.addLayout(control_layout)

    def _on_ocr_selection(self, bbox: Tuple[int, int, int, int]):
        """OCR框选回调 - 直接使用显示图像进行OCR"""
        if not self.pixmap:
            return

        self.loading_overlay.show_loading("正在OCR识别...")

        # 记录调试信息
        debug_logger.info(f"=== OCR框选调试(Image) ===")
        debug_logger.info(f"原始框选坐标: bbox={bbox}")

        # 直接使用显示的pixmap进行OCR，坐标无需转换（1:1）
        display_width = self.pixmap.width()
        display_height = self.pixmap.height()

        debug_logger.info(f"显示/OCR图像尺寸: {display_width}x{display_height}")

        # 确保坐标有效
        x1 = max(0, min(bbox[0], display_width - 1))
        y1 = max(0, min(bbox[1], display_height - 1))
        x2 = max(0, min(bbox[2], display_width))
        y2 = max(0, min(bbox[3], display_height))

        debug_logger.info(f"裁剪坐标: x1={x1}, y1={y1}, x2={x2}, y2={y2}")
        debug_logger.info(f"框选区域大小: width={x2-x1}, height={y2-y1}")

        crop_bbox = (x1, y1, x2, y2)

        cropped_pixmap = None
        # 将QPixmap转换为PIL Image进行OCR
        try:
            import tempfile

            # 保存到临时文件
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                temp_path = tmp.name

            # 保存pixmap到临时文件
            self.pixmap.save(temp_path, "PNG")

            # 从文件加载为PIL图像
            pil_img = Image.open(temp_path)

            # 裁剪
            cropped = pil_img.crop(crop_bbox)

            # 转换为QPixmap用于对话框显示
            buffer = BytesIO()
            cropped.save(buffer, format="PNG")
            buffer.seek(0)
            cropped_pixmap = QPixmap()
            cropped_pixmap.loadFromData(buffer.getvalue())

            # 保存调试图像
            debug_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "debug_ocr")
            os.makedirs(debug_dir, exist_ok=True)
            debug_path = os.path.join(debug_dir, f"ocr_debug_img_{int(time.time())}.png")
            cropped.save(debug_path)
            debug_logger.info(f"调试图像已保存: {debug_path}")
            debug_logger.info(f"裁剪图像尺寸: {cropped.width}x{cropped.height}")

            # OCR识别
            text = ocr_image_region(cropped, (0, 0, cropped.width, cropped.height), self.binarize_enabled)

            # 清理临时文件
            try:
                os.unlink(temp_path)
            except:
                pass
        except Exception as e:
            import traceback
            debug_logger.info(f"OCR处理失败: {e}")
            debug_logger.info(traceback.format_exc())
            text = "OCR处理失败"

        self.loading_overlay.hide_loading()

        # 弹出对话框
        dialog = OCRResultDialog(text if text else "未识别到文字", self, cropped_pixmap)
        dialog.exec()

    def wheelEvent(self, event: QWheelEvent):
        """滚轮事件 - Ctrl+滚轮缩放"""
        modifiers = event.modifiers()
        if modifiers == Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self._zoom_by_button(10)
            else:
                self._zoom_by_button(-10)
            event.accept()
        else:
            super().wheelEvent(event)

    def eventFilter(self, obj, event):
        """处理鼠标拖拽"""
        is_viewport = obj == self.scroll_area.viewport()
        is_image_label = obj == self.image_label

        if (is_viewport or is_image_label) and self.pixmap:
            event_type = event.type()

            if event_type == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self.dragging = True
                    global_pos = event.globalPosition().toPoint()
                    viewport_pos = self.scroll_area.viewport().mapFromGlobal(global_pos)
                    self.last_pos = viewport_pos
                    self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
                    return True

            elif event_type == QEvent.Type.MouseMove:
                if self.dragging and self.last_pos:
                    global_pos = event.globalPosition().toPoint()
                    viewport_pos = self.scroll_area.viewport().mapFromGlobal(global_pos)
                    delta = viewport_pos - self.last_pos

                    h_bar = self.scroll_area.horizontalScrollBar()
                    v_bar = self.scroll_area.verticalScrollBar()

                    if h_bar and h_bar.minimum() != h_bar.maximum():
                        h_bar.setValue(h_bar.value() - delta.x())
                    if v_bar and v_bar.minimum() != v_bar.maximum():
                        v_bar.setValue(v_bar.value() - delta.y())

                    self.last_pos = viewport_pos
                    return True

            elif event_type == QEvent.Type.MouseButtonRelease:
                if event.button() == Qt.MouseButton.LeftButton:
                    self.dragging = False
                    self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
                    return True

        return super().eventFilter(obj, event)

    def load_image(self, image_path: str):
        """加载图片"""
        self.loading_overlay.show_loading("正在加载图片...")

        self.current_image = image_path
        self.rotation_angle = 0  # 重置旋转角度
        self.image_label.clear()
        self.image_label.setText("加载中...")

        try:
            debug_logger.info(f"=== 图片加载调试 ===")
            debug_logger.info(f"图片路径: {image_path}")

            # 保存原始PIL图像用于OCR
            self.original_image = Image.open(image_path)
            debug_logger.info(f"原始图像模式: {self.original_image.mode}, 尺寸: {self.original_image.size}")

            # 应用二值化（如果启用）
            if self.binarize_enabled:
                debug_logger.info(f"应用二值化...")
                self.original_image = self._apply_binarize(self.original_image)
                debug_logger.info(f"二值化后模式: {self.original_image.mode}")

            self.original_pixmap = QPixmap(image_path)
            if self.original_pixmap.isNull():
                self.image_label.setText(
                    f"无法加载图片: {os.path.basename(image_path)}"
                )
                self.original_pixmap = None
                self.pixmap = None
                self.loading_overlay.hide_loading()
                return

            # 裁剪白边（仅用于显示）
            if self.crop_white_enabled:
                debug_logger.info(f"应用裁剪白边...")
                debug_logger.info(f"裁剪前图像类型: {type(self.original_image)}")
                self.original_image = self._crop_white_margins(self.original_image)
                debug_logger.info(f"裁剪后尺寸: {self.original_image.size}")

            # 应用二值化到pixmap（如果启用）
            if self.binarize_enabled:
                # 将QPixmap转换为PIL，处理后再转回
                pil_img = self.original_image.copy()
                buffer = BytesIO()
                pil_img.save(buffer, format="PNG")
                buffer.seek(0)
                self.original_pixmap = QPixmap()
                self.original_pixmap.loadFromData(buffer.getvalue())

            # 自动适应窗口
            self.fit_to_window()
            debug_logger.info(f"图片加载成功")

        except Exception as e:
            import traceback
            debug_logger.info(f"图片加载失败: {e}")
            debug_logger.info(traceback.format_exc())
            self.image_label.setText(f"加载图片失败: {str(e)}")
            self.original_pixmap = None
            self.pixmap = None

        self.loading_overlay.hide_loading()

    def _on_zoom_slider_moved(self, value: int):
        """缩放滑块拖动时只更新标签"""
        self.zoom_value_label.setText(f"{value}%")

    def _on_zoom_value_changed(self, value: int):
        """缩放值改变时重新渲染（点击轨道/滚轮时触发，拖动时不渲染）"""
        self.zoom_value_label.setText(f"{value}%")
        # 拖动中不渲染，等松开后再渲染
        if not self._slider_dragging:
            self._apply_zoom(value / 100.0)

    def _on_zoom_slider_released(self):
        """缩放滑块松开时应用缩放"""
        self._slider_dragging = False
        self._apply_zoom(self.zoom_slider.value() / 100.0)

    def _zoom_by_button(self, delta: int):
        """缩放按钮点击/滚轮 - 使用节流"""
        new_value = self.zoom_slider.value() + delta
        new_value = max(10, min(300, new_value))  # 限制范围
        self.zoom_slider.blockSignals(True)  # 暂时阻止信号
        self.zoom_slider.setValue(new_value)
        self.zoom_slider.blockSignals(False)
        self.zoom_value_label.setText(f"{new_value}%")
        # 节流：100ms内只渲染最后一次
        self._pending_zoom_value = new_value
        self._zoom_timer.start(100)

    def _do_zoom_render(self):
        """执行实际的缩放渲染（由定时器触发）"""
        if self._pending_zoom_value is not None:
            self._apply_zoom(self._pending_zoom_value / 100.0)
            self._pending_zoom_value = None

    def on_zoom_changed(self, value: int):
        """缩放改变"""
        self.zoom_value_label.setText(f"{value}%")
        self._apply_zoom(value / 100.0)

    def _apply_zoom(self, scale: float):
        """应用缩放"""
        if not self.original_pixmap:
            return

        new_width = int(self.original_pixmap.width() * scale)
        new_height = int(self.original_pixmap.height() * scale)

        if new_width > 0 and new_height > 0:
            self.pixmap = self.original_pixmap.scaled(
                new_width,
                new_height,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.image_label.setPixmap(self.pixmap)
            self.image_label.setFixedSize(self.pixmap.size())
            # 同步OCR覆盖层大小
            self.ocr_overlay.setFixedSize(self.image_label.size())

    def fit_to_window(self):
        """适应窗口大小"""
        if not self.original_pixmap:
            return

        viewport_size = self.scroll_area.viewport().size()
        margin = 20

        available_width = viewport_size.width() - margin
        available_height = viewport_size.height() - margin

        width_ratio = available_width / self.original_pixmap.width()
        height_ratio = available_height / self.original_pixmap.height()
        scale = min(width_ratio, height_ratio, 1.0)  # 不超过100%

        zoom_percent = int(scale * 100)
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(zoom_percent)
        self.zoom_value_label.setText(f"{zoom_percent}%")
        self.zoom_slider.blockSignals(False)

        self._apply_zoom(scale)

    def actual_size(self):
        """实际大小(100%)"""
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(100)
        self.zoom_value_label.setText("100%")
        self.zoom_slider.blockSignals(False)
        self._apply_zoom(1.0)

    def rotate_left(self):
        """向左旋转90度（逆时针）"""
        self.rotation_angle = (self.rotation_angle + 90) % 360
        self._apply_rotation()

    def rotate_right(self):
        """向右旋转90度（顺时针）"""
        self.rotation_angle = (self.rotation_angle - 90) % 360
        self._apply_rotation()

    def toggle_binarize(self):
        """切换OCR二值化"""
        self.binarize_enabled = not self.binarize_enabled
        # 更新按钮外观
        if self.binarize_enabled:
            self.binarize_btn.setStyleSheet("background-color: #4CAF50;")
        else:
            self.binarize_btn.setStyleSheet("")
        # 刷新显示
        if self.current_image:
            self.load_image(self.current_image)

    def toggle_crop_white(self):
        """切换裁剪白边"""
        self.crop_white_enabled = not self.crop_white_enabled
        # 更新按钮外观
        if self.crop_white_enabled:
            self.crop_white_btn.setStyleSheet("background-color: #4CAF50;")
        else:
            self.crop_white_btn.setStyleSheet("")
        # 刷新显示
        if self.current_image:
            self.load_image(self.current_image)

    def _crop_white_margins(self, img):
        """裁切图片四周的白边"""
        import numpy as np

        try:
            # 确保转换为RGB模式
            if img.mode != 'RGB':
                img = img.convert('RGB')

            img_array = np.array(img)

            if len(img_array.shape) == 3 and img_array.shape[2] == 4:
                img_array = img_array[:, :, :3]

            white_threshold = 250
            white_mask = np.all(img_array >= white_threshold, axis=2)
            non_white_rows = np.any(~white_mask, axis=1)
            non_white_cols = np.any(~white_mask, axis=0)

            rows = np.where(non_white_rows)[0]
            cols = np.where(non_white_cols)[0]

            if len(rows) == 0 or len(cols) == 0:
                return img

            top, bottom = rows[0], rows[-1]
            left, right = cols[0], cols[-1]

            cropped = img.crop((left, top, right + 1, bottom + 1))
            return cropped
        except Exception:
            return img

    def _apply_binarize(self, img: Image.Image) -> Image.Image:
        """对图像进行二值化处理"""
        # 转换为灰度图
        if img.mode != 'L':
            gray = img.convert('L')
        else:
            gray = img
        # 转换为numpy数组
        img_array = np.array(gray)
        # 使用均值计算阈值
        threshold = np.mean(img_array)
        # 二值化
        img_array = (img_array > threshold) * 255
        return Image.fromarray(img_array.astype(np.uint8))

    def _apply_rotation(self):
        """应用旋转"""
        if not self.original_image:
            return
        # 使用PIL进行旋转
        rotated_image = self.original_image.rotate(-self.rotation_angle, expand=True)
        # 转换为QPixmap，并更新original_pixmap
        buffer = BytesIO()
        rotated_image.save(buffer, format="PNG")
        buffer.seek(0)
        self.original_pixmap = QPixmap()
        self.original_pixmap.loadFromData(buffer.getvalue())
        # 应用缩放
        self._apply_zoom(self.zoom_slider.value() / 100.0)

    def resizeEvent(self, event):
        """窗口大小改变"""
        # 更新loading覆盖层大小
        if hasattr(self, "loading_overlay"):
            self.loading_overlay.setFixedSize(self.size())
        super().resizeEvent(event)

    def cleanup(self):
        """清理资源"""
        self.original_pixmap = None
        self.pixmap = None


class PlaceholderWidget(QWidget):
    """占位页 - 文件列表为空时显示"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        content = QLabel()
        content.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.setStyleSheet("""
            QLabel {
                color: #666;
                font-size: 14px;
                line-height: 1.8;
            }
        """)
        content.setText(
            "💡 点击「导入压缩包」开始筛选\n\n"
            "💡 PDF预览小技巧：\n"
            "• 按住 Shift + 鼠标拖动 选择区域进行OCR识别\n"
            "• Ctrl + 滚轮 缩放页面\n"
            "• 鼠标拖拽 平移页面"
        )
        layout.addWidget(content)


class UnsupportedPreviewWidget(QWidget):
    """不支持的文件预览组件"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_file = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.icon_label = QLabel("📄")
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = self.icon_label.font()
        font.setPointSize(48)
        self.icon_label.setFont(font)

        self.msg_label = QLabel("暂不支持此文件格式")
        self.msg_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.msg_label.setStyleSheet("font-size: 16px; color: #666;")

        self.filename_label = QLabel("")
        self.filename_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.filename_label.setStyleSheet("font-size: 14px; color: #999;")

        self.open_btn = QPushButton("用系统程序打开")
        self.open_btn.clicked.connect(self._open_with_system)

        layout.addWidget(self.icon_label)
        layout.addWidget(self.msg_label)
        layout.addWidget(self.filename_label)
        layout.addSpacing(20)
        layout.addWidget(self.open_btn)
        layout.addStretch()

    def load_file(self, file_path: str):
        """加载文件信息"""
        self.current_file = file_path
        filename = os.path.basename(file_path)
        self.filename_label.setText(filename)

    def _open_with_system(self):
        """用系统默认程序打开文件"""
        if self.current_file and os.path.exists(self.current_file):
            try:
                import platform
                if platform.system() == "Windows":
                    os.startfile(self.current_file)
                else:
                    import subprocess
                    subprocess.run(["open", self.current_file] if platform.system() == "Darwin" else ["xdg-open", self.current_file])
            except Exception as e:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(self, "打开失败", f"无法打开文件: {str(e)}")


class PreviewWidget(QWidget):
    """预览组件包装器 - 根据文件类型切换预览"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.stacked_widget = QStackedWidget()

        self.placeholder = PlaceholderWidget()
        self.pdf_preview = PDFPreviewWidget()
        self.excel_preview = ExcelPreviewWidget()
        self.image_preview = ImagePreviewWidget()
        self.unsupported_preview = UnsupportedPreviewWidget()

        self.stacked_widget.addWidget(self.placeholder)  # index 0
        self.stacked_widget.addWidget(self.pdf_preview)  # index 1
        self.stacked_widget.addWidget(self.excel_preview)  # index 2
        self.stacked_widget.addWidget(self.image_preview)  # index 3
        self.stacked_widget.addWidget(self.unsupported_preview)  # index 4

        self.stacked_widget.setCurrentIndex(0)

        layout.addWidget(self.stacked_widget)

    def load_file(self, file_path: str, highlight_keywords: List[str] = None):
        """根据文件类型自动切换预览

        Args:
            file_path: 文件路径
            highlight_keywords: Excel预览时需要高亮的列名关键词
        """
        ext = os.path.splitext(file_path)[1].lower()

        if ext == ".pdf":
            self.stacked_widget.setCurrentIndex(1)
            self.pdf_preview.load_pdf(file_path)
        elif ext in {".xlsx", ".xls", ".xlsm"}:
            self.stacked_widget.setCurrentIndex(2)
            self.excel_preview.load_excel(file_path, highlight_keywords)
        elif ext in IMAGE_EXTENSIONS:
            self.stacked_widget.setCurrentIndex(3)
            self.image_preview.load_image(file_path)
        else:
            # 不支持的文件类型，显示系统打开选项
            self.stacked_widget.setCurrentIndex(4)
            self.unsupported_preview.load_file(file_path)

    def clear(self):
        """清空预览，还原到初始状态"""
        self.stacked_widget.setCurrentIndex(0)

        self.pdf_preview.image_label.setText(
            "请选择PDF文件进行预览\n\n💡 提示: 按住 Shift + 鼠标拖动 选择区域进行OCR识别"
        )
        self.pdf_preview.image_label.setPixmap(QPixmap())
        self.pdf_preview.image_label.setMinimumSize(400, 500)
        self.pdf_preview.image_label.setFixedSize(QSize(400, 500))
        self.pdf_preview.pixmap = None
        self.pdf_preview.parser = None
        self.pdf_preview.current_page = 0
        self.pdf_preview.total_pages = 0
        self.pdf_preview.page_label.setText("0/0")
        self.pdf_preview.prev_btn.setEnabled(False)
        self.pdf_preview.next_btn.setEnabled(False)
        self.pdf_preview.ocr_overlay.setFixedSize(QSize(400, 500))

        # Excel预览
        self.excel_preview.table.clear()
        self.excel_preview.table.setRowCount(0)
        self.excel_preview.table.setColumnCount(0)
        self.excel_preview.info_label.setText("请选择Excel文件进行预览")
        self.excel_preview.table.setVisible(False)
        self.excel_preview.info_label.setVisible(True)

        # 图片预览
        self.image_preview.image_label.setText(
            "请选择图片文件进行预览\n\n💡 提示: 按住 Shift + 鼠标拖动 选择区域进行OCR识别"
        )
        self.image_preview.image_label.setPixmap(QPixmap())
        self.image_preview.image_label.setMinimumSize(400, 500)
        self.image_preview.image_label.setFixedSize(QSize(400, 500))
        self.image_preview.pixmap = None
        self.image_preview.original_pixmap = None
        self.image_preview.original_image = None
        # 重置OCR覆盖层大小
        self.image_preview.ocr_overlay.setFixedSize(QSize(400, 500))

    def cleanup(self):
        """清理资源"""
        self.pdf_preview.cleanup()
        self.image_preview.cleanup()
