"""元数据Schema定义和验证"""

from typing import Any, Dict, List, Optional, Union, get_args, get_origin


class MetadataSchema:
    """元数据Schema定义和验证"""

    REQUIRED_FIELDS = {
        "doc_id": str,
        "version_id": str,
        "node_type": str
    }
    
    OPTIONAL_FIELDS = {
        "is_latest": bool,
        "page_number": int,
        "page_range": dict,
        "chunk_index": int,
        "image_id": str,
        "image_uri": str,
        "table_id": str,
        "citation_key": str,
        "bbox": dict,
        "section_path": list,
        "doc_hash": str,
        "created_at": str,
        "source_path": str,
        "caption": str,
        "ocr_text": str,
        "table_html": str,
        "table_markdown": str,
        "table_dataframe": str,
        "doi": str,
        "url": str,
        "authors": list,
        "year": Union[int, str],
        "title": str,
        "row_count": int,
        "col_count": int,
        "citations": list,  # 引用信息列表
    }

    def validate(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        验证并清理元数据
        
        Args:
            metadata: 原始元数据字典
            
        Returns:
            验证后的元数据字典
            
        Raises:
            ValueError: 如果必需字段缺失或类型不匹配
        """
        validated = {}
        
        # 验证必需字段
        for field, field_type in self.REQUIRED_FIELDS.items():
            if field not in metadata:
                raise ValueError(f"Missing required field: {field}")
            value = metadata[field]
            if not isinstance(value, field_type):
                raise ValueError(
                    f"Invalid type for {field}: expected {field_type}, got {type(value)}"
                )
            validated[field] = value
        
        # 验证可选字段
        for field, field_type in self.OPTIONAL_FIELDS.items():
            if field in metadata:
                value = metadata[field]
                if value is None:
                    continue
                
                # 处理Union类型
                origin = get_origin(field_type)
                if origin is Union:
                    # Union类型，检查是否为其中一种
                    type_args = get_args(field_type)
                    if not any(isinstance(value, t) for t in type_args if t is not type(None)):
                        # 尝试类型转换
                        try:
                            # 尝试第一个非None类型
                            target_type = next(t for t in type_args if t is not type(None))
                            validated[field] = target_type(value)
                        except (ValueError, TypeError, StopIteration):
                            pass  # 跳过无效值
                elif not isinstance(value, field_type):
                    # 尝试类型转换
                    try:
                        validated[field] = field_type(value)
                    except (ValueError, TypeError):
                        pass  # 跳过无效值
                else:
                    validated[field] = value
        
        return validated

