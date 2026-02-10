# 引用链接使用场景和设计分析

## 问题描述

当基于向量检索到某个文档片段，发现其引用了其它文档列表时，应该如何进行下一步行动？

## 使用场景分析

### 场景1：基础展示
**用户行为**：检索到文档片段，看到引用标记（如[1], [2]）
**需求**：了解这些引用是什么，但不一定需要查看详细内容

### 场景2：引用扩展检索
**用户行为**：对某个引用感兴趣，想查看被引用文档的内容
**需求**：根据引用关系，自动检索被引用文档的相关片段

### 场景3：知识图谱构建
**用户行为**：想了解完整的知识链条
**需求**：递归检索引用的文档，以及这些文档的引用，构建完整的知识网络

### 场景4：引用验证
**用户行为**：想知道引用的文档是否在知识库中
**需求**：检查引用是否可访问，是否已入库

## 设计方案对比

### 方案A：被动展示（推荐作为基础方案）

**设计**：
- 检索结果中包含引用信息（ReferenceNode）
- 前端展示引用列表，提供引用元数据（标题、作者、DOI、URL等）
- 用户可以选择是否查看引用

**优点**：
- ✅ 实现简单
- ✅ 不增加检索成本
- ✅ 用户可控

**缺点**：
- ⚠️ 需要用户主动操作
- ⚠️ 无法自动扩展知识范围

**实现**：
```python
# 检索文档片段
results = await storage_manager.retrieve_text(query="...")

# 检查结果中是否包含引用
for node in results:
    # 如果节点包含引用标记，查询引用关系
    if has_citations(node.text):
        references = await storage_manager.retrieve_references(
            doc_id=node.metadata['doc_id'],
            direction="outgoing"
        )
        # 返回结果时附加引用信息
        node.metadata['references'] = references
```

### 方案B：主动扩展检索（推荐作为增强方案）

**设计**：
- 检索到文档片段后，自动识别引用
- 根据引用关系，自动检索被引用文档的相关片段
- 将引用文档的片段合并到检索结果中

**优点**：
- ✅ 自动扩展知识范围
- ✅ 提供更完整的上下文
- ✅ 用户体验好

**缺点**：
- ⚠️ 增加检索成本（多次向量检索）
- ⚠️ 可能返回过多结果
- ⚠️ 需要控制扩展深度

**实现**：
```python
async def retrieve_with_citation_expansion(
    query: str,
    top_k: int = 10,
    expand_depth: int = 1  # 扩展深度
):
    # 1. 初始检索
    results = await storage_manager.retrieve_text(query=query, top_k=top_k)
    
    # 2. 识别引用
    cited_doc_ids = set()
    for node in results:
        references = await storage_manager.retrieve_references(
            doc_id=node.metadata['doc_id'],
            direction="outgoing"
        )
        for ref in references:
            # 检查引用是否在知识库中
            if ref.get('doc_id'):  # 如果引用文档已入库
                cited_doc_ids.add(ref['doc_id'])
    
    # 3. 扩展检索被引用文档
    expanded_results = []
    if cited_doc_ids and expand_depth > 0:
        for cited_doc_id in cited_doc_ids:
            # 检索被引用文档的相关片段
            cited_results = await storage_manager.retrieve_text(
                query=query,
                filters={"doc_id": cited_doc_id},
                top_k=3  # 每个引用文档取top 3
            )
            expanded_results.extend(cited_results)
    
    # 4. 合并结果并去重
    all_results = results + expanded_results
    # 去重逻辑...
    
    return all_results
```

### 方案C：级联检索（知识图谱）

**设计**：
- 递归检索引用的文档，以及这些文档的引用
- 构建完整的知识网络
- 支持多跳引用关系查询

**优点**：
- ✅ 提供最完整的知识链条
- ✅ 支持复杂的知识推理

**缺点**：
- ⚠️ 检索成本高（指数级增长）
- ⚠️ 可能返回大量不相关结果
- ⚠️ 需要严格控制深度和数量

**实现**：
```python
async def retrieve_with_citation_cascade(
    query: str,
    max_depth: int = 2,
    max_citations_per_doc: int = 5
):
    # 使用BFS遍历引用关系
    visited = set()
    results = []
    queue = [(query, 0)]  # (query, depth)
    
    while queue:
        current_query, depth = queue.pop(0)
        if depth > max_depth:
            break
        
        # 检索当前层
        current_results = await storage_manager.retrieve_text(
            query=current_query,
            top_k=10
        )
        results.extend(current_results)
        
        # 如果未达到最大深度，继续扩展
        if depth < max_depth:
            for node in current_results:
                doc_id = node.metadata['doc_id']
                if doc_id not in visited:
                    visited.add(doc_id)
                    references = await storage_manager.retrieve_references(
                        doc_id=doc_id,
                        direction="outgoing"
                    )
                    # 限制每个文档的引用数量
                    for ref in references[:max_citations_per_doc]:
                        if ref.get('doc_id'):
                            queue.append((ref['title'] or query, depth + 1))
    
    return results
```

### 方案D：智能路由（混合方案）

**设计**：
- 根据查询类型和引用情况，智能选择处理策略
- 简单查询：只展示引用信息
- 复杂查询：自动扩展检索
- 探索性查询：级联检索

**优点**：
- ✅ 平衡性能和用户体验
- ✅ 灵活适应不同场景

**缺点**：
- ⚠️ 实现复杂
- ⚠️ 需要查询意图识别

## 推荐方案

### 阶段1：基础实现（方案A）

**实现内容**：
1. 检索结果中包含引用信息
2. 前端展示引用列表
3. 提供引用元数据（标题、作者、DOI、URL等）
4. 支持点击引用查看详细信息

**适用场景**：
- 初期实现
- 简单问答场景
- 性能优先的场景

### 阶段2：增强实现（方案B）

**实现内容**：
1. 在基础实现上，增加主动扩展检索
2. 可配置的扩展深度（默认1层）
3. 限制扩展数量（避免结果过多）
4. 标记扩展来源（区分原始结果和扩展结果）

**适用场景**：
- 需要更完整上下文的场景
- 用户希望自动获取相关信息

### 阶段3：高级实现（方案C或D）

**实现内容**：
- 根据需求选择级联检索或智能路由
- 需要充分的性能优化和用户反馈

## 关键设计决策

### 1. 引用文档是否在知识库中？

**问题**：引用的文档可能不在当前知识库中

**处理策略**：
- **方案1**：只扩展已入库的引用文档
- **方案2**：对于未入库的引用，提供外部链接（DOI/URL）
- **方案3**：异步抓取引用文档并入库（需要引用文献抓取模块）

**推荐**：方案1 + 方案2
- 已入库的引用：自动扩展检索
- 未入库的引用：提供外部链接和元数据

### 2. 扩展检索的查询策略

**问题**：如何检索被引用文档的相关片段？

**策略选择**：
- **策略A**：使用原始查询（query）检索被引用文档
- **策略B**：使用引用上下文（引用周围的文本）作为查询
- **策略C**：使用引用标题/摘要作为查询

**推荐**：策略A（使用原始查询）
- 保持查询一致性
- 确保扩展结果与原始查询相关

### 3. 结果合并和排序

**问题**：如何合并原始结果和扩展结果？

**策略选择**：
- **策略A**：按相似度分数统一排序
- **策略B**：原始结果优先，扩展结果次之
- **策略C**：分组展示（原始结果、扩展结果）

**推荐**：策略B + 标记来源
- 原始结果保持优先级
- 扩展结果标记来源，便于用户理解

### 4. 性能优化

**关键点**：
- 限制扩展深度（建议1-2层）
- 限制每个文档的扩展数量（建议3-5个）
- 使用缓存（相同引用不重复检索）
- 异步扩展（不阻塞主检索流程）

## 实现示例

### 基础实现（方案A）

```python
class StorageManager:
    async def retrieve_text_with_citations(
        self,
        query: str,
        top_k: int = 10,
        include_citations: bool = True
    ) -> List[NodeWithScore]:
        """检索文本，包含引用信息"""
        # 1. 基础检索
        results = await self.retrieve_text(query=query, top_k=top_k)
        
        if not include_citations:
            return results
        
        # 2. 为每个结果添加引用信息
        for node in results:
            doc_id = node.node.metadata.get('doc_id')
            if doc_id:
                references = await self.retrieve_references(
                    doc_id=doc_id,
                    direction="outgoing"
                )
                node.node.metadata['citations'] = references
        
        return results
```

### 增强实现（方案B）

```python
class StorageManager:
    async def retrieve_text_with_expansion(
        self,
        query: str,
        top_k: int = 10,
        expand_citations: bool = True,
        max_expansion: int = 5
    ) -> Dict[str, Any]:
        """检索文本，自动扩展引用"""
        # 1. 基础检索
        primary_results = await self.retrieve_text(query=query, top_k=top_k)
        
        if not expand_citations:
            return {
                "primary": primary_results,
                "expanded": []
            }
        
        # 2. 收集引用文档ID
        cited_doc_ids = set()
        for node in primary_results:
            doc_id = node.node.metadata.get('doc_id')
            if doc_id:
                references = await self.retrieve_references(
                    doc_id=doc_id,
                    direction="outgoing"
                )
                for ref in references[:max_expansion]:
                    if ref.get('doc_id') and ref['doc_id'] not in cited_doc_ids:
                        cited_doc_ids.add(ref['doc_id'])
        
        # 3. 扩展检索
        expanded_results = []
        for cited_doc_id in cited_doc_ids:
            cited_nodes = await self.retrieve_text(
                query=query,
                filters={"doc_id": cited_doc_id},
                top_k=3
            )
            # 标记为扩展结果
            for node in cited_nodes:
                node.node.metadata['is_expanded'] = True
                node.node.metadata['expanded_from'] = doc_id
            expanded_results.extend(cited_nodes)
        
        return {
            "primary": primary_results,
            "expanded": expanded_results
        }
```

## 前端展示建议

### 引用信息展示

```html
<!-- 检索结果 -->
<div class="search-result">
    <div class="content">{{ node.text }}</div>
    
    <!-- 引用列表 -->
    <div class="citations" v-if="node.metadata.citations">
        <h4>引用文献：</h4>
        <ul>
            <li v-for="ref in node.metadata.citations">
                <span class="citation-key">[{{ ref.citation_key }}]</span>
                <span class="citation-title">{{ ref.title }}</span>
                <span class="citation-authors">{{ ref.authors.join(', ') }}</span>
                <span class="citation-year">({{ ref.year }})</span>
                <button @click="viewCitation(ref)">查看详情</button>
                <button @click="expandCitation(ref)" v-if="ref.doc_id">展开检索</button>
            </li>
        </ul>
    </div>
</div>
```

## 总结

**推荐实现路径**：
1. **第一阶段**：实现方案A（被动展示），快速上线
2. **第二阶段**：实现方案B（主动扩展），增强用户体验
3. **第三阶段**：根据用户反馈，考虑方案C或D

**关键原则**：
- 性能优先：控制扩展深度和数量
- 用户可控：提供开关，让用户选择是否扩展
- 清晰标记：区分原始结果和扩展结果
- 渐进增强：从简单到复杂，逐步优化



