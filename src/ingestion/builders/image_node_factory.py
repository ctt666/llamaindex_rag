"""图像节点工厂，负责图像处理、Caption生成和向量化"""

import os
import uuid
from io import BytesIO
from typing import List, Dict, Optional

from PIL import Image

from llama_index.core.schema import ImageDocument, ImageNode, TextNode
import logging
import httpx
from openai import OpenAI
import base64
from llama_index.core.embeddings import BaseEmbedding



logger = logging.getLogger(__name__)


class ImageNodeFactory:
    """图像节点工厂，负责图像处理、Caption生成和向量化"""

    def __init__(
        self,
        storage_base_url: str = "",
        openai_api_key: Optional[str] = None,
        model: str = "qwen-omni-turbo",
        api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1",
        embed_model: BaseEmbedding = None
    ):
        """
        初始化图像节点工厂
        
        Args:
            storage_base_url: 图像存储的基础URL
            openai_api_key: OpenAI API密钥（可选，从环境变量读取）
        """
        self.storage_base_url = storage_base_url
        api_key = openai_api_key or os.getenv("OPENAI_API_KEY")
        self.embed_model = embed_model
        self.mm_llm = OpenAI(
            api_key=api_key,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)

    async def build_nodes(
        self,
        images: List[Dict],
        doc_id: str,
        version_id: str,
        metadata: Dict
    ) -> (List[ImageNode], List[TextNode]):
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
        image_nodes, text_nodes = [], []

        logger.info(f"start building {len(images)} image nodes")
        for img_data in images:
            try:
                image_id = img_data.get("image_id", str(uuid.uuid4()))
                image_url = img_data.get("url")
                # 下载测试（生成临时文件）
                logger.debug(f"Downloading {image_url}...")
                image_bytes = ""
                # 添加User-Agent等请求头，避免403错误
                headers = {
                    "User-Agent": (
                        "llamaindex-rag/1.0 "
                        "(https://github.com/ctt666/llamaindex_rag.git; contact: 18200296619@163.com)"
                    ),
                    "Accept": "image/*,*/*"
                }
                async with httpx.AsyncClient(timeout=30.0) as http_client:
                    response = await http_client.get(image_url, headers=headers)
                    response.raise_for_status()  # 检查HTTP错误状态
                    image_bytes = base64.b64encode(response.content).decode("utf-8")
                    if not image_bytes:
                      continue

                # 推断图片格式，与 DashScope 要求一致：data:image/{format};base64,{base64_image}
                image_format = self._infer_image_format(response, image_url)
                data_url = f"data:image/{image_format};base64,{image_bytes}"

                # 1. 生成Caption（仍用原始 URL）
                caption = await self._generate_caption(
                    image_url=image_url
                )
                logger.info(f"generate caption of image {image_url} : {caption}")
                # 2. 构建ImageNode：image_url 使用 data URL，供 Qwen 直接使用、无需下载
                image_node = ImageNode(
                    image_url=data_url,
                    embedding=self.embed_model.get_image_embedding(image_url),
                    text=caption,  # 用于文本检索
                    metadata={
                        "doc_id": doc_id,
                        "version_id": version_id,
                        "image_id": image_id,
                        "node_type": "image",
                        **metadata
                    }
                )

                # 3.构建TextNode,基于image描述
                text_node = TextNode(

                    text=caption,
                    embedding=self.embed_model.get_text_embedding(caption),
                    metadata={
                        "doc_id": doc_id,
                        "version_id": version_id,
                        "image_id": image_id,
                        "image_url": image_url,
                        "node_type": "text",
                        **metadata
                    }
                )
                text_nodes.append(text_node)
                image_nodes.append(image_node)
            except Exception as e:
                logger.warning(f"Warning: Failed to build image node: {e}")
                continue
        
        logger.info(f"finish building {len(image_nodes)} image nodes")
        return image_nodes, text_nodes

    @staticmethod
    def _infer_image_format(response: "httpx.Response", image_url: str) -> str:
        """从 Response 的 Content-Type 或 URL 后缀推断图片格式，用于 data URL 的 MIME 与 DashScope 要求一致。"""
        content_type = (response.headers.get("content-type") or "").lower()
        if "image/jpeg" in content_type or "image/jpg" in content_type:
            return "jpeg"
        if "image/png" in content_type:
            return "png"
        if "image/webp" in content_type:
            return "webp"
        path = (image_url or "").split("?")[0].lower()
        if path.endswith(".png"):
            return "png"
        if path.endswith(".webp"):
            return "webp"
        if path.endswith((".jpg", ".jpeg")):
            return "jpeg"
        return "jpeg"  # 默认

    async def _generate_caption(
        self,
        image_url: str
    ) -> str:
        """
        生成图像Caption（包含图像描述和文本内容）
        
        Args:
            image_bytes: 图像字节数据
            
        Returns:
            caption文本
        """
        caption = ""
        # 使用多模态LLM生成Caption（包含图像描述和文本内容）
        if self.mm_llm:
            try:
                prompt = "Describe this image in detail, including any text content."
                response = self.mm_llm.chat.completions.create(
                    model="qwen3-vl-32b-thinking",
                    messages=[
                        {
                            "role": "user", 
                            "content": [
                                {
                                    "type": "image_url", 
                                    "image_url": 
                                        {
                                            "url": image_url
                                        }
                                }, 
                                {
                                    "type": "text", 
                                    "text": prompt
                                }
                            ]
                        }
                    ],
                    stream=False,
                )
                caption = response.choices[0].message.content if response and hasattr(response, 'choices') else ""
            except Exception as e:
                logger.warning(f"Warning: Caption generation failed: {e}")
        
        return caption

# async def main():
#     image_node_factory = ImageNodeFactory(openai_api_key="sk-a9b82db264024f37bb5054b48cb799be")
#     caption = await image_node_factory._generate_caption(image_url="https://img.alicdn.com/imgextra/i1/O1CN01gDEY8M1W114Hi3XcN_!!6000000002727-0-tps-1024-406.jpg")
#     print(caption)


# if __name__ == "__main__":
#     import asyncio
#     asyncio.run(main())

