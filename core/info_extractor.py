"""
信息提取器 - 从PDF/图片/Excel中提取信息
"""
import os
import re
from typing import Dict, Optional, Any, List

# 可选依赖
try:
    from PIL import Image
    import numpy as np
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    from rapidocr_onnxruntime import RapidOCR
    HAS_RAPIDOCR = True
except ImportError:
    HAS_RAPIDOCR = False


class InfoExtractor:
    """信息提取器 - 从文件中提取结构化信息"""

    # 正则表达式模式
    PATTERNS = {
        # 件数
        'quantity': [
            r'(\d+)\s*件',
            r'件数[：:]\s*(\d+)',
            r'数量[：:]\s*(\d+)',
            r'共\s*(\d+)\s*件',
            r'Total[:\s]+(\d+)',
        ],
        # 国家
        'country': [
            r'目的国[：:]\s*([^\n\d]{1,20})',
            r'国家[：:]\s*([^\n\d]{1,20})',
            r'运往[：:]\s*([^\n\d]{1,20})',
            r'收货国[：:]\s*([^\n\d]{1,20})',
            r'Country[:\s]+([^\n\d]{1,20})',
        ],
        # 报关抬头（公司名）
        'customs_header': [
            r'报关抬头[：:]\s*([^\n]{2,50})',
            r'经营单位[：:]\s*([^\n]{2,50})',
            r'收发货人[：:]\s*([^\n]{2,50})',
            r'企业名称[：:]\s*([^\n]{2,50})',
            r'公司[名称]*[：:]\s*([^\n]{2,50})',
            r'Company[:\s]+([^\n]{2,50})',
        ],
        # 收货人（简化版）
        'consignee': [
            r'收货人[：:]\s*([^\n]{2,50})',
            r'境内收货人[：:]\s*([^\n]{2,50})',
            r'收货单位[：:]\s*([^\n]{2,50})',
            r'收件人[：:]\s*([^\n]{2,50})',
        ],
        # 监管方式
        'supervision_mode': [
            r'监管方式[：:]\s*([^\n]{2,30})',
            r'贸易方式[：:]\s*([^\n]{2,30})',
            r'海关监管[：:]\s*([^\n]{2,30})',
            r'进出口[：:]\s*([^\n]{2,30})',
            r'Mode[:\s]+([^\n]{2,30})',
        ],
    }

    # 用于坐标提取的字段搜索模式
    FIELD_SEARCH_PATTERNS = {
        'consignee': '发货人',
        'quantity': '件数',
        'supervision_mode': '监管方式',
    }

    def __init__(self):
        self.ocr_engine = None
        if HAS_RAPIDOCR:
            try:
                self.ocr_engine = RapidOCR()
            except Exception:
                pass

    def extract_from_file(self, file_path: str) -> Dict[str, Any]:
        """
        从文件中提取信息
        :param file_path: 文件路径
        :return: 提取的信息字典
        """
        if not os.path.exists(file_path):
            return {}

        ext = os.path.splitext(file_path)[1].lower()

        if ext == '.pdf':
            return self._extract_from_pdf(file_path)
        elif ext in {'.xlsx', '.xls', '.xlsm'}:
            return self._extract_from_excel(file_path)
        elif ext in {'.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif'}:
            return self._extract_from_image(file_path)

        return {}

    def _extract_from_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """从PDF提取信息"""
        from .pdf_parser import PDFParser

        try:
            with PDFParser(pdf_path) as parser:
                # 只提取前3页，提高效率
                text = ""
                for page_num in range(min(3, parser.get_page_count())):
                    page_text = parser.get_page_text(page_num)
                    if page_text:
                        text += page_text + "\n"

                return self._parse_text(text)
        except Exception as e:
            print(f"PDF提取失败: {e}")
            return {}

    def _extract_from_excel(self, excel_path: str) -> Dict[str, Any]:
        """从Excel提取信息"""
        try:
            import openpyxl

            wb = openpyxl.load_workbook(excel_path, data_only=True)
            ws = wb.active

            # 提取所有文本
            text = ""
            for row in ws.iter_rows(max_row=50, values_only=True):
                for cell in row:
                    if cell:
                        text += str(cell) + "\n"

            wb.close()
            return self._parse_text(text)
        except Exception as e:
            print(f"Excel提取失败: {e}")
            return {}

    def _extract_from_image(self, image_path: str) -> Dict[str, Any]:
        """从图片提取信息（OCR）"""
        if not HAS_PIL or not self.ocr_engine:
            return {}

        try:
            img = Image.open(image_path)
            img_array = np.array(img)

            result, _ = self.ocr_engine(img_array)

            if result is None:
                return {}

            # 合并所有识别文本
            text = "\n".join([item[1] for item in result])

            return self._parse_text(text)
        except Exception as e:
            print(f"图片OCR提取失败: {e}")
            return {}

    def _parse_text(self, text: str) -> Dict[str, Any]:
        """使用正则表达式解析文本"""
        extracted = {}

        for field, patterns in self.PATTERNS.items():
            for pattern in patterns:
                match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
                if match:
                    value = match.group(1).strip()
                    if value and len(value) <= 50:  # 过滤过长的值
                        extracted[field] = value
                        break

        return extracted

    def extract_from_folder_name(self, folder_name: str) -> Dict[str, Any]:
        """
        从文件夹名提取参考信息
        :param folder_name: 文件夹名，如 ZX2602MU89N-37件-需要审核草单
        :return: 参考信息字典
        """
        extracted = {}

        # 件数
        quantity_match = re.search(r'(\d+)\s*件', folder_name)
        if quantity_match:
            extracted['quantity_reference'] = quantity_match.group(1)

        # 提取订单号（通常在开头）
        order_match = re.match(r'^([A-Za-z]+\d+[A-Za-z0-9]*)', folder_name)
        if order_match:
            extracted['order_reference'] = order_match.group(1)

        # 检查是否包含特定国家
        countries = ['美国', '加拿大', '日本', '韩国', '德国', '法国', '英国', '澳大利亚']
        for country in countries:
            if country in folder_name:
                extracted['country_reference'] = country
                break

        return extracted

    def extract_field_coordinates(self, pdf_path: str, page_num: int = 0) -> Dict[str, List[dict]]:
        """
        从PDF中提取字段坐标

        Args:
            pdf_path: PDF文件路径
            page_num: 页码（从0开始），默认第1页

        Returns:
            字段名到坐标列表的字典，如 {"收货人": [{"x0": 0, "y0": 0, "x1": 100, "y1": 20}], ...}
        """
        from .pdf_parser import PDFParser

        try:
            with PDFParser(pdf_path) as parser:
                return parser.find_field_coordinates(page_num, self.FIELD_SEARCH_PATTERNS)
        except Exception as e:
            print(f"提取字段坐标失败: {e}")
            return {}


class BatchInfoExtractor:
    """批量信息提取器"""

    def __init__(self):
        self.extractor = InfoExtractor()

    def extract_from_files(self, file_paths: List[str],
                          progress_callback=None) -> Dict[str, Dict[str, Any]]:
        """
        批量提取文件信息
        :param file_paths: 文件路径列表
        :param progress_callback: 进度回调 (current, total, message)
        :return: {file_path: extracted_info}
        """
        results = {}
        total = len(file_paths)

        for idx, file_path in enumerate(file_paths):
            if progress_callback:
                progress_callback(idx + 1, total, f"处理 {os.path.basename(file_path)}")

            results[file_path] = self.extractor.extract_from_file(file_path)

        return results

    def extract_with_folder_info(self, file_paths: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        提取信息并合并文件夹名中的参考信息
        """
        results = {}

        for file_path in file_paths:
            # 提取文件内容信息
            file_info = self.extractor.extract_from_file(file_path)

            # 提取文件夹名参考信息
            folder_name = os.path.basename(os.path.dirname(file_path))
            folder_info = self.extractor.extract_from_folder_name(folder_name)

            # 合并：文件内容优先，文件夹信息作为参考（带后缀）
            merged = {}
            for key, value in folder_info.items():
                merged[key] = value

            for key, value in file_info.items():
                merged[key] = value

            results[file_path] = merged

        return results
