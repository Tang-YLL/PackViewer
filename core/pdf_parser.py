import os
import io
from typing import List, Tuple, Optional, Callable
from PIL import Image

import fitz

try:
    from rapidocr_onnxruntime import RapidOCR
    HAS_OCR = True
except ImportError:
    HAS_OCR = False


class PDFParser:
    def __init__(self, pdf_path: str):
        self.pdf_path = pdf_path
        self.doc = fitz.open(pdf_path)
        self.page_count = self.doc.page_count
        self._ocr_engine = None
    
    @property
    def ocr_engine(self):
        if self._ocr_engine is None and HAS_OCR:
            self._ocr_engine = RapidOCR()
        return self._ocr_engine
    
    def close(self):
        if self.doc:
            self.doc.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
    
    def get_page_count(self) -> int:
        return self.page_count
    
    def get_page_image(self, page_num: int, zoom: float = 1.5) -> Optional[Image.Image]:
        if page_num < 0 or page_num >= self.page_count:
            return None
        
        page = self.doc[page_num]
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat)
        
        img_data = pix.tobytes("png")
        img = Image.open(io.BytesIO(img_data))
        return img
    
    def get_page_pixmap(self, page_num: int, zoom: float = 1.5) -> Optional[fitz.Pixmap]:
        if page_num < 0 or page_num >= self.page_count:
            return None
        
        page = self.doc[page_num]
        mat = fitz.Matrix(zoom, zoom)
        return page.get_pixmap(matrix=mat)
    
    def is_page_text_based(self, page_num: int) -> bool:
        if page_num < 0 or page_num >= self.page_count:
            return False

        page = self.doc[page_num]
        text = page.get_text()
        return len(text.strip()) > 0

    def get_text_in_rect(self, page_num: int, x0: int, y0: int, x1: int, y1: int) -> str:
        """提取PDF指定区域的文本

        Args:
            page_num: 页码（从0开始）
            x0, y0: 左上角坐标
            x1, y1: 右下角坐标

        Returns:
            提取的文本内容
        """
        if page_num < 0 or page_num >= self.page_count:
            return ""

        page = self.doc[page_num]
        # 创建矩形区域 (PyMuPDF坐标)
        rect = fitz.Rect(x0, y0, x1, y1)
        # 提取区域文本
        text = page.get_text("text", clip=rect)
        return text.strip()

    def get_text_coordinates(self, page_num: int, search_text: str) -> List[dict]:
        """获取文本在页面中的坐标位置

        Args:
            page_num: 页码（从0开始）
            search_text: 要搜索的文本

        Returns:
            包含坐标的字典列表 [{"text": "...", "x0": 0, "y0": 0, "x1": 0, "y1": 0}, ...]
        """
        if page_num < 0 or page_num >= self.page_count or not search_text:
            return []

        page = self.doc[page_num]
        # 使用search_for查找文本位置
        instances = page.search_for(search_text)

        results = []
        for rect in instances:
            results.append({
                "text": search_text,
                "x0": rect.x0,
                "y0": rect.y0,
                "x1": rect.x1,
                "y1": rect.y1
            })

        return results

    def find_field_coordinates(self, page_num: int, field_patterns: dict) -> dict:
        """根据字段模式查找字段坐标

        Args:
            page_num: 页码（从0开始）
            field_patterns: 字段名到搜索模式的字典，如 {"收货人": "收货人", "件数": "件"}

        Returns:
            字段名到坐标列表的字典
        """
        if page_num < 0 or page_num >= self.page_count:
            return {}

        page = self.doc[page_num]
        results = {}

        for field_name, search_text in field_patterns.items():
            if not search_text:
                continue
            instances = page.search_for(search_text)
            if instances:
                results[field_name] = []
                for rect in instances:
                    results[field_name].append({
                        "text": search_text,
                        "x0": rect.x0,
                        "y0": rect.y0,
                        "x1": rect.x1,
                        "y1": rect.y1
                    })

        return results
    
    def get_page_text(self, page_num: int) -> str:
        if page_num < 0 or page_num >= self.page_count:
            return ""
        
        page = self.doc[page_num]
        text = page.get_text()
        
        if len(text.strip()) > 0:
            return text
        
        if HAS_OCR and self.ocr_engine:
            return self._ocr_page(page_num)
        
        return ""
    
    def _ocr_page(self, page_num: int) -> str:
        img = self.get_page_image(page_num, zoom=2.0)
        if img is None:
            return ""
        
        import numpy as np
        img_array = np.array(img)
        
        result, _ = self.ocr_engine(img_array)
        
        if result is None or len(result) == 0:
            return ""
        
        texts = [item[1] for item in result]
        return "\n".join(texts)
    
    def extract_all_text(self, progress_callback: Optional[Callable] = None) -> str:
        all_text = []
        for i in range(self.page_count):
            text = self.get_page_text(i)
            if text:
                all_text.append(f"=== 第 {i + 1} 页 ===\n{text}")
            
            if progress_callback:
                progress_callback(i + 1, self.page_count)
        
        return "\n\n".join(all_text)
    
    def save_page_as_image(self, page_num: int, output_path: str, zoom: float = 2.0) -> bool:
        if page_num < 0 or page_num >= self.page_count:
            return False
        
        page = self.doc[page_num]
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat)
        
        pix.save(output_path)
        return True
    
    def save_all_as_images(self, output_dir: str, prefix: str = None, 
                          zoom: float = 2.0, progress_callback: Optional[Callable] = None) -> List[str]:
        if prefix is None:
            base_name = os.path.splitext(os.path.basename(self.pdf_path))[0]
            prefix = base_name
        
        os.makedirs(output_dir, exist_ok=True)
        saved_files = []
        
        for i in range(self.page_count):
            output_path = os.path.join(output_dir, f"{prefix}_page_{i + 1:03d}.png")
            if self.save_page_as_image(i, output_path, zoom):
                saved_files.append(output_path)
            
            if progress_callback:
                progress_callback(i + 1, self.page_count)
        
        return saved_files
    
    def get_metadata(self) -> dict:
        metadata = self.doc.metadata
        return {
            'title': metadata.get('title', ''),
            'author': metadata.get('author', ''),
            'subject': metadata.get('subject', ''),
            'keywords': metadata.get('keywords', ''),
            'creator': metadata.get('creator', ''),
            'producer': metadata.get('producer', ''),
            'creation_date': metadata.get('creationDate', ''),
            'modification_date': metadata.get('modDate', ''),
            'page_count': self.page_count
        }


def extract_pdf_text(pdf_path: str, output_path: Optional[str] = None,
                    progress_callback: Optional[Callable] = None) -> str:
    with PDFParser(pdf_path) as parser:
        text = parser.extract_all_text(progress_callback)
        
        if output_path and text:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(text)
        
        return text


def convert_pdf_to_images(pdf_path: str, output_dir: str,
                         progress_callback: Optional[Callable] = None) -> List[str]:
    with PDFParser(pdf_path) as parser:
        return parser.save_all_as_images(output_dir, progress_callback=progress_callback)


def get_pdf_info(pdf_path: str) -> dict:
    with PDFParser(pdf_path) as parser:
        info = parser.get_metadata()
        info['text_based_pages'] = sum(1 for i in range(parser.page_count) if parser.is_page_text_based(i))
        info['image_based_pages'] = parser.page_count - info['text_based_pages']
        return info
