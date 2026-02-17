"""设置对话框 - 统一管理应用设置"""

from PySide6.QtWidgets import (
    QDialog, QTabWidget, QWidget, QFormLayout, QVBoxLayout,
    QGroupBox, QSpinBox, QCheckBox, QPushButton, QHBoxLayout,
    QLabel
)
from .settings import get_settings


class SettingsDialog(QDialog):
    """统一设置对话框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = get_settings()
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("设置")
        self.resize(500, 400)

        layout = QVBoxLayout(self)

        # 创建标签页
        tabs = QTabWidget()
        tabs.addTab(self._create_cache_tab(), "缓存")
        tabs.addTab(self._create_general_tab(), "常规")

        layout.addWidget(tabs)

        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        save_btn = QPushButton("保存")
        save_btn.clicked.connect(self._save_settings)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.close)
        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def _create_cache_tab(self) -> QWidget:
        """缓存设置页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        group = QGroupBox("缓存管理")
        form = QFormLayout(group)

        # 缓存大小限制
        self.cache_limit_spin = QSpinBox()
        self.cache_limit_spin.setRange(100, 10000)
        self.cache_limit_spin.setValue(self.settings.value("cache_limit_mb", 100, type=int))
        self.cache_limit_spin.setSuffix(" MB")
        self.cache_limit_spin.setToolTip("超过此大小后自动清理最旧的缓存")
        form.addRow("缓存大小限制:", self.cache_limit_spin)

        # 启动时自动清理
        self.auto_cleanup_check = QCheckBox()
        self.auto_cleanup_check.setChecked(self.settings.value("auto_cleanup_on_startup", True, type=bool))
        self.auto_cleanup_check.setToolTip("启动应用时自动清理超限缓存")
        form.addRow("启动时自动清理:", self.auto_cleanup_check)

        layout.addWidget(group)
        layout.addStretch()
        return widget

    def _create_general_tab(self) -> QWidget:
        """常规设置页（预留）"""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        group = QGroupBox("常规")
        form = QFormLayout(group)
        form.addRow("提示:", QLabel("(预留更多设置项)"))

        layout.addWidget(group)
        layout.addStretch()
        return widget

    def _save_settings(self):
        """保存设置"""
        self.settings.setValue("cache_limit_mb", self.cache_limit_spin.value())
        self.settings.setValue("auto_cleanup_on_startup", self.auto_cleanup_check.isChecked())
        self.settings.sync()
        self.close()
