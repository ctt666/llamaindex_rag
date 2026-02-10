"""LlamaParse API客户端封装"""

import os
from typing import Dict, List, Optional

from llama_index.core import SimpleDirectoryReader
from llama_parse import LlamaParse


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
        """
        初始化LlamaParse客户端
        
        Args:
            api_key: LlamaParse API密钥
            result_type: 结果类型，可选 "json" 或 "markdown"
            num_workers: 并行工作线程数
            language: 文档语言
            parsing_instruction: 自定义解析指令
        """
        # 注意：新版本的 LlamaParse 不再支持 use_extractors, table_extraction_format, extract_images, ocr 参数
        # 默认情况下，表格和图像会自动提取，OCR 默认启用
        self.parser = LlamaParse(
            api_key=api_key,
            result_type=result_type,
            num_workers=num_workers,
            language=language,
            parsing_instruction=parsing_instruction,
            # 新版本参数：
            disable_ocr=False,  # 启用OCR（默认已启用）
            disable_image_extraction=False,  # 启用图像提取（默认已启用）
            output_tables_as_HTML=(result_type == "json"),  # JSON格式时输出HTML表格，Markdown时使用Markdown表格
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
        
        Args:
            pdf_path: PDF文件路径
            doc_id: 文档ID
            version_id: 版本ID
            
        Returns:
            包含解析结果的字典：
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
            # 检查文件是否存在
            if not os.path.exists(pdf_path):
                return {
                    "success": False,
                    "error": f"PDF file not found: {pdf_path}"
                }
            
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
            
            # 如果没有JSON结果，尝试从文档文本中提取
            if not parsed_json:
                # 如果result_type是markdown，需要从文档文本中解析
                # 这里简化处理，返回基本结构
                return {
                    "success": True,
                    "data": {
                        "pages": [{
                            "page_number": 1,
                            "paragraphs": [{"text": documents[0].text, "bbox": {}, "style": {}}],
                            "sections": []
                        }],
                        "tables": [],
                        "images": [],
                        "references": [],
                        "metadata": {
                            "doc_id": doc_id,
                            "version_id": version_id,
                            "total_pages": 1,
                            "source_path": pdf_path
                        }
                    }
                }
            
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
                        "total_pages": parsed_json.get("total_pages", len(parsed_json.get("pages", []))),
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
        pages_data = parsed_json.get("pages", [])
        
        # 如果pages是列表
        if isinstance(pages_data, list):
            for page_data in pages_data:
                page_num = page_data.get("page", {}).get("page_number", 0) if isinstance(page_data.get("page"), dict) else page_data.get("page_number", 0)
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
                    "start": page_span.get("start", 0) if isinstance(page_span, dict) else 0,
                    "end": page_span.get("end", 0) if isinstance(page_span, dict) else 0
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
                    "start": page_span.get("start", 0) if isinstance(page_span, dict) else 0,
                    "end": page_span.get("end", 0) if isinstance(page_span, dict) else 0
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
        # 引用信息由ReferenceExtractor提取，存储在TextNode.metadata中
        return references

