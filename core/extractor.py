import os
import zipfile
import tempfile
import shutil
import subprocess
import hashlib
import time
import sys
from pathlib import Path
from typing import List, Tuple, Optional, Callable, Set


def get_cache_dir() -> str:
    """获取专用缓存目录"""
    if getattr(sys, 'frozen', False):
        app_dir = os.path.dirname(sys.executable)
    else:
        app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cache_dir = os.path.join(app_dir, "cache")
    os.makedirs(cache_dir, exist_ok=True)
    return cache_dir


def compute_file_hash(file_path: str) -> str:
    """计算文件的MD5哈希值"""
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()


def cleanup_all_cache():
    """清理所有缓存（手动清理用）"""
    cache_dir = get_cache_dir()
    cleaned = 0
    if os.path.exists(cache_dir):
        try:
            for item in os.listdir(cache_dir):
                item_path = os.path.join(cache_dir, item)
                try:
                    if os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                    else:
                        os.remove(item_path)
                    cleaned += 1
                except Exception:
                    pass
        except Exception:
            pass
    return cleaned


def get_cache_size() -> int:
    """计算缓存目录总大小（字节）"""
    cache_dir = get_cache_dir()
    total_size = 0
    if os.path.exists(cache_dir):
        for item in os.listdir(cache_dir):
            item_path = os.path.join(cache_dir, item)
            if os.path.isdir(item_path):
                for root, dirs, files in os.walk(item_path):
                    for f in files:
                        try:
                            total_size += os.path.getsize(os.path.join(root, f))
                        except Exception:
                            pass
    return total_size


def get_cache_dirs_info() -> List[Tuple[str, float, int]]:
    """获取所有缓存目录信息，按修改时间排序（最旧在前）

    返回: [(dir_path, mtime, size), ...]
    """
    cache_dir = get_cache_dir()
    dirs_info = []

    if os.path.exists(cache_dir):
        for item in os.listdir(cache_dir):
            item_path = os.path.join(cache_dir, item)
            if os.path.isdir(item_path):
                try:
                    mtime = os.path.getmtime(item_path)
                    # 计算目录大小
                    size = 0
                    for root, dirs, files in os.walk(item_path):
                        for f in files:
                            try:
                                size += os.path.getsize(os.path.join(root, f))
                            except Exception:
                                pass
                    dirs_info.append((item_path, mtime, size))
                except Exception:
                    pass

    # 按修改时间排序（最旧在前）
    dirs_info.sort(key=lambda x: x[1])
    return dirs_info


def cleanup_cache_by_size(
    max_size_mb: int = 100,
    cleanup_ratio: float = 0.8,
    protected_dirs: Set[str] = None
) -> Tuple[int, int]:
    """按大小清理缓存

    Args:
        max_size_mb: 最大允许大小（MB）
        cleanup_ratio: 清理到阈值的百分比
        protected_dirs: 不应清理的目录集合

    Returns:
        (cleaned_count, freed_bytes)
    """
    if protected_dirs is None:
        protected_dirs = set()

    max_size_bytes = max_size_mb * 1024 * 1024
    target_size_bytes = int(max_size_bytes * cleanup_ratio)

    current_size = get_cache_size()

    if current_size <= max_size_bytes:
        return 0, 0

    cleaned = 0
    freed = 0
    dirs_info = get_cache_dirs_info()

    for dir_path, mtime, dir_size in dirs_info:
        # 检查是否需要继续清理
        if current_size <= target_size_bytes:
            break

        # 跳过受保护的目录
        if dir_path in protected_dirs:
            continue

        try:
            shutil.rmtree(dir_path)
            current_size -= dir_size
            freed += dir_size
            cleaned += 1
        except Exception as e:
            print(f"清理缓存目录失败 {dir_path}: {e}")

    return cleaned, freed


def format_size(size_bytes: int) -> str:
    """格式化文件大小显示"""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"


try:
    import py7zr

    HAS_7Z = True
except ImportError:
    HAS_7Z = False


ARCHIVE_EXTENSIONS = {".zip", ".7z", ".rar"}
PDF_EXTENSIONS = {".pdf"}
EXCEL_EXTENSIONS = {".xlsx", ".xls", ".xlsm"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tiff", ".tif", ".webp"}


def get_7z_path() -> Optional[str]:
    """查找7z.exe路径（Windows上7-Zip解压RAR更稳定）"""
    import shutil

    # 常见安装位置
    possible_paths = [
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
    ]

    for path in possible_paths:
        if os.path.exists(path):
            return path

    # 检查系统PATH
    path = shutil.which("7z")
    if path:
        return path

    return None


def get_winrar_path() -> Optional[str]:
    """查找WinRAR的unrar.exe路径"""
    import shutil

    # 常见安装位置
    possible_paths = [
        r"C:\Program Files\WinRAR\unrar.exe",
        r"C:\Program Files (x86)\WinRAR\unrar.exe",
    ]

    for path in possible_paths:
        if os.path.exists(path):
            return path

    # 检查系统PATH
    path = shutil.which("unrar")
    if path:
        return path

    return None


def get_system_extractor() -> Tuple[Optional[str], str]:
    """获取系统已安装的压缩软件，返回 (exe路径, 软件名)"""
    # 优先查找7-Zip（支持格式最多）
    seven_zip = get_7z_path()
    if seven_zip:
        return seven_zip, "7-Zip"

    # 其次查找WinRAR
    winrar = get_winrar_path()
    if winrar:
        return winrar, "WinRAR"

    return None, ""


def extract_with_system_extractor(
    filepath: str, extract_dir: str, progress_callback: Optional[Callable] = None
) -> List[str]:
    """使用系统已安装的压缩软件解压任意压缩包（支持RAR/ZIP/7z等）"""
    exe_path, software_name = get_system_extractor()

    if not exe_path:
        return []

    extracted_files = []

    try:
        # 使用系统压缩软件解压
        # 7-Zip: 7z x -y -o<dir> <file>
        # WinRAR: unrar x -o+ <file> <dir>
        software = software_name.lower()

        if "7-zip" in software or "7z" in software:
            cmd = [exe_path, "x", "-y", "-o" + extract_dir, filepath]
        else:  # WinRAR
            cmd = [exe_path, "x", "-o+", filepath, extract_dir]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

        if result.returncode == 0:
            # 收集解压后的文件
            for root, dirs, files in os.walk(extract_dir):
                for f in files:
                    extracted_files.append(os.path.join(root, f))

            if progress_callback:
                progress_callback(
                    len(extracted_files),
                    len(extracted_files),
                    f"{software_name}解压完成",
                )
            return extracted_files
        else:
            print(f"{software_name}解压失败: {result.stderr}")
            return []

    except subprocess.TimeoutExpired:
        print(f"{software_name}解压超时")
        return []
    except Exception as e:
        print(f"{software_name}解压异常: {e}")
        return []


def extract_rar_7z(
    filepath: str, extract_dir: str, progress_callback: Optional[Callable] = None
) -> List[str]:
    """使用7z.exe解压RAR文件"""
    seven_zip = get_7z_path()
    if not seven_zip:
        return []  # 7z不可用，返回空列表让其他方法处理

    extracted_files = []

    try:
        # 使用7z x -y命令解压，-y表示对所有询问yes
        result = subprocess.run(
            [seven_zip, "x", "-y", "-o" + extract_dir, filepath],
            capture_output=True,
            text=True,
            timeout=300,  # 5分钟超时
        )

        if result.returncode == 0:
            # 7z成功解压，收集所有文件
            for root, dirs, files in os.walk(extract_dir):
                for f in files:
                    extracted_files.append(os.path.join(root, f))

            if progress_callback:
                progress_callback(len(extracted_files), len(extracted_files), "完成")
            return extracted_files
        else:
            print(f"7z解压失败: {result.stderr}")
            return []
    except Exception as e:
        print(f"7z解压异常: {e}")
        return []


def get_archive_type(filepath: str) -> Optional[str]:
    ext = os.path.splitext(filepath)[1].lower()
    type_map = {".zip": "zip", ".7z": "7z", ".rar": "rar"}
    return type_map.get(ext)


def is_archive(filepath: str) -> bool:
    ext = os.path.splitext(filepath)[1].lower()
    return ext in ARCHIVE_EXTENSIONS


def is_supported_file(filepath: str) -> bool:
    ext = os.path.splitext(filepath)[1].lower()
    return (
        ext in PDF_EXTENSIONS
        or ext in EXCEL_EXTENSIONS
        or ext in IMAGE_EXTENSIONS
        or ext in ARCHIVE_EXTENSIONS
    )


def _has_cp437_chars(text: str) -> bool:
    """检查文本是否包含CP437扩展字符（这通常意味着是乱码的中文）"""
    # CP437扩展字符范围：0x80-0xFF，包括制表符、希腊字母等
    # 这些字符在正常中文文件名中很少出现
    cp437_chars = set(
        "ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ¢£¥₧ƒáíóúñÑªº¿⌐¬½¼¡«»"
        "░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌"
        "█▄▌▐▀αßΓπΣσµτΦΘΩδ∞φε∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■\xa0"
    )

    for char in text:
        if char in cp437_chars or ord(char) >= 128 and ord(char) < 256:
            return True
    return False


def _looks_like_chinese(text: str) -> bool:
    """检查文本是否包含中文汉字"""
    for char in text:
        if "\u4e00" <= char <= "\u9fff":  # CJK统一汉字
            return True
    return False


def _fix_garbled_filename(name: str) -> str:
    """修复乱码文件名 - CP437错误解码 -> GBK正确解码"""
    # 如果已经是正常中文，直接返回
    if _looks_like_chinese(name):
        return name

    # 如果没有CP437扩展字符，可能不需要修复
    if not _has_cp437_chars(name):
        return name

    try:
        # ZIP在非UTF-8模式下使用CP437编码
        # 中文文件名会被错误地用CP437解码
        # 需要先编码回CP437，再用GBK解码
        raw_bytes = name.encode("cp437")
        fixed_name = raw_bytes.decode("gbk")

        # 检查修复后是否更像中文
        if _looks_like_chinese(fixed_name):
            return fixed_name
        return fixed_name
    except (UnicodeDecodeError, UnicodeEncodeError):
        pass

    # 尝试其他常见编码
    for encoding in ["gbk", "gb2312", "gb18030", "big5"]:
        try:
            raw_bytes = name.encode("cp437")
            fixed_name = raw_bytes.decode(encoding)
            if _looks_like_chinese(fixed_name):
                return fixed_name
        except (UnicodeDecodeError, UnicodeEncodeError):
            continue

    return name


def extract_zip(
    filepath: str, extract_dir: str, progress_callback: Optional[Callable] = None
) -> List[str]:
    """解压ZIP文件，处理中文文件名乱码"""
    extracted_files = []

    with zipfile.ZipFile(filepath, "r") as zf:
        # 尝试检测并设置正确的编码
        file_list = zf.namelist()
        total = len(file_list)

        for i, name in enumerate(file_list):
            if progress_callback:
                progress_callback(i + 1, total, name)

            # 修复乱码文件名
            fixed_name = _fix_garbled_filename(name)

            # 解压文件
            try:
                zf.extract(name, extract_dir)
                original_path = os.path.join(extract_dir, name)

                # 如果需要重命名
                if fixed_name != name and os.path.exists(original_path):
                    fixed_path = os.path.join(extract_dir, fixed_name)

                    # 确保目标目录存在
                    parent_dir = os.path.dirname(fixed_path)
                    if parent_dir:
                        os.makedirs(parent_dir, exist_ok=True)

                    try:
                        if os.path.isfile(original_path):
                            if os.path.exists(fixed_path):
                                os.remove(fixed_path)
                            os.rename(original_path, fixed_path)
                            extracted_files.append(fixed_path)
                        elif os.path.isdir(original_path):
                            if not os.path.exists(fixed_path):
                                os.rename(original_path, fixed_path)
                        else:
                            extracted_files.append(original_path)
                    except Exception as e:
                        print(f"重命名失败: {e}")
                        extracted_files.append(original_path)
                else:
                    extracted_files.append(original_path)

            except Exception as e:
                print(f"解压失败 {name}: {e}")

    return extracted_files


def extract_7z(
    filepath: str, extract_dir: str, progress_callback: Optional[Callable] = None
) -> List[str]:
    if not HAS_7Z:
        raise RuntimeError("py7zr未安装，无法解压7z文件")

    extracted_files = []
    with py7zr.SevenZipFile(filepath, "r") as archive:
        archive.extractall(extract_dir)
        for name in archive.getnames():
            extracted_files.append(os.path.join(extract_dir, name))

    if progress_callback:
        progress_callback(len(extracted_files), len(extracted_files), "完成")

    return extracted_files


def extract_rar(
    filepath: str, extract_dir: str, progress_callback: Optional[Callable] = None
) -> List[str]:
    """解压RAR文件，优先使用系统压缩软件（7z/WinRAR），回退到Python库"""
    # 1. 首先尝试使用系统压缩软件（7-Zip或WinRAR）
    result = extract_with_system_extractor(filepath, extract_dir, progress_callback)
    if result:
        return result

    # 2. 回退到Python的py7zr库
    if HAS_7Z:
        try:
            return extract_7z(filepath, extract_dir, progress_callback)
        except Exception as e:
            print(f"py7zr解压失败: {e}")

    # 3. 无法解压，提示安装解压缩软件
    raise RuntimeError(
        "无法解压RAR文件。\n\n"
        "请安装解压缩软件（如7-Zip、WinRAR等）后再试。\n"
        "推荐免费软件：7-Zip\n"
        "下载：https://www.7-zip.org/"
    )


def extract_single_archive(
    filepath: str, extract_dir: str, progress_callback: Optional[Callable] = None
) -> List[str]:
    archive_type = get_archive_type(filepath)
    if not archive_type:
        return []

    extractors = {"zip": extract_zip, "7z": extract_7z, "rar": extract_rar}

    extractor = extractors.get(archive_type)
    if not extractor:
        return []

    return extractor(filepath, extract_dir, progress_callback)


def find_all_files(directory: str) -> Tuple[List[str], List[str], List[str], List[str], List[str]]:
    """查找所有PDF、Excel、图片、压缩包和其他文件"""
    pdf_files = []
    excel_files = []
    image_files = []
    archive_files = []
    other_files = []  # 不支持的文件类型

    for root, dirs, files in os.walk(directory):
        for file in files:
            filepath = os.path.join(root, file)
            ext = os.path.splitext(file)[1].lower()

            if ext in PDF_EXTENSIONS:
                pdf_files.append(filepath)
            elif ext in EXCEL_EXTENSIONS:
                excel_files.append(filepath)
            elif ext in IMAGE_EXTENSIONS:
                image_files.append(filepath)
            elif ext in ARCHIVE_EXTENSIONS:
                archive_files.append(filepath)
            else:
                # 非压缩包的其他文件
                other_files.append(filepath)

    return pdf_files, excel_files, image_files, archive_files, other_files


def cleanup_temp_dir(directory: str):
    if directory and os.path.exists(directory):
        try:
            shutil.rmtree(directory)
        except Exception:
            pass


class ArchiveExtractor:
    def __init__(self):
        self.temp_dir = None
        self.extracted_files = []
        self.pdf_files = []
        self.excel_files = []
        self.image_files = []
        self.other_files = []  # 不支持的文件类型
        self.all_files = []

    def extract(
        self, archive_path: str, progress_callback: Optional[Callable] = None
    ) -> Tuple[List[str], List[str], List[str]]:
        """解压压缩包，返回 (pdf_files, excel_files, image_files)"""
        if self.temp_dir:
            cleanup_temp_dir(self.temp_dir)

        # 使用文件hash作为缓存目录名，避免重复解压
        cache_dir = get_cache_dir()
        file_hash = compute_file_hash(archive_path)
        self.temp_dir = os.path.join(cache_dir, f"extract_{file_hash}")

        # 检查缓存是否已存在
        if os.path.exists(self.temp_dir) and os.listdir(self.temp_dir):
            # 缓存存在，直接使用
            self.pdf_files, self.excel_files, self.image_files, _, self.other_files = find_all_files(
                self.temp_dir
            )
            self.all_files = self.pdf_files + self.excel_files + self.image_files + self.other_files
            self.extracted_files = self.all_files.copy()
            if progress_callback:
                progress_callback(100, 100, "使用缓存")
            return self.pdf_files, self.excel_files, self.image_files

        # 缓存不存在，执行解压
        os.makedirs(self.temp_dir, exist_ok=True)

        self.extracted_files = extract_single_archive(
            archive_path, self.temp_dir, progress_callback
        )

        self._extract_nested_archives()

        self.pdf_files, self.excel_files, self.image_files, _, self.other_files = find_all_files(
            self.temp_dir
        )
        self.all_files = self.pdf_files + self.excel_files + self.image_files + self.other_files

        return self.pdf_files, self.excel_files, self.image_files

    def _extract_nested_archives(self, max_depth: int = 50):
        """递归解压所有嵌套压缩包，直到没有压缩包为止"""
        processed = set()

        for depth in range(max_depth):
            _, _, _, archive_files, _ = find_all_files(self.temp_dir)
            new_archives = [f for f in archive_files if f not in processed]

            if not new_archives:
                # 没有新的压缩包需要解压，退出
                break

            for archive_path in new_archives:
                processed.add(archive_path)
                try:
                    # 解压到同名目录
                    extract_dir = archive_path + "_extracted"
                    os.makedirs(extract_dir, exist_ok=True)
                    extracted = extract_single_archive(archive_path, extract_dir)
                    if extracted:
                        # 解压成功后删除原压缩包
                        os.remove(archive_path)
                except Exception as e:
                    # 解压失败时保留原文件，记录错误
                    print(f"解压嵌套压缩包失败 {archive_path}: {e}")

    def get_pdf_files(self) -> List[str]:
        return self.pdf_files

    def get_excel_files(self) -> List[str]:
        return self.excel_files

    def get_image_files(self) -> List[str]:
        return self.image_files

    def get_other_files(self) -> List[str]:
        return self.other_files

    def get_all_files(self) -> List[str]:
        return self.all_files

    def get_temp_dir(self) -> Optional[str]:
        return self.temp_dir

    def cleanup(self):
        if self.temp_dir:
            cleanup_temp_dir(self.temp_dir)
            self.temp_dir = None
            self.extracted_files = []
            self.pdf_files = []
            self.excel_files = []
            self.image_files = []
            self.other_files = []
            self.all_files = []
