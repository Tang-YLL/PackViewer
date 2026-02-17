# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

压缩包浏览器 - PySide6 桌面应用，用于从压缩包（ZIP/7z/RAR）中提取和预览 PDF/Excel 文件，支持 OCR 和订单号匹配。

## Commands

```bash
# Setup
setup.bat

# Run
run.bat

# Build (outputs dist\PDF提取器.exe)
build.bat
```

## Architecture

**两层架构**：界面层(`gui/`) + 业务逻辑层(`core/`)

```
gui/                    # PySide6界面层
├── unified_main_window.py  # 主窗口 (3标签页)
├── preview.py          # PDF/Excel预览组件
├── workers.py          # 后台解压线程
├── match_worker.py     # 文档匹配线程
├── settings.py         # 设置管理
└── tabs/              # 标签页组件

core/                   # 核心业务逻辑 (可独立使用)
├── extractor.py       # 压缩包解压 (ZIP/7z/RAR, 嵌套)
├── pdf_parser.py      # PDF解析 + OCR回退
├── excel_processor.py # Excel处理 + 汇总表
├── document_matcher.py # 订单号匹配
├── info_extractor.py  # 信息提取 (报关抬头等)
└── summary_model.py   # 数据模型
```

## Key Patterns

- **Temp Files**: `tempfile.mkdtemp(prefix="pdf_extractor_")`, cleanup() on exit
- **Progress Callback**: `progress_callback(current, total, message)`
- **Optional Dependencies**: `try/except + HAS_XXX` flags
- **Context Managers**: 资源类实现 `__enter__`/`__exit__`
- **High DPI**: `QT_ENABLE_HIGHDPI_SCALING=1` 在 main.py 中启用
- **Chinese UI**: 所有界面字符串使用中文

## Dependencies

| Package | Purpose |
|---------|---------|
| PySide6 | GUI框架 |
| PyMuPDF (fitz) | PDF渲染 |
| rapidocr-onnxruntime | OCR识别 |
| py7zr | 7z解压 (可选) |
| openpyxl, pandas | Excel处理 |

## Notes

- RAR支持: 需下载 UnRAR.exe 放入 assets/ 目录
- Windows 高DPI支持在 main.py 中启用
- 详细架构说明见 [AGENTS.md](AGENTS.md)
