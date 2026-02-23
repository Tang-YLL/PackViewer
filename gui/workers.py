"""后台工作线程"""

import os

from PySide6.QtCore import QThread, Signal


class ExcelSummaryWorker(QThread):
    """Excel汇总工作线程 - 后台处理解压和Excel合并"""

    progress = Signal(int, int, str)
    finished = Signal(bool, str, object)
    log = Signal(str)

    def __init__(self, archive_path: str, archive_extractor):
        super().__init__()
        self.archive_path = archive_path
        self.archive_extractor = archive_extractor
        self._is_cancelled = False

    def run(self):
        """执行解压和合并任务"""
        import os
        import time
        import openpyxl
        from core.excel_processor import ExcelProcessor
        from core.summary_model import SummaryTable, SummaryRow

        log_file = open("debug_excel.log", "w", encoding="utf-8")
        def dbg(msg):
            log_file.write(msg + "\n")
            log_file.flush()
            self.log.emit(msg)

        try:
            t0 = time.time()
            dbg(f"[START] 开始处理: {os.path.basename(self.archive_path)}")
            self.progress.emit(0, 100, "解压中...")

            t1 = time.time()
            pdf_files, excel_files, image_files = self.archive_extractor.extract(
                self.archive_path
            )
            dbg(f"[TIME] 解压耗时: {time.time() - t1:.2f}秒")

            if not excel_files:
                self.finished.emit(True, "没有找到Excel文件", None)
                return

            self.progress.emit(30, 100, f"找到 {len(excel_files)} 个Excel文件")
            dbg(f"[INFO] 找到 {len(excel_files)} 个Excel文件")

            summary = SummaryTable()
            summary.source_file = self.archive_path
            summary.title = os.path.basename(self.archive_path)

            no_files = []
            yes_files = []
            total = len(excel_files)

            for idx, excel_path in enumerate(excel_files):
                if self._is_cancelled:
                    break

                file_name = os.path.basename(excel_path)
                ext = os.path.splitext(excel_path)[1].lower()

                dbg(f"[FILE {idx + 1}/{total}] 开始读取: {file_name}")
                t_file = time.time()
                self.progress.emit(
                    30 + int((idx / total) * 60),
                    100,
                    f"处理 {file_name}"
                )

                try:
                    # 使用 ExcelProcessor 支持 .xls 和 .xlsx
                    with ExcelProcessor() as processor:
                        if not processor.load_excel(excel_path):
                            dbg(f"[ERROR] 无法加载: {file_name}")
                            continue

                        # 获取表头
                        max_col = processor._get_max_column()
                        headers = []
                        for c in range(1, max_col + 1):
                            value = processor.get_cell_value(1, c)
                            headers.append(str(value) if value is not None else "")

                        if not summary.original_headers:
                            summary.original_headers = headers

                        # 查找一般贸易列
                        col_trade = None
                        for i, header in enumerate(headers):
                            header_lower = header.lower()
                            if '一般贸易' in header_lower or '贸易类型' in header_lower:
                                col_trade = i + 1  # ExcelProcessor 使用 1-based 索引
                                break

                        if summary.col_is_general_trade == -1 and col_trade:
                            summary.col_is_general_trade = col_trade

                        has_yes = False
                        has_no = False

                        if col_trade:
                            # 获取实际数据范围，避免处理大量空行
                            first_row, last_row, first_col, last_col = processor.get_data_range()
                            dbg(f"[DEBUG] {file_name} 数据范围: 行{first_row}-{last_row}, 列{first_col}-{last_col}")

                            if first_row == 0 or last_row == 0:
                                dbg(f"[SKIP] 文件为空: {file_name}")
                                no_files.append(excel_path)
                            else:
                                # 只读取数据范围内的行
                                for row_idx in range(first_row + 1, last_row + 1):
                                    col_name = headers[col_trade - 1]
                                    value = processor.get_cell_value(row_idx, col_trade)
                                    val_str = str(value).strip() if value is not None else ""
                                    if val_str in ['是', 'Yes', 'YES', 'yes', '√', '✓']:
                                        has_yes = True
                                    elif val_str in ['否', 'No', 'NO', 'no']:
                                        has_no = True
                                    if has_yes and has_no:
                                        break

                                if has_yes:
                                    yes_files.append(excel_path)
                                    dbg(f"[MATCH] {file_name} 一般贸易=是")
                                elif has_no:
                                    no_files.append(excel_path)
                                    dbg(f"[MATCH] {file_name} 一般贸易=否")
                                else:
                                    no_files.append(excel_path)
                                    dbg(f"[SKIP] {file_name} 无一般贸易数据，归入否")
                        else:
                            no_files.append(excel_path)
                            dbg(f"[SKIP] {file_name} 无一般贸易列，归入否")

                    dbg(f"[TIME] {file_name} 解析耗时: {time.time() - t_file:.2f}秒")

                except Exception as e:
                    import traceback
                    dbg(f"[ERROR] 读取 {file_name} 失败: {str(e)}\n{traceback.format_exc()}")
                    continue

            dbg(f"[DONE] 总耗时: {time.time() - t0:.2f}秒")

            self.progress.emit(100, 100, f"完成，否:{len(no_files)} 是:{len(yes_files)}")
            self.finished.emit(True, f"筛选完成: 否={len(no_files)}个, 是={len(yes_files)}个", (summary, no_files, yes_files))
            log_file.close()

        except Exception as e:
            import traceback
            dbg(f"[EXCEPTION] {str(e)}\n{traceback.format_exc()}")
            log_file.close()
            self.finished.emit(False, f"错误: {str(e)}\n{traceback.format_exc()}", None)

    def cancel(self):
        """取消任务"""
        self._is_cancelled = True


class OCRWorker(QThread):
    """OCR工作线程 - 后台处理图片OCR"""

    finished = Signal(str)
    error = Signal(str)

    def __init__(self, image_path: str):
        super().__init__()
        self.image_path = image_path

    def run(self):
        """执行OCR识别"""
        try:
            from PIL import Image
            from gui.preview import ocr_image_region

            if not os.path.exists(self.image_path):
                self.error.emit(f"文件不存在: {self.image_path}")
                return

            img = Image.open(self.image_path)
            text = ocr_image_region(img, (0, 0, img.width, img.height))

            if not text or text in ["未识别到文字", "OCR库未安装"]:
                self.finished.emit("")
            else:
                self.finished.emit(text)

        except Exception as e:
            self.error.emit(f"OCR识别失败: {str(e)}")
