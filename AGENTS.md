# AGENTS.md - PDF/Excel Archive Extractor

**Updated:** 2026-02-15
**Branch:** master

PySide6桌面应用，用于从压缩包（ZIP/7z/RAR）中提取和预览PDF/Excel文件，支持OCR和订单号匹配。

## Overview

**架构**：界面层和业务逻辑层分离
- `core/` - 核心业务逻辑（可独立使用）
- `gui/` - PySide6界面层（依赖core）

**功能模块**：
1. **主窗口** (`MainWindow`) - PDF/Excel压缩包提取和预览
2. **汇总窗口** (`SummaryWindow`) - Excel汇总与文档匹配

支持：
- ZIP/7z/RAR压缩包解压（嵌套处理）
- PDF/Excel预览和文本提取
- 基于订单号的文件匹配
- 从PDF/图片提取信息（报关抬头、监管方式、件数、国家）

## Structure

```
./
├── main.py              # 入口，支持模式选择
├── gui/                # GUI界面层
│   ├── __init__.py     # 包初始化，导出main()入口
│   ├── unified_main_window.py # 统一主窗口 (3标签页布局)
│   ├── tabs/           # 标签页组件
│   │   ├── __init__.py
│   │   ├── file_overview_tab.py   # 文件总览标签页
│   │   ├── excel_summary_tab.py   # Excel汇总标签页
│   │   └── info_completion_tab.py # 信息补全标签页
│   ├── preview.py       # 预览组件 - PDFPreviewWidget, ExcelPreviewWidget, PreviewWidget
│   ├── workers.py       # 后台工作线程 - ExtractionWorker
│   ├── match_worker.py  # 匹配工作线程 - MatchWorker
│   └── dialogs.py      # 对话框组件 - LogDialog
├── core/               # 核心业务逻辑层
│   ├── __init__.py     # 包初始化，导出所有核心模块
│   ├── extractor.py     # 压缩包解压 - ZIP/7z/RAR，嵌套处理
│   ├── pdf_parser.py    # PDF解析 - PyMuPDF渲染、OCR回退
│   ├── excel_processor.py # Excel处理 - 合并单元格、汇总表构建
│   ├── document_matcher.py # 文档匹配 - 订单号匹配文件
│   ├── info_extractor.py # 信息提取 - PDF/图片文本提取
│   └── summary_model.py # 数据模型 - SummaryTable/Row/MatchedFile
├── assets/             # 资源文件 (unrar.exe, 图标)
├── requirements.txt     # 依赖声明
├── pyproject.toml      # 项目元数据
├── build.bat           # 打包: pyinstaller --onefile --noconsole
├── run.bat             # 运行主窗口
└── setup.bat           # 环境: uv venv + pip install
```

## Where To Look

| 任务 | 文件 | 关键函数/类 |
|------|------|-------------|
| 解压压缩包 | core/extractor.py | `ArchiveExtractor.extract()` |
| PDF渲染/OCR | core/pdf_parser.py | `PDFParser.get_page_image()`, `_ocr_page()` |
| Excel处理 | core/excel_processor.py | `ExcelProcessor`, `SummaryExcelBuilder` |
| 订单匹配 | core/document_matcher.py | `DocumentMatcher.match_order()` |
| 信息提取 | core/info_extractor.py | `InfoExtractor.extract_from_file()` |
| 数据模型 | core/summary_model.py | `SummaryTable`, `SummaryRow`, `MatchedFile` |
| 主窗口 | gui/unified_main_window.py | `UnifiedMainWindow` |
| 文件总览 | gui/tabs/file_overview_tab.py | `FileOverviewTab` |
| Excel汇总 | gui/tabs/excel_summary_tab.py | `ExcelSummaryTab` |
| 信息补全 | gui/tabs/info_completion_tab.py | `InfoCompletionTab` |
| 提取工作器 | gui/workers.py | `ExtractionWorker` |
| 匹配工作器 | gui/match_worker.py | `MatchWorker` |
| 预览组件 | gui/preview.py | `PDFPreviewWidget`, `ExcelPreviewWidget`, `PreviewWidget` |
| 对话框 | gui/dialogs.py | `LogDialog` |

## Commands

```bash
# 环境设置
setup.bat
# 或手动:
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
%USERPROFILE%\.local\bin\uv venv
%USERPROFILE%\.local\bin\uv pip install -r requirements.txt

# 运行主窗口 (PDF/Excel提取器)
run.bat
# 或: .venv\Scripts\python.exe main.py

# 打包
build.bat  # 输出: dist\PDF提取器.exe

# 代码质量 (如需)
ruff check .
ruff format .
mypy .
```

## Key Patterns

1. **临时文件**: `tempfile.mkdtemp(prefix="pdf_extractor_")`，cleanup()清理
2. **嵌套压缩包**: `_extract_nested_archives()` 最多50层
3. **OCR自动回退**: `get_page_text()` 文本提取失败时自动OCR
4. **进度回调**: `progress_callback(current, total, message)`
5. **中文UI**: 所有界面字符串使用中文
6. **文件拖拽**: 实现 `dragEnterEvent`, `dropEvent`
7. **窗口状态持久化**: QSettings 保存/恢复
8. **中文文件名修复**: `_fix_garbled_filename()` 修复ZIP中文乱码
9. **OCR框选**: Shift+鼠标拖动选择区域
10. **后台工作线程**: ExtractionWorker、MatchWorker

## Conventions

### Naming
| 类型 | 风格 | 示例 |
|------|------|------|
| 函数/方法 | snake_case | `extract_all_text`, `match_order` |
| 类 | PascalCase | `PDFParser`, `DocumentMatcher` |
| 常量 | UPPER_SNAKE_CASE | `IMAGE_EXTENSIONS`, `EXCEL_EXTENSIONS` |
| 私有方法 | _前缀 | `_ocr_page`, `_build_index` |
| 信号 | 小写 | `progress`, `finished`, `log` |

### Optional Dependencies
```python
try:
    import py7zr
    HAS_7Z = True
except ImportError:
    HAS_7Z = False
```

### Context Managers (资源类必须)
```python
class PDFParser:
    def __enter__(self) -> "PDFParser":
        return self
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

# 使用
with PDFParser(pdf_path) as parser:
    text = parser.extract_all_text()
```

### Error Handling
```python
# 库代码: 抛出具体异常
raise RuntimeError("py7zr未安装，无法解压7z文件")

# GUI代码: QMessageBox显示错误
QMessageBox.critical(self, "错误", f"加载失败: {str(e)}")
```

## Usage Modes

应用支持两种运行模式：

### 1. 统一主窗口 (3标签页布局)
```bash
# 方式1: 使用run.bat
run.bat

# 方式2: 直接运行
python main.py

# 功能:
# - 标签页1【文件总览】: 拖拽压缩包解压，预览PDF/Excel，提取文本
# - 标签页2【导入数据】: 导入Excel/压缩包生成汇总表，筛选"是否一般贸易=是"
# - 标签页3【信息补全】: 导入文档压缩包，订单号自动匹配，提取报关抬头、监管方式、件数、国家等信息
```

### 2. 命令行模式
```bash
# 使用--summary参数运行汇总模式（兼容旧接口）
python main.py --summary
```

## Change Checklist

- [x] 完整类型注解（参数 + 返回值）
- [x] 资源类实现 context manager
- [x] 可选依赖用 try/except + HAS_XXX 标志
- [x] GUI错误用 QMessageBox 显示
- [x] 临时文件在 closeEvent/cleanup 中清理
- [x] 使用 f-string 格式化
- [x] 用 os.path 处理路径
- [x] PySide6 Signal 使用小写命名
- [x] OCR框选功能（Shift+拖动）
- [x] Loading动画覆盖层
- [x] Windows高DPI缩放支持
- [x] 3标签页统一布局
- [x] 文件树键盘导航
- [x] 中文文件名乱码修复
