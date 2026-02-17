# 压缩包浏览器 (Archive Browser)

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![PySide6](https://img.shields.io/badge/PySide6-6.6%2B-green.svg)](https://www.pyside.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](#license)

一款基于 PySide6 的桌面应用程序，用于从压缩包（ZIP/7z/RAR）中提取和预览 PDF/Excel 文件，支持 OCR 文字识别和订单号匹配。

## 功能特性

- **压缩包解压**: 支持 ZIP、7z、RAR 格式，自动处理嵌套压缩包
- **文件预览**: PDF 和 Excel 文件即时预览，支持缩放和导航
- **OCR 识别**: PDF 扫描件自动启用 OCR 文字识别（基于 RapidOCR）
- **订单匹配**: 基于订单号自动匹配文档
- **信息提取**: 从 PDF/图片中提取报关抬头、监管方式、件数、国家等信息
- **Excel 汇总**: 导入 Excel/压缩包生成汇总表
- **高 DPI 支持**: 完美支持 Windows 高分辨率屏幕
- **拖拽操作**: 支持文件和文件夹拖拽

## 界面预览

应用采用三标签页布局：

1. **文件总览** - 解压压缩包，预览 PDF/Excel，提取文本
2. **导入数据** - 导入 Excel/压缩包生成汇总表
3. **信息补全** - 订单号自动匹配，提取报关信息

## 安装

### 方式一：使用安装脚本（推荐）

```bash
# 克隆仓库
git clone https://github.com/yourusername/archive-browser.git
cd archive-browser

# 运行安装脚本
setup.bat
```

### 方式二：手动安装

```bash
# 安装 uv（可选，更快的包管理器）
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# 创建虚拟环境
%USERPROFILE%\.local\bin\uv venv

# 安装依赖
%USERPROFILE%\.local\bin\uv pip install -r requirements.txt
```

### RAR 支持

如需 RAR 格式支持，请下载 [UnRAR.exe](https://www.rarlab.com/rar_add.htm) 并放入 `assets/` 目录。

## 使用

### 运行应用

```bash
run.bat
# 或者
.venv\Scripts\python.exe main.py
```

### 打包为 EXE

```bash
build.bat
# 输出: dist\PDF提取器.exe
```

## 项目结构

```
archive-browser/
├── main.py                 # 应用入口
├── gui/                    # PySide6 界面层
│   ├── unified_main_window.py  # 主窗口（三标签页）
│   ├── preview.py          # PDF/Excel 预览组件
│   ├── workers.py          # 后台解压线程
│   ├── match_worker.py     # 文档匹配线程
│   └── tabs/               # 标签页组件
│       ├── file_overview_tab.py
│       ├── excel_summary_tab.py
│       └── info_completion_tab.py
├── core/                   # 核心业务逻辑（可独立使用）
│   ├── extractor.py        # 压缩包解压
│   ├── pdf_parser.py       # PDF 解析 + OCR
│   ├── excel_processor.py  # Excel 处理
│   ├── document_matcher.py # 订单号匹配
│   ├── info_extractor.py   # 信息提取
│   └── summary_model.py    # 数据模型
├── requirements.txt        # 依赖声明
├── pyproject.toml          # 项目元数据
└── build.bat               # 打包脚本
```

## 核心依赖

| 包 | 用途 |
|---|---|
| PySide6 | GUI 框架 |
| PyMuPDF (fitz) | PDF 渲染 |
| rapidocr-onnxruntime | OCR 识别 |
| py7zr | 7z 解压 |
| openpyxl | Excel 读写 |
| pandas | 数据处理 |

## 技术亮点

- **两层架构**: 界面层与业务逻辑层分离，核心模块可独立使用
- **资源管理**: 上下文管理器确保资源正确释放
- **可选依赖**: 优雅处理可选依赖（7z/RAR）
- **进度回调**: 统一的进度回调接口
- **中文支持**: 修复 ZIP 中文文件名乱码问题

## 开发

```bash
# 代码检查
ruff check .

# 代码格式化
ruff format .

# 类型检查
mypy .
```

## 许可证

[MIT License](LICENSE)

## 贡献

欢迎提交 Issue 和 Pull Request！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 创建 Pull Request
