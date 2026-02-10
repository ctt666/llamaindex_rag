"""文本节点工厂，负责文本分块和节点构建"""

import os
from typing import Dict, List

from llama_index.core import Document
from llama_index.core.node_parser import SemanticSplitterNodeParser, SimpleNodeParser
from llama_index.core.schema import TextNode
from llama_index.embeddings.openai import OpenAIEmbedding
from ..parsers.reference_extractor import ReferenceExtractor


class TextNodeFactory:
    """文本节点工厂，负责文本分块和节点构建"""

    def __init__(
        self,
        chunk_size: int = 1024,
        chunk_overlap: int = 200,
        semantic_similarity_threshold: float = 0.7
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
            embed_model = OpenAIEmbedding(
                api_key=os.getenv("OPENAI_API_KEY")
            )
            self.splitter = SemanticSplitterNodeParser(
                buffer_size=1,
                sentence_splitter=None,
                embed_model=embed_model,
                similarity_threshold=semantic_similarity_threshold
            )
        except Exception as e:
            # 如果OpenAI API不可用，使用简单的文本分割
            # TODO: 使用logger替代print
            print(f"Warning: SemanticSplitter not available, using simple splitter: {e}")
            self.splitter = SimpleNodeParser.from_defaults(
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap
            )
        
        # 引用提取器
        self.reference_extractor = ReferenceExtractor()

    async def build_nodes(
        self,
        pages: List[Dict],
        doc_id: str,
        version_id: str,
        is_latest: bool,
        metadata: Dict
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
        # 1. 提取文档级别的引用信息
        all_citations = self.reference_extractor.extract_from_pages(pages)
        
        # 2. 收集所有段落的文本及其页面信息
        text_parts = []
        for page in pages:
            page_num = page.get("page_number", 0)
            for para in page.get("paragraphs", []):
                text = para.get("text", "").strip()
                if text:
                    text_parts.append({
                        "text": text,
                        "page_number": page_num,
                        "bbox": para.get("bbox", {}),
                        "style": para.get("style", {})
                    })
        
        if not text_parts:
            return []
        
        # 合并所有文本进行跨页语义分块
        # 记录每个段落及其对应的页面编号，用于后续映射
        combined_text_parts = []
        for part in text_parts:
            combined_text_parts.append(part["text"])
        
        combined_text = "\n".join(combined_text_parts)
        
        if not combined_text.strip():
            return []
        
        # 创建Document进行跨页语义分块
        temp_doc = Document(
            text=combined_text,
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
            # TODO: 使用logger替代print
            print(f"Warning: Chunking failed, using full text: {e}")
            chunk_nodes = [temp_doc]
        
        # 为每个chunk确定起始页面编号
        # 构建段落位置映射：记录每个段落在合并文本中的字符位置范围
        part_positions = []
        current_pos = 0
        for part in text_parts:
            part_text = part["text"]
            part_start = current_pos
            part_end = current_pos + len(part_text)
            part_positions.append({
                "start": part_start,
                "end": part_end,
                "page_number": part["page_number"],
                "text": part_text
            })
            current_pos = part_end + 1  # +1 for "\n" separator
        
        # 为每个chunk确定起始页面编号
        nodes = []
        for i, node in enumerate(chunk_nodes):
            chunk_text = node.text if hasattr(node, 'text') else str(node)
            node_metadata = node.metadata if hasattr(node, 'metadata') else {}
            
            # 找到chunk文本中包含的段落，取最小的page_number作为起始页面
            start_page_number = None
            
            # 方法1: 尝试通过位置匹配找到chunk包含的段落
            # 使用chunk的前100个字符在合并文本中查找位置（避免格式变化影响）
            chunk_start_snippet = chunk_text[:min(100, len(chunk_text))]
            chunk_start_idx = combined_text.find(chunk_start_snippet)
            
            if chunk_start_idx != -1:
                chunk_end_idx = chunk_start_idx + len(chunk_text)
                # 找到所有与chunk有重叠的段落
                for part_pos in part_positions:
                    # 检查chunk和段落是否有重叠
                    if not (chunk_end_idx < part_pos["start"] or chunk_start_idx > part_pos["end"]):
                        if start_page_number is None or part_pos["page_number"] < start_page_number:
                            start_page_number = part_pos["page_number"]
            
            # 方法2: 如果位置匹配失败，通过文本内容匹配
            if start_page_number is None:
                chunk_start_snippet = chunk_text.strip()[:50].strip()
                for part_pos in part_positions:
                    part_text = part_pos["text"].strip()
                    # 检查段落是否包含chunk的开头，或chunk是否包含段落开头
                    if (chunk_start_snippet in part_text or 
                        part_text[:50].strip() in chunk_text):
                        if start_page_number is None or part_pos["page_number"] < start_page_number:
                            start_page_number = part_pos["page_number"]
            
            # 方法3: 通过关键词匹配
            if start_page_number is None:
                chunk_words = set(word.lower() for word in chunk_text.split() if len(word) > 3)
                best_match = None
                max_common_words = 0
                for part_pos in part_positions:
                    part_words = set(word.lower() for word in part_pos["text"].split() if len(word) > 3)
                    common_words = len(chunk_words & part_words)
                    if common_words > max_common_words:
                        max_common_words = common_words
                        best_match = part_pos
                if best_match and max_common_words >= 2:
                    start_page_number = best_match["page_number"]
            
            # 最后的fallback: 使用第一个段落的页面编号
            if start_page_number is None:
                start_page_number = text_parts[0]["page_number"] if text_parts else 0
            
            # 构建TextNode
            text_node = TextNode(
                text=chunk_text,
                metadata={
                    **node_metadata,
                    "doc_id": doc_id,
                    "version_id": version_id,
                    "is_latest": is_latest,
                    "page_number": start_page_number,
                    "chunk_index": i,
                    "node_type": "text",
                    "citations": all_citations,  # 添加引用信息到metadata
                    **metadata
                }
            )
            nodes.append(text_node)
        
        return nodes

