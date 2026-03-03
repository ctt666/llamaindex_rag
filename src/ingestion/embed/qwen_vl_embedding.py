import os
from typing import List, Dict, Any, Optional

import dashscope
from llama_index.core.embeddings.multi_modal_base import MultiModalEmbedding
from llama_index.core.schema import ImageType


class QwenVLRemoteEmbedding(MultiModalEmbedding):
    """使用 DashScope 远程调用 qwen3-vl-embedding 的多模态 embedding 封装

    注意：BaseEmbedding 基于 Pydantic，因此不要直接在实例上新增未声明字段，
    这里通过私有属性 `_model` / `_api_key` 存储配置，避免触发 Pydantic 校验错误。
    """

    _model: str
    _api_key: Optional[str]

    def __init__(
        self,
        model: str = "qwen3-vl-embedding",
        api_key: Optional[str] = None,
        dimension: int = 2048,
        **kwargs: Any,
    ) -> None:
        # 只把 BaseEmbedding 需要的参数传给父类
        super().__init__(**kwargs)

        # 使用私有属性保存模型名和 key，绕开 Pydantic 字段校验
        self._model = model

        # 优先使用传入的 api_key，其次读环境变量 DASHSCOPE_API_KEY
        key = api_key or os.getenv("DASHSCOPE_API_KEY")
        if not key:
            raise ValueError("DASHSCOPE_API_KEY 未设置，也未显式传入 api_key")
        self._api_key = key
        dashscope.api_key = key
        self._dimension = dimension

    # -------- 文本部分（BaseEmbedding 抽象方法实现）--------
    def _get_text_embedding(self, text: str) -> List[float]:
        """实现 BaseEmbedding 所需的单文本 embedding 接口"""
        return self._embed_texts([text])[0]

    def _get_query_embedding(self, query: str) -> List[float]:
        """实现 BaseEmbedding 所需的查询 embedding 接口"""
        return self._embed_texts([query])[0]

    async def _aget_query_embedding(self, query: str) -> List[float]:
        """异步查询 embedding，当前直接复用同步实现"""
        return self._get_query_embedding(query)

    def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        # DashScope MultiModalEmbedding 支持批量输入： [{'text': '...'}, ...]
        inputs = [{"text": t} for t in texts]
        resp = dashscope.MultiModalEmbedding.call(
            model=self._model,
            input=inputs,
            dimension = self._dimension,
        )

        # 这里假设返回对象有 status_code / output.embeddings 结构
        # 如有差异，你可以 print(resp) 看一下，然后按实际字段调整下面两行
        if resp.status_code != 200:
            raise RuntimeError(f"Qwen text embedding failed: {getattr(resp, 'message', resp)}")

        embeddings: List[Dict[str, Any]] = resp.output["embeddings"]
        return [item["embedding"] for item in embeddings]

    # -------- 图像部分（路径或 URL）--------
    def _get_image_embedding(self, img_file_path: ImageType) -> List[float]:
        """实现 MultiModalEmbedding 所需的单图片 embedding 接口"""
        return self._embed_images([img_file_path])[0]

    async def _aget_image_embedding(self, img_file_path: ImageType) -> List[float]:
        """异步图片 embedding，当前直接复用同步实现"""
        return self._get_image_embedding(img_file_path)

    def _embed_images(self, image_paths_or_urls: List[ImageType]) -> List[List[float]]:
        # 如果是本地路径，你可以先转成 data URL / 上传 URL；若 DashScope 支持本地文件路径，也可以直接传
        inputs = [{"image": path} for path in image_paths_or_urls]
        resp = dashscope.MultiModalEmbedding.call(
            model=self._model,
            input=inputs,
            dimension = self._dimension,
        )

        if resp.status_code != 200:
            raise RuntimeError(f"Qwen image {image_paths_or_urls[0]} embedding failed: {getattr(resp, 'message', resp)}")

        embeddings: List[Dict[str, Any]] = resp.output["embeddings"]
        return [item["embedding"] for item in embeddings]

if __name__ == "__main__":
    embedding = QwenVLRemoteEmbedding(
        model="qwen3-vl-embedding",
        api_key="sk-9029b745a6df44b983f45da3d178ca13",
        dimension=2048,
    )
    # e1 = embedding.get_text_embedding("Hello, world!")
    e2 = embedding.get_image_embedding("https://llama-platform-file-parsing.s3.amazonaws.com/fb_5tfK3L28vDXplmYHTH7oExTc9nr2/7fa68b68-8559-4b6a-90ee-079615b2983c/page_20_table_1_v2.jpg?AWSAccessKeyId=ASIAXMCG64XTRKTDBZFV&Signature=sn81SRsLZBQ9bTBHLhti6PUU0%2BY%3D&x-amz-security-token=IQoJb3JpZ2luX2VjEDkaCXVzLWVhc3QtMSJIMEYCIQDYFhH%2BqcQoC5lWFk4tqHiWQwcg%2F8fjf%2F7ddUr4pbk8LwIhANdd%2F78SYa4Qw2zX1cyMweCZgEmNxIGPg%2Br6Gvnxt9ZtKokFCAEQABoMNTA2OTU0OTY2NTAzIgxW3JJbhsR3WTWiYFAq5gShEwCUq0uADObwfOBkfjNbOqOQ5XB8xM5c7osfjonWED%2FOeRzSuXfnwQxOIGhJh%2BuY46GnYM25D9%2BZ57enG%2FBeu%2BUsaPVkCOhy%2Fn05Kt49rTKfODQtDPe3LooitwThdnzTg01lWykfsmvhp5bqgUcWa2rdh8u3e0fGOiSNVQGNTFw19lZO81Wm77Ca45sR5OWhnG3jcq8W3o4gYHNlS2manhX2H%2B%2FEu6L4BqF3Qnx3cIa3sPp1vyA9DSdXTEiclDQxC%2BDjKQScgqR8TwCexFru8ClKxXb%2FRCQTFgMWDKvh9w5CpLSMCp0y4VXNcN%2F8qXLuPsQbxxZBWPUIgpe40fTCAVQa6hWcl9OpMGPLcpmhTLn1ieJmoXy3kRn1OXC20blMxrmxY559ccmFv7dQhYiRxBDMKdHe6jRPtLj4W1X8WcKJlbmMuG%2Bo%2BAN6Ja5OMS0CFxgi510SNM48lmyPFKCtudnaEj8etxykZ9WJdGKbi6cKgCPxFMHFpYpdkIsxGHNC9E0aKlqHmjqE02fAhtcvf14YCrMLHN7PneN2f%2Fk9GqjE5eNyN5VYHkKttOmEQTTq7iWAEMJcw5o2jk5t652WVCTaa55sTgLda7m7Pz9udwCjdisAEMQ2Fh5d52Ek908j8n6EFi7o3KkQrVQO4QZLHpzNrHT7NeqF3O4rJU%2Bydi6KLg%2BXnYjS08ul0aV7VCWsiuJjr%2Bvz8IspI%2FGSsYZSmrE%2Fe145K%2B%2F%2FTaW4KjCzpKGLNap7kl5XiiGRdcmh2bf0jaDR%2B0zlGQR2cYMnFuMhWxOvon42kqrERqXohjKcGxO8mV8c1TDQgPnMBjqXAez50iC1i3KYUOyTu2RP6dCMJTMDgIJkhgdGPhVW5sWY4ylDqbPTSWzo0BpZN0GEhrqwHpcJT7U6Bb7Hppj9Pc7f2i55tUXEy9xCTSIReoPt3a6WkPS5CxYZQwFW4VeIkJYyFzLjDNIyEnfdvRY2sYlPF%2BmMFuhSd5lSVTnT5qcCl33gRY8i5j7rZp4RD4cFNg%2BeQ8jOK%2B4%3D&Expires=1771982864")
    # print("len1:", len(e1))
    print("len2:", len(e2))