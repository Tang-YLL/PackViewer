"""
Excel处理器 - 处理Excel文件，支持合并单元格和筛选
"""
import os
import re
from typing import List, Dict, Optional, Any, Callable, Tuple
from dataclasses import dataclass

try:
    import openpyxl
    from openpyxl.cell.cell import MergedCell
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

try:
    import xlrd
    HAS_XLRD = True
except ImportError:
    HAS_XLRD = False

from .extractor import ArchiveExtractor
from .summary_model import SummaryTable, SummaryRow


# 合并单元格范围缓存
@dataclass
class MergedRange:
    """合并单元格范围"""
    min_row: int
    max_row: int
    min_col: int
    max_col: int
    value: Any

    def contains(self, row: int, col: int) -> bool:
        """检查坐标是否在合并范围内"""
        return (self.min_row <= row <= self.max_row and
                self.min_col <= col <= self.max_col)


class ExcelProcessor:
    """Excel处理器 - 处理合并单元格和筛选"""

    def __init__(self):
        self.merged_ranges: List[MergedRange] = []
        self.workbook = None
        self.worksheet = None
        self._is_xls = False  # 标记是否为.xls格式
        self._xls_rows = 0
        self._xls_cols = 0

    def load_excel(self, excel_path: str) -> bool:
        """加载Excel文件（自动识别.xlsx/.xls格式）"""
        ext = os.path.splitext(excel_path)[1].lower()

        if ext == ".xls":
            return self._load_xls(excel_path)
        else:
            return self._load_xlsx(excel_path)

    def _load_xlsx(self, excel_path: str) -> bool:
        """使用openpyxl加载.xlsx文件"""
        if not HAS_OPENPYXL:
            raise ImportError("openpyxl未安装，请运行: pip install openpyxl")

        try:
            self._is_xls = False
            self.workbook = openpyxl.load_workbook(excel_path, data_only=True)
            self.worksheet = self.workbook.active
            self._cache_merged_ranges()
            return True
        except Exception as e:
            print(f"加载Excel失败: {e}")
            return False

    def _load_xls(self, excel_path: str) -> bool:
        """使用xlrd加载.xls文件"""
        if not HAS_XLRD:
            raise ImportError("xlrd未安装，请运行: pip install xlrd")

        try:
            self._is_xls = True
            self.workbook = xlrd.open_workbook(excel_path)
            self.worksheet = self.workbook.sheet_by_index(0)
            self._xls_rows = self.worksheet.nrows
            self._xls_cols = self.worksheet.ncols
            self.merged_ranges = []  # .xls不支持合并单元格
            return True
        except Exception as e:
            print(f"加载.xls失败: {e}")
            return False

    def _cache_merged_ranges(self):
        """缓存合并单元格范围"""
        self.merged_ranges = []
        if not self.worksheet:
            return

        for merged in self.worksheet.merged_cells.ranges:
            # 获取左上角单元格的值
            top_left = self.worksheet.cell(merged.min_row, merged.min_col)
            value = top_left.value

            self.merged_ranges.append(MergedRange(
                min_row=merged.min_row,
                max_row=merged.max_row,
                min_col=merged.min_col,
                max_col=merged.max_col,
                value=value
            ))

    def get_cell_value(self, row: int, col: int) -> Any:
        """获取单元格值，自动处理合并单元格"""
        if not self.worksheet:
            return None

        if self._is_xls:
            # xlrd使用0-based索引
            if row < 1 or col < 1:
                return None
            try:
                return self.worksheet.cell_value(row - 1, col - 1)
            except Exception:
                return None

        cell = self.worksheet.cell(row, col)

        # 如果是合并单元格，返回合并范围的值
        if isinstance(cell, MergedCell):
            for merged in self.merged_ranges:
                if merged.contains(row, col):
                    return merged.value
            return None

        return cell.value

    def _get_max_column(self) -> int:
        """获取最大列数"""
        if self._is_xls:
            return self._xls_cols
        return self.worksheet.max_column

    def _get_max_row(self) -> int:
        """获取最大行数"""
        if self._is_xls:
            return self._xls_rows
        return self.worksheet.max_row

    def get_data_range(self) -> Tuple[int, int, int, int]:
        """获取实际数据范围（跳过全空行和全空列）

        返回: (first_row, last_row, first_col, last_col)
        """
        if not self.worksheet:
            return 0, 0, 0, 0

        max_col = self._get_max_column()
        max_row = self._get_max_row()

        # 找出有数据的列
        first_col = max_col + 1
        last_col = 0
        for col in range(1, max_col + 1):
            for row in range(1, max_row + 1):
                value = self.get_cell_value(row, col)
                if value is not None and str(value).strip() != "":
                    first_col = min(first_col, col)
                    last_col = max(last_col, col)
                    break

        # 找出有数据的行
        first_row = max_row + 1
        last_row = 0
        for row in range(1, max_row + 1):
            for col in range(1, max_col + 1):
                value = self.get_cell_value(row, col)
                if value is not None and str(value).strip() != "":
                    first_row = min(first_row, row)
                    last_row = max(last_row, row)
                    break

        if first_col > max_col or last_col < 1:
            return 0, 0, 0, 0
        if first_row > max_row or last_row < 1:
            return 0, 0, 0, 0

        return first_row, last_row, first_col, last_col

    def find_column_by_keywords(self, keywords: List[str]) -> Optional[int]:
        """根据关键词查找列索引"""
        if not self.worksheet:
            return None

        # 从第一行查找表头
        max_col = self._get_max_column()
        for col in range(1, max_col + 1):
            header_value = self.get_cell_value(1, col)
            if header_value:
                header_str = str(header_value).lower()
                for keyword in keywords:
                    if keyword.lower() in header_str:
                        return col
        return None

    def find_order_number_column(self) -> Optional[int]:
        """查找订单号列"""
        return self.find_column_by_keywords(["订单号", "订单编号", "订单号(OR"])

    def find_general_trade_column(self) -> Optional[int]:
        """查找是否列"""
        return self.find_column_by_keywords(["是否一般贸易", "一般贸易", "贸易类型"])

    def get_all_rows(self, max_rows: int = 10000) -> List[Dict[str, Any]]:
        """获取所有行数据"""
        if not self.worksheet:
            return []

        rows = []
        headers = []

        max_col = self._get_max_column()
        max_row = self._get_max_row()

        # 获取表头
        for col in range(1, max_col + 1):
            value = self.get_cell_value(1, col)
            headers.append(str(value) if value is not None else f"列{col}")

        # 获取数据行
        for row_idx in range(2, min(max_row + 1, max_rows + 1)):
            row_data = {}
            for col_idx, header in enumerate(headers, start=1):
                value = self.get_cell_value(row_idx, col_idx)
                row_data[header] = value
            rows.append(row_data)

        return rows

    def filter_by_general_trade(self, rows: List[Dict[str, Any]],
                                 general_trade_col: int) -> List[Dict[str, Any]]:
        """筛选是否一般贸易为"是"的行"""
        filtered = []

        # 找到表头行
        headers = []
        max_col = self._get_max_column()
        for col in range(1, max_col + 1):
            value = self.get_cell_value(1, col)
            headers.append(str(value) if value is not None else f"列{col}")

        # 获取列名
        col_name = headers[general_trade_col - 1] if general_trade_col <= len(headers) else ""

        for row in rows:
            value = row.get(col_name, "")
            if value and str(value).strip() in ["是", "Yes", "YES", "yes", "√", "✓"]:
                filtered.append(row)

        return filtered

    def close(self):
        """关闭工作簿"""
        if self.workbook:
            # xlrd 没有 close 方法
            if not self._is_xls and hasattr(self.workbook, 'close'):
                self.workbook.close()
            self.workbook = None
            self.worksheet = None
            self.merged_ranges = []
            self._is_xls = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


class SummaryExcelBuilder:
    """汇总表构建器"""

    def __init__(self):
        self.excel_processor = ExcelProcessor()
        self.archive_extractor = ArchiveExtractor()

    def create_summary_from_excel(
        self,
        excel_path: str,
        progress_callback: Optional[Callable[[int, int, str], None]] = None
    ) -> SummaryTable:
        """从Excel文件创建汇总表"""
        summary = SummaryTable()
        summary.source_file = excel_path

        try:
            # 加载Excel
            if progress_callback:
                progress_callback(0, 100, "加载Excel文件...")

            if not self.excel_processor.load_excel(excel_path):
                raise ValueError(f"无法加载Excel文件: {excel_path}")

            # 设置标题
            if self.excel_processor._is_xls:
                summary.title = self.excel_processor.worksheet.name
            else:
                summary.title = self.excel_processor.worksheet.title

            # 获取表头
            max_col = self.excel_processor._get_max_column()
            for col in range(1, max_col + 1):
                value = self.excel_processor.get_cell_value(1, col)
                summary.original_headers.append(str(value) if value else "")

            # 查找关键列
            order_col = self.excel_processor.find_order_number_column()
            general_trade_col = self.excel_processor.find_general_trade_column()

            summary.col_order_number = order_col if order_col else -1
            summary.col_is_general_trade = general_trade_col if general_trade_col else -1

            # 获取所有行
            if progress_callback:
                progress_callback(30, 100, "读取数据...")

            all_rows = self.excel_processor.get_all_rows()
            total_rows = len(all_rows)

            # 筛选"是否一般贸易=是"的行
            if progress_callback:
                progress_callback(50, 100, "筛选数据...")

            if general_trade_col:
                filtered_rows = self.excel_processor.filter_by_general_trade(
                    all_rows, general_trade_col
                )
            else:
                # 如果没找到"是否一般贸易"列，返回所有行
                filtered_rows = all_rows

            # 创建SummaryRow
            if progress_callback:
                progress_callback(70, 100, "构建汇总表...")

            for idx, row_data in enumerate(filtered_rows):
                order_num = ""
                if summary.col_order_number > 0 and summary.col_order_number <= len(summary.original_headers):
                    order_num = str(row_data.get(summary.original_headers[summary.col_order_number - 1], ""))

                row = SummaryRow(
                    original_data=row_data,
                    order_number=order_num,
                    is_general_trade="是"
                )
                summary.add_row(row)

            if progress_callback:
                progress_callback(100, 100, f"完成，共{len(summary.rows)}行")

        finally:
            self.excel_processor.close()

        return summary

    def create_summary_from_archive(
        self,
        archive_path: str,
        progress_callback: Optional[Callable[[int, int, str], None]] = None
    ) -> SummaryTable:
        """从压缩包创建汇总表（解压后处理Excel）"""
        summary = SummaryTable()
        summary.source_file = archive_path

        try:
            if progress_callback:
                progress_callback(0, 100, "解压文件...")

            # 解压压缩包
            pdf_files, excel_files, _ = self.archive_extractor.extract(archive_path)

            if not excel_files:
                raise ValueError("压缩包中没有Excel文件")

            # 收集所有Excel数据
            all_data = []
            total = len(excel_files)

            for idx, excel_path in enumerate(excel_files):
                if progress_callback:
                    progress_callback(
                        int((idx / total) * 50),
                        100,
                        f"处理Excel {idx + 1}/{total}"
                    )

                # 加载并处理Excel
                with ExcelProcessor() as processor:
                    if not processor.load_excel(excel_path):
                        continue

                    # 获取表头（只用一次）
                    if not summary.original_headers:
                        max_col = processor._get_max_column()
                        for col in range(1, max_col + 1):
                            value = processor.get_cell_value(1, col)
                            summary.original_headers.append(
                                str(value) if value else f"列{col}"
                            )

                    # 查找关键列
                    if summary.col_order_number == -1:
                        summary.col_order_number = processor.find_order_number_column()
                    if summary.col_is_general_trade == -1:
                        summary.col_is_general_trade = processor.find_general_trade_column()

                    # 获取所有行
                    rows = processor.get_all_rows()

                    # 筛选
                    if summary.col_is_general_trade > 0:
                        filtered = processor.filter_by_general_trade(
                            rows, summary.col_is_general_trade
                        )
                    else:
                        filtered = rows

                    all_data.extend(filtered)

            # 创建SummaryRow
            if progress_callback:
                progress_callback(80, 100, "构建汇总表...")

            summary.title = os.path.basename(archive_path)

            for idx, row_data in enumerate(all_data):
                order_num = ""
                if summary.col_order_number > 0 and summary.col_order_number <= len(summary.original_headers):
                    order_num = str(row_data.get(summary.original_headers[summary.col_order_number - 1], ""))

                row = SummaryRow(
                    original_data=row_data,
                    order_number=order_num,
                    is_general_trade="是"
                )
                summary.add_row(row)

            if progress_callback:
                progress_callback(100, 100, f"完成，共{len(summary.rows)}行")

        finally:
            self.archive_extractor.cleanup()

        return summary

    def cleanup(self):
        """清理资源"""
        self.archive_extractor.cleanup()
