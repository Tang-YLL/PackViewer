"""可复用的文件树组件 - 仅包含文件树，不含工具栏"""

import os
from typing import Optional, List
from collections import defaultdict

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QMenu,
)


class FileTreeWidget(QWidget):
    """可复用的文件树组件 - 仅文件树，工具栏由父组件管理"""

    file_selected = Signal(str)
    file_count_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.all_file_items: List[QTreeWidgetItem] = []
        self.current_file_index: int = -1
        self.current_file_path: Optional[str] = None
        self._temp_dir: Optional[str] = None
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.file_tree = QTreeWidget()
        self.file_tree.setHeaderHidden(True)
        self.file_tree.setIndentation(12)
        self.file_tree.setRootIsDecorated(True)
        self.file_tree.itemClicked.connect(self._on_item_clicked)
        self.file_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_tree.customContextMenuRequested.connect(self._show_context_menu)
        self.file_tree.setStyleSheet("""
            QTreeWidget {
                border: 1px solid #E0E0E0;
                background-color: #FAFAFA;
                font-size: 10pt;
                border-radius: 3px;
                outline: none;
            }
            QTreeWidget::item {
                padding: 3px 6px;
                border: none;
                min-height: 20px;
            }
            QTreeWidget::item:hover {
                background-color: #E3F2FD;
            }
            QTreeWidget::item:selected {
                background-color: #2196F3;
                color: #FFF;
                border-radius: 2px;
            }
        """)

        layout.addWidget(self.file_tree)

    def set_temp_dir(self, temp_dir: str):
        self._temp_dir = temp_dir

    def clear(self):
        self.file_tree.clear()
        self.all_file_items = []
        self.current_file_index = -1
        self.current_file_path = None
        self.file_count_changed.emit(0)

    def build_tree(self, files: List[str], root_name: str = "文件列表", temp_dir: str = None):
        self.clear()
        if temp_dir:
            self._temp_dir = temp_dir

        root_item = QTreeWidgetItem(self.file_tree, [f"📦 {root_name}"])
        root_item.setExpanded(True)

        self._add_files_to_tree(root_item, files)

        self.file_count_changed.emit(len(self.all_file_items))

    def _add_files_to_tree(self, parent: QTreeWidgetItem, files: List[str]):
        if not self._temp_dir:
            for fp in files:
                self._add_file_item(parent, fp)
            return

        folders = defaultdict(list)
        for file_path in files:
            rel_path = os.path.relpath(file_path, self._temp_dir)
            dir_name = os.path.dirname(rel_path)
            folders[dir_name if dir_name != "." else ""].append(file_path)

        root_files = folders.get("", [])
        if root_files:
            for fp in root_files:
                self._add_file_item(parent, fp)

        for dir_name in sorted(folders.keys()):
            if dir_name == "":
                continue
            folder_item = QTreeWidgetItem(parent, [f"📁 {dir_name}"])
            folder_item.setToolTip(0, dir_name)
            folder_item.setExpanded(True)
            for fp in folders[dir_name]:
                self._add_file_item(folder_item, fp)

    def _add_file_item(self, parent: QTreeWidgetItem, file_path: str):
        file_name = os.path.basename(file_path)
        ext = os.path.splitext(file_name)[1].lower()
        
        if ext == '.pdf':
            icon = "📄"
        elif ext in {'.xlsx', '.xls', '.xlsm'}:
            icon = "📊"
        elif ext in {'.png', '.jpg', '.jpeg', '.bmp', '.gif', '.tiff'}:
            icon = "🖼️"
        else:
            icon = "📄"
        
        item = QTreeWidgetItem(parent, [f"{icon} {file_name}"])
        item.setData(0, Qt.ItemDataRole.UserRole, file_path)
        item.setToolTip(0, file_path)
        self.all_file_items.append(item)

    def filter_files(self, search_text: str):
        search_text = search_text.lower().strip()
        for i in range(self.file_tree.topLevelItemCount()):
            item = self.file_tree.topLevelItem(i)
            self._filter_tree_item(item, search_text)

    def _filter_tree_item(self, item: QTreeWidgetItem, search_text: str) -> bool:
        if not search_text:
            item.setHidden(False)
            for i in range(item.childCount()):
                self._filter_tree_item(item.child(i), search_text)
            return True

        item_text = item.text(0).lower()
        is_match = search_text in item_text

        has_visible_child = False
        for i in range(item.childCount()):
            if self._filter_tree_item(item.child(i), search_text):
                has_visible_child = True

        should_show = is_match or has_visible_child
        item.setHidden(not should_show)
        return should_show

    def _on_item_clicked(self, item: QTreeWidgetItem, column: int):
        file_path = item.data(0, Qt.ItemDataRole.UserRole)
        if file_path and os.path.exists(file_path):
            self.current_file_path = file_path
            self.current_file_index = self.all_file_items.index(item) if item in self.all_file_items else -1
            self.file_selected.emit(file_path)

    def prev_file(self) -> bool:
        if self.all_file_items and self.current_file_index > 0:
            self.current_file_index -= 1
            item = self.all_file_items[self.current_file_index]
            self.file_tree.setCurrentItem(item)
            self._on_item_clicked(item, 0)
            return True
        return False

    def next_file(self) -> bool:
        if self.all_file_items and self.current_file_index < len(self.all_file_items) - 1:
            self.current_file_index += 1
            item = self.all_file_items[self.current_file_index]
            self.file_tree.setCurrentItem(item)
            self._on_item_clicked(item, 0)
            return True
        return False

    def open_current_file(self) -> bool:
        if self.current_file_path and os.path.exists(self.current_file_path):
            os.startfile(self.current_file_path)
            return True
        return False

    def _show_context_menu(self, pos):
        item = self.file_tree.itemAt(pos)
        if not item:
            return

        file_path = item.data(0, Qt.ItemDataRole.UserRole)
        
        if not file_path:
            folder_name_raw = item.text(0)
            folder_name = folder_name_raw.replace("📁 ", "") if folder_name_raw.startswith("📁 ") else folder_name_raw
            
            menu = QMenu(self)
            
            if self._temp_dir and os.path.exists(self._temp_dir):
                open_root_action = menu.addAction("📂 打开解压缩目录")
                open_root_action.triggered.connect(lambda: os.startfile(self._temp_dir))
                
                if folder_name:
                    sub_folder_path = os.path.join(self._temp_dir, folder_name)
                    if os.path.exists(sub_folder_path):
                        menu.addSeparator()
                        open_sub_action = menu.addAction("📂 打开文件夹")
                        open_sub_action.triggered.connect(lambda: os.startfile(sub_folder_path))
            
            if folder_name:
                menu.addSeparator()
                copy_name_action = menu.addAction("📝 复制文件夹名")
                copy_name_action.triggered.connect(lambda: self._copy_text(folder_name))
            
            if menu.actions():
                menu.exec(self.file_tree.viewport().mapToGlobal(pos))
            return

        if not os.path.exists(file_path):
            return

        menu = QMenu(self)

        open_action = menu.addAction("📂 打开文件")
        open_action.triggered.connect(lambda: os.startfile(file_path))

        open_folder_action = menu.addAction("📁 打开所在文件夹")
        open_folder_action.triggered.connect(lambda: os.startfile(os.path.dirname(file_path)))

        menu.addSeparator()

        copy_name_action = menu.addAction("📝 复制文件名")
        copy_name_action.triggered.connect(lambda: self._copy_text(os.path.basename(file_path)))

        copy_path_action = menu.addAction("📋 复制文件路径")
        copy_path_action.triggered.connect(lambda: self._copy_text(file_path))

        menu.exec(self.file_tree.viewport().mapToGlobal(pos))

    def _copy_text(self, text: str):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(text)

    def get_current_file(self) -> Optional[str]:
        return self.current_file_path

    def get_all_files(self) -> List[str]:
        return [item.data(0, Qt.ItemDataRole.UserRole) for item in self.all_file_items]

    def get_file_count(self) -> int:
        return len(self.all_file_items)

    def has_prev(self) -> bool:
        return self.current_file_index > 0

    def has_next(self) -> bool:
        return self.current_file_index < len(self.all_file_items) - 1
