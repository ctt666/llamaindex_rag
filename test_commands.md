# 测试运行命令指南

## 1. 只运行单元测试（排除集成测试）

### 单个文件
pytest src/ingestion/tests/test_qdrant.py -v -m "not integration"

### 所有测试文件
pytest src/ingestion/tests/ -v -m "not integration"

## 2. 只运行集成测试

### 单个文件
pytest src/ingestion/tests/test_qdrant.py -v -m "integration"

### 所有测试文件
pytest src/ingestion/tests/ -v -m "integration"

## 3. 运行所有测试（包括单元测试和集成测试）

### 单个文件
pytest src/ingestion/tests/test_qdrant.py -v

### 所有测试文件
pytest src/ingestion/tests/ -v

## 4. 按测试类运行

### 只运行单元测试类
pytest src/ingestion/tests/test_qdrant.py::TestQdrantStoreUnit -v

### 只运行集成测试类
pytest src/ingestion/tests/test_qdrant.py::TestQdrantStoreIntegration -v

## 5. 运行特定测试函数

### 运行单个测试
pytest src/ingestion/tests/test_qdrant.py::TestQdrantStoreUnit::test_init -v

## 参数说明
- `-v` 或 `--verbose`: 显示详细输出
- `-m`: 使用标记过滤测试
- `-k`: 使用关键字过滤测试（按名称）
- `-s`: 显示 print 输出
- `--tb=short`: 简短的错误追踪
