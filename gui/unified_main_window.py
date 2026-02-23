"""统一主窗口 - 2标签页布局（文件总览 | 数据合并）"""

import os
from typing import Optional, List

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTabWidget,
    QLabel,
    QPushButton,
    QFileDialog,
    QMessageBox,
    QSplitter,
    QStatusBar,
    QSizePolicy,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QAction

from core.extractor import is_archive

from .preview import PreviewWidget
from .dialogs import LogDialog, HelpDialog
from .settings_dialog import SettingsDialog
from .tabs import FileOverviewTab, ExcelSummaryTab
from .settings import get_settings


def clean_all_temp_cache(protected_dir: str = None) -> tuple:
    """清理所有缓存目录（专用目录 + 临时目录），支持大小限制

    Args:
        protected_dir: 当前正在使用的目录，不应被清理

    Returns:
        (cleaned_count, freed_bytes)
    """
    from core.extractor import (
        cleanup_cache_by_size,
        cleanup_all_cache,
        get_cache_size,
        format_size
    )

    settings = get_settings()
    cache_limit_mb = settings.value("cache_limit_mb", 100, type=int)
    auto_cleanup = settings.value("auto_cleanup_on_startup", True, type=bool)

    protected = {protected_dir} if protected_dir else set()
    cleaned, freed = cleanup_cache_by_size(
        max_size_mb=cache_limit_mb,
        cleanup_ratio=0.8,
        protected_dirs=protected
    )

    return cleaned, freed


class UnifiedMainWindow(QMainWindow):
    """统一主窗口 - 3标签页布局"""

    def __init__(self):
        super().__init__()
        self.log_messages: List[str] = []
        self.init_ui()
        self.restore_window_state()
        self._cleanup_cache_on_startup()

    def _cleanup_cache_on_startup(self):
        """启动时清理超限缓存"""
        from core.extractor import get_cache_size, format_size

        settings = get_settings()
        auto_cleanup = settings.value("auto_cleanup_on_startup", True, type=bool)

        if auto_cleanup:
            cleaned, freed = clean_all_temp_cache()
            if cleaned > 0:
                self.add_log(f"启动清理: 清理了 {cleaned} 个缓存目录，释放 {format_size(freed)}")

    def init_ui(self):
        """初始化UI"""
        self.setWindowTitle("压缩包浏览器")
        self.setMinimumSize(1200, 800)

        # 设置字体
        font = QFont()
        font.setPointSize(10)
        self.setFont(font)

        # 中央部件
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        # 标签页
        self.tab_widget = QTabWidget()
        self.tab_widget.setTabPosition(QTabWidget.TabPosition.North)
        self.tab_widget.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #E0E0E0;
                border-radius: 4px;
                background: white;
            }
            QTabBar::tab {
                padding: 8px 20px;
                margin-right: 2px;
                background: #F5F5F5;
                border: 1px solid #E0E0E0;
                border-bottom: none;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background: white;
                color: #2196F3;
            }
            QTabBar::tab:hover:!selected {
                background: #E3F2FD;
            }
        """)

        # 创建标签页
        self.file_overview_tab = FileOverviewTab()
        self.excel_summary_tab = ExcelSummaryTab()

        self.tab_widget.addTab(self.file_overview_tab, "📁 文件总览")
        self.tab_widget.addTab(self.excel_summary_tab, "📊 一般贸易筛选")

        # 在tab右上角显示文件统计信息
        self.file_count_label = QLabel("")
        self.file_count_label.setStyleSheet(
            "color: #2196F3; font-weight: bold; padding: 4px 12px; "
            "background: #E3F2FD; border-radius: 4px; margin: 4px;"
        )
        self.tab_widget.setCornerWidget(self.file_count_label, Qt.Corner.TopRightCorner)

        # 连接信号
        self.file_overview_tab.status_changed.connect(self.update_status)
        self.file_overview_tab.path_selected.connect(
            self._on_file_path_selected
        )  # 文件路径选中
        self.file_overview_tab.files_extracted.connect(self._on_files_extracted)
        self.excel_summary_tab.status_changed.connect(self.update_status)

        layout.addWidget(self.tab_widget, stretch=1)

        # 状态栏 - 添加永久路径标签
        self.status_path_label = QLabel("就绪")
        self.status_path_label.setStyleSheet(
            "color: #666; font-size: 9pt; padding: 2px 8px; "
            "border-radius: 3px; min-width: 200px;"
        )
        self.status_path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
        )
        self.status_path_label.setWordWrap(False)
        self.status_path_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.statusBar().addPermanentWidget(self.status_path_label, stretch=1)
        self.statusBar().showMessage("就绪")

        # 菜单栏
        self._create_menu_bar()

        # 启用拖拽
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptDrops, True)

    def _create_menu_bar(self):
        """创建菜单栏"""
        menubar = self.menuBar()

        # 文件菜单
        file_menu = menubar.addMenu("文件")

        open_action = QAction("打开压缩包", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(lambda: self.file_overview_tab.select_archive())
        file_menu.addAction(open_action)

        file_menu.addSeparator()

        exit_action = QAction("退出", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # 工具菜单
        tools_menu = menubar.addMenu("工具")

        clean_action = QAction("清理缓存", self)
        clean_action.triggered.connect(self._clean_cache)
        tools_menu.addAction(clean_action)

        open_cache_action = QAction("打开缓存路径", self)
        open_cache_action.triggered.connect(self._open_cache_dir)
        tools_menu.addAction(open_cache_action)

        settings_action = QAction("设置...", self)
        settings_action.setShortcut("Ctrl+,")
        settings_action.triggered.connect(self._show_settings)
        tools_menu.addAction(settings_action)

        tools_menu.addSeparator()

        log_action = QAction("查看日志", self)
        log_action.triggered.connect(self._show_log)
        tools_menu.addAction(log_action)

        tools_menu.addSeparator()

        uninstall_action = QAction("卸载", self)
        uninstall_action.triggered.connect(self._uninstall)
        tools_menu.addAction(uninstall_action)

        # 帮助菜单
        help_menu = menubar.addMenu("帮助")

        guide_action = QAction("操作指南", self)
        guide_action.setShortcut("F1")
        guide_action.triggered.connect(self._show_help)
        help_menu.addAction(guide_action)

        help_menu.addSeparator()

        about_action = QAction("关于", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def update_status(self, message: str):
        """更新状态栏"""
        self.statusBar().showMessage(message)
        self.add_log(message)

    def _on_file_path_selected(self, file_path: str):
        """文件/文件夹路径选中 - 显示在状态栏"""
        self.status_path_label.setText(file_path)
        self.add_log(f"选中: {file_path}")

    def _on_files_extracted(self, pdf_count: int, excel_count: int, folder_count: int, other_count: int):
        """文件解压完成后更新tab右上角统计"""
        parts = []
        if pdf_count > 0:
            parts.append(f"{pdf_count} PDF")
        if excel_count > 0:
            parts.append(f"{excel_count} Excel")
        if other_count > 0:
            parts.append(f"{other_count} 其他")
        if folder_count > 0:
            parts.append(f"{folder_count} 文件夹")

        if parts:
            self.file_count_label.setText(" | ".join(parts))
        else:
            self.file_count_label.setText("")

    def _clean_cache(self):
        """清理缓存"""
        from core.extractor import get_cache_size, format_size

        # 获取当前缓存大小
        current_size = get_cache_size()

        # 确认对话框
        reply = QMessageBox.question(
            self,
            "确认清理",
            f"当前缓存大小: {format_size(current_size)}\n\n是否清理所有缓存？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.file_overview_tab.cleanup()
            cleaned, freed = clean_all_temp_cache()
            QMessageBox.information(
                self,
                "清理完成",
                f"已清理 {cleaned} 个缓存目录\n释放空间: {format_size(freed)}"
            )
            self.add_log(f"手动清理: 清理了 {cleaned} 个缓存目录，释放 {format_size(freed)}")

    def _open_cache_dir(self):
        """打开缓存目录"""
        from core.extractor import get_cache_dir
        import os
        
        cache_dir = get_cache_dir()
        if not os.path.exists(cache_dir):
            os.makedirs(cache_dir, exist_ok=True)
        os.startfile(cache_dir)

    def _show_settings(self):
        """显示设置对话框"""
        dialog = SettingsDialog(self)
        dialog.exec()

    def _show_log(self):
        """显示日志"""
        dialog = LogDialog(self)
        for msg in self.log_messages:
            dialog.add_log(msg)
        dialog.exec()

    def _uninstall(self):
        """卸载程序 - 清理用户数据和缓存"""
        from PySide6.QtCore import QStandardPaths

        reply = QMessageBox.question(
            self,
            "卸载确认",
            "确定要卸载并清理所有用户数据吗？\n\n这将删除：\n• 设置文件\n• 日志文件\n• 缓存数据\n\n卸载后如需删除软件，请手动删除安装目录。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            app_data_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)

            import os
            import shutil

            deleted_items = []
            if os.path.exists(app_data_dir):
                try:
                    shutil.rmtree(app_data_dir)
                    deleted_items.append("用户数据")
                except Exception as e:
                    pass

            cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
            if os.path.exists(cache_dir):
                try:
                    shutil.rmtree(cache_dir)
                    deleted_items.append("缓存目录")
                except Exception as e:
                    pass

            QMessageBox.information(
                self,
                "卸载完成",
                f"已清理：{', '.join(deleted_items) if deleted_items else '无'}\n\n"
                "如需完全删除软件，请手动删除安装目录。\n\n"
                "数据目录位置：\n" + app_data_dir
            )

    def _show_help(self):
        """显示操作指南"""
        dialog = HelpDialog(self)
        dialog.exec()

    def _show_about(self):
        """显示关于对话框"""
        QMessageBox.about(
            self,
            "关于",
            "<h3>压缩包浏览器</h3>"
            "<p>版本: 1.0.1</p>"
            "<p>用于快速解压和处理压缩包中的PDF、Excel和图片文件。</p>"
            "<hr>"
            "<p><b>主要功能:</b></p>"
            "<ul>"
            "<li>支持 ZIP/7z/RAR 压缩包</li>"
            "<li>PDF/Excel/图片预览</li>"
            "<li>OCR 文字识别</li>"
            "<li>一般贸易筛选</li>"
            "</ul>"
        )

    def add_log(self, message: str):
        """添加日志"""
        self.log_messages.append(message)

    def dragEnterEvent(self, event):
        """拖拽进入"""
        self.activateWindow()
        self.raise_()
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                file_path = url.toLocalFile()
                if file_path and is_archive(file_path):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                file_path = url.toLocalFile()
                if file_path and is_archive(file_path):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event):
        """拖拽放下"""
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                file_path = url.toLocalFile()
                if file_path and is_archive(file_path):
                    # 切换到文件总览标签并加载
                    self.tab_widget.setCurrentIndex(0)
                    self.file_overview_tab.load_archive(file_path)
                    break
            event.acceptProposedAction()

    def save_window_state(self):
        """保存窗口状态"""
        settings = get_settings()
        settings.setValue("geometry", self.saveGeometry())
        settings.sync()

    def restore_window_state(self):
        """恢复窗口状态"""
        settings = get_settings()
        geometry = settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

    def switch_to_file_overview(self, archive_path: str = None):
        """切换到文件总览标签页并加载压缩包"""
        import os
        self.tab_widget.setCurrentIndex(0)  # 切换到文件总览
        if archive_path and os.path.exists(archive_path):
            self.file_overview_tab.load_archive(archive_path)

    def closeEvent(self, event):
        """关闭事件"""
        self.save_window_state()
        self.file_overview_tab.cleanup()
        self.excel_summary_tab.cleanup()
        clean_all_temp_cache()
        event.accept()
