from pydantic import BaseModel
from abc import abstractmethod
from typing import Optional

class BaseLLM(BaseModel):
    model: str
    api_key: str
    api_base: str

    # 兼容文本和多模态输入
    @abstractmethod
    def generate_text(self, prompt: str, image_path: Optional[str] = None, **kwargs) -> str:
        pass

    # 兼容文本和图像输入
    @abstractmethod
    def generate_image(self, prompt: str, image_path: Optional[str] = None, **kwargs) -> str:
        pass