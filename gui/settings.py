"""统一设置管理 - 使用exe所在目录"""

import os
import sys


def get_app_dir():
    """获取应用程序目录（兼容打包和开发环境）"""
    if getattr(sys, 'frozen', False):
        # 打包后：使用exe所在目录
        return os.path.dirname(sys.executable)
    else:
        # 开发时：使用项目目录
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


SETTINGS_DIR = get_app_dir()
SETTINGS_FILE = os.path.join(SETTINGS_DIR, "settings.ini")


def get_settings():
    from PySide6.QtCore import QSettings
    return QSettings(SETTINGS_FILE, QSettings.Format.IniFormat)
