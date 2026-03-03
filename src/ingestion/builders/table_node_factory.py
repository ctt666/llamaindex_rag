"""表格节点工厂，负责表格解析和跨页合并"""

import logging
from io import StringIO
from typing import Dict, List

import pandas as pd

from llama_index.core.schema import TextNode
from llama_index.core.embeddings import BaseEmbedding

logger = logging.getLogger(__name__)

class TableNodeFactory:
    """表格节点工厂，负责表格解析和跨页合并"""

    def __init__(self, embed_model: BaseEmbedding = None):
        """初始化表格节点工厂"""
        self.embed_model = embed_model

    async def build_nodes(
        self,
        tables_md: List[str],
        doc_id: str,
        version_id: str,
        metadata: Dict
    ) -> List[TextNode]:
        """
        构建表格节点（跨页表格会自动合并）
        
        Args:
            tables: 表格数据列表
            doc_id: 文档ID
            version_id: 版本ID
            metadata: 额外元数据
            
        Returns:
            表格节点列表
        """
        nodes = []
        
        logger.info(f"start building {len(tables_md)} table nodes")
        # 对每个表格（可能跨页）构建节点
        for table_index, table in enumerate(tables_md, start=1):
            try:
                table_node = TextNode(
                    text=table,
                    embedding=self.embed_model.get_text_embedding(table),
                    metadata={
                        "doc_id": doc_id,
                        "version_id": version_id,
                        "table_id": table_index,
                        "node_type": "table",
                        **metadata
                    }
                )
                nodes.append(table_node)
            except Exception as e:
                # 如果表格解析失败，记录警告但继续处理其他表格
                logger.warning(f"Table node building failed: {e}")
                continue

        logger.info(f"finish building {len(nodes)} table nodes")
        return nodes
    
    def _markdown_to_dataframe(self, markdown_table: str) -> pd.DataFrame:
        """
        将markdown格式的表格字符串转换为DataFrame
        
        Args:
            markdown_table: markdown格式的表格字符串
            
        Returns:
            DataFrame对象
        """
        # 清理markdown表格格式，移除分隔行（如 |---|---|）
        lines = markdown_table.strip().split('\n')
        cleaned_lines = []
        for line in lines:
            # 跳过分隔行（只包含 |、-、:、空格的行）
            if not all(c in '|:- \t' for c in line.strip()):
                cleaned_lines.append(line)
        
        if not cleaned_lines:
            return pd.DataFrame()
        
        # 使用pandas.read_csv解析，分隔符为|
        try:
            df = pd.read_csv(
                StringIO('\n'.join(cleaned_lines)),
                sep='|',
                skipinitialspace=True,
                engine='python'
            )
            # 移除首尾的空列（markdown表格通常首尾有|）
            df = df.iloc[:, 1:-1] if len(df.columns) > 2 else df
            # 清理列名中的空格
            df.columns = df.columns.str.strip()
            # 移除空行
            df = df.dropna(how='all')
            return df
        except Exception:
            # 如果解析失败，返回空DataFrame
            return pd.DataFrame()
    
    def _dataframe_to_text(self, df: pd.DataFrame) -> str:
        """
        将DataFrame转换为文本描述（用于向量检索）
        
        Args:
            df: DataFrame对象
            
        Returns:
            文本描述字符串
        """
        if df.empty:
            return ""
        
        # 生成表格的文本描述
        text_parts = [
            f"表格包含 {len(df)} 行，{len(df.columns)} 列。",
            f"列名：{', '.join(df.columns.astype(str).tolist())}。"
        ]
        
        # 添加前几行数据作为示例
        if len(df) > 0:
            text_parts.append("\n前几行数据：")
            text_parts.append(df.head(3).to_string())
        
        return "\n".join(text_parts)
