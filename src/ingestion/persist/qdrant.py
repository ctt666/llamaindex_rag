from pydantic import ConfigDict
from qdrant_client import QdrantClient
from qdrant_client.http.models import (
    Distance,
    Modifier,
    SparseIndexParams,
    SparseVectorParams,
    VectorParams,
)
from qdrant_client.qdrant_fastembed import IDF_EMBEDDING_MODELS
from llama_index.vector_stores.qdrant import QdrantVectorStore
from llama_index.core.schema import TextNode, ImageNode
from typing import List, Optional
from llama_index.core.indices import MultiModalVectorStoreIndex
from llama_index.core.embeddings import BaseEmbedding
from persist.base import BaseStore

# 与 QdrantVectorStore(enable_hybrid=True) 默认命名一致
DENSE_VECTOR_NAME = "text-dense"
SPARSE_VECTOR_NAME = "text-sparse-new"
# 用于 hybrid 的 sparse 编码模型，与 QdrantVectorStore.fastembed_sparse_model 一致
FASTEMBED_SPARSE_MODEL = "Qdrant/bm25"


def _get_embed_dim(embed_model: BaseEmbedding) -> int:
    """从 embedding 模型获取向量维度，无法获取时返回 2048（如 qwen3-vl-embedding）。"""
    dim = getattr(embed_model, "_dimension", None) or getattr(embed_model, "dimension", None)
    if dim is not None:
        return int(dim)
    try:
        return int(embed_model.dimension) if hasattr(embed_model, "dimension") else 2048
    except (AttributeError, TypeError):
        return 2048


def _ensure_hybrid_collection(client: QdrantClient, collection_name: str, vector_size: int) -> None:
    """
    若 collection 不存在，则按 hybrid 模式创建，包含 text-dense 与 text-sparse-new，
    与 llama_index QdrantVectorStore(enable_hybrid=True) 的 schema 一致。
    """
    try:
        client.get_collection(collection_name)
        return
    except ValueError:
        pass
    dense_config = VectorParams(size=vector_size, distance=Distance.COSINE)
    sparse_config = SparseVectorParams(
        index=SparseIndexParams(),
        modifier=Modifier.IDF if FASTEMBED_SPARSE_MODEL in IDF_EMBEDDING_MODELS else None,
    )
    client.create_collection(
        collection_name=collection_name,
        vectors_config={DENSE_VECTOR_NAME: dense_config},
        sparse_vectors_config={SPARSE_VECTOR_NAME: sparse_config},
    )


class QdrantStore(BaseStore):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    client: QdrantClient
    text_store: QdrantVectorStore
    image_store: QdrantVectorStore
    embed_model: BaseEmbedding
    image_embed_model: BaseEmbedding

    def __init__(self, client: QdrantClient, text_collection: str, image_collection: str, embed_model: BaseEmbedding, image_embed_model: BaseEmbedding):
        text_dim = _get_embed_dim(embed_model)
        image_dim = _get_embed_dim(image_embed_model)
        _ensure_hybrid_collection(client, text_collection, text_dim)
        _ensure_hybrid_collection(client, image_collection, image_dim)
        text_store = QdrantVectorStore(
            client=client,
            collection_name=text_collection,
            enable_hybrid=True,
            fastembed_sparse_model=FASTEMBED_SPARSE_MODEL,
        )
        image_store = QdrantVectorStore(
            client=client,
            collection_name=image_collection,
            enable_hybrid=True,
            fastembed_sparse_model=FASTEMBED_SPARSE_MODEL,
        )
        super().__init__(
            client=client,
            text_store=text_store,
            image_store=image_store,
            embed_model=embed_model,
            image_embed_model=image_embed_model
        )

    def add_text_nodes(self, nodes: List[TextNode]):
        self.text_store.add(nodes)

    def add_image_nodes(self, nodes: List[ImageNode]):
        self.image_store.add(nodes)

    def get_multi_modal_index(self):
        index = MultiModalVectorStoreIndex.from_vector_store(
            vector_store=self.text_store,
            image_vector_store=self.image_store,
            embed_model=self.embed_model,
            image_embed_model=self.image_embed_model,
            )
        return index

def _print_collection_schema_and_content(
    client: QdrantClient,
    collection_name: str,
    title: str,
    log_file: Optional[str] = None,
    include_vectors: bool = False,
):
    """打印 collection 的表字段（schema）和内容（points 的 payload），可选写入日志文件。
    include_vectors=True 时会在每条记录中输出向量（维度 + 前几维预览，避免刷屏）。
    在代码中获取每条记录的完整向量：scroll(..., with_vectors=True)，然后 rec.vector（list 或 dict[str, list]）。"""
    lines = []
    def out(s: str):
        lines.append(s)
        print(s)

    info = client.get_collection(collection_name)
    out(f"\n{'='*60}\n{title}\n{'='*60}")
    # 表字段：向量配置（即被 embedding 的向量字段）
    out("\n[Schema] 向量配置 (embedding 字段):")
    params = getattr(info.config, "params", None)
    if params is not None:
        vectors_cfg = getattr(params, "vectors", None)
        if vectors_cfg is not None:
            if isinstance(vectors_cfg, dict):
                for name, v in vectors_cfg.items():
                    display_name = name if name else "(默认向量)"
                    size = getattr(v, "size", None)
                    dist = getattr(v, "distance", None)
                    out(f"  向量名: {display_name}, size: {size}, distance: {dist}")
            else:
                size = getattr(vectors_cfg, "size", None)
                dist = getattr(vectors_cfg, "distance", None)
                out(f"  向量名: (默认), size: {size}, distance: {dist}")
        elif hasattr(params, "size"):
            out(f"  size: {params.size}, distance: {getattr(params, 'distance', None)}")
    out(f"  points_count: {info.points_count}")
    # 索引字段：Qdrant payload_schema 中已建索引的 payload 字段
    payload_schema = getattr(info, "payload_schema", None)
    out("\n[Schema] 索引字段 (payload_schema):")
    if payload_schema and len(payload_schema) > 0:
        for key, idx_info in payload_schema.items():
            data_type = getattr(idx_info, "data_type", None)
            out(f"  {key}: data_type={data_type}")
    else:
        out("  (无显式 payload 索引)")
    # 拉取内容并推断 payload 字段（需要向量时 with_vectors=True）
    records, _ = client.scroll(
        collection_name=collection_name,
        limit=100,
        with_payload=True,
        with_vectors=include_vectors,
    )
    payload_keys = set()
    for rec in records:
        if rec.payload:
            payload_keys.update(rec.payload.keys())
    if payload_keys:
        out("\n[Schema] Payload 字段: " + str(sorted(payload_keys)))

    def _vector_preview(vec):
        """向量预览：维度 + 前 3 维，避免刷屏。"""
        if vec is None:
            return "None"
        if isinstance(vec, dict):
            return {k: _vector_preview(v) for k, v in vec.items()}
        if hasattr(vec, "__len__") and len(vec) > 0:
            head = vec[:3] if len(vec) >= 3 else vec
            return f"dim={len(vec)}, head={head}"
        return str(vec)

    out("\n[Content] 记录 (id, payload" + (", vector" if include_vectors else "") + "):")
    for i, rec in enumerate(records[:20]):  # 最多打印 20 条
        line = f"  [{i+1}] id={rec.id} payload={rec.payload}"
        if include_vectors and getattr(rec, "vector", None) is not None:
            line += f" vector={_vector_preview(rec.vector)}"
        out(line)
    if len(records) > 20:
        out(f"  ... 共 {len(records)} 条，仅展示前 20 条")

    if log_file:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    import os
    log_path = os.path.join(os.path.dirname(__file__), "..", "qdrant_collections.log")
    client = QdrantClient(path="/Users/ctt/Desktop/jupyter-test/llamaindex-rag/qdrant_db")
    _print_collection_schema_and_content(
        client, "text_collection", "text_collection 表字段与内容", log_file=log_path
    )
    _print_collection_schema_and_content(
        client, "image_collection", "image_collection 表字段与内容", log_file=log_path
    )


    