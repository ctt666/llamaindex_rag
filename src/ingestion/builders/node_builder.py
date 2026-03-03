"""节点构建器主类，协调各类型节点的构建"""

import asyncio
from typing import List, Dict, Optional

from llama_index.core.schema import BaseNode

from builders.image_node_factory import ImageNodeFactory
from builders.table_node_factory import TableNodeFactory
from builders.text_node_factory import TextNodeFactory
import logging
from embed.qwen_vl_embedding import QwenVLRemoteEmbedding

logger = logging.getLogger(__name__)
class NodeBuilder:
    """节点构建器主类，协调各类型节点的构建"""

    def __init__(self, image_storage_base_url: str, openai_api_key: Optional[str] = None):
        """
        初始化节点构建器
        
        Args:
            image_storage_base_url: 图像存储的基础URL
            openai_api_key: OpenAI API密钥（可选，用于多模态LLM，也可从环境变量OPENAI_API_KEY读取）
        """
        self.text_factory = TextNodeFactory(embed_model=QwenVLRemoteEmbedding(model="qwen2.5-vl-embedding", api_key=openai_api_key))
        self.image_factory = ImageNodeFactory(
            storage_base_url=image_storage_base_url,
            openai_api_key=openai_api_key,
            embed_model=QwenVLRemoteEmbedding(model="qwen2.5-vl-embedding", api_key=openai_api_key)    
            )
        self.table_factory = TableNodeFactory(
            embed_model=QwenVLRemoteEmbedding(model="qwen2.5-vl-embedding", api_key=openai_api_key)
        )
        # 注意：引用信息由TextNodeFactory在构建TextNode时自动提取并添加到metadata中

    async def build_all_nodes(
        self,
        parse_result: Dict,
        doc_id: str,
        version_id: str,
        is_latest: bool,
        metadata: Dict
    ) -> Dict:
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
        nodes = {}
        data = parse_result.get("data", {})
        
        # 并行构建各类节点
        # 注意：引用信息由TextNodeFactory在构建TextNode时自动提取并添加到metadata中
        text_nodes, image_and_text_nodes, table_nodes = await asyncio.gather(
            self.text_factory.build_nodes(
                md_text=data.get("texts", ""),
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
                tables_md = data.get("tables", []),
                doc_id=doc_id,
                version_id=version_id,
                metadata=metadata
            ),
            return_exceptions=True
        )
        
        # 处理异常情况
        if isinstance(text_nodes, Exception):
            logger.warning(f"Warning: Text node building failed: {text_nodes}")
            text_nodes = []
        if isinstance(image_and_text_nodes, Exception):
            logger.warning(f"Warning: Image node building failed: {image_and_text_nodes}")
            image_nodes = []
            image_text_nodes = []
        else:
            # 解包image_factory返回的元组
            image_nodes, image_text_nodes = image_and_text_nodes
        if isinstance(table_nodes, Exception):
            logger.warning(f"Warning: Table node building failed: {table_nodes}")
            table_nodes = []
        
        text_nodes.extend(image_text_nodes)
        text_nodes.extend(table_nodes)
        nodes["texts"] = text_nodes
        nodes["images"] = image_nodes
        return nodes

