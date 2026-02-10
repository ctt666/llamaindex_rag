"""图像节点工厂，负责图像处理、Caption生成和向量化"""

import os
import uuid
from io import BytesIO
from typing import List, Dict, Optional

from PIL import Image

from llama_index.core.schema import ImageDocument, ImageNode

# 尝试导入多模态LLM，如果包未安装则设为None
try:
    from llama_index.multi_modal_llms.openai import OpenAIMultiModal
except ImportError:
    # 如果包未安装，OpenAIMultiModal 将为 None，会在 __init__ 中处理
    OpenAIMultiModal = None


class ImageNodeFactory:
    """图像节点工厂，负责图像处理、Caption生成和向量化"""

    def __init__(
        self,
        storage_base_url: str,
        openai_api_key: Optional[str] = None
    ):
        """
        初始化图像节点工厂
        
        Args:
            storage_base_url: 图像存储的基础URL
            openai_api_key: OpenAI API密钥（可选，从环境变量读取）
        """
        self.storage_base_url = storage_base_url
        api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        if api_key and OpenAIMultiModal is not None:
            try:
                self.mm_llm = OpenAIMultiModal(
                    model="gpt-4o",
                    api_key=api_key
                )
            except Exception as e:
                # TODO: 使用logger替代print
                print(f"Warning: OpenAIMultiModal initialization failed: {e}")
                self.mm_llm = None
        else:
            if api_key and OpenAIMultiModal is None:
                print("Warning: llama-index-multi-modal-llms-openai package not installed. Caption generation will be disabled.")
            self.mm_llm = None

    async def build_nodes(
        self,
        images: List[Dict],
        doc_id: str,
        version_id: str,
        metadata: Dict
    ) -> List[ImageNode]:
        """
        构建图像节点
        
        Args:
            images: 图像数据列表
            doc_id: 文档ID
            version_id: 版本ID
            metadata: 额外元数据
            
        Returns:
            图像节点列表
        """
        nodes = []
        
        for img_data in images:
            try:
                image_id = img_data.get("image_id", str(uuid.uuid4()))
                image_bytes = img_data.get("image_bytes")
                
                if not image_bytes:
                    continue
                
                # 1. 上传图像到对象存储
                image_uri = await self._upload_image(
                    image_bytes=image_bytes,
                    doc_id=doc_id,
                    image_id=image_id,
                    image_format=img_data.get("image_format", "png")
                )
                
                # 2. 生成Caption
                caption = await self._generate_caption(
                    image_bytes=image_bytes
                )
                
                # 3. 构建ImageNode
                image_node = ImageNode(
                    image=image_bytes,  # 保留原始图像字节用于向量化
                    image_url=image_uri,
                    text=caption,  # 用于文本检索
                    metadata={
                        "doc_id": doc_id,
                        "version_id": version_id,
                        "image_id": image_id,
                        "image_uri": image_uri,
                        "caption": caption,
                        "page_span": img_data.get("page_span", {}),
                        "bbox": img_data.get("bbox", {}),
                        "node_type": "image",
                        **metadata
                    }
                )
                
                nodes.append(image_node)
            except Exception as e:
                # TODO: 使用logger替代print
                print(f"Warning: Failed to build image node: {e}")
                continue

        return nodes

    async def _upload_image(
        self,
        image_bytes: bytes,
        doc_id: str,
        image_id: str,
        image_format: str
    ) -> str:
        """
        上传图像到对象存储（示例：S3/MinIO）
        
        Args:
            image_bytes: 图像字节数据
            doc_id: 文档ID
            image_id: 图像ID
            image_format: 图像格式
            
        Returns:
            图像访问URL
        """
        # 这里简化示例，实际需要根据存储服务实现
        # 例如使用boto3上传到S3
        filename = f"{doc_id}/{image_id}.{image_format}"
        image_uri = f"{self.storage_base_url}/{filename}"
        
        # TODO: 实际实现上传逻辑
        # import boto3
        # s3_client = boto3.client('s3')
        # s3_client.put_object(
        #     Bucket='your-bucket',
        #     Key=filename,
        #     Body=image_bytes
        # )

        return image_uri

    async def _generate_caption(
        self,
        image_bytes: bytes
    ) -> str:
        """
        生成图像Caption（包含图像描述和文本内容）
        
        Args:
            image_bytes: 图像字节数据
            
        Returns:
            caption文本
        """
        caption = ""
        
        try:
            # 将图像字节转换为PIL Image
            image = Image.open(BytesIO(image_bytes))
            
            # 使用多模态LLM生成Caption（包含图像描述和文本内容）
            if self.mm_llm:
                try:
                    image_doc = ImageDocument(image=image)
                    prompt = "Describe this image in detail, including any text content."
                    response = await self.mm_llm.acomplete(
                        prompt=prompt,
                        image_documents=[image_doc]
                    )
                    caption = response.text if response and hasattr(response, 'text') else ""
                except Exception as e:
                    # TODO: 使用logger替代print
                    print(f"Warning: Caption generation failed: {e}")
            
        except Exception as e:
            # TODO: 使用logger替代print
            print(f"Warning: Image processing failed: {e}")
        
        return caption

