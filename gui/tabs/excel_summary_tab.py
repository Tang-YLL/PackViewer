"""一般贸易筛选Tab组件"""

import os
from typing import Optional, List

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QFileDialog,
    QMessageBox,
    QProgressBar,
    QSplitter,
    QLineEdit,
    QGroupBox,
)

from core.excel_processor import SummaryExcelBuilder
from core.summary_model import SummaryTable
from core.extractor import ArchiveExtractor
from gui.widgets import FileTreeWidget
from gui.preview import PreviewWidget
from gui.settings import get_settings


class ExcelSummaryTab(QWidget):
    """标签2: 一般贸易筛选 - 根据一般贸易列筛选文件"""

    status_changed = Signal(str)
    summary_created = Signal(object)
    progress_updated = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.summary: Optional[SummaryTable] = None
        self.excel_builder = SummaryExcelBuilder()
        self.archive_extractor = ArchiveExtractor()
        self.current_archive: Optional[str] = None
        self.no_trade_files: List[str] = []
        self.yes_trade_files: List[str] = []
        self.current_tree: Optional[str] = None
        self.settings = get_settings()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        self.import_zip_btn = QPushButton("📦 导入压缩包")
        self.import_zip_btn.setMaximumWidth(110)
        self.import_zip_btn.clicked.connect(self.import_excel_archive)

        self.clear_btn = QPushButton("清空")
        self.clear_btn.setMaximumWidth(50)
        self.clear_btn.clicked.connect(self.clear_data)
        self.clear_btn.setEnabled(False)

        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("搜索文件...")
        self.search_box.setMaximumWidth(120)
        self.search_box.textChanged.connect(self._on_search_changed)
        self.search_box.setStyleSheet("""
            QLineEdit {
                padding: 3px 6px;
                border: 1px solid #ccc;
                border-radius: 3px;
            }
        """)

        self.prev_btn = QPushButton("◀")
        self.prev_btn.setMaximumWidth(28)
        self.prev_btn.clicked.connect(self._on_prev_file)
        self.prev_btn.setEnabled(False)

        self.next_btn = QPushButton("▶")
        self.next_btn.setMaximumWidth(28)
        self.next_btn.clicked.connect(self._on_next_file)
        self.next_btn.setEnabled(False)

        self.open_btn = QPushButton("打开")
        self.open_btn.setMaximumWidth(50)
        self.open_btn.clicked.connect(self._on_open_file)
        self.open_btn.setEnabled(False)

        self.no_count_label = QLabel("否: 0 个")
        self.no_count_label.setStyleSheet(
            "color: #F44336; font-weight: bold; padding: 2px 6px; "
            "background: #FFEBEE; border-radius: 3px;"
        )

        self.yes_count_label = QLabel("是: 0 个")
        self.yes_count_label.setStyleSheet(
            "color: #4CAF50; font-weight: bold; padding: 2px 6px; "
            "background: #E8F5E9; border-radius: 3px;"
        )

        toolbar.addWidget(self.import_zip_btn)
        toolbar.addWidget(self.clear_btn)
        toolbar.addSpacing(10)
        toolbar.addWidget(self.search_box)
        toolbar.addWidget(self.prev_btn)
        toolbar.addWidget(self.next_btn)
        toolbar.addWidget(self.open_btn)
        toolbar.addStretch()
        toolbar.addWidget(self.no_count_label)
        toolbar.addSpacing(5)
        toolbar.addWidget(self.yes_count_label)

        layout.addLayout(toolbar)

        main_splitter = QSplitter(Qt.Orientation.Vertical)

        no_group = QGroupBox("一般贸易 = 否")
        no_layout = QHBoxLayout(no_group)
        no_layout.setContentsMargins(0, 0, 0, 0)
        
        no_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.no_tree_widget = FileTreeWidget()
        self.no_tree_widget.setMinimumWidth(150)
        self.no_tree_widget.file_selected.connect(self._on_no_file_selected)
        self.no_tree_widget.file_count_changed.connect(self._on_no_count_changed)
        
        self.preview_widget = PreviewWidget()
        
        no_splitter.addWidget(self.no_tree_widget)
        no_splitter.addWidget(self.preview_widget)
        no_splitter.setSizes([200, 600])
        no_layout.addWidget(no_splitter)

        yes_group = QGroupBox("一般贸易 = 是")
        yes_layout = QHBoxLayout(yes_group)
        yes_layout.setContentsMargins(0, 0, 0, 0)
        
        yes_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.yes_tree_widget = FileTreeWidget()
        self.yes_tree_widget.setMinimumWidth(150)
        self.yes_tree_widget.file_selected.connect(self._on_yes_file_selected)
        self.yes_tree_widget.file_count_changed.connect(self._on_yes_count_changed)
        
        self.yes_preview_widget = PreviewWidget()
        
        yes_splitter.addWidget(self.yes_tree_widget)
        yes_splitter.addWidget(self.yes_preview_widget)
        yes_splitter.setSizes([200, 600])
        yes_layout.addWidget(yes_splitter)

        main_splitter.addWidget(no_group)
        main_splitter.addWidget(yes_group)
        main_splitter.setSizes([350, 350])

        layout.addWidget(main_splitter, stretch=1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumHeight(16)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

    def _on_search_changed(self, text: str):
        self.no_tree_widget.filter_files(text)
        self.yes_tree_widget.filter_files(text)

    def _on_prev_file(self):
        if self.current_tree == 'no':
            self.no_tree_widget.prev_file()
        elif self.current_tree == 'yes':
            self.yes_tree_widget.prev_file()
        self._update_nav_buttons()

    def _on_next_file(self):
        if self.current_tree == 'no':
            self.no_tree_widget.next_file()
        elif self.current_tree == 'yes':
            self.yes_tree_widget.next_file()
        self._update_nav_buttons()

    def _on_open_file(self):
        if self.current_tree == 'no':
            self.no_tree_widget.open_current_file()
        elif self.current_tree == 'yes':
            self.yes_tree_widget.open_current_file()

    def _on_no_file_selected(self, file_path: str):
        self.current_tree = 'no'
        self.preview_widget.load_file(file_path, highlight_keywords=["一般贸易"])
        self.open_btn.setEnabled(True)
        self._update_nav_buttons()

    def _on_yes_file_selected(self, file_path: str):
        self.current_tree = 'yes'
        self.yes_preview_widget.load_file(file_path, highlight_keywords=["一般贸易"])
        self.open_btn.setEnabled(True)
        self._update_nav_buttons()

    def _on_no_count_changed(self, count: int):
        self.no_count_label.setText(f"否: {count} 个")

    def _on_yes_count_changed(self, count: int):
        self.yes_count_label.setText(f"是: {count} 个")

    def _update_nav_buttons(self):
        if self.current_tree == 'no':
            self.prev_btn.setEnabled(self.no_tree_widget.has_prev())
            self.next_btn.setEnabled(self.no_tree_widget.has_next())
        elif self.current_tree == 'yes':
            self.prev_btn.setEnabled(self.yes_tree_widget.has_prev())
            self.next_btn.setEnabled(self.yes_tree_widget.has_next())

    def import_excel_archive(self):
        start_dir = self.settings.value("last_archive_dir", "")
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择压缩包", start_dir, "压缩文件 (*.zip *.7z *.rar);;所有文件 (*.*)"
        )
        if file_path:
            self.settings.setValue("last_archive_dir", os.path.dirname(file_path))
            self._load_excel_archive(file_path)

    def _load_excel_archive(self, archive_path: str):
        from gui.workers import ExcelSummaryWorker

        self.current_archive = archive_path
        self.status_changed.emit(f"正在处理: {os.path.basename(archive_path)}")
        self.progress_bar.setValue(0)

        self._set_buttons_enabled(False)

        self._worker = ExcelSummaryWorker(archive_path, self.archive_extractor)
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.start()

    def _on_worker_progress(self, current: int, total: int, message: str):
        self.progress_bar.setValue(current)
        self.status_changed.emit(message)

    def _on_worker_finished(self, success: bool, message: str, result):
        self._set_buttons_enabled(True)

        if success:
            if result is None:
                QMessageBox.warning(self, "提示", "没有找到Excel文件")
                self.status_changed.emit("没有找到文件")
                return

            summary, no_files, yes_files = result
            
            self.summary = summary
            self.no_trade_files = no_files
            self.yes_trade_files = yes_files

            archive_name = os.path.basename(self.current_archive) if self.current_archive else "文件列表"
            temp_dir = self.archive_extractor.get_temp_dir()
            
            self.no_tree_widget.build_tree(no_files, archive_name, temp_dir)
            self.yes_tree_widget.build_tree(yes_files, archive_name, temp_dir)
            
            self._update_ui_state()
            self.no_count_label.setText(f"否: {len(no_files)} 个")
            self.yes_count_label.setText(f"是: {len(yes_files)} 个")
            self.summary_created.emit(self.summary)
            self.status_changed.emit(message)
        else:
            QMessageBox.critical(self, "错误", f"加载失败:\n{message}")
            self.status_changed.emit(f"加载失败")

    def _set_buttons_enabled(self, enabled: bool):
        self.import_zip_btn.setEnabled(enabled)

    def _update_ui_state(self):
        has_data = len(self.no_trade_files) > 0 or len(self.yes_trade_files) > 0
        self.clear_btn.setEnabled(has_data)

    def clear_data(self):
        self.summary = None
        self.no_trade_files = []
        self.yes_trade_files = []
        self.current_archive = None
        self.current_tree = None
        self.no_tree_widget.clear()
        self.yes_tree_widget.clear()
        self.progress_bar.setValue(0)
        self.no_count_label.setText("否: 0 个")
        self.yes_count_label.setText("是: 0 个")
        self._update_ui_state()
        self.preview_widget.clear()
        self.yes_preview_widget.clear()
        self.open_btn.setEnabled(False)
        self.prev_btn.setEnabled(False)
        self.next_btn.setEnabled(False)
        self.status_changed.emit("已清空数据")

    def get_summary(self) -> Optional[SummaryTable]:
        return self.summary

    def cleanup(self):
        """清理资源"""
        self.archive_extractor.cleanup()
