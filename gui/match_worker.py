"""匹配工作线程 - 后台执行文件匹配和信息提取"""

import os
from typing import List, Dict, Any
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QApplication

from core.document_matcher import DocumentMatcher
from core.info_extractor import BatchInfoExtractor
from core.summary_model import SummaryTable, SummaryRow, MatchedFile


class MatchWorker(QThread):
    """匹配工作线程 - 执行订单号匹配和信息提取"""

    progress = Signal(int, int, str)  # (current, total, message)
    matched = Signal(object)  # SummaryRow 对象
    finished = Signal(bool, str)  # (success, message)
    log = Signal(str)  # 日志消息

    def __init__(
        self, summary: SummaryTable, all_files: List[str], extract_info: bool = True
    ):
        super().__init__()
        self.summary = summary
        self.all_files = all_files
        self.extract_info = extract_info
        self._is_cancelled = False

    def run(self):
        """执行匹配任务"""
        try:
            total_rows = len(self.summary.rows)

            # 阶段1: 订单号匹配
            self.log.emit(f"开始匹配 {total_rows} 个订单...")
            self.progress.emit(0, 100, "构建文件索引...")

            matcher = DocumentMatcher(self.all_files)

            self.progress.emit(10, 100, "执行订单号匹配...")

            for idx, row in enumerate(self.summary.rows):
                if self._is_cancelled:
                    break

                if not row.order_number:
                    row.match_status = "未找到"
                    self.matched.emit(row)
                    continue

                matched_files = matcher.match_order(row.order_number)

                if matched_files:
                    row.matched_files = matched_files
                    row.match_status = "已匹配"
                    row.folder_name_reference = matched_files[0].folder_name
                else:
                    row.match_status = "未找到"

                self.matched.emit(row)
                progress_percent = 10 + int((idx + 1) / total_rows * 40)
                self.progress.emit(progress_percent, 100, f"匹配中: {row.order_number}")

            # 阶段2: 信息提取
            if self.extract_info:
                self.progress.emit(50, 100, "提取文件信息...")
                self.log.emit("开始提取文件信息...")

                extractor = BatchInfoExtractor()

                # 收集需要提取信息的文件
                files_to_extract: List[str] = []
                for row in self.summary.rows:
                    for matched_file in row.matched_files:
                        files_to_extract.append(matched_file.file_path)

                # 批量提取
                if files_to_extract:
                    extract_results = extractor.extract_from_files(
                        files_to_extract,
                        progress_callback=lambda cur, tot, msg: self.progress.emit(
                            50 + int(cur / tot * 40), 100, msg
                        ),
                    )

                    # 将提取的信息合并到汇总表
                    self.progress.emit(90, 100, "合并提取结果...")

                    for row in self.summary.rows:
                        for matched_file in row.matched_files:
                            file_path = matched_file.file_path
                            if file_path in extract_results:
                                info = extract_results[file_path]
                                # 优先使用文件内容信息
                                if "quantity" in info and info["quantity"]:
                                    row.quantity = info["quantity"]
                                if "country" in info and info["country"]:
                                    row.country = info["country"]
                                if "customs_header" in info and info["customs_header"]:
                                    row.customs_header = info["customs_header"]
                                if (
                                    "supervision_mode" in info
                                    and info["supervision_mode"]
                                ):
                                    row.supervision_mode = info["supervision_mode"]

            self.progress.emit(100, 100, "完成")
            self.finished.emit(
                True,
                f"匹配完成! 已匹配: {self.summary.get_matched_count()}/{total_rows}",
            )

        except Exception as e:
            import traceback

            error_msg = f"错误: {str(e)}\n{traceback.format_exc()}"
            self.log.emit(error_msg)
            self.finished.emit(False, f"匹配失败: {str(e)}")

    def cancel(self):
        """取消任务"""
        self._is_cancelled = True
