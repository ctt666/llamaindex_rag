"""Ingestion模块：PDF文档解析管线"""

# 使用可选导入，避免在依赖缺失时导致整个包无法导入
try:
    from .pipeline import IngestionPipeline
except ImportError:
    IngestionPipeline = None

__all__ = ["IngestionPipeline"]

