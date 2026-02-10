"""PDF转Markdown测试文件

使用LlamaParse将PDF文件解析并转换为Markdown格式
"""

import os
import asyncio
from pathlib import Path
from typing import Optional

from llama_index.core import SimpleDirectoryReader
from llama_parse import LlamaParse


class PDFToMarkdownConverter:
    """PDF转Markdown转换器"""

    def __init__(
        self,
        api_key: str,
        num_workers: int = 4,
        language: str = "ch_sim",
        parsing_instruction: Optional[str] = None,
        base_url: Optional[str] = None
    ):
        """
        初始化转换器
        
        Args:
            api_key: LlamaParse API密钥
            num_workers: 并行工作线程数
            language: 文档语言代码，默认 "ch_sim" (简体中文)
                     支持的语言代码: "ch_sim" (简体中文), "ch_tra" (繁体中文), 
                     "en" (英语), "ja" (日语), "ko" (韩语) 等
                     完整列表请参考: https://developers.llamaindex.ai/python/cloud/llamaparse/
            parsing_instruction: 自定义解析指令
            base_url: API基础URL，用于指定region（可选）
                     例如: "https://api.cloud.llamaindex.ai" (默认)
                           "https://api.eu.cloud.llamaindex.ai" (欧洲region)
        """
        self.api_key = api_key
        self.num_workers = num_workers
        
        # 语言代码映射：将常用简写映射到正确的API代码
        language_map = {
            "zh": "ch_sim",  # 中文 -> 简体中文
            "zh-cn": "ch_sim",  # 简体中文
            "zh-tw": "ch_tra",  # 繁体中文
            "zh-hans": "ch_sim",  # 简体中文
            "zh-hant": "ch_tra",  # 繁体中文
        }
        
        # 如果提供了简写，转换为正确的代码
        normalized_language = language_map.get(language.lower(), language)
        self.language = normalized_language
        self.parsing_instruction = parsing_instruction
        
        # 创建解析器参数字典
        parser_kwargs = {
            "api_key": api_key,
            "result_type": "markdown",  # 设置为markdown格式
            "num_workers": num_workers,
            "language": normalized_language,  # 使用标准化后的语言代码
            # 新版本参数：
            "disable_ocr": False,  # 启用OCR（默认已启用，这里显式设置）
            "disable_image_extraction": False,  # 启用图像提取（默认已启用）
            "compact_markdown_table": True,  # 使用紧凑的Markdown表格格式
        }
        
        # 添加自定义解析指令（如果有）
        if parsing_instruction:
            parser_kwargs["parsing_instruction"] = parsing_instruction
        
        # 添加base_url（如果指定，用于region配置）
        if base_url:
            parser_kwargs["base_url"] = base_url
        
        # 创建专门用于Markdown输出的解析器
        # 注意：新版本的 LlamaParse 不再支持 use_extractors, table_extraction_format, extract_images, ocr 参数
        # 默认情况下，表格和图像会自动提取，OCR 默认启用
        self.markdown_parser = LlamaParse(**parser_kwargs)

    async def convert_pdf_to_markdown(
        self,
        pdf_path: str,
        output_path: Optional[str] = None
    ) -> str:
        """
        将PDF文件转换为Markdown格式
        
        Args:
            pdf_path: PDF文件路径
            output_path: 输出Markdown文件路径，如果为None则自动生成
            
        Returns:
            生成的Markdown文件路径
        """
        # 检查PDF文件是否存在
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {pdf_path}")
        
        # 如果没有指定输出路径，自动生成
        if output_path is None:
            pdf_file = Path(pdf_path)
            output_path = str(pdf_file.parent / f"{pdf_file.stem}.md")
        
        print(f"开始解析PDF文件: {pdf_path}")
        
        try:
            # 使用SimpleDirectoryReader加载PDF并解析为Markdown
            documents = SimpleDirectoryReader(
                input_files=[pdf_path],
                file_extractor={".pdf": self.markdown_parser}
            ).load_data()
            
            if not documents:
                raise ValueError("未能从PDF中提取任何内容")
            
            # 获取Markdown内容
            # 当result_type="markdown"时，文档的text字段包含Markdown格式的内容
            markdown_content = ""
            for document in documents:
                markdown_content += document.text
            
            # 如果文档有metadata，可以添加一些元数据到Markdown头部
            metadata = documents[0].metadata if hasattr(documents[0], 'metadata') else {}
            
            # 构建完整的Markdown内容（可选：添加元数据）
            full_markdown = self._build_markdown_with_metadata(markdown_content, pdf_path, metadata)
            
            # 保存Markdown文件
            output_file = Path(output_path)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(full_markdown)
            
            print(f"Markdown文件已保存: {output_path}")
            print(f"文件大小: {len(full_markdown)} 字符")
            
            return output_path
            
        except Exception as e:
            error_msg = str(e)
            error_lower = error_msg.lower()
            
            # 检查是否是参数验证错误（422）
            if "422" in error_msg or "unprocessable" in error_lower or "enum" in error_lower or "input should be" in error_lower:
                # 检查是否是语言代码错误
                if "language" in error_lower:
                    raise Exception(
                        f"参数验证失败: {error_msg}\n"
                        "语言代码错误：\n"
                        "  - 中文应使用: 'ch_sim' (简体中文) 或 'ch_tra' (繁体中文)\n"
                        "  - 不支持 'zh'，代码会自动将 'zh' 映射到 'ch_sim'\n"
                        "  - 其他支持的语言代码: 'en', 'ja', 'ko', 'th' 等\n"
                        "  - 完整语言代码列表请参考 API 文档"
                    )
                else:
                    raise Exception(
                        f"参数验证失败: {error_msg}\n"
                        "请检查传递给 LlamaParse 的参数是否正确。\n"
                        "常见问题:\n"
                        "  1. language 参数值不在支持列表中\n"
                        "  2. 其他参数格式不正确\n"
                        "  3. 查看文档: https://developers.llamaindex.ai/python/cloud/llamaparse/"
                    )
            
            # 检查是否是认证错误
            if "401" in error_msg or "unauthorized" in error_lower or "invalid token" in error_lower or "invalid api key" in error_lower:
                region_help = ""
                if "region" in error_lower:
                    region_help = (
                        "\n  5. Region 配置问题：\n"
                        "     - 如果您的 API Key 属于特定 region（如欧洲），需要设置 base_url\n"
                        "     - 欧洲 region: base_url='https://api.eu.cloud.llamaindex.ai'\n"
                        "     - 美国 region: base_url='https://api.cloud.llamaindex.ai' (默认)\n"
                        "     - 查看文档: https://developers.llamaindex.ai/python/cloud/general/regions"
                    )
                
                raise Exception(
                    f"API 认证失败: {error_msg}\n"
                    "请检查:\n"
                    "  1. API Key 是否正确（访问 https://cloud.llamaindex.ai/ 获取）\n"
                    "  2. API Key 是否已过期\n"
                    "  3. API Key 格式是否正确（通常以 'llx-' 开头）\n"
                    "  4. 是否设置了正确的环境变量或命令行参数"
                    + region_help
                )
            
            raise Exception(f"PDF转Markdown失败: {error_msg}")

    def _build_markdown_with_metadata(
        self,
        markdown_content: str,
        pdf_path: str,
        metadata: dict
    ) -> str:
        """
        构建包含元数据的Markdown内容
        
        Args:
            markdown_content: 原始Markdown内容
            pdf_path: PDF文件路径
            metadata: 文档元数据
            
        Returns:
            完整的Markdown内容
        """
        # 构建Markdown头部（YAML front matter格式）
        front_matter = ["---"]
        front_matter.append(f"source: {Path(pdf_path).name}")
        front_matter.append(f"source_path: {pdf_path}")
        
        # 添加其他元数据
        if metadata:
            for key, value in metadata.items():
                if value:
                    front_matter.append(f"{key}: {value}")
        
        front_matter.append("---")
        front_matter.append("")  # 空行分隔
        
        return "\n".join(front_matter) + "\n" + markdown_content

    async def convert_directory(
        self,
        pdf_dir: str,
        output_dir: Optional[str] = None,
        recursive: bool = False
    ) -> list:
        """
        批量转换目录下的所有PDF文件
        
        Args:
            pdf_dir: PDF文件目录路径
            output_dir: 输出目录路径，如果为None则在PDF目录下创建markdown_output子目录
            recursive: 是否递归搜索子目录
            
        Returns:
            成功转换的文件路径列表
        """
        pdf_path = Path(pdf_dir)
        if not pdf_path.exists():
            raise FileNotFoundError(f"目录不存在: {pdf_dir}")
        
        # 确定输出目录
        if output_dir is None:
            output_dir = str(pdf_path / "markdown_output")
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # 查找所有PDF文件
        if recursive:
            pdf_files = list(pdf_path.rglob("*.pdf"))
        else:
            pdf_files = list(pdf_path.glob("*.pdf"))
        
        if not pdf_files:
            print(f"在目录 {pdf_dir} 中未找到PDF文件")
            return []
        
        print(f"找到 {len(pdf_files)} 个PDF文件，开始批量转换...")
        
        # 批量转换
        results = []
        for i, pdf_file in enumerate(pdf_files, 1):
            try:
                print(f"\n[{i}/{len(pdf_files)}] 处理: {pdf_file.name}")
                
                # 保持相对路径结构
                relative_path = pdf_file.relative_to(pdf_path)
                output_file = output_path / relative_path.with_suffix('.md')
                output_file.parent.mkdir(parents=True, exist_ok=True)
                
                output_file_path = await self.convert_pdf_to_markdown(
                    pdf_path=str(pdf_file),
                    output_path=str(output_file)
                )
                results.append(output_file_path)
                
            except Exception as e:
                print(f"转换失败 {pdf_file.name}: {str(e)}")
                continue
        
        print(f"\n批量转换完成，成功转换 {len(results)}/{len(pdf_files)} 个文件")
        return results


async def main():
    """主函数：示例用法"""
    import sys
    
    # 尝试从多个来源获取API密钥
    api_key = None
    
    # 1. 尝试从命令行参数获取（--api-key 或 -k）
    if "--api-key" in sys.argv:
        idx = sys.argv.index("--api-key")
        if idx + 1 < len(sys.argv):
            api_key = sys.argv[idx + 1]
            sys.argv.pop(idx)  # 移除参数
            sys.argv.pop(idx)  # 移除值
    elif "-k" in sys.argv:
        idx = sys.argv.index("-k")
        if idx + 1 < len(sys.argv):
            api_key = sys.argv[idx + 1]
            sys.argv.pop(idx)
            sys.argv.pop(idx)
    
    # 2. 尝试从环境变量获取
    if not api_key:
        api_key = os.getenv("LLAMA_PARSE_API_KEY")
    
    # 3. 尝试从 .env 文件加载（如果安装了 python-dotenv）
    if not api_key:
        try:
            from dotenv import load_dotenv
            # 加载项目根目录的 .env 文件
            env_path = Path(__file__).parent.parent.parent.parent / ".env"
            if env_path.exists():
                load_dotenv(env_path)
                api_key = os.getenv("LLAMA_PARSE_API_KEY")
        except ImportError:
            pass  # python-dotenv 未安装，跳过
    
    if not api_key:
        print("错误: 未找到 LLAMA_PARSE_API_KEY")
        print("\n设置方法（任选其一）:")
        print("  1. 命令行参数: --api-key 'your-key' 或 -k 'your-key'")
        print("  2. 环境变量: export LLAMA_PARSE_API_KEY='your-key'")
        print("  3. .env文件: 在项目根目录创建 .env 文件，添加 LLAMA_PARSE_API_KEY=your-key")
        print("\n获取 API Key:")
        print("  访问 https://cloud.llamaindex.ai/ 注册并获取 API Key")
        print("\n示例:")
        print("  python -m src.ingestion.parsers.test_pdf_to_markdown --api-key 'your-key' document.pdf")
        print("  export LLAMA_PARSE_API_KEY='your-key' && python -m src.ingestion.parsers.test_pdf_to_markdown document.pdf")
        sys.exit(1)
    
    # 验证 API key 格式（LlamaParse API key 通常是类似 "llx-..." 的格式）
    api_key = api_key.strip()
    if not api_key or len(api_key) < 10:
        print("警告: API Key 格式可能不正确，请确保使用有效的 LlamaParse API Key")
        print("API Key 通常以 'llx-' 开头")
    
    # 尝试从环境变量获取 base_url（用于 region 配置）
    base_url = os.getenv("LLAMA_PARSE_BASE_URL")
    if not base_url:
        # 尝试从 .env 文件加载
        try:
            from dotenv import load_dotenv
            env_path = Path(__file__).parent.parent.parent.parent / ".env"
            if env_path.exists():
                load_dotenv(env_path, override=False)  # 不覆盖已存在的环境变量
                base_url = os.getenv("LLAMA_PARSE_BASE_URL")
        except ImportError:
            pass
    
    print(f"base_url: {base_url}")
    # 创建转换器
    # 注意：language 参数使用 "ch_sim" (简体中文) 或 "ch_tra" (繁体中文)
    # "zh" 会自动映射到 "ch_sim"
    converter = PDFToMarkdownConverter(
        api_key=api_key,
        num_workers=4,
        language="ch_sim",  # 简体中文（"zh" 会自动映射到 "ch_sim"）
        base_url=base_url  # 如果设置了 base_url，会用于指定 region
    )
    
    # 示例1: 转换单个PDF文件
    if len(sys.argv) >= 2:
        pdf_path = sys.argv[1]
        
        # 如果指定了输出路径
        output_path = sys.argv[2] if len(sys.argv) >= 3 else None
        
        if os.path.isfile(pdf_path):
            # 单个文件转换
            try:
                result = await converter.convert_pdf_to_markdown(
                    pdf_path=pdf_path,
                    output_path=output_path
                )
                print(f"\n✅ 转换成功: {result}")
            except Exception as e:
                print(f"\n❌ 转换失败: {str(e)}")
                sys.exit(1)
        
        elif os.path.isdir(pdf_path):
            # 目录批量转换
            output_dir = sys.argv[2] if len(sys.argv) >= 3 else None
            recursive = "--recursive" in sys.argv or "-r" in sys.argv
            
            try:
                results = await converter.convert_directory(
                    pdf_dir=pdf_path,
                    output_dir=output_dir,
                    recursive=recursive
                )
                print(f"\n✅ 批量转换完成，共 {len(results)} 个文件")
            except Exception as e:
                print(f"\n❌ 批量转换失败: {str(e)}")
                sys.exit(1)
        
        else:
            print(f"错误: 路径不存在: {pdf_path}")
            sys.exit(1)
    
    else:
        # 显示使用说明
        print("=" * 60)
        print("PDF转Markdown工具 - 使用LlamaParse")
        print("=" * 60)
        print("\n使用方法:")
        print("  1. 转换单个PDF文件:")
        print("     python -m src.ingestion.parsers.test_pdf_to_markdown [--api-key KEY] <pdf_file> [output_file]")
        print("\n  2. 批量转换目录下的PDF文件:")
        print("     python -m src.ingestion.parsers.test_pdf_to_markdown [--api-key KEY] <pdf_dir> [output_dir] [--recursive]")
        print("\nAPI密钥设置方式（任选其一）:")
        print("  1. 命令行参数: --api-key 'your-key' 或 -k 'your-key'")
        print("  2. 环境变量: export LLAMA_PARSE_API_KEY='your-key'")
        print("  3. .env文件: 在项目根目录创建 .env 文件，添加:")
        print("     LLAMA_PARSE_API_KEY=your-key")
        print("\nRegion配置（如果API Key属于特定region）:")
        print("  如果遇到 'Invalid API Key. Please check your region' 错误:")
        print("  1. 环境变量: export LLAMA_PARSE_BASE_URL='https://api.eu.cloud.llamaindex.ai'")
        print("  2. .env文件: LLAMA_PARSE_BASE_URL=https://api.eu.cloud.llamaindex.ai")
        print("  可用region:")
        print("    - 美国（默认）: https://api.cloud.llamaindex.ai")
        print("    - 欧洲: https://api.eu.cloud.llamaindex.ai")
        print("  查看文档: https://developers.llamaindex.ai/python/cloud/general/regions")
        print("\n示例:")
        print("  # 使用命令行参数")
        print("  python -m src.ingestion.parsers.test_pdf_to_markdown --api-key 'your-key' document.pdf")
        print("\n  # 使用环境变量")
        print("  export LLAMA_PARSE_API_KEY='your-key'")
        print("  python -m src.ingestion.parsers.test_pdf_to_markdown document.pdf")
        print("\n  # 批量转换")
        print("  python -m src.ingestion.parsers.test_pdf_to_markdown --api-key 'your-key' ./pdfs ./markdown_output")
        print("  python -m src.ingestion.parsers.test_pdf_to_markdown --api-key 'your-key' ./pdfs --recursive")
        print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())

    # python -m src.ingestion.parsers.test_pdf_to_markdown data/陈婷婷简历--AI.pdf

