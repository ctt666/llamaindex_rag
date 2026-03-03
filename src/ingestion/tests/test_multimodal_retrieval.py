import pytest
import qdrant_client
import os
from llama_index.core import SimpleDirectoryReader
from llama_index.vector_stores.qdrant import QdrantVectorStore
from llama_index.core import StorageContext
from llama_index.core.indices import MultiModalVectorStoreIndex
from llama_index.core.settings import Settings
from PIL import Image, ImageFile
import matplotlib.pyplot as plt
from llama_index.core.response.notebook_utils import display_source_node
from llama_index.core.schema import ImageNode
from pathlib import Path
import requests
import wikipedia
from embed.qwen_vl_embedding import QwenVLRemoteEmbedding
from io import BytesIO

# 允许加载截断的图片，避免部分损坏的文件导致测试直接失败
ImageFile.LOAD_TRUNCATED_IMAGES = True

# DashScope 图片大小限制：5070KB
MAX_IMAGE_SIZE_BYTES = 5070 * 1024


def _compress_single_image(image_path: Path, max_width: int = 2048, initial_quality: int = 85) -> bool:
    """
    压缩单张图片至限制大小内（渐进式压缩策略）
    
    Args:
        image_path: 图片文件路径
        max_width: 最大宽度像素，超过则缩放
        initial_quality: 初始 JPEG 质量 (1-95)
    
    Returns:
        bool: 是否成功压缩（True表示压缩成功或无需压缩，False表示压缩失败）
    """
    try:
        # 打开图片
        img = Image.open(image_path)
        
        # 如果是 RGBA 模式，转换为 RGB（JPEG 不支持透明度）
        if img.mode in ('RGBA', 'LA', 'P'):
            background = Image.new('RGB', img.size, (255, 255, 255))
            if img.mode == 'P':
                img = img.convert('RGBA')
            background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
            img = background
        elif img.mode != 'RGB':
            img = img.convert('RGB')
        
        # 策略1: 如果宽度超过限制，先缩放
        if img.width > max_width:
            ratio = max_width / img.width
            new_height = int(img.height * ratio)
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
        
        # 策略2: 渐进式降低质量压缩
        current_quality = initial_quality
        while current_quality >= 20:
            buffer = BytesIO()
            img.save(buffer, format='JPEG', quality=current_quality, optimize=True)
            compressed_size = buffer.tell()
            
            if compressed_size <= MAX_IMAGE_SIZE_BYTES:
                # 压缩成功，保存到原文件
                buffer.seek(0)
                with open(image_path, 'wb') as f:
                    f.write(buffer.getvalue())
                return True
            
            # 继续降低质量
            current_quality -= 5
        
        # 策略3: 如果仍超限，进一步降分辨率
        while True:
            img = img.resize((img.width // 2, img.height // 2), Image.Resampling.LANCZOS)
            buffer = BytesIO()
            img.save(buffer, format='JPEG', quality=20, optimize=True)
            compressed_size = buffer.tell()
            
            if compressed_size <= MAX_IMAGE_SIZE_BYTES:
                buffer.seek(0)
                with open(image_path, 'wb') as f:
                    f.write(buffer.getvalue())
                return True
            
            # 如果图片已经很小但仍超限（理论上不应该发生），停止
            if img.width < 100 or img.height < 100:
                print(f"Warning: Image {image_path} cannot be compressed below limit even at minimum size")
                return False
        
    except Exception as e:
        print(f"Error compressing image {image_path}: {e}")
        return False


def preprocess_image(image_path: Path):
    """
    预处理图片目录：检查并压缩所有超限的 .jpg 文件
    
    针对 image_path 目录下所有 .jpg 文件进行大小验证，
    如果文件大小超过 5070KB，则执行图像压缩。
    
    Args:
        image_path: 图片目录路径（Path 对象或字符串）
    """
    image_dir = Path(image_path)
    
    if not image_dir.exists():
        print(f"Warning: Image directory does not exist: {image_dir}")
        return
    
    if not image_dir.is_dir():
        print(f"Warning: {image_dir} is not a directory")
        return
    
    processed_count = 0
    compressed_count = 0
    skipped_count = 0
    
    # 遍历目录下所有 .jpg 文件
    for img_file in image_dir.glob("*.jpg"):
        try:
            file_size = img_file.stat().st_size
            
            if file_size > MAX_IMAGE_SIZE_BYTES:
                original_size_mb = file_size / (1024 * 1024)
                print(f"Compressing {img_file.name}: {original_size_mb:.2f}MB exceeds limit")
                
                if _compress_single_image(img_file):
                    new_size = img_file.stat().st_size
                    new_size_mb = new_size / (1024 * 1024)
                    print(f"  ✓ Compressed to {new_size_mb:.2f}MB ({new_size / 1024:.1f}KB)")
                    compressed_count += 1
                else:
                    print(f"  ✗ Compression failed for {img_file.name}")
                    skipped_count += 1
            else:
                # 文件大小在限制内，无需处理
                processed_count += 1
        
        except Exception as e:
            print(f"Error processing {img_file.name}: {e}")
            skipped_count += 1
    
    print("\nImage preprocessing summary:")
    print(f"  - Processed (no compression needed): {processed_count}")
    print(f"  - Compressed: {compressed_count}")
    print(f"  - Skipped/Failed: {skipped_count}")


def load_doc_text(wiki_titles, data_path):
    # Wikipedia 要求设置明确的 User-Agent 并遵守 robots 协议，否则会返回 403
    headers = {
        "User-Agent": (
            "llamaindex-rag-tests/0.1 "
            "(https://github.com/ctt666/llamaindex_rag.git; contact: 18200296619@163.com)"
        )
    }

    for title in wiki_titles:
        response = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "format": "json",
                "titles": title,
                "prop": "extracts",
                "explaintext": True,
            },
            headers=headers,
            timeout=10,
        )
        response.raise_for_status()
        response_json = response.json()
        page = next(iter(response_json["query"]["pages"].values()))
        wiki_text = page["extract"]

        if not data_path.exists():
            Path.mkdir(data_path)

        with open(data_path / f"{title}.txt", "w") as fp:
            fp.write(wiki_text)

def load_doc_image(wiki_titles, image_path):
    image_uuid = 0
    # image_metadata_dict stores images metadata including image uuid, filename and path
    image_metadata_dict = {}
    MAX_IMAGES_PER_WIKI = 30
    # 与文本加载保持一致，为图片下载也设置明确的 User-Agent，避免被 Wikipedia 拒绝（403）
    headers = {
        "User-Agent": (
            "llamaindex-rag-tests/0.1 "
            "(https://github.com/ctt666/llamaindex_rag.git; contact: 18200296619@163.com)"
        )
    }
    # create folder for images only
    if not image_path.exists():
        Path.mkdir(image_path)

    # Download images for wiki pages
    # Assing UUID for each image
    for title in wiki_titles:
        images_per_wiki = 0
        print(title)
        try:
            page_py = wikipedia.page(title)
            list_img_urls = page_py.images
            for url in list_img_urls:
                if url.endswith(".jpg") or url.endswith(".png"):
                    image_uuid += 1
                    image_file_name = title + "_" + url.split("/")[-1]

                    # img_path could be s3 path pointing to the raw image file in the future
                    image_metadata_dict[image_uuid] = {
                        "filename": image_file_name,
                        "img_path": "./" + str(image_path / f"{image_uuid}.jpg"),
                    }
                    # 使用带 User-Agent 的 requests 下载图片，避免 403
                    resp = requests.get(url, headers=headers, timeout=10)
                    resp.raise_for_status()
                    with open(image_path / f"{image_uuid}.jpg", "wb") as f:
                        f.write(resp.content)
                    images_per_wiki += 1
                    # Limit the number of images downloaded per wiki page to 15
                    if images_per_wiki > MAX_IMAGES_PER_WIKI:
                        break
        except Exception as e:
            print(str(e) + "No images found for Wikipedia page: " + title)
            continue

@pytest.fixture(scope="module")
def multimodal_index():
    wiki_titles = [
    "batman",
    "Vincent van Gogh",
    "San Francisco",
    "iPhone",
    "Tesla Model S",
    # "BTS",
    ]
    data_path = Path("data_wiki")

    # load_doc_text(wiki_titles, data_path)
    # load_doc_image(wiki_titles, data_path)
    # preprocess_image(data_path)
    # 配置本地 Qdrant 向量存储
    client = qdrant_client.QdrantClient(path="qdrant_db")
    # print(client.get_collection("image_collection"))
    # print(client.get_collection("text_collection"))
    text_store = QdrantVectorStore(client=client, collection_name="text_collection")
    image_store = QdrantVectorStore(client=client, collection_name="image_collection")
    # storage_context = StorageContext.from_defaults(
    #     vector_store=text_store,
    #     image_store=image_store,
    # )

    # 配置文本和图像的 embedding 模型，均使用 Qwen 跨模态 embedding 模型
    Settings.embed_model = QwenVLRemoteEmbedding(
        model="qwen2.5-vl-embedding",
        # 如果你已经在环境变量里设置了 DASHSCOPE_API_KEY，这里可以不传 api_key
        api_key="sk-9029b745a6df44b983f45da3d178ca13",
        dimension=2048,
    )
    # 读取数据并创建索引
    # documents = SimpleDirectoryReader("./data_wiki/").load_data()
    # index = MultiModalVectorStoreIndex.from_documents(
    #     documents,
    #     storage_context=storage_context,
    #     embed_model=Settings.embed_model,
    #     image_embed_model=Settings.embed_model,  # 关键：显式指定图片 embedding 模型为 Qwen
    # )
    index = MultiModalVectorStoreIndex.from_vector_store(
        vector_store=text_store,
        image_vector_store=image_store,
        embed_model=Settings.embed_model,
        image_embed_model=Settings.embed_model,
    )
    return index

def plot_images(image_paths):
    """用于在交互环境下调试，可注释掉。"""
    images_shown = 0
    plt.figure(figsize=(16, 9))
    for img_path in image_paths:
        if os.path.isfile(img_path):
            try:
                image = Image.open(img_path)
                plt.subplot(2, 3, images_shown + 1)
                plt.imshow(image)
                plt.xticks([])
                plt.yticks([])
                images_shown += 1
                if images_shown >= 9:
                    break
            except OSError:
                # 遇到截断/损坏图片时跳过该文件，不影响整体测试
                continue

@pytest.mark.parametrize(
    "test_query",
    [
        # "who are BTS team members",
        "what are Vincent van Gogh's famous paintings",
        "what is the popular tourist attraction in San Francisco",
        "which company makes Tesla",
        "what is the main character in Batman",
    ]
)

def test_multimodal_retrieval(multimodal_index, test_query):
    retriever = multimodal_index.as_retriever(similarity_top_k=3, image_similarity_top_k=5)
    retrieved_images = []
    text_found = False

    retrieval_results = retriever.retrieve(test_query)
    for res_node in retrieval_results:
        if isinstance(res_node.node, ImageNode):
            assert "file_path" in res_node.node.metadata
            # 验证图片文件路径存在
            assert os.path.isfile(res_node.node.metadata["file_path"])
            retrieved_images.append(res_node.node.metadata["file_path"])
        else:
            # 检查返回节点包含规定字段
            display_source_node(res_node, source_length=200)
            print("text:", res_node.text)
            text_found = True

    # 文本和图片至少返回其一
    assert retrieved_images or text_found

    # 若你希望自动可视化结果，可解开下面注释（用于手动查看效果，不用于自动化测试）
    plot_images(retrieved_images)
    print("end")

    
