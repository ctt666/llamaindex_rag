"""Parsers模块：提供PDF解析功能"""

# 使用可选导入，避免在依赖缺失时导致整个包无法导入
try:
    from .llama_parse_client import LlamaParseClient
except ImportError:
    LlamaParseClient = None

try:
    from .fallback_parser import FallbackParser
except ImportError:
    FallbackParser = None

try:
    from .reference_extractor import ReferenceExtractor
except ImportError:
    ReferenceExtractor = None

__all__ = ["LlamaParseClient", "FallbackParser", "ReferenceExtractor"]

