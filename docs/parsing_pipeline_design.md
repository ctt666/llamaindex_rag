# 解析管线模块详细设计方案

## 1. 模块概述

### 1.1 目标
解析管线模块负责将PDF文档解析为结构化的节点数据，支持：
- 多版本文档的文本分块与元数据管理
- 图像提取、OCR识别和Caption生成
- 跨页表格的识别与合并
- 引用链接的提取与结构化

### 1.2 输入输出
- **输入**：PDF文件路径（本地或对象存储URL）、文档元数据（doc_id、version_id等）
- **输出**：标准化的Node列表（TextNode、ImageNode、TableNode、ReferenceNode），包含完整元数据

### 1.3 技术栈
- **解析引擎**：LlamaParse（主要）、Unstructured（备选）
- **图像处理**：pdf2image、Pillow、pytesseract
- **多模态模型**：OpenAI GPT-4o（Caption生成）、CLIP（图像向量化）
- **数据处理**：pandas、orjson
- **异步处理**：asyncio、httpx

---

## 2. 架构设计

### 2.1 模块结构

```
src/ingestion/
├── __init__.py
├── pipeline.py              # 主流程编排
├── parsers/
│   ├── __init__.py
│   ├── llama_parse_client.py    # LlamaParse封装
│   ├── fallback_parser.py        # 备选解析器
│   └── reference_extractor.py    # 引用提取器（提取引用信息，不创建独立节点）
├── builders/
│   ├── __init__.py
│   ├── node_builder.py          # 节点构建器主类
│   ├── text_node_factory.py     # 文本节点工厂（集成引用提取）
│   ├── image_node_factory.py    # 图像节点工厂
│   └── table_node_factory.py    # 表格节点工厂
├── metadata/
│   ├── __init__.py
│   ├── enricher.py              # 元数据增强器
│   └── schema.py                # 元数据Schema定义
└── utils/
    ├── __init__.py
    ├── logger.py                # 结构化日志
    └── version_manager.py       # 版本管理工具
```

### 2.2 核心组件关系

```
DocumentFetcher
    ↓
LlamaParseClient / FallbackParser
    ↓
NodeBuilder (Text/Image/Table Factories)
    └─→ TextNodeFactory集成ReferenceExtractor
    ↓
MetadataEnricher
    ↓
IngestionPipeline (任务编排)
    ↓
输出队列 (向量化/存储任务)
```

---

## 3. 详细流程设计

### 3.1 整体流程概述

解析管线模块采用**管道式架构**，将PDF文档解析过程分解为多个独立的处理阶段，每个阶段负责特定的数据处理任务。整个流程从文档输入开始，经过解析、节点构建、元数据增强等步骤，最终输出标准化的节点数据供下游系统使用。

#### 3.1.1 流程阶段说明

**阶段1：文档准备与版本管理**
- 接收PDF文件路径和文档元数据（doc_id、version_id等）
- 检查文档版本，判断是否为最新版本
- 更新版本管理记录，标记最新版本标识

**阶段2：文档解析**
- 调用LlamaParse API进行PDF解析（主要路径）
- 如果LlamaParse失败，启用Fallback解析器（备选路径）
- 解析结果包含：页面文本、表格、图像、引用链接等结构化数据

**阶段3：节点构建（并行处理）**
- **文本节点构建**：对页面文本进行语义分块，生成TextNode
- **图像节点构建**：提取图像、生成Caption、执行OCR、上传到对象存储，生成ImageNode
- **表格节点构建**：识别表格、合并跨页表格、转换为DataFrame，生成TableNode
- **引用节点构建**：提取引用链接、DOI/URL，生成ReferenceNode

**阶段4：元数据增强**
- 为所有节点添加统一的元数据字段（doc_hash、created_at、source_path等）
- 验证元数据Schema，确保数据完整性
- 补充业务相关的元数据标签

**阶段5：输出与报告生成**
- 生成IngestionReport，包含处理统计信息
- 输出标准化的Node列表
- 记录结构化日志，便于问题追踪

#### 3.1.2 流程图

```mermaid
graph TD
    A[开始: 接收PDF文档] --> B[版本检查与标记]
    B --> C{是否为最新版本?}
    C -->|是| D[标记is_latest=True]
    C -->|否| E[标记is_latest=False]
    D --> F[调用LlamaParse API]
    E --> F
    F --> G{解析成功?}
    G -->|否| H{启用Fallback?}
    G -->|是| I[标准化解析结果]
    H -->|是| J[使用Fallback解析器]
    H -->|否| K[抛出异常]
    J --> I
    I --> L[并行构建节点]
    L --> M[构建文本节点]
    L --> N[构建图像节点]
    L --> O[构建表格节点]
    L --> P[构建引用节点]
    M --> Q[合并所有节点]
    N --> Q
    O --> Q
    P --> Q
    Q --> R[元数据增强]
    R --> S[Schema验证]
    S --> T[生成处理报告]
    T --> U[输出Node列表]
    U --> V[记录日志]
    V --> W[结束]
    K --> X[错误处理]
    X --> V
```

#### 3.1.3 数据流转说明

**输入数据格式**：
```python
{
    "pdf_path": "/path/to/document.pdf",
    "doc_id": "doc_001",
    "version_id": "v1.0",
    "metadata": {
        "category": "research_paper",
        "author": "John Doe"
    }
}
```

**LlamaParse解析结果格式**：
```python
{
    "success": True,
    "data": {
        "pages": [
            {
                "page_number": 1,
                "paragraphs": [{"text": "...", "bbox": {...}}],
                "sections": [...]
            }
        ],
        "tables": [
            {
                "table_id": "table_001",
                "page_span": {"start": 2, "end": 3},
                "html": "<table>...</table>"
            }
        ],
        "images": [
            {
                "image_id": "img_001",
                "page_span": {"start": 1, "end": 1},
                "image_bytes": b"...",
                "caption": "..."
            }
        ],
        "references": [...]
    }
}
```

**输出Node格式**：
```python
[
    TextNode(
        text="...",
        metadata={
            "doc_id": "doc_001",
            "version_id": "v1.0",
            "is_latest": True,
            "page_number": 1,
            "node_type": "text",
            ...
        }
    ),
    ImageNode(
        image=image_bytes,
        image_url="https://storage.com/images/doc_001/img_001.png",
        text="caption text",
        metadata={...}
    ),
    ...
]
```

#### 3.1.4 关键设计决策

1. **异步并发处理**：节点构建阶段采用并行处理，提高处理效率
2. **容错机制**：LlamaParse失败时自动切换到Fallback解析器，保证流程连续性
3. **版本管理**：在解析前进行版本检查，确保版本标识正确
4. **元数据标准化**：通过Schema验证确保所有节点元数据格式统一
5. **可扩展性**：各阶段独立，便于后续添加新的节点类型或处理逻辑

#### 3.1.5 异常处理流程

```mermaid
graph TD
    A[处理开始] --> B{版本检查失败?}
    B -->|是| C[记录错误日志]
    B -->|否| D{解析失败?}
    D -->|是| E{启用Fallback?}
    E -->|是| F[使用Fallback解析]
    E -->|否| G[返回失败报告]
    F --> H{Fallback成功?}
    H -->|否| G
    H -->|是| I[继续处理]
    D -->|否| I
    I --> J{节点构建失败?}
    J -->|是| K[记录失败节点]
    J -->|否| L{元数据验证失败?}
    L -->|是| M[跳过无效节点]
    L -->|否| N[成功完成]
    K --> O[生成部分成功报告]
    M --> O
    C --> P[返回失败报告]
    G --> P
    O --> Q[输出可用节点]
    N --> Q
    P --> R[结束]
    Q --> R
```

### 3.2 主流程代码实现（IngestionPipeline）

```python
# src/ingestion/pipeline.py

from typing import List, Dict, Optional
from pathlib import Path
from llama_index.core import Document, NodeWithScore
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.node_parser import SemanticSplitterNodeParser
import asyncio
from .parsers.llama_parse_client import LlamaParseClient
from .builders.node_builder import NodeBuilder
from .metadata.enricher import MetadataEnricher
from .utils.logger import IngestionLogger
from .utils.version_manager import VersionManager


class IngestionPipeline:
    """解析管线主流程编排器"""
    
    def __init__(
        self,
        llama_parse_api_key: str,
        milvus_uri: str,
        image_storage_base_url: str,
        max_workers: int = 4,
        enable_fallback: bool = True
    ):
        self.llama_parse_client = LlamaParseClient(api_key=llama_parse_api_key)
        self.node_builder = NodeBuilder(
            image_storage_base_url=image_storage_base_url
        )
        self.metadata_enricher = MetadataEnricher()
        self.version_manager = VersionManager()
        self.logger = IngestionLogger()
        self.max_workers = max_workers
        self.enable_fallback = enable_fallback
    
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
            
            # 2. 调用LlamaParse解析
            parse_result = await self.llama_parse_client.parse_pdf(
                pdf_path=pdf_path,
                doc_id=doc_id,
                version_id=version_id
            )
            
            if not parse_result.get("success"):
                if self.enable_fallback:
                    self.logger.warn(
                        f"LlamaParse failed for {doc_id}, using fallback parser"
                    )
                    parse_result = await self._fallback_parse(pdf_path, doc_id, version_id)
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
            self.logger.error(f"Ingestion failed: {doc_id}", exc_info=e)
            return {
                "nodes": [],
                "report": {
                    "doc_id": doc_id,
                    "version_id": version_id,
                    "status": "failed",
                    "error": str(e)
                }
            }
    
    async def _fallback_parse(self, pdf_path: str, doc_id: str, version_id: str):
        """备选解析流程"""
        from .parsers.fallback_parser import FallbackParser
        fallback = FallbackParser()
        return await fallback.parse(pdf_path, doc_id, version_id)
    
    async def process_batch(
        self,
        documents: List[Dict[str, any]]
    ) -> List[Dict]:
        """批量处理文档"""
        semaphore = asyncio.Semaphore(self.max_workers)
        
        async def process_with_limit(doc_info):
            async with semaphore:
                return await self.process_document(**doc_info)
        
        tasks = [process_with_limit(doc) for doc in documents]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        return results
```

### 3.3 LlamaParse客户端封装

#### 3.3.1 解析流程说明

LlamaParse客户端负责与LlamaParse API交互，将PDF文档解析为结构化数据。流程如下：

1. **初始化解析器**：配置API密钥、解析参数（结果类型、语言、是否提取图像/表格等）
2. **调用API解析**：使用`SimpleDirectoryReader`加载PDF文件，通过LlamaParse解析器提取内容
3. **提取解析结果**：从返回的Document对象中提取`llama_parse_json`字段
4. **标准化结果**：将LlamaParse的JSON格式转换为统一的内部格式
   - 提取页面文本（paragraphs、sections）
   - 提取表格信息（table_id、page_span、HTML内容）
   - 提取图像信息（image_id、page_span、图像字节、caption）
   - 提取引用信息（需要结合文本解析）

**关键特性**：
- 支持JSON和Markdown两种输出格式
- 自动提取表格和图像
- 支持OCR识别
- 处理跨页表格和图像

**错误处理**：
- API调用失败时返回错误信息
- 支持重试机制（在调用层实现）
- 解析结果为空时标记为失败

#### 3.3.2 代码实现

```python
# src/ingestion/parsers/llama_parse_client.py

import os
from typing import Dict, Optional, List
from llama_parse import LlamaParse
from llama_index.core import SimpleDirectoryReader
import asyncio
from pathlib import Path
import orjson


class LlamaParseClient:
    """LlamaParse API客户端封装"""
    
    def __init__(
        self,
        api_key: str,
        result_type: str = "json",
        num_workers: int = 4,
        language: str = "zh",
        parsing_instruction: Optional[str] = None
    ):
        self.parser = LlamaParse(
            api_key=api_key,
            result_type=result_type,
            num_workers=num_workers,
            language=language,
            parsing_instruction=parsing_instruction,
            use_extractors=True,  # 启用表格和图像提取
            table_extraction_format="html",  # 表格格式
            extract_images=True,  # 提取图像
            ocr=True  # 启用OCR
        )
        self.api_key = api_key
    
    async def parse_pdf(
        self,
        pdf_path: str,
        doc_id: str,
        version_id: str
    ) -> Dict:
        """
        解析PDF文件
        
        Returns:
            {
                "success": bool,
                "data": {
                    "pages": [...],
                    "tables": [...],
                    "images": [...],
                    "references": [...]
                },
                "error": Optional[str]
            }
        """
        try:
            # 使用SimpleDirectoryReader加载PDF
            documents = SimpleDirectoryReader(
                input_files=[pdf_path],
                file_extractor={".pdf": self.parser}
            ).load_data()
            
            if not documents:
                return {
                    "success": False,
                    "error": "No documents extracted"
                }
            
            # 提取LlamaParse的JSON结果
            parsed_json = documents[0].extra_info.get("llama_parse_json", {})
            
            # 标准化解析结果结构
            standardized_result = {
                "success": True,
                "data": {
                    "pages": self._extract_pages(parsed_json),
                    "tables": self._extract_tables(parsed_json),
                    "images": self._extract_images(parsed_json),
                    "references": self._extract_references(parsed_json),
                    "metadata": {
                        "doc_id": doc_id,
                        "version_id": version_id,
                        "total_pages": parsed_json.get("total_pages", 0),
                        "source_path": pdf_path
                    }
                }
            }
            
            return standardized_result
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def _extract_pages(self, parsed_json: Dict) -> List[Dict]:
        """提取页面文本内容"""
        pages = []
        for page_data in parsed_json.get("pages", []):
            page_num = page_data.get("page", {}).get("page_number", 0)
            paragraphs = []
            
            for para in page_data.get("paragraphs", []):
                paragraphs.append({
                    "text": para.get("text", ""),
                    "bbox": para.get("bbox", {}),
                    "style": para.get("style", {})
                })
            
            pages.append({
                "page_number": page_num,
                "paragraphs": paragraphs,
                "sections": page_data.get("sections", [])
            })
        
        return pages
    
    def _extract_tables(self, parsed_json: Dict) -> List[Dict]:
        """提取表格信息（包含跨页表格）"""
        tables = []
        for table_data in parsed_json.get("tables", []):
            table_id = table_data.get("id", "")
            page_span = table_data.get("page_span", {})
            
            tables.append({
                "table_id": table_id,
                "page_span": {
                    "start": page_span.get("start", 0),
                    "end": page_span.get("end", 0)
                },
                "html": table_data.get("html", ""),
                "markdown": table_data.get("markdown", ""),
                "bbox": table_data.get("bbox", {})
            })
        
        return tables
    
    def _extract_images(self, parsed_json: Dict) -> List[Dict]:
        """提取图像信息"""
        images = []
        for img_data in parsed_json.get("images", []):
            image_id = img_data.get("id", "")
            page_span = img_data.get("page_span", {})
            
            images.append({
                "image_id": image_id,
                "page_span": {
                    "start": page_span.get("start", 0),
                    "end": page_span.get("end", 0)
                },
                "caption": img_data.get("caption", ""),
                "bbox": img_data.get("bbox", {}),
                "image_bytes": img_data.get("image_bytes"),  # 原始图像字节
                "image_format": img_data.get("format", "png")
            })
        
        return images
    
    def _extract_references(self, parsed_json: Dict) -> List[Dict]:
        """提取引用信息"""
        references = []
        # LlamaParse可能不直接提供引用提取，需要结合文本解析
        # 这里先返回空列表，后续由ReferenceExtractor处理
        return references
```

### 3.4 节点构建器

#### 3.4.1 节点构建流程说明

节点构建器采用**工厂模式**，将解析结果转换为不同类型的节点。整个构建过程采用**并行处理**策略，提高处理效率。

**构建流程**：

1. **接收解析结果**：从LlamaParse或Fallback解析器获取标准化的解析数据
2. **并行构建节点**：同时启动四个工厂进行节点构建
   - **TextNodeFactory**：处理文本内容
   - **ImageNodeFactory**：处理图像内容
   - **TableNodeFactory**：处理表格内容
   - **ReferenceNodeFactory**：处理引用内容
3. **合并节点列表**：将各工厂生成的节点合并为统一列表
4. **返回节点集合**：返回包含所有类型节点的列表

**并行处理优势**：
- 图像Caption生成和OCR是耗时操作，并行处理可显著提升性能
- 表格解析和引用提取相对独立，可同时进行
- 文本分块虽然快速，但并行处理可充分利用多核CPU

**节点类型说明**：

| 节点类型 | 工厂类 | 主要处理内容 | 输出字段 |
|---------|--------|------------|---------|
| TextNode | TextNodeFactory | 文本语义分块 | text, metadata(page_number, chunk_index) |
| ImageNode | ImageNodeFactory | 图像提取、Caption、OCR | image, image_url, text(caption), metadata(image_id, image_uri) |
| TableNode | TableNodeFactory | 表格解析、跨页合并 | text(表格描述), metadata(table_id, table_html, table_dataframe) |
| ReferenceNode | ReferenceNodeFactory | 引用提取 | text, metadata(citation_key, doi, url) |

#### 3.4.2 代码实现

```python
# src/ingestion/builders/node_builder.py

from typing import List, Dict, Optional
from llama_index.core.schema import BaseNode, TextNode, ImageNode
from .text_node_factory import TextNodeFactory
from .image_node_factory import ImageNodeFactory
from .table_node_factory import TableNodeFactory
from .reference_node_factory import ReferenceNodeFactory
import asyncio


class NodeBuilder:
    """节点构建器主类，协调各类型节点的构建"""
    
    def __init__(self, image_storage_base_url: str):
        self.text_factory = TextNodeFactory()
        self.image_factory = ImageNodeFactory(
            storage_base_url=image_storage_base_url
        )
        self.table_factory = TableNodeFactory()
        # 注意：不再需要ReferenceNodeFactory，引用信息由TextNodeFactory提取并存储到metadata中
    
    async def build_all_nodes(
        self,
        parse_result: Dict,
        doc_id: str,
        version_id: str,
        is_latest: bool,
        metadata: Dict
    ) -> List[BaseNode]:
        """构建所有类型的节点"""
        nodes = []
        data = parse_result.get("data", {})
        
        # 并行构建各类节点
        # 注意：引用信息由TextNodeFactory在构建TextNode时自动提取并添加到metadata中
        text_nodes, image_nodes, table_nodes = await asyncio.gather(
            self.text_factory.build_nodes(
                pages=data.get("pages", []),
                doc_id=doc_id,
                version_id=version_id,
                is_latest=is_latest,
                metadata=metadata
            ),
            self.image_factory.build_nodes(
                images=data.get("images", []),
                doc_id=doc_id,
                version_id=version_id,
                metadata=metadata
            ),
            self.table_factory.build_nodes(
                tables=data.get("tables", []),
                doc_id=doc_id,
                version_id=version_id,
                metadata=metadata
            )
        )
        
        nodes.extend(text_nodes)
        nodes.extend(image_nodes)
        nodes.extend(table_nodes)
        # 引用信息已包含在TextNode.metadata['citations']中，无需单独处理
        
        return nodes
```

### 3.5 文本节点工厂

#### 3.5.1 文本节点构建流程

文本节点工厂负责将PDF中的文本内容进行智能分块，生成适合向量检索的文本节点。

**处理流程**：

1. **页面文本合并**：遍历所有页面，提取段落文本，保留页面编号和位置信息（bbox）
2. **按页面分组**：将文本按页面分组，便于后续分块时保留页面上下文
3. **语义分块**：使用`SemanticSplitterNodeParser`对每页文本进行语义分块
   - 基于语义相似度阈值（默认0.7）进行分块
   - 保持语义连贯性，避免在句子中间切分
   - 支持重叠窗口（chunk_overlap），确保上下文连续性
4. **节点构建**：为每个文本块创建TextNode，包含：
   - 文本内容
   - 元数据（doc_id、version_id、page_number、chunk_index等）

**分块策略说明**：

- **语义分块**：基于文本的语义相似度进行分块，比固定长度分块更智能
- **页面边界**：在页面边界处重置上下文，避免跨页分块
- **重叠处理**：相邻块之间有重叠，确保检索时能获取完整上下文

**优势**：
- 保持语义完整性，提高检索准确性
- 保留页面信息，便于追溯原文位置
- 支持多版本文档的版本标识

#### 3.5.2 代码实现

```python
# src/ingestion/builders/text_node_factory.py

from typing import List, Dict, Optional
from llama_index.core.schema import TextNode
from llama_index.core.node_parser import SemanticSplitterNodeParser
from llama_index.embeddings.openai import OpenAIEmbedding
import os


class TextNodeFactory:
    """文本节点工厂，负责文本分块和节点构建"""
    
    def __init__(
        self,
        chunk_size: int = 1024,
        chunk_overlap: int = 200,
        semantic_similarity_threshold: float = 0.7
    ):
        # 使用语义分块器
        self.splitter = SemanticSplitterNodeParser(
            buffer_size=1,
            sentence_splitter=None,
            embed_model=OpenAIEmbedding(
                api_key=os.getenv("OPENAI_API_KEY")
            ),
            similarity_threshold=semantic_similarity_threshold
        )
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
    
    async def build_nodes(
        self,
        pages: List[Dict],
        doc_id: str,
        version_id: str,
        is_latest: bool,
        metadata: Dict
    ) -> List[TextNode]:
        """构建文本节点"""
        nodes = []
        
        # 合并所有页面的文本
        full_text_parts = []
        for page in pages:
            page_num = page.get("page_number", 0)
            for para in page.get("paragraphs", []):
                text = para.get("text", "").strip()
                if text:
                    full_text_parts.append({
                        "text": text,
                        "page_number": page_num,
                        "bbox": para.get("bbox", {}),
                        "style": para.get("style", {})
                    })
        
        # 按页面分组，然后进行语义分块
        current_page_nodes = []
        current_page = None
        
        for part in full_text_parts:
            page_num = part["page_number"]
            
            # 如果换页，先处理当前页的节点
            if current_page is not None and page_num != current_page:
                nodes.extend(await self._chunk_page_text(
                    current_page_nodes,
                    current_page,
                    doc_id,
                    version_id,
                    is_latest,
                    metadata
                ))
                current_page_nodes = []
            
            current_page = page_num
            current_page_nodes.append(part)
        
        # 处理最后一页
        if current_page_nodes:
            nodes.extend(await self._chunk_page_text(
                current_page_nodes,
                current_page,
                doc_id,
                version_id,
                is_latest,
                metadata
            ))
        
        return nodes
    
    async def _chunk_page_text(
        self,
        text_parts: List[Dict],
        page_number: int,
        doc_id: str,
        version_id: str,
        is_latest: bool,
        metadata: Dict
    ) -> List[TextNode]:
        """对单页文本进行分块"""
        # 合并文本
        combined_text = "\n".join([p["text"] for p in text_parts])
        
        # 创建临时Document进行分块
        from llama_index.core import Document
        temp_doc = Document(
            text=combined_text,
            metadata={
                "page_number": page_number,
                "doc_id": doc_id,
                "version_id": version_id
            }
        )
        
        # 语义分块
        chunk_nodes = self.splitter.get_nodes_from_documents([temp_doc])
        
        # 转换为TextNode并添加完整元数据
        text_nodes = []
        for i, node in enumerate(chunk_nodes):
            text_node = TextNode(
                text=node.text,
                metadata={
                    **node.metadata,
                    "doc_id": doc_id,
                    "version_id": version_id,
                    "is_latest": is_latest,
                    "page_number": page_number,
                    "chunk_index": i,
                    "node_type": "text",
                    **metadata
                }
            )
            text_nodes.append(text_node)
        
        return text_nodes
```

### 3.6 图像节点工厂

#### 3.6.1 图像节点构建流程

图像节点工厂负责处理PDF中的图像内容，包括图像提取、Caption生成、OCR识别和存储上传。

**处理流程**：

```mermaid
graph TD
    A[接收图像数据] --> B[生成唯一image_id]
    B --> C[上传图像到对象存储]
    C --> D[获取图像访问URL]
    D --> E[调用多模态LLM生成Caption]
    E --> F[执行OCR提取文本]
    F --> G[合并Caption和OCR文本]
    G --> H[构建ImageNode]
    H --> I[返回节点]
    
    E -->|失败| J[仅使用OCR文本]
    F -->|失败| K[仅使用Caption]
    J --> G
    K --> G
```

**详细步骤说明**：

1. **图像提取**：从LlamaParse解析结果中获取图像字节数据
2. **生成唯一标识**：为每张图像生成唯一的`image_id`（UUID格式）
3. **上传到对象存储**：
   - 将图像字节上传到S3/MinIO等对象存储
   - 生成稳定的访问URL（`image_uri`）
   - 存储路径格式：`{doc_id}/{image_id}.{format}`
4. **生成Caption**：
   - 使用OpenAI GPT-4o多模态模型
   - 输入图像和提示词："Describe this image in detail, including any text content."
   - 获取图像的详细描述文本
5. **OCR文本提取**：
   - 使用OCR引擎（pytesseract或Azure OCR）提取图像中的文本
   - 特别适用于包含文字的图像（如截图、图表标注等）
6. **构建ImageNode**：
   - 保留原始图像字节（用于后续向量化）
   - 设置`image_url`为对象存储URL
   - 设置`text`字段为Caption或OCR文本（用于文本检索）
   - 添加完整元数据（image_id、image_uri、page_span、bbox等）

**容错处理**：
- Caption生成失败时，仅使用OCR文本
- OCR失败时，仅使用Caption
- 两者都失败时，使用空文本（但保留图像用于以图搜图）

**关键特性**：
- 支持多种图像格式（PNG、JPEG等）
- 图像存储与向量库分离，降低存储成本
- 同时支持文本检索（Caption/OCR）和图像检索（向量化）
- 保留原始图像字节，便于后续CLIP向量化

#### 3.6.2 代码实现

```python
# src/ingestion/builders/image_node_factory.py

from typing import List, Dict, Optional
from llama_index.core.schema import ImageNode
from llama_index.multi_modal_llms.openai import OpenAIMultiModal
from llama_index.core import ImageDocument
import os
import base64
from io import BytesIO
from PIL import Image
import uuid
import httpx
from pathlib import Path


class ImageNodeFactory:
    """图像节点工厂，负责图像处理、Caption生成和向量化"""
    
    def __init__(
        self,
        storage_base_url: str,
        openai_api_key: Optional[str] = None
    ):
        self.storage_base_url = storage_base_url
        self.mm_llm = OpenAIMultiModal(
            model="gpt-4o",
            api_key=openai_api_key or os.getenv("OPENAI_API_KEY")
        )
    
    async def build_nodes(
        self,
        images: List[Dict],
        doc_id: str,
        version_id: str,
        metadata: Dict
    ) -> List[ImageNode]:
        """构建图像节点"""
        nodes = []
        
        for img_data in images:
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
            
            # 2. 生成Caption和OCR文本
            caption, ocr_text = await self._generate_caption_and_ocr(
                image_bytes=image_bytes
            )
            
            # 3. 构建ImageNode
            image_node = ImageNode(
                image=image_bytes,  # 保留原始图像字节用于向量化
                image_url=image_uri,
                text=caption or ocr_text or "",  # 用于文本检索
                metadata={
                    "doc_id": doc_id,
                    "version_id": version_id,
                    "image_id": image_id,
                    "image_uri": image_uri,
                    "caption": caption,
                    "ocr_text": ocr_text,
                    "page_span": img_data.get("page_span", {}),
                    "bbox": img_data.get("bbox", {}),
                    "node_type": "image",
                    **metadata
                }
            )
            
            nodes.append(image_node)
        
        return nodes
    
    async def _upload_image(
        self,
        image_bytes: bytes,
        doc_id: str,
        image_id: str,
        image_format: str
    ) -> str:
        """上传图像到对象存储（示例：S3/MinIO）"""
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
    
    async def _generate_caption_and_ocr(
        self,
        image_bytes: bytes
    ) -> tuple[str, str]:
        """生成图像Caption和OCR文本"""
        try:
            # 将图像字节转换为PIL Image
            image = Image.open(BytesIO(image_bytes))
            
            # 使用多模态LLM生成Caption
            image_doc = ImageDocument(image=image)
            prompt = "Describe this image in detail, including any text content."
            response = await self.mm_llm.acomplete(
                prompt=prompt,
                image_documents=[image_doc]
            )
            caption = response.text if response else ""
            
            # OCR文本提取（如果Caption中包含文本，可以进一步优化）
            # 这里简化处理，实际可以使用pytesseract或Azure OCR
            ocr_text = ""  # TODO: 实现OCR逻辑
            
            return caption, ocr_text
            
        except Exception as e:
            # 失败时返回空值
            return "", ""
```

### 3.7 表格节点工厂

#### 3.7.1 表格节点构建流程

表格节点工厂负责处理PDF中的表格内容，特别是跨页表格的识别与合并。

**处理流程**：

```mermaid
graph TD
    A[接收表格数据] --> B[按table_id分组]
    B --> C{是否为跨页表格?}
    C -->|是| D[合并跨页表格HTML]
    C -->|否| E[使用单页表格HTML]
    D --> F[按页码排序表格片段]
    E --> G[解析HTML为DataFrame]
    F --> H[合并HTML内容]
    H --> G
    G --> I[生成表格文本描述]
    I --> J[构建TableNode]
    J --> K[返回节点]
    
    G -->|解析失败| L[保留原始HTML]
    L --> J
```

**详细步骤说明**：

1. **表格分组**：根据`table_id`对表格进行分组，识别跨页表格
2. **跨页表格合并**：
   - 按`page_span`的起始页码对表格片段排序
   - 合并所有片段的HTML内容
   - 更新合并后的页码范围（start到end）
3. **HTML解析**：
   - 使用BeautifulSoup解析HTML表格
   - 使用pandas的`read_html`转换为DataFrame
   - 保留表格的结构化数据
4. **生成文本描述**：
   - 提取表格的行数、列数、列名
   - 包含前几行数据作为示例
   - 用于向量检索时的语义匹配
5. **构建TableNode**：
   - 文本字段：表格的文本描述
   - 元数据包含：
     - `table_id`：表格唯一标识
     - `table_html`：原始HTML（用于渲染）
     - `table_markdown`：Markdown格式（用于显示）
     - `table_dataframe`：JSON序列化的DataFrame（用于结构化查询）
     - `page_span`：页码范围
     - `row_count`、`col_count`：行列统计

**跨页表格处理策略**：

- **识别方法**：通过`table_id`和`page_span`判断是否为同一表格的不同片段
- **合并规则**：按页码顺序合并，保持表格的连续性
- **容错处理**：HTML解析失败时，保留原始HTML，标记为失败但继续处理

**优势**：
- 支持跨页表格的完整处理
- 同时支持语义检索（文本描述）和结构化查询（DataFrame）
- 保留多种格式（HTML、Markdown、DataFrame），满足不同使用场景

#### 3.7.2 代码实现

```python
# src/ingestion/builders/table_node_factory.py

from typing import List, Dict, Optional
from llama_index.core.schema import TextNode
import pandas as pd
from bs4 import BeautifulSoup
import uuid


class TableNodeFactory:
    """表格节点工厂，负责表格解析和跨页合并"""
    
    def __init__(self):
        pass
    
    async def build_nodes(
        self,
        tables: List[Dict],
        doc_id: str,
        version_id: str,
        metadata: Dict
    ) -> List[TextNode]:
        """构建表格节点（跨页表格会自动合并）"""
        nodes = []
        
        # 按table_id分组，处理跨页表格
        tables_by_id = {}
        for table_data in tables:
            table_id = table_data.get("table_id", str(uuid.uuid4()))
            if table_id not in tables_by_id:
                tables_by_id[table_id] = []
            tables_by_id[table_id].append(table_data)
        
        # 对每个表格（可能跨页）构建节点
        for table_id, table_parts in tables_by_id.items():
            # 合并跨页表格
            merged_table = self._merge_cross_page_table(table_parts)
            
            # 转换为DataFrame
            df = self._html_to_dataframe(merged_table.get("html", ""))
            
            # 构建表格节点
            table_node = TextNode(
                text=self._dataframe_to_text(df),
                metadata={
                    "doc_id": doc_id,
                    "version_id": version_id,
                    "table_id": table_id,
                    "table_html": merged_table.get("html", ""),
                    "table_markdown": merged_table.get("markdown", ""),
                    "table_dataframe": df.to_json(orient="records"),  # 序列化DataFrame
                    "page_span": merged_table.get("page_span", {}),
                    "row_count": len(df),
                    "col_count": len(df.columns),
                    "node_type": "table",
                    **metadata
                }
            )
            
            nodes.append(table_node)
        
        return nodes
    
    def _merge_cross_page_table(self, table_parts: List[Dict]) -> Dict:
        """合并跨页表格"""
        if len(table_parts) == 1:
            return table_parts[0]
        
        # 按页码排序
        sorted_parts = sorted(
            table_parts,
            key=lambda x: x.get("page_span", {}).get("start", 0)
        )
        
        # 合并HTML内容
        merged_html = ""
        for part in sorted_parts:
            html = part.get("html", "")
            if html:
                merged_html += html
        
        # 计算合并后的页码范围
        page_span = {
            "start": sorted_parts[0].get("page_span", {}).get("start", 0),
            "end": sorted_parts[-1].get("page_span", {}).get("end", 0)
        }
        
        return {
            "html": merged_html,
            "markdown": sorted_parts[0].get("markdown", ""),
            "page_span": page_span
        }
    
    def _html_to_dataframe(self, html: str) -> pd.DataFrame:
        """将HTML表格转换为DataFrame"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            table = soup.find("table")
            if table:
                df = pd.read_html(str(table))[0]
                return df
            return pd.DataFrame()
        except Exception:
            return pd.DataFrame()
    
    def _dataframe_to_text(self, df: pd.DataFrame) -> str:
        """将DataFrame转换为文本描述（用于向量检索）"""
        if df.empty:
            return ""
        
        # 生成表格的文本描述
        text_parts = [
            f"表格包含 {len(df)} 行，{len(df.columns)} 列。",
            f"列名：{', '.join(df.columns.tolist())}。"
        ]
        
        # 添加前几行数据作为示例
        if len(df) > 0:
            text_parts.append("\n前几行数据：")
            text_parts.append(df.head(3).to_string())
        
        return "\n".join(text_parts)
```

### 3.8 引用提取器（ReferenceExtractor）

#### 3.8.1 引用提取流程

引用提取器负责从PDF文档中提取引用链接信息，并将引用信息存储到TextNode的metadata中，而不是创建独立的ReferenceNode。

**设计变更**：
- **不再创建独立的ReferenceNode**：引用信息直接存储在TextNode.metadata['citations']中
- **简化存储**：无需单独的图数据库存储，引用信息随TextNode一起入库Milvus
- **被动展示**：检索时直接从Node.metadata中获取引用信息，前端展示

**处理流程**：

```mermaid
graph TD
    A[接收页面文本] --> B[遍历所有段落]
    B --> C[使用正则表达式匹配引用格式]
    C --> D{找到引用标记?}
    D -->|是| E[提取citation_key]
    D -->|否| F[继续下一个段落]
    E --> G[在引用后文本中查找DOI/URL]
    G --> H[提取作者、年份等信息]
    H --> I[构建引用对象]
    I --> J[添加到引用列表]
    J --> F
    F --> K{还有段落?}
    K -->|是| B
    K -->|否| L[去重引用]
    L --> M[返回引用信息列表]
    M --> N[存储到TextNode.metadata.citations]
```

**详细步骤说明**：

1. **文本遍历**：遍历所有页面的段落文本
2. **引用格式匹配**：使用正则表达式匹配多种引用格式
   - `[1]`, `[2]` 格式（数字引用）
   - `(Author, 2024)` 格式（作者-年份）
   - `[Author et al. 2024]` 格式（作者等-年份）
3. **提取引用信息**：
   - 提取`citation_key`（引用标记）
   - 在引用标记后的文本中查找DOI（格式：`10.xxxx/...`）
   - 查找URL（格式：`http://...`或`https://...`）
   - 尝试提取作者、年份、标题等信息
4. **去重处理**：根据`citation_key`去重，避免重复提取
5. **返回引用信息列表**：
   - 返回`List[Dict]`格式的引用信息
   - 由TextNodeFactory将引用信息添加到TextNode.metadata['citations']中

**引用格式支持**：

| 格式类型 | 正则表达式 | 示例 |
|---------|-----------|------|
| 数字引用 | `\[(\d+)\]` | [1], [2], [10] |
| 作者-年份 | `\(([A-Za-z]+,\s*\d{4})\)` | (Smith, 2024) |
| 作者等-年份 | `\[([A-Za-z]+\s+et\s+al\.\s+\d{4})\]` | [Smith et al. 2024] |

**引用信息结构**：
```python
{
    "citation_key": "[1]",
    "title": "论文标题",
    "authors": ["Author1", "Author2"],
    "year": 2024,
    "doi": "10.xxxx/...",
    "url": "https://...",
    "in_knowledge_base": False  # 是否在知识库中（可选）
}
```

**与TextNodeFactory的集成**：
- TextNodeFactory在构建TextNode时，调用ReferenceExtractor提取引用信息
- 将提取的引用信息添加到TextNode.metadata['citations']中
- TextNode正常入库Milvus，引用信息作为metadata的一部分

**优势**：
- ✅ **简单**：无需创建独立的ReferenceNode，减少节点数量
- ✅ **高效**：引用信息直接存储在Node中，检索后即可使用
- ✅ **满足需求**：对于"被动展示引用信息"的场景完全够用
- ✅ **可扩展**：未来如需引用关系查询，可以从metadata构建图数据库

**注意事项**：
- 引用格式因文档类型而异，需要根据实际文档调整正则表达式
- DOI和URL提取可能存在误匹配，需要验证有效性
- 引用信息提取的准确性依赖于文档格式的规范性
- 如果文档中引用很多，注意metadata的大小限制

#### 3.8.2 代码实现

```python
# src/ingestion/parsers/reference_extractor.py

from typing import List, Dict, Optional
import re


class ReferenceExtractor:
    """引用提取器，负责从文本中提取引用信息"""
    
    def __init__(self):
        # 引用格式的正则表达式（可根据实际文档格式调整）
        self.citation_patterns = [
            r'\[(\d+)\]',  # [1], [2] 格式
            r'\(([A-Za-z]+,\s*\d{4})\)',  # (Author, 2024) 格式
            r'\[([A-Za-z]+\s+et\s+al\.\s+\d{4})\]',  # [Author et al. 2024] 格式
        ]
        
        # DOI/URL模式
        self.doi_pattern = re.compile(r'10\.\d{4,}/[^\s\)]+')
        self.url_pattern = re.compile(r'https?://[^\s\)]+')
    
    def extract_from_pages(
        self,
        pages: List[Dict]
    ) -> List[Dict]:
        """
        从页面列表中提取所有引用信息
        
        Args:
            pages: 页面数据列表
            
        Returns:
            引用信息列表（已去重）
        """
        all_references = []
        
        # 遍历所有页面和段落
        for page in pages:
            for para in page.get("paragraphs", []):
                text = para.get("text", "")
                if text:
                    references = self.extract_from_text(text)
                    all_references.extend(references)
        
        # 去重处理
        seen_citations = set()
        unique_references = []
        for ref in all_references:
            citation_key = ref.get("citation_key")
            if citation_key and citation_key not in seen_citations:
                seen_citations.add(citation_key)
                unique_references.append(ref)
        
        return unique_references
    
    def extract_from_text(self, text: str) -> List[Dict]:
        """
        从文本中提取引用信息
        
        Args:
            text: 文本内容
            
        Returns:
            引用信息列表
        """
        references = []
        
        # 查找引用标记
        for pattern in self.citation_patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                citation_key = match.group(1)
                
                # 在引用后查找DOI和URL（查找后续500个字符）
                search_start = match.end()
                search_end = min(search_start + 500, len(text))
                search_text = text[search_start:search_end]
                
                doi_match = self.doi_pattern.search(search_text)
                url_match = self.url_pattern.search(search_text)
                
                # 尝试提取作者和年份
                authors = []
                year = None
                title = None
                
                # 从citation_key中提取信息
                if re.match(r'^\d+$', citation_key):
                    # 数字引用，尝试从后续文本提取
                    pass
                elif ',' in citation_key:
                    # 可能是作者-年份格式
                    parts = citation_key.split(',')
                    if len(parts) >= 2:
                        authors = [parts[0].strip()]
                        year_match = re.search(r'\d{4}', parts[1])
                        if year_match:
                            year = year_match.group(0)
                
                references.append({
                    "citation_key": citation_key,
                    "doi": doi_match.group(0) if doi_match else None,
                    "url": url_match.group(0) if url_match else None,
                    "authors": authors,
                    "year": year,
                    "title": title
                })
        
        return references
```

**在TextNodeFactory中的集成使用**：

```python
# src/ingestion/builders/text_node_factory.py 中的修改

from ..parsers.reference_extractor import ReferenceExtractor

class TextNodeFactory:
    def __init__(
        self,
        chunk_size: int = 1024,
        chunk_overlap: int = 200,
        semantic_similarity_threshold: float = 0.7
    ):
        # ... 原有初始化代码 ...
        self.reference_extractor = ReferenceExtractor()
    
    async def build_nodes(
        self,
        pages: List[Dict],
        doc_id: str,
        version_id: str,
        is_latest: bool,
        metadata: Dict
    ) -> List[TextNode]:
        """构建文本节点，包含引用信息"""
        # 1. 提取文档级别的引用信息
        all_citations = self.reference_extractor.extract_from_pages(pages)
        
        # 2. 构建文本节点（原有逻辑）
        nodes = []
        # ... 文本分块逻辑 ...
        
        # 3. 为每个节点添加引用信息到metadata
        for node in nodes:
            # 将引用信息添加到metadata中
            node.metadata['citations'] = all_citations
        
        return nodes
```

### 3.8 元数据增强器

```python
# src/ingestion/metadata/enricher.py

from typing import List, Dict
from llama_index.core.schema import BaseNode
from .schema import MetadataSchema
import hashlib


class MetadataEnricher:
    """元数据增强器，补充统一的元数据字段"""
    
    def __init__(self):
        self.schema = MetadataSchema()
    
    async def enrich_batch(
        self,
        nodes: List[BaseNode],
        doc_id: str,
        version_id: str
    ) -> List[BaseNode]:
        """批量增强节点元数据"""
        enriched_nodes = []
        
        for node in nodes:
            # 添加通用元数据
            node.metadata.update({
                "doc_hash": self._compute_doc_hash(doc_id, version_id),
                "created_at": self._get_timestamp(),
                "source_path": node.metadata.get("source_path", ""),
            })
            
            # 验证元数据Schema
            validated_metadata = self.schema.validate(node.metadata)
            node.metadata = validated_metadata
            
            enriched_nodes.append(node)
        
        return enriched_nodes
    
    def _compute_doc_hash(self, doc_id: str, version_id: str) -> str:
        """计算文档哈希"""
        content = f"{doc_id}:{version_id}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    def _get_timestamp(self) -> str:
        """获取时间戳"""
        from datetime import datetime
        return datetime.utcnow().isoformat()
```

### 3.9 元数据Schema定义

```python
# src/ingestion/metadata/schema.py

from typing import Dict, Optional, List, Any
from pydantic import BaseModel, Field, validator


class MetadataSchema:
    """元数据Schema定义和验证"""
    
    REQUIRED_FIELDS = {
        "doc_id": str,
        "version_id": str,
        "node_type": str
    }
    
    OPTIONAL_FIELDS = {
        "is_latest": bool,
        "page_number": int,
        "page_range": dict,
        "chunk_index": int,
        "image_id": str,
        "image_uri": str,
        "table_id": str,
        "citation_key": str,
        "bbox": dict,
        "section_path": list,
        "doc_hash": str,
        "created_at": str,
        "source_path": str
    }
    
    def validate(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """验证并清理元数据"""
        validated = {}
        
        # 验证必需字段
        for field, field_type in self.REQUIRED_FIELDS.items():
            if field not in metadata:
                raise ValueError(f"Missing required field: {field}")
            if not isinstance(metadata[field], field_type):
                raise ValueError(f"Invalid type for {field}: expected {field_type}")
            validated[field] = metadata[field]
        
        # 验证可选字段
        for field, field_type in self.OPTIONAL_FIELDS.items():
            if field in metadata:
                value = metadata[field]
                if value is not None and not isinstance(value, field_type):
                    # 尝试类型转换
                    try:
                        validated[field] = field_type(value)
                    except (ValueError, TypeError):
                        pass  # 跳过无效值
                else:
                    validated[field] = value
        
        return validated
```

### 3.10 版本管理工具

```python
# src/ingestion/utils/version_manager.py

from typing import Optional, Dict
import asyncio
from datetime import datetime


class VersionManager:
    """版本管理工具，处理多版本文档的版本标识"""
    
    def __init__(self, storage_backend=None):
        # storage_backend可以是数据库或内存缓存
        self.storage = storage_backend or {}
        self.lock = asyncio.Lock()
    
    async def check_and_update_latest(
        self,
        doc_id: str,
        version_id: str
    ) -> bool:
        """检查并更新最新版本标识"""
        async with self.lock:
            key = f"{doc_id}:latest_version"
            current_latest = self.storage.get(key)
            
            if current_latest is None:
                # 第一个版本，标记为最新
                self.storage[key] = version_id
                return True
            
            # 比较版本（这里简化处理，实际需要根据版本号格式比较）
            # 假设version_id是时间戳或版本号字符串
            if self._compare_versions(version_id, current_latest) > 0:
                self.storage[key] = version_id
                return True
            
            return False
    
    def _compare_versions(self, v1: str, v2: str) -> int:
        """比较版本号，返回1表示v1更新，-1表示v2更新，0表示相同"""
        # 简化实现，实际需要根据版本号格式定制
        try:
            # 尝试作为时间戳比较
            t1 = float(v1) if '.' in v1 else int(v1)
            t2 = float(v2) if '.' in v2 else int(v2)
            if t1 > t2:
                return 1
            elif t1 < t2:
                return -1
            return 0
        except ValueError:
            # 字符串比较
            if v1 > v2:
                return 1
            elif v1 < v2:
                return -1
            return 0
```

### 3.11 结构化日志

```python
# src/ingestion/utils/logger.py

import logging
import orjson
from datetime import datetime
from typing import Dict, Any, Optional


class IngestionLogger:
    """结构化日志记录器"""
    
    def __init__(self, log_file: Optional[str] = None):
        self.logger = logging.getLogger("ingestion_pipeline")
        self.logger.setLevel(logging.INFO)
        
        # 控制台处理器
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(
            logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        )
        self.logger.addHandler(console_handler)
        
        # 文件处理器（如果指定）
        if log_file:
            file_handler = logging.FileHandler(log_file)
            file_handler.setFormatter(
                logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
            )
            self.logger.addHandler(file_handler)
    
    def info(self, message: str, extra: Optional[Dict[str, Any]] = None):
        """记录信息日志"""
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": "INFO",
            "message": message,
            **(extra or {})
        }
        self.logger.info(orjson.dumps(log_data).decode())
    
    def warn(self, message: str, extra: Optional[Dict[str, Any]] = None):
        """记录警告日志"""
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": "WARN",
            "message": message,
            **(extra or {})
        }
        self.logger.warning(orjson.dumps(log_data).decode())
    
    def error(self, message: str, exc_info: Optional[Exception] = None, extra: Optional[Dict[str, Any]] = None):
        """记录错误日志"""
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": "ERROR",
            "message": message,
            "error": str(exc_info) if exc_info else None,
            **(extra or {})
        }
        self.logger.error(orjson.dumps(log_data).decode(), exc_info=exc_info)
```

---

## 4. 配置说明

### 4.1 环境变量配置

```bash
# .env文件示例
LLAMA_PARSE_API_KEY=your_llama_parse_api_key
OPENAI_API_KEY=your_openai_api_key
MILVUS_URI=http://localhost:19530
IMAGE_STORAGE_BASE_URL=https://your-storage.com/images
```

### 4.2 配置文件示例

```yaml
# config/ingestion.yaml
ingestion:
  llama_parse:
    api_key: ${LLAMA_PARSE_API_KEY}
    result_type: json
    num_workers: 4
    language: zh
    use_extractors: true
    extract_images: true
    ocr: true
  
  text_processing:
    chunk_size: 1024
    chunk_overlap: 200
    semantic_similarity_threshold: 0.7
  
  image_processing:
    storage_backend: s3
    storage_bucket: your-bucket
    enable_caption: true
    enable_ocr: true
  
  table_processing:
    merge_cross_page: true
    format: html
  
  reference_processing:
    extract_doi: true
    extract_url: true
  
  pipeline:
    max_workers: 4
    enable_fallback: true
    batch_size: 10
```

---

## 5. 使用示例

### 5.1 单文档处理

```python
import asyncio
from src.ingestion.pipeline import IngestionPipeline

async def main():
    pipeline = IngestionPipeline(
        llama_parse_api_key="your_key",
        milvus_uri="http://localhost:19530",
        image_storage_base_url="https://storage.com/images"
    )
    
    result = await pipeline.process_document(
        pdf_path="/path/to/document.pdf",
        doc_id="doc_001",
        version_id="v1.0",
        metadata={"category": "research_paper"}
    )
    
    print(f"处理完成，生成 {len(result['nodes'])} 个节点")
    print(f"报告: {result['report']}")

asyncio.run(main())
```

### 5.2 批量处理

```python
documents = [
    {
        "pdf_path": "/path/to/doc1.pdf",
        "doc_id": "doc_001",
        "version_id": "v1.0"
    },
    {
        "pdf_path": "/path/to/doc2.pdf",
        "doc_id": "doc_002",
        "version_id": "v1.0"
    }
]

results = await pipeline.process_batch(documents)
```

---

## 6. 测试要点

### 6.1 单元测试

- **LlamaParseClient**: 测试API调用、错误处理、结果标准化
- **NodeBuilder**: 测试各类型节点的构建逻辑
- **TextNodeFactory**: 测试文本分块、语义分割
- **ImageNodeFactory**: 测试图像上传、Caption生成
- **TableNodeFactory**: 测试跨页表格合并
- **ReferenceNodeFactory**: 测试引用提取正则表达式

### 6.2 集成测试

- **端到端流程**: 完整PDF解析流程
- **多版本处理**: 同一文档多个版本的解析和版本标识
- **跨页表格**: 验证跨页表格正确合并
- **图像处理**: 验证图像提取、上传、Caption生成
- **引用提取**: 验证引用链接正确提取

### 6.3 性能测试

- **并发处理**: 测试批量处理的并发性能
- **API调用**: 监控LlamaParse API调用频率和成本
- **内存使用**: 监控大文件处理的内存占用

---

## 7. 错误处理与容错

### 7.1 异常分类

- **解析失败**: LlamaParse API失败 → 启用Fallback解析器
- **图像处理失败**: Caption生成失败 → 仅使用OCR文本
- **表格解析失败**: HTML解析失败 → 保留原始HTML，标记为失败
- **元数据验证失败**: Schema验证失败 → 记录错误，跳过该节点

### 7.2 重试策略

- LlamaParse API调用: 最多重试3次，指数退避
- 图像上传: 最多重试3次
- 网络请求: 使用httpx的retry机制

---

## 8. 后续优化方向

1. **缓存机制**: 对已解析文档进行缓存，避免重复解析
2. **增量更新**: 支持文档增量更新，只解析变更部分
3. **引用文献自动抓取**: 实现引用文献的异步抓取和入库
4. **图像向量化**: 在解析阶段直接生成CLIP向量，减少后续处理时间
5. **分布式处理**: 支持多机器分布式解析，提高吞吐量

---

## 9. 注意事项

1. **API成本**: LlamaParse和OpenAI API调用会产生费用，需要监控使用量
2. **存储成本**: 图像存储需要考虑对象存储的成本
3. **解析质量**: 复杂PDF（扫描件、特殊格式）可能需要人工校验
4. **版本管理**: 版本标识策略需要根据实际业务需求定制
5. **数据安全**: 敏感文档需要加密存储和传输

