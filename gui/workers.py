"""后台工作线程"""

import os
from typing import List

from PySide6.QtCore import QThread, Signal

from core.pdf_parser import PDFParser


class ExtractionWorker(QThread):
    """提取工作线程 - 后台处理PDF和Excel文件"""

    progress = Signal(int, int, str)
    finished = Signal(bool, str)
    log = Signal(str)

    def __init__(self, pdf_files: List[str], excel_files: List[str], output_dir: str):
        super().__init__()
        self.pdf_files = pdf_files
        self.excel_files = excel_files
        self.output_dir = output_dir
        self._is_cancelled = False

    def run(self):
        """执行提取任务"""
        try:
            all_files = self.pdf_files + self.excel_files
            total_files = len(all_files)

            for i, file_path in enumerate(all_files):
                if self._is_cancelled:
                    break

                file_name = os.path.basename(file_path)
                self.log.emit(f"正在处理: {file_name}")

                base_name = os.path.splitext(file_name)[0]
                file_output_dir = os.path.join(self.output_dir, base_name)
                os.makedirs(file_output_dir, exist_ok=True)

                ext = os.path.splitext(file_path)[1].lower()

                if ext == ".pdf":
                    self.process_pdf(file_path, file_output_dir, base_name)
                elif ext in {".xlsx", ".xls", ".xlsm"}:
                    self.process_excel(file_path, file_output_dir, base_name)

                self.progress.emit(i + 1, total_files, f"完成: {file_name}")

            self.finished.emit(True, "提取完成!")
        except Exception as e:
            self.finished.emit(False, f"错误: {str(e)}")

    def process_pdf(self, pdf_path: str, output_dir: str, base_name: str):
        """处理PDF文件"""
        with PDFParser(pdf_path) as parser:
            text = parser.extract_all_text()
            if text:
                text_path = os.path.join(output_dir, f"{base_name}.txt")
                with open(text_path, "w", encoding="utf-8") as f:
                    f.write(text)
                self.log.emit(f"  文本已保存: {base_name}.txt")

            image_files = parser.save_all_as_images(output_dir)
            self.log.emit(f"  图片已保存: {len(image_files)} 张")

    def process_excel(self, excel_path: str, output_dir: str, base_name: str):
        """处理Excel文件"""
        import shutil

        dest_path = os.path.join(output_dir, os.path.basename(excel_path))
        shutil.copy2(excel_path, dest_path)
        self.log.emit(f"  Excel已复制: {os.path.basename(excel_path)}")

    def cancel(self):
        """取消任务"""
        self._is_cancelled = True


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
                dbg(f"[FILE {idx + 1}/{total}] 开始读取: {file_name}")
                t_file = time.time()
                self.progress.emit(
                    30 + int((idx / total) * 60),
                    100,
                    f"处理 {file_name}"
                )

                try:
                    t_read = time.time()
                    
                    import pandas as pd
                    
                    dbg(f"[DEBUG] {file_name} 开始pandas读取...")
                    df = pd.read_excel(excel_path, header=None, dtype=str)
                    dbg(f"[DEBUG] {file_name} pandas读取完成，开始dropna...")
                    df = df.dropna(how="all")
                    df = df.dropna(axis=1, how="all")
                    dbg(f"[DEBUG] {file_name} dropna完成")
                    
                    if df.empty:
                        dbg(f"[SKIP] 文件为空: {file_name}")
                        continue
                    
                    first_row = int(df.index.min())
                    last_row = int(df.index.max())
                    first_col = int(df.columns.min())
                    last_col = int(df.columns.max())
                    dbg(f"[DEBUG] {file_name} 数据范围: 行{first_row}-{last_row}, 列{first_col}-{last_col}")
                    
                    dbg(f"[DEBUG] {file_name} 开始openpyxl加载...")
                    wb = openpyxl.load_workbook(excel_path, data_only=True)
                    ws = wb.active
                    dbg(f"[DEBUG] {file_name} openpyxl加载完成")
                    
                    dbg(f"[DEBUG] {file_name} 开始读取合并单元格...")
                    merged_map = {}
                    for merged_range in ws.merged_cells.ranges:
                        min_r = merged_range.min_row - 1
                        max_r = merged_range.max_row - 1
                        min_c = merged_range.min_col - 1
                        max_c = merged_range.max_col - 1
                        for r in range(min_r, max_r + 1):
                            for c in range(min_c, max_c + 1):
                                merged_map[(r, c)] = (min_r, min_c)
                    dbg(f"[DEBUG] {file_name} 合并单元格读取完成，共{len(merged_map)}个映射")
                    
                    dbg(f"[DEBUG] {file_name} 开始读取表头...")
                    headers = []
                    for c in range(first_col, last_col + 1):
                        cell_key = (first_row, c)
                        if cell_key in merged_map:
                            actual_r, actual_c = merged_map[cell_key]
                            cell = ws.cell(row=actual_r + 1, column=actual_c + 1)
                        else:
                            cell = ws.cell(row=first_row + 1, column=c + 1)
                        headers.append(str(cell.value) if cell.value is not None else "")
                    
                    if not summary.original_headers:
                        summary.original_headers = headers

                    col_trade = None
                    for i, header in enumerate(headers):
                        header_lower = header.lower()
                        if '一般贸易' in header_lower or '贸易类型' in header_lower:
                            col_trade = i
                            break

                    if summary.col_is_general_trade == -1 and col_trade:
                        summary.col_is_general_trade = col_trade

                    has_yes = False
                    has_no = False
                    
                    if col_trade:
                        for r in range(first_row + 1, last_row + 1):
                            cell_key = (r, first_col + col_trade)
                            if cell_key in merged_map:
                                actual_r, actual_c = merged_map[cell_key]
                                cell = ws.cell(row=actual_r + 1, column=actual_c + 1)
                            else:
                                cell = ws.cell(row=r + 1, column=first_col + col_trade + 1)
                            
                            val_str = str(cell.value).strip() if cell.value is not None else ""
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
                    
                    wb.close()

                    dbg(f"[TIME] {file_name} 解析耗时: {time.time() - t_read:.2f}秒")

                except Exception as e:
                    dbg(f"[ERROR] 读取 {file_name} 失败: {str(e)}")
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
