"""数据模型定义 - Excel汇总与文档匹配功能的核心数据结构"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any


@dataclass
class MatchedFile:
    """匹配的文件信息"""

    file_path: str
    file_type: str  # 'pdf', 'excel', 'image'
    folder_name: str  # 父文件夹名
    confidence: float = 1.0  # 匹配置信度 0.0-1.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "file_type": self.file_type,
            "folder_name": self.folder_name,
            "confidence": self.confidence,
        }


@dataclass
class SummaryRow:
    """汇总表的行数据"""

    original_data: Dict[str, Any] = field(default_factory=dict)
    order_number: str = ""
    is_general_trade: str = ""

    source_file: str = ""
    source_row: int = -1

    matched_files: List[MatchedFile] = field(default_factory=list)

    quantity: Optional[str] = None
    country: Optional[str] = None
    customs_header: Optional[str] = None
    consignee: Optional[str] = None
    supervision_mode: Optional[str] = None

    field_coordinates: Dict[str, List[Dict]] = field(default_factory=dict)

    folder_name_reference: Optional[str] = None

    match_status: str = "待匹配"

    def is_matched(self) -> bool:
        return len(self.matched_files) > 0

    def get_match_count(self) -> int:
        return len(self.matched_files)

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "order_number": self.order_number,
            "is_general_trade": self.is_general_trade,
            "match_status": self.match_status,
            "matched_files": [f.to_dict() for f in self.matched_files],
            "quantity": self.quantity or "",
            "country": self.country or "",
            "customs_header": self.customs_header or "",
            "consignee": self.consignee or "",
            "supervision_mode": self.supervision_mode or "",
            "folder_name_reference": self.folder_name_reference or "",
        }
        # 合并原始数据
        result.update(self.original_data)
        return result


@dataclass
class SummaryTable:
    """汇总表数据"""

    source_file: str = ""
    title: str = ""
    rows: List[SummaryRow] = field(default_factory=list)
    original_headers: List[str] = field(default_factory=list)

    col_order_number: int = -1
    col_is_general_trade: int = -1

    source_files: Dict[str, List[int]] = field(default_factory=dict)

    def add_row(self, row: SummaryRow):
        self.rows.append(row)

    def get_row_count(self) -> int:
        return len(self.rows)

    def get_matched_count(self) -> int:
        return sum(1 for row in self.rows if row.is_matched())

    def get_unmatched_count(self) -> int:
        return sum(1 for row in self.rows if not row.is_matched())

    def get_row_by_order_number(self, order_number: str) -> Optional[SummaryRow]:
        for row in self.rows:
            if row.order_number == order_number:
                return row
        return None

    def get_all_order_numbers(self) -> List[str]:
        return [row.order_number for row in self.rows]

    def to_export_data(self) -> List[Dict[str, Any]]:
        """导出为字典列表"""
        return [row.to_dict() for row in self.rows]
