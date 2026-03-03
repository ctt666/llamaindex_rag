"""LlamaParse API客户端封装"""

import os
import re
import logging
from pathlib import Path
from typing import Dict, List, Optional
from llama_cloud import AsyncLlamaCloud
import httpx


logger = logging.getLogger(__name__)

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
        self.parser = AsyncLlamaCloud(
            api_key=api_key
            )

    async def parse_pdf(
        self,
        pdf_path: str,
        doc_id: str,
        version_id: str,
        tmp_path: str = "",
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

            file_obj = await self.parser.files.create(file=pdf_path, purpose="parse")
            result = await self.parser.parsing.parse(
                file_id=file_obj.id,
                tier="agentic",
                version="latest",
                input_options={},
                output_options={
                    "markdown": {
                        "tables": {
                            "output_tables_as_markdown": True,
                            "merge_continued_tables": True,
                        },
                    },
                    "images_to_save": ["layout"],
                },
                expand=["text", "markdown", "items", "images_content_metadata"],
            )
            # import json
            # with open("/Users/ctt/Desktop/jupyter-test/llamaindex-rag/src/ingestion/output.json", "r", encoding="utf-8") as f:
            #     json_result = json.load(f)
            
            # # 将 JSON 转换为 ParsingGetResponse 类型的对象
            # result = self._json_to_parsing_response(json_result)
            
            # 构建策略: 纯文本合并分块, tables单独存储, images分别存储image_collection和语义text_collection
            pages = result.items.pages
            images = result.images_content_metadata.images
            standardized_result = {
                "success": True,
                "data": {
                    "texts": "",
                    "tables": [],
                    "images": [],
                    "metadata": {
                        "doc_id": doc_id,
                        "version_id": version_id,
                        "total_pages": len(pages),
                        "source_path": pdf_path
                    }
                }
            }
            # 构建texts
            for page in pages:
                items = page.items
                for item in items:
                    # Table 类型名根据 SDK 版本可能需调整,此处假设 result.items.pages 结构正确
                    # 使用 getattr 安全检查 rows 属性，避免 HeaderItem 等类型没有该属性时报错
                    if getattr(item, "rows", None) is not None:
                        csv_data = item.csv if item.csv else []
                        bbox_data = item.bbox
                        print(f"Table found on page {page.page_number - 1} with {len(csv_data)} rows and {bbox_data} location")
                        standardized_result["data"]["tables"].append(item.md)
                        continue
                    standardized_result["data"]["texts"] += item.md + "\n"

            # 验证返回的图片下载地址、大小等
            for image in images:
                presigned_url = image.presigned_url
                if not presigned_url:
                    continue
                standardized_result["data"]["images"].append({
                    "url": presigned_url,
                })
            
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

    # 将result对象序列化为可JSON序列化的dict
    @staticmethod
    def result_to_dict(obj):
        """
        将复杂对象转换为只包含基本类型的dict, 递归处理嵌套对象。
        防御性写法, 保证能处理 llama_cloud 典型的 response 模型。
        """
        if isinstance(obj, dict):
            return {k: LlamaParseClient.result_to_dict(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [LlamaParseClient.result_to_dict(i) for i in obj]
        elif hasattr(obj, "__dict__"):
            return {k: LlamaParseClient.result_to_dict(v) for k, v in obj.__dict__.items() if not k.startswith("_")}
        elif hasattr(obj, "model_dump"):
            # llama_cloud 结构可能是pydantic模型
            return LlamaParseClient.result_to_dict(obj.model_dump())
        else:
            return obj