from llama_cloud import AsyncLlamaCloud
import httpx
import re

import pytest
import asyncio
import httpx
import re

@pytest.mark.anyio
async def test_llama_parse_pdf_and_image(tmp_path):
    client = AsyncLlamaCloud(api_key="llx-DXAjOfTJWydwEvYl0cuH8Dl7HF3LBeBpwBdWPrcdVPvL2H8c")

    # 上传PDF文档并解析
    file_obj = await client.files.create(file="/Users/ctt/Desktop/jupyter-test/llamaindex-rag/src/ingestion/tests/data/dive-into-design-patterns-zh-demo.pdf", purpose="parse")

    result = await client.parsing.parse(
        file_id=file_obj.id,
        tier="agentic",
        version="latest",
        input_options={},
        output_options={
            "markdown": {
                "tables": {
                    "output_tables_as_markdown": False,
                },
            },
            "images_to_save": ["screenshot"],
        },
        processing_options={
            "ignore": {
                "ignore_diagonal_text": True,
            },
            "ocr_parameters": {
                "languages": ["fr"]
            }
        },
        expand=["text", "markdown", "items", "images_content_metadata"],
    )

    # 基本断言确保数据结构存在
    assert hasattr(result, "markdown")
    assert hasattr(result.markdown, "pages")
    assert len(result.markdown.pages) > 0
    assert hasattr(result, "text")
    assert hasattr(result.text.pages[0], "text")
    assert isinstance(result.text.pages[0].text, str)

    # 打印出部分内容(一般可删,留作手动调试)
    print(result.markdown.pages[0].markdown)
    print(result.text.pages[0].text)

    # 测试是否能找到表格项
    found_table = False
    for page in result.items.pages:
        for item in page.items:
            # Table 类型名根据 SDK 版本可能需调整,此处假设 result.items.pages 结构正确
            if getattr(item, "rows", None) is not None:
                found_table = True
                assert hasattr(item, "bbox")
                assert item.csv is not None
                print(f"Table found on page {page.page_number} with {len(item.csv)} rows and {item.bbox} location")
    # 可以没有表格，不强制assert

    # 定义用于判定截图文件名的函数
    def is_page_screenshot(image_name: str) -> bool:
        return re.match(r"^page_(\d+)\.jpg$", image_name) is not None

    # 验证返回的图片下载地址、大小等
    for image in result.images_content_metadata.images:
        if image.presigned_url is None or not is_page_screenshot(image.filename):
            continue

        # 下载测试（生成临时文件）
        save_path = tmp_path / image.filename
        print(f"Downloading {image.filename}, {image.size_bytes} bytes to {save_path}")
        async with httpx.AsyncClient() as http_client:
            response = await http_client.get(image.presigned_url)
            assert response.status_code == 200
            assert response.content  # 有内容
            save_path.write_bytes(response.content)
            assert save_path.exists()
            assert save_path.stat().st_size == image.size_bytes