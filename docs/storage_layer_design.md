# 存储层封装模块详细设计方案

## 1. 模块概述

### 1.1 目标
存储层封装模块负责将解析管线生成的节点数据持久化到不同的存储后端，并支持后续的检索操作。支持：
- 文本节点的向量化存储和语义检索
- **图像节点的双重向量存储**：
  - text_embeddings collection：存储caption/ocr_text的文本向量（支持文本检索图像）
  - image_embeddings collection：存储图像的CLIP向量（支持以图搜图）
- 表格节点的向量存储（表格描述向量化，表格数据存储在Node metadata中）
- 引用信息的元数据存储（存储在Node的metadata中，支持被动展示）

### 1.2 输入输出
- **输入**：解析管线生成的Node列表（TextNode、ImageNode、TableNode、ReferenceNode）
- **输出**：入库结果报告、检索结果

### 1.3 技术栈
- **向量数据库**：Milvus
- **图数据库**：Neo4j（可选，用于未来扩展引用关系查询）
- **向量化模型**：
  - 文本：OpenAI text-embedding-3-large（1536维）
  - 图像：CLIP ViT-B/32（512维）或ViT-L/14（768维）
- **数据处理**：pandas、numpy

---

## 2. 架构设计

### 2.1 模块结构

```
src/storage/
├── __init__.py
├── storage_manager.py          # 存储管理器（统一入口）
├── vectorstores/
│   ├── __init__.py
│   ├── text_vector_store.py    # 文本向量存储（包含TextNode和TableNode）
│   └── image_vector_store.py   # 图像向量存储
├── graphstores/
│   ├── __init__.py
│   └── reference_graph.py      # 引用图谱存储（可选，用于未来扩展）
└── embeddings/
    ├── __init__.py
    ├── text_embedder.py        # 文本向量化
    └── image_embedder.py       # 图像向量化
```

### 2.2 核心组件关系

```
StorageManager（统一入口）
    ↓
    ├─→ TextVectorStore → Milvus (text_embeddings collection)
    │   └─→ 存储：TextNode, TableNode.text, ImageNode.caption/ocr_text
    │   └─→ 引用信息存储在TextNode.metadata['citations']中
    └─→ ImageVectorStore → Milvus (image_embeddings collection)
        └─→ 存储：ImageNode图像向量（CLIP）
    
注：引用信息直接存储在Node的metadata中，无需单独的图数据库存储
```

### 2.3 存储架构图

```
┌─────────────────────────────────────────────────────────┐
│                  StorageManager                         │
│              (统一存储入口和路由)                        │
└─────────────────────────────────────────────────────────┘
         │         │         │         │         │
         ▼         ▼         ▼         ▼         ▼
    ┌────────┐ ┌────────┐ ┌────────┐
    │ Text   │ │ Image   │ │ Ref    │
    │ Vector │ │ Vector  │ │ Graph  │
    │ Store  │ │ Store   │ │ Store  │
    └────────┘ └────────┘ └────────┘
         │         │         │         │         │
         ▼         ▼         ▼         ▼         ▼
    ┌────────┐ ┌────────┐
    │ Milvus │ │ Milvus │
    │ text_  │ │ image_ │
    │ embed  │ │ embed  │
    └────────┘ └────────┘
    
注：引用信息存储在Node.metadata中，无需单独的图数据库
```

---

## 3. 详细设计

### 3.1 存储管理器（StorageManager）

#### 3.1.1 功能职责
- 统一接收解析管线输出的Node列表
- 按节点类型路由到对应的存储组件
- 协调批量入库操作
- 提供统一的检索接口
- 管理事务和错误恢复

#### 3.1.2 核心方法

```python
class StorageManager:
    async def store_nodes(
        self,
        nodes: List[BaseNode],
        batch_size: int = 100
    ) -> Dict[str, Any]:
        """批量存储节点"""
        
    async def retrieve_text(
        self,
        query: str,
        top_k: int = 10,
        filters: Optional[Dict] = None
    ) -> List[NodeWithScore]:
        """文本检索"""
        
    async def retrieve_image(
        self,
        query_image: bytes,
        top_k: int = 10,
        filters: Optional[Dict] = None
    ) -> List[NodeWithScore]:
        """图像检索（以图搜图）"""
        
    async def retrieve_table_by_semantic(
        self,
        query: str,
        top_k: int = 10,
        filters: Optional[Dict] = None
    ) -> List[NodeWithScore]:
        """表格语义检索（返回TableNode，包含table_html和table_markdown）"""
        
    async def retrieve_text_with_citations(
        self,
        query: str,
        top_k: int = 10,
        filters: Optional[Dict] = None
    ) -> List[NodeWithScore]:
        """文本检索（包含引用信息，引用信息存储在Node.metadata['citations']中）"""
```

### 3.2 文本向量存储（TextVectorStore）

#### 3.2.1 功能职责
- 将TextNode的文本内容向量化
- **同时存储ImageNode的文本向量**：ImageNode的caption和ocr_text也会向量化存储到此collection
- 存储到Milvus的text_embeddings collection
- 支持相似度检索和元数据过滤
- 通过node_type字段区分：'text'、'table'、'image'

#### 3.2.2 Milvus Collection配置

```python
collection_config = {
    "collection_name": "text_embeddings",
    "dimension": 1536,  # OpenAI text-embedding-3-large
    "metric_type": "COSINE",
    "index_type": "HNSW",
    "index_params": {
        "M": 16,
        "efConstruction": 200
    },
    "schema": {
        "fields": [
            {"name": "id", "type": "VARCHAR", "is_primary": True},
            {"name": "vector", "type": "FLOAT_VECTOR", "dim": 1536},
            {"name": "text", "type": "VARCHAR"},
            {"name": "doc_id", "type": "VARCHAR"},
            {"name": "version_id", "type": "VARCHAR"},
            {"name": "is_latest", "type": "BOOL"},
            {"name": "page_number", "type": "INT64"},
            {"name": "chunk_index", "type": "INT64"},
            {"name": "node_type", "type": "VARCHAR"},  # "text" | "table" | "image"
            {"name": "image_id", "type": "VARCHAR"},  # ImageNode专用字段
            # ... 其他元数据字段
        ]
    }
}
```

#### 3.2.3 关键实现

**入库流程**：
1. 接收TextNode和ImageNode列表（ImageNode需要提取caption/ocr_text）
2. 批量向量化（使用TextEmbedder）
3. 构建Milvus数据格式
   - TextNode：node_type='text'
   - ImageNode：node_type='image'，包含image_id字段
4. 批量插入Milvus
5. 返回入库结果

**检索流程**：
1. 将查询文本向量化
2. 构建metadata filter（如is_latest=True，可选的node_type过滤）
3. 调用Milvus向量检索
4. 返回NodeWithScore列表
   - 如果node_type='image'，返回ImageNode（包含image_uri）
   - 如果node_type='text'，返回TextNode（**包含metadata['citations']引用信息**）
   - 如果node_type='table'，返回TableNode（包含table_html/table_markdown）

### 3.3 图像向量存储（ImageVectorStore）

#### 3.3.1 功能职责
- 将ImageNode的图像内容向量化（CLIP模型）
- **双重存储策略**：ImageNode会在两个collection中都存储记录
  - **text_embeddings collection**：存储caption/ocr_text的文本向量（用于文本检索图像）
  - **image_embeddings collection**：存储图像的CLIP向量（用于以图搜图）
- 通过相同的image_id关联两条记录，确保数据一致性

#### 3.3.2 Milvus Collection配置

```python
collection_config = {
    "collection_name": "image_embeddings",
    "dimension": 512,  # CLIP ViT-B/32 (或768 for ViT-L/14)
    "metric_type": "COSINE",
    "index_type": "HNSW",
    "index_params": {
        "M": 16,
        "efConstruction": 200
    },
    "schema": {
        "fields": [
            {"name": "id", "type": "VARCHAR", "is_primary": True},
            {"name": "vector", "type": "FLOAT_VECTOR", "dim": 512},
            {"name": "image_id", "type": "VARCHAR"},
            {"name": "image_uri", "type": "VARCHAR"},
            {"name": "caption", "type": "VARCHAR"},
            {"name": "ocr_text", "type": "VARCHAR"},
            {"name": "doc_id", "type": "VARCHAR"},
            {"name": "version_id", "type": "VARCHAR"},
            {"name": "page_span", "type": "JSON"},
            {"name": "node_type", "type": "VARCHAR"},  # "image"
            # ... 其他元数据字段
        ]
    }
}
```

#### 3.3.2 双重存储实现

**ImageNode的双重存储策略**：

1. **text_embeddings collection存储**：
   - 向量来源：ImageNode的caption和ocr_text文本
   - 向量化模型：OpenAI text-embedding-3-large（1536维）
   - 目的：支持"用文本检索图像"（如"折线图展示2024年销售趋势的图片"）
   - 元数据：node_type='image', image_id, doc_id, caption, ocr_text等
   - 优势：与TextNode共用检索通路，文本查询也能召回相关图像

2. **image_embeddings collection存储**：
   - 向量来源：ImageNode的原始图像字节
   - 向量化模型：CLIP ViT-B/32（512维）或ViT-L/14（768维）
   - 目的：支持"以图搜图"和图像相似度检索
   - 元数据：image_id, image_uri, doc_id, page_span等
   - 优势：支持图像到图像的语义检索

3. **数据关联**：
   - 两个collection中使用相同的image_id作为关联键
   - 检索到任一侧结果后，可通过image_id关联获取完整的ImageNode信息

#### 3.3.3 关键实现

**入库流程**：
1. 接收ImageNode列表
2. **文本向量化**：提取caption和ocr_text，使用TextEmbedder向量化
3. **图像向量化**：使用ImageEmbedder（CLIP模型）向量化原始图像
4. **构建Milvus数据格式**：
   - text_embeddings：文本向量 + 元数据（node_type='image'）
   - image_embeddings：图像向量 + 元数据
5. **批量插入两个collection**
6. 返回入库结果

**检索流程**：

**文本检索图像**：
1. 将查询文本向量化（使用TextEmbedder）
2. 在text_embeddings collection中检索，filter: node_type='image'
3. 返回ImageNode列表（包含image_uri）

**图像检索图像（以图搜图）**：
1. 将查询图像向量化（使用ImageEmbedder）
2. 在image_embeddings collection中检索
3. 返回ImageNode列表（包含image_uri和相似度分数）

**注意**：
- 图像向量化是耗时操作，建议批量处理、异步执行
- 支持缓存机制（相同图像不重复向量化）
- 两个collection的入库操作需要保证原子性（要么都成功，要么都失败）

### 3.4 表格向量存储（TableVectorStore）

#### 3.4.1 功能职责
- 将TableNode的文本描述向量化
- 存储到Milvus的text_embeddings collection（与文本共用，通过node_type='table'区分）
- 支持表格的语义检索
- **表格数据存储在TableNode的metadata中**（table_html、table_markdown、table_dataframe），无需额外的结构化存储

#### 3.4.2 存储设计

**向量存储**：
- TableNode.text（表格描述：行数、列名、前几行示例）→ Milvus text_embeddings collection
- node_type='table'，用于区分表格节点

**表格数据存储**：
- **table_html**：存储在TableNode.metadata中，用于前端HTML渲染
- **table_markdown**：存储在TableNode.metadata中，用于Markdown展示
- **table_dataframe**：JSON格式存储在TableNode.metadata中（可选，用于简单的数据访问）

**优势**：
- ✅ **简单**：无需维护MySQL，减少复杂度
- ✅ **高效**：表格数据直接存储在Node中，检索后即可使用
- ✅ **灵活**：支持HTML/Markdown多种展示格式
- ✅ **满足需求**：对于"找到表格并展示"的场景完全够用

#### 3.4.3 关键实现

**入库流程**：
1. 接收TableNode列表
2. 提取text字段（表格描述文本）
3. 批量向量化（使用TextEmbedder，与文本共用模型）
4. 构建Milvus数据格式，设置node_type='table'
5. **确保TableNode的metadata包含**：
   - table_html：表格的HTML格式
   - table_markdown：表格的Markdown格式
   - table_dataframe：表格的JSON格式（可选）
6. 批量插入Milvus（text_embeddings collection）
7. 返回入库结果

**检索流程**：
1. 将查询文本向量化
2. 构建metadata filter：node_type='table'
3. 调用Milvus向量检索
4. 返回TableNode列表（**包含完整的表格数据**）
5. 前端可以直接使用table_html或table_markdown展示表格

### 3.5 引用信息存储（Reference Storage）

#### 3.5.1 功能职责
- **引用信息存储在TextNode的metadata中**，无需单独的图数据库
- 支持被动展示引用信息（方案A）
- 检索时直接返回引用信息，前端展示

#### 3.5.2 存储设计

**存储位置**：
- 引用信息存储在`TextNode.metadata['citations']`中
- 格式：`List[Dict]`，每个Dict包含引用信息

**引用信息结构**：
```python
{
    "citations": [
        {
            "citation_key": "[1]",
            "title": "论文标题",
            "authors": ["Author1", "Author2"],
            "year": 2024,
            "doi": "10.xxxx/...",
            "url": "https://...",
            "in_knowledge_base": False  # 是否在知识库中
        },
        ...
    ]
}
```

**优势**：
- ✅ **简单**：无需维护图数据库，减少复杂度
- ✅ **高效**：引用信息直接存储在Node中，检索后即可使用
- ✅ **满足需求**：对于"被动展示引用信息"的场景完全够用
- ✅ **可扩展**：未来如需引用关系查询，可以从metadata构建图数据库

#### 3.5.3 关键实现

**入库流程**：
1. 在解析阶段，引用提取器从文本中提取引用信息
2. 将引用信息添加到对应TextNode的metadata中
3. TextNode正常入库Milvus（引用信息作为metadata的一部分）
4. 无需额外的存储操作

**检索流程**：
1. 正常进行向量检索
2. 返回的NodeWithScore中包含完整的metadata
3. 前端从`node.metadata.get('citations', [])`获取引用信息
4. 前端展示引用列表（标题、作者、DOI等）

**使用示例**：
```python
# 检索文本
results = await storage_manager.retrieve_text(query="...", top_k=10)

# 获取引用信息
for node in results:
    citations = node.node.metadata.get('citations', [])
    if citations:
        print(f"该片段引用了 {len(citations)} 篇文献")
        for citation in citations:
            print(f"  - {citation.get('title', 'N/A')} ({citation.get('year', 'N/A')})")
```

#### 3.5.4 未来扩展（可选）

如果未来需要引用关系查询（如"哪些文档引用了某篇论文"），可以：
1. 从所有Node的metadata中提取引用信息
2. 构建引用关系图（doc_id → citation_key）
3. 存储到图数据库（Neo4j或KnowledgeGraphIndex）
4. 实现引用关系查询功能

**当前阶段**：暂不实现图数据库存储，保持设计简单。

---

## 4. 向量化模块设计

### 4.1 文本向量化（TextEmbedder）

#### 4.1.1 功能职责
- 使用OpenAI text-embedding-3-large模型
- 支持批量向量化
- 实现缓存机制（避免重复向量化）

#### 4.1.2 关键实现

```python
class TextEmbedder:
    def __init__(self, api_key: str, model: str = "text-embedding-3-large"):
        self.embed_model = OpenAIEmbedding(
            api_key=api_key,
            model=model
        )
        self.cache = {}  # 文本 -> 向量缓存
    
    async def embed_batch(
        self,
        texts: List[str],
        use_cache: bool = True
    ) -> List[List[float]]:
        """批量向量化"""
        # 1. 检查缓存
        # 2. 批量调用API
        # 3. 更新缓存
        # 4. 返回向量列表
```

### 4.2 图像向量化（ImageEmbedder）

#### 4.2.1 功能职责
- 使用CLIP模型（ViT-B/32或ViT-L/14）
- 支持批量向量化
- 图像预处理（resize、归一化）

#### 4.2.2 关键实现

```python
class ImageEmbedder:
    def __init__(self, model_name: str = "ViT-B-32"):
        self.model, self.preprocess, self.tokenizer = open_clip.create_model_and_transforms(
            model_name=model_name,
            pretrained="openai"
        )
        self.cache = {}  # 图像hash -> 向量缓存
    
    async def embed_batch(
        self,
        images: List[bytes],
        use_cache: bool = True
    ) -> List[List[float]]:
        """批量向量化"""
        # 1. 图像预处理
        # 2. 批量向量化
        # 3. 更新缓存
        # 4. 返回向量列表
```

---

## 5. 数据流转设计

### 5.1 入库流程

```mermaid
graph TD
    A[解析管线输出Node列表] --> B[StorageManager接收]
    B --> C[按node_type分类]
    C --> D[TextNode 包含metadata.citations]
    C --> E[ImageNode]
    C --> F[TableNode 包含metadata.table_html]
    
    D --> H[TextEmbedder向量化]
    H --> I[TextVectorStore入库Milvus text_embeddings]
    # 引用信息存储在TextNode.metadata['citations']中，随Node一起入库
    
    E --> J1[TextEmbedder向量化caption/ocr]
    E --> J2[ImageEmbedder向量化图像]
    J1 --> K1[TextVectorStore入库Milvus text_embeddings node_type='image']
    J2 --> K2[ImageVectorStore入库Milvus image_embeddings]
    
    F --> L[提取text字段]
    L --> N[TextEmbedder向量化]
    N --> P[TableVectorStore入库Milvus text_embeddings]
    # 表格数据（table_html/table_markdown）存储在TableNode.metadata中
    
    I --> R[返回入库结果]
    K1 --> R
    K2 --> R
    P --> R
```

### 5.2 检索流程

```mermaid
graph TD
    A[用户查询] --> B[StorageManager路由]
    B --> C{查询类型}
    
    C -->|文本查询| D[TextVectorStore检索 text_embeddings]
    C -->|图像查询| E[ImageVectorStore检索 image_embeddings]
    C -->|表格语义查询| F[TableVectorStore检索 text_embeddings]
    
    D --> I[向量检索Milvus text_embeddings]
    E --> J[向量检索Milvus image_embeddings]
    F --> K[向量检索Milvus text_embeddings filter:node_type='table']
    
    I --> N[返回NodeWithScore]
    J --> N1[返回ImageNode 以图搜图结果]
    K --> N2[返回TableNode 包含table_html/table_markdown]
    
    N --> N3[提取metadata.citations 引用信息]
    N1 --> N
    N2 --> N
    N3 --> N4[返回结果 包含引用信息]
```

---

## 6. 版本管理策略

### 6.1 策略选择：方案C（存储所有版本，标记is_latest）

**实现方式**：
- 所有版本的节点都存储到Milvus
- 通过metadata字段`is_latest`标记最新版本
- 检索时默认只查询`is_latest=True`的节点
- 支持显式查询历史版本

**优势**：
- 保留历史数据，支持版本回溯
- 检索效率高（通过metadata filter）
- 支持版本对比分析

**检索示例**：
```python
# 默认只查最新版本
results = await storage_manager.retrieve_text(
    query="...",
    filters={"is_latest": True}
)

# 查询特定版本
results = await storage_manager.retrieve_text(
    query="...",
    filters={"version_id": "v1.0"}
)
```

### 6.2 数据清理策略（可选）

如果需要控制存储容量，可以实现：
- 定期清理旧版本数据（保留最近N个版本）
- 数据归档（将旧版本数据迁移到冷存储）

---

## 7. 关键实现细节

### 7.1 批量处理优化

**向量化批量处理**：
- 文本向量化：OpenAI API支持批量，建议batch_size=100
- 图像向量化：CLIP模型本地推理，建议batch_size=32

**Milvus批量插入**：
- 建议batch_size=1000，提高插入效率
- 使用异步插入，不阻塞主流程

### 7.2 错误处理和重试

**策略**：
- 向量化失败：记录失败节点，继续处理其他节点
- Milvus连接失败：实现重试机制（最多3次，指数退避）
- 部分失败：返回成功和失败的节点列表，支持重试

### 7.3 数据一致性

**事务性**：
- 同一文档的所有节点要么全部入库成功，要么全部失败
- 使用事务或补偿机制保证一致性

**幂等性**：
- 支持重复入库（通过node_id去重）
- 相同节点多次入库只保留一份

### 7.4 性能优化

**缓存机制**：
- 文本向量缓存：相同文本不重复向量化
- 图像向量缓存：相同图像不重复向量化（通过图像hash）

**异步处理**：
- 向量化操作异步执行
- Milvus插入异步执行
- 支持并发处理多个文档

---

## 8. 配置说明

### 8.1 环境变量

```bash
# Milvus配置
MILVUS_URI=http://localhost:19530
MILVUS_USER=root
MILVUS_PASSWORD=Milvus

# OpenAI配置（文本向量化）
OPENAI_API_KEY=your_openai_api_key

# CLIP模型配置（图像向量化）
CLIP_MODEL_NAME=ViT-B-32  # 或 ViT-L/14

# 图数据库配置（可选，用于未来扩展引用关系查询）
# NEO4J_URI=bolt://localhost:7687
# NEO4J_USER=neo4j
# NEO4J_PASSWORD=password
```

### 8.2 配置文件示例

```yaml
# config/storage.yaml
storage:
  milvus:
    uri: ${MILVUS_URI}
    user: ${MILVUS_USER}
    password: ${MILVUS_PASSWORD}
    collections:
      text_embeddings:
        dimension: 1536
        index_type: HNSW
      image_embeddings:
        dimension: 512
        index_type: HNSW
  
  embeddings:
    text:
      model: text-embedding-3-large
      batch_size: 100
      use_cache: true
    image:
      model: ViT-B-32
      batch_size: 32
      use_cache: true
  
  # 引用信息存储在Node.metadata中，无需单独的图数据库配置
  # reference_graph:
  #   backend: knowledge_graph_index  # 未来扩展时使用
```

---

## 9. 使用示例

### 9.1 存储节点

```python
from src.storage import StorageManager

storage_manager = StorageManager(
    milvus_uri="http://localhost:19530",
    openai_api_key="your_key"
)

# 从解析管线获取节点
nodes = result["nodes"]

# 批量存储
store_result = await storage_manager.store_nodes(nodes)
print(f"存储成功: {store_result['success_count']} 个节点")
```

### 9.2 文本检索

```python
# 语义检索
results = await storage_manager.retrieve_text(
    query="什么是机器学习？",
    top_k=10,
    filters={"is_latest": True}
)

for node in results:
    print(f"相似度: {node.score}")
    print(f"内容: {node.node.text}")
```

### 9.3 图像检索

```python
# 以图搜图
with open("query_image.png", "rb") as f:
    query_image = f.read()

results = await storage_manager.retrieve_image(
    query_image=query_image,
    top_k=5
)

for node in results:
    print(f"图像URL: {node.node.image_url}")
    print(f"相似度: {node.score}")
```

### 9.4 表格检索

```python
# 语义检索表格
results = await storage_manager.retrieve_table_by_semantic(
    query="包含销售数据的表格",
    top_k=5
)

# 返回的TableNode包含完整的表格数据
for node in results:
    print(f"表格ID: {node.node.metadata['table_id']}")
    print(f"相似度: {node.score}")
    
    # 直接使用table_html或table_markdown展示
    table_html = node.node.metadata.get('table_html', '')
    table_markdown = node.node.metadata.get('table_markdown', '')
    
    # 如果需要DataFrame，可以从table_dataframe JSON解析
    if 'table_dataframe' in node.node.metadata:
        import json
        import pandas as pd
        df = pd.read_json(node.node.metadata['table_dataframe'], orient='records')
        print(df)
```

### 9.5 引用信息获取

```python
# 文本检索（自动包含引用信息）
results = await storage_manager.retrieve_text(
    query="机器学习的最新研究",
    top_k=10
)

# 获取引用信息（存储在Node的metadata中）
for node in results:
    print(f"内容: {node.node.text[:100]}...")
    print(f"相似度: {node.score}")
    
    # 获取引用信息
    citations = node.node.metadata.get('citations', [])
    if citations:
        print(f"该片段引用了 {len(citations)} 篇文献：")
        for citation in citations:
            print(f"  [{citation.get('citation_key', 'N/A')}] "
                  f"{citation.get('title', 'N/A')} "
                  f"({citation.get('year', 'N/A')})")
            if citation.get('doi'):
                print(f"    DOI: {citation['doi']}")
            if citation.get('url'):
                print(f"    URL: {citation['url']}")
```

---

## 10. 测试要点

### 10.1 单元测试

- **TextVectorStore**: 测试向量化、入库、检索（包括TextNode和TableNode），验证metadata中引用信息完整性
- **ImageVectorStore**: 测试图像向量化、入库、检索
- **TableVectorStore**: 测试表格向量化、入库、检索，验证metadata中表格数据完整性

### 10.2 集成测试

- **端到端流程**: 解析 → 存储 → 检索
- **批量处理**: 测试大批量节点的存储性能
- **版本管理**: 测试多版本数据的存储和检索
- **错误恢复**: 测试部分失败时的恢复机制

### 10.3 性能测试

- **向量化性能**: 测试批量向量化的吞吐量
- **Milvus性能**: 测试插入和检索的延迟
- **并发性能**: 测试并发存储和检索的性能

---

## 11. 注意事项

1. **Milvus连接管理**: 实现连接池，避免频繁创建连接
2. **向量化成本**: OpenAI API调用会产生费用，需要监控使用量
3. **存储容量**: 
   - 大规模数据需要考虑Milvus的分片策略
   - TableNode的metadata中存储表格数据（HTML/Markdown），注意单个Node的大小限制
4. **数据备份**: 定期备份Milvus数据（引用信息存储在Node.metadata中，随Milvus一起备份）
5. **版本清理**: 根据业务需求实现旧版本数据的清理策略
6. **表格数据大小**: 如果表格非常大，考虑只存储HTML/Markdown，不存储完整的DataFrame JSON

---

## 12. 后续优化方向

1. **分布式存储**: 支持Milvus集群模式
2. **缓存层**: 添加Redis缓存层，缓存热点数据
3. **数据归档**: 实现冷热数据分离
4. **监控告警**: 添加存储性能监控和告警
5. **数据迁移**: 支持数据在不同存储后端之间的迁移


