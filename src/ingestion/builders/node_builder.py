"""节点构建器主类，协调各类型节点的构建"""

import asyncio
from typing import List, Dict

from llama_index.core.schema import BaseNode

from .image_node_factory import ImageNodeFactory
from .table_node_factory import TableNodeFactory
from .text_node_factory import TextNodeFactory


class NodeBuilder:
    """节点构建器主类，协调各类型节点的构建"""

    def __init__(self, image_storage_base_url: str):
        """
        初始化节点构建器
        
        Args:
            image_storage_base_url: 图像存储的基础URL
        """
        self.text_factory = TextNodeFactory()
        self.image_factory = ImageNodeFactory(
            storage_base_url=image_storage_base_url
        )
        self.table_factory = TableNodeFactory()
        # 注意：引用信息由TextNodeFactory在构建TextNode时自动提取并添加到metadata中

    async def build_all_nodes(
        self,
        parse_result: Dict,
        doc_id: str,
        version_id: str,
        is_latest: bool,
        metadata: Dict
    ) -> List[BaseNode]:
        """
        构建所有类型的节点
        
        Args:
            parse_result: 解析结果字典
            doc_id: 文档ID
            version_id: 版本ID
            is_latest: 是否为最新版本
            metadata: 额外元数据
            
        Returns:
            节点列表
        """
        nodes = []
        data = parse_result.get("data", {})
        
        # 并行构建各类节点
        # 注意：引用信息由TextNodeFactory在构建TextNode时自动提取并添加到metadata中
        text_nodes, image_nodes, table_nodes = await asyncio.gather(
            self.text_factory.build_nodes(
                pages=data.get("pages", []),
                doc_id=doc_id,
                version_id=version_id,
                is_latest=is_latest,
                metadata=metadata
            ),
            self.image_factory.build_nodes(
                images=data.get("images", []),
                doc_id=doc_id,
                version_id=version_id,
                metadata=metadata
            ),
            self.table_factory.build_nodes(
                tables=data.get("tables", []),
                doc_id=doc_id,
                version_id=version_id,
                metadata=metadata
            ),
            return_exceptions=True
        )
        
        # 处理异常情况
        # TODO: 使用logger替代print
        if isinstance(text_nodes, Exception):
            print(f"Warning: Text node building failed: {text_nodes}")
            text_nodes = []
        if isinstance(image_nodes, Exception):
            print(f"Warning: Image node building failed: {image_nodes}")
            image_nodes = []
        if isinstance(table_nodes, Exception):
            print(f"Warning: Table node building failed: {table_nodes}")
            table_nodes = []
        
        nodes.extend(text_nodes)
        nodes.extend(image_nodes)
        nodes.extend(table_nodes)
        # 引用信息已包含在TextNode.metadata['citations']中，无需单独处理
        
        return nodes

