"""KnowledgeBaseService单元测试和集成测试"""

import pytest
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from llama_index.core.schema import TextNode, ImageNode
from pathlib import Path

from service.knowledge_base import KnowledgeBaseService
from persist.base import BaseStore
from persist.qdrant import QdrantStore


class MockVectorStore(BaseStore):
    """Mock向量存储用于测试"""
    
    def __init__(self):
        self.text_nodes = []
        self.image_nodes = []
    
    def add_text_nodes(self, nodes):
        if isinstance(nodes, list):
            self.text_nodes.extend(nodes)
        else:
            self.text_nodes.append(nodes)
    
    def add_image_nodes(self, nodes):
        if isinstance(nodes, list):
            self.image_nodes.extend(nodes)
        else:
            self.image_nodes.append(nodes)
    
    def get_multi_modal_index(self):
        return Mock()


class TestKnowledgeBaseServiceUnit:
    """KnowledgeBaseService单元测试（使用Mock）"""

    @pytest.fixture
    def mock_vector_store(self):
        """Mock向量存储"""
        return MockVectorStore()

    @pytest.fixture
    def service(self, mock_vector_store):
        """创建KnowledgeBaseService实例"""
        with patch('service.knowledge_base.LlamaParseClient'), \
             patch('service.knowledge_base.NodeBuilder'), \
             patch('service.knowledge_base.MetadataEnricher'), \
             patch('service.knowledge_base.VersionManager'), \
             patch('service.knowledge_base.IngestionLogger'), \
             patch('service.knowledge_base.FallbackParser'):
            service = KnowledgeBaseService(
                llama_parse_api_key="test_key",
                image_storage_base_url="http://test.com/storage",
                max_workers=2,
                enable_fallback=False,
                vector_store=mock_vector_store
            )
            return service

    @pytest.mark.anyio
    async def test_init(self):
        """测试初始化"""
        with patch('service.knowledge_base.LlamaParseClient') as mock_llama_client, \
             patch('service.knowledge_base.NodeBuilder') as mock_node_builder, \
             patch('service.knowledge_base.MetadataEnricher') as mock_enricher, \
             patch('service.knowledge_base.VersionManager') as mock_version_manager, \
             patch('service.knowledge_base.IngestionLogger') as mock_logger, \
             patch('service.knowledge_base.FallbackParser'):
            
            service = KnowledgeBaseService(
                llama_parse_api_key="test_key",
                image_storage_base_url="http://test.com/storage",
                max_workers=3,
                enable_fallback=True,
                vector_store=MockVectorStore()
            )

            assert service.max_workers == 3
            assert service.enable_fallback is True
            assert service.fallback_parser is not None

    @pytest.mark.anyio
    async def test_process_document_success(self, service, mock_vector_store):
        """测试成功处理文档"""
        # Mock版本管理器
        service.version_manager.check_and_update_latest = AsyncMock(return_value=True)
        
        # Mock解析结果
        parse_result = {
            "success": True,
            "data": {
                "texts": "test content",
                "images": [],
                "tables": [],
                "citations": []
            }
        }
        service.llama_parse_client.parse_pdf = AsyncMock(return_value=parse_result)
        
        # Mock节点构建 - 现在返回字典格式
        text_node = TextNode(text="test", metadata={"node_type": "text"})
        image_node = ImageNode(image_url="http://test.com/img.jpg", metadata={"node_type": "image"})
        service.node_builder.build_all_nodes = AsyncMock(return_value={
            "texts": [text_node],
            "images": [image_node]
        })

        # 执行处理
        await service.process_document(
            pdf_path="/test/path.pdf",
            doc_id="doc1",
            version_id="v1",
            metadata={"source": "test"}
        )

        # 验证调用顺序
        service.version_manager.check_and_update_latest.assert_called_once_with(
            doc_id="doc1",
            version_id="v1"
        )
        service.llama_parse_client.parse_pdf.assert_called_once_with(
            pdf_path="/test/path.pdf",
            doc_id="doc1",
            version_id="v1"
        )
        service.node_builder.build_all_nodes.assert_called_once()

        # 验证节点被添加到向量存储
        assert len(mock_vector_store.text_nodes) > 0
        assert len(mock_vector_store.image_nodes) > 0

    @pytest.mark.anyio
    async def test_process_document_parsing_failure(self, service):
        """测试解析失败的情况"""
        service.version_manager.check_and_update_latest = AsyncMock(return_value=True)
        
        # Mock解析失败
        parse_result = {
            "success": False,
            "error": "Parsing error"
        }
        service.llama_parse_client.parse_pdf = AsyncMock(return_value=parse_result)

        # 执行处理，应该抛出异常
        await service.process_document(
            pdf_path="/test/path.pdf",
            doc_id="doc1",
            version_id="v1"
        )

        # 验证错误被记录
        service.logger.error.assert_called()

    @pytest.mark.anyio
    async def test_process_document_exception_handling(self, service):
        """测试异常处理"""
        service.version_manager.check_and_update_latest = AsyncMock(side_effect=Exception("Version error"))

        # 执行处理
        await service.process_document(
            pdf_path="/test/path.pdf",
            doc_id="doc1",
            version_id="v1"
        )

        # 验证异常被记录
        service.logger.error.assert_called()

    @pytest.mark.anyio
    async def test_process_document_node_persistence(self, service, mock_vector_store):
        """测试节点持久化逻辑"""
        service.version_manager.check_and_update_latest = AsyncMock(return_value=True)
        
        parse_result = {
            "success": True,
            "data": {
                "texts": "test",
                "images": [],
                "tables": [],
                "citations": []
            }
        }
        service.llama_parse_client.parse_pdf = AsyncMock(return_value=parse_result)
        
        # 创建不同类型的节点
        text_node = TextNode(text="text", metadata={"node_type": "text"})
        image_node = ImageNode(image_url="http://test.com/img.jpg", metadata={"node_type": "image"})
        table_node = TextNode(text="table", metadata={"node_type": "table"})
        
        # 现在返回字典格式，table_node会被合并到texts中
        service.node_builder.build_all_nodes = AsyncMock(
            return_value={
                "texts": [text_node, table_node],
                "images": [image_node]
            }
        )

        await service.process_document(
            pdf_path="/test/path.pdf",
            doc_id="doc1",
            version_id="v1"
        )

        # 验证text和image节点被添加
        # text_nodes包含text_node和table_node（因为table被合并到texts中）
        assert len(mock_vector_store.text_nodes) >= 2
        assert len(mock_vector_store.image_nodes) >= 1

    @pytest.mark.anyio
    async def test_process_batch_success(self, service, mock_vector_store):
        """测试批量处理成功"""
        service.version_manager.check_and_update_latest = AsyncMock(return_value=True)
        
        parse_result = {
            "success": True,
            "data": {
                "texts": "test",
                "images": [],
                "tables": [],
                "citations": []
            }
        }
        service.llama_parse_client.parse_pdf = AsyncMock(return_value=parse_result)
        service.node_builder.build_all_nodes = AsyncMock(return_value={"texts": [], "images": []})

        documents = [
            {"pdf_path": "/test/doc1.pdf", "doc_id": "doc1", "version_id": "v1"},
            {"pdf_path": "/test/doc2.pdf", "doc_id": "doc2", "version_id": "v1"},
        ]

        results = await service.process_batch(documents)

        assert len(results) == 2
        assert service.llama_parse_client.parse_pdf.call_count == 2

    @pytest.mark.anyio
    async def test_process_batch_with_failures(self, service):
        """测试批量处理部分失败"""
        service.version_manager.check_and_update_latest = AsyncMock(return_value=True)
        
        # 第一个文档成功，第二个失败
        def mock_parse(pdf_path, doc_id, version_id):
            if doc_id == "doc1":
                return {
                    "success": True,
                    "data": {"texts": "test", "images": [], "tables": [], "citations": []}
                }
            else:
                raise Exception("Parse error")
        
        service.llama_parse_client.parse_pdf = AsyncMock(side_effect=mock_parse)
        service.node_builder.build_all_nodes = AsyncMock(return_value={"texts": [], "images": []})

        documents = [
            {"pdf_path": "/test/doc1.pdf", "doc_id": "doc1", "version_id": "v1"},
            {"pdf_path": "/test/doc2.pdf", "doc_id": "doc2", "version_id": "v1"},
        ]

        results = await service.process_batch(documents)

        assert len(results) == 2
        # 验证错误被记录
        assert service.logger.error.call_count >= 1

    @pytest.mark.anyio
    async def test_process_batch_concurrency_limit(self, service):
        """测试批量处理的并发控制"""
        service.version_manager.check_and_update_latest = AsyncMock(return_value=True)
        
        parse_result = {
            "success": True,
            "data": {"texts": "test", "images": [], "tables": [], "citations": []}
        }
        service.llama_parse_client.parse_pdf = AsyncMock(return_value=parse_result)
        service.node_builder.build_all_nodes = AsyncMock(return_value={"texts": [], "images": []})

        # 创建5个文档，但max_workers=2
        service.max_workers = 2
        documents = [
            {"pdf_path": f"/test/doc{i}.pdf", "doc_id": f"doc{i}", "version_id": "v1"}
            for i in range(5)
        ]

        results = await service.process_batch(documents)

        assert len(results) == 5
        # 验证所有文档都被处理
        assert service.llama_parse_client.parse_pdf.call_count == 5


class TestKnowledgeBaseServiceIntegration:
    """KnowledgeBaseService集成测试"""

    @pytest.fixture
    def test_pdf_path(self):
        """返回测试PDF路径"""
        test_data_dir = Path(__file__).parent / "data"
        pdf_path = test_data_dir / "test-parse.pdf"
        if pdf_path.exists():
            return str(pdf_path)
        return None

    @pytest.fixture
    def qdrant_client(self, tmp_path):
        """创建临时Qdrant客户端"""
        import qdrant_client
        client = qdrant_client.QdrantClient(path=str(tmp_path / "qdrant_db"))
        yield client
        import shutil
        shutil.rmtree(tmp_path / "qdrant_db", ignore_errors=True)

    @pytest.fixture
    def mock_embed_model(self):
        """Mock embedding模型"""
        from llama_index.core.embeddings import BaseEmbedding
        model = Mock(spec=BaseEmbedding)
        model.get_query_embedding = Mock(return_value=[0.1] * 384)
        model.get_text_embedding = Mock(return_value=[0.1] * 384)
        return model

    @pytest.fixture
    def vector_store(self, qdrant_client, mock_embed_model):
        """创建真实的QdrantStore"""
        return QdrantStore(
            client=qdrant_client,
            text_collection="test_text",
            image_collection="test_image",
            embed_model=mock_embed_model,
            image_embed_model=mock_embed_model
        )

    @pytest.mark.integration
    @pytest.mark.anyio
    async def test_integration_process_document(self, test_pdf_path, vector_store):
        """集成测试：处理真实PDF文档"""
        if not test_pdf_path:
            pytest.skip("Test PDF file not found")

        # 需要真实的API key，如果没有则跳过
        import os
        api_key = os.getenv("LLAMA_PARSE_API_KEY")
        if not api_key:
            pytest.skip("LLAMA_PARSE_API_KEY not set")

        service = KnowledgeBaseService(
            llama_parse_api_key=api_key,
            image_storage_base_url="http://test.com/storage",
            max_workers=1,
            enable_fallback=False,
            vector_store=vector_store
        )

        # 执行处理
        await service.process_document(
            pdf_path=test_pdf_path,
            doc_id="test_doc",
            version_id="v1",
            metadata={"test": True}
        )

        # 验证向量存储中有数据
        collections = vector_store.client.get_collections().collections
        collection_names = [c.name for c in collections]
        assert "test_text" in collection_names or "test_image" in collection_names
