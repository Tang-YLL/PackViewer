"""GUI模块 - 包含所有界面组件"""

import os

os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from .unified_main_window import UnifiedMainWindow
from .preview import PreviewWidget, PDFPreviewWidget, ExcelPreviewWidget
from .dialogs import LogDialog, HelpDialog

__all__ = [
    "UnifiedMainWindow",
    "PreviewWidget",
    "PDFPreviewWidget",
    "ExcelPreviewWidget",
    "LogDialog",
    "HelpDialog",
]
