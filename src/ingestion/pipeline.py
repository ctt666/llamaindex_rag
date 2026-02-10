"""解析管线主流程编排器"""

import asyncio
from typing import List, Dict, Optional, Any

from .builders.node_builder import NodeBuilder
from .metadata.enricher import MetadataEnricher
from .parsers.fallback_parser import FallbackParser
from .parsers.llama_parse_client import LlamaParseClient
from .utils.logger import IngestionLogger
from .utils.version_manager import VersionManager


class IngestionPipeline:
    """解析管线主流程编排器"""

    def __init__(
        self,
        llama_parse_api_key: str,
        image_storage_base_url: str,
        max_workers: int = 4,
        enable_fallback: bool = True,
        log_file: Optional[str] = None
    ):
        """
        初始化解析管线
        
        Args:
            llama_parse_api_key: LlamaParse API密钥
            image_storage_base_url: 图像存储基础URL
            max_workers: 最大并发工作线程数
            enable_fallback: 是否启用备选解析器
            log_file: 日志文件路径（可选）
        """
        self.llama_parse_client = LlamaParseClient(api_key=llama_parse_api_key)
        self.node_builder = NodeBuilder(
            image_storage_base_url=image_storage_base_url
        )
        self.metadata_enricher = MetadataEnricher()
        self.version_manager = VersionManager()
        self.logger = IngestionLogger(log_file=log_file)
        self.max_workers = max_workers
        self.enable_fallback = enable_fallback
        self.fallback_parser = FallbackParser() if enable_fallback else None

    async def process_document(
        self,
        pdf_path: str,
        doc_id: str,
        version_id: str,
        metadata: Optional[Dict] = None
    ) -> Dict:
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
                if self.enable_fallback and self.fallback_parser:
                    self.logger.warn(
                        f"LlamaParse failed for {doc_id}, using fallback parser",
                        extra={"doc_id": doc_id, "error": parse_result.get("error")}
                    )
                    parse_result = await self.fallback_parser.parse(pdf_path, doc_id, version_id)
                    
                    if not parse_result.get("success"):
                        raise Exception(f"Both LlamaParse and fallback parser failed: {parse_result.get('error')}")
                else:
                    raise Exception(f"Parsing failed: {parse_result.get('error')}")
            
            # 3. 构建节点
            nodes = await self.node_builder.build_all_nodes(
                parse_result=parse_result,
                doc_id=doc_id,
                version_id=version_id,
                is_latest=is_latest,
                metadata=metadata or {}
            )
            
            # 4. 元数据增强
            enriched_nodes = await self.metadata_enricher.enrich_batch(
                nodes=nodes,
                doc_id=doc_id,
                version_id=version_id
            )
            
            # 5. 生成报告
            ingestion_report = {
                "doc_id": doc_id,
                "version_id": version_id,
                "is_latest": is_latest,
                "total_nodes": len(enriched_nodes),
                "text_nodes": sum(1 for n in enriched_nodes if n.metadata.get("node_type") == "text"),
                "image_nodes": sum(1 for n in enriched_nodes if n.metadata.get("node_type") == "image"),
                "table_nodes": sum(1 for n in enriched_nodes if n.metadata.get("node_type") == "table"),
                "nodes_with_citations": sum(1 for n in enriched_nodes if n.metadata.get("citations")),
                "status": "success"
            }
            
            self.logger.info(f"Ingestion completed: {doc_id}", extra=ingestion_report)
            
            return {
                "nodes": enriched_nodes,
                "report": ingestion_report
            }
            
        except Exception as e:
            self.logger.error(f"Ingestion failed: {doc_id}", exc_info=e, extra={"doc_id": doc_id, "version_id": version_id})
            return {
                "nodes": [],
                "report": {
                    "doc_id": doc_id,
                    "version_id": version_id,
                    "status": "failed",
                    "error": str(e)
                }
            }

    async def process_batch(
        self,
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
                return await self.process_document(**doc_info)
        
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

