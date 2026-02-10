"""表格节点工厂，负责表格解析和跨页合并"""

import json
import uuid
from typing import Dict, List, Optional

import pandas as pd
from bs4 import BeautifulSoup

from llama_index.core.schema import TextNode


class TableNodeFactory:
    """表格节点工厂，负责表格解析和跨页合并"""

    def __init__(self):
        """初始化表格节点工厂"""
        pass

    async def build_nodes(
        self,
        tables: List[Dict],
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
        
        # 按table_id分组，处理跨页表格
        tables_by_id = {}
        for table_data in tables:
            table_id = table_data.get("table_id", str(uuid.uuid4()))
            if table_id not in tables_by_id:
                tables_by_id[table_id] = []
            tables_by_id[table_id].append(table_data)
        
        # 对每个表格（可能跨页）构建节点
        for table_id, table_parts in tables_by_id.items():
            try:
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
                        "table_dataframe": df.to_json(orient="records") if not df.empty else "[]",  # 序列化DataFrame
                        "page_span": merged_table.get("page_span", {}),
                        "row_count": len(df),
                        "col_count": len(df.columns) if not df.empty else 0,
                        "node_type": "table",
                        **metadata
                    }
                )
                
                nodes.append(table_node)
            except Exception as e:
                # TODO: 使用logger替代print
                print(f"Warning: Failed to build table node {table_id}: {e}")
                continue

        return nodes

    def _merge_cross_page_table(self, table_parts: List[Dict]) -> Dict:
        """
        合并跨页表格
        
        Args:
            table_parts: 表格片段列表
            
        Returns:
            合并后的表格字典
        """
        if len(table_parts) == 1:
            return table_parts[0]
        
        # 按页码排序
        sorted_parts = sorted(
            table_parts,
            key=lambda x: x.get("page_span", {}).get("start", 0) if isinstance(x.get("page_span"), dict) else 0
        )
        
        # 合并HTML内容
        merged_html = ""
        for part in sorted_parts:
            html = part.get("html", "")
            if html:
                merged_html += html
        
        # 计算合并后的页码范围
        page_span = {
            "start": sorted_parts[0].get("page_span", {}).get("start", 0) if isinstance(sorted_parts[0].get("page_span"), dict) else 0,
            "end": sorted_parts[-1].get("page_span", {}).get("end", 0) if isinstance(sorted_parts[-1].get("page_span"), dict) else 0
        }
        
        return {
            "html": merged_html,
            "markdown": sorted_parts[0].get("markdown", ""),
            "page_span": page_span
        }

    def _html_to_dataframe(self, html: str) -> pd.DataFrame:
        """
        将HTML表格转换为DataFrame
        
        Args:
            html: HTML表格字符串
            
        Returns:
            DataFrame对象
        """
        if not html:
            return pd.DataFrame()
        
        try:
            soup = BeautifulSoup(html, "html.parser")
            table = soup.find("table")
            if table:
                # 使用pandas读取HTML表格
                dfs = pd.read_html(str(table))
                if dfs:
                    return dfs[0]
            return pd.DataFrame()
        except Exception as e:
            # TODO: 使用logger替代print
            print(f"Warning: HTML to DataFrame conversion failed: {e}")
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
            return "空表格"
        
        # 生成表格的文本描述
        text_parts = [
            f"表格包含 {len(df)} 行，{len(df.columns)} 列。",
            f"列名：{', '.join(df.columns.astype(str).tolist())}。"
        ]
        
        # 添加前几行数据作为示例
        if len(df) > 0:
            text_parts.append("\n前几行数据：")
            try:
                text_parts.append(df.head(3).to_string())
            except Exception:
                # 如果to_string失败，使用简单的字符串表示
                text_parts.append(str(df.head(3).values.tolist()))
        
        return "\n".join(text_parts)

