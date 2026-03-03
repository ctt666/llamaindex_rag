"""文本节点工厂，负责文本分块和节点构建"""

from typing import Dict, List

from llama_index.core import Document
from llama_index.core.node_parser import SemanticSplitterNodeParser, SimpleNodeParser
from llama_index.core.schema import TextNode
from parsers.reference_extractor import ReferenceExtractor
from llama_index.core.embeddings import BaseEmbedding
import logging

logger = logging.getLogger(__name__)
class TextNodeFactory:
    """文本节点工厂，负责文本分块和节点构建"""
    def __init__(
        self,
        chunk_size: int = 1024,
        chunk_overlap: int = 200,
        semantic_similarity_threshold: float = 0.7,
        embed_model: BaseEmbedding = None
    ):
        """
        初始化文本节点工厂
        
        Args:
            chunk_size: 分块大小
            chunk_overlap: 分块重叠大小
            semantic_similarity_threshold: 语义相似度阈值
        """
        # 使用语义分块器
        try:
            self.embed_model = embed_model
            self.splitter = SemanticSplitterNodeParser(
                buffer_size=1,
                # sentence_splitter=None,
                embed_model=embed_model,
                similarity_threshold=semantic_similarity_threshold
            )
        except Exception as e:
            logger.warning(f"SemanticSplitter not available, using simple splitter: {e}")
            self.splitter = SimpleNodeParser.from_defaults(
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap
            )
        
        # 引用提取器
        self.reference_extractor = ReferenceExtractor()


    async def build_nodes(
        self,
        md_text: str,
        doc_id: str,
        version_id: str,
        is_latest: bool,
        metadata: Dict,
        citations: List[Dict] = []
    ) -> List[TextNode]:
        """
        构建文本节点（支持跨页语义分块）
        
        Args:
            pages: 页面数据列表
            doc_id: 文档ID
            version_id: 版本ID
            is_latest: 是否为最新版本
            metadata: 额外元数据
            
        Returns:
            文本节点列表（包含引用信息在metadata中）
        """

        # 创建Document进行跨页语义分块
        temp_doc = Document(
            text=md_text,
            metadata={
                "doc_id": doc_id,
                "version_id": version_id
            }
        )
        
        # 语义分块
        try:
            chunk_nodes = self.splitter.get_nodes_from_documents([temp_doc])
        except Exception as e:
            # 如果分块失败，创建一个包含全部文本的节点
            logger.warning(f"Warning: Chunking failed, using full text: {e}")
            chunk_nodes = [temp_doc]
        
        # 为每个chunk确定起始页面编号
        logger.info(f"split chunk_nodes: {len(chunk_nodes)}")
        nodes = []
        for i, node in enumerate(chunk_nodes):
            chunk_text = node.text if hasattr(node, 'text') else str(node)
            node_metadata = node.metadata if hasattr(node, 'metadata') else {}
            embedding = self.embed_model.get_text_embedding(chunk_text)
            # 构建TextNode
            text_node = TextNode(
                text=chunk_text,
                embedding=embedding,
                metadata={
                    **node_metadata,
                    "doc_id": doc_id,
                    "version_id": version_id,
                    "chunk_index": i,
                    "node_type": "text",
                    # "citations": citations,  # 添加引用信息到metadata
                    **metadata
                }
            )
            nodes.append(text_node)
        
        logger.info(f"finish building text nodes: {len(nodes)}")
        return nodes
