# 表格存储方案复杂度分析

## 当前设计的问题

### 1. 复杂度分析

**当前方案：每个表格创建独立的MySQL表**

**存在的问题**：
1. **表管理复杂**：
   - 需要动态创建表（CREATE TABLE语句）
   - 需要处理表名冲突（table_id可能重复）
   - 需要管理大量表（如果有1000个表格，就有1000个表）
   - 表结构动态变化，难以维护

2. **列名处理复杂**：
   - 需要处理列名冲突（不同表格可能有相同列名但不同含义）
   - 需要处理特殊字符（列名中的空格、特殊符号）
   - 需要处理数据类型推断（字符串、数字、日期等）

3. **查询复杂**：
   - 查询前需要知道table_id
   - 无法跨表格查询
   - 需要动态构建SQL语句

4. **维护成本高**：
   - 表数量快速增长
   - 删除表格需要DROP TABLE
   - 备份和恢复复杂

5. **性能问题**：
   - MySQL对表数量有限制（虽然很大，但管理困难）
   - 大量小表可能导致性能问题

## 替代方案对比

### 方案A：统一表结构 + JSON存储（推荐）

**设计**：
```sql
-- 表格元数据表
CREATE TABLE table_metadata (
    table_id VARCHAR(255) PRIMARY KEY,
    doc_id VARCHAR(255) NOT NULL,
    version_id VARCHAR(255) NOT NULL,
    page_span JSON,
    row_count INT,
    col_count INT,
    table_html LONGTEXT,
    table_markdown LONGTEXT,
    table_data JSON,  -- 存储表格数据（JSON格式）
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_doc_id (doc_id),
    INDEX idx_version_id (version_id)
);
```

**优点**：
- ✅ **简单**：只需要一个表，无需动态创建表
- ✅ **灵活**：JSON字段可以存储任意结构的表格数据
- ✅ **易维护**：表结构固定，易于管理
- ✅ **支持查询**：MySQL 5.7+支持JSON查询（JSON_EXTRACT, JSON_CONTAINS等）
- ✅ **支持Pandas**：可以轻松将JSON转换为DataFrame
- ✅ **跨表格查询**：可以在一个表中查询所有表格

**缺点**：
- ⚠️ JSON查询性能略低于原生列查询（但通常可接受）
- ⚠️ 复杂SQL查询需要JSON函数支持

**适用场景**：
- 表格数量多（>100个）
- 表格结构差异大
- 需要跨表格查询
- 优先考虑简单性和可维护性

### 方案B：统一表结构 + 序列化存储

**设计**：
```sql
CREATE TABLE table_metadata (
    table_id VARCHAR(255) PRIMARY KEY,
    doc_id VARCHAR(255) NOT NULL,
    version_id VARCHAR(255) NOT NULL,
    page_span JSON,
    row_count INT,
    col_count INT,
    table_html LONGTEXT,
    table_markdown LONGTEXT,
    table_data BLOB,  -- 存储序列化的DataFrame（pickle/parquet）
    table_schema JSON,  -- 存储表格schema信息
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**优点**：
- ✅ 简单：只需要一个表
- ✅ 高效：序列化格式（如Parquet）压缩比高
- ✅ 完整：保留DataFrame的所有信息

**缺点**：
- ⚠️ 无法直接SQL查询（需要先反序列化）
- ⚠️ 只能通过Pandas操作

**适用场景**：
- 表格主要用于Pandas操作
- 不需要SQL查询
- 优先考虑存储效率

### 方案C：分区表方案

**设计**：
```sql
-- 使用MySQL分区表
CREATE TABLE table_data (
    table_id VARCHAR(255),
    row_index INT,
    col_name VARCHAR(255),
    col_value TEXT,
    PRIMARY KEY (table_id, row_index, col_name)
) PARTITION BY HASH(table_id) PARTITIONS 100;
```

**优点**：
- ✅ 表结构统一
- ✅ 支持分区，性能好

**缺点**：
- ⚠️ 需要将表格转换为行格式（宽表变长表）
- ⚠️ 查询时需要PIVOT操作
- ⚠️ 实现复杂

### 方案D：混合方案（元数据表 + 按需创建表）

**设计**：
- 小表格（<100行）：存储在JSON字段
- 大表格（>=100行）：创建独立表

**优点**：
- ✅ 平衡了简单性和性能

**缺点**：
- ⚠️ 实现复杂，需要判断逻辑
- ⚠️ 查询时需要判断存储位置

## 推荐方案：方案A（统一表 + JSON存储）

### 理由

1. **简单性优先**：一个表管理所有表格，无需动态创建表
2. **灵活性**：JSON可以存储任意结构
3. **可维护性**：表结构固定，易于维护和备份
4. **查询能力**：MySQL JSON函数支持基本查询
5. **Pandas集成**：JSON可以轻松转换为DataFrame

### 实现示例

```python
# 入库
def store_table(table_node):
    # 将DataFrame转换为JSON
    table_data = table_node.metadata['table_dataframe']  # 已经是JSON字符串
    # 或使用：table_data = df.to_json(orient='records')
    
    # 插入MySQL
    cursor.execute("""
        INSERT INTO table_metadata 
        (table_id, doc_id, version_id, row_count, col_count, table_data)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (table_id, doc_id, version_id, row_count, col_count, table_data))

# 查询
def query_table(table_id, sql_filter=None):
    # 从MySQL读取JSON
    cursor.execute("SELECT table_data FROM table_metadata WHERE table_id = %s", (table_id,))
    result = cursor.fetchone()
    table_data = json.loads(result[0])
    
    # 转换为DataFrame
    df = pd.DataFrame(table_data)
    
    # 应用过滤（如果需要）
    if sql_filter:
        # 使用Pandas的query方法
        df = df.query(sql_filter)
    
    return df

# JSON查询示例（MySQL 5.7+）
def search_tables_by_value(search_value):
    cursor.execute("""
        SELECT table_id, doc_id 
        FROM table_metadata 
        WHERE JSON_CONTAINS(table_data, %s, '$')
    """, (json.dumps(search_value),))
    return cursor.fetchall()
```

### 性能考虑

1. **索引优化**：
   - 在doc_id、version_id上建立索引
   - 对于JSON字段，MySQL 5.7+支持JSON索引（但需要明确路径）

2. **查询优化**：
   - 小表格：直接使用JSON查询
   - 大表格：先加载到Pandas，再操作（内存允许的情况下）

3. **存储优化**：
   - JSON可以压缩存储
   - 对于超大表格，可以考虑压缩JSON

## 结论

**推荐使用方案A（统一表 + JSON存储）**，原因：
- ✅ 实现简单，维护成本低
- ✅ 满足基本查询需求
- ✅ 与Pandas集成良好
- ✅ 适合大多数使用场景

如果未来有特殊需求（如超大规模表格、复杂SQL查询），可以考虑：
- 方案B（序列化存储）：如果只需要Pandas操作
- 方案D（混合方案）：如果需要兼顾简单性和性能



