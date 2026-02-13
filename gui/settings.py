"""统一设置管理 - 使用程序目录"""

import os

SETTINGS_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(SETTINGS_DIR, "settings.ini")


def get_settings():
    from PySide6.QtCore import QSettings
    return QSettings(SETTINGS_FILE, QSettings.Format.IniFormat)
