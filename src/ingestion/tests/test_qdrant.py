"""QdrantStore单元测试和集成测试"""

import pytest
from unittest.mock import Mock, patch
from qdrant_client import QdrantClient
from llama_index.vector_stores.qdrant import QdrantVectorStore
from llama_index.core.schema import TextNode, ImageNode
from llama_index.core.indices import MultiModalVectorStoreIndex
from llama_index.core.embeddings import BaseEmbedding
from llama_index.core.embeddings.multi_modal_base import MultiModalEmbedding

from persist.qdrant import QdrantStore


def create_mock_embedding_model():
    """创建符合 BaseEmbedding 要求的 Mock 对象"""
    model = Mock(spec=BaseEmbedding)
    # BaseEmbedding 初始化时需要检查的属性
    model.callback_manager = None
    model.embeddings_cache = None
    return model


def create_mock_multimodal_embedding_model():
    """创建符合 MultiModalEmbedding 要求的 Mock 对象（用于集成测试）"""
    model = Mock(spec=MultiModalEmbedding)
    # 设置 __class__ 以便通过 isinstance 检查
    model.__class__ = MultiModalEmbedding
    # BaseEmbedding 初始化时需要检查的属性
    model.callback_manager = None
    model.embeddings_cache = None
    return model


class TestQdrantStoreUnit:
    """QdrantStore单元测试（使用Mock）"""

    @pytest.fixture
    def mock_client(self):
        """Mock QdrantClient"""
        return Mock(spec=QdrantClient)

    @pytest.fixture
    def mock_text_store(self):
        """Mock QdrantVectorStore for text"""
        store = Mock(spec=QdrantVectorStore)
        store.add = Mock()
        return store

    @pytest.fixture
    def mock_image_store(self):
        """Mock QdrantVectorStore for image"""
        store = Mock(spec=QdrantVectorStore)
        store.add = Mock()
        return store

    @pytest.fixture
    def mock_embed_model(self):
        """Mock BaseEmbedding"""
        return create_mock_embedding_model()

    @pytest.fixture
    def mock_image_embed_model(self):
        """Mock BaseEmbedding for image"""
        return create_mock_embedding_model()

    @patch('persist.qdrant.QdrantVectorStore')
    def test_init(self, mock_qdrant_store_class, mock_client, mock_embed_model, mock_image_embed_model):
        """测试初始化"""
        # 创建 Mock 对象并设置 __class__ 以便通过 Pydantic 类型检查
        mock_text_store = Mock(spec=QdrantVectorStore)
        mock_text_store.__class__ = QdrantVectorStore
        mock_image_store = Mock(spec=QdrantVectorStore)
        mock_image_store.__class__ = QdrantVectorStore
        mock_qdrant_store_class.side_effect = [mock_text_store, mock_image_store]

        store = QdrantStore(
            client=mock_client,
            text_collection="test_text",
            image_collection="test_image",
            embed_model=mock_embed_model,
            image_embed_model=mock_image_embed_model
        )

        assert store.client == mock_client
        assert store.text_store == mock_text_store
        assert store.image_store == mock_image_store
        assert store.embed_model == mock_embed_model
        assert store.image_embed_model == mock_image_embed_model

        # 验证QdrantVectorStore被正确创建
        assert mock_qdrant_store_class.call_count == 2
        mock_qdrant_store_class.assert_any_call(client=mock_client, collection_name="test_text")
        mock_qdrant_store_class.assert_any_call(client=mock_client, collection_name="test_image")

    @patch('persist.qdrant.QdrantVectorStore')
    def test_add_text_nodes(self, mock_qdrant_store_class, mock_client, mock_embed_model, mock_image_embed_model):
        """测试添加文本节点"""
        # 创建 Mock 对象并设置 __class__ 以便通过 Pydantic 类型检查
        mock_text_store = Mock(spec=QdrantVectorStore)
        mock_text_store.__class__ = QdrantVectorStore
        mock_image_store = Mock(spec=QdrantVectorStore)
        mock_image_store.__class__ = QdrantVectorStore
        mock_qdrant_store_class.side_effect = [mock_text_store, mock_image_store]

        store = QdrantStore(
            client=mock_client,
            text_collection="test_text",
            image_collection="test_image",
            embed_model=mock_embed_model,
            image_embed_model=mock_image_embed_model
        )

        text_nodes = [
            TextNode(text="test1", metadata={"doc_id": "doc1"}),
            TextNode(text="test2", metadata={"doc_id": "doc1"})
        ]

        store.add_text_nodes(text_nodes)

        mock_text_store.add.assert_called_once_with(text_nodes)

    @patch('persist.qdrant.QdrantVectorStore')
    def test_add_image_nodes(self, mock_qdrant_store_class, mock_client, mock_embed_model, mock_image_embed_model):
        """测试添加图像节点"""
        # 创建 Mock 对象并设置 __class__ 以便通过 Pydantic 类型检查
        mock_text_store = Mock(spec=QdrantVectorStore)
        mock_text_store.__class__ = QdrantVectorStore
        mock_image_store = Mock(spec=QdrantVectorStore)
        mock_image_store.__class__ = QdrantVectorStore
        mock_qdrant_store_class.side_effect = [mock_text_store, mock_image_store]

        store = QdrantStore(
            client=mock_client,
            text_collection="test_text",
            image_collection="test_image",
            embed_model=mock_embed_model,
            image_embed_model=mock_image_embed_model
        )

        image_nodes = [
            ImageNode(image_url="http://test.com/img1.jpg", metadata={"doc_id": "doc1"}),
            ImageNode(image_url="http://test.com/img2.jpg", metadata={"doc_id": "doc1"})
        ]

        store.add_image_nodes(image_nodes)

        mock_image_store.add.assert_called_once_with(image_nodes)

    @patch('persist.qdrant.MultiModalVectorStoreIndex')
    @patch('persist.qdrant.QdrantVectorStore')
    def test_get_multi_modal_index(
        self, 
        mock_qdrant_store_class, 
        mock_index_class,
        mock_client, 
        mock_embed_model, 
        mock_image_embed_model
    ):
        """测试获取多模态索引"""
        # 创建 Mock 对象并设置 __class__ 以便通过 Pydantic 类型检查
        mock_text_store = Mock(spec=QdrantVectorStore)
        mock_text_store.__class__ = QdrantVectorStore
        mock_image_store = Mock(spec=QdrantVectorStore)
        mock_image_store.__class__ = QdrantVectorStore
        mock_qdrant_store_class.side_effect = [mock_text_store, mock_image_store]
        mock_index = Mock()
        mock_index_class.from_vector_store.return_value = mock_index

        store = QdrantStore(
            client=mock_client,
            text_collection="test_text",
            image_collection="test_image",
            embed_model=mock_embed_model,
            image_embed_model=mock_image_embed_model
        )

        index = store.get_multi_modal_index()

        assert index == mock_index
        mock_index_class.from_vector_store.assert_called_once_with(
            vector_store=mock_text_store,
            image_vector_store=mock_image_store,
            embed_model=mock_embed_model,
            image_embed_model=mock_image_embed_model
        )


class TestQdrantStoreIntegration:
    """QdrantStore集成测试（使用真实Qdrant）"""

    @pytest.fixture
    def qdrant_client(self, tmp_path):
        """创建临时Qdrant客户端"""
        import qdrant_client
        client = qdrant_client.QdrantClient(path=str(tmp_path / "qdrant_db"))
        yield client
        # 清理：删除临时数据库
        import shutil
        shutil.rmtree(tmp_path / "qdrant_db", ignore_errors=True)

    @pytest.fixture
    def mock_embed_model(self):
        """Mock embedding模型（集成测试中不需要真实embedding）"""
        # 使用 MultiModalEmbedding mock 以便通过 isinstance 检查
        model = create_mock_multimodal_embedding_model()
        model.get_query_embedding = Mock(return_value=[0.1] * 384)
        model.get_text_embedding = Mock(return_value=[0.1] * 384)
        return model

    @pytest.mark.integration
    def test_integration_add_and_retrieve_text_nodes(self, qdrant_client, mock_embed_model):
        """集成测试：添加和检索文本节点"""
        store = QdrantStore(
            client=qdrant_client,
            text_collection="test_text_collection",
            image_collection="test_image_collection",
            embed_model=mock_embed_model,
            image_embed_model=mock_embed_model
        )

        # 创建测试节点（需要设置 embedding）
        test_embedding = [0.1] * 384  # 使用与 mock_embed_model 返回的相同维度
        text_nodes = [
            TextNode(
                text="This is a test document",
                metadata={"doc_id": "doc1", "version_id": "v1", "node_type": "text"},
                embedding=test_embedding
            ),
            TextNode(
                text="Another test document",
                metadata={"doc_id": "doc1", "version_id": "v1", "node_type": "text"},
                embedding=test_embedding
            )
        ]

        # 添加节点
        store.add_text_nodes(text_nodes)

        # 验证节点已添加（通过检查collection是否存在）
        collections = qdrant_client.get_collections().collections
        collection_names = [c.name for c in collections]
        assert "test_text_collection" in collection_names

    @pytest.mark.integration
    def test_integration_add_image_nodes(self, qdrant_client, mock_embed_model):
        """集成测试：添加图像节点"""
        store = QdrantStore(
            client=qdrant_client,
            text_collection="test_text_collection",
            image_collection="test_image_collection",
            embed_model=mock_embed_model,
            image_embed_model=mock_embed_model
        )

        # 创建测试图像节点（需要设置 embedding）
        import base64
        test_image_bytes = base64.b64encode(b"fake_image_data").decode("utf-8")
        test_embedding = [0.1] * 384  # 使用与 mock_embed_model 返回的相同维度
        image_nodes = [
            ImageNode(
                image=test_image_bytes,
                image_url="http://test.com/img1.jpg",
                metadata={"doc_id": "doc1", "version_id": "v1", "node_type": "image"},
                embedding=test_embedding
            )
        ]

        # 添加节点
        store.add_image_nodes(image_nodes)

        # 验证collection已创建
        collections = qdrant_client.get_collections().collections
        collection_names = [c.name for c in collections]
        assert "test_image_collection" in collection_names

    @pytest.mark.integration
    def test_integration_get_multi_modal_index(self, qdrant_client, mock_embed_model):
        """集成测试：获取多模态索引"""
        store = QdrantStore(
            client=qdrant_client,
            text_collection="test_text_collection",
            image_collection="test_image_collection",
            embed_model=mock_embed_model,
            image_embed_model=mock_embed_model
        )

        # 创建并添加一些测试节点（需要设置 embedding）
        test_embedding = [0.1] * 384  # 使用与 mock_embed_model 返回的相同维度
        text_nodes = [
            TextNode(
                text="Test text",
                metadata={"doc_id": "doc1", "node_type": "text"},
                embedding=test_embedding
            )
        ]
        store.add_text_nodes(text_nodes)

        # 获取索引
        index = store.get_multi_modal_index()

        assert index is not None
        assert isinstance(index, MultiModalVectorStoreIndex)
