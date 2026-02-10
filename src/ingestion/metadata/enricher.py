"""元数据增强器，补充统一的元数据字段"""

import hashlib
from datetime import datetime
from typing import Dict, List

from llama_index.core.schema import BaseNode

from .schema import MetadataSchema


class MetadataEnricher:
    """元数据增强器，补充统一的元数据字段"""

    def __init__(self):
        self.schema = MetadataSchema()

    async def enrich_batch(
        self,
        nodes: List[BaseNode],
        doc_id: str,
        version_id: str
    ) -> List[BaseNode]:
        """
        批量增强节点元数据
        
        Args:
            nodes: 待增强的节点列表
            doc_id: 文档ID
            version_id: 版本ID
            
        Returns:
            增强后的节点列表
        """
        enriched_nodes = []
        
        for node in nodes:
            # 添加通用元数据
            node.metadata.update({
                "doc_hash": self._compute_doc_hash(doc_id, version_id),
                "created_at": self._get_timestamp(),
            })
            
            # 如果source_path不存在，尝试从现有元数据中获取
            if "source_path" not in node.metadata:
                node.metadata["source_path"] = node.metadata.get("source_path", "")
            
            # 验证元数据Schema
            try:
                validated_metadata = self.schema.validate(node.metadata)
                node.metadata = validated_metadata
            except ValueError as e:
                # Schema验证失败，记录错误但继续处理
                # 在实际应用中，可能需要更严格的错误处理
                # TODO: 使用logger替代print
                print(f"Warning: Metadata validation failed for node: {e}")
                # 保留原始元数据，但标记为未验证
                node.metadata["_validation_error"] = str(e)
            
            enriched_nodes.append(node)

        return enriched_nodes

    def _compute_doc_hash(self, doc_id: str, version_id: str) -> str:
        """
        计算文档哈希
        
        Args:
            doc_id: 文档ID
            version_id: 版本ID
            
        Returns:
            16位十六进制哈希值
        """
        content = f"{doc_id}:{version_id}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def _get_timestamp(self) -> str:
        """
        获取时间戳
        
        Returns:
            ISO格式的时间戳字符串
        """
        return datetime.utcnow().isoformat()

