"""引用提取器，负责从文本中提取引用信息"""

import re
from typing import Dict, List


class ReferenceExtractor:
    """引用提取器，负责从文本中提取引用信息（不创建独立节点）"""
    
    def __init__(self):
        """初始化引用提取器"""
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



