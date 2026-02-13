"""对话框组件"""
from PySide6.QtWidgets import QDialog, QVBoxLayout, QTextEdit, QPushButton, QLabel, QTabWidget, QWidget


class LogDialog(QDialog):
    """操作日志对话框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("操作日志")
        self.setMinimumSize(600, 400)

        layout = QVBoxLayout(self)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        layout.addWidget(self.log_text)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn)

    def add_log(self, message: str):
        """添加日志消息"""
        self.log_text.append(message)

    def clear_log(self):
        """清空日志"""
        self.log_text.clear()


class HelpDialog(QDialog):
    """操作指南对话框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("操作指南")
        self.setMinimumSize(700, 550)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)

        tabs = QTabWidget()

        tabs.addTab(self._create_overview_tab(), "概览")
        tabs.addTab(self._create_file_tab(), "文件总览")
        tabs.addTab(self._create_trade_tab(), "一般贸易筛选")
        tabs.addTab(self._create_preview_tab(), "预览功能")
        tabs.addTab(self._create_shortcuts_tab(), "快捷键")

        layout.addWidget(tabs)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn)

    def _create_overview_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        text = QTextEdit()
        text.setReadOnly(True)
        text.setHtml("""
        <h2>压缩包浏览器</h2>
        <p>本工具用于快速解压和处理压缩包中的PDF、Excel和图片文件。</p>
        
        <h3>主要功能</h3>
        <ul>
            <li><b>文件总览</b>：解压压缩包，浏览和预览文件</li>
            <li><b>一般贸易筛选</b>：根据Excel中的"一般贸易"列筛选文件</li>
        </ul>
        
        <h3>支持的压缩格式</h3>
        <ul>
            <li>ZIP (.zip)</li>
            <li>7-Zip (.7z)</li>
            <li>RAR (.rar)</li>
        </ul>
        
        <h3>支持的文件类型</h3>
        <ul>
            <li>PDF 文档 (.pdf)</li>
            <li>Excel 表格 (.xlsx, .xls, .xlsm)</li>
            <li>图片 (.png, .jpg, .jpeg, .bmp, .gif, .tiff)</li>
        </ul>
        
        <h3>快速开始</h3>
        <ol>
            <li>点击"选择压缩包"或直接拖拽文件到窗口</li>
            <li>在文件树中选择文件进行预览</li>
            <li>使用搜索功能快速定位文件</li>
        </ol>
        """)
        layout.addWidget(text)
        return widget

    def _create_file_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        text = QTextEdit()
        text.setReadOnly(True)
        text.setHtml("""
        <h2>文件总览</h2>
        
        <h3>打开压缩包</h3>
        <ul>
            <li>点击"📂 选择压缩包"按钮</li>
            <li>或直接拖拽压缩包到窗口</li>
            <li>快捷键：<b>Ctrl+O</b></li>
        </ul>
        
        <h3>文件树操作</h3>
        <ul>
            <li><b>单击</b>：选中文件并在右侧预览</li>
            <li><b>双击</b>：用系统默认程序打开文件</li>
            <li><b>右键</b>：显示上下文菜单（打开、复制路径等）</li>
        </ul>
        
        <h3>搜索功能</h3>
        <ul>
            <li>在搜索框输入关键词过滤文件</li>
            <li>点击"📝"按钮进行多关键词搜索（每行一个）</li>
            <li>点击"✕"清除搜索</li>
        </ul>
        
        <h3>导航按钮</h3>
        <ul>
            <li><b>◀ / ▶</b>：上一个/下一个文件</li>
            <li><b>提取文本</b>：提取PDF文本或对图片进行OCR识别</li>
            <li><b>打开文件</b>：用系统默认程序打开当前文件</li>
        </ul>
        """)
        layout.addWidget(text)
        return widget

    def _create_trade_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        text = QTextEdit()
        text.setReadOnly(True)
        text.setHtml("""
        <h2>一般贸易筛选</h2>
        
        <h3>功能说明</h3>
        <p>根据Excel表格中"是否一般贸易"列的值，将文件分为两组：</p>
        <ul>
            <li><b style="color:#F44336">一般贸易 = 否</b>：显示在上方列表</li>
            <li><b style="color:#4CAF50">一般贸易 = 是</b>：显示在下方列表</li>
        </ul>
        
        <h3>使用步骤</h3>
        <ol>
            <li>点击"📦 导入压缩包"选择包含Excel的压缩包</li>
            <li>等待解压和筛选完成</li>
            <li>在两个列表中查看分类结果</li>
            <li>单击文件可在右侧预览</li>
        </ol>
        
        <h3>识别规则</h3>
        <p>系统会自动查找包含"一般贸易"或"贸易类型"的列，识别以下值：</p>
        <ul>
            <li><b>是</b>：是、Yes、YES、yes、√、✓</li>
            <li><b>否</b>：否、No、NO、no</li>
        </ul>
        
        <h3>注意事项</h3>
        <ul>
            <li>Excel文件需要包含表头行</li>
            <li>合并单元格会自动处理</li>
            <li>无"一般贸易"列的文件归入"否"组</li>
        </ul>
        """)
        layout.addWidget(text)
        return widget

    def _create_preview_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        text = QTextEdit()
        text.setReadOnly(True)
        text.setHtml("""
        <h2>预览功能</h2>
        
        <h3>PDF预览</h3>
        <ul>
            <li><b>翻页</b>：点击 ◀ / ▶ 按钮</li>
            <li><b>缩放</b>：拖动滑块或 Ctrl+滚轮</li>
            <li><b>适应窗口</b>：点击 ⛶ 按钮</li>
            <li><b>实际大小</b>：点击 1:1 按钮</li>
            <li><b>旋转</b>：点击 ↺ / ↻ 按钮</li>
        </ul>
        
        <h3>OCR文字识别</h3>
        <ul>
            <li>按住 <b>Shift</b> + 鼠标拖动选择区域</li>
            <li>松开鼠标后自动进行OCR识别</li>
            <li>识别结果可在弹窗中编辑和复制</li>
        </ul>
        
        <h3>OCR增强选项</h3>
        <ul>
            <li><b>▓ 二值化</b>：提高图片型PDF的识别率</li>
            <li><b>⬜ 裁剪白边</b>：自动裁剪页面白边</li>
        </ul>
        
        <h3>Excel预览</h3>
        <ul>
            <li>显示表格内容</li>
            <li>自动处理合并单元格</li>
            <li>支持关键词高亮显示</li>
        </ul>
        
        <h3>图片预览</h3>
        <ul>
            <li>支持缩放和旋转</li>
            <li>支持OCR文字识别</li>
        </ul>
        """)
        layout.addWidget(text)
        return widget

    def _create_shortcuts_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        text = QTextEdit()
        text.setReadOnly(True)
        text.setHtml("""
        <h2>快捷键</h2>
        
        <table border="1" cellpadding="8" cellspacing="0" style="border-collapse: collapse;">
            <tr style="background-color: #E3F2FD;">
                <th>快捷键</th>
                <th>功能</th>
            </tr>
            <tr>
                <td><b>Ctrl + O</b></td>
                <td>打开压缩包</td>
            </tr>
            <tr>
                <td><b>Ctrl + Q</b></td>
                <td>退出程序</td>
            </tr>
            <tr>
                <td><b>Ctrl + ,</b></td>
                <td>打开设置</td>
            </tr>
            <tr>
                <td><b>Enter / 回车</b></td>
                <td>打开当前选中文件</td>
            </tr>
            <tr>
                <td><b>Space / 空格</b></td>
                <td>预览当前选中文件</td>
            </tr>
            <tr>
                <td><b>Esc</b></td>
                <td>取消选择</td>
            </tr>
            <tr>
                <td><b>↑ / ↓</b></td>
                <td>上一个/下一个文件</td>
            </tr>
            <tr>
                <td><b>Ctrl + 滚轮</b></td>
                <td>缩放PDF/图片</td>
            </tr>
            <tr>
                <td><b>Shift + 拖动</b></td>
                <td>框选区域进行OCR识别</td>
            </tr>
        </table>
        
        <h3>提示</h3>
        <p>在文件树中选中文件后，可以使用键盘快捷键快速操作。</p>
        """)
        layout.addWidget(text)
        return widget
