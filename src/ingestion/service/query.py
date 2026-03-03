from llama_index.core.indices.vector_store import VectorStoreIndex
from llama_index.core.query_engine import BaseQueryEngine
from llama_index.core.indices import MultiModalVectorStoreIndex
from llama_index.core.settings import Settings
from llama_index.llms.openai_like import OpenAILike

from persist.qdrant import QdrantStore
from qdrant_client import QdrantClient
from embed.qwen_vl_embedding import QwenVLRemoteEmbedding
from llm.base import BaseLLM


class QueryService():
    index: VectorStoreIndex
    llm: BaseLLM
    query_engine: BaseQueryEngine

    def __init__(self, index: VectorStoreIndex, llm: BaseLLM, retrieve_top_k: int = 6, keyword_and_semantic_alpha: float = 0.5, enable_reranking: bool = True, **kwargs):
        # MultiModalVectorStoreIndex.as_query_engine 要求 llm 为 LlamaIndex 的 BaseLLM/MultiModalLLM，用适配器包装
        Settings.llm = llm
        self.llm = llm
        self.index = index
        self.query_engine = index.as_query_engine(
            similarity_top_k=retrieve_top_k,
            image_similarity_top_k=retrieve_top_k,
            alpha=keyword_and_semantic_alpha,  # balance between semantic and keyword
            enable_reranking=enable_reranking,
            rerank_top_n=retrieve_top_k,
            **kwargs
        )

    def query(self, query_str: str, **kwargs):
        """委托给 query_engine.query。"""
        return self.query_engine.query(query_str)

    def retrieve(self, query_str: str, **kwargs):
        """委托给 query_engine.retrieve。"""
        return self.query_engine.retrieve(query_str)


if __name__ == "__main__":
    vector_store=QdrantStore(
        client=QdrantClient(path="/Users/ctt/Desktop/jupyter-test/llamaindex-rag/qdrant_db"), 
        text_collection="text_collection", 
        image_collection="image_collection", 
        embed_model=QwenVLRemoteEmbedding(model="qwen3-vl-embedding", api_key="sk-a9b82db264024f37bb5054b48cb799be"), 
        image_embed_model=QwenVLRemoteEmbedding(model="qwen3-vl-embedding", api_key="sk-a9b82db264024f37bb5054b48cb799be")
    )
    index = MultiModalVectorStoreIndex.from_vector_store(
        vector_store=vector_store.text_store,
        image_vector_store=vector_store.image_store,
        embed_model=vector_store.embed_model,
        image_embed_model=vector_store.image_embed_model,
    )
    llm = OpenAILike(
            model="qwen3-vl-plus-2025-12-19",
            api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
            api_key="sk-a9b82db264024f37bb5054b48cb799be",
            is_chat_model=True,
            is_function_calling_model=True
          )
    query_service = QueryService(index, llm)
    response = query_service.query("What is GraphRAG?")
    print("=== LLM 回答 ===")
    print(response)

    print("\n=== 检索到的节点（source_nodes）===")
    for i, sn in enumerate(response.source_nodes, 1):
        print(f"\n[候选 {i}] score={sn.score}")
        node = getattr(sn, "node", None) or sn
        if hasattr(node, "get_content"):
            print(node.get_content())
        elif hasattr(node, "text"):
            print(node.text)