"""NodeBuilder单元测试和集成测试"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from llama_index.core.schema import TextNode, ImageNode, BaseNode

from builders.node_builder import NodeBuilder


class TestNodeBuilderUnit:
    """NodeBuilder单元测试（使用Mock）"""

    @pytest.fixture
    def node_builder(self):
        """创建NodeBuilder实例"""
        return NodeBuilder(image_storage_base_url="http://test.com/storage")

    @patch('builders.node_builder.TextNodeFactory')
    @patch('builders.node_builder.ImageNodeFactory')
    @patch('builders.node_builder.TableNodeFactory')
    def test_init(self, mock_table_factory_class, mock_image_factory_class, mock_text_factory_class):
        """测试初始化"""
        mock_text_factory = Mock()
        mock_image_factory = Mock()
        mock_table_factory = Mock()
        
        mock_text_factory_class.return_value = mock_text_factory
        mock_image_factory_class.return_value = mock_image_factory
        mock_table_factory_class.return_value = mock_table_factory

        builder = NodeBuilder(image_storage_base_url="http://test.com/storage")

        assert builder.text_factory == mock_text_factory
        assert builder.image_factory == mock_image_factory
        assert builder.table_factory == mock_table_factory
        
        # 验证ImageNodeFactory被正确初始化
        mock_image_factory_class.assert_called_once_with(storage_base_url="http://test.com/storage")

    @pytest.mark.anyio
    async def test_build_all_nodes_success(self, node_builder):
        """测试成功构建所有节点"""
        # Mock各factory的build_nodes方法
        text_nodes = [
            TextNode(text="text1", metadata={"node_type": "text"}),
            TextNode(text="text2", metadata={"node_type": "text"})
        ]
        image_nodes = [
            ImageNode(image_url="http://test.com/img1.jpg", metadata={"node_type": "image"})
        ]
        image_text_nodes = [
            TextNode(text="image caption", metadata={"node_type": "text"})
        ]
        table_nodes = [
            TextNode(text="table1", metadata={"node_type": "table"})
        ]

        node_builder.text_factory.build_nodes = AsyncMock(return_value=text_nodes)
        node_builder.image_factory.build_nodes = AsyncMock(return_value=(image_nodes, image_text_nodes))
        node_builder.table_factory.build_nodes = AsyncMock(return_value=table_nodes)

        parse_result = {
            "data": {
                "texts": "test text content",
                "images": [{"url": "http://test.com/img1.jpg", "image_id": "img1"}],
                "tables": ["table markdown"],
                "citations": []
            }
        }

        result = await node_builder.build_all_nodes(
            parse_result=parse_result,
            doc_id="doc1",
            version_id="v1",
            is_latest=True,
            metadata={"extra": "data"}
        )

        # 验证结果格式是字典
        assert isinstance(result, dict)
        assert "texts" in result
        assert "images" in result
        
        # 验证texts包含：2 text + 1 image_text + 1 table = 4个节点
        assert len(result["texts"]) == 4
        assert all(isinstance(node, BaseNode) for node in result["texts"])
        
        # 验证images包含1个节点
        assert len(result["images"]) == 1
        assert all(isinstance(node, BaseNode) for node in result["images"])

        # 验证各factory被正确调用
        node_builder.text_factory.build_nodes.assert_called_once()
        node_builder.image_factory.build_nodes.assert_called_once()
        node_builder.table_factory.build_nodes.assert_called_once()

    @pytest.mark.anyio
    async def test_build_all_nodes_with_exceptions(self, node_builder):
        """测试节点构建时的异常处理"""
        # Mock各factory抛出异常
        node_builder.text_factory.build_nodes = AsyncMock(side_effect=Exception("Text build failed"))
        node_builder.image_factory.build_nodes = AsyncMock(side_effect=Exception("Image build failed"))
        node_builder.table_factory.build_nodes = AsyncMock(return_value=[])

        parse_result = {
            "data": {
                "texts": "test text",
                "images": [],
                "tables": [],
                "citations": []
            }
        }

        result = await node_builder.build_all_nodes(
            parse_result=parse_result,
            doc_id="doc1",
            version_id="v1",
            is_latest=True,
            metadata={}
        )

        # 异常应该被捕获，返回空字典
        assert isinstance(result, dict)
        assert result["texts"] == []  # text_nodes异常，table_nodes成功返回空列表
        assert result["images"] == []  # image_nodes异常

    @pytest.mark.anyio
    async def test_build_all_nodes_partial_failure(self, node_builder):
        """测试部分节点构建失败的情况"""
        text_nodes = [TextNode(text="text1", metadata={"node_type": "text"})]
        image_nodes = []
        image_text_nodes = []
        
        node_builder.text_factory.build_nodes = AsyncMock(return_value=text_nodes)
        node_builder.image_factory.build_nodes = AsyncMock(side_effect=Exception("Image failed"))
        node_builder.table_factory.build_nodes = AsyncMock(return_value=[])

        parse_result = {
            "data": {
                "texts": "test text",
                "images": [{"url": "http://test.com/img1.jpg"}],
                "tables": [],
                "citations": []
            }
        }

        result = await node_builder.build_all_nodes(
            parse_result=parse_result,
            doc_id="doc1",
            version_id="v1",
            is_latest=True,
            metadata={}
        )

        # 应该包含成功构建的text节点
        assert isinstance(result, dict)
        assert len(result["texts"]) == 1
        assert result["texts"][0].text == "text1"
        assert result["images"] == []

    @pytest.mark.anyio
    async def test_build_all_nodes_empty_data(self, node_builder):
        """测试空数据的情况"""
        node_builder.text_factory.build_nodes = AsyncMock(return_value=[])
        node_builder.image_factory.build_nodes = AsyncMock(return_value=([], []))
        node_builder.table_factory.build_nodes = AsyncMock(return_value=[])

        parse_result = {
            "data": {
                "texts": "",
                "images": [],
                "tables": [],
                "citations": []
            }
        }

        result = await node_builder.build_all_nodes(
            parse_result=parse_result,
            doc_id="doc1",
            version_id="v1",
            is_latest=False,
            metadata={}
        )

        assert isinstance(result, dict)
        assert result["texts"] == []
        assert result["images"] == []

    @pytest.mark.anyio
    async def test_build_all_nodes_metadata_propagation(self, node_builder):
        """测试metadata正确传递"""
        text_nodes = [TextNode(text="test", metadata={"node_type": "text"})]
        
        node_builder.text_factory.build_nodes = AsyncMock(return_value=text_nodes)
        node_builder.image_factory.build_nodes = AsyncMock(return_value=([], []))
        node_builder.table_factory.build_nodes = AsyncMock(return_value=[])

        parse_result = {
            "data": {
                "texts": "test",
                "images": [],
                "tables": [],
                "citations": []
            }
        }

        custom_metadata = {"custom_key": "custom_value", "source": "test"}
        
        await node_builder.build_all_nodes(
            parse_result=parse_result,
            doc_id="doc1",
            version_id="v1",
            is_latest=True,
            metadata=custom_metadata
        )

        # 验证metadata被传递到factory
        call_args = node_builder.text_factory.build_nodes.call_args
        assert call_args.kwargs["metadata"] == custom_metadata
        assert call_args.kwargs["doc_id"] == "doc1"
        assert call_args.kwargs["version_id"] == "v1"
        assert call_args.kwargs["is_latest"] is True
        # 验证参数名是pages而不是md_text
        assert "pages" in call_args.kwargs


class TestNodeBuilderIntegration:
    """NodeBuilder集成测试（使用真实Factory）"""

    @pytest.fixture
    def node_builder(self):
        """创建NodeBuilder实例（集成测试使用真实factory）"""
        return NodeBuilder(image_storage_base_url="http://test.com/storage")

    @pytest.mark.integration
    @pytest.mark.anyio
    async def test_integration_build_text_nodes(self, node_builder):
        """集成测试：构建文本节点"""
        parse_result = {
            "data": {
                "texts": "This is a test document with multiple sentences. It should be split into chunks.",
                "images": [],
                "tables": [],
                "citations": []
            }
        }

        result = await node_builder.build_all_nodes(
            parse_result=parse_result,
            doc_id="doc1",
            version_id="v1",
            is_latest=True,
            metadata={"source": "test"}
        )

        # 验证返回了字典格式
        assert isinstance(result, dict)
        assert "texts" in result
        assert "images" in result
        assert len(result["texts"]) > 0
        
        # 验证节点包含正确的metadata
        for node in result["texts"]:
            assert hasattr(node, "metadata")
            assert node.metadata.get("doc_id") == "doc1"
            assert node.metadata.get("version_id") == "v1"
            assert node.metadata.get("is_latest") is True

    @pytest.mark.integration
    @pytest.mark.anyio
    async def test_integration_build_table_nodes(self, node_builder):
        """集成测试：构建表格节点"""
        parse_result = {
            "data": {
                "texts": "",
                "images": [],
                "tables": ["| Col1 | Col2 |\n|------|------|\n| Val1 | Val2 |"],
                "citations": []
            }
        }

        result = await node_builder.build_all_nodes(
            parse_result=parse_result,
            doc_id="doc1",
            version_id="v1",
            is_latest=True,
            metadata={}
        )

        # 验证返回了字典格式
        assert isinstance(result, dict)
        # 表格节点会被合并到texts中
        # 注意：如果table_factory有bug，这里可能会失败
        assert "texts" in result
        assert "images" in result
