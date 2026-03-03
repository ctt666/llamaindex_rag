"""解析管线主流程编排器"""

import asyncio
from typing import List, Dict, Optional, Any

from PIL.Image import logger

from builders.node_builder import NodeBuilder
from metadata.enricher import MetadataEnricher
from parsers.fallback_parser import FallbackParser
from parsers.llama_parse_client import LlamaParseClient
from utils.logger import IngestionLogger
from utils.version_manager import VersionManager
from persist.base import BaseStore
from persist.qdrant import QdrantStore
from qdrant_client import QdrantClient
from embed.qwen_vl_embedding import QwenVLRemoteEmbedding
import shutil



class KnowledgeBaseService:
    """解析管线主流程编排器"""

    def __init__(
        self,
        llama_parse_api_key: str,
        image_storage_base_url: str,
        data_path: str,
        max_workers: int = 4,
        enable_fallback: bool = True,
        log_file: Optional[str] = None,
        vector_store: BaseStore = None,
        openai_api_key: Optional[str] = None
    ):
        """
        初始化解析管线
        
        Args:
            llama_parse_api_key: LlamaParse API密钥
            image_storage_base_url: 图像存储基础URL
            max_workers: 最大并发工作线程数
            enable_fallback: 是否启用备选解析器
            log_file: 日志文件路径（可选）
            vector_store: 向量存储
            openai_api_key: OpenAI API密钥（可选，用于多模态LLM，也可从环境变量OPENAI_API_KEY读取）
        """
        self.llama_parse_client = LlamaParseClient(api_key=llama_parse_api_key)
        self.node_builder = NodeBuilder(
            image_storage_base_url=image_storage_base_url,
            openai_api_key=openai_api_key
        )
        self.metadata_enricher = MetadataEnricher()
        self.version_manager = VersionManager()
        self.logger = IngestionLogger(log_file=log_file)
        self.max_workers = max_workers
        self.enable_fallback = enable_fallback
        self.fallback_parser = FallbackParser() if enable_fallback else None
        self.vector_store = vector_store
        self.data_path = data_path

    # TODO: 支持多种格式输入
    async def process_document(
        self,
        pdf_path: str,
        doc_id: str,
        version_id: str,
        metadata: Optional[Dict] = None
    ):
        """
        处理单个文档的完整流程
        
        Args:
            pdf_path: PDF文件路径
            doc_id: 文档唯一标识
            version_id: 版本标识
            metadata: 额外元数据
            
        Returns:
            包含nodes和ingestion_report的字典
        """
        try:
            # 1. 版本检查与标记
            is_latest = await self.version_manager.check_and_update_latest(
                doc_id=doc_id,
                version_id=version_id
            )
            
            self.logger.info(
                f"Processing document: {doc_id}, version: {version_id}, is_latest: {is_latest}",
                extra={"doc_id": doc_id, "version_id": version_id, "is_latest": is_latest}
            )
            
            # 2. 调用LlamaParse解析
            parse_result = await self.llama_parse_client.parse_pdf(
                pdf_path=pdf_path,
                doc_id=doc_id,
                version_id=version_id
            )
            
            if not parse_result.get("success"):
                raise Exception(f"Parsing failed: {parse_result.get('error')}")

            # 3. 构建节点
            nodes = await self.node_builder.build_all_nodes(
                parse_result=parse_result,
                doc_id=doc_id,
                version_id=version_id,
                is_latest=is_latest,
                metadata=metadata or {}
            )
            # 4. 持久化节点到向量数据库
            text_nodes = nodes.get("texts", [])
            image_nodes = nodes.get("images", [])
            self.vector_store.add_text_nodes(text_nodes)
            self.vector_store.add_image_nodes(image_nodes)
            self.logger.info(f"Ingestion completed: {pdf_path}") 

            # 5.持久化道data_path下
            file_name = os.path.basename(pdf_path)
            # 提取file_name的前缀，去除.pdf后缀
            file_name_prefix = file_name[:-4]
            dest_path = os.path.join(self.data_path, file_name_prefix)
            if not os.path.exists(dest_path):
                os.makedirs(dest_path)
            shutil.copy(pdf_path, dest_path)

        except Exception as e:
            self.logger.error(f"Ingestion failed: {doc_id}", exc_info=e, extra={"doc_id": doc_id, "version_id": version_id})

    async def process_batch(
        self,
        pdf_path: str,
        documents: List[Dict[str, Any]]
    ) -> List[Dict]:
        """
        批量处理文档
        
        Args:
            documents: 文档信息列表，每个元素包含pdf_path、doc_id、version_id等
            
        Returns:
            处理结果列表
        """
        semaphore = asyncio.Semaphore(self.max_workers)
        
        async def process_with_limit(doc_info):
            async with semaphore:
                return await self.process_document(pdf_path=pdf_path, **doc_info)
        
        tasks = [process_with_limit(doc) for doc in documents]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理异常结果
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                self.logger.error(
                    f"Batch processing failed for document {i}",
                    exc_info=result,
                    extra={"document_index": i, "document": documents[i] if i < len(documents) else None}
                )
                processed_results.append({
                    "nodes": [],
                    "report": {
                        "status": "failed",
                        "error": str(result)
                    }
                })
            else:
                processed_results.append(result)
        
        return processed_results

if __name__ == "__main__":
    import os
    def is_doc_exsist(pdf_path: str, data_path: str) -> bool:
        """
        判断pdf是否已存在数据目录中

        Args:
            pdf_path: pdf文件的完整路径
            data_path: 数据目录，用于后续判断或拼接，可根据需求拓展

        Returns:
            bool: 数据目录是否包含该pdf
        """
        file_name = os.path.basename(pdf_path)
        # 提取file_name的前缀，去除.pdf后缀
        file_name_prefix = file_name[:-4]
        # 判断data_path下是否包含file_name_prefix子目录
        dir_path = os.path.join(data_path, file_name_prefix)
        # 判断该目录是否存在
        if os.path.isdir(dir_path):
            return True
        
        return False

    async def main():
        knowledge_base_service = KnowledgeBaseService(
            llama_parse_api_key="llx-DXAjOfTJWydwEvYl0cuH8Dl7HF3LBeBpwBdWPrcdVPvL2H8c",
            image_storage_base_url="",
            max_workers=4,
            enable_fallback=True,
            log_file="ingestion.log",
            vector_store=QdrantStore(
                # TODO: 从环境变量读取
                client=QdrantClient(path="/Users/ctt/Desktop/jupyter-test/llamaindex-rag/qdrant_db"), 
                text_collection="text_collection", 
                image_collection="image_collection",
                embed_model=QwenVLRemoteEmbedding(model="qwen3-vl-embedding", api_key="sk-a9b82db264024f37bb5054b48cb799be"), 
                image_embed_model=QwenVLRemoteEmbedding(model="qwen3-vl-embedding", api_key="sk-a9b82db264024f37bb5054b48cb799be")
                ),
            openai_api_key="sk-a9b82db264024f37bb5054b48cb799be",
            data_path="/Users/ctt/Desktop/jupyter-test/llamaindex-rag/data"
        )
        pdf_path= "/Users/ctt/Desktop/jupyter-test/llamaindex-rag/src/ingestion/tests/data/graphrag.pdf"
        if is_doc_exsist(pdf_path, "/Users/ctt/Desktop/jupyter-test/llamaindex-rag/data"):
            print("pdf已存在数据目录中")
        else:
            print("pdf不存在数据目录中")

        await knowledge_base_service.process_document(
            pdf_path=pdf_path,
            doc_id="test_graphrag",
            version_id="v1",
            metadata={}
        )
    asyncio.run(main())