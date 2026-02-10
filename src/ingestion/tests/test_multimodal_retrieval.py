import pytest
import qdrant_client
import os
from llama_index.core import SimpleDirectoryReader
from llama_index.vector_stores.qdrant import QdrantVectorStore
from llama_index.core import StorageContext
from llama_index.core.indices import MultiModalVectorStoreIndex
from PIL import Image
import matplotlib.pyplot as plt
from llama_index.core.response.notebook_utils import display_source_node
from llama_index.core.schema import ImageNode
from pathlib import Path
import requests
import wikipedia
import urllib.request

def load_doc_text(wiki_titles, data_path):
    # Wikipedia 要求设置明确的 User-Agent 并遵守 robots 协议，否则会返回 403
    headers = {
        "User-Agent": (
            "llamaindex-rag-tests/0.1 "
            "(https://github.com/your-repo; contact: your-email@example.com)"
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
                    urllib.request.urlretrieve(
                        url, image_path / f"{image_uuid}.jpg"
                    )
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
    "BTS",
    ]
    data_path = Path("data_wiki")

    load_doc_text(wiki_titles, data_path)
    load_doc_image(wiki_titles, data_path)
    # 配置本地 Qdrant 向量存储
    client = qdrant_client.QdrantClient(path="qdrant_db")
    text_store = QdrantVectorStore(client=client, collection_name="text_collection")
    image_store = QdrantVectorStore(client=client, collection_name="image_collection")
    storage_context = StorageContext.from_defaults(
        vector_store=text_store,
        image_store=image_store,
    )
    # 读取数据并创建索引
    documents = SimpleDirectoryReader("./data_wiki/").load_data()
    index = MultiModalVectorStoreIndex.from_documents(
        documents,
        storage_context=storage_context,
    )
    return index

def plot_images(image_paths):
    """用于在交互环境下调试，可注释掉。"""
    images_shown = 0
    plt.figure(figsize=(16, 9))
    for img_path in image_paths:
        if os.path.isfile(img_path):
            image = Image.open(img_path)
            plt.subplot(2, 3, images_shown + 1)
            plt.imshow(image)
            plt.xticks([])
            plt.yticks([])
            images_shown += 1
            if images_shown >= 9:
                break

@pytest.mark.parametrize(
    "test_query",
    [
        "who are BTS team members",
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

    for query in test_query:
        retrieval_results = retriever.retrieve(query)
        for res_node in retrieval_results:
            if isinstance(res_node.node, ImageNode):
                assert "file_path" in res_node.node.metadata
                # 验证图片文件路径存在
                assert os.path.isfile(res_node.node.metadata["file_path"])
                retrieved_images.append(res_node.node.metadata["file_path"])
            else:
                # 检查返回节点包含规定字段
                display_source_node(res_node, source_length=200)
                text_found = True

        # 文本和图片至少返回其一
        assert retrieved_images or text_found

        # 若你希望自动可视化结果，可解开下面注释（用于手动查看效果，不用于自动化测试）
        plot_images(retrieved_images)

    
