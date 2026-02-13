# API接口文档

## 核心模块 (core/)

### ArchiveExtractor (core/extractor.py)

压缩包解压模块

```python
class ArchiveExtractor:
    def __init__(self):
        """初始化解压器"""

    def extract(self, archive_path: str, progress_callback: callable = None) -> str:
        """
        解压压缩包到临时目录

        Args:
            archive_path: 压缩包路径
            progress_callback: 进度回调函数 (current, total, message)

        Returns:
            临时目录路径

        Raises:
            RuntimeError: 不支持的格式或解压失败
        """

    def get_files(self, directory: str) -> List[Dict]:
        """
        获取目录下的文件列表

        Args:
            directory: 目录路径

        Returns:
            文件信息列表 [{"path": str, "name": str, "type": str, "size": int}]
        """

    def cleanup(self):
        """清理临时目录"""
```

---

### PDFParser (core/pdf_parser.py)

PDF解析和OCR模块

```python
class PDFParser:
    def __init__(self, pdf_path: str):
        """初始化PDF解析器"""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def close(self):
        """关闭解析器，释放资源"""

    def get_page_count(self) -> int:
        """获取页数"""

    def get_page_image(self, page_number: int, zoom: float = 1.5) -> QImage:
        """
        获取页面渲染图片

        Args:
            page_number: 页码 (0-based)
            zoom: 缩放倍数

        Returns:
            QImage对象
        """

    def get_page_text(self, page_number: int) -> str:
        """
        获取页面文本

        Returns:
            页面文本，失败返回空字符串
        """

    def _ocr_page(self, page_number: int) -> str:
        """OCR识别（内部方法）"""

    def extract_all_text(self) -> str:
        """提取所有页面文本"""
```

---

### ExcelProcessor (core/excel_processor.py)

Excel处理模块

```python
class ExcelProcessor:
    def __init__(self, file_path: str):
        """初始化Excel处理器"""

    def read_with_merged_cells(self) -> List[Dict]:
        """
        读取Excel（处理合并单元格）

        Returns:
            行数据列表，每行为字典
        """

    def filter_general_trade(self, rows: List[Dict]) -> List[Dict]:
        """
        筛选"是否一般贸易=是"的行

        Args:
            rows: 原始行数据

        Returns:
            筛选后的行数据
        """

    def extract_order_numbers(self, rows: List[Dict]) -> List[str]:
        """
        提取订单号

        Args:
            rows: 行数据

        Returns:
            订单号列表
        """


class SummaryExcelBuilder:
    """汇总表构建器"""

    def __init__(self):
        """初始化构建器"""

    def add_row(self, row_data: Dict):
        """添加一行数据"""

    def add_matched_file(self, order_number: str, file_info: Dict):
        """为指定订单添加匹配文件"""

    def build(self) -> BytesIO:
        """
        构建Excel

        Returns:
            Excel文件BytesIO对象
        """

    def save(self, output_path: str):
        """保存到文件"""
```

---

### DocumentMatcher (core/document_matcher.py)

文档匹配模块

```python
class DocumentMatcher:
    def __init__(self, summary_table: "SummaryTable"):
        """初始化匹配器"""

    def index_files(self, directory: str, progress_callback: callable = None):
        """
        索引目录下的所有文件

        Args:
            directory: 目录路径
            progress_callback: 进度回调
        """

    def match_all(self, progress_callback: callable = None) -> List[SummaryRow]:
        """
        执行所有匹配

        Returns:
            匹配后的SummaryRow列表
        """

    def match_order(self, order_number: str) -> List[MatchedFile]:
        """
        匹配指定订单号

        Args:
            order_number: 订单号

        Returns:
            匹配的文件列表
        """
```

---

### InfoExtractor (core/info_extractor.py)

信息提取模块

```python
class InfoExtractor:
    """信息提取器"""

    def __init__(self):
        """初始化提取器"""

    def extract_from_file(self, file_path: str) -> Dict:
        """
        从文件提取信息

        Args:
            file_path: 文件路径

        Returns:
            提取的信息字典 {
                "customs_header": str,  # 报关抬头
                "supervision_mode": str, # 监管方式
                "quantity": str,         # 件数
                "country": str           # 国家
            }
        """

    def extract_from_text(self, text: str) -> Dict:
        """
        从文本提取信息

        Args:
            text: 文本内容

        Returns:
            信息字典
        """

    def extract_from_folder_name(self, folder_name: str) -> Dict:
        """
        从文件夹名提取参考信息

        Args:
            folder_name: 文件夹名

        Returns:
            信息字典
        """
```

---

### SummaryTable (core/summary_model.py)

数据模型

```python
@dataclass
class MatchedFile:
    """匹配的文件"""
    file_path: str
    file_type: str  # 'pdf', 'excel', 'image'
    folder_name: str
    confidence: float  # 0.0-1.0


@dataclass
class SummaryRow:
    """汇总表行"""
    original_data: dict
    order_number: str
    is_general_trade: str
    matched_files: List[MatchedFile]
    quantity: Optional[str]
    country: Optional[str]
    customs_header: Optional[str]
    supervision_mode: Optional[str]
    match_status: str = "待匹配"


@dataclass
class SummaryTable:
    """汇总表"""
    source_file: str
    title: str
    rows: List[SummaryRow]
    original_headers: List[str]
```

---

## GUI模块 (gui/)

### UnifiedMainWindow (gui/unified_main_window.py)

统一主窗口（3标签页）

```python
class UnifiedMainWindow(QMainWindow):
    def __init__(self):
        """初始化主窗口"""

    def cleanup(self):
        """清理临时文件"""

    def dragEnterEvent(self, event):
        """拖拽进入事件"""

    def dragMoveEvent(self, event):
        """拖拽移动事件"""

    def dropEvent(self, event):
        """拖拽放下事件"""

    def save_window_state(self):
        """保存窗口状态"""

    def restore_window_state(self):
        """恢复窗口状态"""
```

### Tab组件 (gui/tabs/)

```python
class FileOverviewTab(QWidget):
    """文件总览Tab - 压缩包解压和文件预览"""
    status_changed = Signal(str)
    path_selected = Signal(str)
    files_extracted = Signal(int, int, int)

    def select_archive(self):
        """选择压缩包"""

    def load_archive(self, archive_path: str):
        """加载压缩包"""

    def _on_search_changed(self, keyword: str):
        """搜索框文本变化时过滤文件"""

    def _filter_files(self, keyword: str):
        """根据关键字过滤文件（模糊匹配）"""

    def _show_copy_filename_dialog(self, file_path: str):
        """显示复制文件名对话框"""

    def _show_copy_foldername_dialog(self, folder_name: str):
        """显示复制文件夹名对话框"""

    def show_context_menu(self, pos):
        """显示右键菜单"""

    def cleanup(self):
        """清理资源"""


class FileNameDialog(QDialog):
    """文件名/文件夹名复制对话框"""

    def __init__(self, text: str, parent=None, file_path: str = None):
        """
        初始化对话框

        Args:
            text: 显示的文本（文件名或文件夹名）
            parent: 父窗口
            file_path: 完整文件路径（可选，用于显示文件路径）
        """

    def _on_copy_clicked(self):
        """复制按钮点击事件"""
```


class ExcelSummaryTab(QWidget):
    """Excel汇总Tab"""
    status_changed = Signal(str)
    summary_created = Signal(object)

    def import_excel(self):
        """导入Excel"""

    def import_excel_archive(self):
        """导入Excel压缩包"""

    def export_to_excel(self):
        """导出Excel"""

    def get_summary(self) -> Optional[SummaryTable]:
        """获取汇总表"""

    def set_summary(self, summary: SummaryTable):
        """设置汇总表"""

    def cleanup(self):
        """清理资源"""


---

### PreviewWidget (gui/preview.py)

预览组件

```python
class PreviewWidget(QWidget):
    """预览组件包装器 - 根据文件类型切换预览"""

    def load_file(self, file_path: str):
        """根据文件类型自动切换预览"""

    def cleanup(self):
        """清理资源"""
```

---

### MatchWorker (gui/match_worker.py)

后台匹配工作线程

```python
class MatchWorker(QThread):
    progress = Signal(int, int, str)  # (current, total, message)
    matched = Signal(object)  # SummaryRow 对象
    finished = Signal(bool, str)  # (success, message)
    log = Signal(str)  # 日志消息

    def __init__(self, summary: SummaryTable, all_files: List[str], extract_info: bool = True):
        """初始化工作线程"""

    def run(self):
        """执行匹配任务"""

    def cancel(self):
        """取消任务"""
```

---

### ExtractionWorker (gui/workers.py)

后台提取工作线程

```python
class ExtractionWorker(QThread):
    progress = Signal(int, int, str)  # current, total, message
    finished = Signal(bool, str)  # success, message
    log = Signal(str)  # 日志消息

    def __init__(self, pdf_files: List[str], excel_files: List[str], output_dir: str):
        """初始化工作线程"""

    def run(self):
        """执行提取"""

    def cancel(self):
        """取消任务"""
```

---

### MatchWorker (gui/match_worker.py)

后台匹配工作线程

```python
class MatchWorker(QThread):
    progress = Signal(int, int, str)
    finished = Signal(SummaryTable)
    error = Signal(str)

    def __init__(self, summary_table: SummaryTable, document_dir: str):
        """初始化工作线程"""

    def run(self):
        """执行匹配"""

    def stop(self):
        """停止匹配"""
```

---



---

## 异常处理

### 自定义异常

```python
class ArchiveExtractionError(RuntimeError):
    """压缩包解压错误"""
    pass


class PDFParseError(RuntimeError):
    """PDF解析错误"""
    pass


class ExcelProcessError(RuntimeError):
    """Excel处理错误"""
    pass


class MatchError(RuntimeError):
    """匹配错误"""
    pass
```

### 错误码

| 错误码 | 说明 |
|--------|------|
| E001 | 不支持的压缩包格式 |
| E002 | 压缩包解压失败 |
| E003 | PDF渲染失败 |
| E004 | OCR识别失败 |
| E005 | Excel解析失败 |
| E006 | 匹配失败 |
