"""
文档匹配器 - 根据订单号匹配文件
"""
import os
import re
from typing import List, Dict, Optional

from .summary_model import SummaryTable, MatchedFile


# 支持的文件类型
IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif', '.gif'}
EXCEL_EXTENSIONS = {'.xlsx', '.xls', '.xlsm'}


class DocumentMatcher:
    """文档匹配器 - 根据订单号匹配文件"""

    def __init__(self, files: List[str], temp_dir: str = ""):
        """
        初始化匹配器
        :param files: 文件路径列表
        :param temp_dir: 临时目录（用于识别临时前缀）
        """
        self.all_files = files
        self.temp_dir = temp_dir

        # 构建索引
        self.file_index: Dict[str, List[str]] = {}  # 标准化键 -> 文件列表
        self.folder_index: Dict[str, List[str]] = {}  # 文件夹名 -> 文件列表
        self._build_index()

    def _build_index(self):
        """构建文件索引"""
        for file_path in self.all_files:
            # 获取文件名（不含扩展名）
            basename = os.path.basename(file_path)
            name_without_ext = os.path.splitext(basename)[0]

            # 获取父文件夹名
            parent_dir = os.path.basename(os.path.dirname(file_path))

            # 索引文件名
            self._add_to_index(name_without_ext, file_path)

            # 索引父文件夹名
            if parent_dir and not parent_dir.startswith('Data_'):
                # 过滤掉临时前缀（如 Data_2026-02-12...）
                self._add_to_index(parent_dir, file_path)

    def _add_to_index(self, key: str, file_path: str):
        """添加文件到索引"""
        # 标准化键：去除空格、横线、下划线，统一小写
        normalized = self._normalize_key(key)
        if not normalized:
            return

        if normalized not in self.file_index:
            self.file_index[normalized] = []
        self.file_index[normalized].append(file_path)

    def _normalize_key(self, key: str) -> str:
        """标准化键：去除空格、横线、下划线，统一小写"""
        if not key:
            return ""
        # 去除常见分隔符，统一小写
        return re.sub(r'[\s\-_]', '', key.lower())

    def _extract_order_number_from_folder(self, folder_name: str) -> Optional[str]:
        """
        从文件夹名中提取订单号
        例如: ZX2602MU89N-37件-需要审核草单 -> ZX2602MU89N
        """
        if not folder_name:
            return None

        # 常见的订单号模式
        # 1. 以字母开头，后跟数字（可能带有字母）
        patterns = [
            r'^([A-Za-z]+\d+[A-Za-z0-9]*)',  # ZX2602MU89N
            r'^(\d+)',  # 纯数字
            r'([A-Za-z]+\d+)',  # 字母+数字组合
        ]

        for pattern in patterns:
            match = re.search(pattern, folder_name)
            if match:
                return match.group(1)

        return None

    def _get_file_type(self, file_path: str) -> str:
        """获取文件类型"""
        ext = os.path.splitext(file_path)[1].lower()
        if ext == '.pdf':
            return 'pdf'
        elif ext in EXCEL_EXTENSIONS:
            return 'excel'
        elif ext in IMAGE_EXTENSIONS:
            return 'image'
        return 'other'

    def _create_matched_file(self, file_path: str, confidence: float = 1.0) -> MatchedFile:
        """创建MatchedFile对象"""
        folder_name = os.path.basename(os.path.dirname(file_path))
        return MatchedFile(
            file_path=file_path,
            file_type=self._get_file_type(file_path),
            folder_name=folder_name,
            confidence=confidence
        )

    def match_order(self, order_number: str) -> List[MatchedFile]:
        """
        匹配订单号
        :param order_number: 订单号
        :return: 匹配的文件列表
        """
        if not order_number:
            return []

        matches: List[MatchedFile] = []
        normalized_order = self._normalize_key(order_number)

        # 策略1: 精确匹配（文件名）
        if normalized_order in self.file_index:
            for path in self.file_index[normalized_order]:
                matches.append(self._create_matched_file(path, 1.0))
            return matches

        # 策略2: 精确匹配（文件夹名）
        for key, paths in self.file_index.items():
            if key == normalized_order:
                for path in paths:
                    matches.append(self._create_matched_file(path, 1.0))
                if matches:
                    return matches

        # 策略3: 包含匹配（文件夹名包含订单号）
        for key, paths in self.file_index.items():
            if normalized_order in key:
                for path in paths:
                    matches.append(self._create_matched_file(path, 0.8))

        # 策略4: 反向包含（订单号包含在key中）
        if not matches:
            for key, paths in self.file_index.items():
                if key in normalized_order and len(key) >= 4:  # 避免太短的匹配
                    for path in paths:
                        matches.append(self._create_matched_file(path, 0.6))

        # 去重（根据文件路径）
        seen = set()
        unique_matches = []
        for m in matches:
            if m.file_path not in seen:
                seen.add(m.file_path)
                unique_matches.append(m)

        return unique_matches

    def match_summary_table(self, summary: SummaryTable) -> SummaryTable:
        """
        为汇总表匹配文件
        :param summary: 汇总表
        :return: 更新后的汇总表
        """
        for row in summary.rows:
            if not row.order_number:
                row.match_status = "未找到"
                continue

            matched_files = self.match_order(row.order_number)

            if matched_files:
                row.matched_files = matched_files
                row.match_status = "已匹配"
                # 保存父文件夹名供参考
                row.folder_name_reference = matched_files[0].folder_name
            else:
                row.match_status = "未找到"

        return summary

    def get_all_folders(self) -> List[str]:
        """获取所有文件夹名"""
        folders = set()
        for file_path in self.all_files:
            parent = os.path.basename(os.path.dirname(file_path))
            if parent and not parent.startswith('Data_'):
                folders.add(parent)
        return sorted(list(folders))

    def get_unmatched_folders(self, summary: SummaryTable) -> List[str]:
        """获取未匹配的文件夹"""
        matched_order_numbers = {row.order_number for row in summary.rows if row.match_status == "已匹配"}

        unmatched = []
        for folder in self.get_all_folders():
            order_num = self._extract_order_number_from_folder(folder)
            if order_num and order_num not in matched_order_numbers:
                unmatched.append(folder)

        return unmatched
