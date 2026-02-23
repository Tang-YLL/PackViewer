"""文件总览Tab组件"""

import os
from typing import Optional, List

from PySide6.QtCore import Signal, Qt, QFileInfo
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QFileDialog,
    QMessageBox,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QDialog,
    QTextEdit,
    QMenu,
    QApplication,
    QFileIconProvider,
    QLineEdit,
)
from PySide6.QtGui import QIcon, QCursor, QAction, QFont
from PySide6.QtCore import QObject

from core.extractor import ArchiveExtractor, is_archive
from core.pdf_parser import get_pdf_info, PDFParser
from gui.settings import get_settings
from collections import defaultdict

from ..preview import PreviewWidget, LoadingOverlay


class FileTreeEventFilter(QObject):
    """文件树键盘事件过滤器"""

    # 信号：通知父窗口执行操作
    open_file = Signal()
    preview_file = Signal()
    cancel_selection = Signal()
    move_up = Signal()
    move_down = Signal()

    def eventFilter(self, obj, event):
        if event.type() == event.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Return or key == Qt.Key.Key_Enter:
                self.open_file.emit()
                return True
            elif key == Qt.Key.Key_Space:
                self.preview_file.emit()
                return True
            elif key == Qt.Key.Key_Escape:
                self.cancel_selection.emit()
                return True
            elif key == Qt.Key.Key_Up:
                self.move_up.emit()
                return False  # 让TreeWidget处理默认选中行为
            elif key == Qt.Key.Key_Down:
                self.move_down.emit()
                return False  # 让TreeWidget处理默认选中行为
        return super().eventFilter(obj, event)


class FileNameDialog(QDialog):
    """文件名/文件夹名对话框 - 可复制全部"""

    def __init__(self, text: str, parent=None, file_path: str = None):
        super().__init__(parent)
        self.file_path = file_path
        self.setWindowTitle("文件名")
        self.setMinimumSize(500, 200)
        self.init_ui(text)

    def init_ui(self, text: str):
        """初始化UI"""
        layout = QVBoxLayout(self)

        # 说明标签
        hint_label = QLabel("📋 文件名（可选择、复制）：")
        hint_label.setStyleSheet("font-weight: bold; padding: 5px;")
        layout.addWidget(hint_label)

        # 文本编辑区
        self.text_edit = QTextEdit()
        self.text_edit.setPlainText(text)
        self.text_edit.setFont(QFont("", 11))
        self.text_edit.setReadOnly(True)  # 只读
        layout.addWidget(self.text_edit)

        # 按钮区
        btn_layout = QHBoxLayout()

        self.copy_btn = QPushButton("📋 复制全部")
        self.copy_btn.clicked.connect(self._copy_text)

        self.ok_btn = QPushButton("确定")
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self.accept)

        btn_layout.addStretch()
        btn_layout.addWidget(self.copy_btn)
        btn_layout.addWidget(self.ok_btn)

        layout.addLayout(btn_layout)

    def _copy_text(self):
        """复制文本"""
        QApplication.clipboard().setText(self.text_edit.toPlainText())
        self.copy_btn.setText("✅ 已复制!")
        QApplication.processEvents()


class FileOverviewTab(QWidget):
    """标签1: 文件总览 - 压缩包解压和文件预览"""

    # 信号：通知主窗口更新状态
    status_changed = Signal(str)
    path_selected = Signal(str)  # 文件/文件夹路径选中
    files_extracted = Signal(int, int, int, int)  # pdf_count, excel_count, folder_count, other_count

    def __init__(self, parent=None):
        super().__init__(parent)
        self.archive_extractor = ArchiveExtractor()
        self.current_archive: Optional[str] = None
        self.all_file_items: List[QTreeWidgetItem] = []
        self.current_file_index: int = -1
        self.current_file_path: Optional[str] = None

        self.loading_overlay = LoadingOverlay(self)

        # 图标
        self.pdf_icon = None
        self.excel_icon = None
        self._load_icons()

        self.init_ui()

    def _load_icons(self):
        """加载图标"""
        self.icon_provider = QFileIconProvider()

    def _get_file_icon(self, file_path: str) -> QIcon:
        """获取文件图标"""
        info = QFileInfo(file_path)
        return self.icon_provider.icon(info)

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        # 工具栏
        toolbar_layout = QHBoxLayout()
        toolbar_layout.setSpacing(8)

        self.select_btn = QPushButton("📂 选择压缩包")
        self.select_btn.setMaximumWidth(120)
        self.select_btn.clicked.connect(self.select_archive)

        self.clear_btn = QPushButton("✕ 清空")
        self.clear_btn.setMaximumWidth(60)
        self.clear_btn.setToolTip("清空当前压缩包")
        self.clear_btn.clicked.connect(self.clear_archive)

        self.drag_hint = QLabel("💡 拖拽 ZIP/7z/RAR 文件到窗口")
        self.drag_hint.setStyleSheet("color: #888; font-style: italic;")

        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("🔍 搜索文件名...")
        self.search_box.setMinimumWidth(200)
        self.search_box.setMaximumWidth(280)
        self.search_box.textChanged.connect(self._on_search_changed)
        self.search_box.mousePressEvent = self._on_search_box_clicked
        self.search_box.setStyleSheet("""
            QLineEdit {
                padding: 4px 8px;
                border: 1px solid #ccc;
                border-radius: 4px;
                background-color: #fff;
            }
            QLineEdit:focus {
                border: 1px solid #2196F3;
            }
        """)

        self.multi_search_btn = QPushButton("📝")
        self.multi_search_btn.setMaximumWidth(30)
        self.multi_search_btn.setToolTip("多关键词搜索（每行一个）")
        self.multi_search_btn.clicked.connect(self._show_multi_search_dialog)

        self.clear_search_btn = QPushButton("✕")
        self.clear_search_btn.setMaximumWidth(25)
        self.clear_search_btn.setToolTip("清除搜索")
        self.clear_search_btn.setStyleSheet("""
            QPushButton {
                border: none;
                background-color: transparent;
                color: #888;
                font-weight: bold;
            }
            QPushButton:hover {
                color: #f44336;
            }
        """)
        self.clear_search_btn.clicked.connect(self._clear_all_search)
        self.clear_search_btn.hide()

        self.search_box.textChanged.connect(
            lambda text: self.clear_search_btn.setVisible(len(text) > 0 or self._multi_keywords)
        )

        self._multi_keywords: List[str] = []

        self.prev_btn = QPushButton("◀")
        self.prev_btn.setMaximumWidth(35)
        self.prev_btn.clicked.connect(self.prev_file)
        self.prev_btn.setEnabled(False)

        self.next_btn = QPushButton("▶")
        self.next_btn.setMaximumWidth(35)
        self.next_btn.clicked.connect(self.next_file)
        self.next_btn.setEnabled(False)

        self.extract_btn = QPushButton("📄 提取文本")
        self.extract_btn.setMaximumWidth(90)
        self.extract_btn.clicked.connect(self.extract_current_text)
        self.extract_btn.setEnabled(False)

        self.open_btn = QPushButton("🔗 打开文件")
        self.open_btn.setMaximumWidth(90)
        self.open_btn.clicked.connect(self.open_current_file)
        self.open_btn.setEnabled(False)

        toolbar_layout.addWidget(self.select_btn)
        toolbar_layout.addWidget(self.clear_btn)
        toolbar_layout.addWidget(self.search_box)
        toolbar_layout.addWidget(self.multi_search_btn)
        toolbar_layout.addWidget(self.clear_search_btn)
        toolbar_layout.addStretch()
        toolbar_layout.addWidget(self.drag_hint)
        toolbar_layout.addWidget(self.prev_btn)
        toolbar_layout.addWidget(self.next_btn)
        toolbar_layout.addWidget(self.extract_btn)
        toolbar_layout.addWidget(self.open_btn)

        layout.addLayout(toolbar_layout)

        # 分割器
        splitter = QSplitter(Qt.Horizontal)

        # 文件树
        self.file_tree = QTreeWidget()
        self.file_tree.setHeaderLabel("文件列表")
        self.file_tree.header().setStretchLastSection(True)
        self.file_tree.setMinimumWidth(160)
        self.file_tree.itemClicked.connect(self.on_file_selected)
        self.file_tree.itemDoubleClicked.connect(self.on_file_double_clicked)
        self.file_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_tree.customContextMenuRequested.connect(self.show_context_menu)
        self.file_tree.setHeaderHidden(True)
        self.file_tree.setIndentation(12)
        self.file_tree.setRootIsDecorated(True)
        self.file_tree.setMouseTracking(True)
        self.file_tree.itemEntered.connect(self.on_item_hover)
        self.file_tree.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # 安装键盘事件过滤器
        self.file_tree_filter = FileTreeEventFilter(self)
        self.file_tree_filter.open_file.connect(self._on_keyboard_open_file)
        self.file_tree_filter.preview_file.connect(self._on_keyboard_preview_file)
        self.file_tree_filter.cancel_selection.connect(self._on_keyboard_cancel)
        self.file_tree_filter.move_up.connect(self._on_keyboard_move_up)
        self.file_tree_filter.move_down.connect(self._on_keyboard_move_down)
        self.file_tree.installEventFilter(self.file_tree_filter)

        self.file_tree.setStyleSheet("""
            QTreeWidget {
                border: 1px solid #E0E0E0;
                background-color: #FAFAFA;
                font-size: 11pt;
                border-radius: 4px;
                outline: none;
            }
            QTreeWidget::item {
                padding: 4px 8px;
                border: none;
                min-height: 22px;
            }
            QTreeWidget::item:hover {
                background-color: #E3F2FD;
            }
            QTreeWidget::item:selected {
                background-color: #2196F3;
                color: #FFF;
                border-radius: 2px;
            }
            QTreeWidget::item:selected:hover {
                background-color: #1976D2;
            }
            QTreeWidget::item:focus {
                outline: none;
                border: none;
            }
        """)

        # 预览
        self.preview_widget = PreviewWidget()

        splitter.addWidget(self.file_tree)
        splitter.addWidget(self.preview_widget)
        splitter.setSizes([180, 820])

        layout.addWidget(splitter, stretch=1)

    def select_archive(self):
        """选择压缩包"""
        settings = get_settings()
        last_dir = settings.value("last_archive_dir", "")

        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择压缩包", last_dir, "压缩文件 (*.zip *.7z *.rar);;所有文件 (*.*)"
        )
        if file_path and is_archive(file_path):
            settings.setValue("last_archive_dir", os.path.dirname(file_path))
            self.current_archive = file_path
            self.load_archive(file_path)

    def clear_archive(self):
        """清空当前压缩包"""
        if not self.current_archive:
            return

        # 清理临时文件
        self.archive_extractor.cleanup()

        # 重置状态
        self.current_archive = None
        self.all_file_items = []
        self.current_file_index = -1
        self.current_file_path = None

        # 清空文件树
        self.file_tree.clear()

        # 清空预览
        self.preview_widget.clear()

        # 禁用按钮
        self.prev_btn.setEnabled(False)
        self.next_btn.setEnabled(False)
        self.extract_btn.setEnabled(False)
        self.open_btn.setEnabled(False)

        # 更新状态
        self.status_changed.emit("已清空")
        self.files_extracted.emit(0, 0, 0, 0)

    def _count_folders(self) -> int:
        """统计文件夹数量"""
        count = 0

        def count_items(item: QTreeWidgetItem):
            nonlocal count
            for i in range(item.childCount()):
                child = item.child(i)
                if child.childCount() > 0:
                    count += 1
                    count_items(child)

        root = self.file_tree.invisibleRootItem()
        for i in range(root.childCount()):
            child = root.child(i)
            if child.childCount() > 0:
                count_items(child)
        return count

    def load_archive(self, archive_path: str):
        """加载压缩包"""
        self.file_tree.clear()
        self.all_file_items = []
        self.status_changed.emit(f"正在解压: {os.path.basename(archive_path)}")
        self.loading_overlay.show_loading("正在解压...")

        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()

        try:
            pdf_files, excel_files, image_files = self.archive_extractor.extract(
                archive_path
            )
            other_files = self.archive_extractor.get_other_files()
            total = len(pdf_files) + len(excel_files) + len(image_files) + len(other_files)

            if total == 0:
                self.loading_overlay.hide_loading()
                QMessageBox.information(
                    self, "提示", "压缩包中没有文件"
                )
                return

            # 构建文件树
            archive_name = os.path.basename(archive_path)
            root_item = QTreeWidgetItem(self.file_tree, [f"📦 {archive_name}"])
            root_item.setExpanded(True)

            self._add_files_to_tree(root_item, pdf_files, excel_files, image_files, other_files)

            # 统计信息
            total_files = len(pdf_files) + len(excel_files) + len(image_files) + len(other_files)
            folder_count = self._count_folders()

            self.files_extracted.emit(len(pdf_files), len(excel_files), folder_count, len(other_files))
            self.status_changed.emit(f"已解压 {total_files} 个文件")

        except Exception as e:
            QMessageBox.critical(self, "错误", f"解压失败: {str(e)}")
            self.status_changed.emit(f"解压失败: {str(e)}")
        finally:
            self.loading_overlay.hide_loading()

    def _add_files_to_tree(
        self,
        parent: QTreeWidgetItem,
        pdf_files: List[str],
        excel_files: List[str],
        image_files: List[str],
        other_files: List[str],
    ):
        """按文件夹组织文件树"""
        all_files = []
        for f in pdf_files:
            all_files.append((f, "pdf"))
        for f in excel_files:
            all_files.append((f, "excel"))
        for f in image_files:
            all_files.append((f, "image"))
        for f in other_files:
            all_files.append((f, "other"))

        folders = defaultdict(list)
        for file_path, file_type in all_files:
            rel_path = os.path.relpath(file_path, self.archive_extractor.get_temp_dir())
            dir_name = os.path.dirname(rel_path)
            folders[dir_name if dir_name != "." else ""].append((file_path, file_type))

        # 根目录文件
        root_pdfs = [f for f, t in folders[""] if t == "pdf"]
        root_excels = [f for f, t in folders[""] if t == "excel"]
        root_images = [f for f, t in folders[""] if t == "image"]
        root_others = [f for f, t in folders[""] if t == "other"]

        if root_pdfs:
            pdf_item = QTreeWidgetItem(parent, [f"📄 PDF ({len(root_pdfs)})"])
            pdf_item.setToolTip(0, f"PDF文件 ({len(root_pdfs)} 个)")
            pdf_item.setExpanded(True)
            for fp in root_pdfs:
                self._add_file_item(pdf_item, fp, "pdf")

        if root_excels:
            excel_item = QTreeWidgetItem(parent, [f"📊 Excel ({len(root_excels)})"])
            excel_item.setToolTip(0, f"Excel文件 ({len(root_excels)} 个)")
            excel_item.setExpanded(True)
            for fp in root_excels:
                self._add_file_item(excel_item, fp, "excel")

        if root_images:
            image_item = QTreeWidgetItem(parent, [f"🖼️ 图片 ({len(root_images)})"])
            image_item.setToolTip(0, f"图片文件 ({len(root_images)} 个)")
            image_item.setExpanded(True)
            for fp in root_images:
                self._add_file_item(image_item, fp, "image")

        if root_others:
            other_item = QTreeWidgetItem(parent, [f"📦 其他 ({len(root_others)})"])
            other_item.setToolTip(0, f"其他文件 ({len(root_others)} 个)")
            other_item.setExpanded(True)
            for fp in root_others:
                self._add_file_item(other_item, fp, "other")

        # 子文件夹
        for folder_name in sorted(folders.keys()):
            if folder_name == "":
                continue
            files = folders[folder_name]
            folder_item = QTreeWidgetItem(parent, [f"📁 {folder_name}"])
            folder_item.setToolTip(0, folder_name)
            folder_item.setExpanded(True)
            for fp, ft in files:
                self._add_file_item(folder_item, fp, ft)

    def _add_file_item(self, parent: QTreeWidgetItem, file_path: str, file_type: str):
        """添加文件项"""
        file_name = os.path.basename(file_path)

        if file_type == "pdf":
            try:
                info = get_pdf_info(file_path)
                type_str = (
                    "文本"
                    if info["text_based_pages"] > info["image_based_pages"]
                    else "图片"
                )
                # 格式：文本*文件名*页数 或 图片*文件名*页数
                display = f"{type_str}*{file_name}*{info['page_count']}"
            except:
                display = file_name
            item = QTreeWidgetItem(parent, [display])
        elif file_type == "image":
            item = QTreeWidgetItem(parent, [file_name])
        else:
            item = QTreeWidgetItem(parent, [file_name])

        # 使用系统图标
        item.setIcon(0, self._get_file_icon(file_path))

        item.setData(0, Qt.ItemDataRole.UserRole, file_path)
        item.setToolTip(0, file_name)
        self.all_file_items.append(item)

    def on_item_hover(self, item: QTreeWidgetItem):
        """鼠标悬停在文件项上"""
        try:
            file_path = item.data(0, Qt.ItemDataRole.UserRole)
            if file_path:
                self.path_selected.emit(file_path)
        except RuntimeError:
            pass

    def on_file_selected(self, item: QTreeWidgetItem, column: int):
        """文件选择"""
        try:
            file_path = item.data(0, Qt.ItemDataRole.UserRole)
        except RuntimeError:
            return

        if file_path and os.path.exists(file_path):
            self.current_file_path = file_path
            self.path_selected.emit(file_path)
            for idx, it in enumerate(self.all_file_items):
                try:
                    if it.data(0, Qt.ItemDataRole.UserRole) == file_path:
                        self.current_file_index = idx
                        break
                except RuntimeError:
                    continue
            self._update_buttons()
            self.preview_widget.load_file(file_path, highlight_keywords=["一般贸易"])

    def on_file_double_clicked(self, item: QTreeWidgetItem, column: int):
        """双击不做任何操作（预览通过单击实现）"""
        pass

    def _on_keyboard_open_file(self):
        """键盘 Enter 键 - 打开文件"""
        item = self.file_tree.currentItem()
        if not item:
            return
        try:
            file_path = item.data(0, Qt.ItemDataRole.UserRole)
        except RuntimeError:
            return

        if file_path and os.path.exists(file_path):
            os.startfile(file_path)

    def _on_keyboard_preview_file(self):
        """键盘 Space 键 - 预览文件"""
        item = self.file_tree.currentItem()
        if not item:
            return
        try:
            file_path = item.data(0, Qt.ItemDataRole.UserRole)
        except RuntimeError:
            return

        if file_path and os.path.exists(file_path):
            self.current_file_path = file_path
            self._update_buttons()
            self.preview_widget.load_file(file_path, highlight_keywords=["一般贸易"])

    def _on_keyboard_cancel(self):
        """键盘 Esc 键 - 取消选中"""
        self.file_tree.clearSelection()
        self.current_file_path = None
        self._update_buttons()

    def _on_keyboard_move_up(self):
        """键盘 Up 键 - 切换到上一个文件"""
        if self.current_file_index > 0:
            self.prev_file()

    def _on_keyboard_move_down(self):
        """键盘 Down 键 - 切换到下一个文件"""
        if self.current_file_index < len(self.all_file_items) - 1:
            self.next_file()

    def _update_buttons(self):
        """更新按钮状态"""
        total = len(self.all_file_items)
        has_files = total > 0
        self.prev_btn.setEnabled(has_files and self.current_file_index > 0)
        self.next_btn.setEnabled(has_files and self.current_file_index < total - 1)
        self.extract_btn.setEnabled(
            has_files
            and self.current_file_path
            and (self.current_file_path.lower().endswith(".pdf")
                 or self.current_file_path.lower().endswith((".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tiff")))
        )
        self.open_btn.setEnabled(has_files and self.current_file_path is not None)

    def prev_file(self):
        if self.current_file_index > 0:
            self.current_file_index -= 1
            item = self.all_file_items[self.current_file_index]
            self.file_tree.setCurrentItem(item)
            file_path = item.data(0, Qt.ItemDataRole.UserRole)
            if file_path:
                self.current_file_path = file_path
                self._update_buttons()
                self.preview_widget.load_file(file_path, highlight_keywords=["一般贸易"])

    def next_file(self):
        if self.current_file_index < len(self.all_file_items) - 1:
            self.current_file_index += 1
            item = self.all_file_items[self.current_file_index]
            self.file_tree.setCurrentItem(item)
            file_path = item.data(0, Qt.ItemDataRole.UserRole)
            if file_path:
                self.current_file_path = file_path
                self._update_buttons()
                self.preview_widget.load_file(file_path, highlight_keywords=["一般贸易"])

    def extract_current_text(self):
        """提取当前文件文本（PDF直接提取，图片使用异步OCR）"""
        if not self.current_file_path:
            return

        # 检查文件是否存在
        if not os.path.exists(self.current_file_path):
            QMessageBox.warning(self, "提示", f"文件不存在: {self.current_file_path}")
            return

        file_ext = self.current_file_path.lower()
        is_image = file_ext.endswith((".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tiff"))

        if is_image:
            # 图片使用异步OCR
            from gui.workers import OCRWorker
            from gui.preview import LoadingOverlay

            # 创建并显示loading
            if not hasattr(self, '_ocr_loading'):
                self._ocr_loading = LoadingOverlay(self)
            self._ocr_loading.setFixedSize(self.size())
            self._ocr_loading.show_loading("正在OCR识别...")

            self.ocr_worker = OCRWorker(self.current_file_path)
            self.ocr_worker.finished.connect(self._on_ocr_finished)
            self.ocr_worker.error.connect(self._on_ocr_error)
            self.ocr_worker.start()
        else:
            # PDF直接提取
            self.loading_overlay.show_loading("正在提取文本...")
            QApplication.processEvents()
            try:
                with PDFParser(self.current_file_path) as parser:
                    text = parser.extract_all_text()
                    self.loading_overlay.hide_loading()
                    if not text:
                        QMessageBox.warning(self, "提示", "PDF中没有可提取的文本")
                        return
                    self._show_text_dialog(text)
            except Exception as e:
                self.loading_overlay.hide_loading()
                QMessageBox.critical(self, "错误", f"提取失败: {str(e)}")

    def _on_ocr_finished(self, text: str):
        """OCR完成回调"""
        # 隐藏loading
        if hasattr(self, '_ocr_loading'):
            self._ocr_loading.hide_loading()

        if not text:
            QMessageBox.warning(self, "提示", "图片中没有识别到文字")
            return

        self._show_text_dialog(text)

    def _on_ocr_error(self, error_msg: str):
        """OCR错误回调"""
        # 隐藏loading
        if hasattr(self, '_ocr_loading'):
            self._ocr_loading.hide_loading()
        QMessageBox.critical(self, "错误", error_msg)

    def _show_text_dialog(self, text: str):
        """显示文本对话框"""
        dialog = QDialog(self)
        dialog.setWindowTitle(
            f"提取文本 - {os.path.basename(self.current_file_path)}"
        )
        dialog.setMinimumSize(800, 600)
        layout = QVBoxLayout(dialog)
        text_edit = QTextEdit()
        text_edit.setPlainText(text)
        text_edit.setReadOnly(True)
        layout.addWidget(text_edit)

        btn_layout = QHBoxLayout()
        save_btn = QPushButton("保存到文件")
        save_btn.clicked.connect(lambda: self._save_text(text, dialog))
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(dialog.close)
        btn_layout.addStretch()
        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(close_btn)
        layout.addLayout(btn_layout)
        dialog.exec()

    def _save_text(self, text: str, dialog: QDialog):
        """保存文本"""
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "保存文本",
            os.path.splitext(os.path.basename(self.current_file_path))[0] + ".txt",
            "文本文件 (*.txt)",
        )
        if file_path:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(text)
            QMessageBox.information(self, "完成", f"已保存到:\n{file_path}")
            dialog.close()

    def open_current_file(self):
        """在系统中打开文件"""
        if self.current_file_path and os.path.exists(self.current_file_path):
            os.startfile(self.current_file_path)

    def show_context_menu(self, pos):
        """右键菜单"""
        # 直接获取右键点击位置的项
        item = self.file_tree.itemAt(pos)
        if not item:
            return

        file_path = item.data(0, Qt.ItemDataRole.UserRole)

        if not file_path:
            # 这是一个文件夹（没有文件路径）
            folder_name_raw = item.text(0)
            # 去掉emoji前缀
            folder_name = folder_name_raw.replace("📁 ", "") if folder_name_raw.startswith("📁 ") else folder_name_raw
            menu = QMenu(self)

            # 获取解压目录的完整路径
            temp_dir = self.archive_extractor.get_temp_dir()
            captured_temp_dir = temp_dir
            if temp_dir and os.path.exists(temp_dir):
                # 打开解压缩目录（根目录）
                open_extract_action = QAction("📂 打开解压缩目录", self)
                open_extract_action.triggered.connect(
                    lambda: os.startfile(captured_temp_dir)
                )
                menu.addAction(open_extract_action)

                # 打开该子文件夹
                if folder_name:
                    sub_folder_path = os.path.join(temp_dir, folder_name)
                    captured_sub_path = sub_folder_path
                    if os.path.exists(sub_folder_path):
                        # 只显示文件夹名，不显示完整路径
                        open_sub_action = QAction("📂 打开文件夹", self)
                        open_sub_action.triggered.connect(
                            lambda: os.startfile(captured_sub_path)
                        )
                        menu.addAction(open_sub_action)

            # 复制文件夹名
            captured_folder_name = folder_name
            if folder_name:
                copy_name_action = QAction("📝 复制文件夹名", self)
                copy_name_action.triggered.connect(
                    lambda: self._show_copy_foldername_dialog(captured_folder_name)
                )
                menu.addAction(copy_name_action)

            if menu.actions():
                menu.exec(QCursor.pos())
            return

        # 这是文件（有文件路径）
        menu = QMenu(self)

        # 保存file_path到局部变量，确保lambda正确捕获
        captured_path = file_path

        # 打开文件
        open_action = QAction("📂 打开文件", self)
        open_action.triggered.connect(lambda: os.startfile(captured_path))
        menu.addAction(open_action)

        # 打开所在文件夹
        open_folder_action = QAction("📁 打开所在文件夹", self)
        open_folder_action.triggered.connect(
            lambda: os.startfile(os.path.dirname(captured_path))
        )
        menu.addAction(open_folder_action)

        menu.addSeparator()

        # 复制文件名
        copy_name_action = QAction("📝 复制文件名", self)
        copy_name_action.triggered.connect(
            lambda: self._show_copy_filename_dialog(captured_path)
        )
        menu.addAction(copy_name_action)

        menu.exec(QCursor.pos())

    def _show_multi_search_dialog(self):
        """显示多关键词搜索对话框"""
        dialog = QDialog(self)
        dialog.setWindowTitle("多关键词搜索")
        dialog.setMinimumSize(350, 300)

        layout = QVBoxLayout(dialog)

        hint = QLabel("每行输入一个关键词，匹配任意一个即显示")
        hint.setStyleSheet("color: #666; margin-bottom: 5px;")
        layout.addWidget(hint)

        text_edit = QTextEdit()
        text_edit.setPlaceholderText("例如：\n发票\n合同\n清单")
        if self._multi_keywords:
            text_edit.setPlainText("\n".join(self._multi_keywords))
        text_edit.setStyleSheet("""
            QTextEdit {
                padding: 8px;
                border: 1px solid #ccc;
                border-radius: 4px;
            }
        """)
        layout.addWidget(text_edit)

        btn_layout = QHBoxLayout()
        
        clear_btn = QPushButton("清空")
        clear_btn.clicked.connect(text_edit.clear)
        btn_layout.addWidget(clear_btn)
        
        btn_layout.addStretch()

        search_btn = QPushButton("搜索")
        search_btn.clicked.connect(dialog.accept)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(search_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            text = text_edit.toPlainText()
            keywords = [k.strip().lower() for k in text.split('\n') if k.strip()]
            self._multi_keywords = keywords
            if keywords:
                self.search_box.clear()
                self.search_box.setPlaceholderText(f"🔍 已输入 {len(keywords)} 个关键词")
                self.search_box.setReadOnly(True)
                self.search_box.setStyleSheet("""
                    QLineEdit {
                        padding: 4px 8px;
                        border: 1px solid #4CAF50;
                        border-radius: 4px;
                        background-color: #E8F5E9;
                    }
                """)
                self._filter_files_multi(keywords)
                self.clear_search_btn.setVisible(True)
            else:
                self._multi_keywords = []
                self._reset_search_box()
                self.clear_search_btn.setVisible(False)
                for item in self.all_file_items:
                    item.setHidden(False)

    def _reset_search_box(self):
        """重置搜索框状态"""
        self.search_box.clear()
        self.search_box.setPlaceholderText("🔍 搜索文件名...")
        self.search_box.setReadOnly(False)
        self.search_box.setStyleSheet("""
            QLineEdit {
                padding: 4px 8px;
                border: 1px solid #ccc;
                border-radius: 4px;
                background-color: #fff;
            }
            QLineEdit:focus {
                border: 1px solid #2196F3;
            }
        """)

    def _clear_all_search(self):
        """清除所有搜索"""
        self._reset_search_box()
        self._multi_keywords = []
        self.clear_search_btn.setVisible(False)
        for item in self.all_file_items:
            item.setHidden(False)

    def _on_search_box_clicked(self, event):
        """搜索框点击事件"""
        if self._multi_keywords:
            self._show_multi_search_dialog()
        else:
            QLineEdit.mousePressEvent(self.search_box, event)

    def _on_search_changed(self, keyword: str):
        """搜索框文本变化时过滤文件"""
        if self._multi_keywords:
            return
        self._filter_files(keyword)

    def _filter_files(self, keyword: str):
        """根据关键字过滤文件"""
        keyword = keyword.lower().strip()

        if not keyword:
            for item in self.all_file_items:
                item.setHidden(False)
            return

        for item in self.all_file_items:
            try:
                file_path = item.data(0, Qt.ItemDataRole.UserRole)
                if file_path:
                    file_name = os.path.basename(file_path).lower()
                    if keyword in file_name:
                        item.setHidden(False)
                    else:
                        item.setHidden(True)
                else:
                    # 文件夹节点，检查显示文本
                    display_text = item.text(0).lower()
                    if keyword in display_text:
                        item.setHidden(False)
                    else:
                        item.setHidden(True)
            except RuntimeError:
                continue

    def _filter_files_multi(self, keywords: List[str]):
        """根据多个关键字过滤文件（匹配任意一个即显示）"""
        if not keywords:
            for item in self.all_file_items:
                item.setHidden(False)
            return

        for item in self.all_file_items:
            try:
                file_path = item.data(0, Qt.ItemDataRole.UserRole)
                if file_path:
                    file_name = os.path.basename(file_path).lower()
                    if any(kw in file_name for kw in keywords):
                        item.setHidden(False)
                    else:
                        item.setHidden(True)
                else:
                    display_text = item.text(0).lower()
                    if any(kw in display_text for kw in keywords):
                        item.setHidden(False)
                    else:
                        item.setHidden(True)
            except RuntimeError:
                continue

    def _show_copy_filename_dialog(self, file_path: str):
        """显示复制文件名对话框"""
        file_name = os.path.basename(file_path)
        dialog = FileNameDialog(file_name, self, file_path=file_path)
        dialog.exec()

    def _show_copy_foldername_dialog(self, folder_name: str):
        """显示复制文件夹名对话框"""
        dialog = FileNameDialog(folder_name, self)
        dialog.exec()

    def cleanup(self):
        """清理资源"""
        self.archive_extractor.cleanup()
        self.preview_widget.cleanup()
