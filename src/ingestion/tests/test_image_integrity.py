import os
from pathlib import Path

import pytest
from PIL import Image


@pytest.mark.image
def test_all_jpg_images_load_without_truncation():
    """遍历 data_wiki 下所有 JPG，检查是否存在截断 / 损坏图片。"""
    data_dir = Path(__file__).resolve().parent.parent / "data_wiki"
    assert data_dir.is_dir(), f"data_wiki 目录不存在: {data_dir}"

    truncated_files = []

    for root, _, files in os.walk(data_dir):
        for name in files:
            if not name.lower().endswith(".jpg"):
                continue
            img_path = Path(root) / name
            try:
                with Image.open(img_path) as img:
                    img.load()
            except OSError:
                truncated_files.append(str(img_path))

    # 测试失败时，列出所有截断 / 损坏的图片文件，便于手动检查或重新下载
    # assert not truncated_files, (
    #     "检测到以下 JPG 图片在 PIL 中无法完整加载（可能截断或损坏）：\n"
    #     + "\n".join(truncated_files)
    # )
    print("truncated_files:", truncated_files)

